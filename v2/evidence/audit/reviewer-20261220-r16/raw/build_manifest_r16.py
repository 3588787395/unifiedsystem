# -*- coding: utf-8 -*-
"""MANIFEST-r16.json：交付物/证据路径 + sha256 + 大小 + 关键计数。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R16 = AUD / "reviewer-20261220-r16"
RAW = R16 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def entry(p: Path) -> dict:
    rel = p.relative_to(ROOT).as_posix()
    return {"path": rel, "sha256": sha(p), "size": p.stat().st_size}

# deliverables (MANIFEST 自身后补)
deliverable_names = [
 "verdict.json", "progress.json", "stage-ledger.json", "requirements-ledger.json",
 "nc-ledger.json", "constraints-ledger.json", "hwb-ledger.json", "audit-pack.html",
]
deliverables = [entry(R16 / n) for n in deliverable_names]
deliverables.append(entry(AUD / "VERDICT-55-r16-strict-final-audit.md"))

# raw evidence files
raw_files = [entry(p) for p in sorted(RAW.iterdir())]

# reference / read-only evidence
ref_paths = [
 "v2/evidence/audit/reviewer-20261220-r15/raw/hosted-runs.json",
 "v2/evidence/audit/reviewer-20261220-r15/raw/hosted-checks.log",
 "v2/evidence/audit/reviewer-20261220-r15/raw/credential-scan.log",
 "v2/evidence/audit/T2-8-handwritten-vs-generated.json",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png",
 "v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png",
]
reference = []
for rp in ref_paths:
    p = ROOT / rp
    if p.exists():
        reference.append(entry(p))

# load counts from verdict.json
v = json.loads((R16 / "verdict.json").read_text())

manifest = {
 "manifest_id": "MANIFEST-r16",
 "reviewed_at": "2026-12-20",
 "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
 "round": "R16 严格终审（VERDICT-55）",
 "head": v["head"], "head_parent": v["head_parent"],
 "method": "严格二元 pass/fail；独立复跑；不继承 R12–R15 宽松结论；证据不足即判不通过。",
 "final_verdict": "不通过",
 "final_verdict_label": "不通过 / 不合格",
 "counts": v["counts"],
 "measured": v["measured"],
 "open_items": [
   "P0-6/NC-08 结界上锁闭环未达成（lock exit1/12，三单 pending，approvers=[]，无 signer，seal 未执行）",
   "P2-c 托管 v2-seal 未关闭（step6 failure，7–12 skipped；未对 3fecdc6 重跑）",
   "P2-e T2-8 独立性保留未消除（外部独立实现/黄金向量未取得）",
 ],
 "deliverables": deliverables,
 "raw_files": raw_files,
 "reference_evidence": reference,
 "boundary_hashes": {
   "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
   "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
   "spec.md": "b9ca2abfe1dc06a251db5069c452af4e76b3ac7dad020d648d27cc9db528faf5",
 },
 "boundary_notes": [
   "未改生产实现/配置/锁/审批单/历史 VERDICT-42–54/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。",
   "HEAD 3fecdc6 移除被跟踪运行期 jsonl、新增 T2-8 工具/测试与审计证据；生产源码未改。",
 ],
 "raw_notes": {
   "pytest-full-after-fix.log": "权威全量测试：557 passed / 0 failed, 178.69s（修复后）。",
   "pytest-full.log": "历史留档：修复前 556 passed / 1 failed（test_runtime_outputs_are_not_tracked），不作为当前结论。",
   "failing-test-rerun.log": "历史留档：修复前失败用例复现记录，不作为当前结论。",
   "governance-after-fix.log": "治理测试修复后 23 passed。",
 },
}
(R16 / "MANIFEST-r16.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("manifest written; deliverables", len(deliverables), "raw", len(raw_files), "ref", len(reference))
