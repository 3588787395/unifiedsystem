"""MANIFEST-r25.json：全部交付物/raw/参照件路径、sha256、大小与统计。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R25 = ROOT / "v2/evidence/audit/reviewer-20261219-r25"
OUT = R25 / "MANIFEST-r25.json"

def sha_size(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def entry(rel, role, note=""):
    p=ROOT/rel
    if not p.exists(): return {"path":rel,"role":role,"missing":True,"sha256":None,"size":0,"note":note}
    h,s=sha_size(p); return {"path":rel,"role":role,"missing":False,"sha256":h,"size":s,"note":note}

vd=json.loads((R25/"verdict.json").read_text(encoding="utf-8"))

deliverables=[
 "v2/evidence/audit/VERDICT-61-r25-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261219-r25/audit-pack.html",
 "v2/evidence/audit/reviewer-20261219-r25/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r25/progress.json",
 "v2/evidence/audit/reviewer-20261219-r25/stage-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r25/requirements-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r25/constraints-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r25/hwb-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r25/nc-ledger.json",
]
raw=[entry(str(p.relative_to(ROOT)),"raw") for p in sorted((R25/"raw").iterdir())]

refs=[
 "v2/spec.md","v2/tasks.md","v2/docs/2-约束总表.md","v2/docs/4-审核规范.md","v2/specs/mentor-led-iteration.md",
 "v2/evidence/r24/r24-summary.json",
 "v2/evidence/r24/hosted/hosted-evidence-meta.json",
 "v2/evidence/r24/hosted/CI-run.json","v2/evidence/r24/hosted/CI-jobs.json",
 "v2/evidence/r24/hosted/CI-job-155770711291.log",
 "v2/evidence/r24/hosted/CI-run-50483580649-selected-logs.zip",
 "v2/evidence/r24/hosted/v2-seal-run.json","v2/evidence/r24/hosted/v2-seal-jobs.json",
 "v2/evidence/r24/hosted/v2-seal-job-155770711386.log",
 "v2/evidence/r24/hosted/v2-seal-run-50483580629-selected-logs.zip",
 "v2/evidence/p2-e/golden-vectors.json","v2/evidence/p2-e/independent-oracle.json","v2/tools/independent_oracle.py",
 "v2/evidence/p2-e/second-oracle/report.json","v2/evidence/p2-e/second-oracle/expected.json",
 "v2/evidence/p2-e/second-oracle/actual_run1.json","v2/evidence/p2-e/second-oracle/actual_run2.json",
 "v2/evidence/p2-e/second-oracle/second_oracle.py","v2/evidence/p2-e/second-oracle/subject_runner.py",
 "v2/evidence/p2-e/second-oracle/compare.py","v2/evidence/p2-e/second-oracle/t28_sequence.py",
 "v2/evidence/ci/hosted-r17/github-hosted-runs.json",
 "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
 "v2/evidence/stage4/independent-bootstrap-rollback.json",
 "v2/evidence/h-wb/V10-latency.json",
 "v2/evidence/static/static-audit.json","v2/evidence/m5/meta-diff-zero.json",
 "v2/evidence/progress/c4-sla.json","v2/evidence/t1/test-body.json",
 "v2/evidence/audit/VERDICT-55-r16-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-56-r17-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-57-r18-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-58-r22-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-59-r23-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-60-r24-strict-final-audit.md",
 "v2/evidence/ui-e2e-r18/01-canvas.png","v2/evidence/ui-e2e-r18/02-validated.png",
 "v2/evidence/ui-e2e-r18/03-applied.png","v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
ref_entries=[entry(r,"reference") for r in refs]

lock={
 "lock_status_exit_with_baseline":0,"lock_status_exit_no_baseline":1,"fail_closed":True,
 "seal_lock_sha256":sha_size(ROOT/"v2/locks/seal.lock.json")[0],
 "pending_approvals_sha256":sha_size(ROOT/"v2/locks/PENDING-APPROVALS.json")[0],
 "pending_items":0,
 "approvers":["mentor-agent:o_000bLRTX9Lw","independent-auditor:o_000bBfP5VeO"],
 "sealed":True,
 "note":"审批为代理 ID 依 mentor-led-iteration.md §5 代行（测试版）；稳定版人类终审仍开放。",
}

manifest={
 "manifest":"MANIFEST-r25.json","review_round":"R25","reviewed_at":vd["reviewed_at"],
 "head":vd["head"],"production_head":vd["production_head"],
 "final_verdict":vd["final_verdict"],"counts":vd["counts"],
 "pytest":{"full_suite":"597 passed in 217.33s (exit 0)；R25 未重跑重型套件，沿用 R24 本地复跑结论",
            "governance":"126 passed (exit 0)","unittest_discover":"11 tests OK (exit 0)；托管 seal step9 桥接 Ran 11 tests"},
 "lock":lock,
 "ui_e2e":{"real_chromium_headless":True,"steps":18,"all_ok":True,"engine_errors":0,"outputs_count":26},
 "hosted_p2c":{"ci_run":50483580649,"seal_run":50483580629,"head":"7dd77b26ad0b2747c62ae807cecda0cde4839278",
   "ci_steps":8,"seal_steps":16,"all_success":True,"raw_evidence_local":True,
   "note":"本地原始下载件核验通过；未联网回拉服务端；托管 run head 为 7dd77b2，67414f9 未在托管重跑；r24-summary 自述 50483202625/50483202584 两轮无本地原始件。"},
 "oracle_p2e":{"tool":"v2/tools/independent_oracle.py","stdlib_only":True,"generated_count":15,"mutation_detected":True,
   "independence":"黄金向量为同作者当前输出字节快照，非外部第三方参照；只证字节稳定，不证语义正确。"},
 "r24_to_r25":vd["r24_to_r25"],
 "deliverables":[entry(d,"deliverable") for d in deliverables],
 "raw":raw,"references":ref_entries,
}
missing=[x for x in manifest["deliverables"]+raw+ref_entries if x["missing"]]
manifest["self_check"]={"missing_count":len(missing),"missing_paths":[x["path"] for x in missing]}

OUT.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("written",OUT,OUT.stat().st_size,"missing",len(missing))
