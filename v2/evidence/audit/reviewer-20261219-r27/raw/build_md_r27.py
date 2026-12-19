"""R27 VERDICT-63 裁决书生成：读台账逐条二元，证据/缺口精确到条目。"""
from __future__ import annotations
import json, pathlib, hashlib

ROOT = pathlib.Path(__file__).resolve().parents[5]
R27 = ROOT / "v2/evidence/audit/reviewer-20261219-r27"
OUT = ROOT / "v2/evidence/audit/VERDICT-63-r27-strict-final-audit.md"

def load(n): return json.loads((R27 / f"{n}.json").read_text(encoding="utf-8"))
cl=load("constraints-ledger"); rl=load("requirements-ledger"); hw=load("hwb-ledger"); nc=load("nc-ledger"); st=load("stage-ledger"); vd=json.loads((R27/"verdict.json").read_text(encoding="utf-8"))
LB={"pass":"通过","fail":"不通过"}

def sha(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)

def ev_text(e):
    if not e: return "—"
    if isinstance(e, list): return "；".join(ev_text(x) for x in e)
    g=e.get("gap")
    if g:
        desc=g.get('desc') or e.get('excerpt'); return f"缺口：{desc} ｜ 影响：{g.get('impact','')} ｜ 复验：{g.get('retest','')}"
    if e.get("kind")=="gap": return f"缺口：{e.get('excerpt','')}（{e.get('ref') or '—'}）"
    return f"证据：{e.get('excerpt','')}（{e.get('evidence_file') or e.get('ref') or '—'}）"

L=[]; A=L.append
A("# VERDICT-63 · R27 严格增量终审裁决书（统一体系统 v2）")
A("")
A(f"## 最终验收结论：**{vd['final_verdict']}**（{vd['final_verdict_label']}）")
A("")
A(f"- 复核轮次：{vd['review_round']}；复核时间：{vd['reviewed_at']}；复核人：{vd['reviewer']}。")
A(f"- 检出工作树 HEAD：`{vd['head']}`（父 `{vd['head_parent']}`，更早 `{vd['head_grandparent']}`）；生产代码头 `{vd['production_head']}`；`010d037..HEAD` 仅 9 个 r26 hosted 证据文件，`v2/engine` diff 0 行。")
A("- 裁决方法：严格二元（通过/不通过）；不继承 R26 结论；关键命令、第二 oracle 管线、24 步真实浏览器 E2E 与托管原始证据独立复跑/解压/核对；证据不足/未执行/未独立复核即判不通过并写精确缺口+影响+复验条件。不代签、不 seal、不改生产实现/锁/审批/历史裁决。")
A("")
c=vd["counts"]
A("### 计数总览")
A(f"- 需求源 17：通过 **{c['requirements_pass']}** / 不通过 **{c['requirements_fail']}**。")
A(f"- 约束 99：通过 **{c['constraints_pass']}** / 不通过 **{c['constraints_fail']}**。")
A(f"- H 25：通过 **{c['H_pass']}** / 不通过 **{c['H_fail']}**；WB 14：通过 **{c['WB_pass']}** / 不通过 **{c['WB_fail']}**。")
A(f"- NC 13：关闭 **{c['nc_closed']}** / 未关闭 **{c['nc_open']}**。")
A("")

