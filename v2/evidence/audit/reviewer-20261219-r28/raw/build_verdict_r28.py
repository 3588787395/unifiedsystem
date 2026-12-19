#!/usr/bin/env python3
"""R28 verdict.json / progress.json 落盘。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r28"
def dump(p, o): p.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

hwb = json.loads((OUT / "hwb-ledger.json").read_text(encoding="utf-8"))
req = json.loads((OUT / "requirements-ledger.json").read_text(encoding="utf-8"))
con = json.loads((OUT / "constraints-ledger.json").read_text(encoding="utf-8"))
nc = json.loads((OUT / "nc-ledger.json").read_text(encoding="utf-8"))

h_pass = hwb["summary"]["H_pass"]; wb_pass = hwb["summary"]["WB_pass"]
req_pass = sum(x["verdict"] == "pass" for x in req["requirements"])
con_pass = sum(x["verdict"] == "pass" for x in con["constraints"])
nc_open = [x["id"] for x in nc["ncs"] if x["verdict"] == "fail"]

verdict = {
  "review_round": "R28",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "4794415679275e80ba2e9e058a155aa3c34e4c42",
  "head_parent": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "head_grandparent": "9ba33c51e92070dff21d59d785aec3db882eb199",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "boundary_note": "HEAD 链 4794415←a3eaddf←9ba33c5←ccf47c1。9ba33c5 仅恢复基线锁 base-lock-before-r24.json（39 行）；a3eaddf 仅改 E2E 截图 5 张+ui-e2e-evidence.json+test-first-manifest.json+ui_e2e_browser.py（层删除竞态等待 350ms，+2/-1）；4794415 仅新增 9 个 r27 hosted 原始证据。git diff 9c1531c..HEAD -- v2/engine/ = 0 行；git diff a3eaddf..HEAD -- v2/engine/ v2/meta/ v2/resources/ = 0 行；无生产冻结层意外改动。旧 VERDICT-55–63 只读保留，未改写；不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "method": "严格二元（通过/不通过）；不继承 R27 结论；关键命令、第二 oracle 管线、28 步真实浏览器 E2E 与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件；禁‘有条件通过/证据级达成’。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "597 passed in 164.03s，exit 0（R28 本地全量 v2/tests 复跑，raw/pytest-full.log）。",
    "governance": "147 passed in 37.14s，exit 0（governance/lock_outside_files/lock_rework/lock_trust_root/gate_operator_layer/gate_switch_viz/r20_governance_gates/r16_strict_gaps/r21_remaining_static/r24_static_gates/env_rules/constraint_table_count/constraint_static_r18/audit_concurrency_persistence，raw/governance.log）。",
    "unittest_discover": "11 tests OK，exit 0（raw/unittest-discover.log）；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed：env -u V2_BASELINE_LOCK lock.py status 返回 LOCK_MISMATCH exit 1（raw/lock-no-baseline.log）；带基线复证 V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json lock.py status 返回 LOCK_OK exit 0（raw/lock-baseline.log）。基线锁 sha256 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890（2318B），与自述一致；PENDING-APPROVALS.json sha 3a42d346…8d937、items=[]；seal.lock.json sha ec1c3c50…1b8bb；DECISION-I/J status=approved，approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead。",
    "verify_artifacts": "cli.py verify mismatches=[] exit 0；0 不一致（raw/cli-verify.log）。",
    "independent_oracle": "stdlib-only 旧字节快照 oracle：15 产物 sha256/bytes 比对 ok，generated_count=15，mutation_self_test detected=true（raw/independent-oracle.log）。",
    "ci_r1_r7": "R1–R7 全部 true（raw/ci-r1-r7.log），与托管 seal step11 一致。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标（raw/loc.log）。",
    "layers": "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]（raw/layers.log）。",
    "first_gate": "ok=true，violations=[]（0 违规，raw/test-first-gate.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap-probe.log）。",
    "stage3": "templates_total=100，templates_live_effect_observed=100，six_6_delete_keeps_others_run=100，templates_done_six=100，all_done=true，zero_unexpected_output=[]（raw/stage3-live-deploy.log），与托管 seal step12 一致。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（raw/stage4-independent.log），与托管 seal step13 一致。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28-compare.log）。",
    "v10": "30 轮 median 4.9616 / p95 5.4505 / max 5.5525 ms，all_under_limit=true（<25ms，raw/v10-probe.log）。",
    "ui_e2e": "Playwright + Chromium headless（/usr/local/bin/chromium），viewport 1440×900；真实点击 + expect_response API 断言，非纯 DOM 假断言。R28 本轮独立重跑 ui_e2e_browser.py exit 0：28 步全 true、all_ok=true、engine_errors=[]（raw/ui-e2e-browser.log）；定向 pytest test_ui_e2e_browser.py 1 passed 18.42s（raw/test-ui-e2e.log）。提交件 6 张截图 1440×900（HEAD 字节 sha）：01-canvas 3713cdcc…de14c、02-validated acd5c9b0…0f8dc53、03-applied bd58c37a…b03ab5、04-canvas-after-apply 4d8b3d07…689b48、05-extended-controls 5effd86d…176e1c、06-canvas-after-delete e1018060…10dc5c4。新增/强化步真实断言：02b 空白命名 id=blank.op/role 非空；03b timer[0].kind=tick、children 含 child.demo；03 schema/fields 校验；09 undo_restored/redo_restored/autosave 三真（localStorage wb-autosave）；16 加层等 350ms 后删层 layout ok=true、delete_layer_ok=true；25 自环被 WB3 规则拒绝 ok=false；26 #next-trigger 只读 JSON 展示。",
    "second_oracle_rerun": "R28 在干净环境（env -i PATH HOME=/tmp，PYTHONHASHSEED=123）重跑第二语义 oracle 两遍：13 bodies 两遍 trace 字节差异 []；sink.factor JSONL sha256 1e9302fecbacac7dd0c5a680c6ec78333cc542017e46577a11eddfbb0f07439f（1221B）两遍一致；补充场景两遍 trace 差异 []；expected.json sha256 9abab65d01569dc3ece8e98a23cfedcfda2676ba2d7ac9b76db9390f0b43a2ff，与 report.json expected_sha256 一致（raw/second-oracle-rerun/）。局限：仍为本机同实现，未跨实现/跨第三方比对。",
    "hosted": "R28 实读 v2/evidence/r27/hosted/ 原始件并解压核对（raw/hosted-verify.log，verify_hosted_r28.py）：CI run 50495008796（workflow 459984255，repo 3588787395/unifiedsystem，head a3eaddfd384b266110bede948bb7bfa805982c18，push，completed/success，job verify 8/8 success）；v2-seal run 50495008798（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 a3eaddf，当前 HEAD 4794415 未在托管重跑。"
  },
  "counts": {
    "requirements_pass": req_pass, "requirements_fail": 17 - req_pass,
    "constraints_pass": con_pass, "constraints_fail": 99 - con_pass,
    "H_total": 25, "H_pass": h_pass, "H_fail": 25 - h_pass,
    "WB_total": 14, "WB_pass": wb_pass, "WB_fail": 14 - wb_pass,
    "nc_total": 13, "nc_closed": 13 - len(nc_open), "nc_open": len(nc_open)
  },
  "blocking_items": [
    "P2-e：第二 oracle 虽文档/config 推导、子进程隔离并在干净环境两遍复现 13/13、跨环境确定性已复现，但仍为同项目 mentor-agent 内部参照，未达规范‘独立第三方实现或外部黄金向量’门槛；作者同时是 seal 审批人，参照方与审批方未分离；非文档可推导行为体缺黄金数值向量；空格 zero-event source 未被独立核对；语义正确性尚未由外部独立来源复核。",
    "REQ-01/11/13/15 与 NC-01/02：28 步 E2E 新覆盖 7 项 H/WB 改判通过，但人工界面与自由工作台完整度仍未逐项闭环；四入口一致性、阶段四件封存、业务铺开真实运行证据仍有缺口；稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass", "closed": True,
      "fact": "I/J 两单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；pending=0；CI 白名单+预提交钩子+违规测试齐备。R28 复核 r27 托管 seal 50495008798 step6 结界锁通过，与本地锁状态一致；基线锁已入 HEAD 并复证 LOCK_OK exit 0。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存；复证基线锁一致。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass", "closed": True,
      "fact": "R28 实读并解压 v2/evidence/r27/hosted/ 原始件：CI run 50495008796（head a3eaddfd…82c18，push，completed/success，job verify 8/8 success）；v2-seal run 50495008798（head a3eaddfd…82c18，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过；step9 pytest 597 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。",
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 a3eaddf，当前 HEAD 4794415 未在托管重跑。",
      "impact": "托管门禁在 a3eaddf 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail", "closed": False,
      "fact": "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。第二语义 oracle 已提交并由 R28 在干净环境（hashseed 123）两遍重跑：13/13 consistent、语义偏差 0、补充场景 2/2、两遍 traces/sink 字节一致；期望向量由设计文档 + config 行为规格推导，expected.json 与提交件字节一致，未回填修复后输出；修复只改实现，未改 oracle 期望。",
      "independence_gaps": [
        {"id": "G1 外部性", "status": "open", "detail": "oracle 实现与期望向量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为‘独立第三方实现或外部黄金向量’，当前属内部参照 oracle。"},
        {"id": "G2 身份冲突", "status": "open", "detail": "作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。"},
        {"id": "G3 数值覆盖", "status": "open", "detail": "README §8 列出 8 类行为体的公式/规则不能仅凭设计文档推导（tick_source 价格、exec.order qty/position、factor.perf perf/cum、src.signal 闭环加权、signal_pool 入池/到期、dashboard 内部结构、materializer 派生量、test.runner 载荷字段）；oracle 对这些只做弱断言/结构观察，其运行期数值语义未被黄金向量独立核对。"},
        {"id": "G4 空格 source", "status": "open", "detail": "dashboard_view 六格 zero-event（seen=0/payload=null）source=''，oracle 按占位未规定不作断言；config 注释‘每格带 source（产出者 id）’对空格是否必须带产出者 id 未被黄金向量独立核对。"},
        {"id": "G5 文档口径", "status": "closed", "detail": "R28 复核：README 已同步 R25 修复后口径（13/13、0 semantic_deviating），yaml 归属修正为 t28_sequence.py；与提交 report.json 一致。"},
        {"id": "G6 跨环境确定性", "status": "partial", "detail": "R28 复核：cross_env_determinism.json 在干净 env -i + PYTHONHASHSEED=123 两遍复现，traces/sink 字节一致、equal=true；但仍为本机同实现，未跨环境/跨实现/跨第三方比对。"}
      ],
      "impact": "四入口/行为语义尚未由外部独立来源复核；非文档可推导行为体的数值正确性仍无黄金向量核对；第二 oracle 部分缓解了旧字节快照自证问题，但未消除 P2-e 保留。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；补齐非可推导行为体的黄金数值向量；对空格 zero-event source 给出规定并独立核对；跨实现/跨环境复现确定性，记录结论后再评 P2-e。"
    }
  ],
  "r27_to_r28": {
    "closed": [],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "hwb_r28_flips": {
      "H_pass_new": ["H7", "H21"],
      "WB_pass_new": ["WB1", "WB2", "WB3", "WB4", "WB6"],
      "note": "R28 仅将 28 步真实浏览器 E2E 直接证据覆盖的条目改判通过；未在证据内的 H/WB 继续不通过，逐条缺口见 hwb-ledger。"
    },
    "corrected": "R27 基线锁缺失未能复证的局限，R28 已随 9ba33c5 基线锁入 HEAD 复证 LOCK_OK exit 0（区别于 R27）。P2-e 六项缺口中 G5 关闭、G6 partial，G1/G2/G3/G4 仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R28 复核 r27 托管原始件）。REQ-01/11/13/15、NC-01/02、H/WB 未闭项本轮继续保留，未软化。"
  }
}
dump(OUT / "verdict.json", verdict)

progress = {
  "round": "R28 严格增量复审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-64",
  "head": "4794415679275e80ba2e9e058a155aa3c34e4c42",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "final_acceptance": "不通过",
  "verified_requirements": f"{req_pass}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 six_6=100/100、all_done=true；stage4 B3 n=20 all_ok；R28 28 步真实浏览器 E2E 6 张 1440×900 截图",
  "open_items": [
    "P2-e：第二 oracle 为同项目内部参照，外部第三方实现/外部黄金向量仍缺；非可推导行为体缺黄金数值向量；作者兼审批人；空格 source 未核对。",
    "NC-01/02：R28 新覆盖 H7/H21 与 WB1/2/3/4/6 改判通过，其余 H1–6/H8/H10/H12/H14–16/H23/H25 与 WB5/WB7/WB14 完整度未逐项闭环；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 a3eaddf，HEAD 4794415 未在托管重跑。"
  ],
  "p2c_verdict": "已关闭（R28 复核 r27 本地原始托管件：CI 50495008796 8/8、seal 50495008798 16/16，head a3eaddf；局限：仅本地下载件核验，未联网回拉服务端，4794415 未重跑）。",
  "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现、干净环境两遍跨环境确定性已复现；外部性/身份冲突/数值覆盖/空格 source 缺口仍在，未达规范外部第三方或外部黄金向量门槛。",
  "r27_reference": "VERDICT-63 / R27 台账仅作只读引用，本轮独立核验不沿用其结论。"
}
dump(OUT / "progress.json", progress)
print("verdict/progress written; counts:", verdict["counts"])
