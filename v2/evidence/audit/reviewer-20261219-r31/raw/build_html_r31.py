#!/usr/bin/env python3
"""R31 自包含审核包 audit-pack.html 生成（0 外链，图片 base64 内嵌）。"""
from __future__ import annotations
import json, pathlib, hashlib, base64, html, collections

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261219-r31"
def load(p): return json.loads(p.read_text(encoding="utf-8"))

V = load(OUT/"verdict.json")
REQ = load(OUT/"requirements-ledger.json")
CON = load(OUT/"constraints-ledger.json")
HWB = load(OUT/"hwb-ledger.json")
NC = load(OUT/"nc-ledger.json")
ST = load(OUT/"stage-ledger.json")

def esc(s): return html.escape(str(s if s is not None else ""))

def img_b64(p: pathlib.Path):
    b = p.read_bytes()
    return "data:image/png;base64," + base64.b64encode(b).decode(), hashlib.sha256(b).hexdigest(), len(b)

HEAD_SHOT = ROOT/"v2/evidence/ui-e2e-r18"
R12 = ROOT/"v2/evidence/audit/reviewer-20261220-r12/raw"
shots = [
 ("01-canvas.png", "R31 提交件 · 画布首屏 1440×900", HEAD_SHOT/"01-canvas.png"),
 ("02-validated.png", "R31 提交件 · 工作台校验 ok", HEAD_SHOT/"02-validated.png"),
 ("03-applied.png", "R31 提交件 · 生成并应用 probe.ui_r18", HEAD_SHOT/"03-applied.png"),
 ("04-canvas-after-apply.png", "R31 提交件 · 应用后画布含新体", HEAD_SHOT/"04-canvas-after-apply.png"),
 ("05-extended-controls.png", "R31 提交件 · 扩展控制（41–43 步 H/WB 残余收口）", HEAD_SHOT/"05-extended-controls.png"),
 ("06-canvas-after-delete.png", "R31 提交件 · 删除后已从引擎移除", HEAD_SHOT/"06-canvas-after-delete.png"),
 ("VIZ-boundary-protocol.png", "R12 只读复用 · 协议可视化层", R12/"VIZ-boundary-protocol.png"),
 ("VIZ-boundary-blocked.png", "R12 只读复用 · 三层结界与汽泡外被拦", R12/"VIZ-boundary-blocked.png"),
 ("H-WB-walkthrough.png", "R12 只读复用 · H1–H25/WB 全屏（R31 不据此图下结论）", R12/"H-WB-walkthrough.png"),
]
gallery_cards = []
img_refs = []
for fn, cap, p in shots:
    uri, sha, n = img_b64(p)
    img_refs.append({"file": fn, "sha256": sha, "bytes": n, "round": "R31" if p.parent == HEAD_SHOT else "R12 复用"})
    gallery_cards.append(f"<figure><img src='{uri}' alt='{esc(cap)}'/><figcaption>{esc(cap)}<br><span class='small'>sha256 {sha[:16]} · {n}B</span></figcaption></figure>")

c = V["counts"]
def badge(v):
    return "<span class='pass'>通过</span>" if v == "pass" else "<span class='fail'>不通过</span>"

p_items = []
for p in V["p_items"]:
    rows = [f"<li><b>{esc(p['id'])}</b>：{badge(p['verdict'])}<br>{esc(p['fact'])}"]
    if p.get("limitation"): rows.append(f"<br><span class='impact'>证据局限：{esc(p['limitation'])}</span>")
    if p.get("boundary"): rows.append(f"<br><span class='impact'>边界：{esc(p['boundary'])}</span>")
    if p.get("impact"): rows.append(f"<br><span class='impact'>影响：{esc(p['impact'])}</span>")
    for g in p.get("independence_gaps", []):
        rows.append(f"<br><span class='gap'>独立性缺口 {esc(g['id'])}（{esc(g['status'])}）：{esc(g['detail'])}</span>")
    if p.get("reopen"): rows.append(f"<br><span class='retest'>复验：{esc(p['reopen'])}</span>")
    rows.append("</li>")
    p_items.append("".join(rows))

stage_rows = []
for x in ST["stages"]:
    gap = "；".join(x.get("gaps", []))
    stage_rows.append(f"<tr><td class='id'>{esc(x['stage'])}</td><td>{badge(x['verdict'])}</td><td>{esc(gap)}</td></tr>")

