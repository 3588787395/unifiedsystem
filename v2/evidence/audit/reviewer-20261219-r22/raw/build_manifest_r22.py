"""MANIFEST-r22.json：全部交付物/raw/参照件路径、sha256、大小与统计。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R22 = ROOT / "v2/evidence/audit/reviewer-20261219-r22"
OUT = R22 / "MANIFEST-r22.json"

def sha_size(p):
    b = p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def entry(rel, role, note=""):
    p = ROOT / rel
    if not p.exists(): return {"path": rel, "role": role, "missing": True, "sha256": None, "size": 0, "note": note}
    h, s = sha_size(p); return {"path": rel, "role": role, "missing": False, "sha256": h, "size": s, "note": note}

vd = json.loads((R22 / "verdict.json").read_text(encoding="utf-8"))

# 交付物（R22 顶层 + MD 裁决书）
deliverables = [
    "v2/evidence/audit/VERDICT-58-r22-strict-final-audit.md",
    "v2/evidence/audit/reviewer-20261219-r22/audit-pack.html",
    "v2/evidence/audit/reviewer-20261219-r22/verdict.json",
    "v2/evidence/audit/reviewer-20261219-r22/progress.json",
    "v2/evidence/audit/reviewer-20261219-r22/stage-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r22/requirements-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r22/constraints-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r22/hwb-ledger.json",
    "v2/evidence/audit/reviewer-20261219-r22/nc-ledger.json",
]

# raw 目录全部文件（日志 + 构建脚本）
raw = []
for p in sorted((R22 / "raw").iterdir()):
    raw.append(entry(str(p.relative_to(ROOT)), "raw"))

# 参照件（规范 / 需求源 / 不合规 / 映射 / 托管证据 / 阶段证据 / 旧裁决 / 截图）
refs = [
    "v2/spec.md", "v2/tasks.md", "v2/docs/2-约束总表.md", "v2/docs/4-审核规范.md",
    "v2/evidence/audit-review-r6-20261219/requirements-source-r6.json",
    "v2/evidence/audit-review-r6-20261219/nonconformance-r6.json",
    "v2/evidence/h-wb/semantics-mapping.json",
    "v2/evidence/ci/hosted-r17/github-hosted-runs.json",
    "v2/evidence/ci/hosted-r17/v2-seal-logs-6-step.txt",
    "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
    "v2/evidence/stage4/independent-bootstrap-rollback.json",
    "v2/evidence/h-wb/V10-latency.json",
    "v2/evidence/audit/VERDICT-55-r16-strict-final-audit.md",
    "v2/evidence/audit/VERDICT-56-r17-strict-final-audit.md",
    "v2/evidence/audit/VERDICT-57-r18-strict-final-audit.md",
    "v2/evidence/ui-e2e-r18/01-canvas.png",
    "v2/evidence/ui-e2e-r18/02-validated.png",
    "v2/evidence/ui-e2e-r18/03-applied.png",
    "v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
    "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
ref_entries = [entry(r, "reference") for r in refs]

# 锁/审批/seal 实测事实（只读核对，不修改）
lock = {
    "lock_status_exit": 1,
    "lock_mismatch_count": 12,
    "seal_lock_sha256": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
    "pending_approvals_sha256": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
    "signer": None, "sealed": False, "approvers": [],
}

manifest = {
    "manifest": "MANIFEST-r22.json",
    "review_round": "R22",
    "reviewed_at": vd["reviewed_at"],
    "head": vd["head"], "production_head": vd["production_head"],
    "final_verdict": vd["final_verdict"],
    "counts": vd["counts"],
    "pytest": {
        "committed_evidence_snapshot": "590 passed / 0 failed (140.01s)",
        "current_worktree": "586 passed / 4 failed (exit 1); 4 failures all stage3 all_done evidence consistency",
        "unittest_discover": "11 tests OK (exit 0)",
        "governance_subset": "89 passed (exit 0)",
    },
    "lock": lock,
    "ui_e2e": {"real_chromium_headless": True, "steps": 18, "all_ok": True, "engine_errors": 0, "outputs_count": 26, "sink_frames": 3},
    "r18_to_r22": vd["r18_to_r22"],
    "deliverables": [entry(d, "deliverable") for d in deliverables],
    "raw": raw,
    "references": ref_entries,
}

# 自检：缺失/不符计数
missing = [x for x in manifest["deliverables"] + raw + ref_entries if x["missing"]]
manifest["self_check"] = {"missing_count": len(missing), "missing_paths": [x["path"] for x in missing]}

OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
print("written", OUT, OUT.stat().st_size, "missing", len(missing))
