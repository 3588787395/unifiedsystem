#!/usr/bin/env python3
"""R29 VERDICT-65 裁决书 Markdown 生成（从 R29 台账读取）。"""
from __future__ import annotations
import json, pathlib, hashlib, collections

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r29"
def load(p): return json.loads(p.read_text(encoding="utf-8"))

V = load(OUT/"verdict.json")
REQ = load(OUT/"requirements-ledger.json")
CON = load(OUT/"constraints-ledger.json")
HWB = load(OUT/"hwb-ledger.json")
NC = load(OUT/"nc-ledger.json")
ST = load(OUT/"stage-ledger.json")

L = []
def w(s=""): L.append(s)

w("# VERDICT-65 · R29 严格二元独立终审裁决书（统一体系统 v2）")
w("")
w(f"## 最终验收结论：**{V['final_verdict']}**（{V['final_verdict_label']}）")
w("")
w(f"- 审核轮次：{V['review_round']}；审核时间：{V['reviewed_at']}；审核人：{V['reviewer']}（非人类审批人，不代签、不 seal）。")
w(f"- HEAD：`{V['head']}`；父 `{V['head_parent']}`；祖父 `{V['head_grandparent']}`；生产基线头 `{V['production_head']}`。")
w(f"- 方法：{V['method']}")
w("")
c = V["counts"]
w("### 计数总览")
w("")
w(f"- 需求源：**{c['requirements_pass']}/17 通过**；不通过 {c['requirements_fail']}（REQ-01/11/13/15）。")
w(f"- 约束：**{c['constraints_pass']}/99 通过**；不通过 {c['constraints_fail']}。")
w(f"- H：**{c['H_pass']}/25 通过**；不通过 {c['H_fail']}。WB：**{c['WB_pass']}/14 通过**；不通过 {c['WB_fail']}。")
w(f"- NC：**{c['nc_closed']}/13 关闭**；开放 {c['nc_open']}（NC-01/02）。")
w("- 阶段：STAGE-0/1/2/3 通过；STAGE-4 不通过。P2-c 关闭；P2-e 保留不通过（G4/G6 本轮关闭，G1/G2/G3 开放）。")
w("")

