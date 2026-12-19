"""rvpk p5: DECISION-A before-hash reconstruction from git history (read-only)."""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "v2"
DECA = json.loads((V2 / "locks" / "decisions" / "DECISION-A-form-bit-order.json").read_text(encoding="utf-8"))
REL = str(DECA["changed_files"][0])


def show(rev: str, rel: str) -> tuple[int, bytes]:
    r = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=ROOT, capture_output=True)
    return r.returncode, r.stdout


def main() -> int:
    print("changed file =", REL)
    for rev in ("6e10c0e5d077bd4df2ca83175f00b2ccb19d06c9", "c0d6374", "HEAD"):
        code, data = show(rev, REL)
        if code != 0:
            print(f"{rev[:10]} exit={code} (not present)")
            continue
        h = hashlib.sha256(data).hexdigest()
        text = data.decode("utf-8", "replace")
        old_marker = "for i, field in enumerate(OPTIONAL_FIELDS)" in text
        new_marker = "FORM_BIT" in text and '"children": 1' in text
        print(f"{rev[:10]} sha256={h} bytes={len(data)} old_bit_order={old_marker} FORM_BIT_table={new_marker}")
    disk = (V2 / str(REL).removeprefix("v2/")).read_bytes()
    print("disk   sha256=" + hashlib.sha256(disk).hexdigest())
    print("declared sha256_after =", DECA["sha256_after"][REL])
    print("declared sha256_before =", DECA["sha256_before"][REL])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
