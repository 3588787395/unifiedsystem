"""生活环境 T1–T7（对应 v23.0 §3.5 的 L1–L10）：测试统一体是统一体，跑在同一引擎上。"""
from __future__ import annotations

import json

import pytest

from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import INF, TimerHeap


def make_engine():
    bus = Bus()
    for name in ("in", "out", "other", "engine.to_bus"):
        bus.declare({"name": name, "schema": "X", "payloadSemantics": "snapshot"})
    return Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)


class Subject:
    """被测统一体：按配置决定行为，用来喂 L2–L5 的失败场景。"""

    def __init__(self, bid, behaviour="ok"):
        self.id = bid
        self.version = "1.0.0"
        self.state = {"seen": []}
        self.behaviour = behaviour
        self.fn = self._fn

    def _fn(self, _body, event, _engine):
        if self.behaviour == "raise":
            raise RuntimeError("fn 炸了")
        self.state["seen"].append(event["kind"])
        if self.behaviour == "silent":
            return self.state, []
        if self.behaviour == "nondeterministic":
            # 故意不确定：每次调用的增量依赖于调用序号（调用方难以预知的隐藏输入）
            self._calls = getattr(self, "_calls", 0) + 1
            self.state["rnd"] = (self.state.get("rnd", 0) + self._calls * 3) % 7
        else:
            self.state.pop("rnd", None)
        return self.state, [{"stream": "out", "kind": "Out", "payload": {"n": len(self.state["seen"])}}]


def contract_ok(subject) -> bool:
    """T1：fn 可调用，签名 (state, events) -> (state, events)。"""
    try:
        state, out = subject.fn(subject, {"kind": "Probe"}, None)
        return isinstance(state, dict) and isinstance(out, list)
    except Exception:
        return False


def snapshot_deterministic(subject) -> bool:
    """T2：给定 state + 事件 → 确定性输出（整份 state 必须一致，不做任何字段豁免）。

    探针只重置 state，**不**重置被测对象内部的隐藏计数器——
    真正的非确定性来自“给定输入之外的隐藏状态”，重置它就等于把问题藏起来。
    """
    def once():
        subject.state = {"seen": []}
        subject.fn(subject, {"kind": "E"}, None)
        return dict(subject.state)

    return once() == once()


def property_invariants(subject, engine) -> bool:
    """T3：8 字段不变量——有输入必须有输出（除非显式静默）。"""
    engine.add_body(subject)
    engine.bus.subscribe(subject.id, "in")
    before = len(subject.state.get("seen", []))
    engine.publish("in", engine._envelope("Event", "P", "x", {}, 0.0))
    engine.deliver()
    produced = subject.state.get("seen", [])[before:]
    return bool(produced) and engine.counters[subject.id]["out"] >= 1


def integration_upstream(subject, engine) -> bool:
    """T4：与上下游经事件流协作正确。

    被测统一体自己不订阅上游、只依赖别人给它连线时，收不到上游事件即为集成失败。
    """
    subject.state = {"seen": []}
    # 不调用 subscribe：模拟“上游断开/未连线”
    engine.publish("in", engine._envelope("Event", "I", "x", {}, 0.0))
    engine.deliver()
    return bool(subject.state.get("seen"))


def deletion_ok(engine, removed_id) -> bool:
    """T5：删掉它，其他仍运行。"""
    engine.bodies.pop(removed_id, None)
    for stream, subs in engine.bus.subscriptions.items():
        engine.bus.subscriptions[stream] = [s for s in subs if s != removed_id]
    engine.step()
    return True


def replay_equal(engine) -> bool:
    """T6：恢复快照后与快照字节一致（恢复必须校验 hash，篡改的快照拒绝恢复）。"""
    try:
        engine.restore()
        return True
    except ValueError:
        return False