# Section 1
w("## 一、复跑命令与实测结果（exit / 关键输出 / 日志 / 日志 sha）")
w("")
w("| 命令/探针 | exit | 关键输出 | 日志 |")
w("|---|---|---|---|")
rows = [
 ("git rev-parse HEAD / log / status / show --stat b4166ca / diff b4166ca..0986664 / diff 4794415..b4166ca / diff 9c1531c..HEAD -- v2/engine/", "0", "HEAD 0986664；b4166ca 仅 workbench/UI/resources 模板+operator/tests/tools/证据；0986664 仅 9 个 r29 hosted 证据；engine diff 0 行；b4166ca..HEAD 非证据改动 []", "raw/git-snapshot.log"),
 ("托管核验 verify_hosted_r29.py（sha/bytes/run/jobs/step/zip/secret）", "0", "9 文件 sha256/bytes 与 meta 全等；CI 50498588874 8/8 success；seal 50498588914 16/16 success；head b4166cac…4c240；zip 正文一致；无 skipped/绕过/凭据泄露", "raw/hosted-verify.log"),
 ("lock.py status（无基线，fail-closed）", "1", "LOCK_MISMATCH exit 1：缺少可信基线，无法校验锁差量（fail-closed）", "raw/lock-no-baseline.log"),
 ("lock.py status（V2_BASELINE_LOCK=v2/evidence/r24/base-lock-before-r24.json）", "0", "LOCK_OK exit 0；基线锁 sha 6c42de22…ac22890；PENDING items=[]；DECISION-I/J/K approved", "raw/lock-baseline.log"),
 ("cli.py verify", "0", "mismatches=[]，0 不一致", "raw/cli-verify.log"),
 ("python3 -m pytest v2/tests -q", "0", "599 passed in 180.78s；全量套件无失败项（R29 本地复跑）", "raw/pytest-full.log"),
 ("治理/锁/分级审批/静态约束子集 pytest", "0", "148 passed in 37.60s", "raw/governance.log"),
 ("python3 -X utf8 -m unittest discover -s v2/tests -q", "0", "11 tests OK；托管 seal step9 桥接 unittest Ran 11 tests，非 0 用例", "raw/unittest-discover.log"),
 ("ui_e2e_browser.py（Playwright+Chromium headless 1440×900）", "0", "42 步全 true、all_ok=true、engine_errors=[]；6 张 1440×900 截图；27–40 步覆盖 H4/H5/H6/H8/H10/WB5/WB14/H12/H1/H14/H15/H16/H23/H2/H25/H3/WB7", "raw/ui-e2e-browser.log"),
 ("pytest v2/tests/test_ui_e2e_browser.py -q", "0", "1 passed in 32.80s；all_ok=true、engine_errors=[]", "raw/test-ui-e2e.log"),
 ("test_first_gate.py check", "0", "ok=true，violations=[]（0 违规）", "raw/test-first-gate.log"),
 ("test_layers_report.py --write --json", "0", "L1 7/L2 3/L3 6/L4 36/L5 3，unclassified=[]", "raw/layers.log"),
 ("loc.py", "0", "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27 全达标", "raw/loc.log"),
 ("ci_r1_r7.py", "0", "R1–R7 true（本地与托管 seal step11 一致）", "raw/ci-r1-r7.log"),
 ("bootstrap_probe.py", "0", "runtime_load 15/15 all_ok，body_count=15，stream_count=20，l1_regen_equal=true，engine_participates=false，body_shape_errors=[]", "raw/bootstrap-probe.log"),
 ("v10_latency_probe.py", "0", "30 轮 median 5.0703/p95 5.6492/max 5.6937 ms <25", "raw/v10-probe.log"),
 ("independent_oracle.py（旧字节快照 oracle）", "0", "15 产物 sha256/bytes 比对 ok；mutation_detected=true；四入口 digest 一致；stdlib-only", "raw/independent-oracle.log"),
 ("t28_behavior_compare.py", "0", "13/13 matched，exact_state 13，all_equivalent=true；discrimination=true；spec_oracle=true", "raw/t28-compare.log"),
 ("第二语义 oracle 干净环境两遍重跑（env -i, PYTHONHASHSEED=123）", "0", "13 bodies 两遍 trace 字节确定性一致；sink sha 1e9302fe…f07439f（1221B）两遍一致；dashboard_view 93/93 sem_fail=0；cross_env 三份哈希 8de13ac4…43e3b", "raw/second-oracle-rerun/"),
 ("stage3_live_deploy.py", "0", "six_6=100/100；live_effect_observed=100；all_done=true（与托管 seal step12 一致）", "raw/stage3-live-deploy.log"),
 ("stage4_independent.py", "0", "B3 n=20，哈希全等，rollback_ok=true，rollback_tree_identical=true，engine_participates=false，all_ok=true（与托管 seal step13 一致）", "raw/stage4-independent.log"),
]
for r in rows: w("| " + " | ".join(r) + " |")
w("")

# raw sha table
w("### 1.1 复跑日志 / 证据文件 sha256（前 16 位）")
w("")
w("| 文件 | 大小(B) | sha256(前16) |")
w("|---|---|---|")
rawdir = OUT/"raw"
def sha(p):
    b=p.read_bytes(); return hashlib.sha256(b).hexdigest(), len(b)
files = sorted([p for p in rawdir.rglob("*") if p.is_file() and p.name not in ("build_md_r29.py",)])
for p in files:
    h,n = sha(p)
    w(f"| raw/{p.relative_to(rawdir)} | {n} | `{h[:16]}` |")
w("")

