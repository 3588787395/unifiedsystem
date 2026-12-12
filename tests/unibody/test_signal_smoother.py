# -*- coding: utf-8 -*-
"""signal.smoother（信号平滑 SignalSmootherBody）统一体完整测试——B05 signal 域 5/9。

r_specific：R-F04-149（F-SIG-7 信号平滑：原始信号 → 平滑后信号；
滚动窗口多数票（buy/sell 计数，平票不发），窗口外 side（如 hold）
不进历史；score 原样透传）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.smoother（params
    {window 3}，subscribe signal.ranking，produce signal.smoothed）。
§2 全系统上下文：真实 95 体图全量运行；signal.ranking 3 消费者
    （signal.smoother/signal.conflict_resolver/view.dynamic_graph）；
    signal.smoothed 唯一下游 signal.decay。
§3 功能面：DSL 实例与初态、40 帧自然流第二源复算（46 事件/
    8 标的/窗口残留历史）、注入 hold 不进历史、注入同标的连续
    五侧滑动窗（buy,buy,sell,sell,buy → buy,sell,sell 三产出，
    平票抑制）、window=2 平票全抑制、window=2 自然流变体、
    工厂窗口校验（0/负/浮点/字符串/bool）、显式 None 回退缺省、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（side 非买/卖跳过、窗口
裁剪、buy>sell→buy、平票跳过、score 透传），从 trace 记录独立
复算。投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.smoother"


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


def _recompute_smoother(graph, window):
    """第二源重算：滚动多数票平滑（平票不发，hold 等不入窗）。"""
    state = {"window": window, "history": {}, "events": 0, "passed": 0}
    outs = []
    for _, records in _batches(graph, "signal.ranking", BODY_ID, "signal.ranking"):
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["subject"])
            side = str(payload.get("side", "buy"))
            if side not in ("buy", "sell"):
                continue
            series = list(state["history"].get(symbol, []))
            series.append(side)
            if len(series) > window:
                del series[:len(series) - window]
            state["history"][symbol] = series
            if len(series) < window:
                continue
            buys = sum(1 for v in series if v == "buy")
            sells = len(series) - buys
            if buys == sells:
                continue
            smoothed = "buy" if buys > sells else "sell"
            state["events"] += 1
            outs.append({"id": symbol, "side": smoothed, "window": window,
                         "votes": {"buy": buys, "sell": sells},
                         "score": payload.get("score"),
                         "as_of": _r6(float(record["envelope"]["ts"]))})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.smoother｜用例｜合｜R-F04-149】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计、上下游 subscription_table
    逐流核对（上游 3 消费者共享流，下游唯一 decay）。
    """
    node = _node()
    assert node["type"] == "signal_smoother"
    assert node["params"] == {"window": 3}
    assert node["subscribe"] == ["signal.ranking"]
    assert node["produce"] == ["signal.smoothed"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["signal.ranking"]
    assert body.produce == ["signal.smoothed"]
    assert body.state == {"window": 3, "history": {}, "events": 0, "passed": 0}
    assert body.stats() == {"window": 3, "tracked": 0, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["signal.ranking"] == [BODY_ID, "signal.conflict_resolver",
                                       "view.dynamic_graph"]
    assert table["signal.smoothed"] == ["signal.decay"]


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.smoother｜用例｜正｜R-F04-149】40 帧自然流第二源逐位一致＋锚点。

    滚动多数票独立复算，与引擎实际产出/history（窗口残留逐标的
    一致）/stats、流计数四点核对。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_smoother(graph, 3)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.smoothed")]
    assert outs == actual
    assert len(actual) == 46
    assert body.state["history"] == state["history"] == {
        "000001.SZ": ["buy", "buy", "buy"], "600519.SH": ["buy", "buy", "sell"],
        "000858.SZ": ["sell", "sell", "buy"], "inflation": ["buy", "sell"],
        "600000.SH": ["sell", "sell", "sell"], "fx": ["sell", "buy"],
        "pmi": ["sell"], "rate": ["sell"]}
    assert body.stats() == {"window": 3, "tracked": 8, "events": 46, "passed": 27}
    assert graph.pushed("signal.smoothed") == 46
    assert graph.pushed("signal.ranking") == 62


def test_injection_hold_not_tracked(make_graph):
    """【signal.smoother｜用例｜正｜R-F04-149】注入 hold：不进历史、不产出、批仍计数。

    帧 11 注入 H1 side=hold：与同帧自然批（000001.SZ 第三票满窗＋
    000858.SZ 首票）合批处理；H1 不进历史、不产出；自然产出照常
    （000001.SZ buy(3,0)），H1 键不存在。
    """
    graph = make_graph()
    graph.run(10)
    graph.submit("signal.ranking", "Evt", "signal.ranking", "H1",
                 {"id": "H1", "side": "hold", "score": 1.0}, ts=12.0)
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.state["history"] == {
        "000001.SZ": ["buy", "buy", "buy"], "600519.SH": ["sell", "sell"],
        "000858.SZ": ["sell"]}
    assert "H1" not in body.state["history"]
    assert body.state["events"] == 1
    assert body.state["passed"] == 3
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.smoothed")]
    assert outs == [{"id": "000001.SZ", "side": "buy", "window": 3,
                     "votes": {"buy": 3, "sell": 0},
                     "score": 0.1068, "as_of": 7.2}]


def test_injection_sliding_window_votes(make_graph):
    """【signal.smoother｜用例｜正｜R-F04-149】同标的连续五侧滑动窗三产出（窗口滑动）。

    S1 依次 buy,buy,sell,sell,buy（逐帧注入 ts=13.0）：窗满后产出
    buy(2,1)→sell(1,2)→sell(1,2)，score 透传 2.0；首两笔未满窗
    不产出；窗残留 ['sell','sell','buy']。
    """
    graph = make_graph()
    graph.run(10)
    for side in ("buy", "buy", "sell", "sell", "buy"):
        graph.submit("signal.ranking", "Evt", "signal.ranking", "S1",
                     {"id": "S1", "side": side, "score": 2.0}, ts=13.0)
        graph.run(1)
    body = graph.body(BODY_ID)
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.smoothed")
            if r["envelope"]["payload"].get("id") == "S1"]
    assert outs == [
        {"id": "S1", "side": "buy", "window": 3, "votes": {"buy": 2, "sell": 1},
         "score": 2.0, "as_of": 13.0},
        {"id": "S1", "side": "sell", "window": 3, "votes": {"buy": 1, "sell": 2},
         "score": 2.0, "as_of": 13.0},
        {"id": "S1", "side": "sell", "window": 3, "votes": {"buy": 1, "sell": 2},
         "score": 2.0, "as_of": 13.0},
    ]
    assert body.state["history"]["S1"] == ["sell", "sell", "buy"]
    assert body.state["events"] == 6


def test_injection_window2_double_tie_suppressed(make_graph):
    """【signal.smoother｜用例｜正｜R-F04-149】window=2 平票（buy,sell / sell,buy）全抑制。

    变体仅改本节点 DSL；W1 buy→sell（平票）→ buy（再平票）：
    W1 零产出，历史照常滑动 ['sell','buy']；同窗自然流照常产出
    （W1 之外三事件），互不干扰。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"window": 2}))
    graph.run(10)
    graph.submit("signal.ranking", "Evt", "signal.ranking", "W1",
                 {"id": "W1", "side": "buy"}, ts=12.0)
    graph.submit("signal.ranking", "Evt", "signal.ranking", "W1",
                 {"id": "W1", "side": "sell"}, ts=12.0)
    graph.run(1)
    graph.submit("signal.ranking", "Evt", "signal.ranking", "W1",
                 {"id": "W1", "side": "buy"}, ts=13.0)
    graph.run(1)
    body = graph.body(BODY_ID)
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.smoothed")]
    assert outs == [
        {"id": "000001.SZ", "side": "buy", "window": 2,
         "votes": {"buy": 2, "sell": 0}, "score": 0.1, "as_of": 4.8},
        {"id": "600519.SH", "side": "sell", "window": 2,
         "votes": {"buy": 0, "sell": 2}, "score": -0.1406, "as_of": 4.8},
        {"id": "000001.SZ", "side": "buy", "window": 2,
         "votes": {"buy": 2, "sell": 0}, "score": 0.1068, "as_of": 7.2},
    ]
    assert [o for o in outs if o.get("id") == "W1"] == []
    assert body.state["history"] == {
        "000001.SZ": ["buy", "buy"], "600519.SH": ["sell", "sell"],
        "000858.SZ": ["sell"], "W1": ["sell", "buy"]}
    assert body.state["events"] == 3
    assert body.state["passed"] == 4


def test_variant_window2_natural_40f(make_graph):
    """【signal.smoother｜用例｜合｜R-F04-149】变体 window=2 自然流重算一致＋锚点。

    变体仅改本节点 DSL；短窗 46→37 事件，第二源逐位一致；
    首末事件探针锚点（满票 buy(2,0)/sell(0,2)）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"window": 2}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_smoother(graph, 2)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.smoothed")]
    assert outs == actual
    assert len(actual) == 37
    assert body.state["history"] == state["history"]
    assert body.stats() == {"window": 2, "tracked": 8, "events": 37, "passed": 27}
    assert actual[0] == {"id": "000001.SZ", "side": "buy", "window": 2,
                         "votes": {"buy": 2, "sell": 0}, "score": 0.1, "as_of": 4.8}
    assert actual[-1] == {"id": "600000.SH", "side": "sell", "window": 2,
                          "votes": {"buy": 0, "sell": 2}, "score": -1.255857,
                          "as_of": 38.4}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("window", [
    pytest.param(0, id="window=0"),
    pytest.param(-1, id="window=-1"),
    pytest.param(3.0, id="window=3.0"),
    pytest.param("3", id="window=str"),
    pytest.param(True, id="window=True"),
])
def test_factory_rejects_invalid_window(make_graph, window):
    """【signal.smoother｜用例｜反｜R-F04-149】工厂拒绝非正整数窗口（×5）。"""
    with pytest.raises(ConfigError, match="平滑窗口必须是正整数"):
        make_graph(dsl=dsl_variant(BODY_ID, {"window": window}))


@pytest.mark.parametrize("params, expected_window", [
    pytest.param({"window": None}, 3, id="window=None→3"),
])
def test_factory_none_falls_back(make_graph, params, expected_window):
    """【signal.smoother｜用例｜反-静默｜R-F04-149】params 显式 None 回退缺省 window=3。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state == {"window": expected_window, "history": {}, "events": 0, "passed": 0}
    assert body.stats() == {"window": expected_window, "tracked": 0, "events": 0, "passed": 0}


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.smoother｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
