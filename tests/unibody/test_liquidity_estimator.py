# -*- coding: utf-8 -*-
"""factor.liquidity（流动性估计）统一体完整测试——B04 factor 域。

r_specific：R-F04-139（流动性估计：Amihud＝|收益|/成交额、换手率＝
成交量/流通股本、价差代理＝(high-low)/close 三指标独立滚动均值、
None 不入窗口、首条无前收盘 amihud=None、股本未到 turnover=None）。

§1 真实配置：BUSINESS_DSL 节点 factor.liquidity（params {window 5}，
    subscribe [market.bar.aligned, data.fundamental]，produce
    factor.liquidity；无消费者＝悬空流）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）——对齐批
    28 批@60f（ts=2.4k 精确）、基本面批每 2 帧一股本恒定 4 标的；
    payload window 为常量 5（非序列长度）；round 在均值后（序列存原始
    全精度值）。
§3 功能面：DSL 实例与初态、股本预载+首批探针常数、次批 amihud
    激活、34 帧中程状态锚定、window=2 变体、仅订阅 aligned 的
    turnover=None 旁路变体、窗口校验（反）、60 帧长跑全量第二源、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（_roll None 旁路+定长截断+
均值、amihud/turnover/spread 原始值入序列、payload 六位 round、
passed 每帧×流 +1）从对齐/基本面记录（status=processed，按
（投递帧,流注册序,seq）分派序）独立复算；绝不 import 引擎或族库求期望。
"""

import pytest

from bodies.business import LiquidityEstimatorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "factor.liquidity"
WINDOW = 5
SUBSCRIBES = ["market.bar.aligned", "data.fundamental"]

FLOAT_SHARES = {  # 基本面批股本恒定（探针标定）
    "000001.SZ": 109120000.0, "000858.SZ": 1056640000.0,
    "600000.SH": 373440000.0, "600519.SH": 907680000.0,
}
SYMBOLS = set(FLOAT_SHARES)

# 流注册序（引擎帧内分派序）：aligned(9) → fundamental(15)
_STREAM_INDEX = {s["name"]: i for i, s in enumerate(BUSINESS_DSL["streams"])}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _roll(series, value, window):
    """第二源镜像：None 只取均值不入列；非 None 入列、定长截断、均值。"""
    if value is None:
        return (sum(series) / len(series)) if series else None
    series.append(float(value))
    if len(series) > window:
        del series[: len(series) - window]
    return sum(series) / len(series)


def _liquidity_replay(graph, window=WINDOW, subscribes=SUBSCRIBES):
    """第二源：按引擎分派序独立复算全部 factor.liquidity 事件与终态。

    序列存原始全精度值；payload 均值后六位 round；payload window 为
    常量；passed 每次 _run 调用（帧×流）+1。
    """
    records = []
    for kind in subscribes:
        records.extend(
            r for r in graph.trace_events(kind=kind) if r["status"] == "processed"
        )
    groups = {}
    for record in records:
        groups.setdefault((record["iteration"], record["kind"]), []).append(record)
    state = {
        "window": window, "prev_close": {}, "float_shares": {},
        "amihud": {}, "turnover": {}, "spread": {},
        "events": 0, "passed": 0,
    }
    expected = []
    for frame, kind in sorted(groups, key=lambda g: (g[0], _STREAM_INDEX[g[1]])):
        for record in groups[(frame, kind)]:
            payload = record["envelope"]["payload"]
            if kind == "data.fundamental":
                symbol = str(payload.get("id") or record["subject"])
                shares = payload.get("float_shares")
                if shares is not None and float(shares) > 0.0:
                    state["float_shares"][symbol] = float(shares)
                continue
            # market.bar.aligned
            symbol = str(
                payload.get("symbol") or payload.get("id") or record["subject"]
            )
            close = float(payload.get("close", 0.0) or 0.0)
            high = float(payload.get("high", close) or 0.0)
            low = float(payload.get("low", close) or 0.0)
            volume = float(payload.get("volume", 0.0) or 0.0)
            prev = state["prev_close"].get(symbol)
            state["prev_close"][symbol] = close  # 无条件更新前收盘
            amihud = None
            if prev is not None and prev > 0.0 and close > 0.0 and volume * close > 0.0:
                amihud = abs(close / prev - 1.0) / (volume * close)
            turnover = None
            shares = float(state["float_shares"].get(symbol, 0.0) or 0.0)
            if shares > 0.0:
                turnover = volume / shares
            spread = None
            if close > 0.0:
                spread = (high - low) / close
            avg_amihud = _roll(state["amihud"].setdefault(symbol, []), amihud, window)
            avg_turnover = _roll(
                state["turnover"].setdefault(symbol, []), turnover, window
            )
            avg_spread = _roll(state["spread"].setdefault(symbol, []), spread, window)
            state["events"] += 1
            expected.append({
                "payload": {
                    "id": symbol,
                    "amihud": None if avg_amihud is None else _r(avg_amihud),
                    "turnover": None if avg_turnover is None else _r(avg_turnover),
                    "spread": None if avg_spread is None else _r(avg_spread),
                    "window": window,
                    "as_of": _r(float(record["envelope"]["ts"])),
                },
                "subject": symbol,
                "ts": float(record["envelope"]["ts"]),
            })
        state["passed"] += 1
    return expected, state


