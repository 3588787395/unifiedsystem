"""Read-only audit probe: S9 backpressure propagation + S1..S15 test mapping + engine-zero-change facts."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys_path_note = "run with cwd=repo root and PYTHONPATH=."

print("== S1..S15 test-function mapping (test names / docstrings mentioning S<n>) ==")
test_dir = ROOT / "v2" / "tests"
hits = {n: [] for n in range(1, 16)}
for p in sorted(test_dir.glob("*.py")):
    text = p.read_text(encoding="utf-8", errors="ignore")
    # split into function blocks
    blocks = re.split(r"\n(?=def test_)", text)
    for b in blocks:
        m = re.match(r"def (test_[A-Za-z0-9_]+)", b)
        if not m:
            continue
        head = b.split("\n")[:6]
        head_text = "\n".join(head)
        for n in range(1, 16):
            if re.search(rf"\bS{n}\b", head_text):
                hits[n].append(f"{p.name}::{m.group(1)}")
for n in range(1, 16):
    print(f"S{n}: {len(hits[n])} -> " + (", ".join(hits[n][:4]) if hits[n] else "(no test docstring/name references S%d)" % n))

print()
print("== S9: backpressure probe ==")
from v2.engine.bus import Bus  # noqa: E402

b = Bus()
b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "backpressure": "block"})
returns = [b.publish("s", {"i": i}) for i in range(5)]
print("block policy, capacity=2, 5 publishes -> returns:", returns)
print("stats:", b.stats())
print("buffer contents:", list(b.streams["s"].buffer))
print("=> events 2,3,4 are neither queued nor counted as dropped; 'block' does not retain them and nothing slows the producer")

b2 = Bus()
b2.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "backpressure": "drop"})
returns2 = [b2.publish("s", {"i": i}) for i in range(5)]
print("drop  policy, capacity=2, 5 publishes -> returns:", returns2, "stats:", b2.stats())

print()
print("== who reads the publish() return signal? ==")
pat = re.compile(r"=\s*(?:engine\.)?publish\(")
found = []
for p in sorted((ROOT / "v2").rglob("*.py")):
    if "__pycache__" in p.parts or "evidence" in p.parts:
        continue
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if pat.search(line):
            found.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
print("call sites assigning the return value:", len(found))
for f in found[:10]:
    print(" ", f)

print()
print("== engine diff vs HEAD (zero-change condition) ==")
import subprocess  # noqa: E402

diff = subprocess.run(["git", "diff", "--stat", "HEAD", "--", "v2/engine/"], cwd=ROOT, capture_output=True, text=True)
print(diff.stdout.strip() or "(empty)")
print("git status --porcelain v2/engine/:", subprocess.run(["git", "status", "--porcelain", "v2/engine/"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