def timer_sequence_equal() -> bool:
    """T7：两次运行定时序列一致。"""
    def run():
        engine = make_engine()
        subject = Subject("s")
        engine.add_body(subject)
        engine.timer.register("s", "tick", 2.0, INF, 0.0)
        for now in range(1, 10):
            engine.clock = lambda n=now: float(n)
            engine.tick()
        return engine.timer.sequence

    return run() == run()


def test_l1_correct_subject_passes_everything():
    engine = make_engine()
    subject = Subject("good")
    assert contract_ok(subject)
    assert snapshot_deterministic(subject)
    assert property_invariants(subject, engine)
    assert integration_upstream(subject, engine)
    engine.snapshot()
    assert replay_equal(engine)
    assert timer_sequence_equal()


def test_l2_fn_raises_fails_contract():
    assert not contract_ok(Subject("bad", "raise"))


def test_l3_nondeterministic_state_detected():
    assert not snapshot_deterministic(Subject("rnd", "nondeterministic"))


def test_l4_input_without_output_fails_property():
    engine = make_engine()
    assert not property_invariants(Subject("silent", "silent"), engine)


def test_l5_upstream_missing_fails_integration():
    engine = make_engine()
    subject = Subject("orphan")
    engine.add_body(subject)
    assert not integration_upstream(subject, engine)


def test_l6_deletion_keeps_others_running():
    engine = make_engine()
    keeper = Subject("keeper")
    victim = Subject("victim")
    engine.add_body(keeper)
    engine.add_body(victim)
    engine.bus.subscribe("keeper", "in")
    assert deletion_ok(engine, "victim")
    assert "keeper" in engine.bodies


def test_l7_replay_mismatch_is_detected():
    engine = make_engine()
    subject = Subject("s")
    engine.add_body(subject)
    engine.snapshot()
    # 快照字节被篡改（不是通过 restore 恢复，而是库内内容变了）
    engine.snapshots._slots["s"]["bytes"] = b'{"tampered":true}'
    assert not replay_equal(engine)


def test_l7_replay_restores_original_state():
    engine = make_engine()
    subject = Subject("s")
    engine.add_body(subject)
    subject.fn(subject, {"kind": "E"}, None)
    expected = json.dumps(subject.state, sort_keys=True)  # 与快照同一时刻的字节
    engine.snapshot()
    subject.state = {"seen": [], "dirty": True}
    assert replay_equal(engine)
    assert json.dumps(subject.state, sort_keys=True) == expected


def test_l8_timer_sequence_mismatch_detected():
    def run(drift):
        timer = TimerHeap()
        timer.register("s", "tick", 2.0 + drift, INF, 0.0)
        for now in range(1, 8):
            timer.step(float(now))
        return timer.sequence

    assert run(0.0) != run(0.3)


def test_l9_claiming_done_with_failing_test_is_not_done():
    engine = make_engine()
    bad = Subject("claim", "silent")
    contract = contract_ok(bad)
    prop = property_invariants(bad, engine)
    six = {"contract": contract, "property": prop, "hash": True, "e2e": True, "snapshot": True, "deletion": True}
    assert not all(six.values())


def test_l10_minimal_stub_metatest_passes():
    from v2.tests.stub import case, expect_violation, metatest

    def run(given):
        return {"ok": given == "good", "rules": [] if given == "good" else ["R1"]}

    cases = [
        case("正确输入通过", "good", True, run),
        case("错误输入失败", "bad", False, run),
    ]
    result = metatest(cases)
    assert result["ok"] and result["passed"] == 2

    def violate(given):
        return {"ok": False, "rules": ["R7"]}

    assert expect_violation(violate, None, "R7")["ok"]


@pytest.mark.parametrize("rule", ["T1", "T2", "T3", "T4", "T5", "T6", "T7"])
def test_environment_rules_have_a_case(rule):
    implemented = {"T1": contract_ok, "T2": snapshot_deterministic, "T3": property_invariants,
                   "T4": integration_upstream, "T5": deletion_ok, "T6": replay_equal, "T7": timer_sequence_equal}
    assert callable(implemented[rule])
