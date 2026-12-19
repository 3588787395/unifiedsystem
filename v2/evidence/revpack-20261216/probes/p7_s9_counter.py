"""rvpk p7: S9 counter-example — fresh read-only measurement of the unpatched engine.

Shows: (1) Bus.subscribe rejects a backpressure arg (signature has 3 params incl self);
(2) block policy silently discards events without counting dropped;
(3) Engine delivr counts out=attempts even when publish returned block;
(4) Engine never calls bus.snapshot_state/restore_state (grep-able in engine.py);
(5) production config: backpressure not reached (0/18 streams) in a short run.
"""
from __future__ import annotations

import inspect
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from v2.engine.bus import Bus  # noqa: E402
from v2.engine.engine import Engine  # noqa: E402
from v2.engine.snapshot import SnapshotStore  # noqa: E402
from v2.engine.timer import TimerHeap  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402


def get(obj, pre: str):
    names = [n for n in dir(obj) if n.startswith(pre)]
    if not names:
        raise ValueError(f"no attr starting with {pre!r} on {type(obj).__name__}: {dir(obj)}")
    return getattr(obj, names[0])


class Prod:
    def __init__(self, bid: str, out_stream: str):
        self.id = bid
        self.version = "1.0.0"
        self.state = {"n": 0}
        self.out_stream = out_stream
        self.fn = self.fn_impl

    def fn_impl(self, body, event, engine):
        self.state["n"] += 1
        return self.state, [{"stream": self.out_stream, "kind": "Out", "payload": {}}]


def main() -> int:
    print("== (1) Bus.subscribe interface ==")
    print("Bus.subscribe params =", list(inspect.signature(Bus.subscribe).parameters))
    b = Bus()
    get(b, "dec")({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "block"})
    get(b, "sub")("bodyA", "s")
    print("2-arg subscribe ok; subscribers =", b.subscribers("s"))
    try:
        get(b, "sub")("bodyB", "s", "drop")
        print("3-arg subscribe: ACCEPTED (unexpected)")
    except Exception as exc:
        print(f"3-arg subscribe raises {type(exc).__name__}: {exc}")

    print()
    print("== (2) block policy: silent dis-card ==")
    bus = Bus()
    get(bus, "dec")({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "block"})
    sigs = [bus.publish("s", {"seq": i}) for i in range(3)]
    st = bus.streams["s"]
    print(f"pushed=3 signals={sigs}")
    print(f"stream.sent={st.sent} stream.dropped={st.dropped} buffer={len(st.buffer)} backpressure_hits={st.backpressure_hits}")
    print(f"bus.stats() = {bus.stats()}")
    print(f"bus.backpressure = {bus.backpressure}")
    print(f"inteke = buffered+dropped = {len(st.buffer) + st.dropped} (pushed=3) -> silent loss = {3 - (len(st.buffer) + st.dropped)}")

    print()
    print("== (2b) drop policy for comparison ==")
    busd = Bus()
    get(busd, "dec")({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "drop"})
    sigd = [busd.publish("s", {"seq": i}) for i in range(3)]
    sd = busd.streams["s"]
    print(f"signals={sigd} sent={sd.sent} dropped={sd.dropped} buffer={len(sd.buffer)}")

    print()
    print("== (3) Engine.deliver: counters['out'] increments even when publish is blocked ==")
    bus2 = Bus()
    dec2 = get(bus2, "dec")
    dec2({"name": "in", "schema": "X", "payloadSemantics": "snapshot", "capacity": 100, "backpressure": "block"})
    dec2({"name": "out", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1, "backpressure": "block"})
    eng = Engine(bus=bus2, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    prod = Prod("prod", "out")
    eng.add_body(prod)
    bus2.subscribe("prod", "in")
    for i in range(3):
        eng.publish("in", {"seq": i})
    deliv = get(eng, "del")
    deliv()
    out = bus2.streams["out"]
    print(f"engine.counters['prod'] = {eng.counters.get('prod')}")
    print(f"out stream: sent={out.sent} dropped={out.dropped} buffered={len(out.buffer)} backpressure_hits={out.backpressure_hits}")
    print(f"engine.deliveries count = {len(eng.deliveries)}; trace backpressure entries = {[t for t in eng.trace if t.get('kind') == 'backpressure']}")
    print("-> counters['out'] counts publish attempts (3), not successes (1); publish() return value unused by deliver.")

    print()
    print("== (4) Engine source hook check (text grep) ==")
    src = (ROOT / "v2" / "engine" / "engine.py").read_text(encoding="utf-8")
    for tok in ("snapshot_state", "restore_state", "bus.snapshot", "bus.restore"):
        print(f"engine.py contains {tok!r}: {tok in src}")
    bsrc = (ROOT / "v2" / "engine" / "bus.py").read_text(encoding="utf-8")
    print(f"bus.py docstring '流的业务缓冲不属于快照' present: {'流的业务缓冲不属于快照' in bsrc}")
    print(f"bus.restore_state empty (return None) present: {'def restore_state' in bsrc and 'return None' in bsrc}")

    print()
    print("== (5) production config reachability (8 steps x 4 rounds) ==")
    clock = [0.0]
    t0 = time.time()
    rt = spawn(clock=lambda: clock[0])
    engine = rt["engine"]
    for step in range(8):
        clock[0] = float(step + 1)
        for _ in range(4):
            engine.step()
    hits = {n: s.backpressure_hits for n, s in engine.bus.streams.items() if s.backpressure_hits}
    print(f"streams={len(engine.bus.streams)} streams that ever hit backpressure={len(hits)} total_backpressure={sum(hits.values())} dropped_total={sum(s.dropped for s in engine.bus.streams.values())}")
    print(f"min capacity={min(s.capacity for s in engine.bus.streams.values())}; elapse={time.time() - t0:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
