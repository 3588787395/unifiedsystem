"""rvpk p9: headless run of the same loop as `cli.py run` for ~6s real time.

Publishes ConfigChange → ticks → RuntimeSample + BodyObservation (with cli._anomaly_of).
Then dumps the canvas primitives that carry runtime data / anomalies, to show runtime
anomalies and counts reach the same RenderFrame source as the gate panel.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

from v2.cli import _load, _anomaly_of  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402

cfg = _load()
runtime = spawn(clock=time.time)
engine = runtime["engine"]
meta = runtime["meta"]

for stage in ("stage1", "stage0"):
    evidence_path = ROOT / "v2" / "evidence" / stage / "evidence.json"
    if evidence_path.exists():
        report = json.loads(evidence_path.read_text(encoding="utf-8"))
        meta.state["证据"] = {bid: item for bid, item in report.get("bodies", {}).items()}
        print("evidence loaded from", stage)
        break


def _state_of(instance):
    try:
        return getattr(instance, "state", {}) or {}
    except NameError:
        return {}


engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", cfg, time.time()))
tick = 0
watch: dict = {}
t0 = time.time()
anomaly_hits = 0
while time.time() - t0 < 6.0:
    engine.tick()
    engine.deliver()
    tick += 1
    if tick % 10 == 0:
        now = engine.clock()
        sample = {"counters": engine.counters, "timer": engine.timer.stats(), "graph_version": engine.graph_version}
        engine.publish("engine.runtime", engine._envelope("State", "RuntimeSample", "engine", sample, now))
        for bid, instance in engine.bodies.items():
            state = _state_of(instance)
            recent = [str(k) for k in list(state)[:3]] if isinstance(state, dict) else []
            anom = _anomaly_of(bid, instance, engine, now, watch.setdefault(bid, {}))
            if anom:
                anomaly_hits += 1
            engine.publish(
                "engine.runtime",
                engine._envelope(
                    "State",
                    "BodyObservation",
                    "engine",
                    {
                        "body_id": bid,
                        "snapshot": json.dumps(state, ensure_ascii=False, sort_keys=True)[:180] if state else None,
                        "events": recent,
                        "anomaly": anom,
                    },
                    now,
                ),
            )
    time.sleep(0.02)

print(f"run: ticks={tick} elapsed={time.time() - t0:.2f}s anomally_samples={anomaly_hits}")
print("engine.counters:", json.dumps(engine.counters, ensure_ascii=False, sort_keys=True))
print("timer.running:", [list(x) for x in engine.timer.stats().get("running", [])][:20])

prims = meta.canvas.primitives
print("canvas prims =", len(prims))
pref: dict = {}
for pid in prims:
    p = pid.split(".")[0]
    pref[p] = pref.get(p, 0) + 1
print("prefixes =", dict(sorted(pref.items())))

print()
print("== prims with anomally in id ==")
for pid in sorted(prims):
    if "anomal" in pid.lower() or "anomally" in pid.lower() or pid.startswith("broken") or "断流" in (prims[pid].get("text") or ""):
        prim = prims[pid]
        print(f"[{pid}] text={prim.get('text', '')!r} shape={prim.get('shape')} color={prim.get('color')}")

print()
print("== prims whose text mentions 错误/警告/✖/⚠/异常 ==")
for pid in sorted(prims):
    txt = prims[pid].get("text") or ""
    if any(k in txt for k in ("错误", "警告", "✖", "⚠")):
        print(f"[{pid}] {txt[:200]!r}")

print()
print("== card counts / states (sample 5 bodies) ==")
for bid in ("calc.ma20", "src.bars", "dashboard_view", "signal_pool", "term.display"):
    for suffix in (".counts", ".warn", ".six.state"):
        pid = f"card.{bid}{suffix}"
        if pid in prims:
            print(f"[{pid}] {prims[pid].get('text', '')!r}")
print("P9-DONE")
