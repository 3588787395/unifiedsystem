# -*- coding: utf-8 -*-
"""execution_algo_selector（执行算法选择）统一体完整测试——B08 order 域 6/9。

r_specific：R-F04-181（按量级三段选执行算法：qty<=market_max_qty
    市价立即、qty>=vwap_min_qty 大单跟量、其间 TWAP 均时；阈值互斥
    校验 vwap_min>market_max；qty<=0 静默跳过不计数；输出 order.algo
    advisory 旁路——三段数量特征选择，POV/冰山留待 F-EXEC 扩展，
    设计如实见 L5880-5887）。

§1 真实配置：BUSINESS_DSL 节点 order.algo_selector（type
    execution_algo_selector，params {market_max_qty 100,
    vwap_min_qty 500}，subscribe [order.intent]，produce [order.algo]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.intent
    （15 消费者共享流）→ order.algo_selector → order.algo（悬空流，
    无消费者——advisory 旁路留待执行段接线）。
§3 功能面：DSL 实例与初态、40 帧自然流（3×qty4 全 market）、注入三
    段边界（探针 2 S7 标定：100/101/499/500/0）、变体阈值带 50-200
    全带扫描、直接 ValueError 四条（阈值互斥＋非正）、工厂
    ConfigError 六条（非整数前置＋包装越界＋合法变体）、悬空流
    queued 恒等、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    ExecutionAlgoSelectorBody L5928-5933 的三段带判定）从注入序列独
    立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。注：
    本体无 NaN 显式检查（与 retrier 不同）——NaN 经 int() 强转自然
    拒绝，边界由 <=0 与互斥条件覆盖（设计如实 L5894-5897）。
"""

import pytest

from bodies.business import ExecutionAlgoSelectorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.algo_selector"
NODE_TYPE = "execution_algo_selector"

# order.intent 共享流全量消费者（探针 1 实测 15 项）
INTENT_CONSUMERS = {
    "risk.compliance_check",
    "order.splitter",
    "order.amender",
    "order.prioritizer",
    "order.algo_selector",
    "order.auditor",
    "exec.vwap",
    "exec.twap",
    "exec.pov",
    "exec.iceberg",
    "exec.smart_router",
    "exec.slippage",
    "exec.analyzer",
    "perf.tca",
    "order.router",
}

INITIAL_STATE = {
    "market_max_qty": 100,
    "vwap_min_qty": 500,
    "algo_counts": {"market": 0, "twap": 0, "vwap": 0},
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


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _band(qty, market_max_qty, vwap_min_qty):
    """第二源：三段带判定镜像（<=market_max→market；>=vwap_min→vwap；
    其间→twap）。"""
    if qty <= market_max_qty:
        return "market"
    if qty >= vwap_min_qty:
        return "vwap"
    return "twap"


def _intent_payload(symbol, qty, side="buy"):
    return {"id": symbol, "side": side, "qty": qty, "close_all": False, "price": 10.0}


def test_dsl_instance_and_wiring(full_graph):
    """【execution_algo_selector｜用例｜合｜R-F04-181】DSL 实例、初态与
    装配（产流 order.algo 悬空 advisory）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "执行算法选择",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["order.algo"],
        "params": {"market_max_qty": 100, "vwap_min_qty": 500},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, ExecutionAlgoSelectorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["order.algo"]
    assert body.state == dict(INITIAL_STATE)
    assert body.market_max_qty == 100
    assert body.vwap_min_qty == 500

    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert full_graph.engine.subscription_table["order.algo"] == []
    assert _stream_decl("order.algo") == {
        "name": "order.algo",
        "schema": ["order.algo"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_40f_all_market(full_graph):
    """【execution_algo_selector｜用例｜正｜R-F04-181】40 帧自然流：3
    意图 qty 4（<=100）全选 market；载荷逐字（探针 1 锚定）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE,
        algo_counts={"market": 3, "twap": 0, "vwap": 0},
        events=3,
        passed=1,
    )
    payloads = full_graph.payloads("order.algo")
    expected = [
        {
            "id": symbol,
            "side": "buy",
            "qty": 4,
            "algo": _band(4, 100, 500),
            "market_max_qty": 100,
            "vwap_min_qty": 500,
            "as_of": 26.4,
        }
        for symbol in ("000001.SZ", "000858.SZ", "600000.SH")
    ]
    assert payloads == expected
    assert all(item["algo"] == "market" for item in payloads)
    assert full_graph.pushed("order.algo") == 3


def test_injected_band_boundaries_and_zero_skip(full_graph):
    """【execution_algo_selector｜用例｜正｜R-F04-181】注入一批 5 意图
    （探针 2 S7 标定）：100 market 上界含、101 twap 下不含、499 twap
    上不含、500 vwap 下界含、0 跳过不计 events；计数/载荷全镜像第
    二源。"""
    full_graph.run(8)
    for symbol, qty in (("Q1", 100), ("Q2", 101), ("Q3", 499), ("Q4", 500), ("Q5", 0)):
        full_graph.submit("order.intent", "Evt", "order.intent", symbol, _intent_payload(symbol, qty), ts=9.6)
    full_graph.run(1)  # 帧 9：一批 5 事件（Q5 跳过）
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE,
        algo_counts={"market": 1, "twap": 2, "vwap": 1},
        events=4,
        passed=1,
    )
    payloads = full_graph.payloads("order.algo")
    assert [item["id"] for item in payloads] == ["Q1", "Q2", "Q3", "Q4"]
    assert [item["algo"] for item in payloads] == [
        _band(100, 100, 500),
        _band(101, 100, 500),
        _band(499, 100, 500),
        _band(500, 100, 500),
    ]
    assert [item["algo"] for item in payloads] == ["market", "twap", "twap", "vwap"]
    assert payloads[0] == {
        "id": "Q1",
        "side": "buy",
        "qty": 100,
        "algo": "market",
        "market_max_qty": 100,
        "vwap_min_qty": 500,
        "as_of": 9.6,
    }
    assert full_graph.pushed("order.algo") == 4


