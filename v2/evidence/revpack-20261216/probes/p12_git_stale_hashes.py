"""rvpk p12: do the DECISION-B stale 'after' hashes (and timer 'before' prefix)
exist anywhere in git history?  Compute sha256 of every blob object in the
repository and compare.  Read-only (git cat-file / rev-list only).
"""
from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]

TARGETS_FULL = {
    "B_after canvas.py (stale)": "66ac0659206301cf7c1653e6f391379ac2f2dd3d8e291004ffb926a77b86a6d8",
    "B_after meta_body.py (stale)": "72c7cb3e4e28127710931810622207dfe9ec2376c61644ec26d27e047dbefa9e",
    "B_after index.html (stale)": "3199146d7e0151fc17de1246ffde40c61b9880089b587b9b4c7de73d83b960f5",
    "B_after terminal.js (stale)": "5cfd5af1a948e0482b2ef194504630cba12722e72f75790668b5ab04d3b79c6c",
    "B_after term.display body.yaml (stale)": "2c4419b142962b063af6b473ca67b48bc509e1c92e28169cff29ac13b657d8af",
}
TARGET_PREFIX = {"B_before engine/timer.py (decl, 12-hex)": "7a597ec8b6c1"}


def git(args, binary=False):
    res = subprocess.run(
        ["git"] + args,
        cwd=str(ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if res.returncode != 0:
        sys.stderr.write(res.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"git failed: {' '.join(args)} ({res.returncode})")
    return res.stdout if binary else res.stdout.decode("utf-8", "replace")


def main():
    revs = git(["rev-list", "--all"]).split()
    print(f"commits_in_history = {len(revs)}")
    objs = git(["rev-list", "--objects", "--all"]).splitlines()
    oids = []
    for line in objs:
        parts = line.split(" ", 1)
        if parts:
            oids.append(parts[0])
    oids = sorted(set(oids))
    print(f"objects_scanned = {len(oids)}")

    batch_in = "\n".join(oids).encode()
    res = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        cwd=str(ROOT), input=batch_in, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    blobs = []
    for line in res.stdout.decode("utf-8", "replace").splitlines():
        parts = line.split(" ")
        if len(parts) == 3 and parts[1] == "blob":
            blobs.append(parts[0])
    print(f"blobs_scanned = {len(blobs)}")

    sha_map = {}
    for i, oid in enumerate(blobs):
        data = git(["cat-file", "blob", oid], binary=True)
        h = hashlib.sha256(data).hexdigest()
        sha_map.setdefault(h, []).append(oid)
        if (i + 1) % 500 == 0:
            print(f"  hashed {i + 1}/{len(blobs)} ...")

    print()
    verdicts = {}
    for name, want in TARGETS_FULL.items():
        hits = sha_map.get(want, [])
        verdicts[name] = bool(hits)
        if hits:
            print(f"[FOUND] {name}")
            print(f"        sha256 = {want}")
            for oid in hits:
                log = git(["log", "--all", "--oneline", f"--find-object={oid}"]).strip()
                print(f"        blob {oid}")
                print("        commits: " + (log.replace("\n", " ; ") if log else "(no commit found)"))
        else:
            print(f"[NOT-IN-HISTORY] {name}")
            print(f"        sha256 = {want}")
    for name, pref in TARGET_PREFIX.items():
        hits = [(h, v) for h, v in sha_map.items() if h[: len(pref)] == pref]
        verdicts[name] = bool(hits)
        if hits:
            print(f"[FOUND-PREFIX] {name} prefix={pref}")
            for h, oids2 in hits:
                print(f"        sha256 = {h} blobs={oids2}")
        else:
            print(f"[NOT-IN-HISTORY-PREFIX] {name} prefix={pref}")

    print()
    print("== summary ==")
    for name, found in verdicts.items():
        print(f"{name:44s} {'FOUND' if found else 'NOT-IN-HISTORY'}")
    print("P12-DONE")


main()
