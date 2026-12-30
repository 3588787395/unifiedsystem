# -*- coding: utf-8 -*-
"""transaction_cost_model（交易成本模型）统一体完整测试——B09 exec 域 5/10。

r_specific：R-F04-194（交易成本模型：成交/订单簿状态→交易成本估
    计；state 成本模型参数）。每笔成交分解成本：commission=
    commission_rate×名义额、spread_cost=spread_bp/1e4×名义额、
    impact_cost=impact_coef×sqrt(qty/impact_ref_qty)×名义额、fee=
    回报费用透传、total=四项合计。qty 取整、名义额=_r(qty×price)。
    跳过（零量/零价/负价）不计数。advisory 旁路（exec.cost 无消费
    者）。

§1 真实配置：BUSINESS_DSL 节点 exec.cost_model（type
    transaction_cost_model，params {commission_rate 0.0002,
    spread_bp 2.0, impact_coef 0.0001, impact_ref_qty 1000}；
    subscribe [fill.report]，produce [exec.cost]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：fill.
    report（8 消费者之一）→ exec.cost_model → exec.cost（旁路，
    无消费者）。本体系不经意图链，直接注入 fill.report 即测。
§3 功能面：DSL 实例与初态；基础分解（1000.0/0.2/0.2/0.01/0.5/
    0.91 探针 S10 锚定）；total_cost 跨笔累计 1.32；跳过反例（零
    量/零价/负价）；sell 同式；参数变体（佣金 1.0/价差 0.5/冲击
    0.0/合计 1.5）；参考量=qty 时 sqrt=1（2000.0/0.4/0.4/0.2/
    0.0/1.0）；浮点 qty 取整（12.7→12/名义额 120.0）；ctor 四参
    反例＋NaN＋工厂四反例；40 帧自然流 3 笔逐字（探针 1 锚定）；
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    TransactionCostModelBody L6819-6875 的分解公式）从注入序列独
    立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import math

import pytest

from bodies.business import TransactionCostModelBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.cost_model"
NODE_TYPE = "transaction_cost_model"

DEFAULT_PARAMS = {
    "commission_rate": 0.0002,
    "spread_bp": 2.0,
    "impact_coef": 0.0001,
    "impact_ref_qty": 1000,
}

INITIAL_STATE = {
    "commission_rate": 0.0002,
    "spread_bp": 2.0,
    "impact_coef": 0.0001,
    "impact_ref_qty": 1000.0,
    "costed": 0,
    "total_cost": 0.0,
    "events": 0,
    "passed": 0,
}

# 自然流三笔（探针 1 锚定）
NATURAL_COSTS = [
    (328.69586, 0.065739, 0.065739, 0.002079, 0.098609, 0.232166),
    (379.282084, 0.075856, 0.075856, 0.002399, 0.113785, 0.267896),
    (352.5976, 0.07052, 0.07052, 0.00223, 0.105779, 0.249049),
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _cost_expected(fill, commission_rate=0.0002, spread_bp=2.0,
                   impact_coef=0.0001, impact_ref_qty=1000.0):
    """第二源：成本分解镜像（L6833-6861）。"""
    qty = int(fill["qty"])
    price = float(fill["price"])
    notional = _r(qty * price)
    commission = _r(commission_rate * notional)
    spread_cost = _r(spread_bp / 10000.0 * notional)
    impact_cost = _r(impact_coef * math.sqrt(qty / impact_ref_qty) * notional)
    fee = _r(float(fill.get("fee", 0.0) or 0.0))
    total = _r(commission + spread_cost + impact_cost + fee)
    return notional, commission, spread_cost, impact_cost, fee, total


def _submit_fill(g, symbol, qty, price, side="buy", fee=0.0, ts=0.0):
    g.submit("fill.report", "Evt", "fill.report", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": price,
              "fee": fee}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【transaction_cost_model｜用例｜合｜R-F04-194】DSL 实例、初态
    与装配（params 四键；旁路输出）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "交易成本模型",
        "role": "operator",
        "subscribe": ["fill.report"],
        "produce": ["exec.cost"],
        "params": dict(DEFAULT_PARAMS),
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, TransactionCostModelBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["fill.report"]
    assert body.produce == ["exec.cost"]
    assert body.state == dict(INITIAL_STATE)
    assert BODY_ID in full_graph.engine.subscription_table["fill.report"]
    assert full_graph.engine.subscription_table["exec.cost"] == []


def test_basic_cost_and_accumulation(make_graph):
    """【transaction_cost_model｜用例｜正｜R-F04-194】基础分解＋第二笔
    零费＋total_cost 跨笔累计 1.32（探针 S10 锚定）。"""
    g = make_graph()
    _submit_fill(g, "CM1", 10, 100.0, fee=0.5, ts=0.0)
    g.run(1)
    mirror = _cost_expected({"qty": 10, "price": 100.0, "fee": 0.5})
    assert mirror == (1000.0, 0.2, 0.2, 0.01, 0.5, 0.91)
    assert g.payloads("exec.cost") == [
        {"id": "CM1", "side": "buy", "qty": 10, "price": 100.0,
         "notional": 1000.0, "commission": 0.2, "spread_cost": 0.2,
         "impact_cost": 0.01, "fee": 0.5, "total": 0.91, "as_of": 0.0}
    ]
    assert g.body(BODY_ID).state == {
        "commission_rate": 0.0002, "spread_bp": 2.0, "impact_coef": 0.0001,
        "impact_ref_qty": 1000.0, "costed": 1, "total_cost": 0.91,
        "events": 1, "passed": 1,
    }
    _submit_fill(g, "CM2", 10, 100.0, ts=1.2)
    g.run(1)
    assert g.payloads("exec.cost")[-1] == {
        "id": "CM2", "side": "buy", "qty": 10, "price": 100.0,
        "notional": 1000.0, "commission": 0.2, "spread_cost": 0.2,
        "impact_cost": 0.01, "fee": 0.0, "total": 0.41, "as_of": 1.2}
    assert g.body(BODY_ID).state["total_cost"] == 1.32


def test_skips_zero_qty_zero_price_negative(make_graph):
    """【transaction_cost_model｜用例｜反｜R-F04-194】零量/零价/负价
    成交跳过：不产出、不计数（探针 S10 锚定）。"""
    g = make_graph()
    _submit_fill(g, "CM1", 10, 100.0, fee=0.5, ts=0.0)
    g.run(1)
    _submit_fill(g, "CZ", 0, 100.0, ts=2.4)
    _submit_fill(g, "CP", 5, 0.0, ts=2.4)
    _submit_fill(g, "CN", 5, -1.0, ts=2.4)
    g.run(1)
    assert len(g.payloads("exec.cost")) == 1  # 仅 CM1，跳过不产出
    assert g.body(BODY_ID).state["costed"] == 1
    assert g.body(BODY_ID).state["events"] == 1


def test_sell_same_math_and_pushed(make_graph):
    """【transaction_cost_model｜用例｜合｜R-F04-194】sell 同式
    （0.41）；旁路流推送计数 3（探针 S10 锚定）。"""
    g = make_graph()
    _submit_fill(g, "CM1", 10, 100.0, fee=0.5, ts=0.0)
    g.run(1)
    _submit_fill(g, "CM2", 10, 100.0, ts=1.2)
    g.run(1)
    _submit_fill(g, "CS", 10, 100.0, side="sell", ts=3.6)
    g.run(1)
    last = g.payloads("exec.cost")[-1]
    assert (last["side"], last["total"]) == ("sell", 0.41)
    assert g.pushed("exec.cost") == 3


def test_variant_params(make_graph):
    """【transaction_cost_model｜用例｜正｜R-F04-194】参数变体（佣金率
    0.001/半价差 5.0/冲击 0.0/参考量 100）→ 1.0/0.5/0.0/1.5（探针
    S10 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={
        "commission_rate": 0.001, "spread_bp": 5.0, "impact_coef": 0.0,
        "impact_ref_qty": 100.0}))
    _submit_fill(g, "CV", 10, 100.0, ts=0.0)
    g.run(1)
    assert g.payloads("exec.cost") == [
        {"id": "CV", "side": "buy", "qty": 10, "price": 100.0,
         "notional": 1000.0, "commission": 1.0, "spread_cost": 0.5,
         "impact_cost": 0.0, "fee": 0.0, "total": 1.5, "as_of": 0.0}
    ]
    assert g.payloads("exec.cost")[0]["total"] == _cost_expected(
        {"qty": 10, "price": 100.0, "fee": 0.0}, 0.001, 5.0, 0.0, 100.0)[-1]
    assert g.body(BODY_ID).state == {
        "commission_rate": 0.001, "spread_bp": 5.0, "impact_coef": 0.0,
        "impact_ref_qty": 100.0, "costed": 1, "total_cost": 1.5,
        "events": 1, "passed": 1,
    }


