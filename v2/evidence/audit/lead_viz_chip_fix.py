"""lead 独立探针 6：修复后的开关 chip 键错配回归（真实配置 + 词键渲染层）。"""
from __future__ import annotations

from pathlib import Path

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody, _gate_rows

ROOT = Path(__file__).resolve().parents[2]
cfg = load_config(ROOT / "config")
dec = declared_streams(cfg)
meta = MetaBody(resolver=None, declared_streams=dec)
meta.projection = cfg


def row_text(config):
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": config}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    return next(op["primitive"] for op in frame["ops"] if op["primitive"]["id"] == "gate.row.calc.ma20")["text"]


# 真实全开配置 → M9 应为 ●
t0 = row_text(cfg)
print(f"[全开] calc.ma20 文本: {t0.split('  ')[0]} ... M9●={'M9●' in t0} M9○={'M9○' in t0}")

# 复现 reviewer 场景：calc.ma20 关 ui（词键）
body_on = {**cfg, "bodies": [{**b, "modules": {**(b.get("modules") or {}), "ui": False}} if b["id"] == "calc.ma20" else b for b in cfg["bodies"]]}
t1 = row_text(body_on)
print(f"[关 ui] calc.ma20 文本: {t1.split('  ')[0]} ... M9●={'M9●' in t1} M9○={'M9○' in t1}")
assert "M9○" in t1 and "M9●" not in t1, "修复后关 ui 必须显示 M9○"

# 行内 modules 键必须是词键
mods = _gate_rows(body_on, dec)
calc = next(r for r in mods if r["id"] == "calc.ma20")["modules"]
print(f"[键集] 词键={sorted(k for k in calc if k in ('subscribe','produce','timer','children','snapshot','migration','observe','view','ui','persist','control'))} M码键={[k for k in calc if k.startswith('M')]}")
assert "ui" in calc and not any(k.startswith("M") for k in calc)

# 其他体仍全开
others = {r["id"]: r["modules"] for r in mods if r["id"] != "calc.ma20"}
print(f"[其余体] 全开体数={sum(1 for m in others.values() if all(m.values()))}/{len(others)}")
assert all(all(m.values()) for m in others.values())
print("PROBE6-DONE")
