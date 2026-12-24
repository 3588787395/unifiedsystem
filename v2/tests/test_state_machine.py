import pytest
from v2.core.state_machine import check_transition

S = {"states": ["draft", "running", "done"], "transitions": [{"from": "draft", "event": "StartEvent", "to": "running"}, {"from": "running", "event": "DoneEvent", "to": "done"}], "monotonic": True}

def test_valid_transition():
    assert check_transition(S, {"phase": "draft"}, "StartEvent", {"phase": "running"})[0]

def test_illegal_transition_rejected():
    ok, why = check_transition(S, {"phase": "draft"}, "DoneEvent", {"phase": "done"})
    assert not ok and "非法转移" in why

def test_unknown_state_rejected():
    ok, why = check_transition(S, {"phase": "draft"}, "StartEvent", {"phase": "bogus"})
    assert not ok and "不在 S" in why

def test_monotonic_regression_rejected():
    ok, why = check_transition(S, {"phase": "done"}, "StartEvent", {"phase": "running"})
    assert not ok and "回退" in why

def test_invariant_rejected():
    sc = {"states": ["a"], "transitions": [["a", "E", "a"]], "invariants": [lambda s: s.get("n", 0) >= 0]}
    ok, why = check_transition(sc, {"phase": "a", "n": 1}, "E", {"phase": "a", "n": -1})
    assert not ok and "invariant" in why

def test_engine_emits_state_reject_event_and_keeps_state():
    from v2.runtime.backpressure import BackpressureBus, BackpressureEngine, ObservableTimerHeap
    from v2.engine.snapshot import SnapshotStore
    from types import SimpleNamespace
    bus = BackpressureBus(); bus.declare({"name": "in", "schema": "X", "payloadSemantics": "event", "backpressure": "block", "capacity": 8, "partitionKey": "none"})
    bus.declare({"name": "out", "schema": "Y", "payloadSemantics": "event", "backpressure": "block", "capacity": 8, "partitionKey": "none"})
    eng = BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=lambda: 1.0)
    def fn(body, event, engine):
        return {"phase": "done"}, []
    b = SimpleNamespace(id="b", definition={"state": S, "produce": {"streams": [{"stream": "out"}]}}, state={"phase": "draft"}, fn=fn)
    eng.register(b) if hasattr(eng, "register") else None
    eng.bodies["b"] = b; bus.subscribe("b", "in")
    bus.publish("in", eng._envelope("Event", "DoneEvent", "b", {}, 1.0))
    eng.deliver()
    assert b.state == {"phase": "draft"}
    assert any(x.get("kind") == "StateRejectEvent" for x in eng.trace)
    assert bus.next_batch()  # 拒绝事件经声明流发布
