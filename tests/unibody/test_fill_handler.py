# -*- coding: utf-8 -*-
"""fill_handler（成交处理）统一体完整测试——B09 exec 域 2/10。

r_specific：R-F04-192（成交回报处理：交易所成交回报→标准化
    FillEvent；state 已处理的成交）。买 +qty、非买一律 −qty；载荷全
    息透传＋signed_qty/id 加标；无 kind 检查、无 ctor 校验（设计如
    实，按流订阅语义）。

§1 真实配置：BUSINESS_DSL 节点 exec.fill_handler（type
    fill_handler，无 params 键；subscribe [fill.report]，
    produce [position.update]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    fill.report（8 消费者）→ exec.fill_handler → position.update
    （3 消费者：回撤、持仓簿、环延迟体——成交落地持仓的咽喉；意图
    生成经 position.update.delay 订购，任务 7 §②#1 改线）。
§3 功能面：DSL 实例与初态；买/卖带符号持仓变化（探针 S2：+4/−7）；
    缺 side 默认 buy、附加键透传、subject 回退 id；计数与 last 尾
    单；position.update 交付 3 消费者；40 帧自然流 3 笔 signed
    （探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    FillHandlerBody L8870-8893 的带符号翻译与加标逻辑）从注入序列
    独立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import FillHandlerBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "exec.fill_handler"
NODE_TYPE = "fill_handler"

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
# position.update 消费者（注册序；任务 7 §②#1 改线后实测：意图生成改订
# position.update.delay，环延迟体补位——数量仍 3）
POSITION_UPDATE_CONSUMERS = ["risk.drawdown", "position.book", "exec.fill_handler.delay1"]

INITIAL_STATE = {"handled": 0, "last": {}}

# 自然流三成交（探针 1 锚定）
NATURAL_SIGNED = [("000001.SZ", 4), ("000858.SZ", 4), ("600000.SH", 4)]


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


def _update_expected(payload, subject):
    """第二源：成交翻译镜像（L8873-8892）。"""
    out = dict(payload)
    entity_id = str(payload.get("id") or subject)
    side = str(payload.get("side") or "buy")
    qty = int(payload.get("qty", 0) or 0)
    signed = qty if side == "buy" else -qty
    out["signed_qty"] = signed
    out["id"] = entity_id
    return out


def test_dsl_instance_and_wiring(full_graph):
    """【fill_handler｜用例｜合｜R-F04-192】DSL 实例、初态与装配
    （无 params 键——工厂无参）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "成交处理",
        "role": "operator",
        "subscribe": ["fill.report"],
        "produce": ["position.update"],
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, FillHandlerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["fill.report"]
    assert body.produce == ["position.update"]
    assert body.state == dict(INITIAL_STATE)

    assert full_graph.engine.subscription_table["fill.report"] == FILL_CONSUMERS
    assert full_graph.engine.subscription_table["position.update"] == POSITION_UPDATE_CONSUMERS
    assert _stream_decl("position.update") == {
        "name": "position.update",
        "schema": ["position.update"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }


def test_buy_and_sell_signed_updates(make_graph):
    """【fill_handler｜用例｜正｜R-F04-192】买 +4、卖 −7；载荷全息透传；
    last 尾单与计数推进（探针 S2 锚定）。"""
    g = make_graph()
    buy = {"id": "F1", "side": "buy", "qty": 4, "price": 82.5,
           "fee": 0.1, "close_all": False, "ts": 1.5}
    g.submit("fill.report", "Evt", "fill.report", "F1", dict(buy), ts=1.5)
    g.run(1)
    assert g.payloads("position.update") == [_update_expected(buy, "F1")]
    assert g.payloads("position.update")[0]["signed_qty"] == 4
    assert g.body(BODY_ID).state == {
        "handled": 1, "last": {"id": "F1", "signed_qty": 4},
    }
    sell = {"id": "F2", "side": "sell", "qty": 7, "price": 9.0, "fee": 0.0, "ts": 2.4}
    g.submit("fill.report", "Evt", "fill.report", "F2", dict(sell), ts=2.4)
    g.run(1)
    assert g.payloads("position.update")[-1] == _update_expected(sell, "F2")
    assert g.payloads("position.update")[-1]["signed_qty"] == -7
    assert g.body(BODY_ID).state == {
        "handled": 2, "last": {"id": "F2", "signed_qty": -7},
    }


def test_missing_side_and_passthrough(make_graph):
    """【fill_handler｜用例｜合｜R-F04-192】缺 side 默认 buy；附加键
    （memo）原样透传；计数三笔（探针 S2 锚定）。"""
    g = make_graph()
    fill3 = {"id": "F3", "qty": 3, "price": 5.0, "memo": "x", "ts": 3.6}
    g.submit("fill.report", "Evt", "fill.report", "F3", dict(fill3), ts=3.6)
    g.run(1)
    last = g.payloads("position.update")[-1]
    assert last == _update_expected(fill3, "F3")
    assert last["signed_qty"] == 3  # 无 side → buy
    assert last["memo"] == "x"
    assert g.body(BODY_ID).state["handled"] == 1
    assert g.body(BODY_ID).state["last"] == {"id": "F3", "signed_qty": 3}


def test_subject_fallback_and_zero_qty(make_graph):
    """【fill_handler｜用例｜合｜R-F04-192】payload 无 id 时以 event.
    subject 为 id（探针 S2：SB/−2）；零量成交零持仓变化照常计数。"""
    g = make_graph()
    g.submit("fill.report", "Evt", "fill.report", "SB",
             {"side": "sell", "qty": 2, "price": 4.0}, ts=0.0)
    g.run(1)
    last = g.payloads("position.update")[-1]
    assert last == {"id": "SB", "signed_qty": -2, "side": "sell",
                    "qty": 2, "price": 4.0}
    g.submit("fill.report", "Evt", "fill.report", "Z1",
             {"id": "Z1", "side": "buy", "qty": 0, "price": 4.0}, ts=1.2)
    g.run(1)
    last = g.payloads("position.update")[-1]
    assert last["signed_qty"] == 0
    assert g.body(BODY_ID).state == {
        "handled": 2, "last": {"id": "Z1", "signed_qty": 0},
    }


def test_position_update_delivered(make_graph):
    """【fill_handler｜用例｜合｜R-F04-192】position.update 交付 3
    消费者（回撤/持仓簿/环延迟体）——下游传播核验。"""
    g = make_graph()
    g.submit("fill.report", "Evt", "fill.report", "D2",
             {"id": "D2", "side": "buy", "qty": 5, "price": 10.0}, ts=0.0)
    g.run(2)
    rec = g.trace_events(kind="position.update")[0]
    assert rec["status"] == "processed"
    assert rec["bodies"] == POSITION_UPDATE_CONSUMERS


def test_natural_flow_updates(full_graph):
    """【fill_handler｜用例｜合｜R-F04-192】40 帧自然流：3 成交转 3
    position.update，全部 +4（探针 1 锚定）。"""
    full_graph.run(40)
    updates = full_graph.payloads("position.update")
    assert len(updates) == 3
    for (symbol, signed), update in zip(NATURAL_SIGNED, updates):
        assert update["id"] == symbol
        assert update["signed_qty"] == signed
    assert full_graph.body(BODY_ID).state == {
        "handled": 3, "last": {"id": "600000.SH", "signed_qty": 4},
    }


def test_determinism_replay(full_graph, make_graph):
    """【fill_handler｜用例｜合｜R-F04-192】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("position.update") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
