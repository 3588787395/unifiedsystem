"""MANIFEST-r23.json：全部交付物/raw/参照件路径、sha256、大小与统计。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R23 = ROOT / "v2/evidence/audit/reviewer-20261219-r23"
OUT = R23 / "MANIFEST-r23.json"

def sha_size(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def entry(rel, role, note=""):
    p=ROOT/rel
    if not p.exists(): return {"path":rel,"role":role,"missing":True,"sha256":None,"size":0,"note":note}
    h,s=sha_size(p); return {"path":rel,"role":role,"missing":False,"sha256":h,"size":s,"note":note}

vd=json.loads((R23/"verdict.json").read_text(encoding="utf-8"))

deliverables=[
 "v2/evidence/audit/VERDICT-59-r23-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261219-r23/audit-pack.html",
 "v2/evidence/audit/reviewer-20261219-r23/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r23/progress.json",
 "v2/evidence/audit/reviewer-20261219-r23/stage-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r23/requirements-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r23/constraints-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r23/hwb-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r23/nc-ledger.json",
]
raw=[entry(str(p.relative_to(ROOT)),"raw") for p in sorted((R23/"raw").iterdir())]

refs=[
 "v2/spec.md","v2/tasks.md","v2/docs/2-约束总表.md","v2/docs/4-审核规范.md",
 "v2/evidence/audit-review-r6-20261219/requirements-source-r6.json",
 "v2/evidence/audit-review-r6-20261219/nonconformance-r6.json",
 "v2/evidence/h-wb/semantics-mapping.json",
 "v2/evidence/ci/hosted-r17/github-hosted-runs.json",
 "v2/evidence/ci/hosted-r17/v2-seal-logs-6-step.txt",
 "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
 "v2/evidence/stage4/independent-bootstrap-rollback.json",
 "v2/evidence/h-wb/V10-latency.json",
 "v2/evidence/static/static-audit.json",
 "v2/evidence/m5/meta-diff-zero.json",
 "v2/evidence/progress/c4-sla.json",
 "v2/evidence/t1/test-body.json",
 "v2/evidence/audit/VERDICT-55-r16-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-56-r17-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-57-r18-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-58-r22-strict-final-audit.md",
 "v2/evidence/ui-e2e-r18/01-canvas.png","v2/evidence/ui-e2e-r18/02-validated.png",
 "v2/evidence/ui-e2e-r18/03-applied.png","v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
ref_entries=[entry(r,"reference") for r in refs]

lock={
 "lock_status_exit":1,"lock_mismatch_count":12,
 "seal_lock_sha256":"6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
 "pending_approvals_sha256":"3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
 "signer":None,"sealed":False,"approvers":[],
}

manifest={
 "manifest":"MANIFEST-r23.json","review_round":"R23","reviewed_at":vd["reviewed_at"],
 "head":vd["head"],"production_head":vd["production_head"],
 "final_verdict":vd["final_verdict"],"counts":vd["counts"],
 "pytest":{"full_suite":"595 passed / 1 failed (exit 1)；唯一失败 designer_api 端口绑定冲突，隔离复跑 3 passed；R22 四项 stage3 all_done 失败已恢复",
            "governance":"126 passed (exit 0)","unittest_discover":"11 tests OK (exit 0)"},
 "lock":lock,
 "ui_e2e":{"real_chromium_headless":True,"steps":18,"all_ok":True,"engine_errors":0,"outputs_count":26,"sink_frames":3},
 "r22_to_r23":vd["r22_to_r23"],
 "deliverables":[entry(d,"deliverable") for d in deliverables],
 "raw":raw,"references":ref_entries,
}
missing=[x for x in manifest["deliverables"]+raw+ref_entries if x["missing"]]
manifest["self_check"]={"missing_count":len(missing),"missing_paths":[x["path"] for x in missing]}

OUT.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("written",OUT,OUT.stat().st_size,"missing",len(missing))
