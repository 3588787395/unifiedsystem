# -*- coding: utf-8 -*-
"""order_prioritizer（订单优先级）统一体完整测试——B08 order 域 5/9。

r_specific：R-F04-180（intent 按优先级定序：close_all 平仓全撤 0
    最高、sell 减仓 1、其余（buy 建仓）2；同级按 qty 降序稳定排；
    出 rank 1..N＋priority 的 order.prioritized 流——批次聚合重排，
    无事件过滤，零量 intent 亦入序（设计如实，无 qty<=0 跳过））。

§1 真实配置：BUSINESS_DSL 节点 order.prioritizer（type
    order_prioritizer，params {}，subscribe [order.intent]，produce
    [order.prioritized]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：order.intent
    （15 消费者共享流）→ order.prioritizer → order.prioritized（悬
    空流，无消费者——旁路输出留待执行段接线）。
§3 功能面：DSL 实例与初态、40 帧自然流（3 买单同级同量→稳定入序
    rank 1-3，探针 1 标定 payload 逐字）、注入三档优先级＋同级量降
    序（探针 2 S6 标定：close_all 0/sell 1/buy 2）、零量 intent 入
    序边界、空批不计数（自然意图产帧前状态恒等初态）、确定性复跑
    等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderPrioritizerBody L5822-5866 的档位函数与 (priority, -qty)
    稳定排序）从注入序列独立复算；绝不 import 被测实现求期望；探
    针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderPrioritizerBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "order.prioritizer"
NODE_TYPE = "order_prioritizer"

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

INITIAL_STATE = {"ranked": 0, "batches": 0, "events": 0, "passed": 0}

# 自然流三个 intent 的原始价格（探针 1 实测）
NATURAL_PRICES = [("000001.SZ", 82.132899), ("000858.SZ", 94.773134), ("600000.SH", 88.105347)]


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


def _priority(side, close_all):
    """第二源：档位镜像（close_all 0 / sell 1 / 其余 2）。"""
    if close_all:
        return 0
    if side == "sell":
        return 1
    return 2


def _ranked_payloads(intents, as_of):
    """第二源：整批 (priority, -qty) 稳定排 → rank 载荷序列。"""
    ordered = sorted(
        intents,
        key=lambda item: (_priority(item["side"], item["close_all"]), -int(item["qty"])),
    )
    payloads = []
    for index, item in enumerate(ordered, start=1):
        payloads.append(
            {
                "id": item["id"],
                "side": str(item.get("side") or "buy"),
                "qty": int(item["qty"]),
                "close_all": bool(item.get("close_all", False)),
                "rank": index,
                "priority": _priority(item["side"], item["close_all"]),
                "price": _r(item.get("price") or 0.0),
                "as_of": _r(as_of),
            }
        )
    return payloads


def _intent_payload(symbol, side, qty, close_all=False, price=10.0):
    return {"id": symbol, "side": side, "qty": qty, "close_all": close_all, "price": price}


def test_dsl_instance_and_wiring(full_graph):
    """【order_prioritizer｜用例｜合｜R-F04-180】DSL 实例、初态与装配
    （产流 order.prioritized 悬空）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "订单优先级",
        "role": "operator",
        "subscribe": ["order.intent"],
        "produce": ["order.prioritized"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderPrioritizerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["order.prioritized"]
    assert body.state == dict(INITIAL_STATE)

    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert full_graph.engine.subscription_table["order.prioritized"] == []
    assert _stream_decl("order.prioritized") == {
        "name": "order.prioritized",
        "schema": ["order.prioritized"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("order.intent")["capacity"] == 64


def test_natural_flow_40f_stable_ranks(full_graph):
    """【order_prioritizer｜用例｜正｜R-F04-180】40 帧自然流：3 买单同
    档（priority 2）同量（qty 4）→ 稳定排序保提交序 rank 1-3；一批
    聚合（batches 1、passed 1）；载荷逐字（探针 1 锚定：price 镜像
    intent、as_of 26.4）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, ranked=3, batches=1, events=3, passed=1)
    intents = [
        {"id": symbol, "side": "buy", "qty": 4, "close_all": False, "price": price}
        for symbol, price in NATURAL_PRICES
    ]
    assert full_graph.payloads("order.prioritized") == _ranked_payloads(intents, 26.39999999999999)
    expected_ids = ["000001.SZ", "000858.SZ", "600000.SH"]
    assert [item["id"] for item in full_graph.payloads("order.prioritized")] == expected_ids
    assert [item["rank"] for item in full_graph.payloads("order.prioritized")] == [1, 2, 3]
    assert full_graph.pushed("order.prioritized") == 3
    assert all(
        record["status"] == "queued" for record in full_graph.trace_events(kind="order.prioritized")
    )


def test_injected_priority_tiers_and_qty_desc(full_graph):
    """【order_prioritizer｜用例｜正｜R-F04-180】注入一批 4 意图（探针
    2 S6 标定）：close_all 0 最高、sell 12 量降先于 sell 7、buy 5 殿
    后；rank/priority 全镜像第二源。"""
    full_graph.run(8)
    full_graph.submit("order.intent", "Evt", "order.intent", "PA", _intent_payload("PA", "sell", 9, close_all=True), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "PB", _intent_payload("PB", "sell", 7), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "PC", _intent_payload("PC", "sell", 12), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "PD", _intent_payload("PD", "buy", 5), ts=9.6)
    full_graph.run(1)  # 帧 9：一批 4 事件
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, ranked=4, batches=1, events=4, passed=1)
    intents = [
        _intent_payload("PA", "sell", 9, close_all=True),
        _intent_payload("PB", "sell", 7),
        _intent_payload("PC", "sell", 12),
        _intent_payload("PD", "buy", 5),
    ]
    assert full_graph.payloads("order.prioritized") == _ranked_payloads(intents, 9.6)
    assert [item["id"] for item in full_graph.payloads("order.prioritized")] == ["PA", "PC", "PB", "PD"]
    assert [item["priority"] for item in full_graph.payloads("order.prioritized")] == [0, 1, 1, 2]
    assert [item["rank"] for item in full_graph.payloads("order.prioritized")] == [1, 2, 3, 4]


def test_injected_zero_qty_still_ranked(full_graph):
    """【order_prioritizer｜用例｜合｜R-F04-180】零量 intent 入序边界
    （设计如实：无 qty<=0 过滤，档位/量降照算）。"""
    full_graph.run(8)
    full_graph.submit("order.intent", "Evt", "order.intent", "PE", _intent_payload("PE", "buy", 12), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "PF", _intent_payload("PF", "buy", 9), ts=9.6)
    full_graph.submit("order.intent", "Evt", "order.intent", "PG", _intent_payload("PG", "buy", 0), ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, ranked=3, batches=1, events=3, passed=1)
    payloads = full_graph.payloads("order.prioritized")
    assert [item["id"] for item in payloads] == ["PE", "PF", "PG"]
    assert [item["rank"] for item in payloads] == [1, 2, 3]
    assert [item["priority"] for item in payloads] == [2, 2, 2]
    assert [item["qty"] for item in payloads] == [12, 9, 0]


def test_empty_batch_not_counted(full_graph):
    """【order_prioritizer｜用例｜反｜R-F04-180】自然意图产帧（25 帧后）
    前无投递：状态恒等初态（空批不进 batches/passed 计数）。"""
    full_graph.run(10)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE)
    assert full_graph.payloads("order.prioritized") == []
    assert full_graph.pushed("order.prioritized") == 0


def test_determinism_replay(full_graph, make_graph):
    """【order_prioritizer｜用例｜合｜R-F04-180】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.prioritized") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
