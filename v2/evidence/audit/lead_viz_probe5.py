"""lead 独立探针 5：同步可视化的准确口径（增量帧 diff，面板持续可见 + 变更即更新）。"""
from __future__ import annotations

from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody

ROOT = Path(__file__).resolve().parents[2]
cfg = load_config(ROOT / "config")
dec = declared_streams(cfg)
meta = MetaBody(resolver=None, declared_streams=dec)
meta.projection = cfg


def frame_of(event):
    _, out = meta.fn(None, event, None)
    return next(e for e in out if e["kind"] == "RenderFrame")["payload"]


def gate_ops(frame, op_type=None):
    return [o for o in frame["ops"] if o["primitive"]["id"].startswith("gate.") and (op_type is None or o["op"] == op_type)]


# 1) 首帧：闸门图元全部 add
f1 = frame_of({"kind": "ConfigChange", "payload": cfg})
print(f"[1 首帧] gate ops={len(gate_ops(f1))} add={len(gate_ops(f1,'add'))} remove={len(gate_ops(f1,'remove'))}")

# 2) EvidenceUpdate：无 gate 变更 op，但画布上 gate 图元仍在（持久可见）
f2 = frame_of({"kind": "EvidenceUpdate", "payload": {"bodies": {"x": {"six": {"C1": True}}}}})
canvas_gate = [pid for pid in meta.canvas.primitives if pid.startswith("gate.")]
print(f"[2 证据帧] gate 变更 op={len(gate_ops(f2))}；画布上仍存 gate 图元={len(canvas_gate)}")

# 3) RuntimeSample：同样无变更、面板仍在
f3 = frame_of({"kind": "RuntimeSample", "payload": {"counters": {}}})
print(f"[3 运行帧] gate 变更 op={len(gate_ops(f3))}；画布 gate 图元={len([p for p in meta.canvas.primitives if p.startswith('gate.')])}")

# 4) 破损配置：闸门行产生 update（同步更新，非静态）
broken = {**cfg, "bodies": [{**b, "ui": None} for b in cfg["bodies"]]}
f4 = frame_of({"kind": "ConfigChange", "payload": broken})
ups = gate_ops(f4, "update")
print(f"[4 破损配置] gate update ops={len(ups)}（应为 14，逐体闸门不过）")
row = next(o for o in ups if o["primitive"]["id"] == "gate.row.calc.ma20")
print(f"[4 样例] {row['primitive']['text'][:60]}")

# 5) 恢复配置：update 回「闸门过」
f5 = frame_of({"kind": "ConfigChange", "payload": cfg})
ups5 = gate_ops(f5, "update")
row5 = next(o for o in ups5 if o["primitive"]["id"] == "gate.row.calc.ma20")
print(f"[5 恢复配置] {row5['primitive']['text'][:60]}")
print("PROBE5-DONE")
