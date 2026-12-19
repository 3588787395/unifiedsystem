"""Read-only: precise count of subscribe entries and whether each carries `backpressure`."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

total = 0
with_bp = 0
policies: dict[str, int] = {}
per_body: list[tuple[str, int, int]] = []
for p in sorted((ROOT / "v2" / "config" / "bodies").glob("*/body.yaml")):
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    subs = data.get("subscribe") or []
    n = 0
    nb = 0
    for item in subs:
        if isinstance(item, dict) and "stream" in item:
            n += 1
            if "backpressure" in item:
                nb += 1
                pol = str(item["backpressure"])
                policies[pol] = policies.get(pol, 0) + 1
    total += n
    with_bp += nb
    if n:
        per_body.append((data.get("id", p.parent.name), n, nb))

print(f"subscribe entries total = {total}")
print(f"entries carrying a `backpressure` key = {with_bp}")
print(f"policy histogram = {policies}")
print("per body (id, entries, entries_with_backpressure):")
for row in per_body:
    print("  ", row)
