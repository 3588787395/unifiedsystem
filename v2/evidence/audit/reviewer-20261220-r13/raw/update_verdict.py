# -*- coding: utf-8 -*-
"""R13 增量复核：更新 verdict.json（在 R12 基线上追加 R13 记录，关闭 a/b/d/g，保留 c/e/f + P0-1）。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r12"
vd = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

# R13 独立复跑实测（R13 raw/ 日志）
vd["measured"] = {
    "pytest": "555 passed (exit 0, 177.49s, reviewer-20261220-r13/raw/pytest-full.log)",
    "verify_artifacts": "R12 基线 --all exit 0, 0 项不一致；R13 未改生产/配置，引擎基线九文件全等",
    "ci_r1_r7": "exit 0, R1–R7 全 true；R1 14 业务体无 factory 包裹；R6 changed_engine_files=[]（raw/ci-r1-r7.log）",
    "stage3_live": "exit 0, templates 100/100, event_output=85, sink_side_effect=15, live_effect_observed=100, zero_unexpected=[], tick_steps=12, six_totals 100/100, all_done=true（raw/stage3-live.log）",
    "stage4_independent": "exit 0, B3_n=20, 行为/L1/schema 哈希全等, engine_participates=false, rollback_ok=true, runtime_load_all_ok=true, all_ok=true（raw/stage4-independent.log）",
    "test_first_gate": "check exit 0, 15 对 manifest order_ok_at_record=true（raw/first-gate.log）",
    "loc": "meta 639≤660 / seed 157 / formation 286 / body_form 104 / stub 27（raw/loc.log）",
    "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]（raw/layers.log）",
    "probe_r8": "exit 0, pure_config_ready=true, blockers=[], source_files_unchanged_during_probe=true（raw/r8-probe.log）",
    "stage34": "exit 0, 100 模板 / 12 kinds / 100 distinct, 5 类 lint 探针拦截, four_entry_ok=true（raw/stage34.log）",
    "new_tests": "R12 基线 15 passed；R13 全量 pytest 555 passed",
    "unittest_bridge": "Ran 5 tests OK（raw/unittest-discover.log；lead 日志 unittest-r13.log）",
    "bootstrap_probe_runtime_load": "runtime_load all_ok=true, bodies_checked=14, non_callable=[]（raw/bootstrap-probe.log）",
    "lock_status": "exit 1, LOCK_MISMATCH 12（raw/lock-status.log）",
    "lock_pending": "三单 pending, approvers=[], 无 signer/approved_by",
    "engine_diff": "git status/diff v2/engine 为空（R6 changed_engine_files=[]）",
    "walkthrough": "沿用 R12 独立 Chromium 走查：H 25/25, WB 14/14, VIZ 4/4（R12 raw 截图）",
}

# 开放项：R13 关闭 a/b/d/g；保留 P0-1（阻断项单列）+ c/e/f
vd["blocking_items"] = [
    "B1 (P0, 人类程序事实 / NC-08/REQ-04)：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。"
]
vd["open_items"] = [
    "P2-c：托管 GitHub Actions 未触发（本机无 gh 登录/无 GITHUB_TOKEN，github_hosted_triggered=false）；CI 强制力仅为本地门禁链与 workflow 定义，缺托管跑绿证据",
    "P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确；需独立第三方实现或外部黄金向量",
    "P2-f：REQ-11 四入口哈希基于同 payload 串行计算，跨入口独立重生成比对强度有限，仍保留",
]

# R13 增量记录
vd["r13"] = {
    "reviewed_at": "2026-12-20",
    "round": "R13 (VERDICT-54 §6 P2-a/b/d/g 增量复核)",
    "evidence_dir": "v2/evidence/audit/reviewer-20261220-r13/raw/",
    "closed": [
        {"id": "P2-a", "verdict": "closed (技术闭环)", "evidence": "v2-seal.yml 第 106–107 行接入 stage4_independent.py（stage3 之后）；ci.yml 未动；stage4 复跑 exit 0。托管未触发限制保留于 P2-c。"},
        {"id": "P2-b", "verdict": "closed (技术闭环)", "evidence": "growth.py delay_feedback 订阅 engine.to_bus TimerEvent；stage3 12 拍窗口；six_3 落盘 generated-tests/<id>_test.py 后 importlib 从磁盘 import 执行；复跑 85/15/100/[]/100 六件事 all_done=true。"},
        {"id": "P2-d", "verdict": "closed (技术闭环)", "evidence": "test_unittest_protocol_bridge.py 5 个 unittest 方法；unittest discover Ran 5 tests OK；pytest 收集 555。"},
        {"id": "P2-g", "verdict": "closed (技术闭环)", "evidence": "bootstrap_probe.runtime_load_check 遍历全部 body fnRef 经 ResourceLoader.lookup 判 callable，异常记 False，纳入探针 exit 条件；stage4 汇总 20 轮 runtime_load_all_ok；探针 14 body 全 callable，stage4 all_ok=true。"},
    ],
    "retained": ["P0-1 人类治理事实", "P2-c 托管 CI 未触发", "P2-e T2-8 独立性保留", "P2-f 四入口同 payload 串行"],
    "final_verdict": "技术/规范复核有条件通过（证据级 CONDITIONAL PASS）；阶段2 恢复达标；阶段3 可启动；阶段4 证据级达成；最终验收未达成（仅剩 P0-1 人类治理事实 + P2-c/e/f 挂账；T2-8 保留继续挂账）。",
    "boundary_hashes": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-52": "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe",
        "VERDICT-53": "788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a",
        "R12_REWORK_REPORT": "f7349f69d105b287c9762b93cdf31e6b67952f2882cc303f91343122ba92871c",
        "ci.yml": "34ddb565bdf457d9c697dbbe02063989b99d61a6634e0162b72a965241b3cce1",
        "v2-seal.yml": "8a6dcb0e28be193385b65121f021f3a6a6758418560e0b8120e3c1a149da477e",
        "SEALED_PROGRESS_tar_gz": "6dbafc126690b51ae9b00bea87363fa8b98fdba271fcc190651721c232875f4f",
        "SEAL-MANIFEST.json": "414e661ed05c36a12755e6939e9d8cece03aaa154f55ec589b8cf746d8c6a0a8",
        "ARCHIVE.sha256": "9e343b2239f6ae617db5ee728a8a5f6c40f1c832858a7956748c23a28126d55b",
        "RESTORE.md": "1da6cf09b48d94b72ea4a6a8ec24c122447fd9d4c85a0f380e870a57486287a7",
    },
    "evidence_sha256_r13": {
        "live-deploy-evidence.json": "279bf1dd262210acbbcad7a56d0fd8bd7c3472f92ddb396f211af8be270afde4",
        "independent-bootstrap-rollback.json": "7d5055d4ff74f4d4973f20ef96b2038b571de92aba889ded48b39b2856492114",
        "r1-r7-result.json": "0c77bfc2cf2f4b0aa9602aa3f37dd068cfe4d6687516c3083bb2251f826877b5",
        "semantics-mapping.json": "fd68c4504e159af3683e103792033f9b60e79e0daa8e793ffbb3fdd9ded22d5a",
        "pytest-r12.log": "ec5e20f4a36c5f7917c1fcae472b2af0b39922998260b66c6a346120274ce9ea",
        "unittest-r13.log": "e417f60c43fc9ea83038914b7010dcb50c6c7f80aaec12d4901b7f8f8bc68e5a",
        "test-first-manifest.json": "4e17b2aa3158a5ebaaec7c4516ce816b022ff3b0d42e3cc635baf19aa9094a04",
        "spec.md": "24d0042d07b2f2f990fe606acddfbc10265a3188e2e8477cfe3205812d5aa4ee",
        "4-审核规范.md": "eb1700add80cbb9df11a75442b84aae0f756f8ad5c07fce7955110bf69dafe51",
        "T2-8": "4a4ec72ba7d62b8f3a6ba97f94e24d4b98bb7f3942f7fe8a32592732e4ccfaaf",
    },
}

# 顶层 evidence_sha256 同步为 R13 新值（R12 旧值见 r13 记录与 baseline 备份）
vd["evidence_sha256"] = dict(vd["r13"]["evidence_sha256_r13"])
vd["boundary_hashes"] = dict(vd["r13"]["boundary_hashes"])
vd["round"] = "R12 + R13 Addendum (VERDICT-53 重做后独立复核；R13 增量复核 P2-a/b/d/g)"

(OUT / "verdict.json").write_text(json.dumps(vd, ensure_ascii=False, indent=2), encoding="utf-8")
print("wrote verdict.json")
