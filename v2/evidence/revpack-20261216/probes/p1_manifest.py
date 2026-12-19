"""rvpk p1: hash manifest of all files under v2/ (excluding v2/evidence/).

Usage: python p1_manifest.py <out_path>
Output lines: <sha256>  <repo-relative path with forward slashes>
Read-only.
"""
from __future__ import annotations

import hashlib
import os
import sys


def main(argv: list[str]) -> int:
    out_path = argv[1] if len(argv) > 1 else "rvpk-manifest.txt"
    lines: list[str] = []
    for root, dirs, files in os.walk("v2"):
        root_posix = root.replace("\\", "/")
        if root_posix.startswith("v2/evidence"):
            continue
        if "__pycache__" in root_posix:
            continue
        for name in sorted(files):
            full = os.path.join(root, name)
            rel = full.replace("\\", "/")
            with open(full, "rb") as fh:
                data = fh.read()
            lines.append(f"{hashlib.sha256(data).hexdigest()}  {rel}")
    lines.sort(key=lambda s: s.split("  ", 1)[1])
    with open(out_path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"file_count={len(lines)} out={out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
