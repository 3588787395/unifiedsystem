# -*- coding: utf-8 -*-
"""signal.conflict_resolver（信号冲突消解 SignalConflictResolverBody）统一体完整测试——B05 signal 域 6/9。

r_specific：R-F04-150（F-SIG-8 信号冲突消解：多源信号 → 统一信号；
按事件 kind 查权重表加权方向（buy/add=+1，sell/reduce=−1，
flat=0），每投递批一产出；批内无有效票只计数；未知 kind 权重
缺省 0.0 但仍计票）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.conflict_resolver（params
    {weights {signal.ranking 1.0, signal.timing 2.0}}，
    subscribe [signal.ranking, signal.timing]，produce signal.resolved）。
§2 全系统上下文：真实 94 体图全量运行；signal.ranking 3 消费者
    （signal.smoother/本体/view.dynamic_graph）、signal.timing 唯一
    下游本体；signal.resolved 唯一下游 portfolio.strategy_allocator。
§3 功能面：DSL 实例与初态、40 帧双流合并第二源复算（28 事件/28 批）、
    注入 hold 整批无票只计数、注入未知 kind（权重 0.0 仍计票）、
    注入逐流权重（ranking +1.0 / timing +2.0 同帧两批序）、
    权重表交换变体、工厂权重表校验（空/非映射/不可转 float/
    非有限）、静默接受（None→缺省表、字符串数值/整型→float）、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（方向映射按 side 或
action、权重按 kind、每批一产出），从 trace 记录独立复算
（同帧按流注册序：signal.ranking 先于 signal.timing）。
投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.conflict_resolver"
DEFAULT_WEIGHTS = {"signal.ranking": 1.0, "signal.timing": 2.0}


# ---- 模块局部第二源助手 ----

def _r6(value):
    """_round 逐位镜像（digits=6）：round(float(x), 6)。"""
    return round(float(value), 6)


def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _batches(graph, stream, consumer, kind=None):
    """按投递帧重建 consumer 真实处理的批（trace 记录 bodies 含 consumer）。"""
    groups = {}
    for record in graph.trace_events():
        if record.get("stream") != stream:
            continue
        if kind is not None and record.get("kind") != kind:
            continue
        if consumer not in (record.get("bodies") or []):
            continue
        groups.setdefault(int(record.get("iteration") or 0), []).append(record)
    return [(frame, sorted(groups[frame], key=lambda r: int(r.get("seq") or 0)))
            for frame in sorted(groups)]


def _merged_batches(graph, spec):
    """同帧多流合并：按（投递帧，spec 序）排序（spec 序＝流注册处理优先级）。"""
    merged = []
    for index, (stream, consumer, kind) in enumerate(spec):
        for frame, records in _batches(graph, stream, consumer, kind):
            merged.append((frame, index, stream, records))
    merged.sort(key=lambda item: (item[0], item[1]))
    return [(frame, stream, records) for frame, _, stream, records in merged]


def _recompute_resolver(graph, weights):
    """第二源重算：按 kind 加权方向票，每批一产出（无有效票只计数）。"""
    state = {"weights": dict(weights), "events": 0, "passed": 0}
    direction_map = {"buy": 1.0, "add": 1.0, "sell": -1.0, "reduce": -1.0, "flat": 0.0}
    outs = []
    spec = [("signal.ranking", BODY_ID, "signal.ranking"),
            ("signal.timing", BODY_ID, "signal.timing")]
    for _, stream, records in _merged_batches(graph, spec):
        votes = {}
        total = 0.0
        ts = None
        for record in records:
            payload = record["envelope"]["payload"]
            side_text = str(payload.get("side") or payload.get("action") or "")
            direction = direction_map.get(side_text)
            if direction is None:
                continue
            weight = float(weights.get(record["kind"], 0.0))
            total += direction * weight
            votes[record["kind"]] = votes.get(record["kind"], 0.0) + direction
            ts = float(record["envelope"]["ts"])
        if not votes:
            state["passed"] += 1
            continue
        side = "buy" if total > 0 else ("sell" if total < 0 else "flat")
        state["events"] += 1
        outs.append({"id": "resolved", "side": side, "score": _r6(total),
                     "sources": {k: _r6(v) for k, v in votes.items()},
                     "as_of": _r6(ts)})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.conflict_resolver｜用例｜合｜R-F04-150】DSL 实例＋94 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计（sources=2）、上下游
    subscription_table 逐流核对（双上游、唯一下游 allocator）。
    """
    node = _node()
    assert node["type"] == "signal_conflict_resolver"
    assert node["params"] == {"weights": {"signal.ranking": 1.0, "signal.timing": 2.0}}
    assert node["subscribe"] == ["signal.ranking", "signal.timing"]
    assert node["produce"] == ["signal.resolved"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["signal.ranking", "signal.timing"]
    assert body.produce == ["signal.resolved"]
    assert body.state == {"weights": dict(DEFAULT_WEIGHTS), "events": 0, "passed": 0}
    assert body.stats() == {"sources": 2, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["signal.ranking"] == ["signal.smoother", BODY_ID, "view.dynamic_graph"]
    assert table["signal.timing"] == [BODY_ID]
    assert table["signal.resolved"] == ["portfolio.strategy_allocator"]


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.conflict_resolver｜用例｜正｜R-F04-150】40 帧双流合并第二源逐位一致＋锚点。

    ranking（weight 1.0）与 timing（weight 2.0）按投递帧合并独立
    复算，与引擎实际产出/stats、流计数四点核对；首事件锚点
    （帧 7 timing flat：score 0.0）。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_resolver(graph, DEFAULT_WEIGHTS)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.resolved")]
    assert outs == actual
    assert len(actual) == 28
    assert body.state["weights"] == DEFAULT_WEIGHTS
    assert body.stats() == {"sources": 2, "events": 28, "passed": 28}
    assert graph.pushed("signal.resolved") == 28
    assert actual[0] == {"id": "resolved", "side": "flat", "score": 0.0,
                         "sources": {"signal.timing": 0.0}, "as_of": 2.4}


def test_injection_hold_skips_vote(make_graph):
    """【signal.conflict_resolver｜用例｜正｜R-F04-150】注入 hold：无有效票，整批只计数。

    帧 14 注入 R1 side=hold：hold 不在方向映射 → 批内零票 →
    passed 4→5、events 保持 4。
    """
    graph = make_graph()
    graph.run(13)
    body = graph.body(BODY_ID)
    assert body.state["events"] == 4 and body.state["passed"] == 4
    graph.submit("signal.ranking", "Evt", "signal.ranking", "R1",
                 {"id": "R1", "side": "hold", "score": 1.0}, ts=15.6)
    graph.run(1)
    assert body.state["events"] == 4 and body.state["passed"] == 5


def test_injection_unknown_kind_zero_weight(make_graph):
    """【signal.conflict_resolver｜用例｜正｜R-F04-150】未知 kind：权重 0.0 仍计票（flat）。

    帧 14 注入 X1（kind=signal.other，side=buy）：方向 +1 计票、
    权重表缺省 0.0 → score 0.0 flat；sources 记未知 kind 票向。
    """
    graph = make_graph()
    graph.run(13)
    graph.submit("signal.ranking", "Evt", "signal.other", "X1",
                 {"id": "X1", "side": "buy"}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.state["events"] == 5 and body.state["passed"] == 5
    records = [r["envelope"]["payload"]
               for r in graph.events_of_body(BODY_ID, "signal.resolved")]
    assert records[-1] == {"id": "resolved", "side": "flat", "score": 0.0,
                           "sources": {"signal.other": 1.0}, "as_of": 15.6}


def test_injection_per_stream_weights(make_graph):
    """【signal.conflict_resolver｜用例｜正｜R-F04-150】逐流权重：ranking 1.0/timing 2.0。

    帧 14 同帧注入两流：M1（ranking，side buy）先处理 → score
    +1.0；M2（timing，action add）后处理 → score +2.0；每批一
    产出、sources 各记本流票向；as_of 均为事件 ts。
    """
    graph = make_graph()
    graph.run(13)
    graph.submit("signal.ranking", "Evt", "signal.ranking", "M1",
                 {"id": "M1", "side": "buy"}, ts=15.6)
    graph.submit("signal.timing", "Evt", "signal.timing", "M2",
                 {"id": "M2", "action": "add"}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    records = [r["envelope"]["payload"]
               for r in graph.events_of_body(BODY_ID, "signal.resolved")]
    assert records[-2:] == [
        {"id": "resolved", "side": "buy", "score": 1.0,
         "sources": {"signal.ranking": 1.0}, "as_of": 15.6},
        {"id": "resolved", "side": "buy", "score": 2.0,
         "sources": {"signal.timing": 1.0}, "as_of": 15.6},
    ]
    state, outs = _recompute_resolver(graph, DEFAULT_WEIGHTS)
    assert outs == records
    assert state["events"] == body.state["events"]


def test_variant_weights_swap_40f(make_graph):
    """【signal.conflict_resolver｜用例｜合｜R-F04-150】变体权重交换全图重算一致＋锚点。

    变体仅改本节点 DSL（ranking 2.0/timing 1.0）；28 事件第二源
    逐位一致；首末事件探针锚点（首末均 flat 0.0）。
    """
    swapped = {"signal.ranking": 2.0, "signal.timing": 1.0}
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"weights": swapped}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_resolver(graph, swapped)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.resolved")]
    assert outs == actual
    assert len(actual) == 28
    assert body.state["weights"] == swapped
    assert body.stats() == {"sources": 2, "events": 28, "passed": 28}
    assert actual[0] == {"id": "resolved", "side": "flat", "score": 0.0,
                         "sources": {"signal.timing": 0.0}, "as_of": 2.4}
    assert actual[-1] == {"id": "resolved", "side": "flat", "score": 0.0,
                          "sources": {"signal.ranking": 0.0}, "as_of": 38.4}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("weights, fragment", [
    pytest.param({}, "信号源权重表必须是非空映射", id="weights={}"),
    pytest.param([1, 2], "信号源权重表必须是非空映射", id="weights=list"),
    pytest.param("x", "信号源权重表必须是非空映射", id="weights=str"),
    pytest.param({"signal.ranking": "x"}, "权重必须可转 float", id="weight=str"),
    pytest.param({"signal.ranking": float("nan")}, "权重非法", id="weight=nan"),
    pytest.param({"signal.ranking": float("inf")}, "权重非法", id="weight=inf"),
])
def test_factory_rejects_bad_weights(make_graph, weights, fragment):
    """【signal.conflict_resolver｜用例｜反｜R-F04-150】工厂拒绝非法权重表（×6）。

    空表/非映射（list/str）→ 非空映射门；值不可转 float → 可转
    门；值 nan/inf → 非有限门（体构造期拦截）。
    """
    with pytest.raises(ConfigError, match=fragment):
        make_graph(dsl=dsl_variant(BODY_ID, {"weights": weights}))


@pytest.mark.parametrize("params, expected", [
    pytest.param({"weights": None}, DEFAULT_WEIGHTS, id="weights=None→default"),
    pytest.param({"weights": {"signal.ranking": "2.0"}},
                 {"signal.ranking": 2.0}, id="weight='2.0'→2.0"),
    pytest.param({"weights": {"signal.ranking": 2}},
                 {"signal.ranking": 2.0}, id="weight=2→2.0"),
])
def test_silent_and_default_accepts(make_graph, params, expected):
    """【signal.conflict_resolver｜用例｜反-静默｜R-F04-150】None→缺省表、数值字符串/整型静默转 float（×3）。

    dsl_variant 整体替换 weights——仅保留给定键（值经 float 静默
    强转）；None→显式缺省表（ranking/timing 各 2.0）。
    stats.sources 随权重表键数（探针标定：单键表→1、缺省表→2）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state["weights"] == expected
    assert body.stats() == {"sources": len(expected), "events": 0, "passed": 0}


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.conflict_resolver｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
