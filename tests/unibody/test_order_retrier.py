# -*- coding: utf-8 -*-
"""order_retrier（订单重试）统一体完整测试——B08 order 域 3/9。

r_specific：R-F04-178（失败订单带指数退避重试：order.state 旁路
    status=="rejected" 按 id 计尝试序——attempt<=max_retries 出
    retry（backoff=base×2^(attempt-1) 指数增长）、超过出 give_up
    （backoff 0）防重试风暴；输出 order.retry；模拟链无拒单源，
    rejected 状态由外部注入驱动——设计如实，见 L5604 类文档）。

§1 真实配置：BUSINESS_DSL 节点 order.retrier（type order_retrier，
    params {max_retries 3, backoff_base 1.0}，subscribe
    [order.state]，produce [order.retry]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    order.state（3 消费者共享流：retrier/amender/auditor）→
    order.retrier → order.retry（悬空流，无消费者——旁路输出留
    待执行段接线）。注入 rejected 状态驱动退避阶梯。
§3 功能面：DSL 实例与初态、40 帧自然流（无拒单零输出）、注入
    退避阶梯 1.0/2.0/4.0＋第 4 次 give_up（探针 2 S4 标定：一
    批 5 事件 events 5、passed 1、attempts{R1:4}、retried 3、
    gave_up 1）、第 5 次再 give_up、非 rejected 状态不输出（直接
    ValueError 五条、工厂 ConfigError 六条、变体合法值）、确定
    性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderRetrierBody L5634-5678 的尝试计数/退避指数/放弃逻辑）
    从注入序列独立复算；绝不 import 被测实现求期望；探针输出只
    做锚定校准。
"""

import pytest

from bodies.business import OrderRetrierBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.retrier"
NODE_TYPE = "order_retrier"

# order.state 共享流全量消费者（探针 1 实测 3 项）
STATE_CONSUMERS = {"order.retrier", "order.amender", "order.auditor"}

INITIAL_STATE = {
    "max_retries": 3,
    "backoff_base": 1.0,
    "attempts": {},
    "retried": 0,
    "gave_up": 0,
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


def _backoff(base, attempt, max_retries):
    """第二源：attempt<=max_retries → base×2^(attempt-1) 取 6 位；否则 0.0。"""
    if attempt <= max_retries:
        return _r(base * (2.0 ** (attempt - 1)))
    return 0.0


def _rejected(symbol, order_qty, as_of):
    """注入用自然形 rejected 状态载荷（order.state 产流形状）。"""
    return {"id": symbol, "status": "rejected", "filled_qty": 0, "order_qty": order_qty, "as_of": as_of}


def test_dsl_instance_and_wiring(full_graph):
    """【order_retrier｜用例｜合｜R-F04-178】DSL 实例、初态与装配（产流
    order.retry 悬空）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "订单重试",
        "role": "operator",
        "subscribe": ["order.state"],
        "produce": ["order.retry"],
        "params": {"max_retries": 3, "backoff_base": 1.0},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderRetrierBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.state"]
    assert body.produce == ["order.retry"]
    assert body.state == dict(INITIAL_STATE)
    assert body.max_retries == 3
    assert body.backoff_base == 1.0

    assert set(full_graph.engine.subscription_table["order.state"]) == STATE_CONSUMERS
    # 产流悬空：order.retry 无消费者（旁路留待执行段接线）
    assert full_graph.engine.subscription_table["order.retry"] == []
    assert _stream_decl("order.state") == {
        "name": "order.state",
        "schema": ["order.state"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("order.retry") == {
        "name": "order.retry",
        "schema": ["order.retry"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_40f_no_rejection(full_graph):
    """【order_retrier｜用例｜正｜R-F04-178】40 帧自然流无拒单：6 状态
    事件全部非 rejected——零输出，计数器仅批投递（events 6、
    passed 2）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, events=6, passed=2)
    assert full_graph.payloads("order.retry") == []
    assert full_graph.pushed("order.retry") == 0


def test_injected_backoff_ladder_and_give_up(full_graph):
    """【order_retrier｜用例｜正｜R-F04-178】注入一批 4×rejected R1＋1
    open R2（探针 2 S4 标定）：尝试序 1→3 retry 退避 1.0/2.0/4.0、
    第 4 次 give_up 0.0；open R2 计事件不出载荷；4 载荷逐字。"""
    full_graph.run(8)
    for _ in range(4):
        full_graph.submit(
            "order.state", "Evt", "order.state", "R1", _rejected("R1", 9, 9.6), ts=9.6,
        )
    full_graph.submit(
        "order.state", "Evt", "order.state", "R2",
        {"id": "R2", "status": "open", "filled_qty": 0, "order_qty": 5, "as_of": 9.6},
        ts=9.6,
    )
    full_graph.run(1)  # 帧 9：一批 5 事件
    state = full_graph.body(BODY_ID).state
    assert state == {
        "max_retries": 3,
        "backoff_base": 1.0,
        "attempts": {"R1": 4},
        "retried": 3,
        "gave_up": 1,
        "events": 5,
        "passed": 1,
    }
    expected = []
    for attempt in (1, 2, 3, 4):
        action = "retry" if attempt <= 3 else "give_up"
        expected.append(
            {
                "id": "R1",
                "action": action,
                "attempt": attempt,
                "max_retries": 3,
                "backoff": _backoff(1.0, attempt, 3),
                "order_qty": 9,
                "as_of": 9.6,
            }
        )
    payloads = full_graph.payloads("order.retry")
    assert payloads == expected
    assert [item["backoff"] for item in payloads] == [1.0, 2.0, 4.0, 0.0]
    # 悬流产流照计 pushed，无消费者永久 queued
    assert full_graph.pushed("order.retry") == 4
    assert all(record["status"] == "queued" for record in full_graph.trace_events(kind="order.retry"))


