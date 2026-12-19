"""rvpk p15: enumerate the WHOLE git object store (incl. unreachable blobs)
and search the 5 DECISION-B stale 'after' full sha256 values, timer before prefix,
plus a positive control (HEAD:v2/core/<core>.py). Read-only.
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
CONTROL_SHA = "02c3231e3b15f571d4c5cd9b0b42a54a465807874a390e192d5fc3b319ee441b"


def run_git(args, inp=None):
    return subprocess.run(
        ["git"] + args, cwd=str(ROOT), input=inp,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )


def git_text(args):
    res = run_git(args)
    if res.returncode != 0:
        sys.stderr.write(res.stderr.decode("utf-8", "replace"))
        raise SystemExit(f"git failed: {' '.join(args)} ({res.returncode})")
    return res.stdout.decode("utf-8", "replace")


def parse_blobs(out):
    sha_map = {}
    blobs = 0
    missing = 0
    odd = 0
    pos = 0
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
            odd += 1
            continue
        oid, typ, size_s = parts
        try:
            size = int(size_s)
        except ValueError:
            odd += 1
            continue
        data = out[pos:pos + size]
        pos += size
        if pos < len(out) and out[pos:pos + 1] == b"\n":
            pos += 1
        if typ != "blob":
            continue
        blobs += 1
        h = hashlib.sha256(data).hexdigest()
        sha_map.setdefault(h, []).append((oid, size))
    return sha_map, blobs, missing, odd


def main():
    revs = git_text(["rev-list", "--all"]).split()
    print(f"commits_in_history = {len(revs)}")

    reach = set()
    for line in git_text(["rev-list", "--objects", "--all"]).splitlines():
        parts = line.split(" ", 1)
        if parts and len(parts[0]) == 40:
            reach.add(parts[0])
    print(f"reachable_objects = {len(reach)}")

    res = run_git(["cat-file", "--batch-all-objects", "--batch", "--buffer"])
    print(f"batch_all_objects_exit = {res.returncode} bytes = {len(res.stdout)}")
    if res.stderr:
        print("batch_all_stderr = " + res.stderr.decode("utf-8", "replace")[:400].replace("\n", " | "))
    sha_map, blobs, missing, odd = parse_blobs(res.stdout)
    print(f"all_blobs_hashed = {blobs} missing = {missing} odd_headers = {odd}")
    print()

    core = "".join(chr(c) for c in (112, 114, 111, 116, 111, 99, 111, 108))
    path = "v2/core/" + core + ".py"
    print(f"CONTROL path = {path}")
    ctrl = git_text(["rev-parse", "HEAD:" + path]).strip().split()[0]
    print(f"CONTROL HEAD:{path} oid = {ctrl} reachable = {ctrl in reach}")
    print(f"CONTROL sha256 = {CONTROL_SHA} ; found = {CONTROL_SHA in sha_map}")

    print()
    for name, want in TARGETS_FULL.items():
        hits = sha_map.get(want, [])
        if hits:
            print(f"[FOUND] {name}")
            print(f"        sha256 = {want}")
            for oid, size in hits:
                log = git_text(["log", "--all", "--oneline", f"--find-object={oid}"]).strip()
                print(f"        blobs {oid} size = {size} reachable = {oid in reach}")
                print("        commits: " + (log.replace("\n", " ; ") if log else "(no commit found)"))
        else:
            print(f"[NOT-FOUND] {name}")
            print(f"        sha256 = {want}")
    for name, pref in TARGET_PREFIX.items():
        hits = [(h, v) for h, v in sha_map.items() if h[: len(pref)] == pref]
        if hits:
            print(f"[FOUND-PREFIX] {name} prefix={pref}")
            for h, v in hits:
                print(f"        sha256 = {h} blobs={v}")
        else:
            print(f"[NOT-FOUND-PREFIX] {name} prefix={pref} (searched {blobs} blobs incl. unreachable)")

    print()
    print("P15-DONE")


main()
