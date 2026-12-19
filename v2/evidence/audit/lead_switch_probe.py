"""lead 独立探针：真实配置上的模块开关与编译期消除（初审复测，非子代理声明转述）。

验证项：
  1. load_config + formation.validate → ok，无 R17/R18 误报
  2. 14 个真实体 normalize_modules → 记录关闭项（应为空，全开）
  3. 14 个真实体 assemble → 无 AssemblyError（含 modules 入 _META_KEYS，不报第 9 字段）
  4. artifact_source 产物载荷不含 modules/markers（SC9/T2-6 零成本口径）
  5. meta_body._gate_rows 对真实配置逐体返回形态号 + 闸门过（同步可视化数据源）
"""
from __future__ import annotations

from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.assemble import assemble
from v2.meta.meta_body import _gate_rows
from v2.pipeline import artifact_source
from v2.seal.formation import MODULE_CODES, normalize_modules, validate

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config"

cfg = load_config(CONFIG)
dec = declared_streams(cfg)
rep = validate(cfg, dec, None, 0.0)
print(f"[1] VALIDATE ok={rep['ok']} rules={rep['rules']}")
for p in rep["problems"]:
    print("    problem:", p)

off_total = 0
for body in cfg["bodies"]:
    mods = normalize_modules(body.get("modules"), body.get("id", ""))
    off = sorted(k for k, v in mods.items() if not v)
    off_total += len(off)
    print(f"[2] {body['id']:20s} off={off}")
print(f"[2] 关闭项总数={off_total}（全开应为 0）")

errors = []
for body in cfg["bodies"]:
    try:
        assemble(body)
    except Exception as exc:  # noqa: BLE001
        errors.append((body.get("id"), repr(exc)))
print(f"[3] ASSEMBLE 14 体：错误数={len(errors)}")
for bid, err in errors:
    print("    error:", bid, err)

probe = next(b for b in cfg["bodies"] if b["id"] == "calc.ma20")
definition = assemble(probe)
text = artifact_source(probe, definition)
print(f"[4] artifact_source(calc.ma20)：含 'modules'={'modules' in text}，含 'markers'={'markers' in text}，长度={len(text)}")

rows = _gate_rows(cfg, dec)
print(f"[5] _gate_rows 行数={len(rows)}，全过={all(r['pass'] for r in rows)}")
for r in rows:
    print(f"    {r['id']:20s} {r['form']} pass={r['pass']}")

print("PROBE-DONE")
