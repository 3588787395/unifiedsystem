# -*- coding: utf-8 -*-
"""order_auditor（订单审计）统一体完整测试——B08 order 域 7/9。

r_specific：R-F04-183（订单全生命周期审计：订阅 order.intent/
    order.child/order.routed/order.state/fill.report 五流（生成→拆
    分→路由→状态→成交全链路旁路），每事件追加 seq/kind/id/side/
    qty/status/ts 记录到容量 audit_limit 审计环（满环截尾保最新），
    输出 order.audit 供合规事后分析；订单生命周期专属，独立于引
    擎审计链）。

§1 真实配置：BUSINESS_DSL 节点 order.auditor（type order_auditor，
    params {audit_limit 200}，五订阅，produce [order.audit]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：五输入流
    → order.auditor → order.audit（单消费者 view.log——下游唯一
    接线的 order 域产流）。
§3 功能面：DSL 实例与初态、40 帧自然流审计环 18 条逐字（探针 1 锚
    定：三券×六段、ts 26.4、by_kind 全息、stats 尾 5）、注入满环
    截尾（变体 audit_limit 5：logged 7 环存尾 5、输出不截）、注入
    最小载荷缺省补齐、直接 ValueError、工厂 ConfigError（含浮点前
    置拒绝）、下游 view.log 消费核验、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（镜像 bodies.business.
    OrderAuditorBody L6011-6026 的记录构造/环截尾逻辑）从注入序列
    独立复算；绝不 import 被测实现求期望；探针输出只做锚定校准。
"""

import pytest

from bodies.business import OrderAuditorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "order.auditor"
NODE_TYPE = "order_auditor"

# 五输入共享流全量消费者（探针 1 实测）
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
CHILD_CONSUMERS = {"order.auditor"}
ROUTED_CONSUMERS = {"order.state_tracker", "order.auditor", "exec.matcher"}
STATE_CONSUMERS = {"order.retrier", "order.amender", "order.auditor"}
FILL_CONSUMERS = {
    "order.state_tracker",
    "order.auditor",
    "exec.slippage",
    "exec.analyzer",
    "exec.cost_model",
    "perf.tca",
    "exec.fill_handler",
    "view.dashboard",
}

INITIAL_STATE = {
    "audit_limit": 200,
    "audit": [],
    "logged": 0,
    "by_kind": {},
    "events": 0,
    "passed": 0,
}

# 自然流三券提交序（探针 1 实测）
NATURAL_ORDER = ["000001.SZ", "000858.SZ", "600000.SH"]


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


def _record(seq, kind, symbol, side, qty, status, ts):
    """第二源：审计记录构造镜像（L6011-6018）。"""
    return {
        "seq": int(seq),
        "kind": str(kind),
        "id": str(symbol),
        "side": str(side or ""),
        "qty": int(qty or 0),
        "status": str(status or ""),
        "ts": _r(ts),
    }


def test_dsl_instance_and_wiring(full_graph):
    """【order_auditor｜用例｜合｜R-F04-183】DSL 实例、初态与五流装配
    （产流单消费者 view.log）。"""
    node = _node()
    assert node == {
        "id": BODY_ID,
        "type": NODE_TYPE,
        "label": "订单审计",
        "role": "operator",
        "subscribe": ["order.intent", "order.child", "order.routed", "order.state", "fill.report"],
        "produce": ["order.audit"],
        "params": {"audit_limit": 200},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, OrderAuditorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent", "order.child", "order.routed", "order.state", "fill.report"]
    assert body.produce == ["order.audit"]
    assert body.state == dict(INITIAL_STATE)
    assert body.audit_limit == 200

    assert set(full_graph.engine.subscription_table["order.intent"]) == INTENT_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.child"]) == CHILD_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.routed"]) == ROUTED_CONSUMERS
    assert set(full_graph.engine.subscription_table["order.state"]) == STATE_CONSUMERS
    assert set(full_graph.engine.subscription_table["fill.report"]) == FILL_CONSUMERS
    assert full_graph.engine.subscription_table["order.audit"] == ["view.log"]
    assert _stream_decl("order.audit") == {
        "name": "order.audit",
        "schema": ["order.audit"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_40f_ring_18_exact(full_graph):
    """【order_auditor｜用例｜正｜R-F04-183】40 帧自然流审计环 18 条逐
    字（探针 1 锚定）：三券×[intent/child/routed/state open/fill/
    state filled] 六段；state 记录无 qty/side 键→缺省 0/""；ts 全
    26.4；by_kind 全息；stats() 尾 5；输出 18 条。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    expected_ring = []
    for symbol in NATURAL_ORDER:  # seq 1-3 intent
        expected_ring.append(_record(1 + NATURAL_ORDER.index(symbol), "order.intent", symbol, "buy", 4, "", 26.4))
    for symbol in NATURAL_ORDER:  # seq 4-6 child
        expected_ring.append(_record(4 + NATURAL_ORDER.index(symbol), "order.child", symbol, "buy", 4, "", 26.4))
    for symbol in NATURAL_ORDER:  # seq 7-9 routed
        expected_ring.append(_record(7 + NATURAL_ORDER.index(symbol), "order.routed", symbol, "buy", 4, "", 26.4))
    for symbol in NATURAL_ORDER:  # seq 10-12 state open（跟踪器产状无 qty/side→0/""）
        expected_ring.append(_record(10 + NATURAL_ORDER.index(symbol), "order.state", symbol, "", 0, "open", 26.4))
    for symbol in NATURAL_ORDER:  # seq 13-15 fill
        expected_ring.append(_record(13 + NATURAL_ORDER.index(symbol), "fill.report", symbol, "buy", 4, "", 26.4))
    for symbol in NATURAL_ORDER:  # seq 16-18 state filled
        expected_ring.append(_record(16 + NATURAL_ORDER.index(symbol), "order.state", symbol, "", 0, "filled", 26.4))
    assert state == {
        "audit_limit": 200,
        "audit": expected_ring,
        "logged": 18,
        "by_kind": {"order.intent": 3, "order.child": 3, "order.routed": 3, "order.state": 6, "fill.report": 3},
        "events": 18,
        "passed": 6,
    }
    # stats()：环尾 5 条（seq 14-18）
    assert full_graph.body(BODY_ID).stats() == {
        "audit_limit": 200,
        "logged": 18,
        "by_kind": {"order.intent": 3, "order.child": 3, "order.routed": 3, "order.state": 6, "fill.report": 3},
        "audit": expected_ring[-5:],
        "events": 18,
        "passed": 6,
    }
    # 输出载荷逐条等于审计记录
    assert full_graph.payloads("order.audit") == expected_ring
    assert full_graph.pushed("order.audit") == 18


def test_injected_ring_truncation(make_graph):
    """【order_auditor｜用例｜正｜R-F04-183】变体 audit_limit 5：一批 7
    意图 → logged 7、环截尾存尾 5（seq 3-7）、by_kind 计数 7 不截、
    输出 7 条不截（环容量只约束 state 存储）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 5}))
    graph.run(8)
    for index in range(1, 8):
        symbol = "AU%d" % index
        graph.submit(
            "order.intent", "Evt", "order.intent", symbol,
            {"id": symbol, "side": "buy", "qty": index, "close_all": False, "price": 10.0},
            ts=9.6,
        )
    graph.run(1)  # 帧 9：一批 7 事件
    state = graph.body(BODY_ID).state
    expected_records = [
        _record(index, "order.intent", "AU%d" % index, "buy", index, "", 9.6)
        for index in range(1, 8)
    ]
    assert state == {
        "audit_limit": 5,
        "audit": expected_records[-5:],
        "logged": 7,
        "by_kind": {"order.intent": 7},
        "events": 7,
        "passed": 1,
    }
    # 输出全量 7 条（seq 1-7），不随环截尾
    assert graph.payloads("order.audit") == expected_records
    assert graph.pushed("order.audit") == 7
    assert [item["seq"] for item in graph.body(BODY_ID).state["audit"]] == [3, 4, 5, 6, 7]


