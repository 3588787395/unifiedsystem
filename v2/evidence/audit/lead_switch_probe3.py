"""lead 独立探针 3：开关消除的产物口径（SC9/T2-6）——键级判定，非子串。"""
from __future__ import annotations

import json
from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.assemble import AssemblyError, assemble
from v2.pipeline import artifact_source

ROOT = Path(__file__).resolve().parents[2]
cfg = load_config(ROOT / "config")
dec = declared_streams(cfg)


def payload_of(body):
    d = assemble(body)
    text = artifact_source(body, d)
    # 取 canonical payload 行（跳过 // 注释行）
    body_line = next(ln for ln in text.splitlines() if ln and not ln.startswith("//"))
    return json.loads(body_line), d, text


# 1) 基线：dashboard_view 全开，ui 应为 dict
base_payload, base_d, base_text = payload_of(next(b for b in cfg["bodies"] if b["id"] == "dashboard_view"))
print(f"[base] payload.definition.ui type={type(base_payload['definition']['ui']).__name__}")

# 2) 关 ui：产物里 ui 应为 null（无 UI 代码），且无 marker 键
off = {**next(b for b in cfg["bodies"] if b["id"] == "dashboard_view"), "modules": {"ui": False}}
off_payload, off_d, off_text = payload_of(off)
print(f"[ui off] payload.definition.ui={off_payload['definition']['ui']!r}")
print(f"[ui off] payload 顶层键={sorted(off_payload)} definition 键={sorted(off_payload['definition'])}")
print(f"[ui off] 产物文本含 'markers'={'markers' in off_text} 含 'modules'={'modules' in off_text}")

# 3) 关 produce：订阅仍可存在，产物 produce 为 null
prod_off = {**next(b for b in cfg["bodies"] if b["id"] == "calc.ma20"), "modules": {"produce": False}}
prod_payload, prod_d, _ = payload_of(prod_off)
print(f"[produce off] payload.definition.produce={prod_payload['definition']['produce']!r} subscribe 保留={prod_payload['definition']['subscribe'] is not None}")

# 4) children 关 + 有子体声明 → AssemblyError（用 signal_pool，它有 children）
pool = next(b for b in cfg["bodies"] if b["id"] == "signal_pool")
print(f"[signal_pool] 顶层 children 数={len(pool.get('children') or [])}")
try:
    assemble({**pool, "modules": {"children": False}})
    print("[children off + 子体] 未报错（异常：应报 AssemblyError）")
except AssemblyError as exc:
    print(f"[children off + 子体] AssemblyError 正确抛出：{exc}")

# 5) 关 view（依赖 produce 开）：view 关不触发 R18（view 是依赖项，produce 仍开）
view_off = {**next(b for b in cfg["bodies"] if b["id"] == "calc.ma20"), "modules": {"view": False}}
vd = assemble(view_off)
print(f"[view off] markers={vd.get('markers')} produce 保留={vd['produce'] is not None}")
print("PROBE3-DONE")
