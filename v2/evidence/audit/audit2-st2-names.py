"""Read-only: ST2 六个统一体名字的出处与配置现状（支撑「ST2→阶段 2 映射」待决项）。"""
import re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DOCS = sorted((ROOT / "docs").glob("*.txt"))

NAMES = ["tick_source", "factor_calc", "signal_pool", "delay_feedback", "materializer", "dashboard_view"]

print(f"# st2-names  time={datetime.now().astimezone().isoformat(timespec='seconds')}")

print("\n== 文档中每个名字出现的文件与次数 ==")
for n in NAMES:
    hits = []
    for d in DOCS:
        text = d.read_text(encoding="utf-8", errors="replace")
        c = text.count(n)
        if c:
            hits.append((d.name, c))
    print(f"{n:16s} files={len(hits)} total={sum(c for _, c in hits)}  {hits}")

print("\n== 配置体 id 列表（v2/config/bodies） ==")
bodies = sorted(p.name for p in (ROOT / "v2" / "config" / "bodies").iterdir() if p.is_dir())
print(f"count={len(bodies)}")
print(bodies)

print("\n== ST2 六名 vs 配置 id 精确匹配 ==")
for n in NAMES:
    print(f"  {n:16s} exact_body_dir_exists={n in bodies}")

print("\n== 全部配置体 id（来自 config 汇总） ==")
import yaml

cfg_dir = ROOT / "v2" / "config"
for p in sorted(cfg_dir.glob("*.yaml")):
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if isinstance(data, dict) and "bodies" in data:
        ids = [b.get("id") for b in (data.get("bodies") or [])]
        print(f"  {p.name}: {len(ids)} bodies -> {ids}")
