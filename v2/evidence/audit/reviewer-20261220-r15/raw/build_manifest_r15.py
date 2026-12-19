# -*- coding: utf-8 -*-
"""生成 R15 MANIFEST：路径 + sha256 + 大小 + 实测摘要。哈希全部现算。"""
import json, hashlib, subprocess
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
R12 = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
R15 = ROOT / "v2/evidence/audit/reviewer-20261220-r15"
RAW = R15 / "raw"

def sha(p):
    h = hashlib.sha256(); h.update(Path(p).read_bytes()); return h.hexdigest()
def entry(p, role, kind):
    b = Path(p).read_bytes()
    return {"path": str(p), "sha256": hashlib.sha256(b).hexdigest(),
            "bytes": len(b), "role": role, "kind": kind}

HEAD = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                      capture_output=True, text=True).stdout.strip()
assert HEAD == "f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57", HEAD

AUD = ROOT / "v2/evidence/audit"
deliverables = [
    entry(AUD / "VERDICT-54-r12-full-audit.md", "裁决原件（R15 Addendum 追加）", "deliverable"),
    entry(R12 / "verdict.json", "结构化裁决台账（r15 记录块）", "deliverable"),
    entry(R12 / "progress.json", "进度台账（r15 记录块）", "deliverable"),
    entry(R12 / "stage-ledger.json", "阶段台账（R15 边界备注）", "deliverable"),
    entry(R12 / "audit-pack.html", "自包含 HTML 审核包（R15 增量，3 张内嵌截图，终审区未签）", "deliverable"),
    entry(R12 / "build_html_pack.py", "HTML 审核包生成脚本（R15 增量更新）", "deliverable"),
]

raw_files = []
for p in sorted(RAW.rglob("*")):
    if p.is_file():
        raw_files.append(entry(p, "R15 原始证据/脚本/基线备份", "raw"))

# 参考证据（本地只读，记录路径+哈希）
ref = [
    entry(ROOT / "v2/evidence/ci/hosted-r14/github-hosted-runs.json", "托管 run 原始 JSON（R15 复核对象）", "reference"),
    entry(ROOT / "v2/evidence/ci/hosted-r14/v2-seal-50435184261-logs.zip", "v2-seal 失败步骤日志 zip", "reference"),
    entry(ROOT / "v2/evidence/r12/R12-REWORK-REPORT.md", "R12 重做报告（R15 增补）", "reference"),
    entry(ROOT / "v2/spec.md", "规范 spec（§13.12）", "reference"),
    entry(ROOT / "v2/docs/4-审核规范.md", "审核规范（§13.12）", "reference"),
    entry(ROOT / "v2/evidence/audit/HUMAN-APPROVAL-REQUEST-R14.md", "人类审批待办清单（未签）", "reference"),
    entry(ROOT / "v2/locks/seal.lock.json", "锁文件（只读核对）", "reference"),
    entry(ROOT / "v2/locks/PENDING-APPROVALS.json", "待审批单（只读核对）", "reference"),
    entry(ROOT / "v2/evidence/audit/VERDICT-52-full-requirements-audit.md", "历史裁决 VERDICT-52（只读）", "reference"),
    entry(ROOT / "v2/evidence/audit/VERDICT-53-r11-full-audit.md", "历史裁决 VERDICT-53（只读）", "reference"),
]
seal_dir = ROOT / "v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS"
for p in sorted(seal_dir.rglob("*")):
    if p.is_file():
        ref.append(entry(p, "既有封存归档（只读，未改）", "reference"))

manifest = {
    "manifest_id": "MANIFEST-r15",
    "reviewed_at": "2026-12-20",
    "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
    "round": "R15 增量复审（VERDICT-54 P2-c 托管 CI 实跑）",
    "head": HEAD,
    "measured": {
        "github_hosted_triggered": True,
        "head_sha": HEAD,
        "runs": [
            {"id": 50435184243, "name": "CI", "job": "verify", "conclusion": "success",
             "html_url": "https://github.com/3588787395/unifiedsystem/actions/runs/50435184243"},
            {"id": 50435184261, "name": "v2-seal", "job": "seal", "conclusion": "failure",
             "failed_step": "第 6 步 结界锁校验（含待审批检查 + 锁差量须被批准）",
             "exit": 1,
             "skipped_steps": ["loc", "pytest", "分层+先测门禁", "CI R1–R7", "stage3", "stage4"],
             "html_url": "https://github.com/3588787395/unifiedsystem/actions/runs/50435184261"}
        ],
        "lock_status": "exit 1, LOCK_MISMATCH 12",
        "lock_deltas": [
            "meta/meta/assemble.py", "meta/meta/canvas.py", "meta/meta/codegen.py (新增)",
            "meta/meta/meta_body.py", "formation/seal/formation.py", "terminal/terminal/server.py",
            "terminal/terminal/static/design-view.css (新增)", "terminal/terminal/static/design-view.js (新增)",
            "terminal/terminal/static/index.html", "terminal/terminal/static/terminal.js",
            "terminal/terminal/static/workbench.css (新增)", "terminal/terminal/static/workbench.js (新增)"
        ],
        "hosted_vs_local_delta_match": True,
        "gate_bypass": "无 || true / continue-on-error / exit 0 放宽；lock 步骤直接 python v2/tools/lock.py；失败后后续步骤 skipped",
        "credential_scan": "无明文凭据；token/authorization/secret 引用均为 GitHub *** 红acted；无 ghp_/github_pat_/Bearer 明文；未写入凭据",
        "scope_limit": "仅核对本地原始 JSON/日志与当前仓库状态一致性；未联网复核 GitHub 服务端 run 记录；CI success 依据本地 JSON 记录"
    },
    "p2_c_verdict": "部分关闭：托管触发 + ci.yml CI 跑绿已取得真实托管证据；v2-seal 仍受 P0-1 阻断（第 6 步 lock 校验失败，后续托管步骤 skipped），不能称全部托管门禁绿。",
    "retained_after_r15": ["P0-1 人类治理事实（blocking）", "P2-c 部分关闭", "P2-e T2-8 独立性保留"],
    "final_verdict": "技术/规范复核有条件通过（证据级 CONDITIONAL PASS）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；最终验收未达成。",
    "deliverables": deliverables,
    "raw_files": raw_files,
    "reference_evidence": ref,
    "boundary_hashes": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-52": "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe",
        "VERDICT-53": "788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a",
        "R12_REWORK_REPORT": "855d1a787bdda241d9db4f0a93a9fa03252518943c53801beb2acf633beefddd",
        "SEALED_PROGRESS_tar_gz": "6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f",
        "SEAL-MANIFEST.json": "414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8",
        "ARCHIVE.sha256": "9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b",
        "RESTORE.md": "1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7"
    }
}

(R15 / "MANIFEST-r15.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("wrote MANIFEST-r15.json")
print("deliverables:", len(deliverables), "raw:", len(raw_files), "reference:", len(ref))