A("## 一、复跑命令与实测结果（exit / 关键输出 / 日志 / 日志 sha）")
A("")
A("| 命令/探针 | exit | 关键输出 | 日志 |")
A("|---|---|---|---|")
rows=[
 ("git rev-parse HEAD / log -8 / status / diff 4a095d8..010d037 / 010d037..HEAD","0","HEAD f876eda；4a095d8..010d037 含 R26 审核包、oracle README/cross-env 证据、UI E2E 工具与证据/6 截图；010d037..HEAD 仅 9 个 r26 hosted 证据；engine diff 0 行；工作树仅 R27 目录未跟踪","raw/git-snapshot.log"),
 ("托管核验 verify_hosted_r27.py（sha/bytes/run/jobs/step/zip/secret）","0","9 文件 sha256/bytes 与 meta 全等；CI 50491058298 8/8 success；seal 50491058331 16/16 success；head 010d0376…；zip 正文一致；无 skipped/绕过/凭据泄露","raw/hosted-verify.log"),
 ("lock.py status（无基线）","1","fail-closed：基线文件 /tmp/base-lock-before-r24.json 不存在，基线 LOCK_OK 无法复证（记未执行/局限，不记 pass）；PENDING-APPROVALS items=[]","raw/lock-no-baseline.log"),
 ("lock.py status（V2_BASELINE_LOCK 缺失）","1","LOCK_MISMATCH exit 1；本轮基线不可读，未取得基线 LOCK_OK 证据","raw/lock-baseline.log"),
 ("cli.py verify","0","mismatches=[]，0 不一致","raw/cli-verify.log"),
 ("python3 -m pytest v2/tests -q","0","597 passed in 190.36s；全量套件无失败项（R27 本地复跑）","raw/pytest-full.log"),
 ("治理/锁/分级审批子集 pytest","0","126 passed in 40.71s","raw/governance.log"),
 ("python3 -X utf8 -m unittest discover -s v2/tests -q","0","11 tests OK；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例","raw/unittest-discover.log"),
 ("ui_e2e_browser.py（Playwright+Chromium headless 1440×900）","0","24 步全 true、all_ok=true、engine_errors=[]；6 张 1440×900 截图；autofix/预览哈希/观测叠加/8 页签/状态栏/折叠/删除移除","raw/ui-e2e-browser.log"),
 ("pytest v2/tests/test_ui_e2e_browser.py -q","0","1 passed in 15.23s；all_ok=true、engine_errors=[]","raw/test-ui-e2e.log"),
 ("test_first_gate.py check","0","checked，violations=[]（0 违规）","raw/test-first-gate.log"),
 ("test_layers_report.py --write --json","0","L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]","raw/layers.log"),
 ("loc.py","0","engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标","raw/loc.log"),
 ("ci_r1_r7.py","0","R1–R7 true（本地与托管 seal step11 一致）","raw/ci-r1-r7.log"),
 ("bootstrap_probe.py","0","runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]","raw/bootstrap-probe.log"),
 ("v10_latency_probe.py","0","30 轮 median 5.7733/p95 6.363/max 6.4538 ms <25","raw/v10-probe.log"),
 ("independent_oracle.py（旧字节快照 oracle）","0","15 产物 sha256/bytes 比对 ok；mutation_detected=true；stdlib-only","raw/independent-oracle.log"),
 ("t28_behavior_compare.py","0","13/13 matched，exact_state 13，all_equivalent=true；discrimination=true；spec_oracle=true","raw/t28-compare.log"),
 ("第二语义 oracle 干净环境重跑（env -i, PYTHONHASHSEED=123；hashseed 1/7 → compare）","0","13/13 consistent、semantic_deviating=[]、supplementary 2/2、determinism_all_equal=true；expected sha 9abab65d…；sink sha 1e9302fe…；run1/envc traces/sink 字节一致","raw/second-oracle-rerun/report.json"),
 ("stage3_live_deploy.py","0","six_6=100/100；regen_mismatch=[]；all_done=true（与托管 seal step12 一致）","raw/stage3-live-deploy.log"),
 ("stage4_independent.py","0","B3 n=20，哈希全等，rollback_ok=true，engine_participates=false，all_ok=true（与托管 seal step13 一致）","raw/stage4-independent.log"),
]
for r in rows: A("| "+" | ".join(r)+" |")
A("")

# 日志 sha 表
A("### 1.1 复跑日志 / 证据文件 sha256（前 16 位）")
A("")
A("| 文件 | 大小(B) | sha256(前16) |")
A("|---|---|---|")
raw_files=sorted([p for p in (R27/"raw").rglob("*") if p.is_file() and p.suffix in (".log",".json",".jsonl",".py")])
for p in raw_files:
    h,s=sha(p); A(f"| raw/{p.relative_to(R27/'raw')} | {s} | `{h[:16]}` |")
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
A("> R27 改判口径：仅 24 步真实浏览器 E2E 直接证据覆盖的条目改判通过；未在证据内的继续不通过，残余 facet 见各条 gap。")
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

