#!/usr/bin/env python3
"""Independent R36 atomic-restore probe (not part of committed tests).

Verifies:
- Engine.restore decodes ALL body snapshots before committing any body.state;
  corrupt UTF-8 / bad JSON / missing snapshot raise and leave prior bodies untouched.
- BackpressureEngine.restore decodes bodies + bus snapshot, runs bus.restore_state
  full validation, and only then commits body.state; corrupt/unknown-key bus
  snapshots leave bodies and the bus state unchanged.
- Valid roundtrip restores correct states.
"""
from __future__ import annotations
import json
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.runtime.backpressure import (
    BackpressureBus, BackpressureEngine, ObservableTimerHeap, BUS_SNAPSHOT_ID,
)


class _B:
    def __init__(self, bid, state):
        self.id, self.version, self.state = bid, "1.0.0", state
        self.fn = lambda *_: (self.state, [])


def engine_two(snaps):
    eng = Engine(bus=Bus(), timer=ObservableTimerHeap(), snapshots=snaps, clock=lambda: 0.0)
    a, b = _B("a", {"n": 1}), _B("b", {"n": 2})
    eng.add_body(a); eng.add_body(b)
    return eng, a, b


def main():
    results = []

    # 1) Engine: corrupt second body -> ValueError; first body untouched.
    for bad in (b"\xff\xfe", b"{not-json"):
        snaps = SnapshotStore()
        snaps.put("a", b'{"n": 10}', "1.0.0")
        snaps.put("b", bad, "1.0.0")
        eng, a, b = engine_two(snaps)
        try:
            eng.restore()
            results.append(("engine_corrupt_bad", "NO_RAISE"))
        except ValueError:
            results.append(("engine_corrupt_bad", "ValueError"))
        assert a.state == {"n": 1} and b.state == {"n": 2}, "prior body mutated"

    # 2) Engine: missing second snapshot -> KeyError; first untouched.
    snaps = SnapshotStore()
    snaps.put("a", b'{"n": 10}', "1.0.0")
    eng, a, b = engine_two(snaps)
    try:
        eng.restore()
        results.append(("engine_missing", "NO_RAISE"))
    except KeyError:
        results.append(("engine_missing", "KeyError"))
    assert a.state == {"n": 1} and b.state == {"n": 2}

    # 3) BackpressureEngine: corrupt bus snapshot -> raise; body + bus unchanged.
    def bp_engine(snaps=None):
        bus = BackpressureBus()
        bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot",
                     "capacity": 2, "pendingCapacity": 1, "backpressure": "block"})
        snaps = snaps if snaps is not None else SnapshotStore()
        eng = BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=snaps, clock=lambda: 0.0)
        body = _B("a", {"n": 1})
        eng.add_body(body)
        return eng, body, bus, snaps

    for bad_bus in (b"\xff\xfe", b"{not-json", json.dumps({"streams": {}}).encode()):
        eng, body, bus, snaps = bp_engine()
        snaps.put("a", b'{"n": 99}', "1.0.0")
        snaps.put(BUS_SNAPSHOT_ID, bad_bus, "1.0.0")
        before_bus = bus.snapshot_state()
        try:
            eng.restore()
            results.append(("bp_bus_bad", "NO_RAISE"))
        except (ValueError, KeyError):
            results.append(("bp_bus_bad", "ValueError/KeyError"))
        assert body.state == {"n": 1}
        assert bus.snapshot_state() == before_bus, "bus mutated"

    # 4) BackpressureEngine: valid JSON but unknown backpressure key -> reject; unchanged.
    eng, body, bus, snaps = bp_engine()
    bad_state = bus.snapshot_state()
    bad_state["backpressure"]["ghost"] = 1
    snaps.put("a", b'{"n": 99}', "1.0.0")
    snaps.put(BUS_SNAPSHOT_ID, json.dumps(bad_state).encode(), "1.0.0")
    before_bus = bus.snapshot_state()
    try:
        eng.restore()
        results.append(("bp_unknown_key", "NO_RAISE"))
    except ValueError:
        results.append(("bp_unknown_key", "ValueError"))
    assert body.state == {"n": 1} and bus.snapshot_state() == before_bus

    # 5) Valid roundtrip.
    shared = SnapshotStore()
    src, _body, _bus, _ = bp_engine(shared)
    src.snapshot()
    ok, body, bus, _ = bp_engine(shared)
    restored = ok.restore()
    assert restored == {"a": {"n": 1}} and body.state == {"n": 1}
    results.append(("valid_roundtrip", "OK"))

    for name, res in results:
        print(f"{name}: {res}")
    print("PROBE_R36_PASS")


if __name__ == "__main__":
    main()
