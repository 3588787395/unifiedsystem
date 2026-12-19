# -*- coding: utf-8 -*-
"""MANIFEST-r18.json：交付物/证据路径 + sha256 + 大小 + 关键计数。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R18 = AUD / "reviewer-20261220-r18"
RAW = R18 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def entry(p: Path) -> dict:
    rel = p.relative_to(ROOT).as_posix()
    return {"path": rel, "sha256": sha(p), "size": p.stat().st_size}

deliverable_names = [
 "verdict.json", "progress.json", "stage-ledger.json", "requirements-ledger.json",
 "nc-ledger.json", "constraints-ledger.json", "hwb-ledger.json", "audit-pack.html",
]
deliverables = [entry(R18 / n) for n in deliverable_names]
deliverables.append(entry(AUD / "VERDICT-57-r18-strict-final-audit.md"))

raw_files = [entry(p) for p in sorted(RAW.iterdir()) if p.is_file()]

ref_paths = [
 "v2/evidence/ci/hosted-r17/github-hosted-runs.json",
 "v2/evidence/ci/hosted-r17/v2-seal-50443001375-logs.zip",
 "v2/evidence/ci/hosted-r17/v2-seal-logs-6-step.txt",
 "v2/evidence/audit/T2-8-handwritten-vs-generated.json",
 "v2/evidence/h-wb/V10-latency.json",
 "v2/evidence/stage3/live-deploy/live-deploy-evidence.json",
 "v2/evidence/stage4/independent-bootstrap-rollback.json",
 "v2/evidence/stage4/T4-5-8-four-entry.json",
 "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json",
 "v2/evidence/ui-e2e-r18/01-canvas.png",
 "v2/evidence/ui-e2e-r18/02-validated.png",
 "v2/evidence/ui-e2e-r18/03-applied.png",
 "v2/evidence/ui-e2e-r18/04-canvas-after-apply.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
reference = [entry(ROOT / rp) for rp in ref_paths if (ROOT / rp).exists()]

v = json.loads((R18 / "verdict.json").read_text())

manifest = {
 "manifest_id": "MANIFEST-r18",
 "reviewed_at": "2026-12-20",
 "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
 "round": "R18 严格终审（VERDICT-57）",
 "head": v["head"], "head_parent": v["head_parent"],
 "production_head": v["production_head"],
 "production_head_parent": v["production_head_parent"],
 "head_grandparent": v["head_grandparent"],
 "method": "严格二元 pass/fail；独立复跑；不继承 R12–R17 宽松结论；逐条直接证据，证据不足即判不通过。",
 "final_verdict": "不通过",
 "final_verdict_label": "不通过 / 不合格",
 "counts": v["counts"],
 "measured": v["measured"],
 "open_items": [p["fact"] for p in v["p_items"] if p["verdict"] == "fail"],
 "deliverables": deliverables,
 "raw_files": raw_files,
 "reference_evidence": reference,
 "boundary_hashes": {
   "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
   "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
   "spec.md": "b9ca2abfe1dc06a251db5069c452af4e76b3ac7dad020d648d27cc9db528faf5",
 },
 "boundary_notes": [
   "未改生产实现/配置/锁/审批单/历史 VERDICT-42–56/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。",
   "整改生产提交 6d2f4a9 为 R18 浏览器 E2E 工作台、codegen 不回落手写注册表、静态约束测试；检出 HEAD 2d6de28 为审核文档/证据提交；git diff 48e38b1 HEAD -- v2/engine/ 与 git diff 6d2f4a9 HEAD -- v2/engine/ 均为空，引擎零改动。",
   "复核者未 revert/commit 他人改动；verify_artifacts 引擎基线 0 不一致；全量 574/0 针对当前已提交工作树复跑；工作树仅本 reviewer 审计包交付物/构建脚本被改写，无生产 untracked。",
 ],
 "raw_notes": {
   "pytest-full.log": "权威全量测试：574 passed / 0 failed, 195.28s（当前 HEAD 6d2f4a9）。",
   "governance.log": "治理测试 23 passed。",
   "unittest-discover.log": "unittest discover 10 tests OK。",
   "stage3-live-deploy.log": "100/100 live_effect_observed；85 event+15 sink；zero_unexpected=[]；six 全 100。",
   "stage4-independent.log": "20 子进程 L1/行为哈希全等；rollback_ok=true；rollback_tree_identical=true。",
   "t28-compare.log": "12/12 等价；discrimination_self_test 5/5；spec_oracle_ok=true。",
   "ui-e2e-browser.log": "真实 Chromium headless E2E 10 步全 true、errors=[]。",
   "static-r18.log": "5 passed：S5/V6/V7/V11 + loader 偏好生成用例。",
   "dirty-tree.log": "边界核对：HEAD 锚点、git status、引擎 diff 为空、复核者轨迹核对结论。",
 },
}
(R18 / "MANIFEST-r18.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("manifest written; deliverables", len(deliverables), "raw", len(raw_files), "ref", len(reference))
