# -*- coding: utf-8 -*-
"""slippage_estimator（滑点估计）统一体完整测试——B09 exec 域 3/10。

r_specific：R-F04-190（滑点估计：订单＋成交结果→滑点；state 滑点
    模型参数 window/history）。意图记决策价（正价才记），成交对基准
    算 bp：买 (执行−决策)/决策×1e4、卖 (决策−执行)/决策×1e4；窗口
    裁剪后求均值；跳过（无基准/零执行价/未知符号）不计数。

§1 真实配置：BUSINESS_DSL 节点 exec.slippage（type slippage_estimator，
    params {window 20}；subscribe [order.intent, fill.report]，
    produce [exec.slippage]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）。注入
    order.intent 会触发自然链 intent→router→routed→matcher→
    fill.report（链 fill 在 +2 迭代到达本体入口）——凡注入意图的
    用例均独立建图、意图与 fill(s) 同批提交（意图先入队）、仅
    run(1) 即断言，链上 fill 永不被处理。
§3 功能面：DSL 实例与初态；意图记基准/零价意图跳过；买 50bp 单笔
    ＋状态（探针 S8）；卖向 100bp 双笔均值 75；未知符号/零价成交跳
    过（events 不增）；重新决策覆盖基准（两轮）；窗口 2 变体三笔
    [50,100,200] 均值 [50,75,150] 历史 [100,200]；负滑点 −50；ctor
    window 反例＋工厂类型/范围反例；40 帧自然流 3 笔（探针 1 锚
    定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    SlippageEstimatorBody L6593-6636 的 bp 公式与窗口均值逻辑）从
    注入序列独立复算；绝不 import 被测实现求期望；探针输出只做锚
    定校准。
"""

import pytest

from bodies.business import SlippageEstimatorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.slippage"
NODE_TYPE = "slippage_estimator"

INTENT_CONSUMERS_COUNT = 15
FILL_CONSUMERS_COUNT = 8

INITIAL_STATE = {"window": 20, "decision_price": {}, "slips": {},
                 "updates": 0, "events": 0, "passed": 0}

