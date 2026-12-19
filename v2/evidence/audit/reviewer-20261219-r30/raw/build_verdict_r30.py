#!/usr/bin/env python3
"""R30 verdict.json / progress.json 落盘。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r30"
def dump(p, o): p.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

hwb = json.loads((OUT/"hwb-ledger.json").read_text(encoding="utf-8"))
req = json.loads((OUT/"requirements-ledger.json").read_text(encoding="utf-8"))
con = json.loads((OUT/"constraints-ledger.json").read_text(encoding="utf-8"))
nc = json.loads((OUT/"nc-ledger.json").read_text(encoding="utf-8"))

h_pass = hwb["summary"]["H_pass"]; wb_pass = hwb["summary"]["WB_pass"]
req_pass = sum(x["verdict"] == "pass" for x in req["requirements"])
con_pass = sum(x["verdict"] == "pass" for x in con["constraints"])
nc_open = [x["id"] for x in nc["ncs"] if x["verdict"] == "fail"]

verdict = {
  "review_round": "R30",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "2c340f8ba61ae29812ff172cea7515371d60ab45",
  "head_parent": "84da1d9f0fb61ddd2026d1a6da946fd972d0a4e1",
  "head_grandparent": "468dddd",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "boundary_note": "HEAD 链 2c340f8←84da1d9←468dddd←16f623f←0986664。84da1d9 仅 v2/terminal/static(index.html/workbench.js)、tools/ui_e2e_browser.py、tests/test_ui_e2e_browser.py、evidence/locks/DECISION-L；git diff a3eaddf..HEAD -- v2/engine/ v2/core/ v2/meta/ v2/seal/ = 0 行（冻结运行时层零改动）；84da1d9..2c340f8 仅 9 个 r30 hosted 原始证据。无服务端契约/骨架/协议改动。旧 VERDICT-55–65 只读保留，未改写；不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "method": "严格二元（通过/不通过）；不继承 R29 结论；关键命令、第二 oracle 管线、45 步真实浏览器 E2E 与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件；禁‘有条件通过/证据级达成’。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "599 passed in 184.43s，exit 0（R30 本地全量 v2/tests 复跑，raw/pytest-full.log）。",
    "governance": "148 passed in 37.82s，exit 0（raw/governance.log）。",
    "unittest_discover": "11 tests OK，exit 0（raw/unittest-discover.log）；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed：env -u V2_BASELINE_LOCK lock.py status 返回 LOCK_MISMATCH exit 1（raw/lock-no-baseline.log）；带基线复证 V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json lock.py status 返回 LOCK_OK exit 0（raw/lock-baseline.log）。基线锁 sha256 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890，与自述一致；PENDING-APPROVALS.json sha 3a42d346…8d937、items=[]；seal.lock.json sha c0cc178a…ad6542；DECISION-I/J/K/L status=approved，approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；磁盘 index.html=dd57c848…8c53、workbench.js=f74df675…1ce4，与 seal.lock/L after 一致。",
    "verify_artifacts": "cli.py verify mismatches=[] exit 0；0 不一致（raw/cli-verify.log）。",
    "independent_oracle": "stdlib-only 旧字节快照 oracle：15 产物 sha256/bytes 比对 ok，generated_count=15，mutation_self_test detected=true；四入口 ai/api/cli/ui digest 一致 a97eabb8…faadd2、artifact_digest 一致 8f3aa2a7…913694f（raw/independent-oracle.log）。",
    "ci_r1_r7": "R1–R7 全部 true（raw/ci-r1-r7.log），与托管 seal step11 一致。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标（raw/loc.log）。",
    "layers": "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]（raw/layers.log）。",
    "first_gate": "ok=true，violations=[]（0 违规，raw/test-first-gate.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap-probe.log）。",
    "stage3": "templates_total=100，templates_live_effect_observed=100，six_6_delete_keeps_others_run=100，templates_done_six=100，all_done=true，zero_unexpected_output=[]（raw/stage3-live-deploy.log），与托管 seal step12 一致。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（raw/stage4-independent.log），与托管 seal step13 一致。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28-compare.log）。",
    "v10": "30 轮 median 5.055 / p95 5.4395 / max 5.4559 ms，all_under_limit=true（<25ms，raw/v10-probe.log）。",
    "node_check": "node --check workbench.js exit 0（raw/node-check.log）。",
    "ui_e2e": "Playwright + Chromium headless（/usr/local/bin/chromium），viewport 1440×900；真实点击 + expect_response API 断言，非纯 DOM 假断言。R30 本轮独立重跑 ui_e2e_browser.py exit 0：45 步全 true、all_ok=true、engine_errors=[]（raw/ui-e2e-browser.log）；定向 pytest test_ui_e2e_browser.py 1 passed 39.07s（raw/test-ui-e2e.log）。提交件 6 张截图 1440×900（HEAD 字节 sha）：01-canvas e2b185b2…c2a875、02-validated f00d6ccb…ece2d9f、03-applied 8b605f86…33ca51、04-canvas-after-apply a349a31c…42137d5、05-extended-controls 85f55216…d170ee71、06-canvas-after-delete 475bcde3…705efce。新增 41–43 步真实断言：41 命令面板搜索事件/产物/命令并定位；42 坏流样本 validate 失败→autofix；43 AI 采纳走 Definition API（digest 变化/入配置）、拒绝零配置改动（digest 不变/未入配置）。30 步拖拽 .item→#refactor-drop；32 步自由表达式录入+求值；27 步下游依赖清单。",
    "second_oracle_rerun": "R30 在干净环境（env -i PATH HOME=/tmp LANG=C，PYTHONHASHSEED=123）重跑第二语义 oracle 两遍：13 bodies 两遍 trace 字节确定性一致；sink.factor JSONL sha256 1e9302fecbacac7dd0c5a680c6ec78333cc542017e46577a11eddfbb0f07439f（1221B）两遍一致；compare.py 复跑 13/13 consistent、语义偏差 0、补充场景 2/2；dashboard_view hard 93/93 sem_fail=0；cross_env run1/run2/envc 归一化 trace+sink 哈希均 8de13ac4dc24a1b766d45dd9f3b551da067cc421052f929c9b8fdd216cc43e3b（raw/second-oracle-rerun/）。局限：仍为本机同实现，未跨实现/跨第三方比对。",
    "hosted": "R30 实读 v2/evidence/r30/hosted/ 原始件并解压核对（raw/hosted-verify.log，verify_hosted_r30.py）：CI run 50502928030（workflow 459984255，repo 3588787395/unifiedsystem，head 84da1d9f0fb61ddd2026d1a6da946fd972d0a4e1，push，completed/success，job verify 8/8 success）；v2-seal run 50502927970（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过（7 组结界文件与锁一致、无待审批）；step9 pytest 599 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 84da1d9，当前 HEAD 2c340f8 未在托管重跑。"
  },
  "counts": {
    "requirements_pass": req_pass, "requirements_fail": 17 - req_pass,
    "constraints_pass": con_pass, "constraints_fail": 99 - con_pass,
    "H_total": 25, "H_pass": h_pass, "H_fail": 25 - h_pass,
    "WB_total": 14, "WB_pass": wb_pass, "WB_fail": 14 - wb_pass,
    "nc_total": 13, "nc_closed": 13 - len(nc_open), "nc_open": len(nc_open)
  },
  "blocking_items": [
    "P2-e：第二 oracle 虽文档/config 推导、子进程隔离、干净环境两遍复现 13/13、跨环境确定性哈希一致，但仍为同项目 mentor-agent 内部参照，未达规范‘独立第三方实现或外部黄金向量’门槛；作者同时是 seal 审批人，参照方与审批方未分离；8 类非文档可推导行为体缺黄金数值向量；语义正确性尚未由外部独立来源复核。",
    "REQ-01/11/13/15 与 NC-01/02：45 步 E2E 已覆盖 H1–25/WB1–14 改判通过，但四入口一致性缺外部对照、阶段四件封存未在稳定治理下完成、交易域业务语义缺黄金场景、稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass", "closed": True,
      "fact": "I/J/K/L 四单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；pending=0；CI 白名单+预提交钩子+违规测试齐备。R30 复核 r30 托管 seal 50502927970 step6 结界锁通过，与本地锁状态一致；基线锁已入 HEAD 并复证 LOCK_OK exit 0；seal.lock 钉住 L 两文件 after sha（index.html dd57c848…df1b3896→实际 dd57c848…8c53，workbench.js f74df675…1ce4）。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存；复证基线锁一致。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass", "closed": True,
      "fact": "R30 实读并解压 v2/evidence/r30/hosted/ 原始件：CI run 50502928030（head 84da1d9f…0a4e1，push，completed/success，job verify 8/8 success）；v2-seal run 50502927970（head 84da1d9f…0a4e1，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过；step9 pytest 599 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。",
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 84da1d9，当前 HEAD 2c340f8 未在托管重跑。",
      "impact": "托管门禁在 84da1d9 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail", "closed": False,
      "fact": "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。第二语义 oracle 已提交并由 R30 在干净环境（hashseed 123）两遍重跑：13/13 consistent、语义偏差 0、补充场景 2/2、两遍 traces/sink 字节一致；dashboard_view hard 93/93 sem_fail=0；cross_env 三份归一化 trace+sink 哈希均 8de13ac4…43e3b。期望向量由设计文档 + config 行为规格推导，expected.json 与提交件字节一致，未回填修复后输出；修复只改实现，未改 oracle 期望。",
      "independence_gaps": [
        {"id": "G1 外部性", "status": "open", "detail": "oracle 实现与期望向量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为‘独立第三方实现或外部黄金向量’，当前属内部参照 oracle。"},
        {"id": "G2 身份冲突", "status": "open", "detail": "作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J/K/L 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。"},
        {"id": "G3 数值覆盖", "status": "open", "detail": "README §8 列出 8 类行为体的公式/规则不能仅凭设计文档推导（tick_source 价格、exec.order qty/position、factor.perf perf/cum、src.signal 闭环加权、signal_pool 入池/到期、dashboard 内部结构、materializer 派生量、test.runner 载荷字段）；oracle 对这些只做弱断言/结构观察，其运行期数值语义未被黄金向量独立核对。"},
        {"id": "G4 空格 source", "status": "closed", "detail": "R29 已关闭：codegen_templates.py 的 dashboard_view 模板与 operators.py legacy _fresh() 均为 7 个占位格（含 seen=0）填入对应产出者 id；test_dashboard_view 显式断言 7 格 source；第二 oracle 93/93、0 偏差；R30 干净环境两遍复跑一致。"},
        {"id": "G5 文档口径", "status": "closed", "detail": "README 已同步 R25/R29 修复后口径（13/13、0 semantic_deviating、dashboard 93/93），yaml 归属修正为 t28_sequence.py；与提交 report.json 一致。"},
        {"id": "G6 跨环境确定性", "status": "closed", "detail": "R30 复核：cross_env_determinism.json 在干净 env -i + PYTHONHASHSEED=123 两遍复现，run1/run2/envc 归一化 trace+sink 哈希均 8de13ac4…43e3b、equal=true；sink 两遍字节一致 1e9302fe…f07439f。残余：仍为本机同实现，未跨实现/跨第三方比对（记入 G1）。"}
      ],
      "impact": "四入口/行为语义尚未由外部独立来源复核；非文档可推导行为体的数值正确性仍无黄金向量核对；第二 oracle 部分缓解了旧字节快照自证问题，但未消除 P2-e 保留。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；补齐非可推导行为体的黄金数值向量；跨实现/跨环境复现确定性，记录结论后再评 P2-e。"
    }
  ],
  "r29_to_r30": {
    "closed": ["P2-e G4 空格 source（R29 关闭，R30 复跑维持）", "P2-e G5 文档口径（R29 关闭，R30 复跑维持）", "P2-e G6 跨环境确定性（R29 关闭，R30 复跑维持）", "H4/WB5/H8/WB7/H2/H18/H9/H17 R29 残余 facet"],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "hwb_r30": {
      "H_pass": h_pass, "WB_pass": wb_pass,
      "closed_residuals": ["H4", "WB5", "H8", "WB7", "H2", "H18", "H9", "H17"],
      "note": "R30 在 R29 25/25、14/14 基础上闭环残余 facet；无新不通过项。"
    },
    "corrected": "R30 复核：P2-e G4/G5/G6 维持关闭；G1/G2/G3 仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R30 复核 r30 托管原始件）。REQ-01/11/13/15、NC-01/02 本轮继续保留，未软化。"
  }
}
dump(OUT / "verdict.json", verdict)

progress = {
  "round": "R30 严格增量终审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-66",
  "head": "2c340f8ba61ae29812ff172cea7515371d60ab45",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "final_acceptance": "不通过",
  "verified_requirements": f"{req_pass}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 six_6=100/100、all_done=true；stage4 B3 n=20 all_ok；R30 45 步真实浏览器 E2E 6 张 1440×900 截图",
  "open_items": [
    "P2-e：第二 oracle 为同项目内部参照，外部第三方实现/外部黄金向量仍缺；8 类非可推导行为体缺黄金数值向量；作者兼审批人；G1/G2/G3 未闭。",
    "NC-01/02：R30 45 步 E2E + 后端深度测试已覆盖 H1–25/WB1–14 改判通过，但完整度收口须经稳定版人类终审与残余 facet（CLI-only 逐项穷举等）复核；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 84da1d9，HEAD 2c340f8 未在托管重跑。"
  ],
  "p2c_verdict": "已关闭（R30 复核 r30 本地原始托管件：CI 50502928030 8/8、seal 50502927970 16/16，head 84da1d9；局限：仅本地下载件核验，未联网回拉服务端，2c340f8 未重跑）。",
  "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现、干净环境两遍跨环境确定性哈希一致；G4/G5/G6 已关闭；G1 外部性/G2 身份冲突/G3 数值覆盖仍在，未达规范外部第三方或外部黄金向量门槛。",
  "r29_reference": "VERDICT-65 / R29 台账仅作只读引用，本轮独立核验不沿用其结论。"
}
dump(OUT / "progress.json", progress)
print("verdict/progress written; counts:", verdict["counts"])
