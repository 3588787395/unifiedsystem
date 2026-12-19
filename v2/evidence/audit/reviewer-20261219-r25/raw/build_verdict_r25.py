"""R25 verdict.json / progress.json 生成。"""
from __future__ import annotations
import json, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R25 = ROOT / "v2/evidence/audit/reviewer-20261219-r25"

def load(n): return json.loads((R25 / f"{n}.json").read_text(encoding="utf-8"))
cl, rl, hw, nc, st = (load(x) for x in ["constraints-ledger","requirements-ledger","hwb-ledger","nc-ledger","stage-ledger"])

def cnt(lst): return sum(x["verdict"]=="pass" for x in lst), sum(x["verdict"]=="fail" for x in lst)
cp,cf=cnt(cl["constraints"]); rp,rf=cnt(rl["requirements"]); hp,hf=cnt(hw["H"]); wp,wf=cnt(hw["WB"])
nc_closed=sum(x["closed"] for x in nc["ncs"]); nc_open=len(nc["ncs"])-nc_closed

verdict = {
  "review_round": "R25",
  "reviewed_at": "2026-12-19",
  "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
  "head": "67414f92f04ab5fac86551c82afc93b8b15131fd",
  "head_parent": "7dd77b26ad0b2747c62ae807cecda0cde4839278",
  "production_head": "67414f92f04ab5fac86551c82afc93b8b15131fd",
  "boundary_note": "工作树干净；7dd77b2..67414f9 仅证据/审核文件（R24 复核包、r24/hosted 原始托管证据、探针重生成证据），无生产代码改动；v2/engine 对 9c1531c diff 0 行；旧 VERDICT-55–60 只读保留，未改写。",
  "method": "严格二元（通过/不通过）；不继承 R24 结论；关键命令与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。不代签、不 seal、不改生产实现/锁/审批/历史裁决。",
  "final_verdict": "不通过",
  "final_verdict_label": "不通过 / 不合格",
  "measured": {
    "pytest_full": "597 passed in 217.33s，exit 0（R24 全量套件；R25 未重跑重型套件，沿用 R24 本地复跑结论）。",
    "governance": "126 passed（exit 0）：governance/lock_outside_files/lock_rework/lock_trust_root/r20_governance_gates/formation_block。",
    "unittest_discover": "11 tests OK（exit 0）；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例。",
    "lock": "无基线 fail-closed exit 1；带可信基线 /tmp/base-lock-before-r24.json LOCK_OK exit 0；PENDING-APPROVALS.json items=[]；seal.lock.json sha ec1c3c50…1b8bb。",
    "verify_artifacts": "exit 0，0 不一致；引擎基线九文件 sha256 全等；cli.py verify mismatches=[]。",
    "ci_r1_r7": "R1–R7 全部 true（本地与托管 seal step11 一致）。",
    "loc": "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标。",
    "layers": "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]。",
    "first_gate": "checked 27，violations=[]（0 违规）。",
    "bootstrap": "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]，rejects_invalid=true。",
    "stage3": "templates_total=100，live_effect_observed=100（85 event+15 sink），legacy_factory_calls=0，loaded_from_generated_module=100，six_6=100，templates_done_six=100，all_done=true（本地与托管 seal step12 一致）。",
    "stage4": "B3 n=20，L1/behavior 哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（本地与托管 seal step13 一致）。",
    "t28_behavior": "total 13，matched 13，exact_state 13，all_equivalent=true；discrimination_self_test=true，spec_oracle_ok=true。",
    "ui_e2e": "真实 Chromium headless，18 步全 true，engine_errors=[]，outputs_count=26，4 张 1440×900 PNG。",
    "v10": "30 轮 median 4.7329 / p95 4.9272 / max 5.6519 ms，all_under_limit=true（<25ms）。",
    "oracle": "stdlib-only（仅 hashlib/json/sys/tempfile/shutil/pathlib），15 产物 sha256/bytes 与四入口 digest/artifact_digest 比对 ok；mutation_self_test detected=true。",
    "second_oracle_draft": (
      "未提交草稿 v2/evidence/p2-e/second-oracle/：report.json 称 13 体 2/13 一致、11 偏差；381 hard failure 中 165 为 oracle 未知检查类型；"
      "两次独立进程确定性一致。未提交 HEAD，R25 未独立重跑；不构成外部独立参照。"
    ),
    "hosted": (
      "R25 实读 v2/evidence/r24/hosted/ 原始件并解压核对：CI run 50483580649（head 7dd77b2，completed/success，8/8 success）；"
      "v2-seal run 50483580629（head 7dd77b2，completed/success，16/16 success）。8 文件 sha256/bytes 与 hosted-evidence-meta.json 一致；"
      "step6 结界锁通过；step9 pytest 597 + unittest 11；step10 layers+first gate；R1–R7 true；stage3 six_6=100 all_done；stage4 B3 n=20 all_ok；"
      "zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无凭据泄露。"
      "证据局限：仅核验本地原始下载件，未再联网回拉服务端复核；托管 run head 为 7dd77b2（67414f9 父提交）；"
      "r24-summary.json 自述的 50483202625/50483202584 两轮无本地原始件，未能复核。"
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
    "P2-e：外部第三方独立参照实现/黄金向量仍缺；oracle 为同作者当前输出的字节快照自证，只证字节稳定、不证语义正确；四入口 digest 取自 v2 流水线证据 JSON。未提交的第二 oracle 草稿覆盖不全（165/381 为未知检查类型），11 偏差归属未复核。",
    "REQ-01/11/13/15 与 NC-01/02：H/WB 人工界面与自由工作台完整度未实现；四入口一致性、阶段四件封存、业务铺开真实运行证据仍有缺口；稳定版人类终审未完成。"
  ],
  "p_items": [
    {
      "id": "G6 / P0-6（结界上锁，测试版口径）",
      "verdict": "pass",
      "closed": True,
      "fact": "I/J 两单 status=approved；approvers=[mentor-agent:o_000bLRTX9Lw, independent-auditor:o_000bBfP5VeO]，互异且非作者 lead；基线 LOCK_OK exit 0；pending=0；CI 白名单+预提交钩子+违规测试齐备。R25 托管 seal 50483580629 step6 结界锁通过，与本地锁状态一致。",
      "boundary": "审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类。",
      "reopen": "稳定版放行前须由人类（≥2 人、互异、非作者）书面审批并封存。"
    },
    {
      "id": "P2-c（托管 v2-seal 门禁）",
      "verdict": "pass",
      "closed": True,
      "fact": (
        "R25 实读并解压 v2/evidence/r24/hosted/ 原始件：CI run 50483580649（workflow 459984255，repo 3588787395/unifiedsystem，head 7dd77b26…4839278，push/attempt 1，completed/success，job verify 8/8 success）；"
        "v2-seal run 50483580629（workflow 459984256，同 repo，head 7dd77b26…4839278，push/attempt 1，completed/success，job seal 16/16 success）。"
        "8 文件 sha256/bytes 与 hosted-evidence-meta.json 全等；step6 结界锁校验通过（7 组结界文件与锁一致、无待审批）；step9 pytest 597 passed + unittest Ran 11；"
        "step10 layers 报告+先测后开发门禁；step11 R1–R7 true；step12 stage3 six_6_delete_keeps_others_run=100、legacy_factory_calls=0、all_done=true；"
        "step13 stage4 B3_n=20、rollback_ok=true、engine_participates=false、all_ok=true；两个 zip 逐步正文与散落日志一致；无 skipped/continue-on-error/|| true；无 ghp_/github_pat_/Authorization 泄露（token ***/basic *** 脱敏）。"
      ),
      "limitation": "仅核验本地原始下载件，未再联网回拉服务端 run 结论；托管 run head 为 7dd77b2（67414f9 的父提交），67414f9 本身未在托管重跑；r24-summary.json 自述的 50483202625/50483202584 两轮无本地原始件，未复核。",
      "impact": "托管门禁在 7dd77b2 上取得可独立复核的绿证；上述局限不改变本轮测试版口径结论。",
      "reopen": "稳定版放行前应在最终生产提交上重跑托管 CI/v2-seal 并留存原始件；如服务端可复核，补回拉结论。"
    },
    {
      "id": "P2-e（T2-8 独立性保留）",
      "verdict": "fail",
      "closed": False,
      "fact": (
        "T2-8 13/13 matched、exact_state 13、all_equivalent=true、discrimination_self_test=true、spec_oracle_ok=true。"
        "v2/tools/independent_oracle.py 为 stdlib-only 不导入 v2；黄金表覆盖 15 产物 sha256/bytes 与四入口 digest/artifact_digest，变异自检检出=true；"
        "但黄金向量由同一实现当前输出记录，非外部第三方参照，只证字节稳定、不证语义正确。"
        "工作树另有未提交草稿 v2/evidence/p2-e/second-oracle/（author mentor-agent:o_000bLRTX9Lw，未读 legacy/生成器/生成物期望）；"
        "其 report.json 称 13 个生成体 2/13 语义一致、11 偏差，381 项 hard failure 中 165 项为 oracle 侧‘未知检查类型’；两次独立进程确定性一致。"
        "该草稿未提交 HEAD、R25 未独立重跑其管线；不构成外部独立语义参照。"
      ),
      "independence": "内部等价、内部字节快照、独立规范 oracle 与未提交的第二 oracle 草稿均不替代外部独立第三方语义复核。",
      "impact": "四入口/行为语义未经外部独立来源复核；第二 oracle 草稿还存在检查类型覆盖不全，11 个偏差未能区分实现问题与 oracle 缺口。",
      "reopen": "引入外部第三方独立参照实现或独立采集的黄金向量并完成对照；补齐第二 oracle 检查类型覆盖、重跑并复核偏差归属，记录结论。"
    }
  ],
  "r24_to_r25": {
    "closed": ["P2-c"],
    "retained_open": ["REQ-01", "REQ-11", "REQ-13", "REQ-15", "NC-01", "NC-02", "P2-e"],
    "downgraded": [],
    "corrected": "R24 因本地无托管原始件判 P2-c 不通过；R25 实读/解压 v2/evidence/r24/hosted/ 原始件并核对 run/head/步骤表/日志/zip/sha/凭据，P2-c 改判通过/关闭。R24 保留的 P2-e、REQ-01/11/13/15、NC-01/02、H/WB 未闭项本轮继续保留，未软化。"
  }
}

(R25 / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

progress = {
  "round": "R25 严格增量复审",
  "reviewed_at": "2026-12-19",
  "verdict": "VERDICT-61",
  "head": "67414f92f04ab5fac86551c82afc93b8b15131fd",
  "production_head": "67414f92f04ab5fac86551c82afc93b8b15131fd",
  "final_acceptance": "不通过",
  "verified_requirements": f"{rp}/17",
  "green_bodies": "15 常驻+生成业务体；stage3 活部署 live_effect 100/100、six_6=100/100、all_done=true；浏览器 E2E 新体 probe.ui_r18 进引擎、outputs_count=26、engine_errors=[]",
  "open_items": [
    "P2-e：外部第三方独立参照/黄金向量仍缺；oracle 为内部字节快照自证，不证语义正确。",
    "NC-01/02：H1–H25 人工界面与 WB1–14 自由工作台完整度未实现；REQ-01/11/13/15 保留缺口。",
    "稳定版人类终审未完成；托管 run head 为 7dd77b2，67414f9 未在托管重跑。"
  ],
  "p2c_verdict": "已关闭（R25 本地原始托管件核验通过：CI 50483580649 8/8、seal 50483580629 16/16，head 7dd77b2；局限：仅本地下载件核验，未联网回拉服务端）。",
  "p2e_verdict": "未关闭（保留）：已补 stdlib-only 黄金向量比对器+变异分辨力自检+独立规范 oracle；外部独立实现/黄金向量仍未取得。",
  "r24_reference": "VERDICT-60 / R24 台账仅作只读引用，本轮独立核验不沿用其 P2-c 结论。"
}
(R25 / "progress.json").write_text(json.dumps(progress, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print("verdict/progress written")
