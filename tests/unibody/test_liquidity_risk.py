# -*- coding: utf-8 -*-
"""liquidity_risk（流动性风控）统一体完整测试——B07 risk 域。

r_specific：R-F04-166（流动性风控：目标股数不得超过市场成交量×参与
上限；市场量未就绪时挂起不评估）。

§1 真实配置：BUSINESS_DSL 节点 risk.liquidity（type liquidity_risk，
    params {max_participation 0.10}，subscribe portfolio.target_position
    ＋ market.bar.clean，produce risk.liquidity_check）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），双输入链路：
    portfolio.target_position（F-PORT-7 目标股数，本流唯一消费者）与
    market.bar.clean（12 消费者共享流）→ risk.liquidity →
    risk.liquidity_check（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、目标先于量挂起、量到后
    pass/scale 双路径（二次源）、零成交量 bar 不入册、40 帧自然流
    （量册全量第二源；自然无目标股数事件）、直构校验（反）、工厂
    校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（挂起/cap=int(volume×
max_participation)/pass 语义逐位镜像 bodies.business.LiquidityRiskBody
L4762-4813）从两输入流 trace 记录（processed，按 seq 归并）独立复算；
绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import LiquidityRiskBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.liquidity"
NODE_TYPE = "liquidity_risk"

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
    "max_participation": 0.1,
    "volumes": {},
    "checks": 0,
    "scaled": 0,
    "pending": 0,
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


def _tp(sym, shares, ts):
    """portfolio.target_position 自然形状（探针 1 实测样例镜像）。"""
    return {"id": sym, "shares": shares, "ts": ts}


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


def _merged_records(graph):
    """两输入流 trace 记录按 seq 归并（processed）。"""
    bar = [
        record
        for record in graph.trace_events(kind="market.bar.clean")
        if record["status"] == "processed"
    ]
    tp = [
        record
        for record in graph.trace_events(kind="portfolio.target_position")
        if record["status"] == "processed"
    ]
    return sorted(bar + tp, key=lambda record: record["seq"])


def _liquidity_second(records, params):
    """第二源：逐位镜像 LiquidityRiskBody._run 的挂起/参与上限算术。

    返回 (volumes, checks, scaled, pending, events, payloads)。
    """
    max_participation = float(params["max_participation"])
    volumes = {}
    checks = scaled = pending = events = 0
    payloads = []
    for record in records:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        if record["kind"] == "market.bar.clean":
            try:
                volume = float(payload.get("volume", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if volume > 0.0:
                volumes[symbol] = volume
            continue
        if record["kind"] != "portfolio.target_position":
            continue
        try:
            shares = int(payload.get("shares", 0) or 0)
        except (TypeError, ValueError):
            continue
        volume = float(volumes.get(symbol, 0.0) or 0.0)
        if volume <= 0.0:
            pending += 1  # 市场量未就绪：挂起
            continue
        cap = int(volume * max_participation)
        passed = shares <= cap
        checks += 1
        events += 1
        if not passed:
            scaled += 1
        payloads.append(
            {
                "id": symbol,
                "passed": bool(passed),
                "action": "pass" if passed else "scale",
                "shares": int(shares),
                "volume": _r(volume),
                "cap": int(cap),
                "max_participation": _r(max_participation),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
    return volumes, checks, scaled, pending, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【liquidity_risk｜用例｜合｜R-F04-166】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "流动性风控"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["portfolio.target_position", "market.bar.clean"]
    assert node["produce"] == ["risk.liquidity_check"]
    assert node["params"] == {"max_participation": 0.10}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, LiquidityRiskBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["portfolio.target_position", "market.bar.clean"]
    assert body.produce == ["risk.liquidity_check"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：目标股数流唯一消费者；bar 清洗流 12 消费者全集
    assert set(full_graph.engine.subscription_table["portfolio.target_position"]) == {
        "risk.liquidity"
    }
    assert set(full_graph.engine.subscription_table["market.bar.clean"]) == (
        BAR_CLEAN_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.liquidity_check"] == []
    assert _stream_decl("risk.liquidity_check") == {
        "name": "risk.liquidity_check",
        "schema": ["risk.liquidity_check"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【liquidity_risk｜用例｜正｜R-F04-166】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.pushed("portfolio.target_position") == 0
    assert full_graph.pushed("risk.liquidity_check") == 0
    assert full_graph.payloads("risk.liquidity_check") == []


def test_injection_target_before_volume_pends(full_graph):
    """【liquidity_risk｜用例｜反｜R-F04-166】市场量未就绪：挂起不评估。"""
    full_graph.submit(
        "portfolio.target_position", "Evt", "portfolio.target_position",
        "000001.SZ", _tp("000001.SZ", 4, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        max_participation=0.1,
        volumes={},
        checks=0,
        scaled=0,
        pending=1,
        events=0,
        passed=1,
    )
    assert full_graph.payloads("risk.liquidity_check") == []
    assert full_graph.pushed("risk.liquidity_check") == 0


def test_injection_pass_and_scale_paths(full_graph):
    """【liquidity_risk｜用例｜合｜R-F04-166】量到后 pass（4≤cap 1000）与
    scale（1500>cap 1000）双路径，挂起计数保留（二次源逐位复算）。"""
    full_graph.submit(
        "portfolio.target_position", "Evt", "portfolio.target_position",
        "000001.SZ", _tp("000001.SZ", 4, 1.2), ts=1.2,
    )
    full_graph.run(1)  # 挂起 1
    full_graph.submit(
        "market.bar.clean", "Evt", "market.bar.clean", "000001.SZ",
        _bar("000001.SZ", 100.0, 10000, 2.4), ts=2.4,
    )
    full_graph.run(1)  # 量册更新
    assert full_graph.body(BODY_ID).state["volumes"] == {"000001.SZ": 10000.0}
    full_graph.submit(
        "portfolio.target_position", "Evt", "portfolio.target_position",
        "000001.SZ", _tp("000001.SZ", 4, 3.6), ts=3.6,
    )
    full_graph.run(1)  # pass
    full_graph.submit(
        "portfolio.target_position", "Evt", "portfolio.target_position",
        "000001.SZ", _tp("000001.SZ", 1500, 4.8), ts=4.8,
    )
    full_graph.run(1)  # scale
    state = full_graph.body(BODY_ID).state
    assert state["volumes"] == {"000001.SZ": 10000.0}
    assert state["checks"] == 2
    assert state["scaled"] == 1
    assert state["pending"] == 1
    assert state["events"] == 2
    payloads = full_graph.payloads("risk.liquidity_check")
    assert payloads == [
        {"id": "000001.SZ", "passed": True, "action": "pass", "shares": 4, "volume": 10000.0, "cap": 1000, "max_participation": 0.1, "as_of": 3.6},
        {"id": "000001.SZ", "passed": False, "action": "scale", "shares": 1500, "volume": 10000.0, "cap": 1000, "max_participation": 0.1, "as_of": 4.8},
    ]
    # 第二源：两输入流归并逐位复算
    records = _merged_records(full_graph)
    volumes, checks, scaled, pending, events, expected = _liquidity_second(
        records, _node()["params"]
    )
    assert (volumes, checks, scaled, pending, events) == (
        {"000001.SZ": 10000.0}, 2, 1, 1, 2,
    )
    assert payloads == expected


def test_injection_zero_volume_bar_not_recorded(full_graph):
    """【liquidity_risk｜用例｜反｜R-F04-166】零成交量 bar 不入量册，
    目标仍挂起。"""
    full_graph.submit(
        "market.bar.clean", "Evt", "market.bar.clean", "000001.SZ",
        _bar("000001.SZ", 100.0, 0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state["volumes"] == {}
    full_graph.submit(
        "portfolio.target_position", "Evt", "portfolio.target_position",
        "000001.SZ", _tp("000001.SZ", 4, 2.4), ts=2.4,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["volumes"] == {}
    assert state["pending"] == 1
    assert state["events"] == 0
    assert full_graph.payloads("risk.liquidity_check") == []


def test_natural_flow_40f_second_source(full_graph):
    """【liquidity_risk｜用例｜合｜R-F04-166】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：bar 清洗流 68 事件（17 个非空批
    ×4 标的，与 correlation natural events=68 互证）→ 量册四标的终值
    {8229, 7790, 6154, 7150}；自然无目标股数事件（F-PORT-7 静默）：
    checks=0 scaled=0 pending=0 events=0，17 个非空批 passed=17。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["volumes"] == {
        "000001.SZ": 8229.0,
        "000858.SZ": 7790.0,
        "600000.SH": 6154.0,
        "600519.SH": 7150.0,
    }
    assert state["checks"] == 0
    assert state["scaled"] == 0
    assert state["pending"] == 0
    assert state["events"] == 0
    assert state["passed"] == 17
    assert full_graph.payloads("risk.liquidity_check") == []
    # 第二源：bar 记录量册镜像；目标股数记录 0 条
    records = _merged_records(full_graph)
    assert len(records) == 68
    volumes, checks, scaled, pending, events, expected = _liquidity_second(
        records, _node()["params"]
    )
    assert volumes == state["volumes"]
    assert (checks, scaled, pending, events, expected) == (0, 0, 0, 0, [])
    assert full_graph.pushed("risk.liquidity_check") == 0


def test_validation_direct_body():
    """【liquidity_risk｜用例｜反｜R-F04-166】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="参与上限必须在 \\(0,1\\]: 0"):
        LiquidityRiskBody(max_participation=0)
    with pytest.raises(ValueError, match="参与上限必须在 \\(0,1\\]: 1.5"):
        LiquidityRiskBody(max_participation=1.5)
    # 合法界：1.0 恰在闭区间右端
    ok = LiquidityRiskBody(max_participation=1.0)
    assert ok.max_participation == 1.0


def test_validation_factory(make_graph):
    """【liquidity_risk｜用例｜反｜R-F04-166】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_participation": "x"}))
    assert str(excinfo.value) == "参与上限必须是数值: risk.liquidity（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_participation": 0}))
    assert str(excinfo.value) == (
        "流动性风控 risk.liquidity 配置非法: 参与上限必须在 (0,1]: 0.0"
    )


def test_determinism_replay(full_graph, make_graph):
    """【liquidity_risk｜用例｜合｜R-F04-166】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
