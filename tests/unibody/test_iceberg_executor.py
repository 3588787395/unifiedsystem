# -*- coding: utf-8 -*-
"""iceberg_executor（冰山单执行）统一体完整测试——B09 exec 域 10/10。

r_specific：R-F04-188（冰山拆分：每片 ≤display_qty，隐藏量递减至
    0；片数=ceil(qty/display_qty)；displayed 累计显示量）。整量
    650→7 片 [100×6,50]；不足显示量单片直发；零/负量跳过。旁路
    输出 exec.iceberg_slice。

§1 真实配置：BUSINESS_DSL 节点 exec.iceberg（type iceberg_executor，
    params {display_qty 100}；subscribe [order.intent]，produce
    [exec.iceberg_slice]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.
    intent（15 消费者之一）→ exec.iceberg → exec.iceberg_slice
    （旁路，无消费者）。冰山决策不驱动撮合链；本体系单测拆片面本
    身。
§3 功能面：DSL 实例与初态；大单 650→7 片（隐藏 [550..0]）＋状态
    displayed 650（探针 S6 锚定）；整显示量 100 单片；卖向 99 单
    片；中单 240→[100,100,40]；零/负量跳过（12 片终态 displayed
    1089）；display_qty 30 变体（[30,30,30,10]）；ctor 反例＋工厂
    两反例；40 帧自然流 3 片逐字（探针 1 锚定）；确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    IcebergExecutorBody L6098-6156 的分片/隐藏量/累计逻辑）从注
    入序列独立复算；绝不 import 被测实现求期望；探针输出只做锚定
    校准。
"""

import math

import pytest

from bodies.business import IcebergExecutorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "exec.iceberg"
NODE_TYPE = "iceberg_executor"

INITIAL_STATE = {"display_qty": 100, "sliced": 0, "children": 0,
                 "displayed": 0, "events": 0, "passed": 0}

# 自然流 3 片（量 4 不足显示量单片，隐藏 0；displayed 12；探针 1 锚定）
NATURAL_SLICES = [("000001.SZ", 4, 1, 100, 0), ("000858.SZ", 4, 1, 100, 0),
                  ("600000.SH", 4, 1, 100, 0)]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _iceberg_expected(qty, display_qty):
    """第二源：冰山分片镜像——(片量, 隐藏量) 序列（L6105-6119）。"""
    out = []
    remaining = qty
    while remaining > 0:
        piece = min(display_qty, remaining)
        out.append((piece, remaining - piece))
        remaining -= piece
    return out


def _submit_intent(g, symbol, qty, side="buy", price=9.5, ts=0.0):
    g.submit("order.intent", "Evt", "order.intent", symbol,
             {"id": symbol, "side": side, "qty": qty, "price": price}, ts=ts)


