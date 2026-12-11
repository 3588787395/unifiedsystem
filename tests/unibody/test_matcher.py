# -*- coding: utf-8 -*-
"""matcher（模拟撮合）统一体完整测试——B09 exec 域 1/10（双 R）。

r_specific：R-F04-193（模拟撮合：订单→模拟成交回报；买价上浮 1.0005、
    非买一律下压 0.9995；价<=0 回退 10.0；费=价×|量|×fee_rate）＋
    R-F02-184（撮合作为受约束状态机统一体：fills/last 状态推进）。
    fee_rate 工厂默认 0.0003；负费率无防线（设计如实）。

§1 真实配置：BUSINESS_DSL 节点 exec.matcher（type matcher，无 params
    键——工厂默认 fee_rate 0.0003；subscribe [order.routed]，
    produce [fill.report]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.routed
    （3 消费者：状态跟踪＋审计＋撮合）→ exec.matcher → fill.report
    （8 消费者：跟踪/审计/滑点/分析/成本/TCA/成交处理/看板——执行
    段核心回汇报文）。
§3 功能面：DSL 实例与初态；买卖双向成交（探针 S1：100.05/99.95、费
    0.30015/0.29985）；零量/缺价/零价/负价回退 10.0（10.005、费
    0.030015）；auto 侧走卖式（39.98）；close_all 透传；fee_rate 变体
    ＋负费率设计如实＋类型反例 ConfigError；交付链 8 消费者；40 帧自
    然流 3 成交逐字（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    MatcherBody L8802-8841 的撮合定价与费率逻辑）从注入序列独立复
    算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import MatcherBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.matcher"
NODE_TYPE = "matcher"

# 输入输出流消费者（探针实测交付序）
ROUTED_CONSUMERS = ["order.state_tracker", "order.auditor", "exec.matcher"]
FILL_CONSUMERS = [
    "order.state_tracker",
    "order.auditor",
    "exec.slippage",
    "exec.analyzer",
    "exec.cost_model",
    "perf.tca",
    "exec.fill_handler",
    "view.dashboard",
]
# position.update 消费者（交付序；任务 7 §②#1 改线后实测——数量仍 3）
POSITION_UPDATE_CONSUMERS = ["risk.drawdown", "position.book", "exec.fill_handler.delay1"]

INITIAL_STATE = {"fills": 0, "last": {}}

# 自然流三成交（探针 1 锚定：意图迭代 26，fill 迭代 28）
NATURAL_FILLS = [
    ("000001.SZ", 82.173965, 0.098609),
    ("000858.SZ", 94.820521, 0.113785),
    ("600000.SH", 88.1494, 0.105779),
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _fill_expected(payload, subject, fee_rate=0.0003):
    """第二源：撮合镜像（L8806-8841）——每事件一回报。"""
    entity_id = str(payload.get("id") or subject)
    side = str(payload.get("side") or "buy")
    qty = int(payload.get("qty", 0) or 0)
    base_price = float(payload.get("price", 10.0) or 10.0)
    if base_price <= 0.0:
        base_price = 10.0
    price = _r(base_price * (1.0005 if side == "buy" else 0.9995))
    fee = _r(price * abs(qty) * fee_rate)
    return {
        "id": entity_id,
        "side": side,
        "qty": qty,
        "close_all": bool(payload.get("close_all")),
        "price": price,
        "fee": fee,
        "ts": float(payload["ts"]),
    }


def test_dsl_instance_and_wiring(full_graph):
    """【matcher｜用例｜合｜R-F02-184】DSL 实例、初态与装配（无
    params 键——工厂默认 fee_rate 0.0003）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "模拟撮合",
        "role": "operator",
        "subscribe": ["order.routed"],
        "produce": ["fill.report"],
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, MatcherBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.routed"]
    assert body.produce == ["fill.report"]
    assert body.state == dict(INITIAL_STATE)
    assert body.fee_rate == 0.0003

    assert full_graph.engine.subscription_table["order.routed"] == ROUTED_CONSUMERS
    assert full_graph.engine.subscription_table["fill.report"] == FILL_CONSUMERS
    assert _stream_decl("order.routed") == {
        "name": "order.routed",
        "schema": ["order.routed"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("fill.report")["capacity"] == 64


def test_basic_buy_and_sell_fills(make_graph):
    """【matcher｜用例｜正｜R-F04-193】买卖双向成交：买 ×1.0005、
    卖 ×0.9995，费=价×|量|×费率（探针 S1 锚定）。"""
    g = make_graph()
    buy = {"id": "M1", "side": "buy", "qty": 10, "price": 100.0,
           "close_all": False, "ts": 0.0}
    g.submit("order.routed", "Evt", "order.routed", "M1", dict(buy), ts=0.0)
    g.run(1)
    assert g.payloads("fill.report") == [_fill_expected(buy, "M1")]
    assert g.payloads("fill.report")[0]["price"] == 100.05
    assert g.payloads("fill.report")[0]["fee"] == 0.30015
    assert g.body(BODY_ID).state == {
        "fills": 1,
        "last": {"id": "M1", "side": "buy", "qty": 10, "price": 100.05},
    }
    sell = {"id": "M2", "side": "sell", "qty": 10, "price": 100.0, "ts": 1.2}
    g.submit("order.routed", "Evt", "order.routed", "M2", dict(sell), ts=1.2)
    g.run(1)
    assert g.payloads("fill.report")[-1] == _fill_expected(sell, "M2")
    assert g.payloads("fill.report")[-1]["price"] == 99.95
    assert g.payloads("fill.report")[-1]["fee"] == 0.29985
    assert g.body(BODY_ID).state["fills"] == 2


def test_edge_qty_price_side_and_close_all(make_graph):
    """【matcher｜用例｜合｜R-F04-193】零量成交、缺价/零价/负价回退
    10.0、auto 侧走卖式、close_all 透传（探针 S1 逐字锚定）。"""
    g = make_graph()
    cases = [
        ({"id": "M3", "side": "buy", "qty": 0, "price": 50.0, "ts": 2.4},
         50.025, 0.0),  # 零量：费 0
        ({"id": "M4", "side": "buy", "qty": 10, "ts": 3.6}, 10.005, 0.030015),
        ({"id": "M5", "side": "buy", "qty": 10, "price": 0, "ts": 4.8},
         10.005, 0.030015),
        ({"id": "M6", "side": "buy", "qty": 10, "price": -5.0, "ts": 6.0},
         10.005, 0.030015),
        ({"id": "M7", "side": "auto", "qty": 2, "price": 40.0, "ts": 7.2},
         39.98, 0.023988),  # 非买一律卖式
        ({"id": "M8", "side": "buy", "qty": 1, "price": 30.0,
          "close_all": True, "ts": 8.4}, 30.015, 0.0090045),
    ]
    fills = []
    for payload, price, _fee in cases:
        g.submit("order.routed", "Evt", "order.routed", payload["id"],
                 dict(payload), ts=payload["ts"])
        g.run(1)
        fills.append(g.payloads("fill.report")[-1])
    for (payload, price, _fee), fill in zip(cases, fills):
        assert fill == _fill_expected(payload, payload["id"])
        assert fill["price"] == price
    assert fills[0]["fee"] == 0.0
    assert fills[1]["fee"] == fills[2]["fee"] == fills[3]["fee"] == 0.030015
    assert fills[4] == {"id": "M7", "side": "auto", "qty": 2,
                        "close_all": False, "price": 39.98,
                        "fee": 0.023988, "ts": 7.2}
    assert fills[5]["close_all"] is True
    assert g.body(BODY_ID).state == {
        "fills": 6,
        "last": {"id": "M8", "side": "buy", "qty": 1, "price": 30.015},
    }


def test_fee_rate_variant_and_negative(make_graph):
    """【matcher｜用例｜正｜R-F04-193】fee_rate 变体生效；负费率无
    防线（工厂 _require_float 只查数值性——设计如实，负费成交照常）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"fee_rate": 0.001}))
    assert g.body(BODY_ID).fee_rate == 0.001
    payload = {"id": "MV", "side": "buy", "qty": 10, "price": 100.0, "ts": 0.0}
    g.submit("order.routed", "Evt", "order.routed", "MV", dict(payload), ts=0.0)
    g.run(1)
    assert g.payloads("fill.report")[-1] == _fill_expected(payload, "MV", 0.001)
    assert g.payloads("fill.report")[-1]["fee"] == _r(100.05 * 10 * 0.001)

    g2 = make_graph(dsl_variant(BODY_ID, params={"fee_rate": -0.1}))
    assert g2.body(BODY_ID).fee_rate == -0.1
    g2.submit("order.routed", "Evt", "order.routed", "MN", dict(payload), ts=0.0)
    g2.run(1)
    assert g2.payloads("fill.report")[-1] == _fill_expected(payload, "MN", -0.1)
    assert g2.payloads("fill.report")[-1]["fee"] == _r(100.05 * 10 * -0.1)


def test_fee_rate_type_configerror(make_graph):
    """【matcher｜用例｜反｜R-F04-193】fee_rate 非数值 → 工厂
    ConfigError（_require_float 消息逐段）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl_variant(BODY_ID, params={"fee_rate": "abc"}))
    message = str(excinfo.value)
    assert "统一体 exec.matcher 的 fee_rate 必须是数值" in message
    assert "'abc'" in message


def test_downstream_propagation(make_graph):
    """【matcher｜用例｜合｜R-F02-184】交付链：routed 注入帧内即交付，
    fill 下一帧交付 8 消费者，成交处理转 signed position.update。"""
    g = make_graph()
    g.submit("order.routed", "Evt", "order.routed", "D1",
             {"id": "D1", "side": "buy", "qty": 3, "price": 20.0}, ts=0.0)
    g.run(3)
    rec = g.trace_events(kind="fill.report")[0]
    assert rec["status"] == "processed"
    assert rec["bodies"] == FILL_CONSUMERS
    assert g.body("exec.fill_handler").state["handled"] == 1
    pos_rec = g.trace_events(kind="position.update")[0]
    assert pos_rec["bodies"] == POSITION_UPDATE_CONSUMERS
    pos = g.payloads("position.update")
    assert len(pos) == 1
    assert pos[0]["id"] == "D1"
    assert pos[0]["signed_qty"] == 3


def test_natural_flow_fills(full_graph):
    """【matcher｜用例｜合｜R-F04-193】40 帧自然流：3 意图经路由撮合
    成 3 fill，价费逐字（探针 1 锚定；第二源镜像复算复核）。"""
    full_graph.run(40)
    fills = full_graph.payloads("fill.report")
    assert len(fills) == 3
    for (symbol, price, fee), fill in zip(NATURAL_FILLS, fills):
        assert fill["id"] == symbol
        assert fill["qty"] == 4
        assert fill["price"] == price
        assert fill["fee"] == fee
    assert full_graph.body(BODY_ID).state == {
        "fills": 3,
        "last": {"id": "600000.SH", "side": "buy", "qty": 4, "price": 88.1494},
    }
    # 下游同步：跟踪器终态 filled、成交处理 3 笔
    tracker = full_graph.body("order.state_tracker").state
    assert all(rec["status"] == "filled" and rec["filled"] == 4
               for rec in tracker["orders"].values())
    assert full_graph.body("exec.fill_handler").state == {
        "handled": 3,
        "last": {"id": "600000.SH", "signed_qty": 4},
    }


def test_determinism_replay(full_graph, make_graph):
    """【matcher｜用例｜合｜R-F02-184】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("fill.report") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
