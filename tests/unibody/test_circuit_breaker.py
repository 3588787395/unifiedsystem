# -*- coding: utf-8 -*-
"""circuit_breaker（熔断暂停）统一体完整测试——B07 risk 域。

r_specific：R-F04-170（熔断暂停：raw 波动超 vol_spike 触发，冷却
cooldown 秒后自动复位，边界含 ts-last_trip>=cooldown）＋R-F05-256
（熔断触发后引擎继续迭代：tripped 持久、事件流不断）。

§1 真实配置：BUSINESS_DSL 节点 risk.circuit_breaker（type
    circuit_breaker，params {vol_spike 0.05, cooldown 60.0}，subscribe
    factor.value，produce risk.circuit_breaker）。
§2 全系统上下文：真实全量图运行（build_system，seed=7）：
    factor.value（7 消费者共享流）→ risk.circuit_breaker →
    risk.circuit_breaker（Snapshot 悬垂流）。
§3 功能面：DSL 实例与初态、前 5 帧静默期、批量 4 例超阈触发（首个
    trips=1、后续复述 tripped；二次源逐位复算）、raw=0 不触发但计事
    件、raw<0 跳过、cooldown=2.4 变体复位/复熔/同帧复位复熔（ts
    10/12.4/13/15.5）、cooldown=0 永不复位、40 帧自然流全量第二源
    （trips 1、last_trip 15.6、current 2.09270222、events 48；R-F05-256
    熔断后引擎持续迭代）、直构校验（反）、工厂校验（反）、确定性复跑
    等价。

第二源纪律：期望值由本文件内联重实现（触发/冷却复位/同帧再触发算
    术逐位镜像 bodies.business.CircuitBreakerBody L5136-5186：仅认
    factor=="volatility"、raw<0 跳过、untrip 需 cooldown>0 且
    ts-last_trip>=cooldown（含界）、trip 需 current>vol_spike 且未
    触发、state current=_round(raw,8)）从 factor.value trace 记录
    （processed，按 seq）独立复算；绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import CircuitBreakerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "risk.circuit_breaker"
NODE_TYPE = "circuit_breaker"

# factor.value 共享流全量消费者（探针 3 subscription_table 实测 7 项）
FACTOR_VALUE_CONSUMERS = {
    "factor.combiner",
    "factor.ic_tracker",
    "factor.normalizer",
    "risk.budget_allocator",
    "risk.circuit_breaker",
    "risk.volatility_targeting",
    "signal.threshold",
}

INITIAL_STATE = {
    "vol_spike": 0.05,
    "cooldown": 60.0,
    "tripped": False,
    "reason": "",
    "last_trip": 0.0,
    "trips": 0,
    "current": 0.0,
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


def _fv(sym, raw, ts, factor="volatility", price=100.0):
    """factor.value 自然形状（探针 1 实测样例镜像）。"""
    return {
        "id": sym,
        "factor": factor,
        "value": raw,
        "raw": raw,
        "price": price,
        "mean": 0.0,
        "std": raw,
        "ts": ts,
    }


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _factor_records(graph):
    return [
        record
        for record in graph.trace_events(kind="factor.value")
        if record["status"] == "processed"
    ]


def _circuit_second(records, params):
    """第二源：逐位镜像 CircuitBreakerBody._run 的触发与冷却算术。

    返回 (state, payloads)——state 为终态镜像字典。
    """
    vol_spike = float(params["vol_spike"])
    cooldown = float(params["cooldown"])
    state = dict(INITIAL_STATE)
    state["vol_spike"] = vol_spike
    state["cooldown"] = cooldown
    payloads = []
    for record in records:
        payload = record["envelope"]["payload"]
        if str(payload.get("factor") or "") != "volatility":
            continue
        symbol = str(payload.get("id") or record["subject"])
        try:
            current = float(payload.get("raw", 0.0) or 0.0)
        except (TypeError, ValueError):
            continue
        if current < 0.0:
            continue
        ts = float(record["envelope"]["ts"])
        tripped = bool(state["tripped"])
        if tripped and cooldown > 0.0 and ts - float(state["last_trip"]) >= cooldown:
            tripped = False
            state["reason"] = ""
        reason = str(state["reason"] or "")
        if current > vol_spike and not tripped:
            tripped = True
            reason = "vol_spike"
            state["trips"] = int(state["trips"]) + 1
            state["last_trip"] = _r(ts)
        state["tripped"] = tripped
        state["reason"] = reason if tripped else ""
        state["current"] = _r(current, 8)
        state["events"] = int(state["events"]) + 1
        payloads.append(
            {
                "id": symbol,
                "tripped": tripped,
                "reason": reason if tripped else "",
                "current": _r(current, 8),
                "vol_spike": _r(vol_spike, 8),
                "cooldown": _r(cooldown),
                "trips": int(state["trips"]),
                "as_of": _r(ts),
            }
        )
    # passed＝批计数：引擎 _deliver 按（帧×流）逐体调用 _run，每调用
    # 一次 passed+1（business.py L5192 批后单增）；由记录
    # (iteration, stream) 对去重推导（含被 factor/raw 过滤的记录）。
    state["passed"] = len(
        {(record["iteration"], record["stream"]) for record in records}
    )
    return state, payloads


def test_dsl_instance_and_wiring(full_graph):
    """【circuit_breaker｜用例｜合｜R-F04-170】DSL 实例、初态与装配。"""
    node = _node()
    assert node["type"] == NODE_TYPE
    assert node["label"] == "熔断暂停"
    assert node["role"] == "operator"
    assert node["subscribe"] == ["factor.value"]
    assert node["produce"] == ["risk.circuit_breaker"]
    assert node["params"] == {"vol_spike": 0.05, "cooldown": 60.0}

    body = full_graph.body(BODY_ID)
    assert isinstance(body, CircuitBreakerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["factor.value"]
    assert body.produce == ["risk.circuit_breaker"]
    assert body.state == dict(INITIAL_STATE)

    # 装配：因子流 7 消费者全集；熔断流悬垂
    assert set(full_graph.engine.subscription_table["factor.value"]) == (
        FACTOR_VALUE_CONSUMERS
    )
    assert full_graph.engine.subscription_table["risk.circuit_breaker"] == []
    assert _stream_decl("risk.circuit_breaker") == {
        "name": "risk.circuit_breaker",
        "schema": ["risk.circuit_breaker"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_silence_first_frames(full_graph):
    """【circuit_breaker｜用例｜正｜R-F04-170】前 5 帧静默：初态不动。"""
    full_graph.run(5)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE)
    assert full_graph.payloads("risk.circuit_breaker") == []
    assert full_graph.pushed("risk.circuit_breaker") == 0


def test_injection_batch_first_spikes_trips(full_graph):
    """【circuit_breaker｜用例｜合｜R-F04-170】批量 4 例全超阈：首个触发
    trips=1，后续复述 tripped（二次源逐位复算）。"""
    raws = [0.3, 0.075, 0.15, 3.0]
    for raw in raws:
        full_graph.submit(
            "factor.value", "Evt", "factor.value", "000001.SZ",
            _fv("000001.SZ", raw, 1.2), ts=1.2,
        )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["tripped"] is True
    assert state["reason"] == "vol_spike"
    assert state["last_trip"] == 1.2
    assert state["trips"] == 1
    assert state["current"] == 3.0
    assert state["events"] == 4
    assert state["passed"] == 1
    payloads = full_graph.payloads("risk.circuit_breaker")
    expected = [
        {"id": "000001.SZ", "tripped": True, "reason": "vol_spike",
         "current": raw, "vol_spike": 0.05, "cooldown": 60.0,
         "trips": 1, "as_of": 1.2}
        for raw in raws
    ]
    assert payloads == expected
    # 第二源：批量处理序内逐位复算
    records = _factor_records(full_graph)
    assert len(records) == 4
    state2, expected2 = _circuit_second(records, _node()["params"])
    assert state2 == state
    assert expected2 == payloads


def test_injection_zero_raw_emits_without_trip(full_graph):
    """【circuit_breaker｜用例｜正｜R-F04-170】raw=0：计事件出载荷、
    不触发（0<0.05）。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.0, 1.2), ts=1.2,
    )
    full_graph.run(1)
    state = full_graph.body(BODY_ID).state
    assert state["tripped"] is False
    assert state["reason"] == ""
    assert state["trips"] == 0
    assert state["current"] == 0.0
    assert state["events"] == 1
    assert full_graph.payloads("risk.circuit_breaker") == [
        {"id": "000001.SZ", "tripped": False, "reason": "", "current": 0.0,
         "vol_spike": 0.05, "cooldown": 60.0, "trips": 0, "as_of": 1.2}
    ]


