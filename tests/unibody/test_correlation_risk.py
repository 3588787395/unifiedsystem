# -*- coding: utf-8 -*-
"""correlation_risk（相关性风控）统一体完整测试——B07 risk 域。

r_specific：R-F04-138（相关性风控：滚动收益相关矩阵）＋R-F04-167
（两标的收盘样本齐 window 才成对评估；最大 |r| 超 threshold 告警）。

§1 真实配置：BUSINESS_DSL 节点 risk.correlation（type correlation_risk，
    params {window 20, threshold 0.85}，subscribe market.bar.clean，
    produce risk.correlation_check）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    market.bar.clean（12 消费者共享流）→ risk.correlation →
    risk.correlation_check（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、window=4 变体等比收益对
    pearson=1.0 告警（二次源逐位复算）、非法/非正收盘跳过、40 帧自
    然流全量第二源（closes 窗口镜像；17<20 不评估）、直构校验（反）、
    工厂校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（对数收益→Pearson→全对
    评估逐位镜像 bodies.business.CorrelationRiskBody L4867-4954：
    _returns 过滤非正价、_pearson 零方差 0、ready 判定 len>=window、
    sorted(a,b) 对序、worst 严格 >、passed=max_corr<=threshold）从
    market.bar.clean trace 记录（processed，按 seq）独立复算；绝不
    import 被测实现求期望。
"""

import math

import pytest

from bodies.business import CorrelationRiskBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.correlation"
NODE_TYPE = "correlation_risk"

# market.bar.clean 共享流全量消费者（探针 3 subscription_table 实测 12 项）
BAR_CLEAN_CONSUMERS = {
    "clean.bar_adjuster",
    "clean.hotspot",
    "exec.pov",
    "exec.vwap",
    "factor.ic_tracker",
    "factor.momentum",
    "factor.volatility",
    "portfolio.optimizer",
    "portfolio.weights",
    "position.book",
    "risk.correlation",
    "risk.liquidity",
}