def _assert_events_match(graph, expected):
    """实际 factor.liquidity 事件与第二源期望逐位对账（悬空流）。"""
    actual = graph.events_of_body(BODY_ID, "factor.liquidity")
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        assert record["envelope"]["payload"] == want["payload"]
        assert record["subject"] == want["subject"]
        assert record["envelope"]["ts"] == want["ts"]
        assert record["envelope"]["meta"] == {"body": BODY_ID}
        assert record["kind"] == "factor.liquidity"
    return actual


def test_dsl_instance_and_wiring(full_graph):
    """【factor.liquidity｜DSL 实例与初态｜正｜R-F04-139】

    真实配置实例：params {window 5}、subscribe [aligned, fundamental]、
    produce factor.liquidity（悬空无订阅者）；初态九键零空；stats 零；
    out_kinds=[factor.liquidity]。
    """
    node = _node()
    assert node["type"] == "liquidity_estimator"
    assert node["params"] == {"window": 5}
    assert node["subscribe"] == SUBSCRIBES
    assert node["produce"] == ["factor.liquidity"]
    graph = full_graph
    body = graph.body(BODY_ID)
    assert isinstance(body, LiquidityEstimatorBody)
    assert body.window == 5
    assert body.out_kinds == ["factor.liquidity"]
    assert body.state == {
        "window": 5, "prev_close": {}, "float_shares": {},
        "amihud": {}, "turnover": {}, "spread": {},
        "events": 0, "passed": 0,
    }
    assert body.stats() == {
        "window": 5, "symbols": 0, "float_shares": 0,
        "events": 0, "passed": 0,
    }
    assert not graph.engine.subscription_table.get("factor.liquidity")


def test_preload_and_first_batch_probe(full_graph):
    """【factor.liquidity｜股本预载与首批探针常数｜正｜R-F04-139】

    7 帧：基本面 @4/@6 预载股本（4 标的恒定）；首个对齐批 @6 → 4 事件，
    首批无前收盘 amihud=None、换手率/价差单值即均值；探针常数
    000001.SZ {turnover 8e-05, spread 0.008566}、000858.SZ
    {turnover 6e-06, spread 0.008823}；passed=3（帧×流）。
    """
    graph = full_graph
    graph.run(7)
    expected, mirror = _liquidity_replay(graph)
    assert len(expected) == 4
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["float_shares"] == FLOAT_SHARES
    assert set(body.state["prev_close"]) == SYMBOLS
    assert all(v == [] for v in body.state["amihud"].values())  # None 未入列
    assert all(len(v) == 1 for v in body.state["turnover"].values())
    assert all(len(v) == 1 for v in body.state["spread"].values())
    first = {r["subject"]: r["envelope"]["payload"] for r in events}
    assert first["000001.SZ"] == {
        "id": "000001.SZ", "amihud": None, "turnover": 8e-05,
        "spread": 0.008566, "window": 5, "as_of": 2.4,
    }
    assert first["000858.SZ"] == {
        "id": "000858.SZ", "amihud": None, "turnover": 6e-06,
        "spread": 0.008823, "window": 5, "as_of": 2.4,
    }
    assert all(r["envelope"]["payload"]["amihud"] is None for r in events)
    assert body.stats() == {
        "window": 5, "symbols": 4, "float_shares": 4,
        "events": 4, "passed": 3,
    }