def test_injected_fifth_rejection_gives_up_again(full_graph):
    """【order_retrier｜用例｜合｜R-F04-178】第 5 次拒单：attempt 5 仍
    走 give_up（超过 max_retries 的每次都放弃，无重试风暴）。"""
    full_graph.run(8)
    for _ in range(4):
        full_graph.submit(
            "order.state", "Evt", "order.state", "R1", _rejected("R1", 9, 9.6), ts=9.6,
        )
    full_graph.run(1)
    # 第 5 次 rejected
    full_graph.submit(
        "order.state", "Evt", "order.state", "R1", _rejected("R1", 9, 10.8), ts=10.8,
    )
    full_graph.run(1)  # 帧 10
    state = full_graph.body(BODY_ID).state
    assert state == {
        "max_retries": 3,
        "backoff_base": 1.0,
        "attempts": {"R1": 5},
        "retried": 3,
        "gave_up": 2,
        "events": 5,
        "passed": 2,
    }
    payloads = full_graph.payloads("order.retry")
    assert len(payloads) == 5
    assert payloads[-1] == {
        "id": "R1",
        "action": "give_up",
        "attempt": 5,
        "max_retries": 3,
        "backoff": 0.0,
        "order_qty": 9,
        "as_of": 10.8,
    }


def test_injected_non_rejected_states_no_output(full_graph):
    """【order_retrier｜用例｜反｜R-F04-178】一批 rejected RX＋partial
    RY＋filled RZ＋open RW：仅 rejected 计尝试出载荷，其余状态只计
    事件（L5646-5647 continue）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.state", "Evt", "order.state", "RX", _rejected("RX", 7, 9.6), ts=9.6,
    )
    full_graph.submit(
        "order.state", "Evt", "order.state", "RY",
        {"id": "RY", "status": "partial", "filled_qty": 2, "order_qty": 8, "as_of": 9.6},
        ts=9.6,
    )
    full_graph.submit(
        "order.state", "Evt", "order.state", "RZ",
        {"id": "RZ", "status": "filled", "filled_qty": 5, "order_qty": 5, "as_of": 9.6},
        ts=9.6,
    )
    full_graph.submit(
        "order.state", "Evt", "order.state", "RW",
        {"id": "RW", "status": "open", "filled_qty": 0, "order_qty": 6, "as_of": 9.6},
        ts=9.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "max_retries": 3,
        "backoff_base": 1.0,
        "attempts": {"RX": 1},
        "retried": 1,
        "gave_up": 0,
        "events": 4,
        "passed": 1,
    }
    assert full_graph.payloads("order.retry") == [
        {
            "id": "RX",
            "action": "retry",
            "attempt": 1,
            "max_retries": 3,
            "backoff": _backoff(1.0, 1, 3),
            "order_qty": 7,
            "as_of": 9.6,
        }
    ]


def test_validation_direct_constructor():
    """【order_retrier｜用例｜反｜R-F04-178】直接构造 ValueError：最大
    重试次数 <1、退避基数 <=0 或 NaN 全拒绝；合法参数入初态。"""
    with pytest.raises(ValueError, match=r"最大重试次数必须 >=1: 0"):
        OrderRetrierBody(max_retries=0)
    with pytest.raises(ValueError, match=r"最大重试次数必须 >=1: -1"):
        OrderRetrierBody(max_retries=-1)
    with pytest.raises(ValueError, match=r"退避基数必须为正: 0.0"):
        OrderRetrierBody(backoff_base=0.0)
    with pytest.raises(ValueError, match=r"退避基数必须为正: -1.5"):
        OrderRetrierBody(backoff_base=-1.5)
    with pytest.raises(ValueError, match=r"退避基数必须为正: nan"):
        OrderRetrierBody(backoff_base=float("nan"))
    body = OrderRetrierBody(max_retries=1, backoff_base=0.5)
    assert body.state == {
        "max_retries": 1,
        "backoff_base": 0.5,
        "attempts": {},
        "retried": 0,
        "gave_up": 0,
        "events": 0,
        "passed": 0,
    }


def test_validation_factory_variants(make_graph):
    """【order_retrier｜用例｜反｜R-F04-178】工厂参数面：非整数/非数值
    类型前置拒绝；越界值经 ValueError 包装；合法变体入参生效。"""
    with pytest.raises(ConfigError, match=r"最大重试次数必须是整数: order.retrier（'x'）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_retries": "x"}))
    with pytest.raises(ConfigError, match=r"退避基数必须是数值: order.retrier（'x'）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"backoff_base": "x"}))
    with pytest.raises(ConfigError, match=r"订单重试 order.retrier 配置非法: 最大重试次数必须 >=1: 0"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_retries": 0}))
    with pytest.raises(ConfigError, match=r"订单重试 order.retrier 配置非法: 退避基数必须为正: 0.0"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"backoff_base": 0.0}))
    with pytest.raises(ConfigError, match=r"订单重试 order.retrier 配置非法: 退避基数必须为正: nan"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"backoff_base": float("nan")}))
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"max_retries": 5, "backoff_base": 2.5}))
    body = graph.body(BODY_ID)
    assert body.max_retries == 5
    assert body.backoff_base == 2.5
    assert body.state == {
        "max_retries": 5,
        "backoff_base": 2.5,
        "attempts": {},
        "retried": 0,
        "gave_up": 0,
        "events": 0,
        "passed": 0,
    }


def test_determinism_replay(full_graph, make_graph):
    """【order_retrier｜用例｜合｜R-F04-178】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.retry") == 0
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
