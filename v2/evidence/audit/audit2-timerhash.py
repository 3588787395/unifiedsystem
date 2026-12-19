"""Read-only: timer.py hash across lock / commits / disk, and backpressure propagation probe."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]  # v2/evidence/audit -> v2 -> repo root


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_show(rev: str, path: str) -> bytes:
    return subprocess.run(["git", "show", f"{rev}:{path}"], cwd=ROOT, capture_output=True, check=True).stdout


print("== timer.py ==")
lock = json.loads((ROOT / "v2/locks/seal.lock.json").read_text(encoding="utf-8"))
print("lock top keys:", list(lock.keys()))
for group, entries in lock.items():
    if isinstance(entries, dict):
        for name, h in entries.items():
            if "timer.py" in name:
                print(f"lock[{group}][{name}] = {h}")
disk = (ROOT / "v2/engine/timer.py").read_bytes()
print("disk raw sha256      =", sha(disk))
print("disk CRLF->LF sha256 =", sha(disk.replace(b"\r\n", b"\n")))
for rev in ("c0d6374", "HEAD"):
    blob = git_show(rev, "v2/engine/timer.py")
    print(f"{rev} raw sha256        =", sha(blob))
    print(f"{rev} CRLF->LF sha256   =", sha(blob.replace(b"\r\n", b"\n")))
    print(f"{rev} blob sha256       =", hashlib.sha1(f"blob {len(blob)}\0".encode() + blob).hexdigest())
