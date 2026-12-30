# -*- coding: utf-8 -*-
"""order_state_tracker（订单状态跟踪）统一体完整测试——B08 order 域 2/9。

r_specific：R-F04-177（订单生命周期状态机：order.routed 建档 open
    （qty 基准）、fill.report 累计成交量 partial→filled 终态不回退，
    同 id 重新 routed 视为新生命周期；routed qty<=0 与无主/终态回报
    跳过；输出 order.state：status/filled_qty/order_qty）。

§1 真实配置：BUSINESS_DSL 节点 order.state_tracker（type
    order_state_tracker，params {}，subscribe [order.routed,
    fill.report]，produce [order.state]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    order.routed（3 消费者共享流）＋fill.report（8 消费者共享流）
    → order.state_tracker → order.state（3 消费者：retrier/amender/
    auditor）。注入 routed 会经 exec.matcher 自动全量成交（真实
    撮合闭环：下一帧 fill 回报再入 tracker）。
§3 功能面：DSL 实例与初态、40 帧自然流全量第二源（orders 3 笔
    filled、updates 6、passed 2、6 载荷逐字）、注入一帧三事件
    open→partial→filled（探针 2 S3 标定）、终态回报跳过（匹配器
    自动成交再入）、无主回报跳过、零量 routed 跳过、同 id 重开新
    生命周期、下游 3 消费者传播、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderStateTrackerBody L5536-5582 的建档/累计/终态跳过逻辑）
    从 order.routed/fill.report trace 记录独立复算；绝不 import 被
    测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderStateTrackerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.state_tracker"
NODE_TYPE = "order_state_tracker"

# order.routed 共享流全量消费者（探针 1 实测 3 项）
ROUTED_CONSUMERS = {"order.state_tracker", "order.auditor", "exec.matcher"}

# fill.report 共享流全量消费者（探针 1 实测 8 项）
FILL_CONSUMERS = {
    "order.state_tracker",
    "order.auditor",
    "exec.slippage",
    "exec.analyzer",
    "exec.cost_model",
    "perf.tca",
    "exec.fill_handler",
    "view.dashboard",
}

# order.state 产流全量消费者（探针 1 实测 3 项）
STATE_CONSUMERS = {"order.retrier", "order.amender", "order.auditor"}

INITIAL_STATE = {"orders": {}, "updates": 0, "events": 0, "passed": 0}

# 40 帧自然流（seed=7）意图价格锚（探针 1：3 买 symbol 顺序与价格）
NATURAL_PRICES = [
    ("000001.SZ", 82.132899),
    ("000858.SZ", 94.773134),
    ("600000.SH", 88.105347),
]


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


def _natural_qty(price):
    """第二源：自然流意图量 = int(0.2*2000/price)（探针 1 标定 3 笔均 4）。"""
    qty = int(0.2 * 2000.0 / price)
    assert qty == 4
    return qty


def test_dsl_instance_and_wiring(full_graph):
    """【order_state_tracker｜用例｜合｜R-F04-177】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "订单状态跟踪"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["order.routed", "fill.report"]
    assert node["produce"] == ["order.state"]
    assert node["params"] == {}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderStateTrackerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.routed", "fill.report"]
    assert body.produce == ["order.state"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：routed 3 消费者、fill 8 消费者；产流 state 3 消费者
    assert set(full_graph.engine.subscription_table["order.routed"]) == ROUTED_CONSUMERS
    assert set(full_graph.engine.subscription_table["fill.report"]) == FILL_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.state"]) == STATE_CONSUMERS
    assert _stream_decl("order.routed") == {
        "name": "order.routed",
        "schema": ["order.routed"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("fill.report") == {
        "name": "fill.report",
        "schema": ["fill.report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("order.state") == {
        "name": "order.state",
        "schema": ["order.state"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_40f_full_lifecycle(full_graph):
    """【order_state_tracker｜用例｜正｜R-F04-177】40 帧自然流：3 笔
    routed qty 4（第二源 int(0.2*2000/price)）→ open；匹配器全量成
    交 → filled；6 载荷逐字（探针 1 标定：updates 6、passed 2）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    expected_orders = {
        symbol: {"qty": _natural_qty(price), "filled": _natural_qty(price), "status": "filled"}
        for symbol, price in NATURAL_PRICES
    }
    assert state == {
        "orders": expected_orders,
        "updates": 6,
        "events": 6,
        "passed": 2,
    }
    assert full_graph.pushed("order.state") == 6
    expected = []
    for symbol, price in NATURAL_PRICES:
        qty = _natural_qty(price)
        expected.append({"id": symbol, "status": "open", "filled_qty": 0, "order_qty": qty, "as_of": 26.4})
    for symbol, price in NATURAL_PRICES:
        qty = _natural_qty(price)
        expected.append({"id": symbol, "status": "filled", "filled_qty": qty, "order_qty": qty, "as_of": 26.4})
    payloads = full_graph.payloads("order.state")
    assert payloads == expected
    # 产流被 3 消费者全部 processed
    records = full_graph.trace_events(kind="order.state")
    assert len(records) == 6
    assert all(record["status"] == "processed" for record in records)


def test_injected_lifecycle_one_frame_three_updates(full_graph):
    """【order_state_tracker｜用例｜正｜R-F04-177】注入同帧：routed T1
    10 建档＋两笔回报 4+6 累计——一帧内 routed 批→fill 批（订阅序）
    完成 open→partial→filled（探针 2 S3 标定：updates 3、passed 2）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T1",
        {"id": "T1", "side": "buy", "qty": 10, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.submit(
        "fill.report", "Evt", "fill.report", "T1",
        {"id": "T1", "side": "buy", "qty": 4, "close_all": False, "price": 10.005, "fee": 0.012},
        ts=9.6,
    )
    full_graph.submit(
        "fill.report", "Evt", "fill.report", "T1",
        {"id": "T1", "side": "buy", "qty": 6, "close_all": False, "price": 10.007, "fee": 0.018},
        ts=9.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 10, "status": "filled"}},
        "updates": 3,
        "events": 3,
        "passed": 2,
    }
    payloads = full_graph.payloads("order.state")
    assert payloads == [
        {"id": "T1", "status": "open", "filled_qty": 0, "order_qty": 10, "as_of": 9.6},
        {"id": "T1", "status": "partial", "filled_qty": 4, "order_qty": 10, "as_of": 9.6},
        {"id": "T1", "status": "filled", "filled_qty": 10, "order_qty": 10, "as_of": 9.6},
    ]


def test_injected_terminal_fill_after_filled_skipped(full_graph):
    """【order_state_tracker｜用例｜反｜R-F04-177】终态跳过：注入 routed
    经匹配器自动全量成交（真实闭环），已 filled 的订单回报不再驱动
    状态（L5552-5554：无主或终态 continue）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T1",
        {"id": "T1", "side": "buy", "qty": 10, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.run(1)  # 帧 9：open 建档；匹配器产出自动成交回报
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 0, "status": "open"}},
        "updates": 1,
        "events": 1,
        "passed": 1,
    }
    full_graph.run(1)  # 帧 10：自动成交 10 入 fill 批 → filled 终态
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 10, "status": "filled"}},
        "updates": 2,
        "events": 2,
        "passed": 2,
    }
    # 再来一笔回报：终态跳过（updates/events 不增，仅批计数 passed）
    # 注：匹配器自动成交的事件 ts 继承 routed 事件 ts（9.6），as_of 仍 9.6
    full_graph.submit(
        "fill.report", "Evt", "fill.report", "T1",
        {"id": "T1", "side": "buy", "qty": 3, "close_all": False, "price": 10.0, "fee": 0.0},
        ts=12.0,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 10, "status": "filled"}},
        "updates": 2,
        "events": 2,
        "passed": 3,
    }
    assert full_graph.payloads("order.state") == [
        {"id": "T1", "status": "open", "filled_qty": 0, "order_qty": 10, "as_of": 9.6},
        {"id": "T1", "status": "filled", "filled_qty": 10, "order_qty": 10, "as_of": 9.6},
    ]


def test_injected_no_master_and_zero_qty_skipped(full_graph):
    """【order_state_tracker｜用例｜反｜R-F04-177】无主回报跳过（fill
    无档案 continue）与零量 routed 跳过（qty<=0 continue，L5545-5546）；
    批投递 passed 照计。"""
    full_graph.run(8)
    full_graph.submit(
        "fill.report", "Evt", "fill.report", "T2",
        {"id": "T2", "side": "buy", "qty": 3, "close_all": False, "price": 10.0, "fee": 0.0},
        ts=9.6,
    )
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T3",
        {"id": "T3", "side": "buy", "qty": 0, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.run(1)  # 帧 9：fill 批（无主跳过）＋routed 批（零量跳过）
    state = full_graph.body(BODY_ID).state
    assert state == {"orders": {}, "updates": 0, "events": 0, "passed": 2}
    assert full_graph.payloads("order.state") == []
    assert full_graph.pushed("order.state") == 0


def test_injected_reopen_new_lifecycle(full_graph):
    """【order_state_tracker｜用例｜合｜R-F04-177】同 id 重新 routed 视
    为新一轮生命周期：T1 10 成交终态后再注入 routed T1 8 → 覆盖建
    档 open；零量 T3 从未建档、其零量自动成交回报无主跳过（orders
    无 T3，updates/events 均不受影响）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T1",
        {"id": "T1", "side": "buy", "qty": 10, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T3",
        {"id": "T3", "side": "buy", "qty": 0, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.run(1)  # 帧 9：T1 open＋T3 零量跳过；匹配器自动成交 T1/T3
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 0, "status": "open"}},
        "updates": 1,
        "events": 1,
        "passed": 1,
    }
    full_graph.run(1)  # 帧 10：自动成交 10 → T1 filled
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 10, "filled": 10, "status": "filled"}},
        "updates": 2,
        "events": 2,
        "passed": 2,
    }
    # 重开：同 id 新 qty 8 → 新生命周期 open
    # （T3 零量 routed 从未建档、其自动成交回报无主跳过——orders 无 T3）
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "T1",
        {"id": "T1", "side": "buy", "qty": 8, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=13.2,
    )
    full_graph.run(1)  # 帧 11：routed 批重开
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"T1": {"qty": 8, "filled": 0, "status": "open"}},
        "updates": 3,
        "events": 3,
        "passed": 3,
    }
    assert full_graph.payloads("order.state") == [
        {"id": "T1", "status": "open", "filled_qty": 0, "order_qty": 10, "as_of": 9.6},
        {"id": "T1", "status": "filled", "filled_qty": 10, "order_qty": 10, "as_of": 9.6},
        {"id": "T1", "status": "open", "filled_qty": 0, "order_qty": 8, "as_of": 13.2},
    ]