# Section 2 stages
w("## 二、阶段 0–4 二元裁决")
w("")
for x in ST["stages"]:
    verdict = "通过" if x["verdict"]=="pass" else "不通过"
    w(f"### {x['stage']}：**{verdict}**")
    w("")
    w("- 门禁：" + "、".join(x["gates"]))
    for s in x["sub"]: w(f"- {s}")
    for g in x.get("gaps",[]): w(f"- 缺口：{g}")
    w("")

# Section 3 REQ
w("## 三、17 需求源逐条二元")
w("")
for x in REQ["requirements"]:
    v = "通过" if x["verdict"]=="pass" else "不通过"
    w(f"### {x['id']}：**{v}**")
    w("")
    w(f"- 目标：{x.get('goal','')}")
    w(f"- 来源：{x.get('source','')}")
    for e in x.get("evidence",[]):
        w(f"- 证据（{e.get('kind','')}）：{e.get('excerpt','')}（{e.get('evidence_file') or e.get('ref','')}）")
    for g in x.get("gaps",[]):
        w(f"- 缺口：{g}")
    if x.get("note"): w(f"- 备注：{x['note']}")
    w("")

# Section 4 constraints
w("## 四、99 约束逐条二元（通过/不通过 + 直接证据或精确缺口）")
w("")
groups = collections.OrderedDict()
for x in CON["constraints"]:
    groups.setdefault(x.get("group","其他"), []).append(x)
for gname, items in groups.items():
    w(f"### {gname}")
    w("")
    for x in items:
        v = "通过" if x["verdict"]=="pass" else "不通过"
        ev=x.get("evidence") or {}
        excerpt=ev.get("excerpt") or ""
        w(f"- **{x['id']}**：**{v}**　{x['text']}　来源：{x.get('source','')}")
        if excerpt: w(f"  - 证据：{excerpt}")
        g=ev.get("gap")
        if g: w(f"  - 缺口：{g.get('desc','')} ｜ 影响：{g.get('impact','')} ｜ 复验：{g.get('retest','')}")
    w("")

# Section 5 H/WB
w("## 五、H1–H25 / WB1–14 逐条二元")
w("")
w("> R29 改判口径：仅 42 步真实浏览器 E2E 直接证据（真实点击 + expect_response API 断言）覆盖的条目改判通过；残余 facet 见各条 evidence。")
fl = V["r28_to_r29"]["hwb_r29_flips"]
w(f"> R29 新改判通过：H {', '.join(fl['H_pass_new'])}；WB {', '.join(fl['WB_pass_new'])}。")
w("")
for grp in ("H","WB"):
    for x in HWB[grp]:
        v = "通过" if x["verdict"]=="pass" else "不通过"
        bt = "、".join(x.get("backend_tests") or [])
        ev=x.get("evidence") or {}
        w(f"- **{x['id']}**：**{v}**　后端用例：{bt}")
        if ev.get("kind")=="direct" or ev.get("kind")=="test" or ev.get("kind")=="probe":
            w(f"  - 证据：{ev.get('excerpt','')}（{ev.get('evidence_file') or ev.get('ref','')}）")
        g=ev.get("gap")
        if g and isinstance(g,dict):
            w(f"  - 缺口：{g.get('desc','')} ｜ 影响：{g.get('impact','')} ｜ 复验：{g.get('retest','')}")
    w("")

# Section 6 NC
w("## 六、NC-01–13 逐条二元")
w("")
for x in NC["ncs"]:
    v = "通过" if x["verdict"]=="pass" else "不通过"
    tag = "closed" if x["verdict"]=="pass" else "open"
    w(f"- **{x['id']}**：**{v}**（{tag}）　{x.get('title','')}")
    if x.get("note"): w(f"  - {x['note']}")
w("")

