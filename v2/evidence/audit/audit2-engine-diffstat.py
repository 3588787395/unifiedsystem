"""Read-only: exact per-file diffstat of the engine package vs HEAD (zero-change condition)."""
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def git(*args: str) -> str:
    return subprocess.run(("git", *args), cwd=ROOT, capture_output=True, text=True).stdout.strip()


lines = [
    f"# label     : engine diffstat vs HEAD",
    f"# command   : git diff --stat HEAD -- v2/engine/ ; git status --porcelain v2/engine/ ; git diff --numstat HEAD -- v2/engine/",
    f"# cwd       : {ROOT}",
    f"# start     : {now()}",
]

out = git("diff", "--stat", "HEAD", "--", "v2/engine/")
lines.append("# ---- git diff --stat HEAD -- v2/engine/ ----")
lines.append(out or "(empty: no diff)")

lines.append("# ---- git status --porcelain v2/engine/ ----")
lines.append(git("status", "--porcelain", "v2/engine/") or "(clean)")

lines.append("# ---- git diff --numstat HEAD -- v2/engine/ ----")
lines.append(git("diff", "--numstat", "HEAD", "--", "v2/engine/") or "(empty)")

lines.append("# ---- per-file sha256, disk vs lock ----")
import hashlib  # noqa: E402

import json  # noqa: E402

lock = json.loads((ROOT / "v2" / "locks" / "seal.lock.json").read_text(encoding="utf-8"))
eng = lock.get("engine", {})
lines.append(f"{'file':34s} {'lock':66s} {'disk':66s} match")
for rel, lh in eng.items():
    p = ROOT / "v2" / rel
    dh = hashlib.sha256(p.read_bytes()).hexdigest()
    lines.append(f"{rel:34s} {lh:66s} {dh:66s} {'MATCH' if lh == dh else 'MISMATCH'}")
lines.append(f"# end     : {now()}")

(ROOT / "v2" / "evidence" / "stage2" / "audit-20261216" / "rerun-engine-diffstat.txt").write_text(
    "\n".join(lines) + "\n", encoding="utf-8"
)
print("\n".join(lines))