def test_injection_negative_raw_skipped(full_graph):
    """【circuit_breaker｜用例｜反｜R-F04-170】raw<0：跳过不计事件；批
    计数 passed 仍+1（计 _run 调用非事件，business.py L5192）。"""
    full_graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", -0.5, 1.2), ts=1.2,
    )
    full_graph.run(1)
    assert full_graph.body(BODY_ID).state == dict(INITIAL_STATE, passed=1)
    assert full_graph.payloads("risk.circuit_breaker") == []


def test_injection_cooldown_reset_and_retrip(make_graph):
    """【circuit_breaker｜用例｜合｜R-F04-170】cooldown=2.4 变体：ts 10
    触发 → 12.4 边界复位（>=含界）不触发 → 13 复熔 trips=2 → 15.5 同帧
    复位复熔 trips=3（二次源逐位复算）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cooldown": 2.4}))
    cases = [
        # (raw, ts, tripped, trips, last_trip, reason)
        (0.06, 10.0, True, 1, 10.0, "vol_spike"),
        (0.01, 12.4, False, 1, 10.0, ""),
        (0.07, 13.0, True, 2, 13.0, "vol_spike"),
        (0.06, 15.5, True, 3, 15.5, "vol_spike"),
    ]
    expected_payloads = []
    for raw, ts, tripped, trips, last_trip, reason in cases:
        graph.submit(
            "factor.value", "Evt", "factor.value", "000001.SZ",
            _fv("000001.SZ", raw, ts), ts=ts,
        )
        graph.run(1)
        state = graph.body(BODY_ID).state
        assert state["tripped"] is tripped
        assert state["reason"] == reason
        assert state["trips"] == trips
        assert state["last_trip"] == last_trip
        expected_payloads.append(
            {"id": "000001.SZ", "tripped": tripped, "reason": reason,
             "current": raw, "vol_spike": 0.05, "cooldown": 2.4,
             "trips": trips, "as_of": ts}
        )
    state = graph.body(BODY_ID).state
    assert state["events"] == 4
    assert state["passed"] == 4
    assert graph.payloads("risk.circuit_breaker") == expected_payloads
    # 第二源：冷却/复熔/同帧再触发逐位复算
    records = _factor_records(graph)
    assert len(records) == 4
    state2, expected2 = _circuit_second(records, {"vol_spike": 0.05, "cooldown": 2.4})
    assert state2 == state
    assert expected2 == expected_payloads


def test_injection_zero_cooldown_never_resets(make_graph):
    """【circuit_breaker｜用例｜反｜R-F04-170】cooldown=0：永不自动复位
    （复位条件需 cooldown>0）。"""
    graph = make_graph(dsl=dsl_variant(BODY_ID, params={"cooldown": 0.0}))
    graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.06, 10.0), ts=10.0,
    )
    graph.run(1)
    assert graph.body(BODY_ID).state["tripped"] is True
    graph.submit(
        "factor.value", "Evt", "factor.value", "000001.SZ",
        _fv("000001.SZ", 0.01, 100.0), ts=100.0,
    )
    graph.run(1)
    state = graph.body(BODY_ID).state
    assert state["tripped"] is True
    assert state["reason"] == "vol_spike"
    assert state["trips"] == 1
    assert state["current"] == 0.01
    assert state["events"] == 2
    # 第二源：cooldown=0 分支镜像
    records = _factor_records(graph)
    state2, expected2 = _circuit_second(records, {"vol_spike": 0.05, "cooldown": 0.0})
    assert state2 == state
    assert len(expected2) == 2
    assert expected2[1]["tripped"] is True


def test_natural_flow_40f_second_source(full_graph):
    """【circuit_breaker｜用例｜合｜R-F05-256】40 帧自然流全量第二源：
    单次触发（last_trip 15.6、trips 1）后 tripped 持久、引擎持续迭代
    事件不断流（events 48、passed 12、current 2.09270222）。"""
    full_graph.run(40)
    state = full_graph.body(BODY_ID).state
    assert state["tripped"] is True
    assert state["reason"] == "vol_spike"
    assert state["last_trip"] == 15.6
    assert state["trips"] == 1
    assert state["current"] == 2.09270222
    assert state["events"] == 48
    assert state["passed"] == 12
    # 熔断后事件流不断：首例载荷已 tripped，末例仍 tripped
    payloads = full_graph.payloads("risk.circuit_breaker")
    assert len(payloads) == 48
    assert payloads[0]["tripped"] is True
    assert payloads[0]["reason"] == "vol_spike"
    assert payloads[-1]["tripped"] is True
    assert payloads[-1]["current"] == 2.09270222
    # 第二源：因子流 96 例自然记录（48 波动＋48 非波动因子源）全量
    # 复算——镜像仅认 factor=="volatility"（48 例）；passed 由记录
    # (iteration, stream) 对去重推导＝12 投递批
    records = _factor_records(full_graph)
    assert len(records) == 96
    assert sum(
        1
        for record in records
        if str(record["envelope"]["payload"].get("factor") or "")
        == "volatility"
    ) == 48
    state2, expected2 = _circuit_second(records, _node()["params"])
    assert state2 == state
    assert expected2 == payloads


def test_validation_direct_body():
    """【circuit_breaker｜用例｜反｜R-F04-170】直构参数校验（ValueError）。"""
    with pytest.raises(ValueError, match="波动阈值必须为正: 0"):
        CircuitBreakerBody(vol_spike=0)
    with pytest.raises(ValueError, match="波动阈值必须为正: -1"):
        CircuitBreakerBody(vol_spike=-1)
    with pytest.raises(ValueError, match="波动阈值必须为正: nan"):
        CircuitBreakerBody(vol_spike=float("nan"))
    with pytest.raises(ValueError, match="冷却时长必须非负: -1"):
        CircuitBreakerBody(cooldown=-1)
    # 合法界：cooldown=0（永不自动复位）与极小正阈值
    ok = CircuitBreakerBody(cooldown=0.0, vol_spike=1e-9)
    assert (ok.cooldown, ok.vol_spike) == (0.0, 1e-9)


def test_validation_factory(make_graph):
    """【circuit_breaker｜用例｜反｜R-F04-170】DSL 工厂校验（ConfigError，
    消息与探针 2 S12 矩阵逐字一致）。"""
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"vol_spike": "x"}))
    assert str(excinfo.value) == "波动阈值必须是数值: risk.circuit_breaker（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"vol_spike": -1}))
    assert str(excinfo.value) == (
        "熔断暂停 risk.circuit_breaker 配置非法: 波动阈值必须为正: -1.0"
    )
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"cooldown": "x"}))
    assert str(excinfo.value) == "冷却时长必须是数值: risk.circuit_breaker（'x'）"
    with pytest.raises(ConfigError) as excinfo:
        make_graph(dsl=dsl_variant(BODY_ID, params={"cooldown": -1}))
    assert str(excinfo.value) == (
        "熔断暂停 risk.circuit_breaker 配置非法: 冷却时长必须非负: -1.0"
    )


def test_determinism_replay(full_graph, make_graph):
    """【circuit_breaker｜用例｜合｜R-F04-170】确定性复跑等价（40 帧）。"""
    full_graph.run(40)
    assert full_graph.digest() == replay_digest(make_graph, BUSINESS_DSL, 40)