req_rows = []
for x in REQ["requirements"]:
    ev = []
    for e in x.get("evidence", []):
        ev.append(f"<span class='ev'>{esc(e.get('excerpt',''))}</span><br><span class='ref'>{esc(e.get('evidence_file') or e.get('ref',''))}</span>")
    for g in x.get("gaps", []):
        ev.append(f"<span class='gap'>缺口：{esc(g)}</span>")
    req_rows.append(f"<tr><td class='id'>{esc(x['id'])}</td><td>{badge(x['verdict'])}</td><td>{esc(x.get('goal',''))}</td><td class='evcol'>{''.join(ev)}</td></tr>")

con_groups = collections.OrderedDict()
for x in CON["constraints"]:
    con_groups.setdefault(x.get("group", "其他"), []).append(x)
con_rows = []
for gname, items in con_groups.items():
    con_rows.append(f"<tr class='grp'><td colspan='4'>{esc(gname)}</td></tr>")
    for x in items:
        ev = []
        e = x.get("evidence") or {}
        if e.get("excerpt"): ev.append(f"<span class='ev'>{esc(e['excerpt'])}</span>")
        g = e.get("gap")
        if g: ev.append(f"<span class='gap'>缺口：{esc(g.get('desc',''))} ｜ 影响：{esc(g.get('impact',''))} ｜ 复验：{esc(g.get('retest',''))}</span>")
        con_rows.append(f"<tr><td class='id'>{esc(x['id'])}</td><td>{badge(x['verdict'])}</td><td>{esc(x['text'])}</td><td class='evcol'>{''.join(ev)}</td></tr>")

hwb_rows = []
for grp in ("H", "WB"):
    for x in HWB[grp]:
        bt = "、".join(x.get("backend_tests") or [])
        e = x.get("evidence") or {}
        ev = []
        if e.get("excerpt"): ev.append(f"<span class='ev'>{esc(e['excerpt'])}</span><br><span class='ref'>{esc(e.get('evidence_file') or e.get('ref',''))}</span>")
        g = e.get("gap")
        if g and isinstance(g, dict): ev.append(f"<span class='gap'>缺口：{esc(g.get('desc',''))} ｜ 影响：{esc(g.get('impact',''))} ｜ 复验：{esc(g.get('retest',''))}</span>")
        hwb_rows.append(f"<tr><td class='id'>{esc(x['id'])}</td><td>{badge(x['verdict'])}</td><td>{esc(bt)}</td><td class='evcol'>{''.join(ev)}</td></tr>")

nc_rows = []
for x in NC["ncs"]:
    nc_rows.append(f"<tr><td class='id'>{esc(x['id'])}</td><td>{badge(x['verdict'])}</td><td>{esc(x.get('title',''))}</td><td class='evcol'>{esc(x.get('note',''))}</td></tr>")

