"""rvpk p13: search git history blobs for the DECISION-B stale 'after' hashes
and the timer 'before' prefix.  Single `git cat-file --batch` stream. Read-only.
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


def git_text(args):
    res = subprocess.run(["git"] + args, cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if res.returncode != 0:
        sys.stderr.write(res.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"git failed: {' '.join(args)} ({res.returncode})")
    return res.stdout.decode("utf-8", "replace")


def main():
    revs = git_text(["rev-list", "--all"]).split()
    print(f"commits_in_history = {len(revs)}")
    oids = []
    for line in git_text(["rev-list", "--objects", "--all"]).splitlines():
        parts = line.split(" ", 1)
        if parts:
            oids.append(parts[0])
    oids = sorted(set(o for o in oids if len(o) == 40))
    print(f"objects_listed = {len(oids)}")

    inp = "\n".join(oids).encode() + b"\n"
    res = subprocess.run(
        ["git", "cat-file", "--batch"],
        cwd=str(ROOT), input=inp, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    out = res.stdout
    print(f"catfile_exit = {res.returncode} bytes = {len(out)}")
    if res.stderr:
        print("catfile_stderr = " + res.stderr.decode("utf-8", "replace")[:400].replace("\n", " | "))

    sha_map = {}
    pos = 0
    blobs = 0
    missing = 0
    failures = 0
    while pos < len(out):
        nl = out.find(b"\n", pos)
        if nl < 0:
            break
        header = out[pos:nl].decode("utf-8", "replace").rstrip("\r")
        pos = nl + 1
        parts = header.split(" ")
        if len(parts) == 2 and parts[1] == "missing":
            missing += 1
            continue
        if len(parts) != 3:
            failures += 1
            if failures <= 3:
                print(f"  odd header: {header!r}")
            continue
        oid, typ, size_s = parts
        try:
            size = int(size_s)
        except ValueError:
            failures += 1
            continue
        data = out[pos:pos + size]
        pos += size
        # trailing newline after data
        if pos < len(out) and out[pos:pos + 1] == b"\n":
            pos += 1
        if typ != "blob":
            continue
        blobs += 1
        h = hashlib.sha256(data).hexdigest()
        sha_map.setdefault(h, []).append(oid)

    print(f"blobs_hashed = {blobs} missing = {missing} odd_headers = {failures if False else failures}")
    print()
    verdicts = {}
    for name, want in TARGETS_FULL.items():
        hits = sha_map.get(want, [])
        verdicts[name] = bool(hits)
        if hits:
            print(f"[FOUND] {name}")
            print(f"        sha256 = {want}")
            for oid in hits:
                log = git_text(["log", "--all", "--oneline", f"--find-object={oid}"]).strip()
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
    print("P13-DONE")


main()
