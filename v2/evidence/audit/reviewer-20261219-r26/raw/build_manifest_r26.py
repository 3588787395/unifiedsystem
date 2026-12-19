"""MANIFEST-r26.json：全部交付物/raw/参照件路径、sha256、大小与统计。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R26 = ROOT / "v2/evidence/audit/reviewer-20261219-r26"
OUT = R26 / "MANIFEST-r26.json"

def sha_size(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def entry(rel, role, note=""):
    p=ROOT/rel
    if not p.exists(): return {"path":rel,"role":role,"missing":True,"sha256":None,"size":0,"note":note}
    h,s=sha_size(p); return {"path":rel,"role":role,"missing":False,"sha256":h,"size":s,"note":note}

vd=json.loads((R26/"verdict.json").read_text(encoding="utf-8"))

deliverables=[
 "v2/evidence/audit/VERDICT-62-r26-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261219-r26/audit-pack.html",
 "v2/evidence/audit/reviewer-20261219-r26/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r26/progress.json",
 "v2/evidence/audit/reviewer-20261219-r26/stage-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r26/requirements-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r26/constraints-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r26/hwb-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r26/nc-ledger.json",
]
raw=[entry(str(p.relative_to(ROOT)),"raw") for p in sorted((R26/"raw").rglob("*")) if p.is_file()]

refs=[
 "v2/spec.md","v2/tasks.md","v2/docs/2-约束总表.md","v2/docs/4-审核规范.md","v2/specs/mentor-led-iteration.md",
 "v2/evidence/r25/r25-summary.json",
 "v2/evidence/r25/hosted/hosted-evidence-meta.json",
 "v2/evidence/r25/hosted/CI-run.json","v2/evidence/r25/hosted/CI-jobs.json",
 "v2/evidence/r25/hosted/CI-job-155782789762.log",
 "v2/evidence/r25/hosted/CI-run-50487544143-selected-logs.zip",
 "v2/evidence/r25/hosted/v2-seal-run.json","v2/evidence/r25/hosted/v2-seal-jobs.json",
 "v2/evidence/r25/hosted/v2-seal-job-155782789778.log",
 "v2/evidence/r25/hosted/v2-seal-run-50487544188-selected-logs.zip",
 "v2/evidence/p2-e/golden-vectors.json","v2/evidence/p2-e/independent-oracle.json","v2/tools/independent_oracle.py",
 "v2/evidence/p2-e/second-oracle/report.json","v2/evidence/p2-e/second-oracle/expected.json",
 "v2/evidence/p2-e/second-oracle/actual_run1.json","v2/evidence/p2-e/second-oracle/actual_run2.json",
 "v2/evidence/p2-e/second-oracle/second_oracle.py","v2/evidence/p2-e/second-oracle/subject_runner.py",
 "v2/evidence/p2-e/second-oracle/compare.py","v2/evidence/p2-e/second-oracle/t28_sequence.py",
 "v2/evidence/p2-e/second-oracle/R25-FIX.md","v2/evidence/p2-e/second-oracle/README.md",
 "v2/evidence/audit/T2-8-handwritten-vs-generated.json",
 "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
 "v2/evidence/stage4/independent-bootstrap-rollback.json",
 "v2/evidence/h-wb/V10-latency.json",
 "v2/evidence/audit/VERDICT-55-r16-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-56-r17-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-57-r18-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-58-r22-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-59-r23-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-60-r24-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-61-r25-strict-final-audit.md",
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
 "manifest":"MANIFEST-r26.json","review_round":"R26","reviewed_at":vd["reviewed_at"],
 "head":vd["head"],"production_head":vd["production_head"],
 "final_verdict":vd["final_verdict"],"counts":vd["counts"],
 "pytest":{"full_suite":"597 passed in 223.41s (exit 0)；R26 本地全量复跑",
            "governance":"126 passed (exit 0)","unittest_discover":"11 tests OK (exit 0)；托管 seal step9 桥接 Ran 11 tests"},
 "lock":lock,
 "ui_e2e":{"real_chromium_headless":True,"steps":18,"all_ok":True,"engine_errors":0,"outputs_count":26,
           "note":"R26 未重跑 Chromium；证据沿用 R24/R25 留存件。"},
 "hosted_p2c":{"ci_run":50487544143,"seal_run":50487544188,"head":"b4f4899713bcbee499bf8914112d67649bb89431",
   "ci_steps":8,"seal_steps":16,"all_success":True,"raw_evidence_local":True,
   "note":"本地原始下载件核验通过；未联网回拉服务端；托管 run head 为 b4f4899，HEAD 4a095d8 未在托管重跑。"},
 "oracle_p2e":{"tool":"v2/evidence/p2-e/second-oracle/second_oracle.py","doc_derived":True,
   "rerun":{"consistent_total":13,"semantic_deviating":[],"supplementary_total":2,"supplementary_deviating":[],
            "determinism_all_equal":True,"expected_sha256":"9abab65d01569dc3ece8e98a23cfedcfda2676ba2d7ac9b76db9390f0b43a2ff"},
   "independence":"第二 oracle 为同项目 mentor-agent 内部参照，未达规范“独立第三方实现或外部黄金向量”门槛；作者兼审批人；非可推导行为体缺黄金数值向量；README 口径与 report.json 不一致。"},
 "r25_to_r26":vd["r25_to_r26"],
 "deliverables":[entry(d,"deliverable") for d in deliverables],
 "raw":raw,"references":ref_entries,
}
missing=[x for x in manifest["deliverables"]+raw+ref_entries if x["missing"]]
manifest["self_check"]={"missing_count":len(missing),"missing_paths":[x["path"] for x in missing]}

OUT.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("written",OUT,OUT.stat().st_size,"missing",len(missing))
