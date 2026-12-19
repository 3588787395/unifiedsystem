"""R22 verdict.json / progress.json：从台账计数 + 本轮独立复跑实测事实落盘。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R22 = ROOT / "v2/evidence/audit/reviewer-20261219-r22"

def load(n): return json.loads((R22 / f"{n}.json").read_text(encoding="utf-8"))

cl = load("constraints-ledger"); rl = load("requirements-ledger"); hw = load("hwb-ledger"); nc = load("nc-ledger"); st = load("stage-ledger")

c_pass = sum(c["verdict"]=="pass" for c in cl["constraints"]); c_fail = len(cl["constraints"])-c_pass
r_pass = sum(r["verdict"]=="pass" for r in rl["requirements"]); r_fail = len(rl["requirements"])-r_pass
h_pass = sum(x["verdict"]=="pass" for x in hw["H"]); w_pass = sum(x["verdict"]=="pass" for x in hw["WB"])
nc_closed = sum(x["closed"] for x in nc["ncs"]); nc_open = len(nc["ncs"])-nc_closed

verdict = {
  "review_round": "R22",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "82642c20f4891f639468f1245f757d4f71d978ae",
  "head_parent": "55fe1f8b3a73cbf76acb37f206186509e4898a84",
  "production_head": "38009eddb67b73eda0845d12b53e3273460e7a08",
  "production_head_parent": "54230b7",
  "head_grandparent": "48e38b108a666d47136f3cdfc568900ee6233480",
  "boundary_note": "检出 HEAD 82642c2 含 R21 节点类统一（55fe1f8）、R22 角色体注册（38009ed）、mentor-led-iteration 流程说明（82642c2）；整改生产提交 38009ed。git diff 6d2f4a9..HEAD 与 48e38b1..HEAD 对 v2/engine/ 均为空，引擎零改动；未改生产 .py/锁/审批单。工作树未提交改动（非本 reviewer 编写，未 revert/未 commit）：v2/evidence/ui-e2e-r18/02-validated.png、03-applied.png、ui-e2e-evidence.json（本轮 E2E 探针重生成）；探针重生成 v2/evidence/h-wb/V10-latency.json、v2/evidence/stage3/live-deploy/live-deploy-evidence.json、v2/evidence/stage4/independent-bootstrap-rollback.json。详见 raw/dirty-tree.log。",
  "method": "严格二元终审；不继承 R12–R18 宽松结论；关键命令独立复跑；逐条直接证据，证据不足/未执行/未独立复核即判不通过并写缺口+影响+复验条件。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "当前工作树（stage3 探针重生成证据后）586 passed / 4 failed，exit 1；4 项失败均为 stage3 all_done 证据一致性（six_6=0/100）。首次全量在提交证据快照上 590 passed / 0 failed，140.01s（pytest-full.log）。",
    "governance": "治理/锁/分级审批子集 89 passed，exit 0（governance.log）",
    "unittest_discover": "11 tests OK，exit 0（unittest-discover.log）",
    "lock": "exit 1，LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer、未 seal（lock-status.log）",
    "verify_artifacts": "exit 0，0 不一致；引擎基线九文件 sha256 全等（verify-artifacts.log）",
    "ci_r1_r7": "R1–R7 true（ci-r1-r7.log）",
    "loc": "engine 332 / meta 607 / seed 157 / formation 286 / body_form 104 / stub 27，全达标（loc.log）",
    "layers": "L1 7 / L2 3 / L3 6 / L4 34 / L5 3，unclassified=[]（layers.log）",
    "first_gate": "27 对 ok，0 violation（test-first-gate.log）",
    "bootstrap": "l1_regen_equal=true；runtime_load 14/14 all_ok；engine_participates=false；validates_self=true；body_count 14；stream_count 18（bootstrap-probe.log）",
    "stage3": "live_effect_observed 100/100（85 event+15 sink，zero_unexpected=[]）；six_6_delete_keeps_others_run=0/100；all_done=false；legacy_factory_calls=0（stage3-live-deploy.log）",
    "stage4": "B1/B2/B4 true；B3 20 子进程 L1/行为哈希全等；rollback_ok=true；rollback_tree_identical=true；engine_participates=false；all_ok=true（stage4-independent.log）",
    "t28_behavior": "12/12 matched，exact_state 12，all_equivalent=true；discrimination_self_test=true；spec_oracle_ok=true（t28-compare.log）",
    "ui_e2e": "真实 Chromium headless：18 步全 true、engine_errors=[]；test outputs_count=26；apply/publish/audit ok；引擎消费新体 probe.ui_r18、sink_frames=3；4 张 1440×900 PNG（ui-e2e-evidence.json）",
    "v10": "30 轮 median 5.8401 / p95 6.0009 / max 6.0227 ms <25（v10-probe.log）",
    "hosted": "托管最新运行仍针对 48e38b1：CI 50443001372 completed/success；v2-seal 50443001375 completed/failure，第 6 步结界锁校验 failure（12 项锁差量），第 7–12 步 skipped；HEAD 82642c2 与生产提交 38009ed 均未重跑托管"
  },
  "counts": {
    "requirements_pass": r_pass, "requirements_fail": r_fail,
    "constraints_pass": c_pass, "constraints_fail": c_fail,
    "H_total": 25, "H_pass": h_pass, "H_fail": 25-h_pass,
    "WB_total": 14, "WB_pass": w_pass, "WB_fail": 14-w_pass,
    "nc_total": 13, "nc_closed": nc_closed, "nc_open": nc_open
  },
  "blocking_items": [
    "P0-1/NC-08：lock exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer；seal.lock.json sha 6c42de22…ac22890；PENDING-APPROVALS.json sha 3acc7e6b…0deaf5；seal 未执行，未伪造审批/签名。",
    "P2-c：托管最新运行仍针对 48e38b1：CI run 50443001372 completed/success；v2-seal run 50443001375 completed/failure，第 6 步结界锁校验 failure（12 项锁差量），第 7–12 步 loc/pytest/分层先测/R1–R7/stage3/stage4 全部 skipped；82642c2 与 38009ed 未重跑托管。",
    "P2-e：T2-8 行为等价 12/12、变异自检通过、独立 SMA 规范 oracle 通过；对照 baseline 与生成体同库同作者，非外部第三方实现；仍缺外部第三方独立参照实现或黄金向量，baseline 语义正确性未经外部独立来源复核。"
  ],
  "p_items": [
    {"id": "P0-1 / NC-08（规范 §9 P0-6 结界上锁）", "verdict": "fail", "closed": False,
     "fact": "lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal.lock 未变；seal 未执行。",
     "impact": "上锁/治理封存门禁红；不得宣布阶段通过或治理封存。",
     "reopen": "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"},
    {"id": "P2-c（托管 v2-seal 门禁）", "verdict": "fail", "closed": False,
     "fact": "托管最新运行针对 48e38b1：CI 50443001372 success；v2-seal 50443001375 failure step6（12 锁差量），7–12 skipped；82642c2/38009ed 未重跑托管。",
     "impact": "CI 虽绿，但 v2-seal 在 P0-6 闭环前 fail-closed；不得称全部托管门禁绿。",
     "reopen": "P0-6 闭环后重封，重跑 v2-seal 使第 6 步通过、7–12 步不再 skipped。"},
    {"id": "P2-e（T2-8 独立性保留）", "verdict": "fail", "closed": False,
     "fact": "12/12 matched、exact_state 12、all_equivalent=true；discrimination_self_test=true；spec_oracle_ok=true。对照为库内 legacy baseline，非外部第三方；合成事件由同一工具生成。",
     "independence": "缺外部第三方独立参照实现或黄金向量；证据仅证明生成体≈库内 legacy 基线且通过内部 oracle，不证明独立实现或外部语义正确。",
     "impact": "T2-8‘外部独立实现/黄金向量’保留未消除。",
     "reopen": "提供外部独立参照实现或黄金向量；以外部独立来源复核 baseline 语义正确性。"}
  ],
  "r18_to_r22": {
    "closed": ["S1","S2","S3","S6","E5","E10","M2","M3","M9","G2","T2","A3","A4","C2","C3","REQ-03","NC-05","NC-06","NC-12"],
    "retained_open": ["G6","T1","L2","L10","M4","M5","M6","M7","C4","REQ-01","REQ-04","REQ-09","REQ-11","REQ-13","REQ-15","NC-01","NC-02","NC-07","NC-08"],
    "downgraded": ["C1","T6（stage3 six_6=0/100，删除检验当前复跑不通过）"],
    "corrected": "R18 以 574 全绿/committed 证据记 six_6=100；R22 独立复跑当前 HEAD 代码确定性复现 six_6=0/100，committed 证据不可复现，据实更正为不通过。"
  }
}

progress = {
  "round": "R22 严格终审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-58",
  "head": "82642c20f4891f639468f1245f757d4f71d978ae",
  "production_head": "38009eddb67b73eda0845d12b53e3273460e7a08",
  "final_acceptance": "不通过",
  "verified_requirements": f"{r_pass}/17",
  "green_bodies": "14/14 常驻+生成业务体；stage3 活部署 live_effect 100/100，但删除检验 six_6=0/100；浏览器 E2E 新体 probe.ui_r18 进引擎、sink 收帧 3",
  "open_items": [x["fact"] for x in verdict["p_items"]],
  "p2e_verdict": "未关闭（保留）：行为等价于库内 legacy 基线，已补变异分辨力负向自检+独立规范 oracle；外部独立实现/黄金向量仍未取得。",
  "r18_reference": "VERDICT-57 / R18 台账仅作只读引用，本轮独立复跑不沿用其结论。"
}

(R22 / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
(R22 / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("counts", verdict["counts"])
