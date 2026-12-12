# -*- coding: utf-8 -*-
"""compliance_check（合规检查）统一体完整测试——B07 risk 域。

r_specific：R-F04-169（合规检查：禁入名单禁买、单笔限购 max_qty、
披露线 disclosure_qty 标记 disclose；每次检查追加审计记录，audit 环
保留最近 audit_limit 条）。

§1 真实配置：BUSINESS_DSL 节点 risk.compliance_check（type
    compliance_check，params {restricted_list [600519.SH], max_qty 500,
    disclosure_qty 300}，subscribe order.intent，produce risk.compliance）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    order.intent（15 消费者共享流）→ risk.compliance_check →
    risk.compliance（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、四例注入矩阵（restricted
    优先于 exceeds_limit；卖不受禁入限；披露线 >= 含边界；二次源逐位
    复算含审计环）、审计环 55 例裁剪到 50（首 seq=6）、40 帧自然流
    全量第二源、直构校验（反）、工厂校验（反）、audit_limit 工厂透传
    三态（25 透传/0 非正拒绝/"x" 非整数拒绝——E-6 修复回归，b07）、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（规则优先级/披露判定/审计环
    裁剪逐位镜像 bodies.business.ComplianceCheckBody L5015-5084）从
    order.intent trace 记录（processed，按 seq）独立复算；绝不 import
    被测实现求期望。
"""

import pytest

from bodies.business import ComplianceCheckBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.compliance_check"
NODE_TYPE = "compliance_check"

# order.intent 共享流全量消费者（探针 3 subscription_table 实测 15 项）
ORDER_INTENT_CONSUMERS = {
    "exec.analyzer",
    "exec.iceberg",
    "exec.pov",
    "exec.slippage",
    "exec.smart_router",
    "exec.twap",
    "exec.vwap",
    "order.algo_selector",
    "order.amender",
    "order.auditor",
    "order.prioritizer",
    "order.router",
    "order.splitter",
    "perf.tca",
    "risk.compliance_check",
}

