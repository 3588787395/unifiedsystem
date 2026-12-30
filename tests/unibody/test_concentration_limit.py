# -*- coding: utf-8 -*-
"""concentration_limit（集中度限制）统一体完整测试——B07 risk 域。

r_specific：R-F04-162（集中度限制：归一 HHI＝Σw²/(Σw)² 与前 top_n 大
占比 top_ratio 双闸，任一超限即拦截；滚动目标权重表）。

§1 真实配置：BUSINESS_DSL 节点 risk.concentration_limit（type
    concentration_limit，params {hhi_limit 0.30, top_n 2, top_limit 0.60}，
    subscribe portfolio.target，produce risk.concentration_check）。
§2 全系统上下文：真实全量图运行（build_system，seed=7），链路
    portfolio.weights → portfolio.target（与 risk.gate 共享流）→
    risk.concentration_limit → risk.concentration_check（Snapshot 悬垂流，
    消费者 0）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、单权重注入拦截（二次源）、
    一批 4 标的累积语义（中间事件照拦）、40 帧自然流全量第二源、
    直构校验（反）、工厂校验（反）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（HHI/top_ratio 算术逐位镜像
bodies.business.ConcentrationLimitBody L4474-4477、_round 6 位）从
portfolio.target trace 记录（processed，按 seq 排序）独立复算；绝不
import 被测实现求期望。
"""

import pytest

from bodies.business import ConcentrationLimitBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.concentration_limit"
NODE_TYPE = "concentration_limit"

# portfolio.target 共享流全量消费者（探针 3 subscription_table 实测 8 项）
TARGET_CONSUMERS = {
    "portfolio.cash_manager",
    "portfolio.constraint_handler",
    "portfolio.rebalance_scheduler",
    "portfolio.target_position",
    "risk.concentration_limit",
    "risk.gate",
    "risk.industry_limit",
    "risk.stress_test",
}

INITIAL_STATE = {
    "hhi_limit": 0.3,
    "top_n": 2,
    "top_limit": 0.6,
    "weights": {},
    "checks": 0,
    "blocks": 0,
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


def _pt(sym, weight, ts, price=100.0, phase="Resident"):
    """portfolio.target 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "weight": weight,
        "price": price,
        "phase": phase,
        "risk_weight": round(abs(weight) * 1.4, 6),
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _concentration_second(records, params):
    """第二源：逐位镜像 ConcentrationLimitBody._run 的集中度算术。

    返回 (weights, checks, blocks, events, payloads)。
    """
    weights = {}
    checks = blocks = events = 0
    payloads = []
    top_n = int(params["top_n"])
    hhi_limit = float(params["hhi_limit"])
    top_limit = float(params["top_limit"])
    for record in records:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        try:
            weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
        except (TypeError, ValueError):
            continue
        weights[symbol] = weight
        total = sum(weights.values())
        if total <= 0.0:
            continue  # 全空目标：无可评估集中度
        hhi = sum(w * w for w in weights.values()) / (total * total)
        ordered = sorted(weights.values(), reverse=True)
        top_ratio = sum(ordered[:top_n]) / total
        passed = hhi <= hhi_limit and top_ratio <= top_limit
        checks += 1
        events += 1
        if not passed:
            blocks += 1
        payloads.append(
            {
                "id": symbol,
                "passed": bool(passed),
                "hhi": _r(hhi),
                "hhi_limit": _r(hhi_limit),
                "top_ratio": _r(top_ratio),
                "top_limit": _r(top_limit),
                "top_n": top_n,
                "symbols": len(weights),
                "as_of": _r(float(record["envelope"]["ts"])),
            }
        )
    return weights, checks, blocks, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【concentration_limit｜用例｜合｜R-F04-162】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "集中度限制"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["risk.concentration_check"]
    assert node["params"] == {"hhi_limit": 0.30, "top_n": 2, "top_limit": 0.60}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, ConcentrationLimitBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["risk.concentration_check"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：portfolio.target 订阅者＝本体＋7 个同域邻居（B06/B10/stress 等）
    subscribers = set(full_graph.engine.subscription_table["portfolio.target"])
    assert subscribers == TARGET_CONSUMERS
    # 产出流：Snapshot 悬垂流（advisory 旁路，无消费者）
    assert full_graph.engine.subscription_table["risk.concentration_check"] == []
    # 产出流声明：Bounded/FIFO/Snapshot/cap 32
    assert _stream_decl("risk.concentration_check") == {
        "name": "risk.concentration_check",
        "schema": ["risk.concentration_check"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【concentration_limit｜用例｜正｜R-F04-162】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.pushed("portfolio.target") == 0
    assert full_graph.pushed("risk.concentration_check") == 0
    assert full_graph.payloads("risk.concentration_check") == []


def test_injection_single_weight_block(full_graph):
    """【concentration_limit｜用例｜正｜R-F04-162】单标的 0.5 注入即拦截。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"000001.SZ": 0.5}
    assert state["checks"] == 1
    assert state["blocks"] == 1
    assert state["events"] == 1
    assert state["passed"] == 1
    payload = full_graph.payloads("risk.concentration_check")[0]
    assert payload == {
        "id": "000001.SZ",
        "passed": False,
        "hhi": 1.0,
        "hhi_limit": 0.3,
        "top_ratio": 1.0,
        "top_limit": 0.6,
        "top_n": 2,
        "symbols": 1,
        "as_of": 1.2,
    }
    # 第二源：手算 hhi=0.25/0.25=1.0、top_ratio=0.5/0.5=1.0，双闸皆破
    weights = {"000001.SZ": 0.5}
    total = sum(weights.values())
    assert payload["hhi"] == _r(sum(w * w for w in weights.values()) / (total * total))
    assert payload["top_ratio"] == _r(
        sum(sorted(weights.values(), reverse=True)[:2]) / total
    )


