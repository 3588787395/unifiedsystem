"""lead 独立探针 4：同步可视化（闸门/协议/开关每帧同步，非静态截图）。"""
from __future__ import annotations

from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody

ROOT = Path(__file__).resolve().parents[2]
cfg = load_config(ROOT / "config")
dec = declared_streams(cfg)

meta = MetaBody(resolver=None, declared_streams=dec)
meta.projection = cfg


def gate_prims(event):
    _, out = meta.fn(None, event, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    return [op["primitive"] for op in frame["ops"] if op["primitive"]["id"].startswith("gate.")]


# 1) ConfigChange 帧
g1 = gate_prims({"kind": "ConfigChange", "payload": cfg})
ids1 = {p["id"] for p in g1}
print(f"[ConfigChange] gate 图元数={len(g1)} 含 gate.box={'gate.box' in ids1} 行数={len([p for p in g1 if p['id'].startswith('gate.row.')])}")

# 2) EvidenceUpdate 帧（非配置变更）也必须同步带闸门面板
g2 = gate_prims({"kind": "EvidenceUpdate", "payload": {"six": {"C1": True}}})
print(f"[EvidenceUpdate] gate 图元数={len(g2)}（应 >0，证明非仅配置变更才发）")

# 3) RuntimeSample 帧
g3 = gate_prims({"kind": "RuntimeSample", "payload": {"counters": {}}})
print(f"[RuntimeSample] gate 图元数={len(g3)}")

# 4) 破损配置 → 闸门不过，且同步更新
broken = {**cfg, "bodies": [{**b, "ui": None} for b in cfg["bodies"]]}
g4 = gate_prims({"kind": "ConfigChange", "payload": broken})
rows = {p["id"]: p["text"] for p in g4 if p["id"].startswith("gate.row.")}
passed = sum(1 for t in rows.values() if "闸门过" in t)
print(f"[broken] 行数={len(rows)} 过={passed} 不过={len(rows)-passed}")

# 5) 开关 chip 逐体存在（M1–M11 共 11 个 chip）
sample = next(p for p in g1 if p["id"] == "gate.row.calc.ma20")
chips = [ch for ch in sample["text"].split() if ch[:2] in ("M1","M2","M3","M4","M5","M6","M7","M8","M9","M10","M11")]
print(f"[chip] calc.ma20 行含开关 chip 数={len(chips)} 形态号在文本={'F' in sample['text']}")
print("PROBE4-DONE")
