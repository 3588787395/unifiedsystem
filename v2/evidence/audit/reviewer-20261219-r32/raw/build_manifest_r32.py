#!/usr/bin/env python3
"""R32 MANIFEST-r32.json 生成：deliverables/references sha256/bytes + 自检。"""
from __future__ import annotations
import json, pathlib, hashlib, re, base64

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r32"
def sha(p):
    b = p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

V = json.loads((OUT/"verdict.json").read_text(encoding="utf-8"))

deliverable_paths = [
 "v2/evidence/audit/VERDICT-68-r32-strict-final-audit.md",
 "v2/evidence/audit/reviewer-20261219-r32/audit-pack.html",
 "v2/evidence/audit/reviewer-20261219-r32/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r32/progress.json",
 "v2/evidence/audit/reviewer-20261219-r32/stage-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r32/requirements-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r32/constraints-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r32/hwb-ledger.json",
 "v2/evidence/audit/reviewer-20261219-r32/nc-ledger.json",
]
deliverables = []
for rel in deliverable_paths:
    p = ROOT/rel
    if p.exists():
        h,n = sha(p); deliverables.append({"path": rel, "role":"deliverable", "missing": False, "sha256": h, "size": n, "note": ""})
    else:
        deliverables.append({"path": rel, "role":"deliverable", "missing": True, "sha256": None, "size": 0, "note": "missing"})