def test_injection_incremental_batch_four_symbols(full_graph):
    """【concentration_limit｜用例｜合｜R-F04-162】一批 4×0.25：累积权重表
    逐事件评估，中间事件 hhi 1.0/0.5/0.333333 照拦，末事件 0.25 过。"""
    symbols = ["600000.SH", "000001.SZ", "600519.SH", "000858.SZ"]
    for sym in symbols:
        full_graph.submit(
            "portfolio.target", "Evt", "portfolio.target", sym,
            _pt(sym, 0.25, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {sym: 0.25 for sym in symbols}
    assert state["checks"] == 4
    assert state["blocks"] == 3
    assert state["events"] == 4
    assert state["passed"] == 1
    payloads = full_graph.payloads("risk.concentration_check")
    assert [item["passed"] for item in payloads] == [False, False, False, True]
    assert [item["symbols"] for item in payloads] == [1, 2, 3, 4]
    # 第二源：逐事件累积手算
    records = [
        record
        for record in full_graph.trace_events(kind="portfolio.target")
        if record["status"] == "processed"
    ]
    assert len(records) == 4
    weights, checks, blocks, events, expected = _concentration_second(
        records, _node()["params"]
    )
    assert (weights, checks, blocks, events) == (
        {sym: 0.25 for sym in symbols}, 4, 3, 4,
    )
    assert payloads == expected


def test_natural_flow_40f_second_source(full_graph):
    """【concentration_limit｜用例｜合｜R-F04-162】40 帧自然流全量第二源。

    自然流锚点（探针 1，seed=7）：portfolio.target 6 事件（3 买 0.2 →
    3 卖 0.0），全空卖批尾事件被 total<=0 跳过：checks=5 blocks=5
    events=5 passed=2，权重表终值三标的全 0。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["weights"] == {"000001.SZ": 0.0, "000858.SZ": 0.0, "600000.SH": 0.0}
    assert state["checks"] == 5
    assert state["blocks"] == 5
    assert state["events"] == 5
    assert state["passed"] == 2
    payloads = full_graph.payloads("risk.concentration_check")
    assert len(payloads) == 5
    assert all(item["passed"] is False for item in payloads)
    # 第二源：从 portfolio.target trace 记录逐位复算
    records = [
        record
        for record in full_graph.trace_events(kind="portfolio.target")
        if record["status"] == "processed"
    ]
    assert len(records) == 6
    weights, checks, blocks, events, expected = _concentration_second(
        records, _node()["params"]
    )
    assert (weights, checks, blocks, events) == (state["weights"], 5, 5, 5)
    assert payloads == expected
    assert full_graph.pushed("risk.concentration_check") == 5


def test_validation_direct_body():
    """【concentration_limit｜用例｜反｜R-F04-162】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="HHI 上限必须在"):
        ConcentrationLimitBody(hhi_limit=0)
    with pytest.raises(ValueError, match="HHI 上限必须在"):
        ConcentrationLimitBody(hhi_limit=1.5)
    with pytest.raises(ValueError, match="前 N 大数量必须为正整数: 0"):
        ConcentrationLimitBody(top_n=0)
    with pytest.raises(ValueError, match="前 N 大数量必须为正整数: -1"):
        ConcentrationLimitBody(top_n=-1)
    with pytest.raises(ValueError, match="前 N 大占比上限必须在"):
        ConcentrationLimitBody(top_limit=0)
    with pytest.raises(ValueError, match="前 N 大占比上限必须在"):
        ConcentrationLimitBody(top_limit=1.2)
    # 合法界：hhi_limit=1.0 / top_limit=1.0 恰在闭区间右端
    ok = ConcentrationLimitBody(hhi_limit=1.0, top_limit=1.0)
    assert ok.hhi_limit == 1.0 and ok.top_limit == 1.0
    # top_n 走 int() 强转：直构 2.5 不报错（工厂层才做 isinstance 整数闸）
    coerced = ConcentrationLimitBody(top_n=2.5)
    assert coerced.top_n == 2


def test_validation_factory(make_graph):
    """【concentration_limit｜用例｜反｜R-F04-162】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    # 类型闸
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"hhi_limit": "x"}))
    assert str(excinfo.value) == "HHI 上限必须是数值: risk.concentration_limit（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"top_n": 2.5}))
    assert str(excinfo.value) == "前 N 大数量必须是整数: risk.concentration_limit（2.5）"
    # 值闸（体 ValueError 被工厂包装；int 先转 float 再入体 → 0.0）
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"hhi_limit": 0}))
    assert str(excinfo.value) == (
        "集中度限制 risk.concentration_limit 配置非法: HHI 上限必须在 (0,1]: 0.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"top_n": 0}))
    assert str(excinfo.value) == (
        "集中度限制 risk.concentration_limit 配置非法: 前 N 大数量必须为正整数: 0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"top_limit": 0}))
    assert str(excinfo.value) == (
        "集中度限制 risk.concentration_limit 配置非法: 前 N 大占比上限必须在 (0,1]: 0.0"
    )


def test_determinism_replay(full_graph, make_graph):
    """【concentration_limit｜用例｜合｜R-F04-162】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