INITIAL_STATE = {
    "window": 20,
    "threshold": 0.85,
    "closes": {},
    "max_corr": 0.0,
    "worst": {},
    "checks": 0,
    "alerts": 0,
    "events": 0,
    "passed": 0,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _bar(sym, close, volume, ts):
    """market.bar.clean 自然形状（探针 2 S0 实测样例镜像）。"""
    return {
        "id": sym,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
        "ts": ts,
        "index": 1,
        "partition": 1,
        "align_key": "ts:%f" % ts,
        "align_batch": 0,
        "align_width": 4,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _returns(series):
    """收盘价序列→对数收益序列（非正邻对跳过）。"""
    return [
        math.log(series[i] / series[i - 1])
        for i in range(1, len(series))
        if series[i - 1] > 0.0 and series[i] > 0.0
    ]


def _pearson(xs, ys):
    """Pearson 相关系数；样本不足或零方差返回 0。"""
    pairs = list(zip(xs, ys))
    n = len(pairs)
    if n < 2:
        return 0.0
    mean_x = sum(x for x, _ in pairs) / n
    mean_y = sum(y for _, y in pairs) / n
    dx = [x - mean_x for x, _ in pairs]
    dy = [y - mean_y for _, y in pairs]
    denom = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
    if denom <= 0.0:
        return 0.0
    return sum(a * b for a, b in zip(dx, dy)) / denom


def _bar_records(graph):
    return [
        record
        for record in graph.trace_events(kind="market.bar.clean")
        if record["status"] == "processed"
    ]


def _correlation_second(records, params):
    """第二源：逐位镜像 CorrelationRiskBody._run 的窗口/全对评估算术。

    返回 (closes, checks, alerts, events, payloads)。
    """
    window = int(params["window"])
    threshold = float(params["threshold"])
    closes = {}
    checks = alerts = events = 0
    payloads = []
    for record in records:
        if record["kind"] != "market.bar.clean":
            continue
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        try:
            close = float(payload.get("close", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if close <= 0.0:
            continue
        history = list(closes.get(symbol) or [])
        history.append(close)
        closes[symbol] = history[-window:]
        events += 1
        ready = [s for s, series in closes.items() if len(series) >= window]
        if len(ready) < 2:
            continue
        max_corr = 0.0
        worst = {}
        for i in range(len(ready)):
            for j in range(i + 1, len(ready)):
                a, b = sorted([ready[i], ready[j]])
                corr = abs(_pearson(_returns(closes[a][-window:]), _returns(closes[b][-window:])))
                if corr > max_corr:
                    max_corr = corr
                    worst = {"a": a, "b": b, "corr": corr}
        passed = max_corr <= threshold
        checks += 1
        if not passed:
            alerts += 1
        payloads.append(
            {
                "id": symbol,
                "passed": bool(passed),
                "max_corr": _r(max_corr, 8),
                "threshold": _r(threshold),
                "worst": dict(worst),
                "evaluated": len(ready),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
    return closes, checks, alerts, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【correlation_risk｜用例｜合｜R-F04-138】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "相关性风控"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["market.bar.clean"]
    assert node["produce"] == ["risk.correlation_check"]
    assert node["params"] == {"window": 20, "threshold": 0.85}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, CorrelationRiskBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["market.bar.clean"]
    assert body.produce == ["risk.correlation_check"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：bar 清洗流 12 消费者全集；检查流悬垂
    assert set(full_graph.engine.subscription_table["market.bar.clean"]) == (
        BAR_CLEAN_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.correlation_check"] == []
    assert _stream_decl("risk.correlation_check") == {
        "name": "risk.correlation_check",
        "schema": ["risk.correlation_check"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【correlation_risk｜用例｜正｜R-F04-138】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.correlation_check") == []
    assert full_graph.pushed("risk.correlation_check") == 0


def test_injection_window4_perfect_correlation(make_graph):
    """【correlation_risk｜用例｜合｜R-F04-167】window=4 变体：等比收益
    对（B=2A）pearson=1.0>0.85 告警（二次源逐位复算）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"window": 4}))
    # A 收盘 [100, 105, 102.9, 105.987]；B=2A → 对数收益逐点相同
    closes_a = [100.0, 105.0, 102.9, 105.987]
    closes_b = [200.0, 210.0, 205.8, 211.974]
    for k in range(4):
        ts = 1.2 * (k + 1)
        graph.submit(
            "market.bar.clean", "Evt", "market.bar.clean", "600000.SH",
            _bar("600000.SH", closes_a[k], 10000, ts), ts=ts,
        )
        graph.submit(
            "market.bar.clean", "Evt", "market.bar.clean", "000001.SZ",
            _bar("000001.SZ", closes_b[k], 10000, ts), ts=ts,
        )
        graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["closes"] == {
        "600000.SH": closes_a,
        "000001.SZ": closes_b,
    }
    assert state["max_corr"] == 1.0
    assert state["worst"] == {"a": "000001.SZ", "b": "600000.SH", "corr": 1.0}
    assert state["checks"] == 1
    assert state["alerts"] == 1
    assert state["events"] == 8
    assert state["passed"] == 4
    payloads = graph.payloads("risk.correlation_check")
    assert payloads == [
        {
            "id": "000001.SZ",
            "passed": False,
            "max_corr": 1.0,
            "threshold": 0.85,
            "worst": {"a": "000001.SZ", "b": "600000.SH", "corr": 1.0},
            "evaluated": 2,
            "as_of": 4.8,
        }
    ]
    # 第二源：pearson 镜像与全对评估逐位复算
    records = _bar_records(graph)
    assert len(records) == 8
    closes, checks, alerts, events, expected = _correlation_second(
        records, {"window": 4, "threshold": 0.85}
    )
    assert closes == state["closes"]
    assert (checks, alerts, events) == (1, 1, 8)
    assert payloads == expected


def test_injection_nonpositive_close_skipped(full_graph):
    """【correlation_risk｜用例｜反｜R-F04-138】零/负收盘价 bar 不入窗口
    也不计事件。"""
    full_graph.submit(
        "market.bar.clean", "Evt", "market.bar.clean", "600000.SH",
        _bar("600000.SH", 0.0, 10000, 1.2), ts=1.2,
    )
    full_graph.submit(
        "market.bar.clean", "Evt", "market.bar.clean", "000001.SZ",
        _bar("000001.SZ", -5.0, 10000, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["closes"] == {}
    assert state["events"] == 0
    assert state["checks"] == 0
    assert full_graph.payloads("risk.correlation_check") == []


def test_natural_flow_40f_second_source(full_graph):
    """【correlation_risk｜用例｜合｜R-F04-167】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：17 个 bar 批 ×4 标的 → events=68、
    passed=17；每标的 17 个收盘样本 < window 20 → 永不 ready 成对，
    checks=0 alerts=0 无告警；closes 窗口与二次源逐位一致。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert len(state["closes"]) == 4
    assert all(len(series) == 17 for series in state["closes"].values())
    assert set(state["closes"]) == {"600000.SH", "000001.SZ", "600519.SH", "000858.SZ"}
    assert state["max_corr"] == 0.0
    assert state["worst"] == {}
    assert state["checks"] == 0
    assert state["alerts"] == 0
    assert state["events"] == 68
    assert state["passed"] == 17
    assert full_graph.payloads("risk.correlation_check") == []
    assert full_graph.pushed("risk.correlation_check") == 0
    # 第二源：closes 窗口镜像 + 全对评估复算
    records = _bar_records(full_graph)
    assert len(records) == 68
    closes, checks, alerts, events, expected = _correlation_second(
        records, _node()["params"]
    )
    assert closes == state["closes"]
    assert (checks, alerts, events, expected) == (0, 0, 68, [])


def test_validation_direct_body():
    """【correlation_risk｜用例｜反｜R-F04-138】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="相关窗口必须大于 1: 1"):
        CorrelationRiskBody(window=1)
    with pytest.raises(ValueError, match="相关窗口必须大于 1: 0"):
        CorrelationRiskBody(window=0)
    with pytest.raises(ValueError, match="相关阈值必须在 \\(0,1\\]: 0"):
        CorrelationRiskBody(threshold=0)
    with pytest.raises(ValueError, match="相关阈值必须在 \\(0,1\\]: 1.5"):
        CorrelationRiskBody(threshold=1.5)
    # 合法界：window=2 与 threshold=1.0 恰在闭区间
    ok = CorrelationRiskBody(window=2, threshold=1.0)
    assert (ok.window, ok.threshold) == (2, 1.0)


def test_validation_factory(make_graph):
    """【correlation_risk｜用例｜反｜R-F04-138】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"window": "x"}))
    assert str(excinfo.value) == "相关窗口必须是整数: risk.correlation（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"window": 1}))
    assert str(excinfo.value) == (
        "相关性风控 risk.correlation 配置非法: 相关窗口必须大于 1: 1"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"threshold": "x"}))
    assert str(excinfo.value) == "相关阈值必须是数值: risk.correlation（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"threshold": 0}))
    assert str(excinfo.value) == (
        "相关性风控 risk.correlation 配置非法: 相关阈值必须在 (0,1]: 0.0"
    )


def test_determinism_replay(full_graph, make_graph):
    """【correlation_risk｜用例｜合｜R-F04-138】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
