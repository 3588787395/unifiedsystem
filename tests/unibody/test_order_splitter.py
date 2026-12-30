# -*- coding: utf-8 -*-
"""order_splitter（订单拆分）统一体完整测试——B08 order 域 1/9。

r_specific：R-F04-175（订单拆分：order.intent 超过 max_child_qty 按
    ceil(qty/max) 均分拆片（余数摊前几片），每片输出 order.child 带
    parent_id/slice/slices；不超限单片直出；qty<=0 跳过）＋R-F05-442
    （数据通道单向：节点无 ports 键，订阅流与产出流不相交，流声明
    schema 单 kind 单向）。

§1 真实配置：BUSINESS_DSL 节点 order.splitter（type order_splitter，
    params {max_child_qty 200}，subscribe [order.intent]，produce
    [order.child]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    order.intent（15 消费者共享流）→ order.splitter → order.child
    （1 消费者 order.auditor，Snapshot 流）。
§3 功能面：DSL 实例与初态、注入 650 拆 4 片 [163,163,162,162]（探
    针 2 S1 标定；二次源 ceil/base/rem 镜像逐位复算）、边界 200 单
    片不拆/201 拆 [101,100]（S2）、qty<=0 跳过、40 帧自然流全量第
    二源（children 3、passed 1、3 payload 逐字）、直构校验（反）、
    工厂校验（反，T3 不拦 order 域参数直达工厂门）、单向通道
    （R-F05-442）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（ceil 拆片 base+1 余数摊前
    镜像 bodies.business.OrderSplitterBody L5450-5497）从 order.intent
    trace 记录独立复算；绝不 import 被测实现求期望；探针输出只做
    锚定校准。
"""

import pytest

from bodies.business import OrderSplitterBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.splitter"
NODE_TYPE = "order_splitter"

# order.intent 共享流全量消费者（探针 1 subscription_table 实测 15 项）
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

# order.child 流全量消费者（探针 1 实测 1 项）
CHILD_CONSUMERS = {"order.auditor"}

INITIAL_STATE = {
    "max_child_qty": 200,
    "splits": 0,
    "children": 0,
    "events": 0,
    "passed": 0,
}

# 40 帧自然流（seed=7）意图价格锚（探针 1：3 买 symbol 顺序与价格）
NATURAL_PRICES = [
    ("000001.SZ", 82.132899),
    ("000858.SZ", 94.773134),
    ("600000.SH", 88.105347),
]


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


