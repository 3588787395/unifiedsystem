# -*- coding: utf-8 -*-
"""risk_gate（风控闸门）统一体完整测试——B07 risk 域。

r_specific：R-F04-161（闸门拦截链：规则命中→拦截→告警，四节点审计
链）＋R-F04-168（三道闸：max_weight 单标的上限（负权重亦拦）、
max_total_weight 批内 Σ|w| 上限、max_net_exposure 批内 |Σw| 上限，
后两道可传 None 关闭；批内增量扣减口径，gross/net 每批复位）。

§1 真实配置：BUSINESS_DSL 节点 risk.gate（type risk_gate，params
    {max_weight 0.3, max_total_weight 1.0, max_net_exposure 1.0}，
    subscribe portfolio.target，produce [order.risk_ok, risk.rule_hit,
    risk.block, risk.alert]）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    portfolio.target（8 消费者共享流）→ risk.gate → order.risk_ok
    （单消费者 order.intent_gen，下游涟漪下一帧）＋risk.rule_hit/
    risk.block/risk.alert（advisory 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、单例 0.5 拦截（三事件+
    四节点审计链逐字段；二次源逐位复算）、批量 4×0.25 边界放行
    （Σ|w|=1.0 恰触界）＋order.risk_ok→order.intent_gen 下游涟漪、
    max_total_weight 0.7 变体第三单拦截、max_net_exposure 0.5 变体
    （None 关闭总仓闸）、零权重转卖单、51 单审计环溢出 200（二次源）、
    40 帧自然流全量第二源（approved 6、audit 12、首末 risk_ok 锚
    点）、直构校验（反）＋max_weight 体直构无校验呈报项、工厂校验
    （反）＋max_weight NaN 工厂通行呈报项、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（三道闸规则序：weight>
    max_weight 或 <0 → max_weight；gross+|w|>max_total_weight+1e-9 →
    max_total_weight；|net+w|>max_net_exposure+1e-9 → max_net_exposure；
    批内 gross/net 复位按连续同 ts 记录分组，逐位镜像 bodies.business.
    RiskGateBody L8356-8427 与 _block_chain L8297-8354）从
    portfolio.target trace 记录（processed，按 seq）独立复算；绝不
    import 被测实现求期望。
"""

import pytest

from bodies.business import RiskGateBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.gate"
NODE_TYPE = "risk_gate"

# portfolio.target 共享流全量消费者（探针 3 subscription_table 实测 8 项）
PORTFOLIO_TARGET_CONSUMERS = {
    "portfolio.cash_manager",
    "portfolio.constraint_handler",
    "portfolio.rebalance_scheduler",
    "portfolio.target_position",
    "risk.concentration_limit",
    "risk.gate",
    "risk.industry_limit",
    "risk.stress_test",
}

