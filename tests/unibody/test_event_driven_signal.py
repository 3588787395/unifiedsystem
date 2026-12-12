# -*- coding: utf-8 -*-
"""signal.event_driven（事件驱动信号 EventDrivenSignalBody）统一体完整测试——B05 signal 域 3/9。

r_specific：R-F04-146（F-SIG-4 事件驱动信号：事件特征 → SignalEvent；
情绪/超预期双门限、冷却期防同事件重复触发——冷却边界
ts-previous < cooldown 抑制、== cooldown 放行）。

下游语境：signal.event_driven 流唯一订阅体 signal.conflict_resolver
（engine.subscription_table["signal.event_driven"] ==
["signal.conflict_resolver"]）——生产行为＋投递观测。

§1 真实配置：BUSINESS_DSL 实例节点 signal.event_driven（params
    {sentiment_threshold 0.3, surprise_threshold 1.0, cooldown 3.0}，
    subscribe feature.event，produce signal.event_driven）。
§2 全系统上下文：真实 95 体图全量运行；feature.event 2 消费者
    （feature.ml_inference/signal.event_driven）；
    产出流下游 signal.conflict_resolver（G8 主路径接线，
    bus.pushed 与 trace 仍全量可观测）。
§3 功能面：DSL 实例与初态、下游接线后投递观测、40 帧自然流第二源复算
    （27 事件/8 跟踪标的/last_fired 逐键一致）、净空帧注入触发矩阵
    （情绪门/超预期门/双双不足）＋冷却期边界（14.9 抑制、15.0 放行）、
    cooldown=10 参数化变体、工厂非数值前置校验、类门限校验
    （情绪/超预期非正、冷却负）、静默接受（bool→1.0、None→缺省）、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（双门限判定、逐事件冷却
检查——批内状态即时更新；trigger 取先满足的情绪门；side 取触发
量的符号），从 trace 记录独立复算。投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.event_driven"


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


def _recompute_event_driven(graph, s_gate, u_gate, cooldown):
    """第二源重算：双门限 + 逐事件冷却（last_fired 批内即时更新）。"""
    state = {"sentiment_threshold": s_gate, "surprise_threshold": u_gate,
             "cooldown": cooldown, "last_fired": {}, "events": 0, "passed": 0}
    outs = []
    for _, records in _batches(graph, "feature.event", BODY_ID, "feature.event"):
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["subject"])
            sentiment = float(payload.get("sentiment", 0.0) or 0.0)
            surprise = float(payload.get("surprise", 0.0) or 0.0)
            ts = float(record["envelope"]["ts"])
            if abs(sentiment) < s_gate and abs(surprise) < u_gate:
                continue
            previous = state["last_fired"].get(symbol)
            if previous is not None and ts - float(previous) < cooldown:
                continue
            if abs(sentiment) >= s_gate:
                trigger = "sentiment"
                side = "buy" if sentiment >= 0 else "sell"
            else:
                trigger = "surprise"
                side = "buy" if surprise >= 0 else "sell"
            state["last_fired"][symbol] = ts
            state["events"] += 1
            outs.append({"id": symbol, "side": side, "trigger": trigger,
                         "sentiment": _r6(sentiment), "surprise": _r6(surprise),
                         "cooldown": _r6(cooldown), "as_of": _r6(ts)})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.event_driven｜用例｜合｜R-F04-146】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计（tracked=0）、上下游
    subscription_table 逐流核对；产出流下游 signal.conflict_resolver
    （G8 主路径接线）。
    """
    node = _node()
    assert node["type"] == "event_driven_signal"
    assert node["params"] == {"sentiment_threshold": 0.3, "surprise_threshold": 1.0,
                              "cooldown": 3.0}
    assert node["subscribe"] == ["feature.event"]
    assert node["produce"] == ["signal.event_driven"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["feature.event"]
    assert body.produce == ["signal.event_driven"]
    assert body.state == {"sentiment_threshold": 0.3, "surprise_threshold": 1.0,
                          "cooldown": 3.0, "last_fired": {}, "events": 0, "passed": 0}
    assert body.stats() == {"sentiment_threshold": 0.3, "surprise_threshold": 1.0,
                            "cooldown": 3.0, "tracked": 0, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["feature.event"] == ["feature.ml_inference", BODY_ID]
    assert table["signal.event_driven"] == ["signal.conflict_resolver"]


# ---- 下游投递观测 ----

def test_stream_delivery_observed(make_graph):
    """【signal.event_driven｜用例｜合｜R-F04-146】下游接线：订阅者在列仍全量产出可观测。

    40 帧 27 事件照常生产（events_of_body 全量＝体 state.events）、
    流计数 pushed=27（bus 统计）；观测仅凭 trace/bus。
    """
    graph = make_graph()
    graph.run(40)
    assert graph.engine.subscription_table["signal.event_driven"] == [
        "signal.conflict_resolver"]
    records = graph.events_of_body(BODY_ID, "signal.event_driven")
    assert len(records) == 27
    assert graph.pushed("signal.event_driven") == 27
    assert graph.body(BODY_ID).state["events"] == 27


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.event_driven｜用例｜正｜R-F04-146】40 帧自然流第二源逐位一致＋锚点。

    双门限＋逐事件冷却独立复算，与引擎实际产出/last_fired（含
    ts 浮点累加痕迹逐键一致）/stats、流计数四点核对。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_event_driven(graph, 0.3, 1.0, 3.0)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.event_driven")]
    assert outs == actual
    assert len(actual) == 27
    assert body.state["last_fired"] == state["last_fired"] == {
        "000001.SZ": 40.80000000000001, "600519.SH": 40.80000000000001,
        "600000.SH": 20.399999999999995, "inflation": 32.39999999999999,
        "pmi": 33.599999999999994, "fx": 36.0, "rate": 38.400000000000006,
        "000858.SZ": 43.20000000000002}
    assert body.stats() == {"sentiment_threshold": 0.3, "surprise_threshold": 1.0,
                            "cooldown": 3.0, "tracked": 8, "events": 27, "passed": 18}
    assert graph.pushed("feature.event") == 113
    assert graph.pushed("signal.event_driven") == 27


def test_injection_trigger_matrix_and_cooldown(make_graph):
    """【signal.event_driven｜用例｜正｜R-F04-146】净空帧注入触发矩阵＋冷却期边界。

    T1 情绪正超门限→buy/sentiment；T2 情绪负→sell/sentiment；
    T3 情绪不足超预期正→buy/surprise；T4 超预期负→sell/surprise；
    T5 双双不足→不触发；T1 重发 14.9（差 2.9<3.0）抑制、
    15.0（差 3.0==cooldown）放行——冷却边界为严格小于。
    """
    graph = make_graph()
    graph.run(10)
    for subject, payload in (
        ("T1", {"id": "T1", "sentiment": 0.5, "surprise": 0.0}),
        ("T2", {"id": "T2", "sentiment": -0.5, "surprise": 0.0}),
        ("T3", {"id": "T3", "sentiment": 0.1, "surprise": 1.5}),
        ("T4", {"id": "T4", "sentiment": 0.1, "surprise": -1.5}),
        ("T5", {"id": "T5", "sentiment": 0.1, "surprise": 0.5}),
    ):
        graph.submit("feature.event", "Evt", "feature.event", subject, payload, ts=12.0)
    graph.run(1)

    def fired():
        return [r["envelope"]["payload"]
                for r in graph.events_of_body(BODY_ID, "signal.event_driven")
                if str(r["envelope"]["payload"].get("id")).startswith("T")]

    assert fired() == [
        {"id": "T1", "side": "buy", "trigger": "sentiment", "sentiment": 0.5,
         "surprise": 0.0, "cooldown": 3.0, "as_of": 12.0},
        {"id": "T2", "side": "sell", "trigger": "sentiment", "sentiment": -0.5,
         "surprise": 0.0, "cooldown": 3.0, "as_of": 12.0},
        {"id": "T3", "side": "buy", "trigger": "surprise", "sentiment": 0.1,
         "surprise": 1.5, "cooldown": 3.0, "as_of": 12.0},
        {"id": "T4", "side": "sell", "trigger": "surprise", "sentiment": 0.1,
         "surprise": -1.5, "cooldown": 3.0, "as_of": 12.0},
    ]
    graph.submit("feature.event", "Evt", "feature.event", "T1",
                 {"id": "T1", "sentiment": 0.5, "surprise": 0.0}, ts=14.9)
    graph.run(1)
    assert len(fired()) == 4
    graph.submit("feature.event", "Evt", "feature.event", "T1",
                 {"id": "T1", "sentiment": 0.5, "surprise": 0.0}, ts=15.0)
    graph.run(1)
    assert fired()[4] == {"id": "T1", "side": "buy", "trigger": "sentiment",
                          "sentiment": 0.5, "surprise": 0.0, "cooldown": 3.0,
                          "as_of": 15.0}
    assert graph.body(BODY_ID).state["last_fired"]["T1"] == 15.0


def test_variant_cooldown_10_40f(make_graph):
    """【signal.event_driven｜用例｜合｜R-F04-146】变体 cooldown=10 全图重算一致＋锚点。

    变体仅改本节点 DSL；冷却放宽后 27→14 事件（同标的重复触发
    被拉长冷却抑制），第二源逐位一致；首末事件探针锚点。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"cooldown": 10.0}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_event_driven(graph, 0.3, 1.0, 10.0)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.event_driven")]
    assert outs == actual
    assert len(actual) == 14
    assert body.state["last_fired"] == state["last_fired"]
    assert body.stats() == {"sentiment_threshold": 0.3, "surprise_threshold": 1.0,
                            "cooldown": 10.0, "tracked": 8, "events": 14, "passed": 18}
    assert actual[0] == {"id": "000001.SZ", "side": "buy", "trigger": "sentiment",
                         "sentiment": 0.534, "surprise": 0.0, "cooldown": 10.0,
                         "as_of": 2.4}
    assert actual[-1] == {"id": "000858.SZ", "side": "sell", "trigger": "sentiment",
                          "sentiment": -1.0, "surprise": 0.0, "cooldown": 10.0,
                          "as_of": 38.4}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("params", [
    pytest.param({"sentiment_threshold": "abc"}, id="s_gate=str"),
    pytest.param({"sentiment_threshold": "0.3"}, id="s_gate=num_str"),
    pytest.param({"surprise_threshold": "abc"}, id="u_gate=str"),
    pytest.param({"cooldown": "abc"}, id="cooldown=str"),
])
def test_factory_rejects_non_numeric(make_graph, params):
    """【signal.event_driven｜用例｜反｜R-F04-146】工厂前置拒绝非数值阈值/冷却（×4）。

    字符串（含数字字符串）非 int/float 即被拦截
    （ConfigError「阈值/冷却参数必须是数值」，报文含参数名与实值）。
    """
    with pytest.raises(ConfigError, match="阈值/冷却参数必须是数值"):
        make_graph(dsl=dsl_variant(BODY_ID, params))


@pytest.mark.parametrize("params, fragment", [
    pytest.param({"sentiment_threshold": 0}, "情绪阈值必须为正数", id="s_gate=0"),
    pytest.param({"sentiment_threshold": -0.5}, "情绪阈值必须为正数", id="s_gate=-0.5"),
    pytest.param({"sentiment_threshold": float("nan")}, "情绪阈值必须为正数", id="s_gate=nan"),
    pytest.param({"surprise_threshold": 0}, "超预期阈值必须为正数", id="u_gate=0"),
    pytest.param({"cooldown": -1}, "冷却期必须为非负数", id="cooldown=-1"),
])
def test_class_gates_reject(make_graph, params, fragment):
    """【signal.event_driven｜用例｜反｜R-F04-146】类门限拒绝非正阈值/负冷却（×5）。

    数值经工厂前置后由体构造门校验：情绪/超预期阈值必须为正
    （nan 比较 False 亦被拦）、冷却期必须非负。
    """
    with pytest.raises(ConfigError, match=fragment):
        make_graph(dsl=dsl_variant(BODY_ID, params))


@pytest.mark.parametrize("params, expected", [
    pytest.param({"sentiment_threshold": True},
                 {"sentiment_threshold": 1.0, "surprise_threshold": 1.0, "cooldown": 3.0},
                 id="s_gate=True→1.0"),
    pytest.param({"sentiment_threshold": None},
                 {"sentiment_threshold": 0.3, "surprise_threshold": 1.0, "cooldown": 3.0},
                 id="s_gate=None→0.3"),
    pytest.param({"surprise_threshold": None},
                 {"sentiment_threshold": 0.3, "surprise_threshold": 1.0, "cooldown": 3.0},
                 id="u_gate=None→1.0"),
    pytest.param({"cooldown": None},
                 {"sentiment_threshold": 0.3, "surprise_threshold": 1.0, "cooldown": 3.0},
                 id="cooldown=None→3.0"),
])
def test_silent_and_default_accepts(make_graph, params, expected):
    """【signal.event_driven｜用例｜反-静默｜R-F04-146】bool→1.0 静默、None→缺省（×4）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    for key, value in expected.items():
        assert body.state[key] == value
    assert body.stats()["tracked"] == 0


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.event_driven｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