def _split(qty, max_child_qty):
    """第二源：镜像 OrderSplitterBody 拆片算术，返回片量序列。"""
    if qty <= 0:
        return []
    if qty > max_child_qty:
        slices = -(-qty // max_child_qty)
        base = qty // slices
        rem = qty % slices
    else:
        slices, base, rem = 1, qty, 0
    return [base + 1 if index < rem else base for index in range(slices)]


def _child_payloads(symbol, side, qty, close_all, price, ts):
    """第二源：镜像 child 载荷构造，返回按 slice 升序的载荷列表。"""
    out = []
    for index, slice_qty in enumerate(_split(qty, INITIAL_STATE["max_child_qty"])):
        out.append(
            {
                "id": symbol,
                "side": side,
                "qty": int(slice_qty),
                "parent_id": symbol,
                "slice": index + 1,
                "slices": len(_split(qty, INITIAL_STATE["max_child_qty"])),
                "close_all": bool(close_all),
                "price": _r(price),
                "as_of": _r(ts),
            }
        )
    return out


def test_dsl_instance_and_wiring(full_graph):
    """【order_splitter｜用例｜合｜R-F04-175】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "订单拆分"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["order.intent"]
    assert node["produce"] == ["order.child"]
    assert node["params"] == {"max_child_qty": 200}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderSplitterBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["order.child"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：意图流 15 消费者全集；child 流 1 消费者（auditor 旁路审计）
    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.child"]) == CHILD_CONSUMERS
    assert _stream_decl("order.intent") == {
        "name": "order.intent",
        "schema": ["order.intent"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("order.child") == {
        "name": "order.child",
        "schema": ["order.child"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_40f_single_slice_children(full_graph):
    """【order_splitter｜用例｜正｜R-F04-175】40 帧自然流：3 意图各
    qty 4≤200 单片直出（slice 1/1），splits 不增；child 载荷逐字与
    二次源镜像一致（探针 1 标定：children 3、passed 1）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["splits"] == 0
    assert state["children"] == 3
    assert state["events"] == 3
    assert state["passed"] == 1
    assert full_graph.pushed("order.child") == 3
    # 第二源：自然意图 qty=int(0.2*2000/price) 逐位复算（3 笔均 4）
    expected = []
    for symbol, price in NATURAL_PRICES:
        qty = int(0.2 * 2000.0 / price)
        assert qty == 4
        expected.extend(_child_payloads(symbol, "buy", qty, False, price, 26.4))
    payloads = full_graph.payloads("order.child")
    assert payloads == expected
    # 单片直出：slices 全 1、slice 全 1、parent_id 同 id
    assert all(item["slices"] == 1 and item["slice"] == 1 for item in payloads)
    assert all(item["parent_id"] == item["id"] for item in payloads)
    # child 已被 auditor 消费（processed）
    records = full_graph.trace_events(kind="order.child")
    assert len(records) == 3
    assert all(record["status"] == "processed" for record in records)


def test_injected_large_split_650(full_graph):
    """【order_splitter｜用例｜正｜R-F04-175】注入 650>200 拆 4 片
    [163,163,162,162]（探针 2 S1 标定；二次源 ceil(650/200)=4、
    base=650//4=162、rem=650%4=2 → 前 2 片 163）；close_all/price
    逐字段继承取整。"""
    full_graph.run(8)
    payload = {
        "id": "SP1",
        "side": "sell",
        "qty": 650,
        "close_all": True,
        "price": 10.5,
    }
    full_graph.submit("order.intent", "Evt", "order.intent", "SP1", payload, ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["splits"] == 1
    assert state["children"] == 4
    assert state["events"] == 1
    assert state["passed"] == 1
    # 第二源镜像：[163,163,162,162]（余数摊前）
    assert _split(650, 200) == [163, 163, 162, 162]
    expected = _child_payloads("SP1", "sell", 650, True, 10.5, 9.6)
    assert [item["qty"] for item in expected] == [163, 163, 162, 162]
    payloads = full_graph.payloads("order.child")
    assert payloads == expected
    assert all(item["slices"] == 4 for item in payloads)
    assert all(item["parent_id"] == "SP1" for item in payloads)
    assert all(item["close_all"] is True for item in payloads)
    assert all(item["as_of"] == 9.6 for item in payloads)


def test_injected_boundary_200_and_201(full_graph):
    """【order_splitter｜用例｜合｜R-F04-175】边界：200 恰不超限单片
    直出（splits 不增）、201 最小拆分 2 片 [101,100]（探针 2 S2）；
    同批 2 意图 passed=1（批计数）。"""
    full_graph.run(8)
    full_graph.submit(
        "order.intent", "Evt", "order.intent", "SB1",
        {"id": "SB1", "side": "buy", "qty": 200, "close_all": False, "price": 10.0},
        ts=9.6,
    )
    full_graph.submit(
        "order.intent", "Evt", "order.intent", "SB2",
        {"id": "SB2", "side": "buy", "qty": 201, "close_all": False, "price": 10.0},
        ts=9.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["splits"] == 1  # 仅 SB2 拆分
    assert state["children"] == 3
    assert state["events"] == 2
    assert state["passed"] == 1  # 同帧同流一批
    # 第二源
    assert _split(200, 200) == [200]
    assert _split(201, 200) == [101, 100]
    payloads = full_graph.payloads("order.child")
    assert [item["id"] for item in payloads] == ["SB1", "SB2", "SB2"]
    assert [item["qty"] for item in payloads] == [200, 101, 100]
    assert [item["slices"] for item in payloads] == [1, 2, 2]
    assert [item["slice"] for item in payloads] == [1, 1, 2]


def test_nonpositive_qty_skipped(full_graph):
    """【order_splitter｜用例｜反｜R-F04-175】qty<=0 跳过：不拆片、
    不产 child、events 不增（业务实现 L5461-5462），但批投递 passed
    照计。"""
    full_graph.run(8)
    full_graph.submit(
        "order.intent", "Evt", "order.intent", "SZ1",
        {"id": "SZ1", "side": "buy", "qty": 0, "close_all": False, "price": 10.0},
        ts=9.6,
    )
    full_graph.submit(
        "order.intent", "Evt", "order.intent", "SZ2",
        {"id": "SZ2", "side": "sell", "qty": -5, "close_all": True, "price": 10.0},
        ts=9.6,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["splits"] == 0
    assert state["children"] == 0
    assert state["events"] == 0
    assert state["passed"] == 1
    assert full_graph.payloads("order.child") == []
    assert full_graph.pushed("order.child") == 0


def test_validation_direct_body():
    """【order_splitter｜用例｜反｜R-F04-175】直构校验（ValueError：
    单片上限必须为正）。"""
    with pytest.raises(ValueError) as excinfo:
        OrderSplitterBody(max_child_qty=0)
    assert str(excinfo.value) == "单片上限必须为正: 0"
    with pytest.raises(ValueError) as excinfo:
        OrderSplitterBody(max_child_qty=-3)
    assert str(excinfo.value) == "单片上限必须为正: -3"
    # 合法界：1 为最小正上限
    ok = OrderSplitterBody(max_child_qty=1)
    assert ok.state == {"max_child_qty": 1, "splits": 0, "children": 0, "events": 0, "passed": 0}


def test_validation_factory(make_graph):
    """【order_splitter｜用例｜反｜R-F04-175】DSL 工厂校验（ConfigError；
    T3 类型门不拦 order 域参数，错误直达工厂门：类型错→工厂直抛，
    值域错→直构 ValueError 包装为配置非法）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_child_qty": "x"}))
    assert str(excinfo.value) == "单片上限必须是整数: order.splitter（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_child_qty": 1.5}))
    assert str(excinfo.value) == "单片上限必须是整数: order.splitter（1.5）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_child_qty": 0}))
    assert str(excinfo.value) == "订单拆分 order.splitter 配置非法: 单片上限必须为正: 0"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_child_qty": -3}))
    assert str(excinfo.value) == "订单拆分 order.splitter 配置非法: 单片上限必须为正: -3"
    # 合法变体：max_child_qty 50 真实装配可拆
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"max_child_qty": 50}))
    assert graph.body(BODY_ID).state["max_child_qty"] == 50


def test_unidirectional_streams_no_ports(full_graph):
    """【order_splitter｜用例｜合｜R-F05-442】数据通道单向：DSL 节点无
    ports 键；订阅流与产出流不相交；流声明 schema 单 kind（order.intent
    只含 order.intent、order.child 只含 order.child）；体不回订自产流。
    """
    node = _node()
    assert "ports" not in node
    assert set(node["subscribe"]) & set(node["produce"]) == set()
    assert node["subscribe"] == ["order.intent"]
    assert node["produce"] == ["order.child"]
    assert _stream_decl("order.intent")["schema"] == ["order.intent"]
    assert _stream_decl("order.child")["schema"] == ["order.child"]
    body = full_graph.body(BODY_ID)
    assert set(body.subscribe) & set(body.produce) == set()
    assert "order.child" not in body.subscribe
    assert "order.intent" not in body.produce
    # 产流注册于总线；意图流在订阅表、child 流在产向可达（auditor 消费）
    assert full_graph.bus.stream("order.child") is not None
    assert BODY_ID in full_graph.engine.subscription_table["order.intent"]


def test_determinism_replay(full_graph, make_graph):
    """【order_splitter｜用例｜合｜R-F04-175】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.child") == 3
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
