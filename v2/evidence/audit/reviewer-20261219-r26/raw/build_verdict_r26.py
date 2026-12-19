"""R26 verdict.json / progress.json 生成。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R26 = ROOT / "v2/evidence/audit/reviewer-20261219-r26"

def load(n): return json.loads((R26 / f"{n}.json").read_text(encoding="utf-8"))
cl, rl, hw, nc, st = (load(x) for x in ["constraints-ledger","requirements-ledger","hwb-ledger","nc-ledger","stage-ledger"])

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed

verdict = {
  "review_round": "R26",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "4a095d8f3f26066689f3e7f6a744c87ed65b8ce4",
  "head_parent": "b4f4899713bcbee499bf8914112d67649bb89431",
  "head_grandparent": "67414f92f04ab5fac86551c82afc93b8b15131fd",
  "production_head": "4a095d8f3f26066689f3e7f6a744c87ed65b8ce4",
  "boundary_note": "工作树干净（仅新增 reviewer-20261219-r26 目录）；b4f4899..4a095d8 仅 r25 托管证据 10 文件；67414f9..b4f4899 含 R25 修复（codegen_templates/operators/重生成 artifact）与证据；v2/engine 对 9c1531c diff 0 行；旧 VERDICT-55–61 只读保留，未改写；不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "method": "严格二元（通过/不通过）；不继承 R25 结论；关键命令、第二 oracle 管线与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "597 passed in 223.41s，exit 0（R26 本地全量套件复跑）。",
    "governance": "126 passed in 26.94s，exit 0（governance/lock_outside_files/lock_rework/lock_trust_root/r20_governance_gates/formation_block）。",
    "unittest_discover": "11 tests OK in 5.905s，exit 0；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed exit 1（LOCK_MISMATCH，缺可信基线）；带可信基线 /tmp/base-lock-before-r24.json LOCK_OK exit 0；PENDING-APPROVALS.json items=[]；seal.lock.json sha ec1c3c50…1b8bb。",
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
    "v10": "30 轮 median 4.7393 / p95 5.4211 / max 8.7441 ms，all_under_limit=true（<25ms）。",
    "second_oracle_rerun": (
      "独立环境重跑第二语义 oracle（second_oracle → subject_runner hashseed 1/7 → compare）："
      "summary bodies_total=13，consistent_total=13，semantic_deviating=[]，supplementary_total=2，"
      "supplementary_deviating=[]，determinism_all_equal=true；expected.json sha256 9abab65d…0b43a2ff，"
      "与提交件字节一致；sink.factor JSONL sha256 1e9302fe…f07439f，两进程字节一致。"
      "静态扫描：second_oracle 仅 import json/math/pathlib/t28_sequence，不导入 v2/legacy/generator/生成物/旧 golden；"
      "t28_sequence 仅 copy/pathlib/yaml 读 body.yaml；subject_runner 为受试执行器（import v2.meta.assemble/load_config、importlib 加载生成物），不读 oracle 期望；compare 仅 argparse/json/math/pathlib/typing。"
      "dashboard_view 运行态：已收到事件的 ma20 格 source=factor_calc；其余 6 格 zero-event（seen=0/payload=null）source=''，"
      "oracle 按『未收到事件的格如何占位未规定』不作硬断言；config 注释『每格带 source』对空格是否必须带产出者 id 未被独立核对。"
    ),
    "hosted": (
      "R26 实读 v2/evidence/r25/hosted/ 原始件并解压核对：CI run 50487544143（workflow 459984255，repo 3588787395/unifiedsystem，"
      "head b4f4899713bcbee499bf8914112d67649bb89431，push，completed/success，job verify 8/8 success）；"
      "v2-seal run 50487544188（workflow 459984256，同 repo，同 head，push，completed/success，job seal 16/16 success）。"
      "8 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁通过；step9 pytest 597 + unittest 11；step10 layers+first gate；"
      "step11 R1–R7 true；step12 stage3 six_6=100 all_done；step13 stage4 B3_n=20 all_ok；zip 逐步正文与散落日志一致；"
      "无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露。"
      "证据局限：仅核验本地原始下载件，未联网回拉服务端；托管 run head 为 b4f4899，当前 HEAD 4a095d8 未在托管重跑。"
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
    "P2-e：第二 oracle 虽改为文档/config 推导、子进程隔离并复现 13/13，但仍为同项目 mentor-agent 内部参照，未达规范“独立第三方实现或外部黄金向量”门槛；作者同时是 seal 审批人，参照方与审批方未分离；非文档可推导行为体缺黄金数值向量；语义正确性尚未由外部独立来源复核。",
    "REQ-01/11/13/15 与 NC-01/02：H/WB 人工界面与自由工作台完整度未实现；四入口一致性、阶段四件封存、业务铺开真实运行证据仍有缺口；稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass",
      "closed": True,
      "fact": "I/J 两单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；基线 LOCK_OK exit 0；pending=0；CI 白名单+预提交钩子+违规测试齐备。R26 复核 R25 托管 seal 50487544188 step6 结界锁通过，与本地锁状态一致。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "R26 实读并解压 v2/evidence/r25/hosted/ 原始件：CI run 50487544143（head b4f48997…4839278，push，completed/success，job verify 8/8 success）；"
        "v2-seal run 50487544188（head b4f48997…4839278，push，completed/success，job seal 16/16 success）。"
        "8 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 passed + unittest Ran 11；"
        "step10 layers 报告+先测后开发门禁；step11 R1–R7 true；step12 stage3 six_6_delete_keeps_others_run=100、all_done=true；"
        "step13 stage4 B3_n=20、rollback_ok=true、engine_participates=false、all_ok=true；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露（token ***/basic *** 脱敏）。"
      ),
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 b4f4899，当前 HEAD 4a095d8 未在托管重跑。",
      "impact": "托管门禁在 b4f4899 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail",
      "closed": False,
      "fact": (
        "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。"
        "第二语义 oracle 已提交并由 R26 在独立环境重跑：13/13 consistent、语义偏差 0、补充场景 2/2、两次独立进程确定性一致；"
        "期望向量由设计文档 + config 行为规格推导（factor_calc SMA20 手算 101.575/101.45/101.5、test.runner 30/45/15、materializer 快照逐拍等），"
        "expected.json 与提交件字节一致，未回填修复后输出；修复只改实现（codegen_templates/operators/重生成 artifact），未改 oracle 期望。"
      ),
      "independence_gaps": [
        "外部性不足：oracle 实现与期望向量均出自同一仓库、同一 AI 开发会话内的 mentor-agent（非 lead，但属同项目代理）；无外部第三方实现代码、无独立采集的黄金数据集/人工参照，规范门槛为“独立第三方实现或外部黄金向量”，当前属内部参照 oracle。",
        "身份冲突：作者 mentor-agent:o_000bLRTX9Lw 同时是 DECISION-I/J 两名审批人之一，参照方与审批方未分离，独立性未被机器规则强制。",
        "数值覆盖不全：README §8 列出 8 类行为体的公式/规则不能仅凭设计文档推导（tick_source 价格、exec.order qty/position、factor.perf perf/cum、src.signal 闭环加权、signal_pool 入池/到期、dashboard 内部结构、materializer 派生量、test.runner 载荷字段）；oracle 对这些只做弱断言/结构观察，其运行期数值语义未被黄金向量独立核对。",
        "文档口径不一致：README §4/§5 与头部仍保留修复前 12/13、dashboard_view 偏差叙述，与提交 report.json（13/13、0 语义偏差）不符；README §1 把 yaml 归到 second_oracle，实际 yaml 在 t28_sequence。",
        "确定性仅在本机两子进程（PYTHONHASHSEED 1/7）之间验证，未跨环境/跨实现比对。",
        "dashboard_view 六格 zero-event（seen=0/payload=null）source=''，oracle 按占位未规定不作断言；config 注释『每格带 source（产出者 id）』对空格是否必须带产出者 id 未被黄金向量独立核对。"
      ],
      "impact": "四入口/行为语义尚未由外部独立来源复核；非文档可推导行为体的数值正确性仍无黄金向量核对；第二 oracle 部分缓解了旧字节快照自证问题，但未消除 P2-e 保留。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量（非同一仓库/会话产出）并完成对照；参照方与审批方分离；补齐非可推导行为体的黄金数值向量；同步 README 口径；跨环境复现确定性，记录结论后再评 P2-e。"
    }
  ],
  "r25_to_r26": {
    "closed": ["P2-c"],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "corrected": "R25 判 P2-e 不通过的依据为旧 oracle 字节快照自证；R26 复核第二 oracle 已改为文档/config 推导并独立复跑 13/13，但外部性/身份冲突/数值覆盖/文档口径缺口仍在，P2-e 继续保留不通过。P2-c 维持通过/关闭（R26 复核 r25 托管原始件）。REQ-01/11/13/15、NC-01/02、H/WB 未闭项本轮继续保留，未软化。"
  }
}

(R26 / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

progress = {
  "round": "R26 严格增量复审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-62",
  "head": "4a095d8f3f26066689f3e7f6a744c87ed65b8ce4",
  "production_head": "4a095d8f3f26066689f3e7f6a744c87ed65b8ce4",
  "final_acceptance": "不通过",
  "verified_requirements": f"{rp}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 six_6=100/100、all_done=true；stage4 B3 n=20 all_ok；浏览器 E2E 证据沿用 R24/R25 留存件",
  "open_items": [
    "P2-e：第二 oracle 为同项目内部参照，外部第三方实现/外部黄金向量仍缺；非可推导行为体缺黄金数值向量；作者兼审批人。",
    "NC-01/02：H1–H25 人工界面与 WB1–14 自由工作台完整度未实现；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 b4f4899，HEAD 4a095d8 未在托管重跑。"
  ],
  "p2c_verdict": "已关闭（R26 复核 r25 本地原始托管件：CI 50487544143 8/8、seal 50487544188 16/16，head b4f4899；局限：仅本地下载件核验，未联网回拉服务端，4a095d8 未重跑）。",
  "p2e_verdict": "未关闭（保留）：第二 oracle 文档/config 推导、子进程隔离、13/13 复现，但外部性/身份冲突/数值覆盖/文档口径缺口仍在，未达规范外部第三方或外部黄金向量门槛。",
  "r25_reference": "VERDICT-61 / R25 台账仅作只读引用，本轮独立核验不沿用其 P2-e 结论。"
}
(R26 / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("verdict/progress written")
