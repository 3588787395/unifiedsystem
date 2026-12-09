# -*- coding: utf-8 -*-
"""signal.timing（择时信号 TimingSignalBody）统一体完整测试——B05 signal 域 2/9。

r_specific：R-F04-145（F-SIG-3 择时信号：宏观/市场状态/技术指标输入
→ SignalEvent（加仓/减仓/空仓）；宏观 pmi 偏离 50 定多空、指数对
SMA 定市场偏向、两者合计定 action；pmi 恰为 50 时宏观中性）。

§1 真实配置：BUSINESS_DSL 实例节点 signal.timing（params {window 5}，
    subscribe [data.macro, market.bar.aligned]，produce signal.timing）。
§2 全系统上下文：真实 94 体图全量运行；data.macro 3 消费者
    （data.snapshotter/feature.event/signal.timing）、
    market.bar.aligned 9 消费者（含 signal.timing）；
    signal.timing 唯一下游 signal.conflict_resolver。
§3 功能面：DSL 实例与初态、40 帧自然流双流合并第二源复算（18 事件/
    closes 窗口/latest_pmi）、26 帧动作序列锚点、净空帧注入 pmi=50
    宏观中性（下帧消费）、注入 close<=0 跳过、window=3 参数化变体、
    工厂窗口校验（0/负/浮点/字符串/bool）、显式 None 回退缺省、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（批重建按投递帧分组、
同帧按流注册序 [market.bar.aligned 先于 data.macro] 合并；close<=0
跳过；ts 取批内最后未跳过事件），从 trace 记录独立复算，
不 import 公式族。投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.timing"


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


def _recompute_timing(graph, window):
    """第二源重算：宏观 pmi 最新值＋指数对 SMA，合计偏决定 action。"""
    state = {"window": window, "latest_pmi": None, "closes": [], "events": 0, "passed": 0}
    outs = []
    spec = [("market.bar.aligned", BODY_ID, "market.bar.aligned"),
            ("data.macro", BODY_ID, "data.macro")]
    for _, stream, records in _merged_batches(graph, spec):
        if stream == "data.macro":
            for record in records:
                payload = record["envelope"]["payload"]
                if str(payload.get("indicator") or record["subject"]) == "pmi":
                    state["latest_pmi"] = float(payload.get("value", 0.0) or 0.0)
            state["passed"] += 1
            continue
        index = None
        count = 0
        ts = None
        for record in records:
            payload = record["envelope"]["payload"]
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            index = close if index is None else index + close
            count += 1
            ts = float(record["envelope"]["ts"])
        if index is None:
            state["passed"] += 1
            continue
        average = index / count
        state["closes"].append(average)
        if len(state["closes"]) > window:
            del state["closes"][:len(state["closes"]) - window]
        pmi = state["latest_pmi"]
        macro_bias = 0
        if pmi is not None:
            macro_bias = 1 if float(pmi) > 50.0 else (-1 if float(pmi) < 50.0 else 0)
        sma = sum(state["closes"]) / len(state["closes"])
        market_bias = 0
        if len(state["closes"]) >= window:
            market_bias = 1 if average > sma else (-1 if average < sma else 0)
        total = macro_bias + market_bias
        action = "add" if total > 0 else ("reduce" if total < 0 else "flat")
        state["events"] += 1
        outs.append({"id": "timing", "action": action, "macro_bias": macro_bias,
                     "market_bias": market_bias, "index": _r6(average), "sma": _r6(sma),
                     "window": window, "as_of": _r6(ts)})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.timing｜用例｜合｜R-F04-145】DSL 实例＋94 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计、上下游 subscription_table
    逐流核对（data.macro 3 消费者、market.bar.aligned 9 消费者、
    signal.timing 唯一下游 conflict_resolver）。
    """
    node = _node()
    assert node["type"] == "timing_signal"
    assert node["params"] == {"window": 5}
    assert node["subscribe"] == ["data.macro", "market.bar.aligned"]
    assert node["produce"] == ["signal.timing"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["data.macro", "market.bar.aligned"]
    assert body.produce == ["signal.timing"]
    assert body.state == {"window": 5, "latest_pmi": None, "closes": [],
                          "events": 0, "passed": 0}
    assert body.stats() == {"window": 5, "latest_pmi": None, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["data.macro"] == ["data.snapshotter", "feature.event", BODY_ID]
    assert table["market.bar.aligned"] == [
        "clean.bar_validator", "clean.missing_value", "clean.outlier_detector",
        "clean.lookahead_checker", "clean.survivorship_adjuster", "factor.turnover",
        "factor.liquidity", BODY_ID, "signal.mean_reversion"]
    assert table["signal.timing"] == ["signal.conflict_resolver"]


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.timing｜用例｜正｜R-F04-145】40 帧双流合并第二源逐位一致＋锚点。

    macro（pmi 最新值）与 aligned（指数对 SMA）按投递帧合并独立复算，
    与引擎实际产出/state（closes 窗口、latest_pmi）/stats、流计数
    四点核对；首事件锚点（flat，macro_bias 0——pmi 未消费先出指数）。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_timing(graph, 5)

    actual = [r["envelope"]["payload"] for r in graph.events_of_body(BODY_ID, "signal.timing")]
    assert outs == actual
    assert len(actual) == 18
    assert body.state["closes"] == state["closes"] == [
        87.40685425, 44.9013075, 70.80854275, 92.22140225, 74.48756425]
    assert body.state["latest_pmi"] == 50.884
    assert body.state["events"] == 18 and body.state["passed"] == 37
    assert body.stats() == {"window": 5, "latest_pmi": 50.884, "events": 18, "passed": 37}
    assert graph.pushed("signal.timing") == 18
    assert graph.pushed("data.macro") == 19
    assert graph.pushed("market.bar.aligned") == 72

    assert actual[0] == {"id": "timing", "action": "flat", "macro_bias": 0,
                         "market_bias": 0, "index": 73.993011, "sma": 73.993011,
                         "window": 5, "as_of": 2.4}
    assert all(payload["id"] == "timing" for payload in actual)


def test_natural_action_sequence_26f(make_graph):
    """【signal.timing｜用例｜正｜R-F04-145】26 帧动作序列锚点（flat→add 期→flat 期）。

    探针标定：10 事件投递帧 [7,9,11,13,16,18,20,22,24,26]，
    动作 [flat,add×5,flat×4]——pmi>50 多头期与指数/SMA 拉锯的
    真实组合；每帧恰一事件（一 aligned 批一产出）。as_of 序列
    [2.4,…,25.2] 探针标定（投递帧×1.2−6.0；iter16 处跳 3.6：
    14/15 帧无 aligned 批）。
    """
    graph = make_graph()
    graph.run(26)
    records = graph.events_of_body(BODY_ID, "signal.timing")
    assert [int(r["iteration"]) for r in records] == [7, 9, 11, 13, 16, 18, 20, 22, 24, 26]
    assert [r["envelope"]["payload"]["action"] for r in records] == [
        "flat", "add", "add", "add", "add", "add", "flat", "flat", "flat", "flat"]
    assert [r["envelope"]["payload"]["as_of"] for r in records] == [
        2.4, 4.8, 7.2, 9.6, 13.2, 15.6, 18.0, 20.4, 22.8, 25.2]
    assert graph.body(BODY_ID).stats() == {"window": 5, "latest_pmi": 50.868,
                                           "events": 10, "passed": 21}


def test_injection_macro_pmi_boundary(make_graph):
    """【signal.timing｜用例｜正｜R-F04-145】净空帧注入 pmi=50 恰中性，下帧消费生效。

    帧 14 注入 pmi 50.0：latest_pmi 更新、零产出（macro 批不产事件）；
    帧 15 aligned 批消费 → macro_bias 0（pmi==50 非严格大于），
    market_bias 1 → action add；事件 payload 探针锚点全量核对。
    帧 15 尾随自然 pmi 51.44 覆盖 latest_pmi——边界效果已在第
    5 事件 macro_bias=0 中观测，终值按探针标定 51.44。
    """
    graph = make_graph()
    graph.run(13)
    graph.submit("data.macro", "Evt", "data.macro", "pmi",
                 {"indicator": "pmi", "value": 50.0}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.state["latest_pmi"] == 50.0
    assert body.state["events"] == 4 and body.state["passed"] == 10
    graph.run(1)
    records = graph.events_of_body(BODY_ID, "signal.timing")
    assert len(records) == 5
    assert records[-1]["envelope"]["payload"] == {
        "id": "timing", "action": "add", "macro_bias": 0, "market_bias": 1,
        "index": 105.894254, "sma": 87.343436, "window": 5, "as_of": 13.2}
    state, outs = _recompute_timing(graph, 5)
    assert outs == [r["envelope"]["payload"] for r in records]
    assert state["latest_pmi"] == 51.44 and state["events"] == 5


def test_injection_zero_close_skipped(make_graph):
    """【signal.timing｜用例｜正｜R-F04-145】注入 close<=0 整条跳过（不进指数/SMA）。

    帧 14 注入 Z0（close 0，跳过）＋Z1（close 200）：index 仅 Z1；
    closes 追加 200 满 5 窗口；pmi 50.608 → macro_bias 1；
    avg 200 > sma → market_bias 1 → add；as_of 取批内最后未跳过 ts。
    """
    graph = make_graph()
    graph.run(13)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "Z0",
                 {"id": "Z0", "close": 0.0, "ts": 15.6}, ts=15.6)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "Z1",
                 {"id": "Z1", "close": 200.0, "ts": 15.6}, ts=15.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.state["closes"] == [73.99301125, 69.9362485, 117.79729175,
                                    69.096374, 200.0]
    records = graph.events_of_body(BODY_ID, "signal.timing")
    assert records[-1]["envelope"]["payload"] == {
        "id": "timing", "action": "add", "macro_bias": 1, "market_bias": 1,
        "index": 200.0, "sma": 106.164585, "window": 5, "as_of": 15.6}
    state, outs = _recompute_timing(graph, 5)
    assert outs == [r["envelope"]["payload"] for r in records]
    assert state["closes"] == body.state["closes"]


def test_variant_window_3_40f(make_graph):
    """【signal.timing｜用例｜合｜R-F04-145】变体 window=3 全图重算一致＋锚点。

    变体仅改本节点 DSL；18 事件第二源逐位一致；首末事件探针锚点
    （首 flat macro_bias 0；末 flat macro_bias 1 market_bias -1）。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"window": 3}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_timing(graph, 3)
    actual = [r["envelope"]["payload"] for r in graph.events_of_body(BODY_ID, "signal.timing")]
    assert outs == actual
    assert len(actual) == 18
    assert body.state["closes"] == state["closes"]
    assert body.stats() == {"window": 3, "latest_pmi": 50.884, "events": 18, "passed": 37}
    assert actual[0] == {"id": "timing", "action": "flat", "macro_bias": 0,
                         "market_bias": 0, "index": 73.993011, "sma": 73.993011,
                         "window": 3, "as_of": 2.4}
    assert actual[-1] == {"id": "timing", "action": "flat", "macro_bias": 1,
                          "market_bias": -1, "index": 74.487564, "sma": 79.172503,
                          "window": 3, "as_of": 43.2}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("window", [
    pytest.param(0, id="window=0"),
    pytest.param(-2, id="window=-2"),
    pytest.param(5.0, id="window=5.0"),
    pytest.param("5", id="window=str"),
    pytest.param(True, id="window=True"),
])
def test_factory_rejects_invalid_window(make_graph, window):
    """【signal.timing｜用例｜反｜R-F04-145】工厂拒绝非正整数窗口（×5）。

    0/负整数/浮点/字符串/bool 均被真实装配前置校验拦截
    （ConfigError「SMA 窗口必须是正整数」，报文含体 id 与实际值）。
    """
    with pytest.raises(ConfigError, match="SMA 窗口必须是正整数"):
        make_graph(dsl=dsl_variant(BODY_ID, {"window": window}))


@pytest.mark.parametrize("params, expected_window", [
    pytest.param({"window": None}, 5, id="window=None→5"),
])
def test_factory_none_falls_back(make_graph, params, expected_window):
    """【signal.timing｜用例｜反-静默｜R-F04-145】params 显式 None 回退缺省 window=5。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state == {"window": expected_window, "latest_pmi": None,
                          "closes": [], "events": 0, "passed": 0}
    assert body.stats() == {"window": expected_window, "latest_pmi": None,
                            "events": 0, "passed": 0}


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.timing｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