INITIAL_STATE = {
    "restricted_list": ["600519.SH"],
    "max_qty": 500,
    "disclosure_qty": 300,
    "audit_limit": 50,
    "audit": [],
    "checks": 0,
    "blocks": 0,
    "disclosed": 0,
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


def _oi(sym, side, qty, ts, price=100.0):
    """order.intent 自然形状（探针 2 S3 实测样例镜像）。"""
    return {
        "id": sym,
        "side": side,
        "qty": qty,
        "close_all": False,
        "target": qty,
        "current": 0,
        "weight": 0.2,
        "price": price,
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _intent_records(graph):
    return [
        record
        for record in graph.trace_events(kind="order.intent")
        if record["status"] == "processed"
    ]


def _compliance_second(records, params):
    """第二源：逐位镜像 ComplianceCheckBody._run 的三规则与审计环。

    返回 (audit, checks, blocks, disclosed, events, payloads)。
    """
    restricted = set(params["restricted_list"])
    max_qty = int(params["max_qty"])
    disclosure_qty = int(params["disclosure_qty"])
    audit_limit = 50
    audit = []
    checks = blocks = disclosed = events = 0
    payloads = []
    for record in records:
        if record["kind"] != "order.intent":
            continue
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["subject"])
        side = str(payload.get("side") or "")
        try:
            qty = int(payload.get("qty", 0) or 0)
        except (TypeError, ValueError):
            continue
        reason = ""
        if side == "buy" and symbol in restricted:
            reason = "restricted"
        elif qty > max_qty:
            reason = "exceeds_limit"
        disclose = qty >= disclosure_qty and disclosure_qty > 0
        passed = not reason
        audit.append(
            {
                "seq": checks + 1,
                "id": symbol,
                "side": side,
                "qty": int(qty),
                "action": "pass" if passed else "block",
                "reason": reason,
                "disclose": bool(disclose),
                "ts": _r(record["envelope"]["ts"]),
            }
        )
        if len(audit) > audit_limit:
            audit = audit[-audit_limit:]
        checks += 1
        if not passed:
            blocks += 1
        if disclose:
            disclosed += 1
        events += 1
        payloads.append(
            {
                "id": symbol,
                "passed": bool(passed),
                "action": "pass" if passed else "block",
                "reason": reason,
                "disclose": bool(disclose),
                "side": side,
                "qty": int(qty),
                "max_qty": max_qty,
                "disclosure_qty": disclosure_qty,
                "restricted": bool(side == "buy" and symbol in restricted),
                "as_of": _r(record["envelope"]["ts"]),
            }
        )
    return audit, checks, blocks, disclosed, events, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【compliance_check｜用例｜合｜R-F04-169】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "合规检查"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["order.intent"]
    assert node["produce"] == ["risk.compliance"]
    assert node["params"] == {
        "restricted_list": ["600519.SH"],
        "max_qty": 500,
        "disclosure_qty": 300,
    }

    body = full_graph.body(BODY_ID)
    assert isinstance(body, ComplianceCheckBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["order.intent"]
    assert body.produce == ["risk.compliance"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：意图流 15 消费者全集；合规流悬垂
    assert set(full_graph.engine.subscription_table["order.intent"]) == (
        ORDER_INTENT_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.compliance"] == []
    assert _stream_decl("risk.compliance") == {
        "name": "risk.compliance",
        "schema": ["risk.compliance"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【compliance_check｜用例｜正｜R-F04-169】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.compliance") == []
    assert full_graph.pushed("risk.compliance") == 0


def test_injection_rule_matrix_and_audit(full_graph):
    """【compliance_check｜用例｜合｜R-F04-169】四例矩阵：restricted 优先
    于 exceeds_limit（买禁入标的 600 股）；卖不受禁入限（600>500 拦
    exceeds_limit）；披露线 300 >= 含边界；299 不披露。审计环逐条追
    加（二次源逐位复算）。"""
    cases = [
        # (sym, side, qty, ts, reason, disclose)
        ("600519.SH", "buy", 600, 1.2, "restricted", True),
        ("600519.SH", "sell", 600, 2.4, "exceeds_limit", True),
        ("000001.SZ", "buy", 300, 3.6, "", True),
        ("000001.SZ", "buy", 299, 4.8, "", False),
    ]
    expected_states = [
        dict(INITIAL_STATE, audit=[
            {"seq": 1, "id": "600519.SH", "side": "buy", "qty": 600,
             "action": "block", "reason": "restricted", "disclose": True, "ts": 1.2},
        ], checks=1, blocks=1, disclosed=1, events=1, passed=1),
        dict(INITIAL_STATE, audit=[
            {"seq": 1, "id": "600519.SH", "side": "buy", "qty": 600,
             "action": "block", "reason": "restricted", "disclose": True, "ts": 1.2},
            {"seq": 2, "id": "600519.SH", "side": "sell", "qty": 600,
             "action": "block", "reason": "exceeds_limit", "disclose": True, "ts": 2.4},
        ], checks=2, blocks=2, disclosed=2, events=2, passed=2),
        dict(INITIAL_STATE, audit=[
            {"seq": 1, "id": "600519.SH", "side": "buy", "qty": 600,
             "action": "block", "reason": "restricted", "disclose": True, "ts": 1.2},
            {"seq": 2, "id": "600519.SH", "side": "sell", "qty": 600,
             "action": "block", "reason": "exceeds_limit", "disclose": True, "ts": 2.4},
            {"seq": 3, "id": "000001.SZ", "side": "buy", "qty": 300,
             "action": "pass", "reason": "", "disclose": True, "ts": 3.6},
        ], checks=3, blocks=2, disclosed=3, events=3, passed=3),
        dict(INITIAL_STATE, audit=[
            {"seq": 1, "id": "600519.SH", "side": "buy", "qty": 600,
             "action": "block", "reason": "restricted", "disclose": True, "ts": 1.2},
            {"seq": 2, "id": "600519.SH", "side": "sell", "qty": 600,
             "action": "block", "reason": "exceeds_limit", "disclose": True, "ts": 2.4},
            {"seq": 3, "id": "000001.SZ", "side": "buy", "qty": 300,
             "action": "pass", "reason": "", "disclose": True, "ts": 3.6},
            {"seq": 4, "id": "000001.SZ", "side": "buy", "qty": 299,
             "action": "pass", "reason": "", "disclose": False, "ts": 4.8},
        ], checks=4, blocks=2, disclosed=3, events=4, passed=4),
    ]
    expected_payloads = [
        {"id": "600519.SH", "passed": False, "action": "block", "reason": "restricted", "disclose": True, "side": "buy", "qty": 600, "max_qty": 500, "disclosure_qty": 300, "restricted": True, "as_of": 1.2},
        {"id": "600519.SH", "passed": False, "action": "block", "reason": "exceeds_limit", "disclose": True, "side": "sell", "qty": 600, "max_qty": 500, "disclosure_qty": 300, "restricted": False, "as_of": 2.4},
        {"id": "000001.SZ", "passed": True, "action": "pass", "reason": "", "disclose": True, "side": "buy", "qty": 300, "max_qty": 500, "disclosure_qty": 300, "restricted": False, "as_of": 3.6},
        {"id": "000001.SZ", "passed": True, "action": "pass", "reason": "", "disclose": False, "side": "buy", "qty": 299, "max_qty": 500, "disclosure_qty": 300, "restricted": False, "as_of": 4.8},
    ]
    for (sym, side, qty, ts, _, _), expected in zip(cases, expected_states):
        full_graph.submit(
            "order.intent", "Evt", "order.intent", sym,
            _oi(sym, side, qty, ts), ts=ts,
        )
        full_graph.run(1)
        assert full_graph.body(BODY_ID).state == expected
    payloads = full_graph.payloads("risk.compliance")
    assert payloads == expected_payloads
    # stats() 口径：audit 取最近 5 条
    body = full_graph.body(BODY_ID)
    assert body.stats() == {
        "restricted_list": ["600519.SH"],
        "max_qty": 500,
        "disclosure_qty": 300,
        "checks": 4,
        "blocks": 2,
        "disclosed": 3,
        "audit": expected_states[3]["audit"],
        "events": 4,
        "passed": 4,
    }
    # 第二源：规则优先级/披露/审计环逐位复算
    records = _intent_records(full_graph)
    assert len(records) == 4
    audit, checks, blocks, disclosed, events, expected = _compliance_second(
        records, _node()["params"]
    )
    assert (checks, blocks, disclosed, events) == (4, 2, 3, 4)
    assert audit == expected_states[3]["audit"]
    assert payloads == expected


def test_injection_audit_ring_trims_to_limit(full_graph):
    """【compliance_check｜用例｜合｜R-F04-169】审计环裁剪：55 例检查 >
    audit_limit 50 → 环存最近 50 条（首 seq=6，二次源复算）。"""
    for k in range(55):
        full_graph.submit(
            "order.intent", "Evt", "order.intent", "000001.SZ",
            _oi("000001.SZ", "buy", 4, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["checks"] == 55
    assert state["blocks"] == 0
    assert state["disclosed"] == 0
    assert state["events"] == 55
    assert state["passed"] == 1
    audit = state["audit"]
    assert len(audit) == 50
    assert audit[0]["seq"] == 6
    assert audit[-1]["seq"] == 55
    assert all(entry["action"] == "pass" and entry["qty"] == 4 for entry in audit)
    # stats() 审计只取最近 5 条
    stats_audit = full_graph.body(BODY_ID).stats()["audit"]
    assert [entry["seq"] for entry in stats_audit] == [51, 52, 53, 54, 55]
    # 第二源：环内裁剪逐位复算
    records = _intent_records(full_graph)
    assert len(records) == 55
    audit2, checks, blocks, disclosed, events, expected = _compliance_second(
        records, _node()["params"]
    )
    assert (checks, blocks, disclosed, events) == (55, 0, 0, 55)
    assert audit2 == audit
    assert len(expected) == 55
    assert expected[0] == {
        "id": "000001.SZ", "passed": True, "action": "pass", "reason": "",
        "disclose": False, "side": "buy", "qty": 4, "max_qty": 500,
        "disclosure_qty": 300, "restricted": False, "as_of": 1.2,
    }


def test_natural_flow_40f_second_source(full_graph):
    """【compliance_check｜用例｜合｜R-F04-169】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：ts 26.4 再平衡批次经意图生成器
    产出 3 笔买单（各 qty 4）→ checks=3、blocks=0、disclosed=0、
    events=3、passed=1；审计环 3 条全 buy/pass/不披露。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["checks"] == 3
    assert state["blocks"] == 0
    assert state["disclosed"] == 0
    assert state["events"] == 3
    assert state["passed"] == 1
    audit = state["audit"]
    assert len(audit) == 3
    assert [entry["seq"] for entry in audit] == [1, 2, 3]
    assert {entry["id"] for entry in audit} == {
        "000001.SZ", "000858.SZ", "600000.SH",
    }
    for entry in audit:
        assert entry == {
            "seq": entry["seq"],
            "id": entry["id"],
            "side": "buy",
            "qty": 4,
            "action": "pass",
            "reason": "",
            "disclose": False,
            "ts": 26.4,
        }
    # 第二源：自然 3 笔意图全量复算
    records = _intent_records(full_graph)
    assert len(records) == 3
    audit2, checks, blocks, disclosed, events, expected = _compliance_second(
        records, _node()["params"]
    )
    assert (checks, blocks, disclosed, events) == (3, 0, 0, 3)
    assert audit2 == audit
    assert expected == full_graph.payloads("risk.compliance")
    assert full_graph.pushed("risk.compliance") == 3


def test_validation_direct_body():
    """【compliance_check｜用例｜反｜R-F04-169】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="限购数量必须为正: 0"):
        ComplianceCheckBody(max_qty=0)
    with pytest.raises(ValueError, match="披露线必须非负: -1"):
        ComplianceCheckBody(disclosure_qty=-1)
    with pytest.raises(ValueError, match="审计环容量必须为正: 0"):
        ComplianceCheckBody(audit_limit=0)
    # 合法界：披露线 0（永不披露）
    ok = ComplianceCheckBody(disclosure_qty=0)
    assert ok.disclosure_qty == 0


def test_validation_factory(make_graph):
    """【compliance_check｜用例｜反｜R-F04-169】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致；audit_limit 工厂透传单列（E-6
    修复后三态，见 test_validation_factory_audit_limit_passthrough）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"restricted_list": "x"}))
    assert str(excinfo.value) == "禁入名单必须是列表: risk.compliance_check（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_qty": "x"}))
    assert str(excinfo.value) == "限购数量必须是整数: risk.compliance_check（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"disclosure_qty": "x"}))
    assert str(excinfo.value) == "披露线必须是整数: risk.compliance_check（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_qty": 0}))
    assert str(excinfo.value) == (
        "合规检查 risk.compliance_check 配置非法: 限购数量必须为正: 0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"disclosure_qty": -1}))
    assert str(excinfo.value) == (
        "合规检查 risk.compliance_check 配置非法: 披露线必须非负: -1"
    )


def test_validation_factory_audit_limit_passthrough(make_graph):
    """【compliance_check｜用例｜合+反｜R-F04-169】E-6 修复回归（b07 E-6，
    任务11）：audit_limit 现经工厂参数（_factory_compliance_check 读
    params["audit_limit"]，缺省 None→50；非整数 → ConfigError「审计环
    容量必须是整数」；非正 → ctor ValueError 由工厂包装「配置非法」）。
    三态：25 透传（body 属性与 state 同值）、0 非正拒绝、"x" 非整数
    拒绝。

    A2 重锚：旧断言 assert graph.body(BODY_ID).state["audit_limit"]
    == 50——变体携带 audit_limit=0 编译不报错且保持缺省 50（工厂透传
    缺口呈报项，见 b07-verdicts.md）；E-6 修复后缺口闭合，改验透传
    正例＋双拒绝反例。
    """
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 25}))
    body = graph.body(BODY_ID)
    assert body.audit_limit == 25
    assert body.state["audit_limit"] == 25
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": 0}))
    assert str(excinfo.value) == (
        "合规检查 risk.compliance_check 配置非法: 审计环容量必须为正: 0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"audit_limit": "x"}))
    assert str(excinfo.value) == "审计环容量必须是整数: risk.compliance_check（'x'）"


def test_determinism_replay(full_graph, make_graph):
    """【compliance_check｜用例｜合｜R-F04-169】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
