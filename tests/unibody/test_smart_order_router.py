# -*- coding: utf-8 -*-
"""smart_order_router（智能路由）统一体完整测试——B09 exec 域 6/10。

r_specific：R-F04-189（智能路由：订单＋交易所流动性/费用→交易所
    选择决策；state 路由状态）。每所评分 score=fee+impact_coef×qty/
    liquidity（_r(,8)），按（评分,id）排序取最优，备选全序透出；
    by_venue 计数；零/负量跳过。排序按（舍入评分,id）——平分按
    id 决胜（设计如实）。

§1 真实配置：BUSINESS_DSL 节点 exec.smart_router（type
    smart_order_router，params {venues [SIM 0.0003/5000, XSHG
    0.0002/3000, XSHE 0.00025/4000], impact_coef 0.5}；subscribe
    [order.intent]，produce [exec.route_decision]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.
    intent（15 消费者之一）→ exec.smart_router → exec.route_decision
    （旁路，无消费者）。路由决策为 advisory——路由真正的下游是
    order.routed 流上的撮合链（见 test_order_router.py）；本体系
    单测决策面本身。
§3 功能面：DSL 实例与初态；qty1 最优 XSHG（0.00036667）全载荷＋
    by_venue；qty2 平分 id 决胜 SIM（0.0005）；qty4 卖向 SIM
    （0.0007）＋状态（routed 3/by_venue SIM2-XSHG1-XSHE0）；零/负
    量跳过；纯费率变体（VA 0.0）；impact_coef 2.0 变体（SIM
    0.0019）；ctor 五反例＋工厂五反例；40 帧自然流 3 决策全 SIM
    0.0007（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    SmartOrderRouterBody L6497-6545 的评分与排序逻辑）从注入序列
    独立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import SmartOrderRouterBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.smart_router"
NODE_TYPE = "smart_order_router"

VENUES = [{"id": "SIM", "fee": 0.0003, "liquidity": 5000},
          {"id": "XSHG", "fee": 0.0002, "liquidity": 3000},
          {"id": "XSHE", "fee": 0.00025, "liquidity": 4000}]

INITIAL_STATE = {
    "venues": VENUES,
    "impact_coef": 0.5,
    "routed": 0,
    "by_venue": {"SIM": 0, "XSHG": 0, "XSHE": 0},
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


def _route_expected(venues, impact_coef, qty):
    """第二源：评分排序镜像（L6502-6523）。"""
    scored = []
    for venue in venues:
        liquidity = float(venue.get("liquidity", 0.0) or 0.0)
        if liquidity <= 0.0:
            continue
        score = float(venue.get("fee", 0.0) or 0.0) + impact_coef * qty / liquidity
        scored.append((venue["id"], _r(score, 8)))
    scored.sort(key=lambda item: (item[1], item[0]))
    return scored


def _submit_intent(g, symbol, qty, side="buy", ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": 20.0}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【smart_order_router｜用例｜合｜R-F04-189】DSL 实例、初态与装
    配（params venues 表＋impact_coef 0.5）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "智能路由",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["exec.route_decision"],
        "params": {"venues": VENUES, "impact_coef": 0.5},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, SmartOrderRouterBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["exec.route_decision"]
    assert body.state == dict(INITIAL_STATE)
    assert body.venues == VENUES
    assert body.impact_coef == 0.5
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert full_graph.engine.subscription_table["exec.route_decision"] == []


def test_route_qty1_basic(make_graph):
    """【smart_order_router｜用例｜正｜R-F04-189】qty1 最优 XSHG
    （0.00036667），备选全序；by_venue 计数（探针 S7 锚定）。"""
    g = make_graph()
    _submit_intent(g, "SR1", 1)
    g.run(1)
    scored = _route_expected(VENUES, 0.5, 1)
    assert scored == [("XSHG", 0.00036667), ("XSHE", 0.000375), ("SIM", 0.0004)]
    assert g.payloads("exec.route_decision") == [
        {"id": "SR1", "side": "buy", "qty": 1, "venue": "XSHG",
         "score": 0.00036667,
         "alternatives": [{"venue": "XSHG", "score": 0.00036667},
                          {"venue": "XSHE", "score": 0.000375},
                          {"venue": "SIM", "score": 0.0004}],
         "as_of": 0.0}
    ]
    assert g.body(BODY_ID).state["by_venue"] == {"SIM": 0, "XSHG": 1, "XSHE": 0}


def test_route_qty2_tiebreak_and_qty4(make_graph):
    """【smart_order_router｜用例｜合｜R-F04-189】qty2 平分按 id 决胜
    SIM（0.0005）；qty4 卖向 SIM（0.0007）；状态 routed 3（探针 S7
    锚定）。"""
    g = make_graph()
    _submit_intent(g, "SR1", 1, ts=0.0)
    g.run(1)
    _submit_intent(g, "SR2", 2, ts=1.2)
    g.run(1)
    scored2 = _route_expected(VENUES, 0.5, 2)
    assert scored2[0] == ("SIM", 0.0005)
    assert scored2 == [("SIM", 0.0005), ("XSHE", 0.0005), ("XSHG", 0.00053333)]
    last = g.payloads("exec.route_decision")[-1]
    assert (last["venue"], last["score"]) == ("SIM", 0.0005)
    _submit_intent(g, "SR3", 4, side="sell", ts=2.4)
    g.run(1)
    scored3 = _route_expected(VENUES, 0.5, 4)
    assert scored3 == [("SIM", 0.0007), ("XSHE", 0.00075), ("XSHG", 0.00086667)]
    last = g.payloads("exec.route_decision")[-1]
    assert (last["venue"], last["score"], last["side"]) == ("SIM", 0.0007, "sell")
    assert g.body(BODY_ID).state == {
        "venues": VENUES, "impact_coef": 0.5, "routed": 3,
        "by_venue": {"SIM": 2, "XSHG": 1, "XSHE": 0},
        "events": 3, "passed": 3,
    }


def test_zero_and_negative_qty_skip(make_graph):
    """【smart_order_router｜用例｜反｜R-F04-189】零量/负量意图跳过：
    routed 不增、无产出（探针 S7 锚定）。"""
    g = make_graph()
    _submit_intent(g, "SR1", 1, ts=0.0)
    g.run(1)
    _submit_intent(g, "SZ", 0, ts=3.6)
    _submit_intent(g, "SN", -1, ts=3.6)
    g.run(1)
    assert g.body(BODY_ID).state["routed"] == 1  # 仅 SR1，跳过不路由
    assert len(g.payloads("exec.route_decision")) == 1
    assert g.pushed("exec.route_decision") == 1


def test_pure_fee_variant(make_graph):
    """【smart_order_router｜用例｜正｜R-F04-189】纯费率变体（双所、
    impact_coef 0）：qty500 最优 VA（0.0）（探针 S7 锚定）。"""
    venues = [{"id": "VA", "fee": 0.0, "liquidity": 1000},
              {"id": "VB", "fee": 0.002, "liquidity": 1000000}]
    g = make_graph(dsl_variant(BODY_ID, params={"venues": venues, "impact_coef": 0.0},
                               replace_params=False))
    _submit_intent(g, "RV", 500)
    g.run(1)
    last = g.payloads("exec.route_decision")[-1]
    assert (last["venue"], last["score"]) == ("VA", 0.0)
    assert last["alternatives"] == [{"venue": "VA", "score": 0.0},
                                    {"venue": "VB", "score": 0.002}]
    assert _route_expected(venues, 0.0, 500) == [("VA", 0.0), ("VB", 0.002)]
    assert g.body(BODY_ID).state["venues"] == venues


def test_impact_coef_variant(make_graph):
    """【smart_order_router｜用例｜正｜R-F04-189】impact_coef 2.0 变
    体：qty4 评分 SIM 0.0019 最优（探针 S7 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"impact_coef": 2.0}))
    assert g.body(BODY_ID).impact_coef == 2.0
    _submit_intent(g, "RI", 4)
    g.run(1)
    scored = _route_expected(VENUES, 2.0, 4)
    assert scored == [("SIM", 0.0019), ("XSHE", 0.00225), ("XSHG", 0.00286667)]
    last = g.payloads("exec.route_decision")[-1]
    assert (last["venue"], last["score"]) == ("SIM", 0.0019)