def test_amihud_activates_on_second_batch(full_graph):
    """【factor.liquidity｜次批 amihud 激活与序列累积｜正｜R-F04-139】

    8 帧（2 对齐批）：次批起有前收盘 → amihud 数值化（原始值入列，
    均值六位 round 后常 ≈0/1e-6 量级）；amihud 序列每标的 1 条、
    换手率/价差序列 2 条；passed=5（3 基本面+2 对齐帧次）。
    """
    graph = full_graph
    graph.run(8)
    expected, mirror = _liquidity_replay(graph)
    assert len(expected) == 8
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    first = [r for r in events if r["envelope"]["ts"] == 2.4]
    second = [r for r in events if r["envelope"]["ts"] == 4.8]
    assert len(first) == 4 and len(second) == 4
    assert all(r["envelope"]["payload"]["amihud"] is None for r in first)
    assert all(r["envelope"]["payload"]["amihud"] is not None for r in second)
    assert all(len(v) == 1 for v in body.state["amihud"].values())
    assert all(len(v) == 2 for v in body.state["turnover"].values())
    assert all(len(v) == 2 for v in body.state["spread"].values())
    assert body.stats()["passed"] == 5


def test_mid_run_state_anchor_34f(full_graph):
    """【factor.liquidity｜34 帧中程状态锚定｜正｜R-F04-139】

    34 帧：15 对齐批 → 60 事件；passed=31（15 aligned+16
    fundamental 帧次）；prev_close 探针恒定（末批收盘）；三序列
    全部定长 5；股本 4 键；与第二源镜像全等。
    """
    graph = full_graph
    graph.run(34)
    expected, mirror = _liquidity_replay(graph)
    assert len(expected) == 60
    _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert body.state["prev_close"] == {
        "000001.SZ": 20.2728, "000858.SZ": 26.871358,
        "600000.SH": 90.957493, "600519.SH": 41.503579,
    }
    assert body.state["float_shares"] == FLOAT_SHARES
    for key in ("amihud", "turnover", "spread"):
        assert set(body.state[key]) == SYMBOLS
        assert all(len(series) == 5 for series in body.state[key].values())
    assert body.stats() == {
        "window": 5, "symbols": 4, "float_shares": 4,
        "events": 60, "passed": 31,
    }


def test_window_variant(make_graph):
    """【factor.liquidity｜window=2 参数化变体｜正｜R-F04-139】

    变体 window=2：三序列定长 2、payload window 常量 2；12 帧 4 对齐
    批 16 事件与第二源（window=2）逐位对账；状态镜像 window=2。
    """
    dsl = dsl_variant(BODY_ID, params={"window": 2})
    graph = make_graph(dsl=dsl)
    graph.run(12)
    body = graph.body(BODY_ID)
    assert body.window == 2
    expected, mirror = _liquidity_replay(graph, window=2)
    assert len(expected) == 16
    events = _assert_events_match(graph, expected)
    assert body.state == mirror
    assert body.state["window"] == 2
    for key in ("amihud", "turnover", "spread"):
        assert all(len(series) == 2 for series in body.state[key].values())
    assert all(r["envelope"]["payload"]["window"] == 2 for r in events)


