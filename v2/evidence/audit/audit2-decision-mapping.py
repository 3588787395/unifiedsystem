"""Read-only: verify every lock MISMATCH file appears in a DECISION changed_files list."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

lock = json.loads((ROOT / "v2" / "locks" / "seal.lock.json").read_text(encoding="utf-8"))
mismatch = []
for group, files in lock.items():
    for rel, lockhash in files.items():
        p = ROOT / "v2" / rel
        disk = hashlib.sha256(p.read_bytes()).hexdigest()
        if lockhash != disk:
            mismatch.append((group, rel, lockhash, disk))

print(f"lock groups = {len(lock)}; files = {sum(len(v) for v in lock.values())}")
print(f"MISMATCH = {len(mismatch)}")
for g, rel, lh, dh in mismatch:
    print(f"  [{g}] {rel}")

print()
for dec in sorted((ROOT / "v2" / "locks" / "decisions").glob("DECISION-*.json")):
    d = json.loads(dec.read_text(encoding="utf-8"))
    cf = d.get("changed_files") or []
    print(f"--- {dec.name}  status={d.get('status')}  approvers={d.get('approvers')}  n_changed={len(cf)}")
    for f in cf:
        print(f"       {f}")

print()
print("== mapping check ==")
dec_files = set()
for dec in sorted((ROOT / "v2" / "locks" / "decisions").glob("DECISION-*.json")):
    d = json.loads(dec.read_text(encoding="utf-8"))
    dec_files.update(d.get("changed_files") or [])
dec_files_norm = {f.replace("v2/", "", 1) for f in dec_files}
unmapped = [rel for _, rel, _, _ in mismatch if rel not in dec_files_norm]
print(f"DECISION union changed_files = {len(dec_files_norm)}")
print(f"MISMATCH files not covered by any DECISION: {len(unmapped)}")
for u in unmapped:
    print("   UNCOVERED:", u)