INITIAL_STATE = {
    "approved": 0,
    "blocked": 0,
    "limits": {
        "max_weight": 0.3,
        "max_total_weight": 1.0,
        "max_net_exposure": 1.0,
    },
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _pt(sym, weight, ts, price=100.0, phase="Resident"):
    """portfolio.target 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "weight": weight,
        "price": price,
        "phase": phase,
        "risk_weight": round(abs(weight) * 1.4, 6),
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _target_records(graph):
    return [
        record
        for record in graph.trace_events(kind="portfolio.target")
        if record["status"] == "processed"
    ]


def _gate_second(records, params):
    """第二源：逐位镜像 RiskGateBody 三道闸与四节点审计链。

    批内 gross/net 复位：按连续同 envelope.ts 记录分组（同帧同批，
    帧时钟唯一故 ts 分组即批分组）。
    返回 (approved, blocked, risk_ok, rule_hit, block, alert, audit)。
    """
    max_weight = float(params["max_weight"])
    max_total_weight = params.get("max_total_weight", 1.0)
    max_total_weight = None if max_total_weight is None else float(max_total_weight)
    max_net_exposure = params.get("max_net_exposure", 1.0)
    max_net_exposure = None if max_net_exposure is None else float(max_net_exposure)
    approved = blocked = 0
    risk_ok, rule_hit, block, alert, audit = [], [], [], [], []
    chain = 0
    gross = net = 0.0
    last_ts = object()
    for record in records:
        payload = record["envelope"]["payload"]
        ts = float(record["envelope"]["ts"])
        if ts != last_ts:
            gross = net = 0.0
            last_ts = ts
        entity_id = str(payload.get("id") or record["subject"])
        weight = float(payload.get("weight", 0.0) or 0.0)
        price = float(payload.get("price", 10.0) or 10.0)
        if price <= 0.0:
            price = 10.0
        chain += 1
        audit.append(
            {
                "chain": chain,
                "node": 1,
                "action": "order",
                "kind": "portfolio.target",
                "rule": "max_weight",
                "entity_id": entity_id,
                "body_id": str(
                    ((record.get("envelope") or {}).get("meta") or {}).get("body")
                    or ""
                ),
                "event_id": str(record["id"]),
                "ts": ts,
                "detail": {"weight": _r(weight, 4), "limit": max_weight},
            }
        )
        if weight > max_weight or weight < 0.0:
            limit, rule = max_weight, "max_weight"
        elif (
            max_total_weight is not None
            and (gross + abs(weight)) > max_total_weight + 1e-9
        ):
            limit, rule = max_total_weight, "max_total_weight"
        elif (
            max_net_exposure is not None
            and abs(net + weight) > max_net_exposure + 1e-9
        ):
            limit, rule = max_net_exposure, "max_net_exposure"
        else:
            limit, rule = None, None
        if rule is None:
            gross += abs(weight)
            net += weight
            approved += 1
            side = "buy" if weight > 0.0 else "sell"
            risk_ok.append(
                {
                    "id": entity_id,
                    "weight": _r(weight, 4),
                    "side": side,
                    "price": _r(price),
                    "ts": ts,
                }
            )
            audit.append(
                {
                    "chain": chain,
                    "node": 2,
                    "action": "pass",
                    "kind": "order.risk_ok",
                    "rule": "max_weight",
                    "entity_id": entity_id,
                    "body_id": BODY_ID,
                    "event_id": "<ok>",
                    "ts": ts,
                    "detail": {"weight": _r(weight, 4), "side": side},
                }
            )
            continue
        blocked += 1
        for payload_out, node, action, kind in (
            ({"id": entity_id, "weight": _r(weight, 4), "limit": limit,
              "rule": rule}, 2, "rule_hit", "risk.rule_hit"),
            ({"id": entity_id, "weight": _r(weight, 4), "limit": limit,
              "rule": rule}, 3, "block", "risk.block"),
            ({"id": entity_id, "weight": _r(weight, 4), "limit": limit,
              "reason": rule}, 4, "alert", "risk.alert"),
        ):
            if node == 2:
                rule_hit.append(payload_out)
            elif node == 3:
                block.append(payload_out)
            else:
                alert.append(payload_out)
            if node == 4:
                detail = {"reason": rule}
            else:
                detail = {"weight": _r(weight, 4), "limit": limit}
            audit.append(
                {
                    "chain": chain,
                    "node": node,
                    "action": action,
                    "kind": kind,
                    "rule": rule,
                    "entity_id": entity_id,
                    "body_id": BODY_ID,
                    "event_id": "<evt>",
                    "ts": ts,
                    "detail": detail,
                }
            )
    return approved, blocked, risk_ok, rule_hit, block, alert, audit


def _assert_audit_matches(actual, expected, event_ids):
    """审计链对照：占位 event_id 按实际事件集合核对，实值（节点①入口
    事件 id）直接相等，其余逐字段。"""
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        for key in ("chain", "node", "action", "kind", "rule", "entity_id",
                    "body_id", "ts", "detail"):
            assert record[key] == want[key], key
        if want["event_id"] in ("<ok>", "<evt>"):
            assert record["event_id"] in event_ids
        else:
            assert record["event_id"] == want["event_id"]


def test_dsl_instance_and_wiring(full_graph):
    """【risk_gate｜用例｜合｜R-F04-161】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "风控闸门"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["order.risk_ok", "risk.rule_hit",
                               "risk.block", "risk.alert"]
    assert node["params"] == {"max_weight": 0.3, "max_total_weight": 1.0,
                              "max_net_exposure": 1.0}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, RiskGateBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["order.risk_ok", "risk.rule_hit",
                            "risk.block", "risk.alert"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：目标流 8 消费者全集；risk_ok 单消费者（意图生成）；
    # rule_hit/block/alert advisory 悬垂
    assert set(full_graph.engine.subscription_table["portfolio.target"]) == (
        PORTFOLIO_TARGET_CONSUMERS
    )
    assert full_graph.engine.subscription_table["order.risk_ok"] == [
        "order.intent_gen"
    ]
    assert full_graph.engine.subscription_table["risk.rule_hit"] == []
    assert full_graph.engine.subscription_table["risk.block"] == []
    assert full_graph.engine.subscription_table["risk.alert"] == []
    assert _stream_decl("order.risk_ok") == {
        "name": "order.risk_ok",
        "schema": ["order.risk_ok"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("risk.rule_hit") == {
        "name": "risk.rule_hit",
        "schema": ["risk.rule_hit"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("risk.block") == {
        "name": "risk.block",
        "schema": ["risk.block"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("risk.alert") == {
        "name": "risk.alert",
        "schema": ["risk.alert"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【risk_gate｜用例｜正｜R-F04-161】前 5 帧静默：初态不动、四出流
    全空。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    for stream in ("order.risk_ok", "risk.rule_hit", "risk.block",
                   "risk.alert"):
        assert full_graph.payloads(stream) == []
        assert full_graph.pushed(stream) == 0


def test_injection_single_block_audit_chain(full_graph):
    """【risk_gate｜用例｜合｜R-F04-161】单例 0.5 拦截：rule_hit/block/
    alert 三事件＋四节点审计链逐字段（node1 body_id 取上游注入
    meta；二次源逐位复算）。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["approved"] == 0
    assert state["blocked"] == 1
    assert state["limits"] == dict(INITIAL_STATE["limits"])
    assert full_graph.payloads("risk.rule_hit") == [
        {"id": "000001.SZ", "weight": 0.5, "limit": 0.3, "rule": "max_weight"}
    ]
    assert full_graph.payloads("risk.block") == [
        {"id": "000001.SZ", "weight": 0.5, "limit": 0.3, "rule": "max_weight"}
    ]
    assert full_graph.payloads("risk.alert") == [
        {"id": "000001.SZ", "weight": 0.5, "limit": 0.3,
         "reason": "max_weight"}
    ]
    assert full_graph.payloads("order.risk_ok") == []
    body = full_graph.body(BODY_ID)
    audit = body.audit_records()
    event_ids = {
        str(record["id"])
        for stream in ("risk.rule_hit", "risk.block", "risk.alert")
        for record in full_graph.trace_events(stream=stream)
    }
    _approved, blocked, _ok, hit, blk, alr, expected = _gate_second(
        _target_records(full_graph), _node()["params"]
    )
    assert (blocked, hit, blk, alr) == (1, full_graph.payloads("risk.rule_hit"),
                                        full_graph.payloads("risk.block"),
                                        full_graph.payloads("risk.alert"))
    _assert_audit_matches(audit, expected, event_ids)
    assert audit[0]["body_id"] == "test.inject"
    assert audit[0]["detail"] == {"weight": 0.5, "limit": 0.3}


def test_injection_batch_approve_boundary_and_ripple(full_graph):
    """【risk_gate｜用例｜合｜R-F04-168】批量 4×0.25：Σ|w|=1.0 恰触界
    放行（+1e-9 容差）；risk_ok 按提交序；order.risk_ok→order.intent_gen
    下一帧消费产意图（帧 2 入队、帧 3 投递 processed；探针 S10/S3 校准；
    二次源逐位复算）。"""
    symbols = ["000001.SZ", "000858.SZ", "600000.SH", "600519.SH"]
    for symbol in symbols:
        full_graph.submit(
            "portfolio.target", "Evt", "portfolio.target", symbol,
            _pt(symbol, 0.25, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["approved"] == 4
    assert state["blocked"] == 0
    payloads = full_graph.payloads("order.risk_ok")
    assert payloads == [
        {"id": symbol, "weight": 0.25, "side": "buy", "price": 100.0,
         "ts": 1.2}
        for symbol in symbols
    ]
    for stream in ("risk.rule_hit", "risk.block", "risk.alert"):
        assert full_graph.payloads(stream) == []
    assert len(full_graph.body(BODY_ID).audit_records()) == 8
    # 第二源：批内边界放行逐位复算
    approved, blocked, ok, hit, blk, alr, expected = _gate_second(
        _target_records(full_graph), _node()["params"]
    )
    assert (approved, blocked) == (4, 0)
    assert ok == payloads
    assert (hit, blk, alr) == ([], [], [])
    event_ids = {
        str(record["id"])
        for record in full_graph.trace_events(stream="order.risk_ok")
    }
    _assert_audit_matches(full_graph.body(BODY_ID).audit_records(), expected,
                          event_ids)
    # 下游涟漪：帧 2 order.intent_gen 消费 4 条 risk_ok 产 4 条意图
    # （意图帧 2 入队，帧 3 才投递 15 消费者→processed）
    assert (
        len([
            record
            for record in full_graph.trace_events(kind="order.intent")
            if record["status"] == "processed"
        ])
        == 0
    )
    full_graph.run(1)
    intents = full_graph.trace_events(kind="order.intent")
    assert len(intents) == 4
    assert all(record["status"] == "queued" for record in intents)
    full_graph.run(1)
    assert (
        len([
            record
            for record in full_graph.trace_events(kind="order.intent")
            if record["status"] == "processed"
        ])
        == 4
    )


def test_injection_total_weight_cap(make_graph):
    """【risk_gate｜用例｜合｜R-F04-168】max_total_weight=0.7 变体：批内
    增量扣减，第三单 0.6+0.3>0.7 拦截（limit 取被违反闸值；二次源逐位
    复算）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"max_total_weight": 0.7}))
    for symbol in ("000001.SZ", "000858.SZ", "600000.SH"):
        graph.submit(
            "portfolio.target", "Evt", "portfolio.target", symbol,
            _pt(symbol, 0.3, 1.2), ts=1.2,
        )
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["approved"] == 2
    assert state["blocked"] == 1
    assert state["limits"]["max_total_weight"] == 0.7
    assert graph.payloads("risk.block") == [
        {"id": "600000.SH", "weight": 0.3, "limit": 0.7,
         "rule": "max_total_weight"}
    ]
    approved, blocked, ok, hit, blk, alr, _audit = _gate_second(
        _target_records(graph), {"max_weight": 0.3, "max_total_weight": 0.7,
                                 "max_net_exposure": 1.0}
    )
    assert (approved, blocked) == (2, 1)
    assert ok == graph.payloads("order.risk_ok")
    assert (hit, blk, alr) == (graph.payloads("risk.rule_hit"),
                               graph.payloads("risk.block"),
                               graph.payloads("risk.alert"))


def test_injection_net_exposure_cap(make_graph):
    """【risk_gate｜用例｜合｜R-F04-168】max_total_weight=None 关闭总仓
    闸、max_net_exposure=0.5：0.3 放行、第二单 |0.3+0.3|>0.5 拦截。"""
    graph = make_graph(
        dsl=dsl_variant(
            BODY_ID,
            params={"max_total_weight": None, "max_net_exposure": 0.5},
        )
    )
    for symbol in ("000001.SZ", "000858.SZ"):
        graph.submit(
            "portfolio.target", "Evt", "portfolio.target", symbol,
            _pt(symbol, 0.3, 1.2), ts=1.2,
        )
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["approved"] == 1
    assert state["blocked"] == 1
    assert state["limits"]["max_total_weight"] is None
    assert state["limits"]["max_net_exposure"] == 0.5
    assert graph.payloads("risk.block") == [
        {"id": "000858.SZ", "weight": 0.3, "limit": 0.5,
         "rule": "max_net_exposure"}
    ]
    approved, blocked, ok, hit, blk, alr, _audit = _gate_second(
        _target_records(graph), {"max_weight": 0.3, "max_total_weight": None,
                                 "max_net_exposure": 0.5}
    )
    assert (approved, blocked) == (1, 1)
    assert ok == graph.payloads("order.risk_ok")
    assert (hit, blk, alr) == (graph.payloads("risk.rule_hit"),
                               graph.payloads("risk.block"),
                               graph.payloads("risk.alert"))


def test_injection_zero_weight_sell_side(full_graph):
    """【risk_gate｜用例｜正｜R-F04-168】零权重转卖单（side=sell）。"""
    full_graph.submit(
        "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
        _pt("000001.SZ", 0.0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["approved"] == 1
    assert state["blocked"] == 0
    assert full_graph.payloads("order.risk_ok") == [
        {"id": "000001.SZ", "weight": 0.0, "side": "sell", "price": 100.0,
         "ts": 1.2}
    ]


def test_injection_audit_ring_overflow(full_graph):
    """【risk_gate｜用例｜合｜R-F04-161】51 单全拦截：审计 4×51=204 条
    裁至环容 200，首条为 chain2 node1（二次源逐位复算）。"""
    for index in range(51):
        full_graph.submit(
            "portfolio.target", "Evt", "portfolio.target", "000001.SZ",
            _pt("000001.SZ", 0.5, 1.2), ts=1.2,
        )
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    state = body.state
    assert state["approved"] == 0
    assert state["blocked"] == 51
    audit = body.audit_records()
    assert len(audit) == 200
    assert audit[0]["chain"] == 2 and audit[0]["node"] == 1
    assert audit[-1]["chain"] == 51 and audit[-1]["node"] == 4
    event_ids = {
        str(record["id"])
        for stream in ("risk.rule_hit", "risk.block", "risk.alert")
        for record in full_graph.trace_events(stream=stream)
    }
    approved, blocked, ok, hit, blk, alr, expected = _gate_second(
        _target_records(full_graph), _node()["params"]
    )
    assert (approved, blocked, len(ok)) == (0, 51, 0)
    assert len(hit) == len(blk) == len(alr) == 51
    _assert_audit_matches(audit, expected[-200:], event_ids)


def test_natural_flow_40f_second_source(full_graph):
    """【risk_gate｜用例｜合｜R-F04-168】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：3 买（ts≈26.4，帧 22）＋3 卖
    （ts≈33.6，帧 28）全部放行 → approved 6、blocked 0、审计 12 条；
    首条 risk_ok 000001.SZ buy 0.2 price 82.132899、末条 600000.SH
    sell 0.0。帧时钟 1.2 逐帧浮点累进，事件 ts 非字面 26.4/33.6，
    锚点取 trace 记录实值（|ts-26.4|<1e-9 复核）。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["approved"] == 6
    assert state["blocked"] == 0
    assert state["limits"] == dict(INITIAL_STATE["limits"])
    body = full_graph.body(BODY_ID)
    audit = body.audit_records()
    assert len(audit) == 12
    records = _target_records(full_graph)
    first_ts = float(records[0]["envelope"]["ts"])
    assert abs(first_ts - 26.4) < 1e-9
    assert audit[0] == {
        "chain": 1, "node": 1, "action": "order",
        "kind": "portfolio.target", "rule": "max_weight",
        "entity_id": "000001.SZ", "body_id": "portfolio.weights",
        "event_id": audit[0]["event_id"], "ts": first_ts,
        "detail": {"weight": 0.2, "limit": 0.3},
    }
    payloads = full_graph.payloads("order.risk_ok")
    assert len(payloads) == 6
    assert payloads[0] == {"id": "000001.SZ", "weight": 0.2, "side": "buy",
                           "price": 82.132899, "ts": first_ts}
    assert payloads[-1]["id"] == "600000.SH"
    assert payloads[-1]["side"] == "sell"
    assert payloads[-1]["weight"] == 0.0
    assert payloads[-1]["price"] == 75.529628
    # 第二源：6 例自然记录（同 ts 分组=批）全量复算
    assert len(records) == 6
    approved, blocked, ok, hit, blk, alr, expected = _gate_second(
        records, _node()["params"]
    )
    assert (approved, blocked) == (6, 0)
    assert ok == payloads
    assert (hit, blk, alr) == ([], [], [])
    event_ids = {
        str(record["id"])
        for record in full_graph.trace_events(stream="order.risk_ok")
    }
    _assert_audit_matches(audit, expected, event_ids)


def test_validation_direct_body():
    """【risk_gate｜用例｜反｜R-F04-168】直构校验（ValueError）＋
    max_weight 体直构无校验呈报项。"""
    with pytest.raises(ValueError) as excinfo:
        RiskGateBody(max_total_weight=-1.0)
    assert str(excinfo.value) == "总仓位上限 max_total_weight 必须为正: -1.0"
    with pytest.raises(ValueError) as excinfo:
        RiskGateBody(max_net_exposure=0.0)
    assert str(excinfo.value) == "净敞口上限 max_net_exposure 必须为正: 0.0"
    # 合法界：None 关闭后两道闸
    ok = RiskGateBody(max_total_weight=None, max_net_exposure=None)
    assert ok.max_total_weight is None and ok.max_net_exposure is None
    # 呈报项（不改）：体直构不校验 max_weight（0/NaN 静默接受）
    gap = RiskGateBody(max_weight=0.0)
    assert gap.max_weight == 0.0
    gap_nan = RiskGateBody(max_weight=float("nan"))
    assert gap_nan.max_weight != gap_nan.max_weight


def test_validation_factory(make_graph):
    """【risk_gate｜用例｜反｜R-F04-168】DSL 工厂校验（ConfigError，消息
    与探针 2 S12 矩阵逐字一致）＋max_weight NaN 工厂通行呈报项。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_weight": "x"}))
    assert str(excinfo.value) == "统一体 risk.gate 的 max_weight 必须是数值: 'x'"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_weight": 0}))
    assert str(excinfo.value) == "风控闸门 max_weight 必须为正: risk.gate"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_weight": -1.0}))
    assert str(excinfo.value) == "风控闸门 max_weight 必须为正: risk.gate"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_total_weight": -1.0}))
    assert str(excinfo.value) == (
        "风控闸门 risk.gate 配置非法: 总仓位上限 max_total_weight 必须为正: -1.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"max_net_exposure": 0.0}))
    assert str(excinfo.value) == (
        "风控闸门 risk.gate 配置非法: 净敞口上限 max_net_exposure 必须为正: 0.0"
    )
    # 呈报项（不改）：工厂仅拦 max_weight<=0，NaN 经 float("nan") 比较恒
    # False 而通行，体直构亦无校验（L8265 无检查）
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"max_weight": float("nan")}))
    limits = graph.body(BODY_ID).state["limits"]
    assert limits["max_weight"] != limits["max_weight"]


def test_determinism_replay(full_graph, make_graph):
    """【risk_gate｜用例｜合｜R-F04-161】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