def test_missing_shares_none_path(make_graph):
    """【factor.liquidity｜仅订阅 aligned 的 turnover=None 旁路｜正｜R-F04-139】

    变体 subscribe=[market.bar.aligned]：股本永不到 → turnover=None
    （None 不入列，序列空）；amihud 仍按前收盘激活（首批 None、次批起
    数值）；价差照算；16 事件、passed=4（仅对齐帧次）。
    """
    dsl = dsl_variant(BODY_ID, subscribe=["market.bar.aligned"])
    graph = make_graph(dsl=dsl)
    graph.run(12)
    body = graph.body(BODY_ID)
    assert body.subscribe == ["market.bar.aligned"]
    expected, mirror = _liquidity_replay(
        graph, subscribes=["market.bar.aligned"]
    )
    assert len(expected) == 16
    events = _assert_events_match(graph, expected)
    assert body.state == mirror
    assert body.state["float_shares"] == {}
    assert all(v == [] for v in body.state["turnover"].values())
    assert all(r["envelope"]["payload"]["turnover"] is None for r in events)
    first = [r for r in events if r["envelope"]["ts"] == 2.4]
    later = [r for r in events if r["envelope"]["ts"] != 2.4]
    assert all(r["envelope"]["payload"]["amihud"] is None for r in first)
    assert all(r["envelope"]["payload"]["amihud"] is not None for r in later)
    assert all(r["envelope"]["payload"]["spread"] is not None for r in events)
    assert body.state["passed"] == 4


def test_validation_errors(make_graph):
    """【factor.liquidity｜窗口校验｜反｜R-F04-139】

    直接构造：int() 后 <=0 → "流动性窗口必须为正整数: %r"（无前缀）；
    负小数 int 截断到 0 同样拒绝；2.9 → 2 放行。DSL 变体：str/float/
    0/True 全部走工厂前置校验 "流动性窗口必须是正整数: <id>（got %r）"。
    """
    with pytest.raises(ValueError, match=r"流动性窗口必须为正整数: 0"):
        LiquidityEstimatorBody(window=0)
    with pytest.raises(ValueError, match=r"流动性窗口必须为正整数: -2"):
        LiquidityEstimatorBody(window=-2)
    with pytest.raises(ValueError, match=r"流动性窗口必须为正整数: -0.5"):
        LiquidityEstimatorBody(window=-0.5)
    coerced = LiquidityEstimatorBody(window=2.9)  # int() 强制转换
    assert coerced.window == 2
    for bad, rendered in (("x", "'x'"), (0, "0"), (2.9, "2.9"), (True, "True")):
        with pytest.raises(
            ConfigError,
            match=r"流动性窗口必须是正整数: factor.liquidity（got %s）" % rendered,
        ):
            make_graph(dsl=dsl_variant(BODY_ID, params={"window": bad}))


def test_long_run_second_source_60f(full_graph):
    """【factor.liquidity｜60 帧长跑全量第二源｜合｜R-F04-139】

    60 帧：28 对齐批 → 112 事件（每批 4 标的全量，无成分门控）；
    passed=57（28+29 帧次）；末事件 as_of=67.2；序列定长 5；悬空流
    全量 queued/bodies=[]；状态与第二源镜像全等。
    """
    graph = full_graph
    graph.run(60)
    expected, mirror = _liquidity_replay(graph)
    assert len(expected) == 112
    events = _assert_events_match(graph, expected)
    body = graph.body(BODY_ID)
    assert body.state == mirror
    assert events[-1]["envelope"]["payload"]["as_of"] == 67.2
    for key in ("amihud", "turnover", "spread"):
        assert all(len(series) == 5 for series in body.state[key].values())
    assert body.stats() == {
        "window": 5, "symbols": 4, "float_shares": 4,
        "events": 112, "passed": 57,
    }
    assert not graph.engine.subscription_table.get("factor.liquidity")
    for record in events:
        assert record["status"] == "queued"
        assert record["bodies"] == []


def test_determinism_replay(full_graph, make_graph):
    """【factor.liquidity｜确定性复跑等价｜合｜R-F04-139】

    同 DSL 同 seed 复跑 20 帧全状态摘要（StateStore.digest）一致
    （R-F01-071 快照复放等价；GR-LIFECYCLE 状态生命周期确定性）。
    """
    graph = full_graph
    graph.run(20)
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
    assert graph.digest() == other.digest()
