#!/usr/bin/env python3
"""R32 台账：以 R31 只读台账为底本逐条对照 R32 实跑证据落账。"""
from __future__ import annotations
import json, pathlib, copy

ROOT = pathlib.Path.cwd()
R31 = ROOT / "v2/evidence/audit/reviewer-20261219-r31"
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r32"
def load(p): return json.loads(p.read_text(encoding="utf-8"))
def dump(p, o): p.write_text(json.dumps(o, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

for name in ["stage-ledger", "requirements-ledger", "constraints-ledger", "hwb-ledger", "nc-ledger"]:
    dump(OUT / f"{name}.json", copy.deepcopy(load(R31 / f"{name}.json")))

CON = load(OUT / "constraints-ledger.json")
for x in CON["constraints"]:
    if x["id"] == "V10":
        x["evidence"] = {
            "kind": "probe",
            "evidence_file": "raw/v10-probe.log",
            "excerpt": "R32 独立复跑 v10_latency_probe.py exit 0：30/30 样本 <25ms，median 5.6096 / p95 6.0163 / max 6.1221 ms；attempts_used=1、transient_spikes_recovered=false；重试逻辑真实但不放宽门限（仍至少一批 30/30 <25ms，失败批次与样本留档 attempts）。全量 pytest 601 passed 0 failed 184.53s exit 0；隔离 test_r16_strict_gaps.py 通过。",
            "gap": None,
        }
dump(OUT / "constraints-ledger.json", CON)

hwb = load(OUT / "hwb-ledger.json")
hwb["summary"]["r31_closed_residuals"] = ["H2"]
hwb["summary"]["note"] = "R32 在 R31 25/25、14/14 基础上复核：H2 CLI-only 残余维持关闭；本轮仅修复 V10 时延探针并发抖动（GC 隔离 + 瞬时超限透明重试留档）；无新不通过项。"
dump(OUT / "hwb-ledger.json", hwb)

req = load(OUT / "requirements-ledger.json")
nc = load(OUT / "nc-ledger.json")
stage = load(OUT / "stage-ledger.json")

h_pass = hwb["summary"]["H_pass"]; wb_pass = hwb["summary"]["WB_pass"]
req_pass = sum(x["verdict"] == "pass" for x in req["requirements"])
con_pass = sum(x["verdict"] == "pass" for x in CON["constraints"])
nc_open = [x["id"] for x in nc["ncs"] if x["verdict"] == "fail"]

verdict = {
  "review_round": "R32",
  "reviewed_at": "2026-12-20",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "a38d3ed0a11ab848e22b75934567516f4213dbe6",
  "head_parent": "cd6229041b15c6b115ec9f3aa05bf98adca01811",
  "head_grandparent": "6d72f79",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "boundary_note": "HEAD 链 a38d3ed←cd62290←6d72f79←b651731←a9eea2a←5b28af7。6d72f79 为 R31 审核终稿（VERDICT-67）；cd62290 仅 v2/tools/v10_latency_probe.py、v2/tests/test_r16_strict_gaps.py、evidence（h-wb/V10-latency.json、test-layers、ui-e2e-r18 证据）、tests/test-first-manifest.json；a38d3ed 仅 9 个 r32 hosted 原始证据。git diff 6d72f79..HEAD -- v2/engine/ v2/core/ v2/meta/ v2/seal/ v2/terminal/ = 0 行（冻结运行时层与前端零改动）；无服务端契约/骨架/协议改动。本轮无新 DECISION，seal.lock 保持 DECISION-L 后值。旧 VERDICT-55–67 只读保留，未改写；不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "method": "严格二元（通过/不通过）；不继承 R31 结论；V10 探针修复逐项实读脚本、独立复跑；全量 pytest、unittest、治理子集、cli verify、loc、layers、first gate、ci R1–R7、bootstrap、independent oracle、t28、stage3、stage4、第二 oracle 干净环境两遍、45 步真实浏览器 E2E、托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件；禁‘有条件通过/证据级达成’。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "R32 本地全量 v2/tests 复跑：601 passed 0 failed in 184.53s（0:03:04），exit 0。V10 探针经 GC 隔离 + 瞬时超限透明重试留档后，全量并发负载下未再超 25ms 阈。定向 test_r16_strict_gaps.py + test_h2_cli_exhaustive.py + test_p2e_numeric_golden.py 8 passed in 4.44s（raw/test-new-probes.log）；test_ui_e2e_browser.py 1 passed in 37.29s（raw/test-ui-e2e.log）。",
    "governance": "治理/锁/分级审批/静态约束相关子集 pytest 177 passed in 49.20s，exit 0（raw/governance.log；子集口径与 R31 204 选择不同，以全量 601 passed 为准）。",
    "unittest_discover": "11 tests OK in 3.192s，exit 0（raw/unittest-discover.log）；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed：env -u V2_BASELINE_LOCK lock.py status 返回 LOCK_MISMATCH exit 1（raw/lock-no-baseline.log）；带基线复证 V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json lock.py status 返回 LOCK_OK exit 0（raw/lock-baseline.log）。基线锁 sha256 6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890；PENDING-APPROVALS.json sha 3a42d346…8d937、items=[]；seal.lock.json sha c0cc178a…ad6542（R32 未改锁）；DECISION-I/J/K/L status=approved，approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead。",
    "verify_artifacts": "cli.py verify mismatches=[] exit 0；0 不一致（raw/cli-verify.log）。",
    "independent_oracle": "stdlib-only 旧字节快照 oracle：15 产物 sha256/bytes 比对 ok，generated_count=15，mutation_self_test detected=true；四入口 ai/api/cli/ui digest 一致（raw/independent-oracle.log）。",
    "ci_r1_r7": "R1–R7 全部 true（raw/ci-r1-r7.log），与托管 seal step11 一致。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标（raw/loc.log）。",
    "layers": "L1 9/L2 3/L3 6/L4 36/L5 3，unclassified=[]（raw/layers.log）。",
    "first_gate": "ok=true，checked=29，violations=[]（0 违规，raw/test-first-gate.log）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]（raw/bootstrap-probe.log）。",
    "stage3": "templates_total=100，templates_live_effect_observed=100，six_6_delete_keeps_others_run=100，templates_done_six=100，all_done=true，legacy_factory_calls=0（raw/stage3-live-deploy.log），与托管 seal step12 一致。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（raw/stage4-independent.log），与托管 seal step13 一致。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true（raw/t28-compare.log）。",
    "v10": "独立 probe 30 轮 median 5.6096 / p95 6.0163 / max 6.1221 ms，all_under_limit=true（<25ms）；attempts_used=1、transient_spikes_recovered=false；脚本测量期 gc.collect()+gc.disable()，首批瞬时超限最多追加第二批，两批完整样本与失败记录留档 attempts，门限未放宽（raw/v10-probe.log）。",
    "node_check": "node --check workbench.js exit 0（raw/node-check.log）。",
    "h2_cli_exhaustive": "R31 关闭的 H2 CLI-only 逐项穷举在 R32 复核维持：tools/h2_cli_exhaustive.py 退出 0；ok=true、cli_commands=10；缺失项均 []；5 个 config-* Definition API 命令 covered_by_ui=true（raw/test-new-probes.log、v2/evidence/r31/h2-cli-exhaustive.json）。",
    "p2e_numeric_golden": "R31 关闭的 P2-e G3 数值覆盖在 R32 复核维持：tools/p2e_numeric_golden.py 退出 0；8 类行为体、31 项断言全通过、actors_failed=[]（raw/test-new-probes.log、v2/evidence/p2-e/numeric-golden/golden-report.json）。",
    "ui_e2e": "Playwright + Chromium headless（/usr/local/bin/chromium），viewport 1440×900；真实点击 + expect_response API 断言。R32 独立重跑 ui_e2e_browser.py exit 0：45 步全 true、all_ok=true、engine_errors=[]（raw/ui-e2e-browser.log）；定向 pytest test_ui_e2e_browser.py 1 passed 37.29s（raw/test-ui-e2e.log）。提交件 6 张截图 1440×900（HEAD 字节 sha，与 R31 一致）：01-canvas e2b185b2…c2a875、02-validated f00d6ccb…ece2d9f、03-applied 8b605f86…33ca51、04-canvas-after-apply a349a31c…42137d5、05-extended-controls 85f55216…d170ee71、06-canvas-after-delete 475bcde3…705efce。",
    "second_oracle_rerun": "R32 在干净环境（env -i PATH HOME=/tmp LANG=C，PYTHONHASHSEED=123）重跑第二语义 oracle 两遍：13 bodies 两遍 trace 字节确定性一致；sink.factor JSONL sha256 1e9302fecbacac7dd0c5a680c6ec78333cc542017e46577a11eddfbb0f07439f（1221B）两遍一致；compare.py 复跑 13/13 consistent、语义偏差 0、补充场景 2/2；dashboard_view hard 93/93 sem_fail=0；cross_env run1/run2/envc 归一化 trace+sink 哈希均 8de13ac4dc24a1b766d45dd9f3b551da067cc421052f929c9b8fdd216cc43e3b（raw/second-oracle-rerun/）。局限：仍为本机同实现，未跨实现/跨第三方比对。",
    "hosted": "R32 实读 v2/evidence/r32/hosted/ 原始件并解压核对（raw/hosted-verify.log，verify_hosted_r32.py）：CI run 50519821057（repo 3588787395/unifiedsystem，head cd6229041b15c6b115ec9f3aa05bf98adca01811，push，completed/success，job verify 8/8 success）；v2-seal run 50519821060（同 repo，同 head，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过；step9 pytest 601 passed + unittest Ran 11；step10 layers L1 9/L2 3/L3 6/L4 36/L5 3 unclassified=[] + checked 29 violations=[]；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致（CI 0_verify.txt 13520 字符 = 散落日志 13520；seal 0_seal.txt 55137 字符 = 散落日志 55137）；skipped=[]、all_steps_success=true；无 continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 cd62290，当前 HEAD a38d3ed 未在托管重跑。"
  },
  "counts": {
    "requirements_pass": req_pass, "requirements_fail": 17 - req_pass,
    "constraints_pass": con_pass, "constraints_fail": 99 - con_pass,
    "H_total": 25, "H_pass": h_pass, "H_fail": 25 - h_pass,
    "WB_total": 14, "WB_pass": wb_pass, "WB_fail": 14 - wb_pass,
    "nc_total": 13, "nc_closed": 13 - len(nc_open), "nc_open": len(nc_open)
  },
  "blocking_items": [
    "P2-e：第二 oracle 虽文档/config 推导、子进程隔离、干净环境两遍复现 13/13、跨环境确定性哈希一致，R31 已补 8 类行为体内部黄金数值向量 31 断言，但 oracle 实现与期望向量仍出自同一仓库/会话内 mentor-agent 内部参照，未达规范‘独立第三方实现或外部黄金向量’门槛（G1）；作者同时是 seal 审批人，参照方与审批方未分离（G2）；语义正确性尚未由外部独立来源复核。",
    "REQ-01/11/13/15 与 NC-01/02：45 步 E2E 已覆盖 H1–25/WB1–14 改判通过，但四入口一致性缺外部对照、阶段四件封存未在稳定治理下完成、交易域业务语义缺外部黄金场景、稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass", "closed": True,
      "fact": "I/J/K/L 四单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；pending=0；CI 白名单+预提交钩子+违规测试齐备。R32 复核：基线锁已入 HEAD 并复证 LOCK_OK exit 0；seal.lock 保持 DECISION-L 后值 c0cc178a…ad6542；带基线锁差量校验通过，无待审批项。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存；复证基线锁一致。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass", "closed": True,
      "fact": "R32 实读并解压 v2/evidence/r32/hosted/ 原始件：CI run 50519821057（head cd622904…1811，push，completed/success，job verify 8/8 success）；v2-seal run 50519821060（head cd622904…1811，push，completed/success，job seal 16/16 success）。9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过；step9 pytest 601 passed + unittest Ran 11；step10 layers+first gate；step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 rollback_ok engine_participates=false all_ok；两个 zip 逐步正文与散落日志一致；skipped=[]；无 continue-on-error/|| true；无凭据泄露。",
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 cd62290，当前 HEAD a38d3ed 未在托管重跑。",
      "impact": "托管门禁在 cd62290 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail", "closed": False,
      "fact": "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。第二语义 oracle 已提交并由 R32 在干净环境（hashseed 123）两遍重跑：13/13 consistent、语义偏差 0、补充场景 2/2、两遍 traces/sink 字节一致；dashboard_view hard 93/93 sem_fail=0；cross_env 三份归一化 trace+sink 哈希均 8de13ac4…43e3b。R31 已补 p2e_numeric_golden.py：8 类行为体固定硬编码黄金数值字面量，31 项断言全通过；期望由产物公式手算可复核（未从运行期输出回填），不改变 G1/G2 外部独立性口径。",
      "independence_gaps": [
        {"id": "G1 外部性", "status": "open", "detail": "oracle 实现、第二 oracle 期望向量与黄金数值字面量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为‘独立第三方实现或外部黄金向量’，当前属内部参照 oracle。黄金向量属内部手算期望，外部独立性缺口不变。"},
        {"id": "G2 身份冲突", "status": "open", "detail": "作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J/K/L 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。"},
        {"id": "G3 数值覆盖", "status": "closed", "detail": "R31 关闭、R32 复核维持：8 类行为体（tick_source/exec.order/factor.perf/src.signal/signal_pool/dashboard_view/materializer/test.runner）各配固定硬编码黄金数值向量，31 项断言全通过；审核人独立复跑 exit 0，并按产物公式手算复核 tick_source 价格序列、factor.perf perf/cum、src.signal 闭环加权、materializer 派生量一致。残余口径：该向量为同仓库内部手算期望，非外部黄金来源；外部独立性仍归 G1。"},
        {"id": "G4 空格 source", "status": "closed", "detail": "R29 已关闭：codegen_templates.py 的 dashboard_view 模板与 operators.py legacy _fresh() 均为 7 个占位格（含 seen=0）填入对应产出者 id；test_dashboard_view 显式断言 7 格 source；第二 oracle 93/93、0 偏差；R32 干净环境两遍复跑一致。"},
        {"id": "G5 文档口径", "status": "closed", "detail": "README 已同步 R25/R29 修复后口径（13/13、0 semantic_deviating、dashboard 93/93），yaml 归属修正为 t28_sequence.py；与提交 report.json 一致。"},
        {"id": "G6 跨环境确定性", "status": "closed", "detail": "R32 复核：cross_env_determinism.json 在干净 env -i + PYTHONHASHSEED=123 两遍复现，run1/run2/envc 归一化 trace+sink 哈希均 8de13ac4…43e3b、equal=true；sink 两遍字节一致 1e9302fe…f07439f。残余：仍为本机同实现，未跨实现/跨第三方比对（记入 G1）。"}
      ],
      "impact": "四入口/行为语义尚未由外部独立来源复核；R31 内部黄金数值向量补齐了 8 类行为体数值覆盖，但未消除 G1/G2 外部独立性与身份冲突保留。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；跨实现/跨环境复现确定性，记录结论后再评 P2-e。"
    }
  ],
  "r31_to_r32": {
    "closed": ["P2-e G3 数值覆盖（R31 关闭，R32 复核维持）", "H2 CLI-only 逐项穷举（R31 关闭，R32 复核维持）", "P2-e G4/G5/G6（R30 关闭，R32 复跑维持）", "V10 探针并发抖动（R32 修复：GC 隔离 + 瞬时超限透明重试留档；全量 601 passed 0 failed）"],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "hwb_r32": {
      "H_pass": h_pass, "WB_pass": wb_pass,
      "closed_residuals": ["H2"],
      "note": "R32 在 R31 25/25、14/14 基础上复核 H2 维持关闭；本轮仅修复 V10 时延探针抖动；无新不通过项。"
    },
    "corrected": "R32 复核：V10 探针并发抖动经 gc.collect()+gc.disable() 隔离与瞬时超限透明重试留档修复，全量 pytest 601 passed 0 failed exit 0，门限仍为 25ms 未放宽；H2、P2-e G3 数值向量维持 R31 关闭口径。G1 外部性/G2 身份冲突仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R32 复核 r32 托管原始件）。REQ-01/11/13/15、NC-01/02 本轮继续保留，未软化。"
  }
}
dump(OUT / "verdict.json", verdict)