A("## 七、未关闭阻断事实（P2-e 未软化；P2-c 本轮维持关闭；G6/P0-6 测试版口径收口）")
A("")
for p in vd["p_items"]:
    A(f"### {p['id']}：**{LB[p['verdict']]}**")
    A(f"- 事实：{p['fact']}")
    if p.get("boundary"): A(f"- 边界：{p['boundary']}")
    for g in p.get("independence_gaps",[]):
        A(f"- **独立性缺口 {g['id']}（{g['status']}）**：{g['detail']}")
    if p.get("limitation"): A(f"- 证据局限：{p['limitation']}")
    A(f"- 影响：{p.get('impact','—')}")
    A(f"- 复验条件：{p['reopen']}")
    A("")

A("## 八、R26 → R27 关闭 / 保留 / 降级 / 纠正")
A("")
r=vd["r26_to_r27"]
A(f"- 本轮新关闭：{ '、'.join(r['closed']) if r['closed'] else '无' }（P2-c 维持 R26 已关闭）。")
A(f"- 保留未关闭：{ '、'.join(r['retained_open']) }。")
A(f"- 本轮降级：{ '、'.join(r['downgraded']) if r['downgraded'] else '无' }。")
A(f"- H/WB 改判：H 新通过 { '、'.join(r['hwb_r27_flips']['H_pass_new']) }；WB 新通过 { '、'.join(r['hwb_r27_flips']['WB_pass_new']) }。")
A(f"- 纠正：{r['corrected']}")
A("")

A("## 九、未执行项、局限与边界核对")
A("")
A("- P2-c 证据局限：仅核验本地原始下载件（run JSON/jobs/日志/zip），未再联网回拉服务端 run 结论；托管 run head 为 010d037，当前 HEAD f876eda 未在托管重跑。")
A("- P2-e：G1 外部性（同项目 mentor-agent 内部参照）、G2 身份冲突（作者兼审批人）、G3 数值覆盖（8 类非可推导行为体缺黄金向量）、G4 空格 source（zero-event 占位未规定、未独立核对）仍在；G5 README 口径已关闭；G6 跨环境确定性已在干净环境复现缩小，但仍为本机同实现，未跨实现/第三方比对。")
A("- G6/P0-6 边界：本轮基线锁文件不存在，基线 LOCK_OK 未能复证（记未执行/局限，不记 pass）；审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类（≥2 人、互异、非作者）书面审批并封存。")
A("- 未执行/局限：未在托管环境重跑 CI/v2-seal；未取得外部独立参照；未联网回拉服务端；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎（残差，非本轮阻断项）。")
A("- 工作树核对：除本 reviewer 目录外无未提交改动；本轮探针重生成的证据 JSON/截图/pyc 已还原为提交件，未污染工作树。")
A("- 旧裁决 VERDICT-55–62 保留只读，本轮未改写；本轮未代签、未 seal、未伪造审批/签名/运行数据。")
A("")

A("## 十、交付物与台账文件哈希")
A("")
A("| 文件 | 大小(B) | sha256 |")
A("|---|---|---|")
for n in ["verdict","progress","stage-ledger","requirements-ledger","constraints-ledger","hwb-ledger","nc-ledger"]:
    p=R27/f"{n}.json"; h,s=sha(p); A(f"| reviewer-20261219-r27/{n}.json | {s} | `{h}` |")
A("")
A("> audit-pack.html、MANIFEST-r27.json 的 sha256 见同目录 MANIFEST-r27.json 的 deliverables/references 条目；本裁决书自身 sha256 由 MANIFEST 记录。")
A("")

OUT.write_text("\n".join(L)+"\n", encoding="utf-8")
print("written", OUT, OUT.stat().st_size)
