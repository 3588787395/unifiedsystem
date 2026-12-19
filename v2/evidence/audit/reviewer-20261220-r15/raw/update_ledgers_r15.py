# -*- coding: utf-8 -*-
"""R15 台账增量更新：verdict.json / progress.json / stage-ledger.json。
只追加 r15 记录块，保留历史 r13/r14；不改动封存归档。"""
import json, hashlib, subprocess
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
LED = ROOT / "v2/evidence/audit/reviewer-20261220-r12"

def load(p): return json.loads(p.read_text(encoding="utf-8"))
def save(p, d): p.write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
def sha(p):
    h = hashlib.sha256()
    h.update(Path(p).read_bytes()); return h.hexdigest()

HEAD = "f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57"
assert subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"],
                      capture_output=True, text=True).stdout.strip() == HEAD

# ---------- verdict.json ----------
vd = load(LED / "verdict.json")

vd["reviewed_at"] = "2026-12-20"
vd["round"] = ("R12 + R13 + R14 + R15 Addendum (VERDICT-53 重做后独立复核；R13 收口 a/b/d/g；"
               "R14 收口 P2-f；R15 P2-c 部分关闭：托管触发/CI 绿已证实，v2-seal 受 P0-1 阻断)")
vd["head"] = HEAD
vd["verdict"] = ("技术/规范复核：有条件通过（证据级 CONDITIONAL PASS）。阶段2 恢复达标；阶段3 已具备启动条件且实测活部署 100/100；"
                 "阶段4 独立自举/真回滚证据达成；最终验收未达成——治理审批/锁 seal 未闭环（人类程序事实 P0-1），v2-seal 托管门禁仍被 P0-1 阻断，"
                 "T2-8 独立性保留（P2-e）未消除。R15：托管触发与 ci.yml CI 跑绿已取得真实托管证据，但 v2-seal 因 lock 校验失败（12 项 MISMATCH + 3 pending）fail-closed，"
                 "后续 loc/pytest/stage3/stage4 托管步骤 skipped，不能称全部托管门禁绿。技术判定不被人类审批 pending 替代，最终放行与治理封存须人类终审。")

vd["blocking_items"] = [
    "B1 (P0, 人类程序事实 / NC-08/REQ-04)：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。"
]

vd["open_items"] = [
    ("P2-c：部分关闭——托管触发 + `.github/workflows/ci.yml` 的 CI 跑绿已取得真实托管证据（github_hosted_triggered=true；"
     "CI run 50435184243 conclusion=success）；但 v2-seal run 50435184261 第 6 步 lock 校验失败（12 项 MISMATCH + 3 pending，P0-1），"
     "后续 loc/pytest/stage3/stage4 托管步骤 skipped；不能称全部托管门禁绿，v2-seal 待 P0-1 人类审批闭环、重封后重跑。"),
    ("P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；"
     "需独立第三方实现或外部黄金向量。")
]

vd["measured"]["lock_status"] = "exit 1, LOCK_MISMATCH 12（reviewer-20261220-r15/raw/lock-status.log；与托管 v2-seal 失败步骤日志 12 项一致）"
vd["measured"]["lock_pending"] = "三单 pending, approvers=[], 无 signer/approved_by；HUMAN-APPROVAL-REQUEST-R14.md 仅为待人类办理清单，未签非审批"
vd["measured"]["hosted_r15"] = (
    "github_hosted_triggered=true；head_sha=f5ded762…（与本地 HEAD 一致）。"
    "CI run 50435184243 / verify conclusion=success（unittest discover + 产物哈希校验 success）；"
    "v2-seal run 50435184261 / seal conclusion=failure，第 6 步「结界锁校验（含待审批检查 + 锁差量须被批准）」exit 1，"
    "第 7–12 步 loc/pytest/分层+先测门禁/CI R1–R7/stage3/stage4 均 skipped。"
)

# 边界哈希（未变项保留；R15 变更项更新实测）
vd["boundary_hashes"]["seal.lock.json"] = "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890"
vd["boundary_hashes"]["PENDING-APPROVALS.json"] = "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5"
vd["boundary_hashes"]["VERDICT-52"] = "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe"
vd["boundary_hashes"]["VERDICT-53"] = "788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a"
vd["boundary_hashes"]["R12_REWORK_REPORT"] = "855d1a787bdda241d9db4f0a93a9fa03252518943c53801beb2acf633beefddd"
vd["boundary_hashes"]["SEALED_PROGRESS_tar_gz"] = "6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f"
vd["boundary_hashes"]["SEAL-MANIFEST.json"] = "414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8"
vd["boundary_hashes"]["ARCHIVE.sha256"] = "9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b"
vd["boundary_hashes"]["RESTORE.md"] = "1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7"