# Section 7 P items
w("## 七、未关闭阻断事实（P2-e 未软化；P2-c 本轮维持关闭；G6/P0-6 测试版口径收口）")
w("")
for p in V["p_items"]:
    v = "通过" if p["verdict"]=="pass" else "不通过"
    w(f"### {p['id']}：**{v}**")
    w(f"- 事实：{p['fact']}")
    if p.get("limitation"): w(f"- 证据局限：{p['limitation']}")
    if p.get("boundary"): w(f"- 边界：{p['boundary']}")
    if p.get("impact"): w(f"- 影响：{p['impact']}")
    if p.get("independence_gaps"):
        for g in p["independence_gaps"]:
            w(f"- **独立性缺口 {g['id']}（{g['status']}）**：{g['detail']}")
    if p.get("reopen"): w(f"- 复验条件：{p['reopen']}")
    w("")

# Section 8
w("## 八、R28 → R29 关闭 / 保留 / 降级 / 纠正")
w("")
r = V["r28_to_r29"]
w(f"- 本轮新关闭：{'、'.join(r['closed'])}。")
w(f"- 保留未关闭：{'、'.join(r['retained_open'])}。")
w(f"- 本轮降级：{'无' if not r['downgraded'] else '、'.join(r['downgraded'])}。")
w(f"- H/WB 改判：H 新通过 {', '.join(fl['H_pass_new'])}；WB 新通过 {', '.join(fl['WB_pass_new'])}。")
w(f"- 纠正：{r['corrected']}")
w("")

# Section 9
w("## 九、未执行项、局限与边界核对")
w("")
w("- P2-c 证据局限：仅核验本地原始下载件（run JSON/jobs/日志/zip），未联网回拉服务端 run 结论；托管 run head 为 b4166ca，当前 HEAD 0986664 未在托管重跑。")
w("- P2-e：G1 外部性（同项目 mentor-agent 内部参照）、G2 身份冲突（作者兼审批人）、G3 数值覆盖（8 类非可推导行为体缺黄金向量）仍在；G4 空格 source 已由显式测试 + 第二 oracle 关闭；G5 README 口径已关闭；G6 跨环境确定性已在干净环境两遍复现关闭，残余为本机同实现、未跨实现/第三方比对（记入 G1）。")
w("- G6/P0-6 边界：审批为代理 ID 依 mentor-led-iteration.md §5 代行，不等于稳定版人类放行；审批人与编排者独立性未被机器规则强制；稳定版最终决策仍须人类（≥2 人、互异、非作者）书面审批并封存。")
w("- 未执行/局限：未在托管环境重跑 CI/v2-seal；未取得外部独立参照；未联网回拉服务端；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎（残差，非本轮阻断项）。")
w("- 冻结层核对：git diff a3eaddf..HEAD -- v2/engine/ v2/core/ v2/meta/ v2/seal/ = 0 行；resources 仅 codegen 模板与 legacy operator 为 G4 占位格 source 修复；b4166ca..0986664 仅 9 个 r29 hosted 证据。")
w("- 工作树核对：除本 reviewer 目录外无未提交改动；本轮探针重生成的证据 JSON/截图/pyc 已还原为提交件，未污染工作树。")
w("- 旧裁决 VERDICT-55–64 保留只读，本轮未改写；本轮未代签、未 seal、未伪造审批/签名/运行数据。")
w("")

# Section 10 ledger hashes
w("## 十、交付物与台账文件哈希")
w("")
w("| 文件 | 大小(B) | sha256 |")
w("|---|---|---|")
for name in ["verdict.json","progress.json","stage-ledger.json","requirements-ledger.json","constraints-ledger.json","hwb-ledger.json","nc-ledger.json"]:
    p=OUT/name; h,n=sha(p)
    w(f"| reviewer-20261219-r29/{name} | {n} | `{h}` |")
w("")
w("> audit-pack.html、MANIFEST-r29.json 的 sha256 见同目录 MANIFEST-r29.json 的 deliverables/references 条目；本裁决书自身 sha256 由 MANIFEST 记录。")

md = "\n".join(L) + "\n"
(ROOT/"v2/evidence/audit/VERDICT-65-r29-strict-final-audit.md").write_text(md, encoding="utf-8")
print("MD written", len(md), "bytes; lines", len(L))
