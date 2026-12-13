"""引擎验证：5 件事的硬契约（投递/背压/字节快照/图版本/唯一定时器）。"""
from __future__ import annotations

import pytest

from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import INF, TimerHeap


def _engine(clock=lambda: 0.0):
    bus = Bus()
    bus.declare({"name": "a", "schema": "X", "payloadSemantics": "snapshot"})
    bus.declare({"name": "b", "schema": "Y", "payloadSemantics": "snapshot"})
    bus.declare({"name": "engine.to_bus", "schema": "E", "payloadSemantics": "command"})
    return Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=clock)


class Recorder:
    def __init__(self, bid, seen, produce=None):
        self.id = bid
        self.version = "1.0.0"
        self.state = {"n": 0}
        self.seen = seen
        self.produce = produce
        self.fn = self._fn

    def _fn(self, _body, event, _engine):
        self.seen.append(event["kind"])
        self.state["n"] += 1
        out = [{"stream": self.produce, "kind": "Out", "payload": {}}] if self.produce else []
        return self.state, out


def test_delivery_follows_subscription_table():
    engine = _engine()
    rec = Recorder("r", [])
    engine.add_body(rec)
    engine.bus.subscribe("r", "a")
    engine.publish("a", engine._envelope("Event", "E1", "x", {}, 0.0))
    engine.deliver()
    assert rec.seen == ["E1"]
    assert engine.counters["r"] == {"in": 1, "out": 0}


def test_fanout_and_chain():
    engine = _engine()
    first = Recorder("first", [], produce="b")
    second = Recorder("second", [])
    third = Recorder("third", [])
    for body in (first, second, third):
        engine.add_body(body)
    engine.bus.subscribe("first", "a")
    engine.bus.subscribe("second", "b")
    engine.bus.subscribe("third", "b")
    engine.publish("a", engine._envelope("Event", "Seed", "x", {}, 0.0))
    engine.deliver()
    engine.deliver()
    assert first.seen == ["Seed"]
    assert second.seen == ["Out"] and third.seen == ["Out"]


def test_backpressure_signal_is_transmitted_not_judged():
    bus = Bus()
    bus.declare({"name": "tiny", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "block"})
    assert bus.publish("tiny", {}) == "ok"
    assert bus.publish("tiny", {}) == "block"


def test_backpressure_drop_policy():
    bus = Bus()
    bus.declare({"name": "tiny", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "drop"})
    bus.publish("tiny", {})
    assert bus.publish("tiny", {}) == "drop"
    assert bus.streams["tiny"].dropped == 1


def test_snapshot_is_byte_level_and_hash_checked():
    store = SnapshotStore()
    store.put("b", b'{"x":1}', "1.0.0")
    assert store.get("b") == b'{"x":1}'
    assert store.meta("b")["hash"]


def test_snapshot_tamper_is_rejected():
    store = SnapshotStore()
    store.put("b", b'{"x":1}', "1.0.0")
    store._slots["b"]["bytes"] = b'{"x":2}'
    with pytest.raises(ValueError):
        store.get("b")


def test_timer_renew_before_publish():
    timer = TimerHeap()
    timer.register("body", "tick", 5.0, INF, now=0.0)
    payload = timer.step(now=5.0)
    assert payload is not None
    # 先续订：堆里必须已经有下一次（10.0），然后才发布
    assert timer.size() == 1 and timer.renewals == 1
    assert timer.earliest() == 10.0
    assert timer.sequence == [("body", "tick", 5.0)]


def test_timer_rejects_illegal_registration():
    timer = TimerHeap()
    assert not timer.register("b", "t", 0, INF, now=0.0)
    assert not timer.register("b", "t", 1, 5.0, now=10.0)
    assert timer.rejected


def test_timer_heap_is_not_snapshotted():
    with pytest.raises(RuntimeError):
        TimerHeap().snapshot_state()


def test_timer_sequence_deterministic_across_runs():
    def run():
        timer = TimerHeap()
        timer.register("a", "tick", 2.0, INF, now=0.0)
        timer.register("b", "tick", 3.0, 9.0, now=0.0)
        for now in range(1, 13):
            timer.step(float(now))
        return timer.sequence

    assert run() == run()


def test_graph_version_switch_is_single_change_point():
    engine = _engine()
    assert engine.graph_version == 1
    engine.switch_graph_version("config change")
    assert engine.graph_version == 2
    assert engine.trace[-1]["kind"] == "graph_version"


def test_engine_has_no_kind_branching():
    import inspect

    from v2.engine import engine as engine_module

    source = inspect.getsource(engine_module)
    assert "kind ==" not in source and 'kind=="' not in source
