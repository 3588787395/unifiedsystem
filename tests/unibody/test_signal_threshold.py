# -*- coding: utf-8 -*-
"""signal.threshold（阈值信号 SignalThresholdBody）统一体完整测试——B05 signal 域 8/9。

r_specific：R-F04-143（F-SIG-1 阈值信号：因子值/记录分数达阈值 →
池命令；factor.value 分支 metric=|value|*100、score=max(1,
round(metric))、幂等键 signal:<id>:<factor>:<score>；demo.delta
分支 record.score 达阈值、缺省价 10.0、幂等键 signal:<id>:<score>；
输出 Cmd pool.command）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.threshold（params
    {threshold 1, extra_streams [factor.value], out_stream
    pool.command}，subscribe factor.value，produce pool.command）。
§2 全系统上下文：真实 95 体图全量运行；factor.value 7 消费者
    （本体末位）；pool.command 2 消费者（pool.candidate/pool.resident）；
    40 帧 96 因子事件 → 94 命令（2 条 |value|*100<1 被滤）。
§3 功能面：DSL 实例与初态、40 帧因子分支第二源复算（94 命令
    四元组逐位一致、首命令锚点）、delta 分支变体（threshold=2、
    换订 demo.delta＋追加 Delta 流：score 1 滤除、score 5 缺省价
    10.0、record 自带价 3.5 透传）、threshold=2 自然流变体（93
    命令、末命令锚点）、T3 配置类型校验（非数值 threshold ×5）、
    工厂 extra_streams 校验（×4）、静默接受（falsy extra → 不追加，
    ×2）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（两分支的阈值/记分/取价/
幂等键逻辑），从 trace 记录独立复算（四元组 subject/payload/
meta/ts）。投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.threshold"


# ---- 模块局部第二源助手 ----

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


def _recompute_threshold_factor(graph, threshold):
    """第二源重算：factor.value 分支（metric=|value|*100 ≥ threshold）。"""
    outs = []
    for _, records in _batches(graph, "factor.value", BODY_ID, "factor.value"):
        for record in records:
            payload = record["envelope"]["payload"]
            entity = str(payload.get("id") or record["envelope"]["subject"])
            try:
                value = float(payload.get("value", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            metric = abs(value) * 100.0
            if metric < threshold:
                continue
            score = max(1, int(round(metric)))
            price = float(payload.get("price", 10.0) or 10.0)
            factor = str(payload.get("factor") or "factor")
            cmd_record = {"score": score, "price": round(price, 6), "factor": factor,
                          "value": round(value, 8)}
            key = "signal:%s:%s:%s" % (entity, factor, score)
            outs.append((entity,
                         {"op": "submit", "id": entity, "score": score,
                          "price": round(price, 6), "record": cmd_record},
                         {"body": BODY_ID, "idempotency_key": key},
                         float(record["envelope"]["ts"])))
    return outs


def _commands(graph):
    """实际产出命令四元组（subject/payload/meta/ts，按 trace 序）。"""
    return [(r["envelope"]["subject"], r["envelope"]["payload"],
             r["envelope"]["meta"], r["envelope"]["ts"])
            for r in graph.events_of_body(BODY_ID, "pool.command")]


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.threshold｜用例｜合｜R-F04-143】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计（streams 即去重后订阅）、
    上下游 subscription_table 逐流核对（因子流 7 消费者共享、
    池命令 2 消费者）。
    """
    node = _node()
    assert node["type"] == "signal_threshold"
    assert node["params"] == {"threshold": 1, "extra_streams": ["factor.value"],
                              "out_stream": "pool.command"}
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["pool.command"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["factor.value"]
    assert body.produce == ["pool.command"]
    assert body.state == {"signals": 0}
    assert body.stats() == {"signals": 0, "threshold": 1.0,
                            "streams": ["factor.value"]}

    table = graph.engine.subscription_table
    assert table["factor.value"] == ["factor.ic_tracker", "factor.normalizer",
                                     "factor.combiner", "risk.volatility_targeting",
                                     "risk.circuit_breaker", "risk.budget_allocator",
                                     BODY_ID]
    assert table["pool.command"] == ["pool.candidate", "pool.resident"]


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.threshold｜用例｜正｜R-F04-143】40 帧因子分支第二源逐位一致＋首命令锚点。

    96 因子事件独立复算 → 94 命令（metric=|value|*100<1 滤除 2 条）；
    四元组（subject/payload/meta/ts）逐位一致；首命令幂等键
    signal:000001.SZ:momentum:72。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    expected = _recompute_threshold_factor(graph, 1.0)
    actual = _commands(graph)
    assert expected == actual
    assert len(actual) == 94
    assert body.state == {"signals": 94}
    assert body.stats() == {"signals": 94, "threshold": 1.0,
                            "streams": ["factor.value"]}
    assert graph.pushed("factor.value") == 96
    assert graph.pushed("pool.command") == 94
    assert actual[0][0] == "000001.SZ"
    assert actual[0][1] == {"op": "submit", "id": "000001.SZ", "score": 72,
                            "price": 101.523706,
                            "record": {"score": 72, "price": 101.523706,
                                       "factor": "momentum", "value": -0.71664257}}
    assert actual[0][2] == {"body": BODY_ID,
                            "idempotency_key": "signal:000001.SZ:momentum:72"}


def test_variant_delta_branch_via_demo_delta(make_graph):
    """【signal.threshold｜用例｜正｜R-F04-143】delta 分支：换订 demo.delta 三注入二命令。

    变体 threshold=2、extra_streams 置空、追加 Delta 流 demo.delta：
    E9 score=1 滤除；E9 score=5（record 无价）→ 缺省价 10.0 写入
    record、幂等键 signal:E9:5；E8 score=2 price=3.5 → record 价
    透传、键 signal:E8:2；ts 取事件 ts。
    """
    dsl = dsl_variant(BODY_ID, {"threshold": 2, "extra_streams": [],
                                "out_stream": "pool.command"},
                      replace_params=True, subscribe=["demo.delta"])
    dsl["streams"].append({"name": "demo.delta", "schema": ["demo.delta"],
                           "key": "subject", "order": "FIFO", "buffer": "Bounded",
                           "semantics": "Delta", "capacity": 64})
    graph = make_graph(dsl=dsl)
    graph.run(10)
    graph.submit("demo.delta", "Evt", "demo.delta", "E9",
                 {"op": "put", "id": "E9", "record": {"score": 1, "name": "甲"}},
                 ts=12.0)
    graph.submit("demo.delta", "Evt", "demo.delta", "E9",
                 {"op": "put", "id": "E9", "record": {"score": 5, "name": "甲"}},
                 ts=13.0)
    graph.submit("demo.delta", "Evt", "demo.delta", "E8",
                 {"op": "put", "id": "E8", "record": {"score": 2, "price": 3.5}},
                 ts=14.0)
    graph.run(2)
    body = graph.body(BODY_ID)
    assert body.subscribe == ["demo.delta"]
    assert body.stats() == {"signals": 2, "threshold": 2.0,
                            "streams": ["demo.delta"]}
    assert _commands(graph) == [
        ("E9", {"op": "submit", "id": "E9", "score": 5, "price": 10.0,
                "record": {"score": 5, "name": "甲", "price": 10.0}},
         {"body": BODY_ID, "idempotency_key": "signal:E9:5"}, 13.0),
        ("E8", {"op": "submit", "id": "E8", "score": 2, "price": 3.5,
                "record": {"score": 2, "price": 3.5}},
         {"body": BODY_ID, "idempotency_key": "signal:E8:2"}, 14.0),
    ]
    assert graph.pushed("pool.command") == 2


def test_variant_threshold2_40f(make_graph):
    """【signal.threshold｜用例｜合｜R-F04-143】变体 threshold=2 自然流重算一致＋末命令锚点。

    变体仅改本节点 DSL；94→93 命令（再滤 1 条 1≤metric<2），
    第二源四元组逐位一致；末命令锚点（volatility 分数 117）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"threshold": 2}))
    graph.run(40)
    body = graph.body(BODY_ID)
    expected = _recompute_threshold_factor(graph, 2.0)
    actual = _commands(graph)
    assert expected == actual
    assert len(actual) == 93
    assert body.stats() == {"signals": 93, "threshold": 2.0,
                            "streams": ["factor.value"]}
    assert actual[-1][1] == {"op": "submit", "id": "600519.SH", "score": 117,
                             "price": 137.90274,
                             "record": {"score": 117, "price": 137.90274,
                                        "factor": "volatility",
                                        "value": 1.17439961}}
    assert actual[-1][2] == {"body": BODY_ID,
                             "idempotency_key": "signal:600519.SH:volatility:117"}


# ---- 配置校验（反/静默） ----

@pytest.mark.parametrize("threshold", [
    pytest.param("abc", id="threshold=str"),
    pytest.param("1", id="threshold=num_str"),
    pytest.param(True, id="threshold=True"),
    pytest.param(None, id="threshold=None"),
    pytest.param({}, id="threshold=dict"),
])
def test_t3_rejects_non_numeric_threshold(make_graph, threshold):
    """【signal.threshold｜用例｜反｜R-F04-143】T3 配置类型校验拦截非数值 threshold（×5）。

    字符串（含数字字符串）/bool/None/字典在 T3 层即被拦
    （「配置类型校验失败 1 项： [T3] 阈值信号体 signal.threshold
    的 threshold 必须是数值」），工厂 float 门不可达。
    """
    with pytest.raises(ConfigError, match="配置类型校验失败 1 项"):
        make_graph(dsl=dsl_variant(BODY_ID, {"threshold": threshold}))


@pytest.mark.parametrize("extra_streams", [
    pytest.param("factor.value", id="extra=str"),
    pytest.param([1, 2], id="extra=int_list"),
    pytest.param([""], id="extra=empty_str_item"),
    pytest.param([None], id="extra=none_item"),
])
def test_factory_rejects_bad_extra_streams(make_graph, extra_streams):
    """【signal.threshold｜用例｜反｜R-F04-143】工厂拒绝非法 extra_streams（×4）。

    非列表（字符串）或元素非非空字符串（int/空串/None）均被拦
    （「阈值信号体 extra_streams 必须是字符串列表」）。
    """
    with pytest.raises(ConfigError, match="阈值信号体 extra_streams 必须是字符串列表"):
        make_graph(dsl=dsl_variant(BODY_ID, {"extra_streams": extra_streams}))


@pytest.mark.parametrize("extra_streams", [
    pytest.param(0, id="extra=0→[]"),
    pytest.param(None, id="extra=None→[]"),
])
def test_silent_falsy_extra_streams(make_graph, extra_streams):
    """【signal.threshold｜用例｜反-静默｜R-F04-143】falsy extra_streams 静默置空不追加（×2）。

    0/None 均 falsy → []：订阅保持 factor.value、stats.streams 不变。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"extra_streams": extra_streams}))
    body = graph.body(BODY_ID)
    assert body.subscribe == ["factor.value"]
    assert body.state == {"signals": 0}
    assert body.stats() == {"signals": 0, "threshold": 1.0,
                            "streams": ["factor.value"]}


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.threshold｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
