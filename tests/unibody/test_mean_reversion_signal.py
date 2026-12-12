# -*- coding: utf-8 -*-
"""signal.mean_reversion（均值回归信号 MeanReversionSignalBody）统一体完整测试——B05 signal 域 4/9。

r_specific：R-F04-147（F-SIG-5 均值回归信号：价格序列 → SignalEvent；
滚动窗口均值/标准差（总体口径）、z 偏离度超阈值反向交易；
零方差（std<=1e-12）不触发；|z|>=entry_z 严格比较）。

下游语境：signal.mean_reversion 流唯一订阅体 signal.conflict_resolver
（engine.subscription_table["signal.mean_reversion"] ==
["signal.conflict_resolver"]）——生产行为＋投递观测。

§1 真实配置：BUSINESS_DSL 实例节点 signal.mean_reversion（params
    {window 10, entry_z 1.5}，subscribe market.bar.aligned，
    produce signal.mean_reversion）。
§2 全系统上下文：真实 95 体图全量运行；market.bar.aligned 9 消费者
    （signal.mean_reversion 末位）；产出流下游 signal.conflict_resolver
    （G8 主路径接线）。
§3 功能面：DSL 实例与初态、下游接线后投递观测、40 帧自然流第二源复算
    （8 事件/4 标的/每标的 10 根满窗）、注入平价窗口零方差不触发、
    注入极端收盘（+30→sell z=3.0；-30→buy z=-3.0，总体口径
    独立手算复核）、window=5/entry_z=0.5 参数化变体、工厂窗口校验、
    偏离度阈值两级校验（工厂非正/类非有限）、静默接受
    （None→缺省、bool→1.0）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（总体方差、std<=1e-12 跳过、
|z|<entry_z 跳过、z>0 sell 否则 buy），从 trace 记录独立复算。
投递帧不规则，禁算术推算。
"""
import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "signal.mean_reversion"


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


def _recompute_mean_reversion(graph, window, entry_z):
    """第二源重算：滚动满窗总体均值/标准差 → z 偏离 → 反向信号。"""
    state = {"window": window, "entry_z": entry_z, "closes": {}, "events": 0, "passed": 0}
    outs = []
    for _, records in _batches(graph, "market.bar.aligned", BODY_ID, "market.bar.aligned"):
        for record in records:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("symbol") or record["subject"])
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            series = list(state["closes"].get(symbol, []))
            series.append(close)
            if len(series) > window:
                del series[:len(series) - window]
            state["closes"][symbol] = series
            if len(series) < window:
                continue
            mean = sum(series) / len(series)
            var = sum((v - mean) ** 2 for v in series) / len(series)
            std = var ** 0.5
            if std <= 1e-12:
                continue
            z = (close - mean) / std
            if abs(z) < entry_z:
                continue
            side = "sell" if z > 0 else "buy"
            state["events"] += 1
            outs.append({"id": symbol, "side": side, "z": _r6(z), "mean": _r6(mean),
                         "std": _r6(std), "close": _r6(close), "window": window,
                         "as_of": _r6(float(record["envelope"]["ts"]))})
        state["passed"] += 1
    return state, outs


# ---- §1/§2 DSL 实例与接线 ----