def test_injected_fill_overflow_marks_filled(full_graph):
    """【order_state_tracker｜用例｜合｜R-F04-177】回报溢出边界：单笔回
    报 8 > order_qty 5 → 一次到位 filled（filled_qty 8 保留溢出量，
    设计如实：L5555-5557 无上限截断）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.routed", "Evt", "order.routed", "O1",
        {"id": "O1", "side": "buy", "qty": 5, "close_all": False, "price": 10.0, "route": "SIM"},
        ts=9.6,
    )
    full_graph.submit(
        "fill.report", "Evt", "fill.report", "O1",
        {"id": "O1", "side": "buy", "qty": 8, "close_all": False, "price": 10.0, "fee": 0.0},
        ts=9.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "orders": {"O1": {"qty": 5, "filled": 8, "status": "filled"}},
        "updates": 2,
        "events": 2,
        "passed": 2,
    }
    payloads = full_graph.payloads("order.state")
    assert payloads == [
        {"id": "O1", "status": "open", "filled_qty": 0, "order_qty": 5, "as_of": 9.6},
        {"id": "O1", "status": "filled", "filled_qty": 8, "order_qty": 5, "as_of": 9.6},
    ]


def test_downstream_state_propagation(full_graph):
    """【order_state_tracker｜用例｜合｜R-F04-177】产流 order.state 被
    retrier/amender/auditor 3 消费者真实消费（自然 40 帧：retrier
    events 6、amender events 9、auditor by_kind order.state 6）。"""
    full_graph.run(40)
    assert set(full_graph.engine.subscription_table["order.state"]) == STATE_CONSUMERS
    retrier = full_graph.body("order.retrier").state
    assert retrier["events"] == 6
    assert retrier["passed"] == 2
    assert retrier["attempts"] == {}
    amender = full_graph.body("order.amender").state
    assert amender["events"] == 9
    assert amender["passed"] == 3
    assert amender["pending"] == {}
    auditor = full_graph.body("order.auditor").state
    assert auditor["by_kind"]["order.state"] == 6


def test_determinism_replay(full_graph, make_graph):
    """【order_state_tracker｜用例｜合｜R-F04-177】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.state") == 6
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
