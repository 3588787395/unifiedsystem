# -*- coding: utf-8 -*-
"""order_amender（改单撤单）统一体完整测试——B08 order 域 4/9。

r_specific：R-F04-179（在途订单表：order.state open/partial 记剩余
    量 remaining=order_qty-filled_qty，其余状态弹出；order.intent
    新意图对在途：同向出 amend（remaining→qty 并按新量请求在途）、
    反向或 close_all 出 cancel（清在途）；无在途或剩余 0 不动作；
    输出 order.amend：action/from_qty/to_qty）。

§1 真实配置：BUSINESS_DSL 节点 order.amender（type order_amender，
    params {}，subscribe [order.state, order.intent]，produce
    [order.amend]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.state
    （3 消费者共享流）与 order.intent（15 消费者共享流）→
    order.amender → order.amend（悬空流，无消费者——旁路输出留待
    执行段接线）。注入 intent 会经 order.router→exec.matcher 真实
    闭环产生 state 反馈（+2/+3 帧），逐步断言为确定性时序。
§3 功能面：DSL 实例与初态、40 帧自然流（open/filled 弹空、无改撤）、
    注入 state 生命周期（open→partial→filled 弹出、rejected 弹出、
    remaining 递减第二源）、探针 2 S5 全链路改撤逐步断言（amend
    10→7、cancel 7→0、闭环反馈帧 12/13 重入与跳过）、无在途跳过、
    剩余 0 跳过、空侧在途继承意图侧改单边界（设计如实 L5752）、确
    定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderAmenderBody L5721-5783 的在途表/改撤判定逻辑）从注入序
    列独立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderAmenderBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "order.amender"
NODE_TYPE = "order_amender"

# order.state 共享流全量消费者（探针 1 实测 3 项）
STATE_CONSUMERS = {"order.retrier", "order.amender", "order.auditor"}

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

INITIAL_STATE = {"pending": {}, "amends": 0, "cancels": 0, "events": 0, "passed": 0}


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


def _state_payload(symbol, status, order_qty, filled_qty, as_of, side=None):
    """注入用 order.state 载荷（自然跟踪器形状：无 side 键 → 侧 ""）。"""
    payload = {"id": symbol, "status": status, "filled_qty": filled_qty, "order_qty": order_qty, "as_of": as_of}
    if side is not None:
        payload["side"] = side
    return payload


def _intent_payload(symbol, side, qty, price=10.0, close_all=False):
    """注入用 order.intent 载荷（自然意图形状）。"""
    return {"id": symbol, "side": side, "qty": qty, "close_all": close_all, "price": price}


def _remaining(order_qty, filled_qty):
    """第二源：在途剩余量 = max(order_qty - filled_qty, 0)。"""
    return max(int(order_qty) - int(filled_qty), 0)


def test_dsl_instance_and_wiring(full_graph):
    """【order_amender｜用例｜合｜R-F04-179】DSL 实例、初态与装配（产流
    order.amend 悬空；双订阅 state＋intent）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "改单撤单",
        "role": "operator",
        "subscribe": ["order.state", "order.intent"],
        "produce": ["order.amend"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderAmenderBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.state", "order.intent"]
    assert body.produce == ["order.amend"]
    assert body.state == dict(INITIAL_STATE)

    assert set(full_graph.engine.subscription_table["order.state"]) == STATE_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert full_graph.engine.subscription_table["order.amend"] == []
    assert _stream_decl("order.amend") == {
        "name": "order.amend",
        "schema": ["order.amend"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("order.intent")["capacity"] == 64
    assert _stream_decl("order.state")["capacity"] == 32


def test_natural_flow_40f_pending_empties(full_graph):
    """【order_amender｜用例｜正｜R-F04-179】40 帧自然流：意图批先到
    （无在途跳过）、open 批建档、filled 批弹空——9 事件 3 批零改撤
    （探针 1 标定：events 9、passed 3、pending {}）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, events=9, passed=3)
    assert full_graph.payloads("order.amend") == []
    assert full_graph.pushed("order.amend") == 0


def test_injected_state_lifecycle_pending(full_graph):
    """【order_amender｜用例｜正｜R-F04-179】仅 state 流（无反馈环）：
    open 建档→partial 剩余递减→filled 弹出；open 再建→rejected 弹
    出（else 分支）；remaining 第二源独立复算。"""
    full_graph.run(8)
    # open：建档 remaining 10
    full_graph.submit("order.state", "Evt", "order.state", "B1", _state_payload("B1", "open", 10, 0, 9.6), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {"B1": {"remaining": _remaining(10, 0), "side": ""}}
    assert state == dict(INITIAL_STATE, pending={"B1": {"remaining": 10, "side": ""}}, events=1, passed=1)
    # partial：remaining 10-4=6
    full_graph.submit("order.state", "Evt", "order.state", "B1", _state_payload("B1", "partial", 10, 4, 10.8), ts=10.8)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {"B1": {"remaining": _remaining(10, 4), "side": ""}}
    assert state["pending"]["B1"]["remaining"] == 6
    assert state["events"] == 2
    assert state["passed"] == 2
    # filled：弹出
    full_graph.submit("order.state", "Evt", "order.state", "B1", _state_payload("B1", "filled", 10, 10, 12.0), ts=12.0)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {}
    assert state["events"] == 3
    assert state["passed"] == 3
    # open B2 侧 sell 再建
    full_graph.submit("order.state", "Evt", "order.state", "B2", _state_payload("B2", "open", 5, 0, 13.2, side="sell"), ts=13.2)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {"B2": {"remaining": _remaining(5, 0), "side": "sell"}}
    # rejected：非 open/partial 状态弹出
    full_graph.submit("order.state", "Evt", "order.state", "B2", _state_payload("B2", "rejected", 5, 0, 14.4, side="sell"), ts=14.4)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, events=5, passed=5)
    assert full_graph.payloads("order.amend") == []


def test_injected_amend_then_cancel_chain(full_graph):
    """【order_amender｜用例｜正｜R-F04-179】探针 2 S5 全链路逐步断
    言：state 建→intent buy 7 改 10→7→intent sell 5 撤 7→0→闭环
    state 反馈帧 12 重入（跟踪器 open 7 先、注入 open 10 后）→帧 13
    反馈 open 5/filled 7 对冲弹空＋close_all 意图无在途跳过→帧 14
    buy 2 跳过；改撤 2 载荷逐字。"""
    full_graph.run(8)
    # 帧 9：state 建 A1 在途 10 买
    full_graph.submit("order.state", "Evt", "order.state", "A1", _state_payload("A1", "open", 10, 0, 9.6, side="buy"), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, pending={"A1": {"remaining": 10, "side": "buy"}}, events=1, passed=1)
    # 帧 10：intent buy 7 同向 → amend 10→7
    full_graph.submit("order.intent", "Evt", "order.intent", "A1", _intent_payload("A1", "buy", 7), ts=10.8)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {"A1": {"remaining": 7, "side": "buy"}},
        "amends": 1,
        "cancels": 0,
        "events": 2,
        "passed": 2,
    }
    amend_payloads = full_graph.payloads("order.amend")
    assert amend_payloads == [
        {"id": "A1", "action": "amend", "from_qty": 10, "to_qty": 7, "side": "buy", "close_all": False, "as_of": 10.8}
    ]
    # 帧 11：intent sell 5 反向 → cancel 7→0
    full_graph.submit("order.intent", "Evt", "order.intent", "A1", _intent_payload("A1", "sell", 5), ts=12.0)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {},
        "amends": 1,
        "cancels": 1,
        "events": 3,
        "passed": 3,
    }
    payloads = full_graph.payloads("order.amend")
    assert payloads == [
        {"id": "A1", "action": "amend", "from_qty": 10, "to_qty": 7, "side": "buy", "close_all": False, "as_of": 10.8},
        {"id": "A1", "action": "cancel", "from_qty": 7, "to_qty": 0, "side": "sell", "close_all": False, "as_of": 12.0},
    ]
    # 帧 12：闭环反馈（帧 10 意图经 router→tracker 产出 open 7）＋注入
    # open 10：跟踪器事件先入队（side ""），注入事件后覆盖（side buy）
    full_graph.submit("order.state", "Evt", "order.state", "A1", _state_payload("A1", "open", 10, 0, 13.2, side="buy"), ts=13.2)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {"A1": {"remaining": 10, "side": "buy"}},
        "amends": 1,
        "cancels": 1,
        "events": 5,
        "passed": 4,
    }
    # 帧 13：闭环 state 批 [open 5（帧 11 意图经 router→tracker 重开）,
    # filled 7（matcher 自动成交跟踪）]——open 5 重入后 filled 7 弹空；
    # 随后 intent 批 close_all buy 3 无在途跳过（cancels 不增）
    full_graph.submit(
        "order.intent", "Evt", "order.intent", "A1", _intent_payload("A1", "buy", 3, close_all=True), ts=14.4,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {},
        "amends": 1,
        "cancels": 1,
        "events": 8,
        "passed": 6,
    }
    # 帧 14：intent buy 2 无在途跳过
    full_graph.submit("order.intent", "Evt", "order.intent", "A1", _intent_payload("A1", "buy", 2), ts=15.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {},
        "amends": 1,
        "cancels": 1,
        "events": 9,
        "passed": 7,
    }
    # 全程仅 2 载荷（帧 10 amend＋帧 11 cancel）
    assert full_graph.payloads("order.amend") == payloads
    assert full_graph.pushed("order.amend") == 2


def test_injected_no_pending_intent_skipped(full_graph):
    """【order_amender｜用例｜反｜R-F04-179】无在途时意图不是改单对
    象（L5744-5747：无记录跳过，事件照计）。"""
    full_graph.run(8)
    full_graph.submit("order.intent", "Evt", "order.intent", "A1", _intent_payload("A1", "buy", 5), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, events=1, passed=1)
    assert full_graph.payloads("order.amend") == []
    assert full_graph.pushed("order.amend") == 0


def test_injected_zero_remaining_intent_skipped(full_graph):
    """【order_amender｜用例｜反｜R-F04-179】在途剩余 0（order_qty 0
    的 open 建档 remaining 0）：有记录但 remaining<=0 不动作
    （L5744 条件后半）。"""
    full_graph.run(8)
    full_graph.submit("order.state", "Evt", "order.state", "C1", _state_payload("C1", "open", 0, 0, 9.6), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {"C1": {"remaining": 0, "side": ""}}
    full_graph.submit("order.intent", "Evt", "order.intent", "C1", _intent_payload("C1", "buy", 5), ts=10.8)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(
        INITIAL_STATE,
        pending={"C1": {"remaining": 0, "side": ""}},
        events=2,
        passed=2,
    )
    assert full_graph.payloads("order.amend") == []


def test_injected_empty_side_pending_amends(full_graph):
    """【order_amender｜用例｜合｜R-F04-179】空侧在途边界（设计如实
    L5752）：跟踪器产出的 state 无 side 键 → 在途侧 ""；意图侧 sell
    判定时 `side != str(record.side or side)` 因空侧回退意图侧恒假
    → 走 amend 而非 cancel，且在途侧更新为意图侧。"""
    full_graph.run(8)
    full_graph.submit("order.state", "Evt", "order.state", "E1", _state_payload("E1", "open", 8, 0, 9.6), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["pending"] == {"E1": {"remaining": 8, "side": ""}}
    full_graph.submit("order.intent", "Evt", "order.intent", "E1", _intent_payload("E1", "sell", 3), ts=10.8)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "pending": {"E1": {"remaining": 3, "side": "sell"}},
        "amends": 1,
        "cancels": 0,
        "events": 2,
        "passed": 2,
    }
    assert full_graph.payloads("order.amend") == [
        {"id": "E1", "action": "amend", "from_qty": 8, "to_qty": 3, "side": "sell", "close_all": False, "as_of": 10.8}
    ]


def test_determinism_replay(full_graph, make_graph):
    """【order_amender｜用例｜合｜R-F04-179】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.amend") == 0
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
