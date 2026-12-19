"""lead 独立探针 2：开关消除语义本身（SC9 / S14）——真实体关模块后编译期不生成。"""
from __future__ import annotations

from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.assemble import AssemblyError, assemble
from v2.pipeline import artifact_source

ROOT = Path(__file__).resolve().parents[2]
cfg = load_config(ROOT / "config")
dec = declared_streams(cfg)
body = next(b for b in cfg["bodies"] if b["id"] == "dashboard_view")

base = assemble(body)
print(f"[base] dashboard_view ui={base['ui'] is not None} markers={base.get('markers')}")

off = {**body, "modules": {"view": False, "ui": False, "snapshot": False}}
d = assemble(off)
print(f"[off  view/ui/snapshot] ui={d['ui']} markers={d.get('markers')} state={d['state'] is not None}")
text = artifact_source(off, d)
print(f"[off  artifact] 含 'view'={'view' in text} 含 'ui'={'ui' in text} 含 'snapshot'={'snapshot' in text}")

try:
    assemble({**body, "modules": {"children": False}})
    print("[children off + declared] 未报错（异常：应报 AssemblyError）")
except AssemblyError as exc:
    print(f"[children off + declared] AssemblyError 正确抛出：{exc}")

# 缺省全开 vs 显式关：证明差异来自开关，而非配置本身
d_default = assemble(body)
print(f"[default] ui={d_default['ui'] is not None} markers={d_default.get('markers')}")
print("PROBE2-DONE")
