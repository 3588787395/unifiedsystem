"""阶段 2 审计第二轮 · 冻结组哈希 vs seal.lock.json 基线（2026-12-16，只读）。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # v2/
LOCK = ROOT / "locks" / "seal.lock.json"

data = json.loads(LOCK.read_text(encoding="utf-8"))
rows: list[str] = []
for group, files in data.items():
    for rel, want in files.items():
        p = ROOT / rel
        got = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
        rows.append("%-9s %-40s %s" % (group, rel, "MATCH" if got == want else "MISMATCH(got=%s)" % (got or "MISSING")))
out = "\n".join(rows)
print(out)
mismatch = [r for r in rows if "MISMATCH" in r or "MISSING" in r]
print("")
print("总计 %d 条，MISMATCH %d 条" % (len(rows), len(mismatch)))
sys.exit(0 if not mismatch else 1)