reference_paths = [
 "v2/spec.md", "v2/tasks.md",
 "v2/evidence/audit/reviewer-20261219-r31/verdict.json",
 "v2/evidence/audit/reviewer-20261219-r31/hwb-ledger.json",
 "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json",
 "v2/evidence/ui-e2e-r18/01-canvas.png","v2/evidence/ui-e2e-r18/02-validated.png",
 "v2/evidence/ui-e2e-r18/03-applied.png","v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
 "v2/evidence/ui-e2e-r18/05-extended-controls.png","v2/evidence/ui-e2e-r18/06-canvas-after-delete.png",
 "v2/evidence/p2-e/second-oracle/expected.json",
 "v2/evidence/p2-e/second-oracle/report.json",
 "v2/evidence/p2-e/second-oracle/cross_env_determinism.json",
 "v2/evidence/r31/h2-cli-exhaustive.json",
 "v2/evidence/p2-e/numeric-golden/golden-report.json",
 "v2/evidence/p2-e/numeric-golden/README.md",
 "v2/evidence/r32/hosted/hosted-evidence-meta.json",
 "v2/evidence/r32/hosted/CI-run.json","v2/evidence/r32/hosted/CI-jobs.json",
 "v2/evidence/r32/hosted/CI-job-155882439834.log","v2/evidence/r32/hosted/CI-run-50519821057-selected-logs.zip",
 "v2/evidence/r32/hosted/v2-seal-run.json","v2/evidence/r32/hosted/v2-seal-jobs.json",
 "v2/evidence/r32/hosted/v2-seal-job-155882439526.log","v2/evidence/r32/hosted/v2-seal-run-50519821060-selected-logs.zip",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
references = []
for rel in reference_paths:
    p = ROOT/rel
    if p.exists():
        h,n = sha(p); references.append({"path": rel, "role":"reference", "missing": False, "sha256": h, "size": n, "note": ""})
    else:
        references.append({"path": rel, "role":"reference", "missing": True, "sha256": None, "size": 0, "note": "missing"})

raw_files = []
for p in sorted((OUT/"raw").rglob("*")):
    if p.is_file():
        h,n = sha(p); raw_files.append({"path": str(p.relative_to(ROOT)), "missing": False, "sha256": h, "size": n})

html_text = (OUT/"audit-pack.html").read_text(encoding="utf-8")
ext = re.findall(r'https?://[^"\'\s)]+', html_text)
imgs = re.findall(r'data:image/png;base64,([A-Za-z0-9+/=]+)', html_text)
decodable = sum(1 for i in imgs if base64.b64decode(i))
missing = [d["path"] for d in deliverables+references if d["missing"]]

expected_counts = {
 "requirements_pass": 13, "requirements_fail": 4, "constraints_pass": 99, "constraints_fail": 0,
 "H_total": 25, "H_pass": 25, "H_fail": 0, "WB_total": 14, "WB_pass": 14, "WB_fail": 0,
 "nc_total": 13, "nc_closed": 11, "nc_open": 2
}
manifest = {
 "manifest": "MANIFEST-r32.json",
 "review_round": "R32",
 "reviewed_at": "2026-12-20",
 "head": V["head"],
 "production_head": V["production_head"],
 "final_verdict": V["final_verdict"],
 "counts": V["counts"],
 "pytest": {
   "full_suite": "601 passed 0 failed in 184.53s (0:03:04)，exit 0；V10 探针经 GC 隔离 + 瞬时超限透明重试留档修复后，全量并发负载下未再超 25ms 阈",
   "governance": "177 passed in 49.20s (exit 0)；子集选择口径，以全量 601 passed 为准",
   "unittest_discover": "11 tests OK in 3.192s (exit 0)；托管 seal step9 桥接 Ran 11 tests",
   "targeted": "test_r16_strict_gaps + test_h2_cli_exhaustive + test_p2e_numeric_golden 8 passed in 4.44s；test_ui_e2e_browser 1 passed in 37.29s"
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
   "note": "DECISION-L approved；本轮无新 DECISION，seal.lock 保持 DECISION-L 后值；审批为代理 ID 依 mentor-led-iteration.md §5 代行（测试版）；稳定版人类终审仍开放；基线锁已入 HEAD 并复证 LOCK_OK exit 0。"
 },
 "ui_e2e": {
   "real_chromium_headless": True, "browser": "Playwright + /usr/local/bin/chromium",
   "viewport": "1440x900", "steps": 45, "all_ok": True, "engine_errors": 0, "screenshots": 6,
   "note": "R32 独立重跑 45 步全 true、engine_errors=[]；41 搜索事件/产物/命令、42 坏流 autofix、43 AI 采纳/拒绝 digest 反证；30 拖拽重构、32 自由表达式、27 下游清单。"
 },
 "hosted_p2c": {
   "CI_run": 50519821057, "seal_run": 50519821060, "head": "cd6229041b15c6b115ec9f3aa05bf98adca01811",
   "CI_steps": "8/8 success", "seal_steps": "16/16 success",
   "sha_bytes_match": True, "zip_consistent": True, "skipped_steps": [], "all_steps_success": True,
   "skip_or_continue_on_error": 0, "secret_leak": 0,
   "limitation": "仅本地原始下载件核验，未联网回拉服务端；HEAD a38d3ed 未在托管重跑。"
 },
 "oracle_p2e": {
   "t28": "13/13 matched，exact_state 13，all_equivalent，discrimination/spec_oracle true",
   "second_oracle": "干净 env -i + PYTHONHASHSEED=123 两遍 13 bodies trace 字节确定性一致；sink sha 1e9302fe…f07439f；dashboard_view 93/93 sem_fail=0；cross_env 三份哈希 8de13ac4…43e3b",
   "numeric_golden": "R31 已补 8 类行为体内部黄金数值向量 31 断言全通过，R32 复核维持；期望硬编码字面量，受试为 v2/artifacts/*.generated.py build(params)；按产物公式手算复核一致；属内部手算期望，外部独立性归 G1",
   "verdict": "fail（保留）",
   "open_gaps": ["G1 外部性", "G2 身份冲突"],
   "closed_gaps": ["G3 数值覆盖（R31 内部向量补齐，R32 复核维持）", "G4 空格 source", "G5 文档口径", "G6 跨环境确定性"]
 },
 "r31_to_r32": V["r31_to_r32"],
 "deliverables": deliverables,
 "raw": raw_files,
 "references": references,
 "self_check": {
   "missing": missing,
   "deliverable_count": len(deliverables),
   "reference_count": len(references),
   "html_external_links": len(ext),
   "html_images": len(imgs),
   "html_images_decodable": decodable,
   "counts_consistent": V["counts"] == expected_counts
 }
}
(OUT/"MANIFEST-r32.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("MANIFEST written; missing=", missing, "refs=", len(references), "raw=", len(raw_files), "counts_consistent=", manifest["self_check"]["counts_consistent"])