# 证据哈希（更新 R15 变更文档 + 托管证据）
es = vd["evidence_sha256"]
es["R12-REWORK-REPORT.md"] = "855d1a787bdda241d9db4f0a93a9fa03252518943c53801beb2acf633beefddd"
es["spec.md"] = "0a4248edbb537519cafb87dcaef85177d413b8ad3add770dbd216227e1442a06"
es["4-审核规范.md"] = "0c06066edf5057a1e70b654ca38f0a9bad6bf9d8b125aa2f65fecfd6a24e90d9"
es["github-hosted-runs.json"] = sha(ROOT / "v2/evidence/ci/hosted-r14/github-hosted-runs.json")
es["v2-seal-50435184261-logs.zip"] = sha(ROOT / "v2/evidence/ci/hosted-r14/v2-seal-50435184261-logs.zip")
es["v2-seal.yml"] = "8a6dcb0e28be193385b65121f021f3a6a6758418560e0b8120e3c1a149da477e"
es["ci.yml"] = "34ddb565bdf457d9c697dbbe02063989b99d61a6634e0162b72a965241b3cce1"

deltas12 = [
    "meta/meta/assemble.py", "meta/meta/canvas.py", "meta/meta/codegen.py (新增)",
    "meta/meta/meta_body.py", "formation/seal/formation.py", "terminal/terminal/server.py",
    "terminal/terminal/static/design-view.css (新增)", "terminal/terminal/static/design-view.js (新增)",
    "terminal/terminal/static/index.html", "terminal/terminal/static/terminal.js",
    "terminal/terminal/static/workbench.css (新增)", "terminal/terminal/static/workbench.js (新增)",
]

vd["r15"] = {
    "reviewed_at": "2026-12-20",
    "round": "R15 (VERDICT-54 P2-c 托管 CI 实跑增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r15/raw/",
    "closed": [],
    "partial": [
        {"id": "P2-c",
         "verdict": "部分关闭（托管触发/CI 绿已证实；v2-seal 仍受 P0-1 阻断）",
         "evidence": ("本地托管原始 JSON/日志复核：CI run 50435184243 conclusion=success；v2-seal run 50435184261 conclusion=failure，"
                      "失败步骤为第 6 步 lock 校验。lock 门禁未被绕过/弱化；未代签、未 seal。")}
    ],
    "retained": [
        "P0-1 人类治理事实（lock exit1/12，三单 pending、approvers=[]、无 signer，seal 未执行）",
        "P2-c 部分关闭：托管触发/CI 绿已证实；v2-seal 仍受 P0-1 阻断，后续托管步骤 skipped",
        "P2-e T2-8 独立性保留"
    ],
    "checks": [
        "github-hosted-runs.json 完整结构：2 条 run；head_sha=f5ded7620a66f9c8dadc3f43eda941ff7e8c9a57，与 git rev-parse HEAD 实测一致；repo 3588787395/unifiedsystem；github_hosted_triggered=true。",
        "CI run 50435184243 / job verify conclusion=success：步骤 1–3、4 unittest discover、5 产物哈希校验、post 步骤均 success；html_url https://github.com/3588787395/unifiedsystem/actions/runs/50435184243。",
        "v2-seal run 50435184261 / job seal conclusion=failure：步骤 1–5 success，第 6 步「结界锁校验（含待审批检查 + 锁差量须被批准）」failure（exit 1）；第 7 行 loc、8 pytest、9 分层+先测门禁、10 CI R1–R7、11 stage3、12 stage4 均 skipped；post 步骤 24/25 success。html_url https://github.com/3588787395/unifiedsystem/actions/runs/50435184261。",
        "日志 zip sha256 84961a02f181c9e7224e2970bc72eac7a8f92bf566b9a03d845c8287a4c1326b，与 JSON logs.v2_seal_zip_sha256 一致；解压目录 10 个文件与 zip 清单一致；失败步骤日志 run id 50435184261、step 6 与 JSON 记录一致。",
        "托管失败步骤日志列出 12 项锁差量，与本地 `python3 v2/tools/lock.py status` 实测（exit 1、LOCK_MISMATCH 12）逐项一致：" + "；".join(deltas12) + "。",
        "门禁未绕过/弱化：workflow 与日志中无 `|| true`、continue-on-error、exit 0 放宽、skip 绕过；lock 步骤直接 `python v2/tools/lock.py`；失败后后续步骤 fail-closed skipped。",
        "凭据扫描：本地证据中 token/authorization/secret 引用均为 GitHub 红acted `***`（GITHUB_TOKEN Permissions、token: ***、AUTHORIZATION: basic ***）；无 ghp_/github_pat_/Bearer 明文；未在任何文件写入凭据。",
        "边界复核：seal.lock.json 6c42de22…ac22890、PENDING-APPROVALS.json 3acc7e6b…0deaf5 未变；三单 pending、approvers=[]、signer=None；VERDICT-52 7dde7ba8…、VERDICT-53 788fa82b… 未变；封存四件（tar.gz 6dbafc12…/SEAL-MANIFEST 414e661e…/ARCHIVE.sha256 9e343b22…/RESTORE.md 1da6cf09…）未变；v2/engine git status/diff 为空；HUMAN-APPROVAL-REQUEST-R14.md 仅待人类办理、未签。",
        "核查限制：仅核查本地原始 JSON/日志与当前仓库状态一致性；未联网复核 GitHub 服务端 run 记录；CI success 结论依据本地 JSON 记录，未能在服务端二次核验。"
    ],
    "measured": {
        "hosted_triggered": "true",
        "head_sha": HEAD,
        "runs": "CI 50435184243 success；v2-seal 50435184261 failure（step 6 lock，exit 1；后续 skipped）",
        "lock_status": "exit 1, LOCK_MISMATCH 12（与托管日志 12 项一致）",
        "lock_deltas": deltas12,
        "credential_scan": "无明文凭据；token/authorization 均为 *** 红acted",
        "scope_limit": "本地证据/仓库一致性核对；未联网复核服务端"
    },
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
    },
    "evidence_sha256_r15": {
        "github-hosted-runs.json": sha(ROOT / "v2/evidence/ci/hosted-r14/github-hosted-runs.json"),
        "v2-seal-50435184261-logs.zip": "84961a02f181c9e7224e2970bc72eac7a8f92bf566b9a03d845c8287a4c1326b",
        "spec.md": "0a4248edbb537519cafb87dcaef85177d413b8ad3add770dbd216227e1442a06",
        "4-审核规范.md": "0c06066edf5057a1e70b654ca38f0a9bad6bf9d8b125aa2f65fecfd6a24e90d9",
        "R12-REWORK-REPORT.md": "855d1a787bdda241d9db4f0a93a9fa03252518943c53801beb2acf633beefddd",
        "HUMAN-APPROVAL-REQUEST-R14.md": "b053316b53dd1d548f62ebc5218234e11e314e74eb63ff8274270abb7091bd47"
    },
    "final_verdict": ("技术/规范复核有条件通过（证据级 CONDITIONAL PASS）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；"
                     "最终验收未达成（保留：P0-1 人类治理事实 + P2-c 部分关闭 + P2-e；T2-8 保留继续挂账）。")
}

