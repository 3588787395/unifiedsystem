import pytest
from v2.core.state_machine import check_transition

S = {"states": ["draft", "running", "done"], "transitions": [{"from": "draft", "event": "StartEvent", "to": "running"}, {"from": "draft", "event": "DoneEvent", "to": "draft"}, {"from": "running", "event": "StartEvent", "to": "running"}, {"from": "running", "event": "DoneEvent", "to": "done"}, {"from": "done", "event": "StartEvent", "to": "done"}, {"from": "done", "event": "DoneEvent", "to": "done"}], "monotonic": True, "events": ["StartEvent", "DoneEvent"]}

def test_valid_transition():
    assert check_transition(S, {"phase": "draft"}, "StartEvent", {"phase": "running"})[0]

def test_illegal_transition_rejected():
    ok, why = check_transition(S, {"phase": "draft"}, "BogusEvent", {"phase": "done"})
    assert not ok and "非法转移" in why

def test_unknown_state_rejected():
    ok, why = check_transition(S, {"phase": "draft"}, "StartEvent", {"phase": "bogus"})
    assert not ok and "不在 S" in why

def test_monotonic_regression_rejected():
    ok, why = check_transition(S, {"phase": "done"}, "StartEvent", {"phase": "running"})
    assert not ok and ("回退" in why or "终态" in why)

def test_invariant_rejected():
    sc = {"states": ["a"], "transitions": [["a", "E", "a"]], "events": ["E"], "invariants": ["new_state['n'] >= 0"]}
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


def test_assemble_wrapped_schema_and_inplace_mutation_restored():
    from v2.runtime.backpressure import BackpressureBus, BackpressureEngine, ObservableTimerHeap
    from v2.engine.snapshot import SnapshotStore
    from types import SimpleNamespace
    from v2.meta.assemble import assemble
    sc = {"states": ["a", "b"], "transitions": [["a", "E", "b"], ["b", "E", "b"]]}
    class R:
        def resolve(self, ref): return lambda b, e, en: (b.state, [])
    d = assemble({"id": "x.y", "version": "1.0.0", "fn": "f", "ui": {}, "state": {"schema": sc, "version": "1.0.0"}, "produce": [{"stream": "s"}]}, R())
    assert isinstance(d.get("state"), dict) and "schema" in d["state"]
    bus = BackpressureBus(); bus.declare({"name": "in", "schema": "X", "payloadSemantics": "event", "backpressure": "block", "capacity": 8, "partitionKey": "none"})
    bus.declare({"name": "s", "schema": "Y", "payloadSemantics": "event", "backpressure": "block", "capacity": 8, "partitionKey": "none"})
    eng = BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=lambda: 1.0)
    def fn(body, event, engine):
        body.state["phase"] = "bad"; return body.state, []
    b = SimpleNamespace(id="x.y", definition=d, state={"phase": "a"}, fn=fn)
    eng.bodies["x.y"] = b; bus.subscribe("x.y", "in"); bus.publish("in", eng._envelope("Event", "E", "x.y", {}, 1.0))
    eng.deliver()
    assert b.state == {"phase": "a"}
    assert any(x.get("kind") == "StateRejectEvent" for x in eng.trace)


def test_txt99_terminal_reset_entity_uniqueness_total_function_and_string_invariant():
    from v2.core.state_machine import check_transition, validate_lifecycle_schema
    s = {"states": ["pending", "running", "done"], "monotonic": True, "events": ["go", "finish", "reset"],
         "transitions": [{"from": "pending", "event": "go", "to": "running"},
                         {"from": "running", "event": "finish", "to": "done"},
                         {"from": "done", "event": "reset", "to": "pending"},
                         {"from": "pending", "event": "*", "to": "pending"},
                         {"from": "running", "event": "*", "to": "running"},
                         {"from": "done", "event": "*", "to": "done"}],
         "invariants": ["state['ok'] is True"], "entities": ["e1", "e2"]}
    assert validate_lifecycle_schema(s) == (True, "")
    assert check_transition(s, {"phase": "pending", "ok": True}, "go", {"phase": "running", "ok": True})[0]
    assert check_transition(s, {"phase": "running", "ok": True}, "finish", {"phase": "done", "ok": True})[0]
    ok, why = check_transition(s, {"phase": "done"}, "go", {"phase": "running"})
    assert not ok and "终态" in why
    assert check_transition(s, {"phase": "done", "ok": True}, "Reset", {"phase": "pending", "ok": True})[0]
    ok, why = check_transition(s, {"phase": "pending", "ok": True}, "go", {"phase": "running", "ok": True, "entities": [{"id": "x"}, {"id": "x"}]})
    assert not ok and "不唯一" in why
    ok, why = check_transition(s, {"phase": "pending", "ok": True}, "go", {"phase": "running", "ok": False})
    assert not ok and "invariant" in why
    bad = dict(s); bad["transitions"] = [{"from": "pending", "event": "go", "to": "running"}]
    ok, why = validate_lifecycle_schema(bad)
    assert not ok and "未定义" in why


def test_txt99_validate_lifecycle_rejects_duplicate_entity_ids_in_dict_mapping():
    from v2.core.state_machine import validate_lifecycle_schema
    ok, why = validate_lifecycle_schema({"entities": {"a": {"id": "x"}, "b": {"id": "x"}}})
    assert not ok and "重复" in why


def test_txt99_undeclared_events_still_require_total_definition_and_invariants_static_safe():
    from v2.core.state_machine import validate_lifecycle_schema
    assert not validate_lifecycle_schema({"states": ["a", "b"], "transitions": [["a", "E", "b"]]})[0]
    assert not validate_lifecycle_schema({"states": ["a"], "transitions": [["a", "E", "a"]], "invariants": ["state.get('x') > 0"]})[0]
    assert validate_lifecycle_schema({"states": ["a"], "transitions": [["a", "E", "a"]], "invariants": ["new_state['x'] >= 0"]})[0]


def test_txt99_wildcard_only_transition_table_rejected():
    from v2.core.state_machine import validate_lifecycle_schema
    assert validate_lifecycle_schema({"states": ["a", "b"], "transitions": [{"from": "a", "event": "*", "to": "b"}]})[0] is False


def test_txt99_callable_invariant_rejected_by_static_lifecycle_validation():
    from v2.core.state_machine import validate_lifecycle_schema
    assert validate_lifecycle_schema({"states": ["a"], "transitions": [["a", "E", "a"]], "invariants": [lambda s: True]})[0] is False
