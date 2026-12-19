"""Read-only: independently re-verify the two facts VERDICT-20 §二 newly reports."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

# ---------- (1) block policy: counters["out"] still increments ----------
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap


class FakeBody:
    """Body whose fn always emits one event on stream 'tiny'."""

    def __init__(self, bid):
        self.id = bid
        self.state = {}

    def fn(self, body, event, engine):
        return self.state, [{"stream": "tiny", "kind": "Tick", "payload": {"i": 1}}]


bus = Bus()
bus.declare({"name": "tiny", "schema": "json", "payloadSemantics": "snapshot",
             "backpressure": "block", "capacity": 1})
bus.declare({"name": "in.stream", "schema": "json", "payloadSemantics": "snapshot",
             "backpressure": "block", "capacity": 100})
bus.declare({"name": "tiny_out", "schema": "json", "payloadSemantics": "snapshot",
             "backpressure": "block", "capacity": 100})

eng = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
body = FakeBody("producer")
eng.add_body(body)
bus.subscribe("producer", "tiny")
bus.subscribe("producer", "in.stream")

signals: list[str] = []
_orig_publish = bus.publish


def _recording_publish(stream_name, event):
    sig = _orig_publish(stream_name, event)
    signals.append(sig)
    return sig


bus.publish = _recording_publish  # type: ignore[method-assign]

for i in range(5):
    eng.publish("in.stream", {"seq": i, "kind": "Tick", "payload": {}})

routed = eng.deliver()

print("== (1) block policy, out-stream capacity=1, 5 in-events ==")
print("publish signals (all streams, in order):", signals)
print("in.stream backpressure hits:", bus.backpressure.get("in.stream"))
print("counters:", eng.counters)
print("routed:", routed)
out_count = eng.counters["producer"]["out"]
queued = bus.stats()["tiny"]["queued"]
dropped = bus.stats()["tiny"]["dropped"]
print(f"out_count={out_count} queued={queued} dropped={dropped}  delta(out - (queued+dropped))={out_count - (queued + dropped)}")

# ---------- (2) comments claiming S9 done ----------
print()
print("== (2) comment lines claiming S9 / backpressure-upstream ==")
checks = [
    ("v2/resources/operators.py", 675, "拥塞时只反压"),
    ("v2/resources/operators.py", 692, "反压上游（S9）"),
    ("v2/resources/operators.py", 859, "backpressure: block`（S9）"),
    ("v2/config/bodies/delay_feedback/body.yaml", 35, "反压上游（S9）"),
    ("v2/config/bodies/dashboard_view/body.yaml", 104, "等价地不丢件"),
]
for rel, line, sub in checks:
    p = ROOT / rel
    lines = p.read_text(encoding="utf-8").splitlines()
    actual = lines[line - 1] if line - 1 < len(lines) else ""
    print(f"{'OK ' if sub in actual else 'BAD'} {rel}:{line}  contains {sub!r}")
    print("      ", actual.strip()[:150])

# ---------- (3) trace readers / _pending readers ----------
print()
print("== (3) trace & _pending access (non-test, non-evidence) ==")
import subprocess  # noqa: E402


def grep(pat, include="*.py"):
    r = subprocess.run(
        ["git", "grep", "-n", "-E", pat, "--", "v2", ":!v2/tests", ":!v2/evidence"],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [l for l in (r.stdout or "").splitlines() if l]


print("trace hits:")
for l in grep(r"\bself\.trace\b|\btrace\.append|\btrace\["):
    print("   ", l)
print("_pending hits:")
for l in grep(r"_pending"):
    print("   ", l)
print("trace read patterns (trace used outside append):")
for l in grep(r"\.trace\b"):
    print("   ", l)