save(LED / "verdict.json", vd)

# ---------- progress.json ----------
pg = load(LED / "progress.json")
pg["round"] = "R12 + R13 + R14 + R15 Addendum"
pg["reviewed_at"] = "2026-12-20"
pg["new_gaps"] = [
    ("P0-1（人类治理程序事实 / NC-08）：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；"
     "需人类书面审批闭环后重封，AI 不代签、不伪造。"),
    ("P2-c：部分关闭——托管触发 + ci.yml CI 跑绿已取得真实托管证据（run 50435184243 success）；v2-seal run 50435184261 "
     "第 6 步 lock 校验失败（12 项 MISMATCH + 3 pending，P0-1），后续 loc/pytest/stage3/stage4 托管步骤 skipped；"
     "不能称全部托管门禁绿，待 P0-1 闭环后重封重跑。"),
    ("P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；"
     "需独立第三方实现或外部黄金向量。")
]
pg["r15"] = {
    "reviewed_at": "2026-12-20",
    "round": "R15 (VERDICT-54 P2-c 托管 CI 实跑增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r15/raw/",
    "closed": [],
    "partial": ["P2-c（托管触发/CI 绿已证实；v2-seal 受 P0-1 阻断）"],
    "retained": [
        "P0-1 人类治理事实",
        "P2-c 部分关闭（v2-seal 仍受 P0-1 阻断）",
        "P2-e T2-8 独立性保留"
    ],
    "measured": {
        "hosted_triggered": "true",
        "hosted_runs": "CI 50435184243 success；v2-seal 50435184261 failure（step 6 lock exit1；后续 skipped）",
        "lock_status": "exit 1, LOCK_MISMATCH 12，与托管日志逐项一致",
        "credential_scan": "无明文凭据；token/authorization 均为 *** 红acted",
        "scope_limit": "本地证据/仓库一致性核对；未联网复核服务端"
    },
    "final_verdict": ("技术/规范复核有条件通过（证据级）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；"
                     "最终验收未达成（保留：P0-1 + P2-c 部分关闭 + P2-e；T2-8 保留继续挂账）。")
}
save(LED / "progress.json", pg)

# ---------- stage-ledger.json ----------
sl = load(LED / "stage-ledger.json")
for s in sl["stages"]:
    if s["stage"] == "STAGE-0":
        s["evidence"].append(
            "R15 托管实跑：CI run 50435184243 success；v2-seal run 50435184261 第 6 步 lock 校验 exit1（12 MISMATCH + 3 pending），后续托管步骤 skipped；门禁未绕过。")
        s["gaps"].append(
            "R15：v2-seal 托管门禁仍被 P0-1 阻断；需人类书面审批闭环后重封并重跑托管 Actions。")
save(LED / "stage-ledger.json", sl)

print("ledgers updated: verdict/progress/stage-ledger")
