"""R24 verdict.json / progress.json 生成。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R24 = ROOT / "v2/evidence/audit/reviewer-20261219-r24"

def load(n): return json.loads((R24 / f"{n}.json").read_text(encoding="utf-8"))
cl, rl, hw, nc, st = (load(x) for x in ["constraints-ledger","requirements-ledger","hwb-ledger","nc-ledger","stage-ledger"])

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed

verdict = {
  "review_round": "R24",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "7dd77b26ad0b2747c62ae807cecda0cde4839278",
  "head_parent": "79c1988efd9eef4da8f41c334879725f3530fd9",
  "production_head": "7dd77b26ad0b2747c62ae807cecda0cde4839278",
  "boundary_note": "工作树除本 reviewer 目录外干净；v2/engine 对 9c1531c diff 0 行；79c1988..7dd77b2 仅 r24-summary.json 证据文件；旧 VERDICT-55/56/57/58/59 只读保留，未改写。",
  "method": "严格二元（通过/不通过）；不继承 R23 结论；关键命令独立复跑；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "597 passed in 217.33s，exit 0（本轮全量套件无失败项；R23 的端口绑定冲突 flake 已不复现）。",
    "governance": "126 passed（exit 0）：governance/lock_outside_files/lock_rework/lock_trust_root/r20_governance_gates/formation_block。",
    "unittest_discover": "11 tests OK（exit 0）。",
    "lock": "无基线 fail-closed exit 1；带可信基线 /tmp/base-lock-before-r24.json（sha 6c42de22…ac22890）LOCK_OK exit 0；PENDING-APPROVALS.json items=[]；seal.lock.json sha ec1c3c50…1b8bb。",
    "verify_artifacts": "exit 0，0 不一致；引擎基线九文件 sha256 全等；cli.py verify mismatches=[]。",
    "ci_r1_r7": "R1–R7 全部 true。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标。",
    "layers": "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]。",
    "first_gate": "checked 27，violations=[]（0 违规）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，validates_self=true，body_shape_errors=[]，rejects_invalid=true。",
    "stage3": "templates_total=100，live_effect_observed=100（85 event+15 sink），legacy_factory_calls=0，loaded_from_generated_module=100，six_6_delete_keeps_others_run=100，templates_done_six=100，all_done=true。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true。",
    "ui_e2e": "真实 Chromium headless，18 步全 true，engine_errors=[]，outputs_count=26，4 张 1440×900 PNG。",
    "v10": "30 轮 median 4.7329 / p95 4.9272 / max 5.6519 ms，all_under_limit=true（<25ms）。",
    "oracle": "stdlib-only（仅 hashlib/json/sys/tempfile/shutil/pathlib），15 产物 sha256/bytes 与四入口 digest/artifact_digest 比对 ok；mutation_self_test detected=true。",
    "hosted": "r24-summary.json 自述 CI run 50483202625 success、v2-seal run 50483202584 success（head 79c1988）；本地无对应 hosted JSON/步骤表/日志/zip，匿名 API 限流、gh 未登录，未能独立核实。"
  },
  "counts": {
    "requirements_pass": rp, "requirements_fail": rf,
    "constraints_pass": cp, "constraints_fail": cf,
    "H_total": 25, "H_pass": hp, "H_fail": hf,
    "WB_total": 14, "WB_pass": wp, "WB_fail": wf,
    "nc_total": 13, "nc_closed": nc_closed, "nc_open": nc_open
  },
  "blocking_items": [
    "P2-c：托管 v2-seal 缺本地可复核原始证据：r24-summary.json 自述 run 50483202625/50483202584 success，但无 hosted run JSON/步骤表/日志/zip；无法独立核实 run id/head_sha/step6/9/10 结论，门禁绿证不成立。",
    "P2-e：外部第三方独立参照实现/黄金向量仍缺；新 oracle 为同作者当前输出的字节快照自证，只证字节稳定、不证语义正确；四入口 digest 取自 v2 流水线证据 JSON，非外部来源。",
    "REQ-01/11/13/15 与 NC-01/02：H/WB 人工界面与自由工作台完整度未实现；四入口一致性、阶段四件封存、业务铺开真实运行证据仍有缺口。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass",
      "closed": True,
      "fact": "I/J 两单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；基线 LOCK_OK exit 0；pending=0；CI 白名单+预提交钩子+违规测试齐备。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "fail",
      "closed": False,
      "fact": "r24-summary.json 自述：CI run 50483202625 success、v2-seal run 50483202584 success（head 79c1988，与 7dd77b2 仅差 r24-summary.json）；本地无原始 GitHub hosted run JSON、步骤结论表、日志或 zip；仓库匿名 API 限流、gh 未登录，未能拉取核实。",
      "impact": "托管门禁在当前 HEAD 上未取得可独立复核的绿证；不能据此宣布托管闭环。",
      "reopen": "在 7dd77b2（及后续生产提交）触发托管 CI/v2-seal 全步骤通过，并留存原始 run JSON/步骤表/日志到本地证据目录供独立复核。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail",
      "closed": False,
      "fact": "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。新增 independent_oracle.py 为 stdlib-only 不导入 v2；黄金表覆盖 15 产物 sha256/bytes 与四入口 digest/artifact_digest，变异自检检出=true。但黄金向量由同一实现当前输出记录，非外部第三方参照；只证字节稳定，不证语义正确；四入口 digest 取自 v2 流水线证据 JSON。",
      "independence": "内部等价、内部字节快照与独立规范 oracle 均不替代外部独立语义复核。",
      "impact": "四入口/行为语义未经外部独立来源复核。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量并完成对照，记录偏差与结论。"
    }
  ],
  "r23_to_r24": {
    "closed": ["G6", "REQ-04", "REQ-09", "NC-07", "NC-08"],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-c", "P2-e"],
    "downgraded": [],
    "corrected": "R23 记 lock exit1/12、pending 0 项未清；R24 经 I/J 两单审批后基线 LOCK_OK exit0、pending 0。R23 未关闭的 G6/NC-07/NC-08 在 R24 测试版口径关闭；P2-c/P2-e 及 H/WB 需求侧缺口继续保留。"
  }
}

(R24 / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

progress = {
  "round": "R24 严格复审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-60",
  "head": "7dd77b26ad0b2747c62ae807cecda0cde4839278",
  "production_head": "7dd77b26ad0b2747c62ae807cecda0cde4839278",
  "final_acceptance": "不通过",
  "verified_requirements": f"{rp}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 live_effect 100/100、six_6=100/100、all_done=true；浏览器 E2E 新体 probe.ui_r18 进引擎、outputs_count=26、engine_errors=[]",
  "open_items": [
    "P2-c：托管 v2-seal 无本地原始 run JSON/步骤表/日志可复核；自述 success 未能独立核实。",
    "P2-e：外部第三方独立参照/黄金向量仍缺；oracle 为内部字节快照自证，不证语义正确。",
    "NC-01/02：H1–H25 人工界面与 WB1–14 自由工作台完整度未实现；REQ-01/11/13/15 保留缺口。"
  ],
  "p2e_verdict": "未关闭（保留）：已补 stdlib-only 黄金向量比对器+变异分辨力自检+独立规范 oracle；外部独立实现/黄金向量仍未取得。",
  "r23_reference": "VERDICT-59 / R23 台账仅作只读引用，本轮独立复跑不沿用其结论。"
}
(R24 / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("verdict/progress written")
