"""Read-only: cross-check body subscribe/produce streams against declared stream contracts."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

declared = {}
for p in sorted((ROOT / "v2" / "config" / "streams").glob("*.yaml")):
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    name = data.get("name") or p.stem
    declared[name] = data

print(f"declared stream contracts = {len(declared)}")
print("  ", sorted(declared))
print()

missing_sub = []
missing_prod = []
sub_all = []
prod_all = []
for p in sorted((ROOT / "v2" / "config" / "bodies").glob("*/body.yaml")):
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    bid = data.get("id") or p.parent.name
    for item in data.get("subscribe") or []:
        if isinstance(item, dict) and "stream" in item:
            sub_all.append((bid, item["stream"]))
            if item["stream"] not in declared:
                missing_sub.append((bid, item["stream"]))
    for item in data.get("produce") or []:
        if isinstance(item, dict) and "stream" in item:
            prod_all.append((bid, item["stream"]))
            if item["stream"] not in declared:
                missing_prod.append((bid, item["stream"]))

print(f"subscribe entries = {len(sub_all)}; undeclared = {len(missing_sub)}")
for r in missing_sub:
    print("   ", r)
print(f"produce entries   = {len(prod_all)}; undeclared = {len(missing_prod)}")
for r in missing_prod:
    print("   ", r)

print()
print("subscribe stream histogram:")
hist: dict[str, int] = {}
for _, s in sub_all:
    hist[s] = hist.get(s, 0) + 1
for s in sorted(hist):
    print(f"   {s:28s} subscribers={hist[s]}")

# and: do any subscribe entries name the view stream dashboard.frames (self/upstream)?
print()
print("entries subscribing to dashboard.frames:", [r for r in sub_all if r[1] == "dashboard.frames"])

# is there any body that both subscribes to and produces the same stream (bidirectional)?
both = []
for bid, _, _ in [(b, s, None) for b, s in sub_all]:
    pass
prod_by_body: dict[str, set] = {}
for bid, s in prod_all:
    prod_by_body.setdefault(bid, set()).add(s)
sub_by_body: dict[str, set] = {}
for bid, s in sub_all:
    sub_by_body.setdefault(bid, set()).add(s)
for bid in sorted(set(sub_by_body) | set(prod_by_body)):
    inter = sub_by_body.get(bid, set()) & prod_by_body.get(bid, set())
    if inter:
        both.append((bid, sorted(inter)))
print("body subscribing to and producing its own stream:", both)
