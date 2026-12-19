# -*- coding: utf-8 -*-
"""R14 增量复核：在 R13 基线上追加 P2-f 关闭记录，更新 open_items/measured/哈希。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
vd = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

# R14 独立复跑实测
vd["measured"] = {
    "pytest": "556 passed (exit 0, 181.30s, reviewer-20261220-r14/raw/pytest-full.log)",
    "targeted_tests": "test_stage3_live_and_stage4_independent.py + test_stage3_stage4_growth.py 13 passed exit 0（raw/targeted-tests.log）",
    "verify_artifacts": "R12 基线 --all exit 0, 0 项不一致；R14 未改生产/配置，引擎基线九文件全等",
    "ci_r1_r7": "exit 0, R1–R7 全 true；R1 14 业务体无 factory 包裹；R6 changed_engine_files=[]（raw/ci-r1-r7.log）",
    "stage3_live": "沿用 R13 复核：100/100, 85 event / 15 sink / 100 live_effect / zero_unexpected=[] / 12 拍 / all_done=true",
    "stage4_independent": "沿用 R13 复核：B3_n=20, engine_participates=false, rollback_ok=true, runtime_load_all_ok=true, all_ok=true",
    "test_first_gate": "check exit 0, 17 对 manifest order_ok_at_record=true（raw/first-gate.log）",
    "loc": "meta 639≤660 / seed 157 / formation 286 / body_form 104 / stub 27（raw/loc.log）",
    "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]（raw/layers.log）",
    "probe_r8": "exit 0, source_files_unchanged_during_probe=true（raw/r8-probe.log）",
    "stage34": "exit 0, 100 模板 / 12 kinds / 100 distinct, 5 类 lint 探针拦截, four_entry_ok=true（raw/stage34.log）",
    "four_entry": "all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1；cli/api/ai/ui 各 isolated_process=true、returncode=0、artifact_exists=true（raw/stage34.log；证据 T4-5-8-four-entry.json）",
    "unittest_bridge": "Ran 5 tests OK（raw/unittest-discover.log）",
    "lock_status": "exit 1, LOCK_MISMATCH 12（raw/lock-status.log）",
    "lock_pending": "三单 pending, approvers=[], 无 signer/approved_by；HUMAN-APPROVAL-REQUEST-R14.md 仅为待人类办理清单，未签非审批",
    "engine_diff": "git status/diff v2/engine 为空（R6 changed_engine_files=[]）",
    "walkthrough": "沿用 R12 独立 Chromium 走查：H 25/25, WB 14/14, VIZ 4/4（R12 raw 截图）",
}

# 开放项：R14 关闭 P2-f；保留 P0-1（阻断项单列）+ P2-c/P2-e
vd["blocking_items"] = [
    "B1 (P0, 人类程序事实 / NC-08/REQ-04)：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。"
]
vd["open_items"] = [
    "P2-c：托管 GitHub Actions 未触发（本机无 gh 登录/无 GITHUB_TOKEN，github_hosted_triggered=false）；CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据",
    "P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量",
]

# R14 增量记录
r14 = {
    "reviewed_at": "2026-12-20",
    "round": "R14 (VERDICT-54 P2-f 增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r14/raw/",
    "closed": [
        {
            "id": "P2-f",
            "verdict": "closed (技术闭环)",
            "evidence": "新增 four_entry_worker.py：CLI/API/AI/UI 四入口在独立 Python 子进程（subprocess.run，互异 pid）与独立临时工作树（config+artifacts copytree）执行同一 payload 写入与产物重生成；stage34_evidence.four_entries() 逐入口起子进程，比较 config digest、generated.py/txt 逐字节 artifact_digest、pid。复跑 exit 0：all_ok=true, unique_pids=4, unique_digests=1, unique_artifact_digests=1，各入口 isolated_process=true、returncode=0、artifact_exists=true。"
        }
    ],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留"],
    "checks": [
        "四入口路径可区分：cli=子进程 cli.py config-put；api=TerminalServer HTTP POST /api/workbench/definitions createDefinition；ai=Workbench.ai_propose + definitions_api createDefinition；ui=Playwright Chromium 表单填写保存",
        "独立子进程：每入口由 stage34 subprocess.run 启动独立 worker 进程；isolated_process 校验 worker pid != 父进程 pid",
        "独立工作树：worker 把 ROOT/v2/config、v2/artifacts copytree 到各自 --workdir（tmp/<entry>），互不串改",
        "真实写入+重生成：各入口产出 stage4.entry.generated.py/txt，artifact_digest 对 generated.py/txt 逐字节 sha256",
        "测试 test_four_entry_isolated_processes_same_digests 校验 4 互异 pid、1 config digest、1 artifact digest、all_ok/unique_pids=4/unique_artifact_digests=1",
    ],
    "final_verdict": "技术/规范复核有条件通过（证据级 CONDITIONAL PASS）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；最终验收未达成（仅剩 P0-1 人类治理事实 + P2-c/P2-e 挂账；T2-8 保留继续挂账）。",
    "boundary_hashes": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-52": "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe",
        "VERDICT-53": "788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a",
        "R12_REWORK_REPORT": "d05097d79c6ed3b0e19979a73682ffaafa769a918b8ca6318b93a4fb8cab8957",
        "SEALED_PROGRESS_tar_gz": "6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f",
        "SEAL-MANIFEST.json": "414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8",
        "ARCHIVE.sha256": "9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b",
        "RESTORE.md": "1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7",
    },
    "evidence_sha256_r14": {
        "four_entry_worker.py": "bbdec8b667b75992d01be5ac31dd4708cc243bf4ddb59c9f6038decfc725d1ed",
        "stage34_evidence.py": "5fd1d8eff390e73e2973ac31d7c311bcecc4502c146e909c409294942c80b52d",
        "T4-5-8-four-entry.json": "f87564102dcc941d9eeb3be20e9e3e315094f7f5a4d90340af7825270abad226",
        "test-first-manifest.json": "7e6647bf0bbeeee33efd680c1b39edc213a9b2755d5b52f5bee64a68d036c7dd",
        "spec.md": "c627e7fe41ccc8e86afe80956f1812bc031a58ec4114a00f8a2d0dfb59be0adb",
        "4-审核规范.md": "951bc7cddb5940042abaaaa6e9f9f17245dcddbb74084f5ecd48728128d7f7a5",
        "HUMAN-APPROVAL-REQUEST-R14.md": "b053316b53dd1d548f62ebc5218234e11e314e74eb63ff8274270abb7091bd47",
    },
}
vd["r14"] = r14

# 顶层边界/证据哈希同步 R14（R13 旧值见 r13 记录与 baseline 备份）
vd["boundary_hashes"] = dict(r14["boundary_hashes"])
ev = dict(vd.get("evidence_sha256", {}))
ev.update(r14["evidence_sha256_r14"])
vd["evidence_sha256"] = ev

vd["round"] = "R12 + R13 + R14 Addendum (VERDICT-53 重做后独立复核；R13 收口 a/b/d/g；R14 收口 P2-f)"

(OUT / "verdict.json").write_text(json.dumps(vd, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote verdict.json")