cmd_rows = [
 ("git 快照/diff", "0", "HEAD b651731；a9eea2a 仅 tools/tests/evidence；engine/core/meta/seal/terminal diff 0 行；b651731 仅 9 个 r31 hosted 证据", "raw/git-snapshot.log"),
 ("托管核验 verify_hosted_r31.py", "0", "9 文件 sha/bytes 与 meta 全等；CI 50516245180 8/8；seal 50516245203 16/16；head a9eea2a；zip 一致；skipped=[]；无 skip/凭据泄露", "raw/hosted-verify.log"),
 ("h2_cli_exhaustive.py", "0", "10 命令全映射；5 个 config-* Definition API 命令 covered_by_ui=true；缺失项均 []", "raw/h2-cli-exhaustive.log"),
 ("p2e_numeric_golden.py", "0", "8 actors、31 断言全通过、actors_failed=[]", "raw/p2e-numeric-golden.log"),
 ("lock status 无基线", "1", "LOCK_MISMATCH fail-closed（缺可信基线）", "raw/lock-no-baseline.log"),
 ("lock status 带基线", "0", "LOCK_OK exit 0；基线锁 6c42de22…ac22890；PENDING items=[]；I/J/K/L approved；seal.lock c0cc178a…ad6542 未改", "raw/lock-baseline.log"),
 ("node --check workbench.js", "0", "语法检查 exit 0", "raw/node-check.log"),
 ("cli verify（verify_artifacts）", "0", "mismatches=[]", "raw/cli-verify.log"),
 ("pytest v2/tests -q", "1", "600 passed 1 failed（V10 并发负载 1 次超阈；隔离复跑 6 passed，独立 probe max 6.2065ms <25）", "raw/pytest-full.log"),
 ("治理相关子集 pytest", "0", "204 passed in 35.99s", "raw/governance.log"),
 ("unittest discover", "0", "11 tests OK；托管 seal step9 桥接 Ran 11 tests", "raw/unittest-discover.log"),
 ("ui_e2e_browser.py", "0", "45 步全 true、all_ok、engine_errors=[]；6 张 1440×900", "raw/ui-e2e-browser.log"),
 ("pytest test_ui_e2e_browser.py", "0", "1 passed in 37.10s", "raw/test-ui-e2e.log"),
 ("pytest 两个新探针", "0", "2 passed；H2 10 命令全映射、G3 8 类 31 断言", "raw/test-new-probes.log"),
 ("test_first_gate check", "0", "ok=true，checked=29，violations=[]", "raw/test-first-gate.log"),
 ("layers report", "0", "L1 9/L2 3/L3 6/L4 36/L5 3，unclassified=[]", "raw/layers.log"),
 ("loc", "0", "engine 332/meta 607/seed 157/formation 286/body_form 104/stub 27", "raw/loc.log"),
 ("ci_r1_r7", "0", "R1–R7 true", "raw/ci-r1-r7.log"),
 ("bootstrap_probe", "0", "runtime_load 15/15 all_ok，body 15/stream 20，l1 regen equal，engine_participates=false", "raw/bootstrap-probe.log"),
 ("v10 latency（独立）", "0", "median 5.6357/p95 6.1005/max 6.2065 ms <25", "raw/v10-probe.log"),
 ("independent_oracle", "0", "15 产物 ok，mutation_detected=true，四入口 digest 一致", "raw/independent-oracle.log"),
 ("t28 compare", "0", "13/13 matched，exact_state 13，all_equivalent，discrimination/spec_oracle true", "raw/t28-compare.log"),
 ("第二 oracle 干净环境两遍", "0", "13 bodies trace 字节确定性一致；sink 1e9302fe…f07439f 两遍一致；dashboard 93/93；cross_env 8de13ac4…43e3b", "raw/second-oracle-rerun/"),
 ("stage3", "0", "six_6=100/100，live 100，all_done=true", "raw/stage3-live-deploy.log"),
 ("stage4", "0", "B3 n=20 哈希全等，rollback_ok=true，engine_participates=false，all_ok=true", "raw/stage4-independent.log"),
]
cmd_html = "".join(f"<tr><td>{esc(a)}</td><td>{esc(b)}</td><td>{esc(d)}</td><td class='ref'>{esc(f)}</td></tr>" for a,b,d,f in cmd_rows)

CSS = """
:root{--line:#d8dee6;--bg:#f5f7fa;--card:#fff;--ink:#1d2733;--muted:#5a6675;--pass:#1a7f4b;--fail:#b42318;--accent:#2456c4}
*{box-sizing:border-box}body{margin:0;font-family:-apple-system,'Segoe UI',Roboto,'Noto Sans CJK',sans-serif;background:var(--bg);color:var(--ink)}
.wrap{max-width:1180px;margin:0 auto;padding:24px}
.banner{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:24px}
.verdict{font-size:30px;font-weight:800;color:var(--fail);margin:10px 0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:14px;margin:18px 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px;text-align:center}
.card .n{font-size:26px;font-weight:800}.card .l{color:var(--muted);font-size:13px}
section{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:20px;margin:18px 0}
h2{font-size:18px;margin:0 0 12px}table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid var(--line);padding:8px;vertical-align:top;text-align:left}
th{background:#eef2f7}.id{white-space:nowrap;font-weight:700}.evcol{min-width:320px}
.ev{color:var(--ink)}.ref{color:var(--muted);font-size:12px}.gap{color:var(--fail)}.impact{color:#8a5a00}.retest{color:var(--accent)}
.pass{color:var(--pass);font-weight:700}.fail{color:var(--fail);font-weight:700}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
figure{margin:0;border:1px solid var(--line);border-radius:12px;padding:10px;background:#fff}
figure img{width:100%;border-radius:8px}.figcaption,figcaption{font-size:12px;color:var(--muted);margin-top:6px}
.sign{border:2px dashed var(--line);border-radius:12px;padding:22px;margin-top:16px;color:var(--muted)}
.sign .row{display:flex;gap:40px;margin-top:14px}.small{font-size:12px;color:var(--muted)}
tr.grp td{background:#e7edf5;font-weight:700}
"""

