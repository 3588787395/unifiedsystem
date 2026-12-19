"""rvpk p8: exact text of gate / switch / anomaly primitives from the meta RenderFrame.

Read-only, same MetaBody path the live terminal uses (via engine → meta).
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.meta.meta_body import MetaBody  # noqa: E402

cfg = load_config(ROOT / "v2" / "config")
dec = declared_streams(cfg)
meta = MetaBody(resolver=None, declared_streams=dec)
meta.projection = cfg


def frame_of(event):
    _, out = meta.fn(None, event, None)
    return next(e for e in out if e["kind"] == "RenderFrame")["payload"]


f1 = frame_of({"kind": "ConfigChange", "payload": cfg})
ops = f1["ops"]
print("frame ops =", len(ops))
gate_ops = [o for o in ops if o["primitive"]["id"].startswith("gate.")]
print("gate ops =", len(gate_ops))

ids = sorted(p for p in meta.canvas.primitives)
pref: dict[str, int] = {}
for pid in ids:
    p = pid.split(".")[0]
    pref[p] = pref.get(p, 0) + 1
print("primitive prefixes =", dict(sorted(pref.items())))

print()
print("== gate rows ==")
for pid in sorted(p for p in ids if p.startswith("gate.row.")):
    prim = meta.canvas.primitives[pid]
    print(f"[{pid}] {prim.get('text', '')}")

print()
print("== gate other (non-row) ids ==")
for pid in sorted(p for p in ids if p.startswith("gate.") and not p.startswith("gate.row.")):
    prim = meta.canvas.primitives[pid]
    print(f"[{pid}] text={prim.get('text', '')!r} layer={prim.get('layer')} shape={prim.get('shape')}")

print()
print("== sample card / switch / anomaly primitives ==")
imported = []
for pid in sorted(ids):
    prim = meta.canvas.primitives[pid]
    txt = prim.get("text") or ""
    if pid.startswith("card.calc.ma20"):
        print(f"[{pid}] {txt[:200]!r}")
    if "M1" in txt or "开关" in txt or "sw" in pid.lower():
        if len(imported) < 40:
            imported.append((pid, txt[:160]))
for pid, txt in imported:
    print(f"[sw?] {pid} {txt!r}")
print("sw-like prims =", len(imported))

print()
print("== anomaly / broken / link prims ==")
for pid in sorted(ids):
    if pid.startswith("anomaly") or (pid.startswith("card.") and ".anomaly.box" in pid) or pid.startswith("broken.") or pid.startswith("link."):
        prim = meta.canvas.primitives[pid]
        print(f"[{pid}] text={prim.get('text', '')!r} layer={prim.get('layer')} shape={prim.get('shape')}")

print()
print("== approval words in any prim text ==")
for kw in ("审批", "批准", "approv", "appro", "pending", "待签"):
    hits = [pid for pid in ids if kw in (meta.canvas.primitives[pid].get("text") or "")]
    print(f"{kw!r}: {len(hits)} {hits[:5]}")
print("P8-DONE")
