"""R23 VERDICT-59 裁决书生成：读台账逐条二元，证据/缺口精确到条目。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R23 = ROOT / "v2/evidence/audit/reviewer-20261219-r23"
OUT = ROOT / "v2/evidence/audit/VERDICT-59-r23-strict-final-audit.md"

def load(n): return json.loads((R23 / f"{n}.json").read_text(encoding="utf-8"))
cl=load("constraints-ledger"); rl=load("requirements-ledger"); hw=load("hwb-ledger"); nc=load("nc-ledger"); st=load("stage-ledger"); vd=json.loads((R23/"verdict.json").read_text(encoding="utf-8"))
LB={"pass":"通过","fail":"不通过"}

def ev_text(e):
    if not e: return "—"
    if isinstance(e, list): return "；".join(ev_text(x) for x in e)
    g=e.get("gap")
    if g:
        desc=g.get('desc') or e.get('excerpt'); return f"缺口：{desc} ｜ 影响：{g.get('impact','')} ｜ 复验：{g.get('retest','')}"
    if e.get("kind")=="gap": return f"缺口：{e.get('excerpt','')}（{e.get('ref') or '—'}）"
    return f"证据：{e.get('excerpt','')}（{e.get('evidence_file') or e.get('ref') or '—'}）"

L=[]; A=L.append
A("# VERDICT-59 · R23 严格复审裁决书（统一体系统 v2）")
A("")
A(f"## 最终验收结论：**{vd['final_verdict']}**（{vd['final_verdict_label']}）")
A("")
A(f"- 复核轮次：{vd['review_round']}；复核时间：{vd['reviewed_at']}；复核人：{vd['reviewer']}。")
A(f"- 检出工作树 HEAD：`{vd['head']}`（父 `{vd['head_parent']}`）；整改生产提交 `{vd['production_head']}`（祖父 `{vd['head_grandparent']}`）。")
A("- 裁决方法：严格二元（通过/不通过）；不继承 R22 结论；关键命令独立复跑；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。不代签、不 seal、不改生产实现/锁/审批/历史裁决。")
A("")
c=vd["counts"]
A("### 计数总览")
A(f"- 需求源 17：通过 **{c['requirements_pass']}** / 不通过 **{c['requirements_fail']}**。")
A(f"- 约束 99：通过 **{c['constraints_pass']}** / 不通过 **{c['constraints_fail']}**。")
A(f"- H 25：通过 **{c['H_pass']}** / 不通过 **{c['H_fail']}**；WB 14：通过 **{c['WB_pass']}** / 不通过 **{c['WB_fail']}**。")
A(f"- NC 13：关闭 **{c['nc_closed']}** / 未关闭 **{c['nc_open']}**。")
A("")

A("## 一、复跑命令与实测结果（exit / 关键输出 / 日志）")
A("")
A("| 命令/探针 | exit | 关键输出 | 日志 |")
A("|---|---|---|---|")
m=vd["measured"]
rows=[
 ("git rev-parse HEAD / status / diff", "0", f"HEAD {vd['head']}；v2/engine 对 82642c2 diff 0 行（引擎零改动）", "raw/dirty-tree.log"),
 ("python3 v2/tools/lock.py status", "1", "LOCK_MISMATCH 12；三单 pending；approvers=[]；无 signer；未 seal", "raw/lock-status.log"),
 ("python3 tools/verify_artifacts.py --all；cli.py verify", "0", "0 不一致；引擎基线九文件 sha256 全等；mismatches=[]", "raw/verify-artifacts.log"),
 ("python3 -m pytest v2/tests -q", "1", "595 passed / 1 failed；唯一失败为 designer_api 端口绑定冲突，隔离复跑 3 passed；R22 四项 stage3 all_done 失败已不在 FAILED", "raw/pytest-full.log"),
 ("python3 -X utf8 -m unittest discover -s v2/tests -q", "0", "11 tests OK", "raw/unittest-discover.log"),
 ("治理/锁/分级审批子集 pytest", "0", "126 passed", "raw/governance.log"),
 ("python3 v2/tools/test_first_gate.py check", "0", "checked 27，violations=[]（0 违规）", "raw/test-first-gate.log"),
 ("python3 v2/tools/test_layers_report.py --json", "0", "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]", "raw/layers.log"),
 ("python3 v2/tools/loc.py", "0", "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标", "raw/loc.log"),
 ("python3 v2/tools/ci_r1_r7.py", "0", "R1–R7 true", "raw/ci-r1-r7.log"),
 ("python3 v2/tools/bootstrap_probe.py", "0", "runtime_load 15/15 all_ok，body_count=15，l1_regen_equal=true，engine_participates=false，validates_self=true", "raw/bootstrap-probe.log"),
 ("python3 v2/tools/v10_latency_probe.py", "0", "30 轮 median 4.9458/p95 5.3383/max 5.434 ms <25", "raw/v10-probe.log"),
 ("python3 v2/tools/t28_behavior_compare.py", "0", "13/13 matched，exact_state 13，all_equivalent=true；discrimination=true；spec_oracle=true", "raw/t28-compare.log"),
 ("python3 v2/tools/stage3_live_deploy.py", "0", "live_effect 100/100（85 event+15 sink）；six_6=100/100；all_done=true；templates_done_six=100；legacy_factory_calls=0", "raw/stage3-live-deploy.log"),
 ("python3 v2/tools/stage4_independent.py", "0", "B3 n=20，哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true", "raw/stage4-independent.log"),
 ("python3 v2/tools/ui_e2e_browser.py（真实 Chromium headless）", "0", "18 步全 true，engine_errors=[]；outputs_count=26；sink_frames=3；4 张 1440×900 PNG", "raw/ui-e2e-browser.log"),
 ("定向 test_r23_t1_test_body.py / test_r24_static_gates.py", "0", "6 passed：T1 体同引擎消费 TestRequest 产出 TestResultEvent；L2/L10/M4/M5/M6/M7 静态门禁+负向拒；C1/T6 hot_sync 删除传播回归", "raw/static-r23-targeted.log"),
]
for r in rows: A("| "+" | ".join(r)+" |")
A("")

A("## 二、阶段 0–4 二元裁决")
A("")
for s in st["stages"]:
    A(f"### {s['stage']}：**{LB[s['verdict']]}**")
    A(f"- 门禁：{ '；'.join(s['gates']) }")
    for x in s["sub"]: A(f"- {x}")
    for g in s["gaps"]: A(f"- **缺口**：{g}")
    A("")

A("## 三、17 需求源逐条二元")
A("")
for r in rl["requirements"]:
    A(f"### {r['id']}：**{LB[r['verdict']]}**")
    A(f"- 目标：{r.get('goal','')}（来源：{r.get('source','')}）")
    for e in r.get("evidence",[]): A(f"- {ev_text(e)}")
    for g in r.get("gaps",[]): A(f"- **缺口**：{g}")
    if r.get("note"): A(f"- 注：{r['note']}")
    A("")

A("## 四、99 约束逐条二元（通过/不通过 + 直接证据或精确缺口）")
A("")
cur=None
for x in cl["constraints"]:
    if x["group"]!=cur:
        cur=x["group"]; A(f"### {cur}")
    A(f"- **{x['id']}**：**{LB[x['verdict']]}**　{x['text']}")
    A(f"  - {ev_text(x['evidence'])}")
A("")

A("## 五、H1–H25 / WB1–14 逐条二元")
A("")
for x in hw["H"]:
    A(f"- **{x['id']}**：**{LB[x['verdict']]}**　后端用例：{ '、'.join(x.get('backend_tests') or []) }")
    A(f"  - {ev_text(x.get('evidence'))}")
A("")
for x in hw["WB"]:
    A(f"- **{x['id']}**：**{LB[x['verdict']]}**　后端用例：{ '、'.join(x.get('backend_tests') or []) }")
    A(f"  - {ev_text(x.get('evidence'))}")
A("")

A("## 六、NC-01–13 逐条二元")
A("")
for x in nc["ncs"]:
    A(f"- **{x['id']}**：**{LB[x['verdict']]}**（{'closed' if x['closed'] else 'open'}）　{x.get('title','')}")
    A(f"  - {x.get('note','')}")
A("")

A("## 七、未关闭阻断事实（P0-1 / P2-c / P2-e，未软化）")
A("")
for p in vd["p_items"]:
    A(f"### {p['id']}：**{LB[p['verdict']]}**")
    A(f"- 事实：{p['fact']}")
    if p.get("independence"): A(f"- 独立性：{p['independence']}")
    A(f"- 影响：{p['impact']}")
    A(f"- 复验条件：{p['reopen']}")
    A("")

A("## 八、R22 → R23 关闭 / 保留 / 降级 / 纠正")
A("")
r=vd["r22_to_r23"]
A(f"- 本轮关闭（R22 不通过 → R23 通过）：{ '、'.join(r['closed']) }。")
A(f"- 保留未关闭：{ '、'.join(r['retained_open']) }。")
A(f"- 本轮降级：{ '、'.join(r['downgraded']) if r['downgraded'] else '无' }。")
A(f"- 纠正：{r['corrected']}")
A("")

A("## 九、未执行项、局限与边界核对")
A("")
A("- 托管未在 9c1531c 重跑；最新托管证据仍针对 48e38b1（见 P2-c）。")
A("- P0-6 待人类终审：需 ≥2 人、互异、非作者书面审批后 seal 重封并重跑故意违规测试；本轮未代签、未伪造审批/签名、未 seal。")
A("- P2-e 外部第三方独立参照/黄金向量未取得；内部等价与独立 oracle 不替代外部独立语义复核。")
A("- 工作树未提交改动（非本 reviewer 编写，未 revert/未 commit，见 raw/dirty-tree.log）：`v2/evidence/ui-e2e-r18/02-validated.png`、`03-applied.png`、`ui-e2e-evidence.json`，探针重生成的 `V10-latency.json`、`live-deploy-evidence.json`、`stage4/independent-bootstrap-rollback.json`、`test-layers/report.json`、`report.md`、`test-first.json`；未提交证据不计入 R23 已闭环证据，除非独立复跑证明。")
A("- mentor-led-iteration.md 为流程/角色说明，未引入或变更验收判据，不替代设计文档/规范/约束总表，不构成稳定版人类审批。")
A("- 旧裁决 VERDICT-55/56/57/58 保留只读，本轮未改写。")
A("")

OUT.write_text("\n".join(L)+"\n", encoding="utf-8")
print("written", OUT, OUT.stat().st_size)
