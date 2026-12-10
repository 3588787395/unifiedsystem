# -*- coding: utf-8 -*-
"""pov_executor（POV 执行）统一体完整测试——B09 exec 域 9/10。

r_specific：R-F04-187（POV 拆分：意图入在途表 active；每 bar 按
    piece=int(participation×market_volume) 出片并扣减 remaining，
    扣尽出栈）。零量 bar / 片 0 跳过；零/负量意图不入表；重复意
    图覆盖在途单（设计如实）。旁路输出 exec.pov_slice。

§1 真实配置：BUSINESS_DSL 节点 exec.pov（type pov_executor，
    params {participation 0.10}；subscribe [order.intent,
    market.bar.clean]，produce [exec.pov_slice]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.
    intent / market.bar.clean 消费者之一 → exec.pov → exec.pov_slice
    （旁路，无消费者）。注入 bar 同时喂 vwap/drawdown 等——对 pov
    断言无影响（探针全绿）。
§3 功能面：DSL 实例与初态；意图入表→逐 bar 出片 50/30/20→出栈→
    无在途不再出片（探针 S5 锚定）；零量 bar＋片 0 跳过；重复意图
    覆盖在途单（30 重建）；participation 0.5 变体（50/remaining
    50）；零量意图跳过；ctor 范围反例＋NaN＋工厂三反例；40 帧自
    然流 3 片逐字（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    POVExecutorBody L5996-6060 的在途表/出片/扣减/出栈逻辑）从
    注入序列独立复算；绝不 import 被测实现求期望；探针输出只做
    锚定校准。
"""

import pytest

from bodies.business import POVExecutorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.pov"
NODE_TYPE = "pov_executor"

INITIAL_STATE = {"participation": 0.1, "active": {}, "sliced": 0,
                 "children": 0, "events": 0, "passed": 0}

# 自然流 3 片（探针 1 锚定）
NATURAL_SLICES = [("000001.SZ", 4, 7816.0), ("000858.SZ", 4, 9198.0),
                  ("600000.SH", 4, 2434.0)]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _bar_payload(symbol, volume, price=10.0, index=0):
    return {"id": symbol, "open": price, "high": price, "low": price,
            "close": price, "volume": volume, "ts": 0.0, "index": index}


