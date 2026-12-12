# -*- coding: utf-8 -*-
"""signal.decay（信号衰减 SignalDecayBody）统一体完整测试——B05 signal 域 7/9。

r_specific：R-F04-151（F-SIG-9 信号衰减：信号+持有时间 → 衰减后
信号；strength=0.5^(age/half_life)，side 翻转或新标的 age 归零，
同 side 持有 age=ts−since；strength<min_strength 输出 exit，否则
原 side 透传（含 hold 等任意字符串）；逐事件计数）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.decay（params
    {half_life 10.0, min_strength 0.1}，subscribe signal.smoothed，
    produce signal.decayed）。
§2 全系统上下文：真实 95 体图全量运行；signal.smoothed 唯一上游
    signal.smoother；signal.decayed 唯一下游 portfolio.strategy_allocator。
§3 功能面：DSL 实例与初态、40 帧自然流第二源复算（44 事件/
    ages 残留四标的）、注入逐事件衰减/退出阈值（age 33 放行→34
    exit，批内 age 即时累计）、注入 side 翻转 age 归零、注入 hold
    透传（任意字符串 side 均跟踪）、half_life=1/min=0.5 参数化
    变体、工厂非数值前置校验、类门限校验（半衰期非正/失效阈值
    出 (0,1) 开区间）、静默接受（None→缺省）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（ages 记 side/since、
strength 幂衰减、exit 阈值），从 trace 记录独立复算。
投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.decay"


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


def _recompute_decay(graph, half_life, min_strength):
    """第二源重算：ages 跟踪 + 幂衰减 + exit 阈值（逐事件计数）。"""
    state = {"half_life": half_life, "min_strength": min_strength, "ages": {},
             "events": 0, "passed": 0}
    outs = []
    for _, records in _batches(graph, "signal.smoothed", BODY_ID, "signal.smoothed"):
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["subject"])
            side = str(payload.get("side", "buy"))
            ts = float(record["envelope"]["ts"])
            previous = state["ages"].get(symbol)
            if previous is None or str(previous.get("side")) != side:
                age = 0.0
            else:
                age = max(0.0, ts - float(previous.get("since", ts)))
            state["ages"][symbol] = {"side": side, "since": ts - age}
            strength = 0.5 ** (age / half_life)
            emitted = "exit" if strength < min_strength else side
            state["events"] += 1
            outs.append({"id": symbol, "side": emitted, "strength": _r6(strength),
                         "age": _r6(age), "half_life": _r6(half_life), "as_of": _r6(ts)})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.decay｜用例｜合｜R-F04-151】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计、上下游 subscription_table
    逐流核对（signal.smoothed 消费者仅本体、signal.decayed 消费
    者仅 allocator）。
    """
    node = _node()
    assert node["type"] == "signal_decay"
    assert node["params"] == {"half_life": 10.0, "min_strength": 0.1}
    assert node["subscribe"] == ["signal.smoothed"]
    assert node["produce"] == ["signal.decayed"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["signal.smoothed"]
    assert body.produce == ["signal.decayed"]
    assert body.state == {"half_life": 10.0, "min_strength": 0.1, "ages": {},
                          "events": 0, "passed": 0}
    assert body.stats() == {"half_life": 10.0, "min_strength": 0.1, "tracked": 0,
                            "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["signal.smoothed"] == ["signal.decay"]
    assert table["signal.decayed"] == ["portfolio.strategy_allocator"]


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.decay｜用例｜正｜R-F04-151】40 帧自然流第二源逐位一致＋锚点。

    幂衰减独立复算，与引擎实际产出/ages（残留 side/since 逐键
    一致，含 ts 浮点痕迹）/stats、流计数四点核对。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_decay(graph, 10.0, 0.1)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.decayed")]
    assert outs == actual
    assert len(actual) == 44
    assert body.state["ages"] == state["ages"] == {
        "000001.SZ": {"side": "buy", "since": 7.200000000000003},
        "600519.SH": {"side": "buy", "since": 25.199999999999992},
        "000858.SZ": {"side": "sell", "since": 27.59999999999999},
        "600000.SH": {"side": "sell", "since": 27.59999999999999}}
    assert body.stats() == {"half_life": 10.0, "min_strength": 0.1, "tracked": 4,
                            "events": 44, "passed": 24}
    assert graph.pushed("signal.decayed") == 44
    assert actual[0] == {"id": "000001.SZ", "side": "buy", "strength": 1.0,
                         "age": 0.0, "half_life": 10.0, "as_of": 7.2}


def test_injection_decay_age_and_exit_threshold(make_graph):
    """【signal.decay｜用例｜正｜R-F04-151】注入逐事件衰减：批内 age 即时累计＋退出阈值。

    一批五事件：D1 buy@100（age 0）→buy@133（age 33，strength
    0.101532≥0.1 放行）→buy@134（age 34，0.094732<0.1 → exit）；
    D2 sell@200（新标的 age 0）→buy@201（翻转 age 归零）；ages
    残留 since 不前移（同 side 保持首见时刻）。
    """
    graph = make_graph()
    graph.run(10)
    for subject, payload, ts in (
        ("D1", {"id": "D1", "side": "buy"}, 100.0),
        ("D1", {"id": "D1", "side": "buy"}, 133.0),
        ("D1", {"id": "D1", "side": "buy"}, 134.0),
        ("D2", {"id": "D2", "side": "sell"}, 200.0),
        ("D2", {"id": "D2", "side": "buy"}, 201.0),
    ):
        graph.submit("signal.smoothed", "Evt", "signal.smoothed", subject,
                     payload, ts=ts)
    graph.run(1)
    body = graph.body(BODY_ID)
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.decayed")]
    assert outs == [
        {"id": "D1", "side": "buy", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 100.0},
        {"id": "D1", "side": "buy", "strength": 0.101532, "age": 33.0,
         "half_life": 10.0, "as_of": 133.0},
        {"id": "D1", "side": "exit", "strength": 0.094732, "age": 34.0,
         "half_life": 10.0, "as_of": 134.0},
        {"id": "D2", "side": "sell", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 200.0},
        {"id": "D2", "side": "buy", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 201.0},
    ]
    assert body.state["ages"] == {"D1": {"side": "buy", "since": 100.0},
                                  "D2": {"side": "buy", "since": 201.0}}
    assert body.state["events"] == 5
    state, recomputed = _recompute_decay(graph, 10.0, 0.1)
    assert recomputed == outs
    assert state["ages"] == body.state["ages"]


def test_injection_hold_passthrough(make_graph):
    """【signal.decay｜用例｜正｜R-F04-151】注入 hold：任意字符串 side 原样透传跟踪。

    帧 14 注入 H1 side=hold：与同帧自然批（000001.SZ 重述＋
    600519.SH 新标的）合批处理；H1 age 0、strength 1.0 → side
    原样输出 hold（非 exit 分支）；ages 记 hold/since。
    """
    graph = make_graph()
    graph.run(13)
    graph.submit("signal.smoothed", "Evt", "signal.smoothed", "H1",
                 {"id": "H1", "side": "hold"}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.decayed")]
    assert outs == [
        {"id": "000001.SZ", "side": "buy", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 7.2},
        {"id": "000001.SZ", "side": "buy", "strength": 0.846745, "age": 2.4,
         "half_life": 10.0, "as_of": 9.6},
        {"id": "600519.SH", "side": "sell", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 9.6},
        {"id": "H1", "side": "hold", "strength": 1.0, "age": 0.0,
         "half_life": 10.0, "as_of": 15.6},
    ]
    assert body.state["ages"] == {
        "000001.SZ": {"side": "buy", "since": 7.2},
        "600519.SH": {"side": "sell", "since": 9.6},
        "H1": {"side": "hold", "since": 15.6}}
    assert body.state["events"] == 4 and body.state["passed"] == 2


def test_variant_half1_min05_40f(make_graph):
    """【signal.decay｜用例｜合｜R-F04-151】变体 half_life=1/min=0.5 全图重算一致＋锚点。

    变体仅改本节点 DSL；快衰减高阈值下 44 事件第二源逐位一致；
    首末事件探针锚点（首 strength 1.0；末 age 15.6 → 2e-05 exit）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"half_life": 1.0, "min_strength": 0.5}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_decay(graph, 1.0, 0.5)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.decayed")]
    assert outs == actual
    assert len(actual) == 44
    assert body.state["ages"] == state["ages"]
    assert body.stats() == {"half_life": 1.0, "min_strength": 0.5, "tracked": 4,
                            "events": 44, "passed": 24}
    assert actual[0] == {"id": "000001.SZ", "side": "buy", "strength": 1.0,
                         "age": 0.0, "half_life": 1.0, "as_of": 7.2}
    assert actual[-1] == {"id": "600519.SH", "side": "exit", "strength": 2e-05,
                          "age": 15.6, "half_life": 1.0, "as_of": 40.8}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("params", [
    pytest.param({"half_life": "abc"}, id="half_life=str"),
    pytest.param({"half_life": "10.0"}, id="half_life=num_str"),
    pytest.param({"min_strength": "abc"}, id="min_strength=str"),
])
def test_factory_rejects_non_numeric(make_graph, params):
    """【signal.decay｜用例｜反｜R-F04-151】工厂前置拒绝非数值半衰期/失效阈值（×3）。"""
    with pytest.raises(ConfigError, match="半衰期/失效阈值必须是数值"):
        make_graph(dsl=dsl_variant(BODY_ID, params))


@pytest.mark.parametrize("params, fragment", [
    pytest.param({"half_life": 0}, "半衰期必须为正数", id="half_life=0"),
    pytest.param({"half_life": -5}, "半衰期必须为正数", id="half_life=-5"),
    pytest.param({"half_life": float("nan")}, "半衰期必须为正数", id="half_life=nan"),
    pytest.param({"min_strength": 0}, "失效强度阈值必须在", id="min_strength=0"),
    pytest.param({"min_strength": 1}, "失效强度阈值必须在", id="min_strength=1"),
    pytest.param({"min_strength": 1.5}, "失效强度阈值必须在", id="min_strength=1.5"),
    pytest.param({"min_strength": True}, "失效强度阈值必须在", id="min_strength=True"),
    pytest.param({"min_strength": float("nan")}, "失效强度阈值必须在", id="min_strength=nan"),
])
def test_class_gates_reject(make_graph, params, fragment):
    """【signal.decay｜用例｜反｜R-F04-151】类门限拒绝非正半衰期/失效阈值出开区间（×8）。

    半衰期必须为正（nan 比较亦拦）；失效强度阈值必须在 (0,1)
    开区间（bool True→1.0 同拦）。
    """
    with pytest.raises(ConfigError, match=fragment):
        make_graph(dsl=dsl_variant(BODY_ID, params))


@pytest.mark.parametrize("params, expected", [
    pytest.param({"half_life": None}, {"half_life": 10.0, "min_strength": 0.1},
                 id="half_life=None→10.0"),
    pytest.param({"min_strength": None}, {"half_life": 10.0, "min_strength": 0.1},
                 id="min_strength=None→0.1"),
])
def test_silent_and_default_accepts(make_graph, params, expected):
    """【signal.decay｜用例｜反-静默｜R-F04-151】params 显式 None 回退缺省（×2）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state == dict(expected, ages={}, events=0, passed=0)
    assert body.stats() == dict(expected, tracked=0, events=0, passed=0)


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.decay｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
