"""MANIFEST-r27.json：全部交付物/raw/参照件路径、sha256、大小与统计。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R27 = ROOT / "v2/evidence/audit/reviewer-20261219-r27"
OUT = R27 / "MANIFEST-r27.json"

def sha_size(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def entry(rel, role, note=""):
    p=ROOT/rel
    if not p.exists(): return {"path":rel,"role":role,"missing":True,"sha256":None,"size":0,"note":note}
    h,s=sha_size(p); return {"path":rel,"role":role,"missing":False,"sha256":h,"size":s,"note":note}

vd=json.loads((R27/"verdict.json").read_text(encoding="utf-8"))

deliverables=[
 "v2/evidence/audit/VERDICT-63-r27-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261219-r27/audit-pack.html",
 "v2/evidence/audit/reviewer-20261219-r27/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r27/progress.json",
 "v2/evidence/audit/reviewer-20261219-r27/stage-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r27/requirements-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r27/constraints-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r27/hwb-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r27/nc-ledger.json",
]
raw=[entry(str(p.relative_to(ROOT)),"raw") for p in sorted((R27/"raw").rglob("*")) if p.is_file()]

refs=[
 "v2/spec.md","v2/tasks.md","v2/docs/2-约束总表.md","v2/docs/4-审核规范.md","v2/specs/mentor-led-iteration.md",
 "v2/evidence/r26/hosted/hosted-evidence-meta.json",
 "v2/evidence/r26/hosted/CI-run.json","v2/evidence/r26/hosted/CI-jobs.json",
 "v2/evidence/r26/hosted/CI-job-155793582117.log",
 "v2/evidence/r26/hosted/CI-run-50491058298-selected-logs.zip",
 "v2/evidence/r26/hosted/v2-seal-run.json","v2/evidence/r26/hosted/v2-seal-jobs.json",
 "v2/evidence/r26/hosted/v2-seal-job-155793582413.log",
 "v2/evidence/r26/hosted/v2-seal-run-50491058331-selected-logs.zip",
 "v2/evidence/p2-e/golden-vectors.json","v2/evidence/p2-e/independent-oracle.json","v2/tools/independent_oracle.py",
 "v2/evidence/p2-e/second-oracle/report.json","v2/evidence/p2-e/second-oracle/expected.json",
 "v2/evidence/p2-e/second-oracle/actual_run1.json","v2/evidence/p2-e/second-oracle/actual_run2.json",
 "v2/evidence/p2-e/second-oracle/actual_env_c.json",
 "v2/evidence/p2-e/second-oracle/cross_env_determinism.json",
 "v2/evidence/p2-e/second-oracle/second_oracle.py","v2/evidence/p2-e/second-oracle/subject_runner.py",
 "v2/evidence/p2-e/second-oracle/compare.py","v2/evidence/p2-e/second-oracle/t28_sequence.py",
 "v2/evidence/p2-e/second-oracle/R25-FIX.md","v2/evidence/p2-e/second-oracle/README.md",
 "v2/evidence/audit/T2-8-handwritten-vs-generated.json",
 "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
 "v2/evidence/stage4/independent-bootstrap-rollback.json",
 "v2/evidence/h-wb/V10-latency.json",
 "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json",
 "v2/evidence/ui-e2e-r18/01-canvas.png","v2/evidence/ui-e2e-r18/02-validated.png",
 "v2/evidence/ui-e2e-r18/03-applied.png","v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
 "v2/evidence/ui-e2e-r18/05-extended-controls.png","v2/evidence/ui-e2e-r18/06-canvas-after-delete.png",
 "v2/evidence/audit/VERDICT-55-r16-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-56-r17-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-57-r18-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-58-r22-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-59-r23-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-60-r24-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-61-r25-strict-final-audit.md",
 "v2/evidence/audit/VERDICT-62-r26-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
ref_entries=[entry(r,"reference") for r in refs]

lock={
 "lock_status_exit_with_baseline":"not_executable (基线文件 /tmp/base-lock-before-r24.json 本轮不存在，LOCK_OK 未能复证)",
 "lock_status_exit_no_baseline":1,"fail_closed":True,
 "seal_lock_sha256":sha_size(ROOT/"v2/locks/seal.lock.json")[0],
 "pending_approvals_sha256":sha_size(ROOT/"v2/locks/PENDING-APPROVALS.json")[0],
 "pending_items":0,
 "approvers":["mentor-agent:o_000bLRTX9Lw","independent-auditor:o_000bBfP5VeO"],
 "sealed":True,
 "note":"审批为代理 ID 依 mentor-led-iteration.md §5 代行（测试版）；稳定版人类终审仍开放；基线锁本轮不可复证。",
}

manifest={
 "manifest":"MANIFEST-r27.json","review_round":"R27","reviewed_at":vd["reviewed_at"],
 "head":vd["head"],"production_head":vd["production_head"],
 "final_verdict":vd["final_verdict"],"counts":vd["counts"],
 "pytest":{"full_suite":"597 passed in 190.36s (exit 0)；R27 本地全量复跑",
            "governance":"126 passed (exit 0)","unittest_discover":"11 tests OK (exit 0)；托管 seal step9 桥接 Ran 11 tests"},
 "lock":lock,
 "ui_e2e":{"real_chromium_headless":True,"browser":"Playwright + /usr/local/bin/chromium","viewport":"1440x900",
           "steps":24,"all_ok":True,"engine_errors":0,"screenshots":6,
           "note":"R27 本轮重跑 24 步全 true、all_ok=true、engine_errors=[]；6 张 1440×900 截图。"},
 "hosted_p2c":{"ci_run":50491058298,"seal_run":50491058331,"head":"010d0376e8681f8c07d2d7627d28a92c346d526f",
   "ci_steps":8,"seal_steps":16,"all_success":True,"raw_evidence_local":True,
   "note":"本地原始下载件核验通过；未联网回拉服务端；托管 run head 为 010d037，HEAD f876eda 未在托管重跑。"},
 "oracle_p2e":{"tool":"v2/evidence/p2-e/second-oracle/second_oracle.py","doc_derived":True,
   "rerun":{"consistent_total":13,"semantic_deviating":[],"supplementary_total":2,"supplementary_deviating":[],
            "determinism_all_equal":True,"expected_sha256":"9abab65d01569dc3ece8e98a23cfedcfda2676ba2d7ac9b76db9390f0b43a2ff",
            "sink_sha256":"1e9302fecbacac7dd0c5a680c6ec78333cc542017e46577a11eddfbb0f07439f",
            "cross_env":"clean env -i + PYTHONHASHSEED=123，run1/envc traces/sink 字节一致 equal=true"},
   "independence":"第二 oracle 为同项目 mentor-agent 内部参照，未达规范“独立第三方实现或外部黄金向量”门槛；作者兼审批人；非可推导行为体缺黄金数值向量；空格 zero-event source 未核对。"},
 "r26_to_r27":vd["r26_to_r27"],
 "deliverables":[entry(d,"deliverable") for d in deliverables],
 "raw":raw,"references":ref_entries,
}
missing=[x for x in manifest["deliverables"]+raw+ref_entries if x["missing"]]
manifest["self_check"]={"missing_count":len(missing),"missing_paths":[x["path"] for x in missing]}

OUT.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
print("written",OUT,OUT.stat().st_size,"missing",len(missing))
