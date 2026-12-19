"""Read-only audit probe: S9 backpressure — corpus provenance + measured facts.

Measures, without modifying the repository:
  1. every stream contract's `backpressure` / `capacity` (config/streams/*.yaml)
  2. every non-test place that reads a publish()/push() return value
  3. every non-test place that reads `backpressure` off a subscribe item
  4. live behaviour of block vs drop at capacity=2, 5 publishes
  5. whether an upstream body can observe a backpressure signal at all
     (engine.publish -> body.fn path)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

print("== 1. stream contracts (config/streams/*.yaml) ==")
contracts = []
for p in sorted((ROOT / "v2" / "config" / "streams").glob("*.yaml")):
    text = p.read_text(encoding="utf-8")
    name = re.search(r"^name:\s*(\S+)", text, re.M)
    bp = re.search(r"^backpressure:\s*(\S+)", text, re.M)
    cap = re.search(r"^capacity:\s*(\S+)", text, re.M)
    contracts.append((name.group(1) if name else p.stem, bp.group(1) if bp else "-", cap.group(1) if cap else "-"))
for n, bp, cap in contracts:
    print(f"  {n:28s} backpressure={bp:6s} capacity={cap}")
block = [c for c in contracts if c[1] == "block"]
drop = [c for c in contracts if c[1] == "drop"]
print(f"  total={len(contracts)}  block={len(block)}  drop={len(drop)}")

print()
print("== 2. who reads a publish()/push() return value (non-test, non-evidence) ==")
pat = re.compile(r"(=\s*(?:[\w\.]*\.)?(?:publish|push)\(|(?:publish|push)\([^)]*\)\s*(?:==|!=|in\s))")
hits = []
for p in sorted((ROOT / "v2").rglob("*.py")):
    if "__pycache__" in p.parts or "evidence" in p.parts or "tests" in p.parts:
        continue
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        s = line.strip()
        if s.startswith("#"):
            continue
        if pat.search(line):
            hits.append(f"{p.relative_to(ROOT)}:{i}: {s}")
print(f"  count={len(hits)}")
for h in hits:
    print("   ", h)

print()
print("== 3. who reads `backpressure` off a subscribe item (non-test, non-evidence) ==")
hits2 = []
for p in sorted((ROOT / "v2").rglob("*.py")):
    if "__pycache__" in p.parts or "evidence" in p.parts or "tests" in p.parts:
        continue
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if "backpressure" in line:
            hits2.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
print(f"  count={len(hits2)}")
for h in hits2:
    print("   ", h)

print()
print("== 3b. reads of subscribe-item backpressure: item.get('backpressure') / item['backpressure'] ==")
pat3b = re.compile(r"""(?:get\(\s*["']backpressure["']|\[\s*["']backpressure["']\s*\])""")
hits3b = []
for p in sorted((ROOT / "v2").rglob("*.py")):
    if "__pycache__" in p.parts or "evidence" in p.parts or "tests" in p.parts:
        continue
    for i, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
        if pat3b.search(line):
            hits3b.append(f"{p.relative_to(ROOT)}:{i}: {line.strip()}")
print(f"  count={len(hits3b)}  (only bus.py:61 contract.get('backpressure') = STREAM-level; no subscribe-item read)")
for h in hits3b:
    print("   ", h)

print()
print("== 4. subscribe item shape in config bodies (do items carry backpressure?) ==")
import yaml  # noqa: E402

sub_bp = 0
sub_total = 0
policies: dict[str, int] = {}
for p in sorted((ROOT / "v2" / "config" / "bodies").glob("*/body.yaml")):
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    for item in data.get("subscribe") or []:
        if isinstance(item, dict) and "stream" in item:
            sub_total += 1
            if "backpressure" in item:
                sub_bp += 1
                pol = str(item["backpressure"])
                policies[pol] = policies.get(pol, 0) + 1
print(f"  subscribe entries={sub_total}  carrying `backpressure`={sub_bp}  histogram={policies}")
print("  (yaml.safe_load parse; an earlier line-scan in this probe over-counted 32 — superseded)")

print()
print("== 5. live behaviour: block vs drop at capacity=2, 5 publishes ==")
from v2.engine.bus import Bus  # noqa: E402

for policy in ("block", "drop"):
    b = Bus()
    b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2, "backpressure": policy})
    returns = [b.publish("s", {"i": i}) for i in range(5)]
    print(f"  {policy:5s} returns={returns}")
    print(f"        stats={b.stats()['s']} buffer={list(b.streams['s'].buffer)}")

print()
print("== 6. can a producing body observe the signal? (engine.deliver -> publish) ==")
eng = (ROOT / "v2" / "engine" / "engine.py").read_text(encoding="utf-8")
seg = eng[eng.index("for out_item in out"):eng.index("routed += 1")]
print("  deliver() call site of self.publish:")
for line in seg.splitlines():
    if "publish" in line:
        print("   ", line.strip())
print("  `self.publish(` assignment in deliver:", bool(re.search(r"=\s*self\.publish\(", seg)))
print("  `self.trace.append` in publish:", "self.trace.append" in eng)
print("  `return signal` in publish:", "return signal" in eng)
print("  => signal is recorded in trace and returned; deliver() discards it;")
print("     no body receives it and nothing slows the producer.")