def test_ref_qty_sqrt_one(make_graph):
    """【transaction_cost_model｜用例｜正｜R-F04-194】参考量=qty 时
    sqrt=1：1000 股@2.0 → (2000.0, 0.4, 0.4, 0.2, 0.0, 1.0)（探针
    S10 锚定）。"""
    g = make_graph()
    _submit_fill(g, "CR", 1000, 2.0, ts=0.0)
    g.run(1)
    mirror = _cost_expected({"qty": 1000, "price": 2.0, "fee": 0.0})
    assert mirror == (2000.0, 0.4, 0.4, 0.2, 0.0, 1.0)
    last = g.payloads("exec.cost")[-1]
    assert (last["notional"], last["commission"], last["spread_cost"],
            last["impact_cost"], last["fee"], last["total"]) == mirror


def test_float_qty_int(make_graph):
    """【transaction_cost_model｜用例｜合｜R-F04-194】浮点 qty 取整：
    12.7→12，名义额 120.0（探针 S10 锚定）。"""
    g = make_graph()
    _submit_fill(g, "CF", 12.7, 10.0, ts=0.0)
    g.run(1)
    last = g.payloads("exec.cost")[-1]
    assert (last["qty"], last["notional"]) == (12, 120.0)


def test_ctor_validation():
    """【transaction_cost_model｜用例｜反｜R-F04-194】ctor 四参范围反
    例＋NaN（探针 S11 锚定）。"""
    with pytest.raises(ValueError, match="佣金率必须 >=0"):
        TransactionCostModelBody(commission_rate=-0.1)
    with pytest.raises(ValueError, match="半价差必须 >=0"):
        TransactionCostModelBody(spread_bp=-1.0)
    with pytest.raises(ValueError, match="冲击系数必须 >=0"):
        TransactionCostModelBody(impact_coef=-1.0)
    with pytest.raises(ValueError, match="冲击参考量必须 >0"):
        TransactionCostModelBody(impact_ref_qty=0)
    with pytest.raises(ValueError, match="佣金率必须 >=0"):
        TransactionCostModelBody(commission_rate=float("nan"))


