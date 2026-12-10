# -*- coding: utf-8 -*-
"""execution_analyzer（执行质量分析）统一体完整测试——B09 exec 域 4/10。

r_specific：R-F04-191（执行质量分析：订单/成交/决策→执行分析；state
    分析窗口参数）。意图记基准（量>0 才记），成交累计 {qty,
    notional} 后报 fill_rate/avg_fill_price/shortfall_bp：买差额=
    均价−决策价、卖=决策价−均价，再 /决策价×1e4。fills 记录跨意图
    累计、intents[symbol] 被新意图替换（设计如实）；跳过（无基准/
    零量/零价成交）不增 events。

§1 真实配置：BUSINESS_DSL 节点 exec.analyzer（type execution_analyzer，
    params {}（无窗口参数——本体 ctor 无参）；subscribe [order.intent,
    fill.report]，produce [exec.analysis]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）。注入
    order.intent 会触发自然链 intent→router→routed→matcher→
    fill.report（链 fill 在 +2 迭代到达本体入口）——凡注入意图的
    用例均独立建图、意图与 fill(s) 同批提交（意图先入队）、仅
    run(1) 即断言，链上 fill 永不被处理。
§3 功能面：DSL 实例与初态；意图记基准/零量意图跳过；部分成交
    （rate 0.4、avg 101.0、shortfall 100.0）＋状态；完整成交（rate
    1.0、avg 99.8、shortfall −20.0）与 fills 记录；超量成交（12、
    1.2、99.833333、−16.6667）；跳过反例（未知/零量/零价）；新意
    图换基准 fills 累计（设计如实：20/10/0.5/100.0/80.0/2500.0）；
    卖向 −100.0；40 帧自然流 3 笔（探针 1 锚定）；确定性复跑等
    价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    ExecutionAnalyzerBody L6699-6759 的累计与差额公式）从注入序列
    独立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import ExecutionAnalyzerBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "exec.analyzer"
NODE_TYPE = "execution_analyzer"

INITIAL_STATE = {"intents": {}, "fills": {}, "analyzed": 0, "events": 0, "passed": 0}

# 自然流三笔（探针 1 锚定）
NATURAL_ANALYSIS = [("000001.SZ", 1.0, 4.9999), ("000858.SZ", 1.0, 5.0),
                    ("600000.SH", 1.0, 5.0)]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _analysis_expected(symbol, side, intended, filled, notional, decision, as_of):
    """第二源：分析镜像（L6724-6750）。"""
    fill_rate = _r(filled / intended, 6)
    avg_fill_price = _r(notional / filled)
    if side == "sell":
        delta = decision - avg_fill_price
    else:
        delta = avg_fill_price - decision
    shortfall_bp = _r(delta / decision * 1e4, 4)
    return {
        "id": symbol,
        "side": side,
        "intended_qty": intended,
        "filled_qty": filled,
        "fill_rate": fill_rate,
        "avg_fill_price": avg_fill_price,
        "decision_price": decision,
        "shortfall_bp": shortfall_bp,
        "as_of": as_of,
    }


def _submit_intent(g, symbol, qty, price, side="buy", ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": price}, ts=ts)


def _submit_fill(g, symbol, qty, price, side="buy", ts=1.2):
    g.submit("fill.report", "Evt", "fill.report", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": price,
              "fee": 0.0}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【execution_analyzer｜用例｜合｜R-F04-191】DSL 实例、初态与装
    配（params {}——本体 ctor 无参）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "执行质量分析",
        "role": "operator",
        "subscribe": ["order.intent", "fill.report"],
        "produce": ["exec.analysis"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, ExecutionAnalyzerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "fill.report"]
    assert body.produce == ["exec.analysis"]
    assert body.state == dict(INITIAL_STATE)
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert BODY_ID in full_graph.engine.subscription_table["fill.report"]
    assert full_graph.engine.subscription_table["exec.analysis"] == []


def test_intent_records_base_and_zero_qty_skip(make_graph):
    """【execution_analyzer｜用例｜正｜R-F04-191】意图记基准（量>0）；
    零量意图不记基准但计 events（探针 S9 锚定）。"""
    g = make_graph()
    _submit_intent(g, "AN1", 10, 100.0)
    g.run(1)
    assert g.body(BODY_ID).state == {
        "intents": {"AN1": {"qty": 10, "price": 100.0}}, "fills": {},
        "analyzed": 0, "events": 1, "passed": 1,
    }
    assert g.payloads("exec.analysis") == []

    g2 = make_graph()
    _submit_intent(g2, "AZ", 0, 50.0)
    g2.run(1)
    assert g2.body(BODY_ID).state["intents"] == {}
    assert g2.body(BODY_ID).state["events"] == 1


def test_partial_fill(make_graph):
    """【execution_analyzer｜用例｜正｜R-F04-191】部分成交：rate 0.4、
    avg 101.0、shortfall 100.0（探针 S9 逐字锚定）。"""
    g = make_graph()
    _submit_intent(g, "AN1", 10, 100.0, ts=0.0)
    _submit_fill(g, "AN1", 4, 101.0, ts=1.2)
    g.run(1)
    assert g.payloads("exec.analysis") == [
        {"id": "AN1", "side": "buy", "intended_qty": 10, "filled_qty": 4,
         "fill_rate": 0.4, "avg_fill_price": 101.0, "decision_price": 100.0,
         "shortfall_bp": 100.0, "as_of": 1.2}
    ]
    assert g.payloads("exec.analysis")[0] == _analysis_expected(
        "AN1", "buy", 10, 4, 404.0, 100.0, 1.2)
    assert g.body(BODY_ID).state == {
        "intents": {"AN1": {"qty": 10, "price": 100.0}},
        "fills": {"AN1": {"qty": 4, "notional": 404.0}},
        "analyzed": 1, "events": 2, "passed": 2,
    }


def test_complete_fill_and_overfill(make_graph):
    """【execution_analyzer｜用例｜合｜R-F04-191】同批两笔完整成交
    （rate 1.0、avg 99.8、shortfall −20.0）；三笔超量成交（12、1.2、
    99.833333、−16.6667）（探针 S9 锚定）。"""
    g = make_graph()
    _submit_intent(g, "AN1", 10, 100.0, ts=0.0)
    _submit_fill(g, "AN1", 4, 101.0, ts=1.2)
    _submit_fill(g, "AN1", 6, 99.0, ts=2.4)
    g.run(1)
    assert g.payloads("exec.analysis") == [
        {"id": "AN1", "side": "buy", "intended_qty": 10, "filled_qty": 4,
         "fill_rate": 0.4, "avg_fill_price": 101.0, "decision_price": 100.0,
         "shortfall_bp": 100.0, "as_of": 1.2},
        {"id": "AN1", "side": "buy", "intended_qty": 10, "filled_qty": 10,
         "fill_rate": 1.0, "avg_fill_price": 99.8, "decision_price": 100.0,
         "shortfall_bp": -20.0, "as_of": 2.4},
    ]
    assert g.body(BODY_ID).state["fills"] == {"AN1": {"qty": 10, "notional": 998.0}}

    g3 = make_graph()
    _submit_intent(g3, "AN1", 10, 100.0, ts=0.0)
    for qty, price, ts in ((4, 101.0, 1.2), (6, 99.0, 2.4), (2, 100.0, 3.6)):
        _submit_fill(g3, "AN1", qty, price, ts=ts)
    g3.run(1)
    last = g3.payloads("exec.analysis")[-1]
    assert (last["filled_qty"], last["fill_rate"],
            last["avg_fill_price"], last["shortfall_bp"]) == (12, 1.2, 99.833333, -16.6667)
    assert last == _analysis_expected("AN1", "buy", 10, 12, 1198.0, 100.0, 3.6)


def test_skips_unknown_zero_qty_zero_price(make_graph):
    """【execution_analyzer｜用例｜反｜R-F04-191】未知符号/零量/零价成
    交跳过：不产出、不增 events（探针 S9 锚定）。"""
    g = make_graph()
    _submit_intent(g, "AZ", 10, 100.0, ts=0.0)
    _submit_fill(g, "AN9", 5, 50.0, ts=1.2)
    _submit_fill(g, "AZ", 0, 100.0, ts=1.2)
    _submit_fill(g, "AZ", 3, 0.0, ts=1.2)
    g.run(1)
    assert g.payloads("exec.analysis") == []
    assert g.body(BODY_ID).state == {
        "intents": {"AZ": {"qty": 10, "price": 100.0}}, "fills": {},
        "analyzed": 0, "events": 1, "passed": 2,
    }


def test_cumulative_across_intents(make_graph):
    """【execution_analyzer｜用例｜合｜R-F04-191】新意图换基准、fills
    跨意图累计（设计如实）：两轮 6→10 填、基准 100→80、shortfall
    0→2500.0（探针 S9 锚定）。"""
    g = make_graph()
    _submit_intent(g, "AN1", 10, 100.0, ts=0.0)
    _submit_fill(g, "AN1", 6, 100.0, ts=1.2)
    g.run(1)
    stage1 = g.payloads("exec.analysis")[-1]
    assert (stage1["filled_qty"], stage1["fill_rate"],
            stage1["shortfall_bp"]) == (6, 0.6, 0.0)
    _submit_intent(g, "AN1", 20, 80.0, ts=2.4)
    _submit_fill(g, "AN1", 4, 100.0, ts=3.6)
    g.run(1)
    assert g.payloads("exec.analysis")[-1] == {
        "id": "AN1", "side": "buy", "intended_qty": 20, "filled_qty": 10,
        "fill_rate": 0.5, "avg_fill_price": 100.0, "decision_price": 80.0,
        "shortfall_bp": 2500.0, "as_of": 3.6,
    }
    assert g.payloads("exec.analysis")[-1] == _analysis_expected(
        "AN1", "buy", 20, 10, 1000.0, 80.0, 3.6)
    assert g.body(BODY_ID).state["fills"] == {"AN1": {"qty": 10, "notional": 1000.0}}
    assert g.body(BODY_ID).state["intents"] == {"AN1": {"qty": 20, "price": 80.0}}


def test_sell_direction(make_graph):
    """【execution_analyzer｜用例｜正｜R-F04-191】卖向差额=决策价−均
    价：−100.0（探针 S9 锚定）。"""
    g = make_graph()
    _submit_intent(g, "AS", 10, 100.0, side="sell", ts=0.0)
    _submit_fill(g, "AS", 10, 101.0, side="sell", ts=1.2)
    g.run(1)
    assert g.payloads("exec.analysis") == [
        {"id": "AS", "side": "sell", "intended_qty": 10, "filled_qty": 10,
         "fill_rate": 1.0, "avg_fill_price": 101.0, "decision_price": 100.0,
         "shortfall_bp": -100.0, "as_of": 1.2}
    ]
    assert g.payloads("exec.analysis")[0] == _analysis_expected(
        "AS", "sell", 10, 10, 1010.0, 100.0, 1.2)


def test_natural_flow_analysis(full_graph):
    """【execution_analyzer｜用例｜合｜R-F04-191】40 帧自然流：3 意图 3
    成交全分析，状态与载荷逐字（探针 1 锚定；第二源复核）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "intents": {"000001.SZ": {"qty": 4, "price": 82.132899},
                    "000858.SZ": {"qty": 4, "price": 94.773134},
                    "600000.SH": {"qty": 4, "price": 88.105347}},
        "fills": {"000001.SZ": {"qty": 4, "notional": 328.69586},
                  "000858.SZ": {"qty": 4, "notional": 379.282084},
                  "600000.SH": {"qty": 4, "notional": 352.5976}},
        "analyzed": 3, "events": 6, "passed": 2,
    }
    payloads = full_graph.payloads("exec.analysis")
    assert len(payloads) == 3
    for (symbol, fill_rate, shortfall), payload in zip(NATURAL_ANALYSIS, payloads):
        assert payload["id"] == symbol
        assert payload["fill_rate"] == fill_rate
        assert payload["shortfall_bp"] == shortfall
    assert payloads[0] == _analysis_expected(
        "000001.SZ", "buy", 4, 4, 328.69586, 82.132899, payloads[0]["as_of"])


def test_determinism_replay(full_graph, make_graph):
    """【execution_analyzer｜用例｜合｜R-F04-191】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.analysis") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