def test_dsl_instance_and_wiring(full_graph):
    """【iceberg_executor｜用例｜合｜R-F04-188】DSL 实例、初态与装配
    （params {display_qty 100}）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "冰山单执行",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["exec.iceberg_slice"],
        "params": {"display_qty": 100},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, IcebergExecutorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["exec.iceberg_slice"]
    assert body.state == dict(INITIAL_STATE)
    assert body.display_qty == 100
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]
    assert full_graph.engine.subscription_table["exec.iceberg_slice"] == []


def test_large_split(make_graph):
    """【iceberg_executor｜用例｜正｜R-F04-188】大单 650→7 片
    [100×6,50]，隐藏 [550,450,...,0]，载荷逐字，displayed 650（探
    针 S6 锚定）。"""
    g = make_graph()
    _submit_intent(g, "IC1", 650)
    g.run(1)
    pieces = _iceberg_expected(650, 100)
    assert [q for q, _ in pieces] == [100, 100, 100, 100, 100, 100, 50]
    assert [h for _, h in pieces] == [550, 450, 350, 250, 150, 50, 0]
    assert g.payloads("exec.iceberg_slice") == [
        {"id": "IC1", "side": "buy", "qty": q, "slice": i + 1,
         "slices": len(pieces), "display_qty": 100, "hidden_qty": h,
         "price": 9.5, "as_of": 0.0}
        for i, (q, h) in enumerate(pieces)
    ]
    assert g.body(BODY_ID).state == {
        "display_qty": 100, "sliced": 1, "children": 7, "displayed": 650,
        "events": 1, "passed": 1,
    }
    assert g.pushed("exec.iceberg_slice") == 7
    assert math.ceil(650 / 100) == 7


def test_exact_display_and_sub_display_sell(make_graph):
    """【iceberg_executor｜用例｜合｜R-F04-188】整显示量 100 单片；
    卖向 99 单片直发（探针 S6 锚定）。"""
    g = make_graph()
    _submit_intent(g, "IC1", 650, ts=0.0)
    g.run(1)
    _submit_intent(g, "IC2", 100, ts=1.2)
    g.run(1)
    assert g.payloads("exec.iceberg_slice")[-1] == {
        "id": "IC2", "side": "buy", "qty": 100, "slice": 1, "slices": 1,
        "display_qty": 100, "hidden_qty": 0, "price": 9.5, "as_of": 1.2}
    _submit_intent(g, "IC3", 99, side="sell", ts=2.4)
    g.run(1)
    assert g.payloads("exec.iceberg_slice")[-1] == {
        "id": "IC3", "side": "sell", "qty": 99, "slice": 1, "slices": 1,
        "display_qty": 100, "hidden_qty": 0, "price": 9.5, "as_of": 2.4}


def test_mid_split(make_graph):
    """【iceberg_executor｜用例｜正｜R-F04-188】中单 240→[100,100,
    40]，隐藏 [140,40,0]（探针 S6 锚定）。"""
    g = make_graph()
    _submit_intent(g, "IC4", 240, ts=3.6)
    g.run(1)
    tail = g.payloads("exec.iceberg_slice")[-3:]
    pieces = _iceberg_expected(240, 100)
    assert ([p["qty"] for p in tail], [p["slice"] for p in tail],
            [p["hidden_qty"] for p in tail]) == ([100, 100, 40], [1, 2, 3],
                                                 [140, 40, 0])
    assert pieces == [(100, 140), (100, 40), (40, 0)]


def test_zero_and_negative_skip(make_graph):
    """【iceberg_executor｜用例｜反｜R-F04-188】零量/负量意图跳过：
    12 片终态 displayed 1089（探针 S6 锚定）。"""
    g = make_graph()
    _submit_intent(g, "IC1", 650, ts=0.0)
    g.run(1)
    _submit_intent(g, "IC2", 100, ts=1.2)
    g.run(1)
    _submit_intent(g, "IC3", 99, side="sell", ts=2.4)
    g.run(1)
    _submit_intent(g, "IC4", 240, ts=3.6)
    g.run(1)
    _submit_intent(g, "IZ", 0, ts=4.8)
    _submit_intent(g, "IN", -3, ts=4.8)
    g.run(1)
    assert len(g.payloads("exec.iceberg_slice")) == 12
    assert g.body(BODY_ID).state == {
        "display_qty": 100, "sliced": 4, "children": 12, "displayed": 1089,
        "events": 4, "passed": 5,
    }


def test_display_qty_variant(make_graph):
    """【iceberg_executor｜用例｜正｜R-F04-188】display_qty 30 变体：
    100→[30,30,30,10]，隐藏 [70,40,10,0]（探针 S6 锚定）。"""
    g = make_graph(dsl_variant(BODY_ID, params={"display_qty": 30}))
    assert g.body(BODY_ID).display_qty == 30
    _submit_intent(g, "IV", 100, price=7.0)
    g.run(1)
    pieces = _iceberg_expected(100, 30)
    assert [q for q, _ in pieces] == [30, 30, 30, 10]
    assert [h for _, h in pieces] == [70, 40, 10, 0]
    assert g.payloads("exec.iceberg_slice") == [
        {"id": "IV", "side": "buy", "qty": q, "slice": i + 1,
         "slices": 4, "display_qty": 30, "hidden_qty": h,
         "price": 7.0, "as_of": 0.0}
        for i, (q, h) in enumerate(pieces)
    ]


def test_ctor_validation():
    """【iceberg_executor｜用例｜反｜R-F04-188】ctor 反例：显示量 0
    （探针 S11 锚定）。"""
    with pytest.raises(ValueError, match="显示量必须 >=1"):
        IcebergExecutorBody(display_qty=0)


def test_factory_configerror(make_graph):
    """【iceberg_executor｜用例｜反｜R-F04-188】工厂 ConfigError 两反
    例（探针 S11 锚定）。"""
    with pytest.raises(ConfigError,
                       match=r"显示量必须是整数: exec\.iceberg（'w'）"):
        make_graph(dsl_variant(BODY_ID, params={"display_qty": "w"}))
    with pytest.raises(ConfigError,
                       match="冰山单执行 exec.iceberg 配置非法: 显示量必须 >=1: 0"):
        make_graph(dsl_variant(BODY_ID, params={"display_qty": 0}))


def test_natural_flow_iceberg(full_graph):
    """【iceberg_executor｜用例｜合｜R-F04-188】40 帧自然流：3 意图
    3 片（量 4 单片，隐藏 0），状态逐字（探针 1 锚定）。"""
    full_graph.run(40)
    assert full_graph.body(BODY_ID).state == {
        "display_qty": 100, "sliced": 3, "children": 3, "displayed": 12,
        "events": 3, "passed": 1,
    }
    slices = full_graph.payloads("exec.iceberg_slice")
    assert len(slices) == 3
    for (symbol, qty, slice_no, display, hidden), payload in zip(
            NATURAL_SLICES, slices):
        assert payload == {
            "id": symbol, "side": "buy", "qty": qty, "slice": slice_no,
            "slices": 1, "display_qty": display, "hidden_qty": hidden,
            "price": payload["price"], "as_of": payload["as_of"],
        }


def test_determinism_replay(full_graph, make_graph):
    """【iceberg_executor｜用例｜合｜R-F04-188】确定性复跑等价
    （40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("exec.iceberg_slice") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