def test_factory_configerror(make_graph):
    """【transaction_cost_model｜用例｜反｜R-F04-194】工厂 ConfigError
    四反例（探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"commission_rate 必须是数值: exec\.cost_model（'a'）"):
        make_graph(dsl_variant(BODY_ID, params={"commission_rate": "a"}))
    with pytest.raises(ConfigError,
                       match="交易成本模型 exec.cost_model 配置非法: 佣金率必须 >=0: -0.1"):
        make_graph(dsl_variant(BODY_ID, params={"commission_rate": -0.1}))
    with pytest.raises(ConfigError,
                       match="交易成本模型 exec.cost_model 配置非法: 半价差必须 >=0: -1.0"):
        make_graph(dsl_variant(BODY_ID, params={"spread_bp": -1}))
    with pytest.raises(ConfigError,
                       match="交易成本模型 exec.cost_model 配置非法: 冲击参考量必须 >0: 0.0"):
        make_graph(dsl_variant(BODY_ID, params={"impact_ref_qty": 0}))


def test_natural_flow_costs(full_graph):
    """【transaction_cost_model｜用例｜合｜R-F04-194】40 帧自然流：3 笔
    成本逐字＋total_cost 0.749111（探针 1 锚定；第二源镜像复核）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert {key: state[key] for key in
            ("commission_rate", "spread_bp", "impact_coef", "impact_ref_qty")} == {
        "commission_rate": 0.0002, "spread_bp": 2.0, "impact_coef": 0.0001,
        "impact_ref_qty": 1000.0}
    assert (state["costed"], state["total_cost"], state["events"],
            state["passed"]) == (3, 0.749111, 3, 1)
    payloads = full_graph.payloads("exec.cost")
    assert len(payloads) == 3
    for expected, payload in zip(NATURAL_COSTS, payloads):
        assert (payload["notional"], payload["commission"],
                payload["spread_cost"], payload["impact_cost"],
                payload["fee"], payload["total"]) == expected
        mirror = _cost_expected({"qty": payload["qty"], "price": payload["price"],
                                 "fee": payload["fee"]})
        assert (payload["notional"], payload["commission"], payload["spread_cost"],
                payload["impact_cost"], payload["fee"], payload["total"]) == mirror


def test_determinism_replay(full_graph, make_graph):
    """【transaction_cost_model｜用例｜合｜R-F04-194】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.cost") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
