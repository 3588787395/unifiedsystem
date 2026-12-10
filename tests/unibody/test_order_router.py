# -*- coding: utf-8 -*-
"""order_router（订单路由）统一体完整测试——B08 order 域 9/9。

r_specific：R-F04-176（订单路由：intent 载荷全息复制＋route 标记
    → order.routed 入撮合链；计数 routed＋last 尾单；route 参数工
    厂空值回退 SIM——直接构造无回退，设计如实）。

§1 真实配置：BUSINESS_DSL 节点 order.router（type order_router，无
    params——工厂默认 route "SIM"，subscribe [order.intent]，
    produce [order.routed]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.intent
    （15 消费者共享流）→ order.router → order.routed（3 消费者：
    状态跟踪＋审计＋模拟撮合——订单进入执行段的咽喉）。
§3 功能面：DSL 实例与初态、40 帧自然流 3 路由载荷十键逐字（intent
    九键＋route SIM，探针 1 锚定）、注入透传加标（探针 2 S10 标
    定）、route 变体（XCHI＋空值工厂回退 SIM＋直接构造无回退）、下
    游三消费者传播核验（跟踪/审计/撮合）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderRouterBody L8758-8777 的载荷复制加标逻辑）从注入序列独立
    复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderRouterBody
from config.business_graph import BUSINESS_DSL
from conftest import dsl_variant, replay_digest

BODY_ID = "order.router"
NODE_TYPE = "order_router"

# 输入输出共享流全量消费者（探针 1 实测）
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
ROUTED_CONSUMERS = ["order.state_tracker", "order.auditor", "exec.matcher"]

INITIAL_STATE = {"routed": 0, "last": {}}

# 自然流三券（探针 1 实测：提交序、价格、weight 0.2、target 4）
NATURAL_INTENTS = [("000001.SZ", 82.132899), ("000858.SZ", 94.773134), ("600000.SH", 88.105347)]
NATURAL_TS = 26.39999999999999  # 时钟累积双精度浮点，ts 原样透传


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


def _routed_payload(intent_payload, route):
    """第二源：载荷全息复制＋route 加标（L8762-8764）。"""
    payload = dict(intent_payload)
    payload["route"] = route
    return payload


def _intent_payload(symbol, qty, price):
    """自然形九键 intent 载荷（intent_gen 产流形状）。"""
    return {
        "id": symbol,
        "side": "buy",
        "qty": qty,
        "close_all": False,
        "target": qty,
        "current": 0,
        "weight": 0.2,
        "price": price,
        "ts": 9.6,
    }


def test_dsl_instance_and_wiring(full_graph):
    """【order_router｜用例｜合｜R-F04-176】DSL 实例、初态与装配（无
    params 键——工厂默认 route SIM）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "订单路由",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["order.routed"],
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderRouterBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["order.routed"]
    assert body.state == dict(INITIAL_STATE)
    assert body.route == "SIM"

    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert full_graph.engine.subscription_table["order.routed"] == ROUTED_CONSUMERS
    assert _stream_decl("order.routed") == {
        "name": "order.routed",
        "schema": ["order.routed"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("order.intent")["capacity"] == 64


def test_natural_flow_40f_routes_three(full_graph):
    """【order_router｜用例｜正｜R-F04-176】40 帧自然流：3 意图全息透
    传加标 SIM——载荷十键逐字（intent 九键＋route，探针 1 锚定）、
    计数 3、尾单 600000.SH。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    assert body.state == {
        "routed": 3,
        "last": {"id": "600000.SH", "route": "SIM"},
    }
    expected = []
    for symbol, price in NATURAL_INTENTS:
        intent_payload = {
            "id": symbol,
            "side": "buy",
            "qty": 4,
            "close_all": False,
            "target": 4,
            "current": 0,
            "weight": 0.2,
            "price": _r(price),
            "ts": NATURAL_TS,
        }
        expected.append(_routed_payload(intent_payload, "SIM"))
    assert full_graph.payloads("order.routed") == expected
    assert [item["route"] for item in full_graph.payloads("order.routed")] == ["SIM", "SIM", "SIM"]
    assert full_graph.pushed("order.routed") == 3


def test_injected_passthrough_adds_route(full_graph):
    """【order_router｜用例｜正｜R-F04-176】注入透传（探针 2 S10 标
    定）：intent 九键＋route SIM 十键；ts 原样透传（float
    event.ts）。"""
    full_graph.run(8)
    intent_payload = _intent_payload("RT1", 3, 7.25)
    full_graph.submit("order.intent", "Evt", "order.intent", "RT1", dict(intent_payload), ts=9.6)
    full_graph.run(1)  # 帧 9
    state = full_graph.body(BODY_ID).state
    assert state == {"routed": 1, "last": {"id": "RT1", "route": "SIM"}}
    assert full_graph.payloads("order.routed") == [_routed_payload(intent_payload, "SIM")]
    assert full_graph.payloads("order.routed") == [
        {
            "id": "RT1",
            "side": "buy",
            "qty": 3,
            "close_all": False,
            "target": 3,
            "current": 0,
            "weight": 0.2,
            "price": 7.25,
            "ts": 9.6,
            "route": "SIM",
        }
    ]


def test_injected_route_variant_and_empty_fallback(make_graph):
    """【order_router｜用例｜合｜R-F04-176】route 变体：XCHI 加标生
    效；工厂空值回退 SIM（str("" or "SIM")，L2681）；直接构造无回
    接受空串（工厂专属防线，设计如实 L8746-8747）。"""
    # 变体 XCHI
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"route": "XCHI"}))
    body = graph.body(BODY_ID)
    assert body.route == "XCHI"
    graph.run(8)
    graph.submit("order.intent", "Evt", "order.intent", "RV", dict(_intent_payload("RV", 2, 9.0)), ts=9.6)
    graph.run(1)
    assert graph.payloads("order.routed")[-1]["route"] == "XCHI"
    assert graph.body(BODY_ID).state["last"] == {"id": "RV", "route": "XCHI"}
    # 工厂空值回退
    fallback = make_graph(dsl=dsl_variant(BODY_ID, params={"route": ""}))
    assert fallback.body(BODY_ID).route == "SIM"
    # 直接构造无回退
    direct = OrderRouterBody(route="")
    assert direct.route == ""
    assert direct.state == dict(INITIAL_STATE)


def test_downstream_routed_propagation(full_graph):
    """【order_router｜用例｜正｜R-F04-176】下游传播核验：3 路由事件
    由状态跟踪/审计/撮合依序消费；撮合成交回写 fill.report 3 条、
    跟踪器 6 状态事件、审计 by_kind order.routed 3。"""
    full_graph.run(40)
    records = full_graph.trace_events(kind="order.routed")
    assert len(records) == 3
    assert all(record["status"] == "processed" for record in records)
    assert all(record["bodies"] == ROUTED_CONSUMERS for record in records)
    # 撮合成交 3 条（fill.report，继承路由 ts）
    fills = full_graph.payloads("fill.report")
    assert len(fills) == 3
    assert [item["id"] for item in fills] == ["000001.SZ", "000858.SZ", "600000.SH"]
    assert all(item["qty"] == 4 for item in fills)
    # 跟踪器建档并终态
    tracker = full_graph.body("order.state_tracker").state
    assert tracker["orders"] == {
        "000001.SZ": {"qty": 4, "filled": 4, "status": "filled"},
        "000858.SZ": {"qty": 4, "filled": 4, "status": "filled"},
        "600000.SH": {"qty": 4, "filled": 4, "status": "filled"},
    }
    # 审计按类计数
    auditor = full_graph.body("order.auditor").state
    assert auditor["by_kind"]["order.routed"] == 3


def test_determinism_replay(full_graph, make_graph):
    """【order_router｜用例｜合｜R-F04-176】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.routed") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