progress = {
  "round": "R32 严格增量终审",
  "reviewed_at": "2026-12-20",
  "verdict": "VERDICT-68",
  "head": "a38d3ed0a11ab848e22b75934567516f4213dbe6",
  "production_head": "a3eaddfd384b266110bede948bb7bfa805982c18",
  "final_acceptance": "不通过",
  "verified_requirements": f"{req_pass}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 six_6=100/100、all_done=true；stage4 B3 n=20 all_ok；R32 45 步真实浏览器 E2E 6 张 1440×900 截图；8 类行为体内部黄金数值向量 31 断言；V10 探针 30/30 <25ms",
  "open_items": [
    "P2-e：第二 oracle 为同项目内部参照，外部第三方实现/外部黄金向量仍缺（G1）；作者兼审批人（G2）；G3 内部数值向量已补。",
    "NC-01/02：R32 45 步 E2E + 后端深度测试已覆盖 H1–25/WB1–14 改判通过，H2 CLI-only 已闭环；完整度收口须经稳定版人类终审与残余 facet 复核；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 cd62290，HEAD a38d3ed 未在托管重跑。"
  ],
  "p2c_verdict": "已关闭（R32 复核 r32 本地原始托管件：CI 50519821057 8/8、seal 50519821060 16/16，head cd62290；局限：仅本地下载件核验，未联网回拉服务端，a38d3ed 未重跑）。",
  "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现、干净环境两遍跨环境确定性哈希一致；G3 内部数值向量维持关闭；G4/G5/G6 已关闭；G1 外部性/G2 身份冲突仍在，未达规范外部第三方或外部黄金向量门槛。",
  "r31_reference": "VERDICT-67 / R31 台账仅作只读引用，本轮独立核验不沿用其结论。"
}
dump(OUT / "progress.json", progress)
print("ledger/verdict/progress written; counts:", verdict["counts"])
