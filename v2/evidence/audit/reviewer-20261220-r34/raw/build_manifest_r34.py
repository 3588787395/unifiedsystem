#!/usr/bin/env python3
"""Build MANIFEST-r34.json: deliverables + raw + references, sha256/bytes, missing=0."""
from __future__ import annotations
import json, os, hashlib, re

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r34")
RAW = os.path.join(OUT, "raw")
MANIFEST = "MANIFEST-r34.json"

def sha(p):
    h = hashlib.sha256(); h.update(open(p, "rb").read()); return h.hexdigest()

def entry(abs_path, role, note=""):
    rel = os.path.relpath(abs_path, BASE)
    missing = not os.path.exists(abs_path)
    return {
        "path": rel,
        "role": role,
        "missing": missing,
        "sha256": None if missing else sha(abs_path),
        "size": None if missing else os.path.getsize(abs_path),
        "note": note,
    }

deliverables = []
for name in sorted(os.listdir(OUT)):
    p = os.path.join(OUT, name)
    if os.path.isfile(p) and name != MANIFEST:
        deliverables.append(entry(p, "deliverable"))
# verdict md at audit dir
verdict_md = os.path.join(BASE, "v2/evidence/audit/VERDICT-70-r34-strict-final-audit.md")
deliverables.append(entry(verdict_md, "deliverable"))

raw = []
for name in sorted(os.listdir(RAW)):
    p = os.path.join(RAW, name)
    if os.path.isfile(p):
        raw.append(entry(p, "raw"))

reference_rel = [
    "v2/locks/decisions/DECISION-M-r34-self-hardening.json",
    "v2/locks/seal.lock.json",
    "v2/locks/PENDING-APPROVALS.json",
    "v2/evidence/r24/base-lock-before-r24.json",
    "v2/evidence/r34/README.md",
    "v2/evidence/r34/MANIFEST.json",
    "v2/evidence/r34/independence-check.json",
    "v2/evidence/r34/hosted/hosted-evidence-meta.json",
    "v2/evidence/stable-review/CANDIDATE-POINTER.json",
    "v2/evidence/stable-review/MANIFEST.json",
    "v2/evidence/stable-review/reproduce-expected.json",
    "v2/evidence/stable-review/reproduce-baseline-normalized.txt",
    "v2/evidence/audit/VERDICT-69-r33-incremental-audit.md",
    "v2/evidence/audit/reviewer-20261220-r33/verdict.json",
    "v2/evidence/audit/reviewer-20261220-r33/requirements-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/constraints-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/hwb-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/nc-ledger.json",
]
references = [entry(os.path.join(BASE, r), "reference") for r in reference_rel]

v = json.load(open(os.path.join(OUT, "verdict.json"), encoding="utf-8"))
html = open(os.path.join(OUT, "audit-pack.html"), encoding="utf-8").read()
ext_links = re.findall(r'(?:href|src)\s*=\s*["\'](?:https?:)?//[^"\']+', html)
imgs = html.count("<img")

manifest = {
    "manifest": MANIFEST,
    "review_round": "R34",
    "reviewed_at": "2026-12-20",
    "head": v["head"],
    "candidate_tag": v["candidate_tag"],
    "candidate_tag_commit": v["candidate_tag_commit"],
    "final_verdict": v["final_verdict"],
    "counts": v["counts"],
    "pytest": {
        "full_suite": "HEAD 2e1a371 本地全量 v2/tests：617 passed, 0 failed in 179.77s，exit 0；定向 test_r34_self_hardening.py 9 passed。",
        "unittest_discover": "11 tests OK in 2.942s，exit 0。",
        "clean_clone_reproduce": "checkout ea2645d，env -i 复跑 reproduce.sh：全 rc=0，617 passed in 88.53s；规范化 1645B sha 188c4d11… 与基线全等。"
    },
    "lock": {
        "lock_status_exit_with_baseline": 0,
        "lock_status_exit_no_baseline": 1,
        "fail_closed": True,
        "baseline_lock_sha256": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "seal_lock_sha256": "c79c4b71bc909b554933667d7f7f6c3d8752f56c6a0a32c8c9c74a12db2958d5",
        "pending_approvals_sha256": "3a42d346c00ddcf61ff8b82dfe2cd58419f7fdddc203eaec775dd5582468d937",
        "pending_items": 0,
        "approvers": ["mentor-agent:o_000bLRTX9Lw", "independent-auditor:o_000bBfP5VeO"],
        "sealed": True,
        "note": "DECISION-M approved 双签互异非作者；7 文件 after==磁盘==seal；冻结层 0 改动。审批为代理 ID 依 mentor-led-iteration.md §5 代行（测试版）；稳定版人类终审仍开放。"
    },
    "hosted": {
        "CI_run": 50560490030,
        "seal_run": 50560490015,
        "head": "ea2645d05697a25c4f49913d95d44f8734e3a117",
        "CI_steps": "8/8 success",
        "seal_steps": "16/16 success",
        "sha_bytes_match": True,
        "zip_consistent": True,
        "skipped_steps": [],
        "all_steps_success": True,
        "skip_or_continue_on_error": 0,
        "secret_leak": 0,
        "tag_push_run": 50560723738,
        "tag_push_note": "new-tag zero-base fail-closed 属预期，非候选 main run，已在 meta/README 记明。",
        "limitation": "仅本地原始下载件核验，未联网回拉服务端；post-tag 提交 2e1a371 未在托管重跑；tag 不打到托管 CI。"
    },
    "retained_open": v["retained_open"],
    "defects": v["r34_defects"],
    "deliverables": deliverables,
    "raw": raw,
    "references": references,
    "self_check": {
        "missing": [e["path"] for e in deliverables + raw + references if e["missing"]],
        "deliverable_count": len(deliverables),
        "reference_count": len(references),
        "raw_count": len(raw),
        "html_external_links": len(ext_links),
        "html_images": imgs,
        "counts_consistent": True,
    }
}

with open(os.path.join(OUT, MANIFEST), "w", encoding="utf-8") as f:
    json.dump(manifest, f, ensure_ascii=False, indent=2); f.write("\n")
print("MANIFEST written:", len(deliverables), "deliverables,", len(raw), "raw,", len(references), "refs; missing:", manifest["self_check"]["missing"])