def test_injected_variant_band_50_200(make_graph):
    """【execution_algo_selector｜用例｜正｜R-F04-181】变体阈值带
    50/200：30 market、60 twap、200 vwap、50 market（上界含）、199
    twap、500 vwap；state 阈值镜像变体参数。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": 50, "vwap_min_qty": 200}))
    body = graph.body(BODY_ID)
    assert body.state == {
        "market_max_qty": 50,
        "vwap_min_qty": 200,
        "algo_counts": {"market": 0, "twap": 0, "vwap": 0},
        "events": 0,
        "passed": 0,
    }
    graph.run(8)
    for symbol, qty in (("V1", 30), ("V2", 60), ("V3", 200), ("V4", 50), ("V5", 199), ("V6", 500)):
        graph.submit("order.intent", "Evt", "order.intent", symbol, _intent_payload(symbol, qty), ts=9.6)
    graph.run(1)
    state = body.state
    assert state["algo_counts"] == {"market": 2, "twap": 2, "vwap": 2}
    assert state["events"] == 6
    assert state["passed"] == 1
    assert [item["algo"] for item in graph.payloads("order.algo")] == [
        _band(30, 50, 200),
        _band(60, 50, 200),
        _band(200, 50, 200),
        _band(50, 50, 200),
        _band(199, 50, 200),
        _band(500, 50, 200),
    ]
    assert [item["algo"] for item in graph.payloads("order.algo")] == [
        "market",
        "twap",
        "vwap",
        "market",
        "twap",
        "vwap",
    ]


def test_validation_direct_constructor():
    """【execution_algo_selector｜用例｜反｜R-F04-181】直接构造
    ValueError：市价上限非正、VWAP 下限不大于市价上限（相等或更小）
    全拒绝；合法参数入初态。"""
    with pytest.raises(ValueError, match=r"市价单量级上限必须为正: 0"):
        ExecutionAlgoSelectorBody(market_max_qty=0)
    with pytest.raises(ValueError, match=r"市价单量级上限必须为正: -5"):
        ExecutionAlgoSelectorBody(market_max_qty=-5)
    with pytest.raises(ValueError, match=r"VWAP 量级下限必须大于市价上限: 100"):
        ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=100)
    with pytest.raises(ValueError, match=r"VWAP 量级下限必须大于市价上限: 50"):
        ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=50)
    body = ExecutionAlgoSelectorBody(market_max_qty=1, vwap_min_qty=2)
    assert body.state == {
        "market_max_qty": 1,
        "vwap_min_qty": 2,
        "algo_counts": {"market": 0, "twap": 0, "vwap": 0},
        "events": 0,
        "passed": 0,
    }


def test_validation_factory_variants(make_graph):
    """【execution_algo_selector｜用例｜反｜R-F04-181】工厂参数面：非整
    数前置拒绝；越界值 ValueError 包装；合法变体入参生效。"""
    with pytest.raises(ConfigError, match=r"市价单量级上限必须是整数: order.algo_selector（'x'）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": "x"}))
    with pytest.raises(ConfigError, match=r"VWAP 量级下限必须是整数: order.algo_selector（'y'）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"vwap_min_qty": "y"}))
    with pytest.raises(ConfigError, match=r"执行算法选择 order.algo_selector 配置非法: 市价单量级上限必须为正: 0"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": 0}))
    with pytest.raises(ConfigError, match=r"执行算法选择 order.algo_selector 配置非法: VWAP 量级下限必须大于市价上限: 100"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": 100, "vwap_min_qty": 100}))
    with pytest.raises(ConfigError, match=r"执行算法选择 order.algo_selector 配置非法: VWAP 量级下限必须大于市价上限: 50"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": 100, "vwap_min_qty": 50}))
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"market_max_qty": 50, "vwap_min_qty": 200}))
    body = graph.body(BODY_ID)
    assert body.market_max_qty == 50
    assert body.vwap_min_qty == 200
    assert body.state == {
        "market_max_qty": 50,
        "vwap_min_qty": 200,
        "algo_counts": {"market": 0, "twap": 0, "vwap": 0},
        "events": 0,
        "passed": 0,
    }


def test_dangling_stream_stays_queued(full_graph):
    """【execution_algo_selector｜用例｜反｜R-F04-181】产流悬空：自然
    3 载荷永久 queued（无消费者接线，advisory 旁路如实）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.algo") == 3
    records = full_graph.trace_events(kind="order.algo")
    assert len(records) == 3
    assert all(record["status"] == "queued" for record in records)
    assert all(record["bodies"] == [] for record in records)


def test_determinism_replay(full_graph, make_graph):
    """【execution_algo_selector｜用例｜合｜R-F04-181】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.algo") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