def test_dsl_instance_and_wiring(make_graph):
    """【signal.mean_reversion｜用例｜合｜R-F04-147】DSL 实例＋95 体图接线真实构造。

    节点 params/订阅/产出、体初态/统计、上下游 subscription_table
    逐流核对；产出流下游 signal.conflict_resolver（G8 主路径接线）。
    """
    node = _node()
    assert node["type"] == "mean_reversion_signal"
    assert node["params"] == {"window": 10, "entry_z": 1.5}
    assert node["subscribe"] == ["market.bar.aligned"]
    assert node["produce"] == ["signal.mean_reversion"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.subscribe == ["market.bar.aligned"]
    assert body.produce == ["signal.mean_reversion"]
    assert body.state == {"window": 10, "entry_z": 1.5, "closes": {}, "events": 0, "passed": 0}
    assert body.stats() == {"window": 10, "entry_z": 1.5, "symbols": 0, "events": 0, "passed": 0}

    table = graph.engine.subscription_table
    assert table["market.bar.aligned"] == [
        "clean.bar_validator", "clean.missing_value", "clean.outlier_detector",
        "clean.lookahead_checker", "clean.survivorship_adjuster", "factor.turnover",
        "factor.liquidity", "signal.timing", BODY_ID]
    assert table["signal.mean_reversion"] == ["signal.conflict_resolver"]


# ---- 下游投递观测 ----

def test_stream_delivery_observed(make_graph):
    """【signal.mean_reversion｜用例｜合｜R-F04-147】下游接线：订阅者在列仍全量产出可观测。

    40 帧 8 事件照常生产（events_of_body 全量＝体 state.events）、
    流计数 pushed=8；观测仅凭 trace/bus。
    """
    graph = make_graph()
    graph.run(40)
    assert graph.engine.subscription_table["signal.mean_reversion"] == [
        "signal.conflict_resolver"]
    records = graph.events_of_body(BODY_ID, "signal.mean_reversion")
    assert len(records) == 8
    assert graph.pushed("signal.mean_reversion") == 8
    assert graph.body(BODY_ID).state["events"] == 8


# ---- §3 功能面 ----

def test_natural_flow_second_source_40f(make_graph):
    """【signal.mean_reversion｜用例｜正｜R-F04-147】40 帧自然流第二源逐位一致。

    滚动满窗总体均值/标准差独立复算，与引擎实际产出/state
    （每标的 closes 满 10 窗）/stats、流计数四点核对。
    """
    graph = make_graph()
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_mean_reversion(graph, 10, 1.5)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.mean_reversion")]
    assert outs == actual
    assert len(actual) == 8
    assert sorted(body.state["closes"]) == sorted(state["closes"]) == [
        "000001.SZ", "000858.SZ", "600000.SH", "600519.SH"]
    assert all(len(series) == 10 for series in body.state["closes"].values())
    assert body.state["closes"] == state["closes"]
    assert body.stats() == {"window": 10, "entry_z": 1.5, "symbols": 4,
                            "events": 8, "passed": 18}
    assert graph.pushed("market.bar.aligned") == 72
    assert graph.pushed("signal.mean_reversion") == 8


def test_injection_flat_window_then_extreme(make_graph):
    """【signal.mean_reversion｜用例｜正｜R-F04-147】满窗平价零方差不触发；极端收盘反向。

    TEST.MR/TEST.MB 各注入 10 根 close=100：满窗但 std=0（<=1e-12）
    不触发；再注 TEST.MR close=130 → 窗 [100×9,130]，均值 103、
    总体 std 9、z=3.0 → sell；TEST.MB close=70（ts=70.0）→ 均值 97、
    std 9、z=-3.0 → buy；as_of 取事件 ts（非帧时钟）。
    """
    graph = make_graph()
    graph.run(8)
    bar = {"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0,
           "volume": 100, "ts": 9.6}
    for _ in range(10):
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "TEST.MR",
                     dict(bar, id="TEST.MR"), ts=9.6)
        graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "TEST.MB",
                     dict(bar, id="TEST.MB"), ts=9.6)
    graph.run(1)
    body = graph.body(BODY_ID)
    assert body.state["events"] == 0
    assert len(body.state["closes"]["TEST.MR"]) == 10
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "TEST.MR",
                 {"id": "TEST.MR", "open": 130, "high": 130, "low": 130, "close": 130,
                  "volume": 100, "ts": 10.8}, ts=10.8)
    graph.submit("market.bar.aligned", "Evt", "market.bar.aligned", "TEST.MB",
                 {"id": "TEST.MB", "open": 70, "high": 70, "low": 70, "close": 70,
                  "volume": 100, "ts": 70.0}, ts=70.0)
    graph.run(1)
    outs = [r["envelope"]["payload"]
            for r in graph.events_of_body(BODY_ID, "signal.mean_reversion")
            if str(r["envelope"]["payload"].get("id")).startswith("TEST.")]
    assert outs == [
        {"id": "TEST.MR", "side": "sell", "z": 3.0, "mean": 103.0, "std": 9.0,
         "close": 130.0, "window": 10, "as_of": 10.8},
        {"id": "TEST.MB", "side": "buy", "z": -3.0, "mean": 97.0, "std": 9.0,
         "close": 70.0, "window": 10, "as_of": 70.0},
    ]
    # 手算第二源复核（总体口径）：均值 (9*100+130)/10=103；方差 (9*9+27*27)/10=81
    assert body.state["closes"]["TEST.MR"] == [100.0] * 9 + [130.0]
    assert body.state["closes"]["TEST.MB"] == [100.0] * 9 + [70.0]
    state, recomputed = _recompute_mean_reversion(graph, 10, 1.5)
    assert [p for p in recomputed if str(p["id"]).startswith("TEST.")] == outs
    assert state["closes"] == body.state["closes"]


