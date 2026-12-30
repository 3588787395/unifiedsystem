# -*- coding: utf-8 -*-
"""risk_drawdown（回撤监控）统一体完整测试——B07 risk 域。

r_specific：R-F04-164（成交名义敞口监控：exposure=_round(Σ signed_qty
×price)；|exposure|>limit 严格越界边缘触发产出规则命中＋告警双事件
审计链（节点①②④，无③拦截对象）；breached 粘滞不自动复位）。

§1 真实配置：BUSINESS_DSL 节点 risk.drawdown（type risk_drawdown，
    params {limit 200000.0}，subscribe position.update，produce
    [risk.rule_hit, risk.alert]；role container 仅标注、无 container
    键不折叠，经 TYPE_FACTORIES 实例化为普通 RiskDrawdownBody）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    position.update（3 消费者共享流）→ risk.drawdown → risk.rule_hit/
    risk.alert（advisory 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、单例 220000 越界（双事件
    ＋三节点审计链逐字段；二次源逐位复算）、200000 恰等界不触发（严
    格 >）、粘滞无复位＋已破界再越界不重复告警、零数量更新、40 帧
    自然流全量第二源（updates 3、exposure 1060.575544）、直构无校验
    呈报项（反）、工厂校验（反）＋NaN 通行呈报项、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（qty=int(signed_qty or 0)、
    exposure=_round(6) 累计、|exposure|>limit 严格比较、边缘触发、
    审计链节点①②④，逐位镜像 bodies.business.RiskDrawdownBody
    L8465-8528）从 position.update trace 记录（processed，按 seq）独
    立复算；绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import RiskDrawdownBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.drawdown"
NODE_TYPE = "risk_drawdown"

# position.update 共享流全量消费者（subscription_table 实测 3 项；任务 7
# §②#1 改线后：意图生成改订 position.update.delay，环延迟体补位——数量仍 3）
POSITION_UPDATE_CONSUMERS = {"position.book", "risk.drawdown",
                             "exec.fill_handler.delay1"}

INITIAL_STATE = {
    "updates": 0,
    "exposure": 0.0,
    "alerts": 0,
    "limit": 200000.0,
    "breached": False,
}


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _pu(sym, signed_qty, ts, price=100.0):
    """position.update 自然形状（探针 2 实测样例镜像）。"""
    return {
        "id": sym,
        "side": "buy" if signed_qty >= 0 else "sell",
        "qty": abs(signed_qty),
        "close_all": False,
        "price": price,
        "fee": 0.1,
        "ts": ts,
        "signed_qty": signed_qty,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _update_records(graph):
    """risk.drawdown 输入流（position.update）的 processed 记录。

    按 stream 过滤而非仅按 kind：任务 7 §②#1 后 position.update.delay
    流同载 position.update kind 的延迟透传副本（kind 过滤会误纳入），
    risk.drawdown 仅订阅 position.update，第二源须精确镜像其输入流。
    """
    return [
        record
        for record in graph.trace_events(
            kind="position.update", stream="position.update"
        )
        if record["status"] == "processed"
    ]


def _drawdown_second(records, limit):
    """第二源：逐位镜像 RiskDrawdownBody._run 敞口累计与边缘触发。

    返回 (updates, exposure, alerts, breached, rule_hit, alert, audit)。
    """
    limit = float(limit)
    updates = alerts = 0
    exposure = 0.0
    breached = False
    rule_hit, alert, audit = [], [], []
    chain = 0
    for record in records:
        payload = record["envelope"]["payload"]
        qty = int(payload.get("signed_qty", 0) or 0)
        price = float(payload.get("price", 0.0) or 0.0)
        updates += 1
        exposure = _r(exposure + qty * price)
        now_breached = abs(float(exposure)) > limit
        if now_breached and not breached:
            breached = True
            alerts += 1
            entity_id = str(payload.get("id") or record["subject"])
            ts = float(record["envelope"]["ts"])
            chain += 1
            audit.append(
                {
                    "chain": chain,
                    "node": 1,
                    "action": "order",
                    "kind": "position.update",
                    "rule": "exposure_limit",
                    "entity_id": entity_id,
                    "body_id": str(
                        ((record.get("envelope") or {}).get("meta") or {}).get(
                            "body"
                        )
                        or ""
                    ),
                    "event_id": str(record["id"]),
                    "ts": ts,
                    "detail": {"signed_qty": qty, "price": price},
                }
            )
            hit = {
                "reason": "exposure_limit",
                "exposure": exposure,
                "limit": limit,
                "rule": "exposure_limit",
            }
            rule_hit.append(hit)
            audit.append(
                {
                    "chain": chain,
                    "node": 2,
                    "action": "rule_hit",
                    "kind": "risk.rule_hit",
                    "rule": "exposure_limit",
                    "entity_id": entity_id,
                    "body_id": BODY_ID,
                    "event_id": "<evt>",
                    "ts": ts,
                    "detail": {"exposure": exposure, "limit": limit},
                }
            )
            alr = {
                "reason": "exposure_limit",
                "exposure": exposure,
                "limit": limit,
            }
            alert.append(alr)
            audit.append(
                {
                    "chain": chain,
                    "node": 4,
                    "action": "alert",
                    "kind": "risk.alert",
                    "rule": "exposure_limit",
                    "entity_id": entity_id,
                    "body_id": BODY_ID,
                    "event_id": "<evt>",
                    "ts": ts,
                    "detail": {"exposure": exposure, "limit": limit},
                }
            )
    return updates, exposure, alerts, breached, rule_hit, alert, audit


def _assert_audit_matches(actual, expected, event_ids):
    assert len(actual) == len(expected)
    for record, want in zip(actual, expected):
        for key in ("chain", "node", "action", "kind", "rule", "entity_id",
                    "body_id", "ts", "detail"):
            assert record[key] == want[key], key
        if want["event_id"] == "<evt>":
            assert record["event_id"] in event_ids
        else:
            assert record["event_id"] == want["event_id"]


def test_dsl_instance_and_wiring(full_graph):
    """【risk_drawdown｜用例｜合｜R-F04-164】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "回撤监控"
    assert node["role"] == "container"
    assert "container" not in node  # 仅 role 标注：不折叠、普通体实例化
    assert node["subscribe"] == ["position.update"]
    assert node["produce"] == ["risk.rule_hit", "risk.alert"]
    assert node["params"] == {"limit": 200000.0}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, RiskDrawdownBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["position.update"]
    assert body.produce == ["risk.rule_hit", "risk.alert"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：持仓更新流 3 消费者；rule_hit/alert advisory 悬垂
    assert set(full_graph.engine.subscription_table["position.update"]) == (
        POSITION_UPDATE_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.rule_hit"] == []
    assert full_graph.engine.subscription_table["risk.alert"] == []
    assert _stream_decl("risk.rule_hit") == {
        "name": "risk.rule_hit",
        "schema": ["risk.rule_hit"],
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
    """【risk_drawdown｜用例｜正｜R-F04-164】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.rule_hit") == []
    assert full_graph.payloads("risk.alert") == []
    assert full_graph.pushed("risk.rule_hit") == 0
    assert full_graph.pushed("risk.alert") == 0


def test_injection_breach_audit_chain(full_graph):
    """【risk_drawdown｜用例｜合｜R-F04-164】单例 2000×110=220000 越界：
    规则命中＋告警双事件、三节点审计链逐字段（节点③缺位无拦截对象；
    二次源逐位复算）。"""
    full_graph.submit(
        "position.update", "Evt", "position.update", "000001.SZ",
        _pu("000001.SZ", 2000, 1.2, price=110.0), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "updates": 1,
        "exposure": 220000.0,
        "alerts": 1,
        "limit": 200000.0,
        "breached": True,
    }
    assert full_graph.payloads("risk.rule_hit") == [
        {"reason": "exposure_limit", "exposure": 220000.0, "limit": 200000.0,
         "rule": "exposure_limit"}
    ]
    assert full_graph.payloads("risk.alert") == [
        {"reason": "exposure_limit", "exposure": 220000.0, "limit": 200000.0}
    ]
    body = full_graph.body(BODY_ID)
    audit = body.audit_records()
    event_ids = {
        str(record["id"])
        for stream in ("risk.rule_hit", "risk.alert")
        for record in full_graph.trace_events(stream=stream)
    }
    (updates, exposure, alerts, breached, hit, alr,
     expected) = _drawdown_second(
        _update_records(full_graph), _node()["params"]["limit"]
    )
    assert (updates, exposure, alerts, breached) == (1, 220000.0, 1, True)
    assert hit == full_graph.payloads("risk.rule_hit")
    assert alr == full_graph.payloads("risk.alert")
    _assert_audit_matches(audit, expected, event_ids)
    assert audit[0]["body_id"] == "test.inject"
    assert audit[0]["detail"] == {"signed_qty": 2000, "price": 110.0}


def test_injection_boundary_equal_not_breached(full_graph):
    """【risk_drawdown｜用例｜反｜R-F04-164】2000×100=200000 恰等 limit：
    严格 > 不触发（探针 S5 边界矩阵）。"""
    full_graph.submit(
        "position.update", "Evt", "position.update", "000001.SZ",
        _pu("000001.SZ", 2000, 1.2, price=100.0), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "updates": 1,
        "exposure": 200000.0,
        "alerts": 0,
        "limit": 200000.0,
        "breached": False,
    }
    assert full_graph.payloads("risk.rule_hit") == []
    assert full_graph.payloads("risk.alert") == []


def test_injection_sticky_no_recovery_no_repeat(full_graph):
    """【risk_drawdown｜用例｜合｜R-F04-164】破界粘滞：回落限内 breached
    不复位、再越界不重复告警（边缘触发；二次源逐位复算）。"""
    steps = [
        ("000001.SZ", 2000, 1.2, 110.0),
        ("000001.SZ", -500, 2.4, 110.0),
        ("000001.SZ", 1000, 3.6, 110.0),
    ]
    for sym, signed_qty, ts, price in steps:
        full_graph.submit(
            "position.update", "Evt", "position.update", sym,
            _pu(sym, signed_qty, ts, price=price), ts=ts,
        )
        full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == {
        "updates": 3,
        "exposure": 275000.0,
        "alerts": 1,
        "limit": 200000.0,
        "breached": True,
    }
    assert len(full_graph.payloads("risk.rule_hit")) == 1
    assert len(full_graph.payloads("risk.alert")) == 1
    (updates, exposure, alerts, breached, hit, alr,
     expected) = _drawdown_second(
        _update_records(full_graph), _node()["params"]["limit"]
    )
    assert (updates, exposure, alerts, breached) == (3, 275000.0, 1, True)
    assert len(hit) == len(alr) == 1
    assert len(expected) == 3


def test_injection_zero_quantity(full_graph):
    """【risk_drawdown｜用例｜正｜R-F04-164】零数量更新：updates++、敞口
    不变、无事件。"""
    full_graph.submit(
        "position.update", "Evt", "position.update", "000001.SZ",
        _pu("000001.SZ", 0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state == dict(INITIAL_STATE, updates=1)
    assert full_graph.payloads("risk.rule_hit") == []
    assert full_graph.payloads("risk.alert") == []


def test_natural_flow_40f_second_source(full_graph):
    """【risk_drawdown｜用例｜合｜R-F04-164】40 帧自然流全量第二源。

    自然流锚点（探针 1/3，seed=7）：3 笔成交更新、exposure
    1060.575544、无告警、未破界（rule_hit/alert 悬垂流零推送）。
    """
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["updates"] == 3
    assert state["exposure"] == 1060.575544
    assert state["alerts"] == 0
    assert state["breached"] is False
    assert state["limit"] == 200000.0
    assert full_graph.payloads("risk.rule_hit") == []
    assert full_graph.payloads("risk.alert") == []
    assert full_graph.pushed("risk.rule_hit") == 0
    assert full_graph.pushed("risk.alert") == 0
    records = _update_records(full_graph)
    assert len(records) == 3
    (updates, exposure, alerts, breached, hit, alr,
     expected) = _drawdown_second(
        records, _node()["params"]["limit"]
    )
    assert (updates, exposure, alerts, breached) == (3, 1060.575544, 0, False)
    assert (hit, alr, expected) == ([], [], [])


def test_validation_direct_body_no_check():
    """【risk_drawdown｜用例｜反｜R-F04-164】直构无校验呈报项：limit 仅
    float 强转，0/负数/字符串数值静默接受（体级防线缺位，依赖工厂）。"""
    zero = RiskDrawdownBody(limit=0.0)
    assert zero.limit == 0.0
    negative = RiskDrawdownBody(limit=-1.0)
    assert negative.limit == -1.0
    coerced = RiskDrawdownBody(limit="2e5")
    assert coerced.limit == 200000.0


def test_validation_factory(make_graph):
    """【risk_drawdown｜用例｜反｜R-F04-164】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）＋NaN 通行呈报项。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"limit": "x"}))
    assert str(excinfo.value) == "统一体 risk.drawdown 的 limit 必须是数值: 'x'"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"limit": 0}))
    assert str(excinfo.value) == "回撤监控 limit 必须为正: risk.drawdown"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"limit": -1.0}))
    assert str(excinfo.value) == "回撤监控 limit 必须为正: risk.drawdown"
    # 合法变体：limit 收紧
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"limit": 150000.0}))
    assert graph.body(BODY_ID).state["limit"] == 150000.0
    # 呈报项（不改）：NaN 经 float("nan") 后与 0 比较恒 False 而通行
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"limit": float("nan")}))
    limit = graph.body(BODY_ID).state["limit"]
    assert limit != limit


def test_determinism_replay(full_graph, make_graph):
    """【risk_drawdown｜用例｜合｜R-F04-164】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
