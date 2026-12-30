# -*- coding: utf-8 -*-
"""order_intent（订单意图生成）统一体完整测试——B08 order 域 8/9。

r_specific：R-F04-174（目标−当前差额：target = int(weight×notional/
    price)，delta = target−已成交持仓；delta>0 买差额、delta<0 减仓
    差额、delta=0 跳过；清仓（weight<=0）按持仓量平、无持仓跳过；
    position.update.delay 侧路累积持仓（DS-CYCLE-01 环延迟体
    exec.fill_handler.delay1 自 position.update 逐帧转发）；价格非正
    回退 10.0；输出 order.intent 九键全息载荷）。

§1 真实配置：BUSINESS_DSL 节点 order.intent_gen（type order_intent，
    无 params——工厂默认 notional 2000.0，subscribe [order.risk_ok,
    position.update.delay]，produce [order.intent]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：风控放行
    （order.risk_ok 单消费者）＋成交回写持仓（position.update 3 消
    费者：risk.drawdown/position.book/环延迟体；intent_gen 经
    position.update.delay 订购，40 帧内尾批滞留不入账——单批入缓
    冲、无后续批释放）→ order.intent_gen → order.intent（15 消费者
    共享流，订单域源头）。
§3 功能面：DSL 实例与初态、40 帧自然流 3 意图九键逐字（探针 1 锚
    定：weight 0.2×2000/价 → target 4、ts 不取整 26.399…9）、注入
    持仓带符号累积、清仓语义（默认 sell＋side 覆写）、无持仓清仓跳
    过、减仓差额＋零差额跳过、价格非正回退 10.0（双机制：0.0 falsy
    与 <=0 显式）、目标不足 1 股零跳过＋持仓 1 股边界卖出、notional
    变体（4000）＋工厂校验（数值前置/为正/直接构造无校验设计如实）、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderIntentBody L8675-8727 的差额/清仓/回退逻辑）从注入序列独
    立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderIntentBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.intent_gen"
NODE_TYPE = "order_intent"

# 输入共享流全量消费者（探针 1 实测＋任务 7 环延迟改线后实测）
RISK_OK_CONSUMERS = {"order.intent_gen"}
POSITION_CONSUMERS = {"risk.drawdown", "position.book", "exec.fill_handler.delay1"}
POSITION_DELAY_CONSUMERS = {"order.intent_gen"}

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

INITIAL_STATE = {"intents": 0, "last": {}, "positions": {}}

NOTIONAL = 2000.0

# 自然流三券（探针 1 实测：提交序、价格、weight 0.2）
NATURAL_WEIGHTS = [("000001.SZ", 82.132899), ("000858.SZ", 94.773134), ("600000.SH", 88.105347)]
NATURAL_TS = 26.39999999999999  # 时钟累积双精度浮点，ts 不取整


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


def _target(weight, price, notional=NOTIONAL):
    """第二源：目标股数 = int(weight × notional / price)。"""
    return int(weight * notional / price)


def _effective_price(price):
    """第二源：价格回退镜像（0.0 falsy 或 <=0 → 10.0）。"""
    value = float(price or 10.0)
    if value <= 0.0:
        value = 10.0
    return value


def _risk_ok_payload(symbol, weight, price=10.0, side=None):
    payload = {"id": symbol, "weight": weight, "price": price}
    if side is not None:
        payload["side"] = side
    return payload


def _position_payload(symbol, signed_qty):
    return {"id": symbol, "signed_qty": signed_qty}


def test_dsl_instance_and_wiring(full_graph):
    """【order_intent｜用例｜合｜R-F04-174】DSL 实例、初态与装配（无
    params 键——工厂默认 notional 2000.0）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "订单意图生成",
        "role": "operator",
        "subscribe": ["order.risk_ok", "position.update.delay"],
        "produce": ["order.intent"],
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderIntentBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.risk_ok", "position.update.delay"]
    assert body.produce == ["order.intent"]
    assert body.state == dict(INITIAL_STATE)
    assert body.notional == NOTIONAL

    assert set(full_graph.engine.subscription_table["order.risk_ok"]) == RISK_OK_CONSUMERS
    assert set(full_graph.engine.subscription_table["position.update"]) == POSITION_CONSUMERS
    assert set(full_graph.engine.subscription_table["position.update.delay"]) == POSITION_DELAY_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert _stream_decl("order.risk_ok") == {
        "name": "order.risk_ok",
        "schema": ["order.risk_ok"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("position.update")["capacity"] == 64
    assert _stream_decl("position.update.delay") == {
        "name": "position.update.delay",
        "schema": ["position.update"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("order.intent")["capacity"] == 64


def test_natural_flow_40f_three_intents_exact(full_graph):
    """【order_intent｜用例｜正｜R-F04-174】40 帧自然流：3 意图九键逐
    字（target=int(0.2×2000/价)=4、current 0、close_all False、
    weight 0.2 四位、price 六位镜像、ts 不取整 26.399…9）；positions
    保持空——成交回写单批入延迟体缓冲、无后续批释放（DS-CYCLE-01
    尾批滞留，任务 7 探针实测 40f/120f 同为空）；stats 尾单镜像。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    assert body.state == {
        "intents": 3,
        "last": {"id": "600000.SH", "side": "buy", "qty": 4},
        "positions": {},
    }
    expected = []
    for symbol, price in NATURAL_WEIGHTS:
        expected.append(
            {
                "id": symbol,
                "side": "buy",
                "qty": _target(0.2, price) - 0,
                "close_all": False,
                "target": _target(0.2, price),
                "current": 0,
                "weight": 0.2,
                "price": _r(price),
                "ts": NATURAL_TS,
            }
        )
    assert full_graph.payloads("order.intent") == expected
    assert [item["qty"] for item in full_graph.payloads("order.intent")] == [4, 4, 4]
    assert [item["target"] for item in full_graph.payloads("order.intent")] == [4, 4, 4]
    assert body.stats() == {"intents": 3, "last": {"id": "600000.SH", "side": "buy", "qty": 4}}


def test_injected_positions_signed_accumulation(full_graph):
    """【order_intent｜用例｜正｜R-F04-174】注入持仓带符号累积：批内
    顺序累加（+5/−2/缺省 0 键入账）、跨批再累加（P1 +6 → 11）；无
    risk_ok 事件零意图。"""
    full_graph.run(8)
    full_graph.submit("position.update.delay", "Evt", "position.update", "P1", _position_payload("P1", 5), ts=9.6)
    full_graph.submit("position.update.delay", "Evt", "position.update", "P2", _position_payload("P2", -2), ts=9.6)
    full_graph.submit("position.update.delay", "Evt", "position.update", "P3", {"id": "P3"}, ts=9.6)
    full_graph.run(1)  # 帧 9
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, positions={"P1": 5, "P2": -2, "P3": 0})
    assert full_graph.payloads("order.intent") == []
    full_graph.submit("position.update.delay", "Evt", "position.update", "P1", _position_payload("P1", 6), ts=10.8)
    full_graph.run(1)  # 帧 10
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, positions={"P1": 11, "P2": -2, "P3": 0})
    assert full_graph.pushed("order.intent") == 0


def test_injected_close_all_sells_position(full_graph):
    """【order_intent｜用例｜正｜R-F04-174】清仓语义（weight 0）：按持
    仓量平、默认 sell；side 覆写生效（buy 平仓单如实）。"""
    full_graph.run(8)
    full_graph.submit("position.update.delay", "Evt", "position.update", "IP", _position_payload("IP", 5), ts=9.6)
    full_graph.run(1)  # 帧 9：持仓 IP 5
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IP", _risk_ok_payload("IP", 0.0), ts=10.8)
    full_graph.run(1)  # 帧 10：清仓
    payloads = full_graph.payloads("order.intent")
    assert payloads == [
        {
            "id": "IP",
            "side": "sell",
            "qty": 5,
            "close_all": True,
            "target": 0,
            "current": 5,
            "weight": 0.0,
            "price": 10.0,
            "ts": 10.8,
        }
    ]
    assert full_graph.body(BODY_ID).state["last"] == {"id": "IP", "side": "sell", "qty": 5}
    # side 覆写：buy 平仓
    full_graph.submit("position.update.delay", "Evt", "position.update", "IP2", _position_payload("IP2", 3), ts=12.0)
    full_graph.run(1)  # 帧 11
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IP2", _risk_ok_payload("IP2", 0.0, side="buy"), ts=13.2)
    full_graph.run(1)  # 帧 12
    payloads = full_graph.payloads("order.intent")
    assert payloads[-1] == {
        "id": "IP2",
        "side": "buy",
        "qty": 3,
        "close_all": True,
        "target": 0,
        "current": 3,
        "weight": 0.0,
        "price": 10.0,
        "ts": 13.2,
    }


def test_injected_close_all_no_position_skipped(full_graph):
    """【order_intent｜用例｜反｜R-F04-174】无持仓清仓跳过（qty<=0 不
    产订单 L8689-8691）；零持仓（累积为 0）同样跳过。"""
    full_graph.run(8)
    # 无持仓
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IQ", _risk_ok_payload("IQ", 0.0), ts=9.6)
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    # 持仓累积为 0
    full_graph.submit("position.update.delay", "Evt", "position.update", "IQ0", _position_payload("IQ0", 3), ts=10.8)
    full_graph.run(1)
    full_graph.submit("position.update.delay", "Evt", "position.update", "IQ0", _position_payload("IQ0", -3), ts=12.0)
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state["positions"] == {"IQ0": 0}
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IQ0", _risk_ok_payload("IQ0", -0.1), ts=13.2)
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE, positions={"IQ0": 0})
    assert full_graph.payloads("order.intent") == []
    assert full_graph.pushed("order.intent") == 0


def test_injected_delta_sell_and_zero_delta_skipped(full_graph):
    """【order_intent｜用例｜合｜R-F04-174】减仓差额（target 6<持仓 11
    → sell 5）与零差额跳过（target 6==持仓 6 → 不下单）。"""
    full_graph.run(8)
    full_graph.submit("position.update.delay", "Evt", "position.update", "ID", _position_payload("ID", 11), ts=9.6)
    full_graph.run(1)
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "ID", _risk_ok_payload("ID", 0.3, price=100.0), ts=10.8)
    full_graph.run(1)  # 帧 10：target 6，delta −5
    payloads = full_graph.payloads("order.intent")
    target = _target(0.3, 100.0)
    assert target == 6
    assert payloads == [
        {
            "id": "ID",
            "side": "sell",
            "qty": 5,
            "close_all": False,
            "target": 6,
            "current": 11,
            "weight": 0.3,
            "price": 100.0,
            "ts": 10.8,
        }
    ]
    # 零差额：持仓恰为 target
    full_graph.submit("position.update.delay", "Evt", "position.update", "IE", _position_payload("IE", 6), ts=12.0)
    full_graph.run(1)
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IE", _risk_ok_payload("IE", 0.3, price=100.0), ts=13.2)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["positions"] == {"ID": 11, "IE": 6}
    assert state["intents"] == 1  # IE 零差额跳过
    assert len(full_graph.payloads("order.intent")) == 1


def test_injected_price_fallback_nonpositive(full_graph):
    """【order_intent｜用例｜合｜R-F04-174】价格非正回退 10.0：0.0 经
    falsy or 回退（L8683）、负值经 <=0 显式回退（L8684-8685）——
    双机制同效。"""
    full_graph.run(8)
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IF", _risk_ok_payload("IF", 0.3, price=0.0), ts=9.6)
    full_graph.run(1)
    payload = full_graph.payloads("order.intent")[-1]
    assert payload["price"] == 10.0
    assert payload["qty"] == _target(0.3, _effective_price(0.0))
    assert payload["qty"] == 60
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IF2", _risk_ok_payload("IF2", 0.3, price=-5.0), ts=10.8)
    full_graph.run(1)
    payload = full_graph.payloads("order.intent")[-1]
    assert payload == {
        "id": "IF2",
        "side": "buy",
        "qty": 60,
        "close_all": False,
        "target": 60,
        "current": 0,
        "weight": 0.3,
        "price": 10.0,
        "ts": 10.8,
    }


def test_injected_target_floor_zero_and_boundary(full_graph):
    """【order_intent｜用例｜合｜R-F04-174】目标不足 1 股：无持仓零跳
    过（int(0.02)=0、delta 0）；持仓 1 股边界——target 0<1 → sell 1
    （差额为负照常减仓）。"""
    full_graph.run(8)
    # 无持仓：target 0，delta 0 → 跳过
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IZ", _risk_ok_payload("IZ", 0.001, price=100.0), ts=9.6)
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert _target(0.001, 100.0) == 0
    # 持仓 1 股：target 0，delta −1 → sell 1
    full_graph.submit("position.update.delay", "Evt", "position.update", "IB", _position_payload("IB", 1), ts=10.8)
    full_graph.run(1)
    full_graph.submit("order.risk_ok", "Evt", "order.risk_ok", "IB", _risk_ok_payload("IB", 0.001, price=100.0), ts=12.0)
    full_graph.run(1)
    assert full_graph.payloads("order.intent") == [
        {
            "id": "IB",
            "side": "sell",
            "qty": 1,
            "close_all": False,
            "target": 0,
            "current": 1,
            "weight": 0.001,
            "price": 100.0,
            "ts": 12.0,
        }
    ]


def test_injected_notional_variant_and_factory_validation(make_graph):
    """【order_intent｜用例｜正｜R-F04-174】notional 变体 4000：target
    int(0.4×4000/88.105347)=18；工厂校验：非数值前置拒绝（_require_
    float）、非正拒绝（body 无校验——工厂专属防线，直接构造如实接
    受，设计如实 L8658-8659）。"""
    # 变体行为
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"notional": 4000.0}))
    body = graph.body(BODY_ID)
    assert body.notional == 4000.0
    graph.run(8)
    graph.submit(
        "order.risk_ok", "Evt", "order.risk_ok", "IN",
        _risk_ok_payload("IN", 0.4, price=88.105347), ts=9.6,
    )
    graph.run(1)
    payload = graph.payloads("order.intent")[-1]
    assert payload["target"] == _target(0.4, 88.105347, notional=4000.0)
    assert payload["target"] == 18
    assert payload == {
        "id": "IN",
        "side": "buy",
        "qty": 18,
        "close_all": False,
        "target": 18,
        "current": 0,
        "weight": 0.4,
        "price": 88.105347,
        "ts": 9.6,
    }
    # 工厂：非数值
    with pytest.raises(ConfigError, match=r"统一体 order.intent_gen 的 notional 必须是数值: 'x'"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"notional": "x"}))
    # 工厂：非正
    with pytest.raises(ConfigError, match=r"订单意图 notional 必须为正: order.intent_gen"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"notional": 0.0}))
    with pytest.raises(ConfigError, match=r"订单意图 notional 必须为正: order.intent_gen"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"notional": -3.0}))
    # 直接构造无校验（工厂专属防线）
    direct = OrderIntentBody(notional=0.0)
    assert direct.notional == 0.0
    assert direct.state == dict(INITIAL_STATE)


def test_determinism_replay(full_graph, make_graph):
    """【order_intent｜用例｜合｜R-F04-174】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.intent") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
