"""R27 verdict.json / progress.json 生成。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R27 = ROOT / "v2/evidence/audit/reviewer-20261219-r27"

def load(n): return json.loads((R27 / f"{n}.json").read_text(encoding="utf-8"))
cl, rl, hw, nc, st = (load(x) for x in ["constraints-ledger","requirements-ledger","hwb-ledger","nc-ledger","stage-ledger"])

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed

verdict = {
  "review_round": "R27",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "f876eda47df58f7e09ebea147925b1164b83e480",
  "head_parent": "010d0376e8681f8c07d2d7627d28a92c346d526f",
  "head_grandparent": "4a095d8f3f26066689f3e7f6a744c87ed65b8ce4",
  "production_head": "010d0376e8681f8c07d2d7627d28a92c346d526f",
  "boundary_note": "工作树干净（仅新增 reviewer-20261219-r27 目录）；4a095d8..010d037 含 R26 审核包、第二 oracle README 同步/cross-env 证据、UI E2E 工具与证据/6 截图、test-first-manifest；010d037..HEAD 仅 9 个 r26 hosted 证据文件；v2/engine diff 0 行；无引擎/meta/resources 生产改动；旧 VERDICT-55–62 只读保留，未改写；不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "method": "严格二元（通过/不通过）；不继承 R26 结论；关键命令、第二 oracle 管线、24 步真实浏览器 E2E 与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "597 passed in 190.36s，exit 0（R27 本地全量套件复跑，raw/pytest-full.log）。",
    "governance": "126 passed in 40.71s，exit 0（governance/lock_outside_files/lock_rework/lock_trust_root/r20_governance_gates/formation_block）。",
    "unittest_discover": "11 tests OK，exit 0；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed exit 1（LOCK_MISMATCH，本轮 /tmp/base-lock-before-r24.json 基线文件不存在，基线 LOCK_OK 无法复证，记为未执行/局限，不记 pass）；PENDING-APPROVALS.json items=[]；seal.lock.json sha ec1c3c50…1b8bb；DECISION-I/J status=approved，approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异非作者 lead。",
    "verify_artifacts": "cli.py verify mismatches=[] exit 0；0 不一致。",
    "independent_oracle": "stdlib-only 旧字节快照 oracle：15 产物 sha256/bytes 比对 ok，mutation_self_test detected=true。",
    "ci_r1_r7": "R1–R7 全部 true（本地与托管 seal step11 一致）。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标。",
    "layers": "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]。",
    "first_gate": "checked，violations=[]（0 违规）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]，rejects_invalid=true。",
    "stage3": "templates_total=100，six_6=100，templates_done_six=100，regen_mismatch=[]，all_done=true（与托管 seal step12 一致）。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（与托管 seal step13 一致）。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true。",
    "v10": "30 轮 median 5.7733 / p95 6.363 / max 6.4538 ms，all_under_limit=true（<25ms）。",
    "ui_e2e": "Playwright + Chromium headless（/usr/local/bin/chromium），viewport 1440×900；真实点击 + expect_response API 断言，非纯 DOM 假断言。本轮重跑 24 步全 true、all_ok=true、engine_errors=[]，exit 0；定向 pytest test_ui_e2e_browser 1 passed 15.23s。6 张截图 1440×900：01-canvas/02-validated/03-applied/04-canvas-after-apply/05-extended-controls/06-canvas-after-delete。关键步：19 autofix ok；20 预览 hash 750043c9…cc129e4 + readonly；21 观测叠加默认关闭(before false)→切换可见(after true)；22 底部 8 页签 + 状态栏『体:16 | 校验:通过 | 测试:通过 | 生成哈希:750043c9530e | 发布:Published』；23 侧栏折叠/恢复；24 删除 selected=probe.ui_r18、gone=true、apply_requested=true。",
    "second_oracle_rerun": (
      "R27 在干净环境（env -i PATH HOME=/tmp LANG=C，PYTHONHASHSEED=123）重跑第二语义 oracle：13/13 consistent、"
      "semantic_deviating=[]、supplementary_total=2、supplementary_deviating=[]、determinism_all_equal=true；"
      "expected.json sha256 9abab65d…0b43a2ff，与提交件字节一致；sink.factor JSONL sha256 1e9302fe…f07439f；"
      "run1 与 envc 归一化 traces 与 sink 文件逐拍字节一致（raw/second-oracle-rerun/）。静态扫描：second_oracle 仅 import json/math/pathlib/t28_sequence，"
      "不导入 v2/legacy/generator/生成物/旧 golden；t28_sequence 仅 copy/pathlib/yaml 读 body.yaml；subject_runner 为受试执行器，不读 oracle 期望；compare 仅 argparse/json/math/pathlib/typing。"
      "dashboard_view 运行态：已收到事件的 ma20 格 source=factor_calc；其余 6 格 zero-event（seen=0/payload=null）source=''，"
      "oracle 按『未收到事件的格如何占位未规定』不作硬断言；config 注释『每格带 source』对空格是否必须带产出者 id 未被独立核对。"
    ),
    "hosted": (
      "R27 实读 v2/evidence/r26/hosted/ 原始件并解压核对：CI run 50491058298（workflow 459984255，repo 3588787395/unifiedsystem，"
      "head 010d0376e8681f8c07d2d7627d28a92c346d526f，push，completed/success，job verify 8/8 success）；"
      "v2-seal run 50491058331（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。"
      "9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过；step9 pytest 597 passed + unittest Ran 11；step10 layers+first gate；"
      "step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 all_ok；两个 zip 逐步正文与散落日志一致；"
      "无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。"
      "证据局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 010d037，当前 HEAD f876eda 未在托管重跑。"
    )
  },
  "counts": {
    "requirements_pass": rp, "requirements_fail": rf,
    "constraints_pass": cp, "constraints_fail": cf,
    "H_total": 25, "H_pass": hp, "H_fail": hf,
    "WB_total": 14, "WB_pass": wp, "WB_fail": wf,
    "nc_total": 13, "nc_closed": nc_closed, "nc_open": nc_open
  },
  "blocking_items": [
    "P2-e：第二 oracle 虽文档/config 推导、子进程隔离并在干净环境复现 13/13、跨环境确定性已复现，但仍为同项目 mentor-agent 内部参照，未达规范“独立第三方实现或外部黄金向量”门槛；作者同时是 seal 审批人，参照方与审批方未分离；非文档可推导行为体缺黄金数值向量；空格 zero-event source 未被独立核对；语义正确性尚未由外部独立来源复核。",
    "REQ-01/11/13/15 与 NC-01/02：部分 H/WB 已由 24 步 E2E 直接证据改判，但人工界面与自由工作台完整度仍未逐项闭环；四入口一致性、阶段四件封存、业务铺开真实运行证据仍有缺口；稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass",
      "closed": True,
      "fact": "I/J 两单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；pending=0；CI 白名单+预提交钩子+违规测试齐备。R27 复核 r26 托管 seal 50491058331 step6 结界锁通过，与本地锁状态一致。",
      "boundary": "本轮基线锁文件 /tmp/base-lock-before-r24.json 不存在，基线 LOCK_OK 未能复证（记局限/未执行，不记 pass）；审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存；复证基线锁一致。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "R27 实读并解压 v2/evidence/r26/hosted/ 原始件：CI run 50491058298（head 010d0376…526f，push，completed/success，job verify 8/8 success）；"
        "v2-seal run 50491058331（head 010d0376…526f，push，completed/success，job seal 16/16 success）。"
        "9 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 passed + unittest Ran 11；"
        "step10 layers 报告+先测后开发门禁；step11 R1–R7 true；step12 stage3 six_6_delete_keeps_others_run=100、all_done=true；"
        "step13 stage4 B3_n=20、rollback_ok=true、engine_participates=false、all_ok=true；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。"
      ),
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 010d037，当前 HEAD f876eda 未在托管重跑。",
      "impact": "托管门禁在 010d037 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail",
      "closed": False,
      "fact": (
        "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。"
        "第二语义 oracle 已提交并由 R27 在干净环境（hashseed 123）重跑：13/13 consistent、语义偏差 0、补充场景 2/2、跨环境 traces/sink 字节一致；"
        "期望向量由设计文档 + config 行为规格推导（factor_calc SMA20 手算 101.575/101.45/101.5、test.runner 30/45/15、materializer 快照逐拍等），"
        "expected.json 与提交件字节一致，未回填修复后输出；修复只改实现（codegen_templates/operators/重生成 artifact），未改 oracle 期望。"
      ),
      "independence_gaps": [
        {"id": "G1 外部性", "status": "open", "detail": "oracle 实现与期望向量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为“独立第三方实现或外部黄金向量”，当前属内部参照 oracle。"},
        {"id": "G2 身份冲突", "status": "open", "detail": "作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。"},
        {"id": "G3 数值覆盖", "status": "open", "detail": "README §8 列出 8 类行为体的公式/规则不能仅凭设计文档推导（tick_source 价格、exec.order qty/position、factor.perf perf/cum、src.signal 闭环加权、signal_pool 入池/到期、dashboard 内部结构、materializer 派生量、test.runner 载荷字段）；oracle 对这些只做弱断言/结构观察，其运行期数值语义未被黄金向量独立核对。"},
        {"id": "G4 空格 source", "status": "open", "detail": "dashboard_view 六格 zero-event（seen=0/payload=null）source=''，oracle 按占位未规定不作断言；config 注释『每格带 source（产出者 id）』对空格是否必须带产出者 id 未被黄金向量独立核对。"},
        {"id": "G5 文档口径", "status": "closed", "detail": "R27 复核：README 已同步 R25 修复后口径（13/13、0 semantic_deviating），yaml 归属修正为 t28_sequence.py；与提交 report.json 一致。"},
        {"id": "G6 跨环境确定性", "status": "partial", "detail": "R27 复核：cross_env_determinism.json 在干净 env -i + PYTHONHASHSEED=123 复现，run1/envc 归一化 traces/sink 字节一致、equal=true；但仍为本机同实现，未跨环境/跨实现/跨第三方比对。"}
      ],
      "impact": "四入口/行为语义尚未由外部独立来源复核；非文档可推导行为体的数值正确性仍无黄金向量核对；第二 oracle 部分缓解了旧字节快照自证问题，但未消除 P2-e 保留。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；补齐非可推导行为体的黄金数值向量；对空格 zero-event source 给出规定并独立核对；跨实现/跨环境复现确定性，记录结论后再评 P2-e。"
    }
  ],
  "r26_to_r27": {
    "closed": [],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "hwb_r27_flips": {
      "H_pass_new": ["H9", "H11", "H17", "H18", "H19", "H20", "H22"],
      "WB_pass_new": ["WB8"],
      "note": "R27 仅将 24 步真实浏览器 E2E 直接证据覆盖的条目改判通过；未在证据内的 H/WB 继续不通过，逐条缺口见 hwb-ledger。"
    },
    "corrected": "R26 判 P2-e 不通过的六项缺口中，R27 复核 G5（README 口径）已关闭、G6（跨环境确定性）已在干净环境复现缩小；G1 外部性/G2 身份冲突/G3 数值覆盖/G4 空格 source 仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R27 复核 r26 托管原始件）。REQ-01/11/13/15、NC-01/02、H/WB 未闭项本轮继续保留，未软化。"
  }
}

(R27 / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

progress = {
  "round": "R27 严格增量复审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-63",
  "head": "f876eda47df58f7e09ebea147925b1164b83e480",
  "production_head": "010d0376e8681f8c07d2d7627d28a92c346d526f",
  "final_acceptance": "不通过",
  "verified_requirements": f"{rp}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 six_6=100/100、all_done=true；stage4 B3 n=20 all_ok；R27 24 步真实浏览器 E2E 6 张 1440×900 截图",
  "open_items": [
    "P2-e：第二 oracle 为同项目内部参照，外部第三方实现/外部黄金向量仍缺；非可推导行为体缺黄金数值向量；作者兼审批人；空格 source 未核对。",
    "NC-01/02：部分 H/WB 已由 24 步 E2E 直接证据改判，其余 H1–H8/H10/H12–H16/H21/H23/H25 与 WB1–7/WB14 完整度未逐项闭环；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 010d037，HEAD f876eda 未在托管重跑；基线锁本轮不可复证。"
  ],
  "p2c_verdict": "已关闭（R27 复核 r26 本地原始托管件：CI 50491058298 8/8、seal 50491058331 16/16，head 010d037；局限：仅本地下载件核验，未联网回拉服务端，f876eda 未重跑）。",
  "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现、干净环境跨环境确定性已复现；外部性/身份冲突/数值覆盖/空格 source 缺口仍在，未达规范外部第三方或外部黄金向量门槛。",
  "r26_reference": "VERDICT-62 / R26 台账仅作只读引用，本轮独立核验不沿用其 P2-e 结论。"
}
(R27 / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("verdict/progress written")
