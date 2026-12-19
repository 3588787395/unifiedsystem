"""rvpk p4: DECISION A/B/C per-file hash audit (before / after / disk / lock / HEAD).

Read-only. Prints a table used to build the review package.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
V2 = ROOT / "v2"
LOCK_PATH = V2 / "locks" / "seal.lock.json"
DEC_DIR = V2 / "locks" / "decisions"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git_bytes(rev: str, rel: str) -> bytes | None:
    proc = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=ROOT, capture_output=True)
    if proc.returncode != 0:
        return None
    return proc.stdout


def main() -> int:
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    seald: dict[str, str] = {}
    for group, entries in lock.items():
        if isinstance(entries, dict):
            for rel, h in entries.items():
                seald[rel] = h
    print(f"## seald files = {len(seald)}")
    for rel, h in sorted(seald.items()):
        disk = V2 / rel
        dh = sha(disk.read_bytes()) if disk.is_file() else "MISSING"
        mark = "MATCH" if dh == h else "MISMATCH"
        print(f"SEAL {mark:<8} {rel:<44} lock={h[:12]} disk={dh[:12]}")
    print()

    for name in (
        "DECISION-A-form-bit-order.json",
        "DECISION-B-ui-forced-visualization.json",
        "DECISION-C-module-switch-syncviz.json",
    ):
        d = json.loads((DEC_DIR / name).read_text(encoding="utf-8"))
        print("=" * 110)
        print(f"## {name} status={d.get('status')} author={d.get('author')} approvers={d.get('approvers')}")
        changed = d.get("changed_files") or []
        before = d.get("sha256_before") or {}
        after = d.get("sha256_after") or {}

        def declared(mapping: dict, rel: str) -> str:
            for key in ("v2/" + rel, rel):
                if key in mapping:
                    return str(mapping[key])
            return "-"

        print(f"changed_files entries = {len(changed)}")
        for raw in changed:
            text = str(raw)
            if "*" in text:
                matches = sorted((V2 / "config" / "bodies").iterdir())
                print(f"GLOB  {text}  -> {[m.name for m in matches]}")
                for m in matches:
                    rel = f"config/bodies/{m.name}/body.yaml"
                    disk = V2 / rel
                    dh = sha(disk.read_bytes()) if disk.is_file() else "MISSING"
                    lh = seald.get(rel, "-")
                    hb = git_bytes("HEAD", "v2/" + rel)
                    hh = sha(hb)[:12] if hb is not None else "NO_HEAD"
                    print(f"      {rel:<46} disk={dh[:12]} lock={lh[:12]} head={hh} decl_after={declared(after, rel)[:12]}")
                continue
            # description strings carry a " (" suffix in DECISION-C
            path_part = text.split(" (")[0]
            if path_part != text or "/" not in text or not text.startswith("v2/"):
                print(f"DESC  {text!r}")
                continue
            rel = path_part.removeprefix("v2/")
            disk = V2 / rel
            dh = sha(disk.read_bytes()) if disk.is_file() else "MISSING"
            lh = seald.get(rel, "-")
            hb = git_bytes("HEAD", "v2/" + rel)
            hh = sha(hb)[:12] if hb is not None else "NO_HEAD"
            dbb = declared(before, rel)
            dab = declared(after, rel)
            in_seal = "IN" if rel in seald else "OUT"
            print(
                f"FILE  {rel:<46} seal={in_seal:<3} disk={dh[:12]} lock={lh[:12]} head={hh} "
                f"decl_before={dbb[:12]} decl_after={dab[:12]}"
            )
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