html_doc = f"""<!doctype html>
<html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>
<title>VERDICT-67 R31 审核包</title><style>{CSS}</style></head><body><div class='wrap'>
<div class='banner'>
<h1>VERDICT-67 · R31 严格二元独立终审审核包（统一体系统 v2）</h1>
<div class='verdict'>最终验收结论：{esc(V['final_verdict'])}</div>
<p class='small'>复核轮次 R31 · {esc(V['reviewed_at'])} · 复核人 fixed-reviewer-agent（AI，非人类审批人）。检出 HEAD <code>{esc(V['head'])}</code>（父 {esc(V['head_parent'])}，生产头 {esc(V['production_head'])}）。裁决仅二元；不代签、不 seal、不改生产实现/锁/审批/历史裁决。</p>
<div class='cards'>
<div class='card'><div class='n'>{c['requirements_pass']}/17</div><div class='l'>需求源通过</div></div>
<div class='card'><div class='n'>{c['constraints_pass']}/99</div><div class='l'>约束通过</div></div>
<div class='card'><div class='n'>{c['H_pass']}/25</div><div class='l'>H 通过</div></div>
<div class='card'><div class='n'>{c['WB_pass']}/14</div><div class='l'>WB 通过</div></div>
<div class='card'><div class='n'>{c['nc_closed']}/13</div><div class='l'>NC 关闭</div></div>
</div>
</div>

<section><h2>关键事实（P2-c 维持关闭；P2-e 未软化保留；G6/P0-6 测试版口径收口）</h2><ul>{''.join(p_items)}</ul></section>

<section><h2>阶段 0–4 二元裁决</h2><table><tr><th>阶段</th><th>裁决</th><th>缺口</th></tr>{''.join(stage_rows)}</table></section>

<section><h2>复跑命令与实测摘录</h2><table><tr><th>命令/探针</th><th>exit</th><th>关键输出</th><th>日志</th></tr>{cmd_html}</table></section>

<section><h2>17 需求源逐条对照</h2><table><tr><th>ID</th><th>裁决</th><th>目标</th><th>直接证据 / 精确缺口</th></tr>{''.join(req_rows)}</table></section>

<section><h2>99 约束逐条对照矩阵</h2><table><tr><th>ID</th><th>裁决</th><th>约束</th><th>直接证据 / 精确缺口（影响·复验）</th></tr>{''.join(con_rows)}</table></section>

<section><h2>H1–H25 / WB1–14 逐条对照（R31 闭环残余 facet：H2 CLI-only 逐项穷举；R30 已闭环 H4/WB5/H8/WB7/H18/H9/H17；无新不通过项）</h2><table><tr><th>ID</th><th>裁决</th><th>后端用例</th><th>证据 / 缺口</th></tr>{''.join(hwb_rows)}</table></section>

<section><h2>NC-01–13 逐条对照</h2><table><tr><th>ID</th><th>裁决</th><th>标题</th><th>说明</th></tr>{''.join(nc_rows)}</table></section>

<section><h2>真实截图证据（base64 内嵌，0 外链）</h2><div class='gallery'>{''.join(gallery_cards)}</div></section>

<section><h2>签署区（留空，本轮不代签）</h2>
<div class='sign'>
<div>稳定版人类终审签署：<i>（待人类审批人书面签署，本轮 AI 审核不代签）</i></div>
<div class='row'><div>审批人 1：________________</div><div>审批人 2：________________</div><div>日期：____________</div></div>
</div>
<p class='small'>边界：旧裁决 VERDICT-55–66 只读保留；本轮未改写历史裁决、未 seal、未伪造审批/签名/运行数据。未联网回拉托管服务端；HEAD b651731 未在托管重跑；P2-e G1/G2 外部第三方/身份分离未取得；G3 内部数值向量本轮已补。</p>
</section>
</div></body></html>"""

(OUT/"audit-pack.html").write_text(html_doc, encoding="utf-8")
(OUT/"raw"/"html-img-refs.json").write_text(json.dumps(img_refs, ensure_ascii=False, indent=2), encoding="utf-8")
print("HTML written", len(html_doc), "bytes; images", len(img_refs))