def test_injected_minimal_payload_defaults(full_graph):
    """【order_auditor｜用例｜合｜R-F04-183】最小载荷 {id} 注入：side/
    qty/status/seq/ts 缺省补齐（""/0/""/1/_round(ts)）。"""
    full_graph.run(8)
    full_graph.submit("fill.report", "Evt", "fill.report", "FX", {"id": "FX"}, ts=9.6)
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    expected = [_record(1, "fill.report", "FX", "", 0, "", 9.6)]
    assert state == {
        "audit_limit": 200,
        "audit": expected,
        "logged": 1,
        "by_kind": {"fill.report": 1},
        "events": 1,
        "passed": 1,
    }
    assert full_graph.payloads("order.audit") == expected


def test_validation_direct_constructor():
    """【order_auditor｜用例｜反｜R-F04-183】直接构造 ValueError：环容
    量非正拒绝；合法容量入初态。"""
    with pytest.raises(ValueError, match=r"审计环容量必须为正: 0"):
        OrderAuditorBody(audit_limit=0)
    with pytest.raises(ValueError, match=r"审计环容量必须为正: -1"):
        OrderAuditorBody(audit_limit=-1)
    body = OrderAuditorBody(audit_limit=5)
    assert body.state == {
        "audit_limit": 5,
        "audit": [],
        "logged": 0,
        "by_kind": {},
        "events": 0,
        "passed": 0,
    }


def test_validation_factory_variants(make_graph):
    """【order_auditor｜用例｜反｜R-F04-183】工厂参数面：非整数（含浮
    点）前置拒绝；非正包装 ValueError；合法变体入参生效。"""
    with pytest.raises(ConfigError, match=r"审计环容量必须是整数: order.auditor（'x'）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": "x"}))
    with pytest.raises(ConfigError, match=r"审计环容量必须是整数: order.auditor（1.5）"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 1.5}))
    with pytest.raises(ConfigError, match=r"订单审计 order.auditor 配置非法: 审计环容量必须为正: 0"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 0}))
    with pytest.raises(ConfigError, match=r"订单审计 order.auditor 配置非法: 审计环容量必须为正: -3"):
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": -3}))
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 5}))
    body = graph.body(BODY_ID)
    assert body.audit_limit == 5
    assert body.state == {
        "audit_limit": 5,
        "audit": [],
        "logged": 0,
        "by_kind": {},
        "events": 0,
        "passed": 0,
    }


def test_downstream_view_log_consumption(full_graph):
    """【order_auditor｜用例｜正｜R-F04-183】下游接线核验：自然 18 条
    order.audit 全部由 view.log 消费处理（唯一 order 域已接线产
    流）。"""
    full_graph.run(40)
    records = full_graph.trace_events(kind="order.audit")
    assert len(records) == 18
    assert all(record["status"] == "processed" for record in records)
    assert all(record["bodies"] == ["view.log"] for record in records)
    assert full_graph.pushed("order.audit") == 18


def test_determinism_replay(full_graph, make_graph):
    """【order_auditor｜用例｜合｜R-F04-183】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.pushed("order.audit") == 18
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