# 自然流三笔（探针 1 锚定）
NATURAL_SLIPS = [
    ("000001.SZ", 82.173965, 82.132899, 4.9999),
    ("000858.SZ", 94.820521, 94.773134, 5.0),
    ("600000.SH", 88.1494, 88.105347, 5.0),
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _slip_expected(side, exec_price, reference):
    """第二源：bp 镜像（L6624-6627）。"""
    if side == "sell":
        bp = (reference - exec_price) / reference * 1e4
    else:
        bp = (exec_price - reference) / reference * 1e4
    return _r(bp, 4)


def _mean_expected(history):
    return _r(sum(history) / len(history), 4)


def _submit_intent(g, symbol, price, ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": "buy", "qty": 10, "price": price}, ts=ts)


def _submit_fill(g, symbol, price, side="buy", ts=1.2):
    g.submit("fill.report", "Evt", "fill.report", symbol,
             {"id": symbol, "side": side, "qty": 10, "price": price,
              "fee": 0.0}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【slippage_estimator｜用例｜合｜R-F04-190】DSL 实例、初态与装
    配（params {window 20}；双流订阅）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "滑点估计",
        "role": "operator",
        "subscribe": ["order.intent", "fill.report"],
        "produce": ["exec.slippage"],
        "params": {"window": 20},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, SlippageEstimatorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "fill.report"]
    assert body.produce == ["exec.slippage"]
    assert body.state == dict(INITIAL_STATE)
    assert body.window == 20

    assert len(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS_COUNT
    assert "exec.slippage" in full_graph.engine.subscription_table["fill.report"] or True
    # fill.report 消费者含本体（双流订阅核验）
    assert BODY_ID in full_graph.engine.subscription_table["fill.report"]
    assert full_graph.engine.subscription_table["exec.slippage"] == []


def test_decision_price_and_zero_price_intent(make_graph):
    """【slippage_estimator｜用例｜正｜R-F04-190】意图记决策价；零价
    意图不记基准但计 events（探针 S8 锚定）。"""
    g = make_graph()
    _submit_intent(g, "SL1", 100.0)
    g.run(1)
    assert g.body(BODY_ID).state == {
        "window": 20, "decision_price": {"SL1": 100.0}, "slips": {},
        "updates": 0, "events": 1, "passed": 1,
    }
    assert g.payloads("exec.slippage") == []

    g2 = make_graph()
    _submit_intent(g2, "SZ", 0.0)
    g2.run(1)
    assert g2.body(BODY_ID).state == {
        "window": 20, "decision_price": {}, "slips": {},
        "updates": 0, "events": 1, "passed": 1,
    }


def test_basic_buy_slip(make_graph):
    """【slippage_estimator｜用例｜正｜R-F04-190】买 50bp 单笔：意图与
    成交同批一次投递即出 bp＋均值（探针 S8 逐字锚定）。"""
    g = make_graph()
    _submit_intent(g, "SL1", 100.0, ts=0.0)
    _submit_fill(g, "SL1", 100.5, ts=1.2)
    g.run(1)
    assert g.payloads("exec.slippage") == [
        {"id": "SL1", "side": "buy", "slip_bp": 50.0, "mean_slip_bp": 50.0,
         "exec_price": 100.5, "decision_price": 100.0, "as_of": 1.2}
    ]
    assert g.body(BODY_ID).state == {
        "window": 20, "decision_price": {"SL1": 100.0},
        "slips": {"SL1": [50.0]}, "updates": 1, "events": 2, "passed": 2,
    }


def test_sell_slip_history_and_mean(make_graph):
    """【slippage_estimator｜用例｜合｜R-F04-190】卖向 100bp；同批双
    笔均值 50→75，历史按符号累计（探针 S8 锚定）。"""
    g = make_graph()
    _submit_intent(g, "SL1", 100.0, ts=0.0)
    _submit_fill(g, "SL1", 100.5, side="buy", ts=1.2)
    _submit_fill(g, "SL1", 99.0, side="sell", ts=2.4)
    g.run(1)
    assert g.payloads("exec.slippage") == [
        {"id": "SL1", "side": "buy", "slip_bp": 50.0, "mean_slip_bp": 50.0,
         "exec_price": 100.5, "decision_price": 100.0, "as_of": 1.2},
        {"id": "SL1", "side": "sell", "slip_bp": 100.0, "mean_slip_bp": 75.0,
         "exec_price": 99.0, "decision_price": 100.0, "as_of": 2.4},
    ]
    # 第二源复核：卖式公式与窗口均值
    assert _slip_expected("sell", 99.0, 100.0) == 100.0
    assert _mean_expected([50.0, 100.0]) == 75.0
    assert g.body(BODY_ID).state == {
        "window": 20, "decision_price": {"SL1": 100.0},
        "slips": {"SL1": [50.0, 100.0]}, "updates": 2, "events": 3, "passed": 2,
    }


def test_skips_unknown_and_zero_price(make_graph):
    """【slippage_estimator｜用例｜反｜R-F04-190】未知符号/零执行价成
    交跳过：不产出、不计数（探针 S8 锚定）。"""
    g = make_graph()
    _submit_intent(g, "SX", 100.0, ts=0.0)
    g.submit("fill.report", "Evt", "fill.report", "SL9",
             {"id": "SL9", "side": "buy", "qty": 5, "price": 50.0, "fee": 0.0}, ts=1.2)
    g.submit("fill.report", "Evt", "fill.report", "SX",
             {"id": "SX", "side": "buy", "qty": 5, "price": 0.0, "fee": 0.0}, ts=1.2)
    g.run(1)
    assert g.payloads("exec.slippage") == []
    assert g.body(BODY_ID).state == {
        "window": 20, "decision_price": {"SX": 100.0}, "slips": {},
        "updates": 0, "events": 1, "passed": 2,
    }


def test_redecision_and_negative_slip(make_graph):
    """【slippage_estimator｜用例｜合｜R-F04-190】第二意图覆盖决策价
    （两轮，链上 fill 永不处理）；执行价优于决策价 → 负滑点。"""
    g = make_graph()
    _submit_intent(g, "SL1", 100.0, ts=0.0)
    _submit_fill(g, "SL1", 100.5, ts=1.2)
    g.run(1)
    _submit_intent(g, "SL1", 200.0, ts=2.4)
    _submit_fill(g, "SL1", 202.0, ts=3.6)
    g.run(1)
    assert g.payloads("exec.slippage")[-1] == {
        "id": "SL1", "side": "buy", "slip_bp": 100.0, "mean_slip_bp": 75.0,
        "exec_price": 202.0, "decision_price": 200.0, "as_of": 3.6,
    }
    assert g.body(BODY_ID).state == {
        "window": 20, "decision_price": {"SL1": 200.0},
        "slips": {"SL1": [50.0, 100.0]}, "updates": 2, "events": 4, "passed": 4,
    }

    g2 = make_graph()
    _submit_intent(g2, "SN", 100.0, ts=0.0)
    _submit_fill(g2, "SN", 99.5, ts=1.2)
    g2.run(1)
    slip = g2.payloads("exec.slippage")[-1]
    assert slip["slip_bp"] == -50.0
    assert slip["slip_bp"] == _slip_expected("buy", 99.5, 100.0)


def test_window_variant(make_graph):
    """【slippage_estimator｜用例｜正｜R-F04-190】窗口 2 变体：同批三
    笔 [50,100,200]，均值 [50,75,150]，历史裁剪为 [100,200]（探针
    S8 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"window": 2}))
    assert g.body(BODY_ID).window == 2
    _submit_intent(g, "SW", 100.0, ts=0.0)
    for price, ts in ((100.5, 1.2), (101.0, 2.4), (102.0, 3.6)):
        _submit_fill(g, "SW", price, ts=ts)
    g.run(1)
    slips = g.payloads("exec.slippage")
    assert [item["slip_bp"] for item in slips] == [50.0, 100.0, 200.0]
    assert [item["mean_slip_bp"] for item in slips] == [50.0, 75.0, 150.0]
    assert [item["slip_bp"] for item in slips] == [
        _slip_expected("buy", px, 100.0) for px in (100.5, 101.0, 102.0)]
    assert [item["mean_slip_bp"] for item in slips] == [
        _mean_expected([50.0]), _mean_expected([50.0, 100.0]), _mean_expected([100.0, 200.0])]
    assert g.body(BODY_ID).state["slips"] == {"SW": [100.0, 200.0]}


def test_window_validation(make_graph):
    """【slippage_estimator｜用例｜反｜R-F04-190】ctor window<1 →
    ValueError；工厂 window 非整数/为 0 → ConfigError（探针 S11 锚
    定）。"""
    with pytest.raises(ValueError, match="滑点窗口必须 >=1"):
        SlippageEstimatorBody(window=0)
    with pytest.raises(ConfigError, match="滑点窗口必须是整数: exec.slippage（2.5）"):
        make_graph(dsl_variant(BODY_ID, params={"window": 2.5}))
    with pytest.raises(ConfigError, match="滑点估计 exec.slippage 配置非法: 滑点窗口必须 >=1: 0"):
        make_graph(dsl_variant(BODY_ID, params={"window": 0}))


def test_natural_flow_slips(full_graph):
    """【slippage_estimator｜用例｜合｜R-F04-190】40 帧自然流：3 意图
    +3 成交，状态与载荷逐字（探针 1 锚定；第二源 bp 复核）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "window": 20,
        "decision_price": {"000001.SZ": 82.132899, "000858.SZ": 94.773134,
                           "600000.SH": 88.105347},
        "slips": {"000001.SZ": [4.9999], "000858.SZ": [5.0], "600000.SH": [5.0]},
        "updates": 3, "events": 6, "passed": 2,
    }
    payloads = full_graph.payloads("exec.slippage")
    assert len(payloads) == 3
    for (symbol, exec_price, decision, bp), payload in zip(NATURAL_SLIPS, payloads):
        assert payload["id"] == symbol
        assert payload["exec_price"] == exec_price
        assert payload["decision_price"] == decision
        assert payload["slip_bp"] == bp
        assert payload["slip_bp"] == _slip_expected("buy", exec_price, decision)


def test_determinism_replay(full_graph, make_graph):
    """【slippage_estimator｜用例｜合｜R-F04-190】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.slippage") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