def test_variant_window5_entryz05_40f(make_graph):
    """【signal.mean_reversion｜用例｜合｜R-F04-147】变体 window=5/entry_z=0.5 全图重算一致。

    变体仅改本节点 DSL；短窗低阈大幅增加触发（8→41 事件），第二源
    逐位一致；首末事件探针锚点。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, {"window": 5, "entry_z": 0.5}))
    graph.run(40)
    body = graph.body(BODY_ID)
    state, outs = _recompute_mean_reversion(graph, 5, 0.5)
    actual = [r["envelope"]["payload"]
              for r in graph.events_of_body(BODY_ID, "signal.mean_reversion")]
    assert outs == actual
    assert len(actual) == 41
    assert body.state["closes"] == state["closes"]
    assert body.stats() == {"window": 5, "entry_z": 0.5, "symbols": 4,
                            "events": 41, "passed": 18}
    assert actual[0] == {"id": "000001.SZ", "side": "sell", "z": 1.165609,
                         "mean": 68.175824, "std": 40.127819, "close": 114.949169,
                         "window": 5, "as_of": 13.2}
    assert actual[-1] == {"id": "000858.SZ", "side": "buy", "z": -1.288183,
                          "mean": 76.421505, "std": 49.710357, "close": 12.385478,
                          "window": 5, "as_of": 43.2}


# ---- 工厂校验（反/静默） ----

@pytest.mark.parametrize("window", [
    pytest.param(0, id="window=0"),
    pytest.param(-1, id="window=-1"),
    pytest.param(10.0, id="window=10.0"),
    pytest.param("10", id="window=str"),
    pytest.param(True, id="window=True"),
])
def test_factory_rejects_invalid_window(make_graph, window):
    """【signal.mean_reversion｜用例｜反｜R-F04-147】工厂拒绝非正整数窗口（×5）。"""
    with pytest.raises(ConfigError, match="滚动窗口必须是正整数"):
        make_graph(dsl=dsl_variant(BODY_ID, {"window": window}))


@pytest.mark.parametrize("entry_z, fragment", [
    pytest.param(0, "偏离度阈值必须为正数", id="entry_z=0"),
    pytest.param(-1, "偏离度阈值必须为正数", id="entry_z=-1"),
    pytest.param("1.5", "偏离度阈值必须为正数", id="entry_z=str"),
    pytest.param(float("inf"), "偏离度阈值必须为正有限数", id="entry_z=inf"),
    pytest.param(float("nan"), "偏离度阈值必须为正有限数", id="entry_z=nan"),
])
def test_entry_z_two_level_gates(make_graph, entry_z, fragment):
    """【signal.mean_reversion｜用例｜反｜R-F04-147】偏离度阈值两级校验（×5）。

    工厂级拦截非正数（0/负/字符串）；数值 inf/nan 过工厂后由类构造
    门拦截「必须为正有限数」。
    """
    with pytest.raises(ConfigError, match=fragment):
        make_graph(dsl=dsl_variant(BODY_ID, {"entry_z": entry_z}))


@pytest.mark.parametrize("params, expected", [
    pytest.param({"window": None}, {"window": 10, "entry_z": 1.5}, id="window=None→10"),
    pytest.param({"entry_z": None}, {"window": 10, "entry_z": 1.5}, id="entry_z=None→1.5"),
    pytest.param({"entry_z": True}, {"window": 10, "entry_z": 1.0}, id="entry_z=True→1.0"),
])
def test_silent_and_default_accepts(make_graph, params, expected):
    """【signal.mean_reversion｜用例｜反-静默｜R-F04-147】None→缺省、bool→1.0 静默接受（×3）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params))
    body = graph.body(BODY_ID)
    assert body.state == dict(expected, closes={}, events=0, passed=0)
    assert body.stats() == dict(expected, symbols=0, events=0, passed=0)


# ---- 确定性 ----

def test_determinism_replay(make_graph):
    """【signal.mean_reversion｜用例｜合｜R-F01-071】同输入复跑全状态摘要一致（快照复放等价）。"""
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