def test_ctor_validation():
    """【smart_order_router｜用例｜反｜R-F04-189】ctor 五反例：空表/
    缺 id/负费率/零流动性/负冲击（探针 S11 锚定）。"""
    with pytest.raises(ValueError, match="交易所表不能为空"):
        SmartOrderRouterBody(venues=[])
    with pytest.raises(ValueError, match="交易所 id 不能为空"):
        SmartOrderRouterBody(venues=[{"fee": 0.1, "liquidity": 10}])
    with pytest.raises(ValueError, match="交易所费率必须 >=0"):
        SmartOrderRouterBody(venues=[{"id": "V", "fee": -0.1, "liquidity": 10}])
    with pytest.raises(ValueError, match="交易所流动性必须 >0"):
        SmartOrderRouterBody(venues=[{"id": "V", "fee": 0.1, "liquidity": 0}])
    with pytest.raises(ValueError, match="冲击系数必须 >=0"):
        SmartOrderRouterBody(venues=[{"id": "V", "fee": 0.1, "liquidity": 10}],
                             impact_coef=-1.0)


def test_factory_configerror(make_graph):
    """【smart_order_router｜用例｜反｜R-F04-189】工厂 ConfigError 五
    反例（探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"交易所表必须是列表: exec\.smart_router（'notalist'）"):
        make_graph(dsl_variant(BODY_ID, params={"venues": "notalist"}))
    with pytest.raises(ConfigError,
                       match=r"冲击系数必须是数值: exec\.smart_router（'k'）"):
        make_graph(dsl_variant(BODY_ID, params={"impact_coef": "k"}))
    with pytest.raises(ConfigError,
                       match="智能路由 exec.smart_router 配置非法: 交易所表不能为空"):
        make_graph(dsl_variant(BODY_ID, params={"venues": []}))
    with pytest.raises(ConfigError,
                       match="智能路由 exec.smart_router 配置非法: 交易所 id 不能为空"):
        make_graph(dsl_variant(BODY_ID, params={
            "venues": [{"id": "", "fee": 0.1, "liquidity": 10}]}))
    with pytest.raises(ConfigError,
                       match="智能路由 exec.smart_router 配置非法: 冲击系数必须 >=0: -1.0"):
        make_graph(dsl_variant(BODY_ID, params={"impact_coef": -1}))


def test_natural_flow_routes(full_graph):
    """【smart_order_router｜用例｜合｜R-F04-189】40 帧自然流：3 意图
    决策全 SIM 0.0007，状态逐字（探针 1 锚定；第二源复核）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "venues": VENUES, "impact_coef": 0.5, "routed": 3,
        "by_venue": {"SIM": 3, "XSHG": 0, "XSHE": 0},
        "events": 3, "passed": 1,
    }
    decisions = full_graph.payloads("exec.route_decision")
    assert len(decisions) == 3
    for payload in decisions:
        assert payload["venue"] == "SIM"
        assert payload["score"] == 0.0007
    assert _route_expected(VENUES, 0.5, 4) == [
        ("SIM", 0.0007), ("XSHE", 0.00075), ("XSHG", 0.00086667)]


def test_determinism_replay(full_graph, make_graph):
    """【smart_order_router｜用例｜合｜R-F04-189】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.route_decision") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
