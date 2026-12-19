#!/usr/bin/env python3
"""R33 MANIFEST-r33.json：deliverables/raw/references sha256/bytes + 自检（missing=0）。"""
from __future__ import annotations
import json, pathlib, hashlib, re, base64

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r33"
V = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

def sha(p):
    b = p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

deliverable_paths = [
    "v2/evidence/audit/VERDICT-69-r33-incremental-audit.md",
    "v2/evidence/audit/reviewer-20261220-r33/audit-pack.html",
    "v2/evidence/audit/reviewer-20261220-r33/verdict.json",
    "v2/evidence/audit/reviewer-20261220-r33/progress.json",
    "v2/evidence/audit/reviewer-20261220-r33/stage-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/requirements-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/constraints-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/hwb-ledger.json",
    "v2/evidence/audit/reviewer-20261220-r33/nc-ledger.json",
]
deliverables = []
for rel in deliverable_paths:
    p = ROOT / rel
    if p.exists():
        h, n = sha(p); deliverables.append({"path": rel, "role": "deliverable", "missing": False, "sha256": h, "size": n, "note": ""})
    else:
        deliverables.append({"path": rel, "role": "deliverable", "missing": True, "sha256": None, "size": 0, "note": "missing"})

reference_paths = [
    "v2/evidence/audit/VERDICT-68-r32-strict-final-audit.md",
    "v2/evidence/audit/reviewer-20261219-r32/verdict.json",
    "v2/evidence/audit/reviewer-20261219-r32/progress.json",
    "v2/evidence/audit/reviewer-20261219-r32/stage-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r32/requirements-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r32/constraints-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r32/hwb-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r32/nc-ledger.json",
    "v2/evidence/r32/hosted/hosted-evidence-meta.json",
    "v2/evidence/r33/hosted/hosted-evidence-meta.json",
    "v2/evidence/r33/MANIFEST.json",
    "v2/evidence/r33/independence-check.json",
    "v2/specs/independence-policy.md",
    "v2/specs/reference-authors.json",
    "v2/specs/numeric-behavior-spec.md",
    "v2/evidence/p2-e/external-ref/EXTERNAL-REFERENCE-CONTRACT.md",
    "v2/evidence/p2-e/external-ref/external-verification.json",
    "v2/evidence/stable-review/MANIFEST.json",
    "v2/evidence/stable-review/CANDIDATE-POINTER.json",
    "v2/evidence/stable-review/reproduce-expected.json",
    "v2/evidence/stable-review/reproduce-baseline-normalized.txt",
    "v2/evidence/ui-e2e-r18/01-canvas.png", "v2/evidence/ui-e2e-r18/02-validated.png",
    "v2/evidence/ui-e2e-r18/03-applied.png", "v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
    "v2/evidence/ui-e2e-r18/05-extended-controls.png", "v2/evidence/ui-e2e-r18/06-canvas-after-delete.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
references = []
for rel in reference_paths:
    p = ROOT / rel
    if p.exists():
        h, n = sha(p); references.append({"path": rel, "role": "reference", "missing": False, "sha256": h, "size": n, "note": ""})
    else:
        references.append({"path": rel, "role": "reference", "missing": True, "sha256": None, "size": 0, "note": "missing"})

raw_files = []
for p in sorted((OUT / "raw").rglob("*")):
    if p.is_file():
        h, n = sha(p); raw_files.append({"path": str(p.relative_to(ROOT)), "missing": False, "sha256": h, "size": n})

html_text = (OUT / "audit-pack.html").read_text(encoding="utf-8")
ext = re.findall(r'https?://[^"\'\s)]+', html_text)
imgs = re.findall(r'data:image/png;base64,([A-Za-z0-9+/=]+)', html_text)
decodable = sum(1 for i in imgs if base64.b64decode(i))
missing = [d["path"] for d in deliverables + references if d["missing"]]

expected_counts = {
    "requirements_pass": 13, "requirements_fail": 4, "constraints_pass": 99, "constraints_fail": 0,
    "H_total": 25, "H_pass": 25, "H_fail": 0, "WB_total": 14, "WB_pass": 14, "WB_fail": 0,
    "nc_total": 13, "nc_closed": 11, "nc_open": 2
}
manifest = {
    "manifest": "MANIFEST-r33.json",
    "review_round": "R33",
    "reviewed_at": "2026-12-20",
    "head": V["head"],
    "candidate_tag": V["candidate_tag"],
    "candidate_tag_commit": V["candidate_tag_commit"],
    "production_head": V["production_head"],
    "final_verdict": V["final_verdict"],
    "counts": V["counts"],
    "pytest": {
        "full_suite": "R33b HEAD 4f529d5 本地全量：608 passed, 0 failed in 195.60s，exit 0；定向 test_r33_delivery_packets 3 passed、independence+external-ref 4 passed。对照 R33a（f07afcb）曾 607 passed/1 failed，唯一失败即 P0-C MANIFEST 交叉引用陈旧，已在 4f529d5 修复转绿。托管 seal 50550717722 在候选 9543048 记录 608 passed 116.70s。",
        "governance": "177 passed in 60.96s (exit 0)，R33a 记录；R33b 未单独复跑子集。",
        "unittest_discover": "11 tests OK in 3.354s (exit 0)，R33b。",
    },
    "lock": {
        "lock_status_exit_with_baseline": 0,
        "lock_status_exit_no_baseline": 1,
        "fail_closed": True,
        "baseline_lock_sha256": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "seal_lock_sha256": "c0cc178a1c15b62c808304829ed95ebca91e4f02acbdade5c4532961f6ad6542",
        "pending_approvals_sha256": "3a42d346c00ddcf61ff8b82dfe2cd58419f7fdddc203eaec775dd5582468d937",
        "pending_items": 0,
        "approvers": ["mentor-agent:o_000bLRTX9Lw", "independent-auditor:o_000bBfP5VeO"],
        "sealed": True,
        "note": "DECISION-L approved；本轮无新 DECISION，seal.lock 保持 DECISION-L 后值；审批为代理 ID 依 mentor-led-iteration.md §5 代行（测试版）；稳定版人类终审仍开放。"
    },
    "hosted_p0d": {
        "CI_run": 50550717740, "seal_run": 50550717722, "head": "954304846b4107322037f13c7371a5b2441692ed",
        "CI_steps": "8/8 success", "seal_steps": "16/16 success",
        "sha_bytes_match": True, "zip_consistent": True, "skipped_steps": [], "all_steps_success": True,
        "skip_or_continue_on_error": 0, "secret_leak": 0,
        "tag_push_run": 50550725381,
        "tag_push_note": "new-tag zero-base fail-closed 属预期，非候选 main run，已在 meta/README 记明。",
        "limitation": "仅本地原始下载件核验，未联网回拉服务端；托管 head 为 9543048，tag 后文档/证据修复提交 f07afcb/4f529d5 本身未在托管重跑；tag 不打到托管 CI。"
    },
    "r32_to_r33": V["r32_to_r33"],
    "deliverables": deliverables,
    "raw": raw_files,
    "references": references,
    "self_check": {
        "missing": missing,
        "deliverable_count": len(deliverables),
        "reference_count": len(references),
        "raw_count": len(raw_files),
        "html_external_links": len(ext),
        "html_images": len(imgs),
        "html_images_decodable": decodable,
        "counts_consistent": V["counts"] == expected_counts
    }
}
(OUT / "MANIFEST-r33.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("MANIFEST written; missing=", missing, "refs=", len(references), "raw=", len(raw_files), "counts_consistent=", manifest["self_check"]["counts_consistent"])