def _submit_intent(g, symbol, qty, price=10.0, ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": "buy", "qty": qty, "price": price}, ts=ts)


def _submit_bar(g, symbol, volume, price=10.0, index=0, ts=0.0):
    g.submit("market.bar.clean", "Evt", "market.bar.clean", symbol,
             _bar_payload(symbol, volume, price=price, index=index), ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【pov_executor｜用例｜合｜R-F04-187】DSL 实例、初态与装配
    （params {participation 0.1}；双订阅）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "POV 执行",
        "role": "operator",
        "subscribe": ["order.intent", "market.bar.clean"],
        "produce": ["exec.pov_slice"],
        "params": {"participation": 0.10},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, POVExecutorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "market.bar.clean"]
    assert body.produce == ["exec.pov_slice"]
    assert body.state == dict(INITIAL_STATE)
    assert body.participation == 0.1
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert BODY_ID in full_graph.engine.subscription_table["market.bar.clean"]
    assert full_graph.engine.subscription_table["exec.pov_slice"] == []


def test_intent_activate_and_bar_slices(make_graph):
    """【pov_executor｜用例｜正｜R-F04-187】意图入表；bar500→50、
    bar300→30、bar10000→20 扣尽出栈；再 bar 无在途不出片（探针 S5
    锚定）。"""
    g = make_graph()
    _submit_intent(g, "PV1", 100)
    g.run(1)
    assert g.body(BODY_ID).state == {
        "participation": 0.1, "active": {"PV1": {"side": "buy", "remaining": 100}},
        "sliced": 0, "children": 0, "events": 1, "passed": 1,
    }
    _submit_bar(g, "PV1", 500, index=0, ts=1.2)
    g.run(1)
    assert g.payloads("exec.pov_slice") == [
        {"id": "PV1", "side": "buy", "qty": 50, "participation": 0.1,
         "market_volume": 500.0, "remaining": 50, "as_of": 1.2}
    ]
    assert g.body(BODY_ID).state == {
        "participation": 0.1, "active": {"PV1": {"side": "buy", "remaining": 50}},
        "sliced": 1, "children": 1, "events": 2, "passed": 2,
    }
    _submit_bar(g, "PV1", 300, index=1, ts=2.4)
    g.run(1)
    assert g.payloads("exec.pov_slice")[-1] == {
        "id": "PV1", "side": "buy", "qty": 30, "participation": 0.1,
        "market_volume": 300.0, "remaining": 20, "as_of": 2.4}
    _submit_bar(g, "PV1", 10000, index=2, ts=3.6)
    g.run(1)
    assert g.payloads("exec.pov_slice")[-1] == {
        "id": "PV1", "side": "buy", "qty": 20, "participation": 0.1,
        "market_volume": 10000.0, "remaining": 0, "as_of": 3.6}
    assert g.body(BODY_ID).state["active"] == {}
    _submit_bar(g, "PV1", 500, index=3, ts=4.8)
    g.run(1)
    assert len(g.payloads("exec.pov_slice")) == 3
    assert g.body(BODY_ID).state == {
        "participation": 0.1, "active": {}, "sliced": 3, "children": 3,
        "events": 4, "passed": 5,
    }


def test_zero_volume_and_piece0_skip(make_graph):
    """【pov_executor｜用例｜反｜R-F04-187】零量 bar 与片 0
    （participation×5=0.5→int 0）均跳过：无片无计数（探针 S5 锚
    定）。"""
    g = make_graph()
    _submit_intent(g, "PZ", 100)
    g.run(1)
    _submit_bar(g, "PZ", 0, index=0, ts=1.2)
    _submit_bar(g, "PZ", 5, index=1, ts=1.2)
    g.run(1)
    assert g.payloads("exec.pov_slice") == []
    assert g.body(BODY_ID).state == {
        "participation": 0.1, "active": {"PZ": {"side": "buy", "remaining": 100}},
        "sliced": 0, "children": 0, "events": 1, "passed": 2,
    }


def test_reintent_overwrites_active(make_graph):
    """【pov_executor｜用例｜合｜R-F04-187】重复意图覆盖在途单（设计
    如实）：remaining 100→30，后续 bar 按新量出片（探针 S5 锚定）。"""
    g = make_graph()
    _submit_intent(g, "PO", 100)
    g.run(1)
    _submit_bar(g, "PO", 500, index=0, ts=1.2)
    g.run(1)
    _submit_intent(g, "PO", 30, ts=2.4)
    g.run(1)
    assert g.body(BODY_ID).state["active"]["PO"] == {"side": "buy", "remaining": 30}
    _submit_bar(g, "PO", 500, index=1, ts=3.6)
    g.run(1)
    assert g.payloads("exec.pov_slice")[-1]["qty"] == 30
    assert g.body(BODY_ID).state["active"] == {}


def test_participation_variant(make_graph):
    """【pov_executor｜用例｜正｜R-F04-187】participation 0.5 变体：
    bar100→片 50/remaining 50（探针 S5 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"participation": 0.5}))
    assert g.body(BODY_ID).participation == 0.5
    _submit_intent(g, "PV", 100)
    g.run(1)
    _submit_bar(g, "PV", 100, index=0, ts=1.2)
    g.run(1)
    assert g.payloads("exec.pov_slice") == [
        {"id": "PV", "side": "buy", "qty": 50, "participation": 0.5,
         "market_volume": 100.0, "remaining": 50, "as_of": 1.2}
    ]


def test_zero_qty_intent_skip(make_graph):
    """【pov_executor｜用例｜反｜R-F04-187】零量意图不入在途表（探
    针 S5 锚定）。"""
    g = make_graph()
    _submit_intent(g, "PX", 0)
    g.run(1)
    assert g.body(BODY_ID).state["active"] == {}


def test_ctor_validation():
    """【pov_executor｜用例｜反｜R-F04-187】ctor 范围反例（0/1.5）＋
    NaN（探针 S11 锚定）。"""
    with pytest.raises(ValueError, match="参与率必须在 \\(0,1\\]"):
        POVExecutorBody(participation=0.0)
    with pytest.raises(ValueError, match="参与率必须在 \\(0,1\\]"):
        POVExecutorBody(participation=1.5)
    with pytest.raises(ValueError, match="参与率必须在 \\(0,1\\]"):
        POVExecutorBody(participation=float("nan"))


def test_factory_configerror(make_graph):
    """【pov_executor｜用例｜反｜R-F04-187】工厂 ConfigError 三反例
    （探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"参与率必须是数值: exec\.pov（'z'）"):
        make_graph(dsl_variant(BODY_ID, params={"participation": "z"}))
    with pytest.raises(ConfigError,
                       match="POV 执行 exec.pov 配置非法: 参与率必须在 \\(0,1\\]: 0.0"):
        make_graph(dsl_variant(BODY_ID, params={"participation": 0}))
    with pytest.raises(ConfigError,
                       match="POV 执行 exec.pov 配置非法: 参与率必须在 \\(0,1\\]: 1.5"):
        make_graph(dsl_variant(BODY_ID, params={"participation": 1.5}))


def test_natural_flow_pov(full_graph):
    """【pov_executor｜用例｜合｜R-F04-187】40 帧自然流：3 意图 3
    片（bar 市量 7816/9198/2434×0.1→4），状态逐字（探针 1 锚定）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "participation": 0.1, "active": {}, "sliced": 3, "children": 3,
        "events": 6, "passed": 18,
    }
    slices = full_graph.payloads("exec.pov_slice")
    assert len(slices) == 3
    for (symbol, qty, volume), payload in zip(NATURAL_SLICES, slices):
        assert payload["id"] == symbol
        assert payload["qty"] == qty
        assert payload["market_volume"] == volume
        assert payload["participation"] == 0.1
        assert payload["remaining"] == 0


def test_determinism_replay(full_graph, make_graph):
    """【pov_executor｜用例｜合｜R-F04-187】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.pov_slice") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
