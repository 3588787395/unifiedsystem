"""rvpk p10: diff two manifest files (sha256  relpath lines)."""
from __future__ import annotations

import sys
from pathlib import Path

before = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
after = Path(sys.argv[2]).read_text(encoding="utf-8").splitlines()
bset, aset = set(before), set(after)
print(f"before_lines={len(before)} after_lines={len(after)}")
print("== only in after (added or changed-to) ==")
for line in after:
    if line not in bset:
        print("+", line)
print("== only in before (removed or changed-from) ==")
for line in before:
    if line not in aset:
        print("-", line)
