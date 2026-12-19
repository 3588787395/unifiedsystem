#!/usr/bin/env python3
"""R33 audit-pack.html 生成：自包含、0 外链、首屏二元结论、P0 对照、台账摘要、日志摘录、空白签署区。"""
from __future__ import annotations
import json, pathlib, html, re

ROOT = pathlib.Path.cwd()
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r33"
V = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

def e(s): return html.escape(str(s))

p_items = {p["id"].split()[0]: p for p in V["p_items"]}

# 日志摘录（raw 文件首行/关键行）
def excerpt(name, lines=4):
    p = OUT / "raw" / name
    if not p.exists(): return "<i>未采集</i>"
    txt = p.read_text(encoding="utf-8").splitlines()
    return "<br>".join(e(x) for x in txt[:lines])

p0_rows = []
for key, label in [("P0-A", "外部参照交接包"), ("P0-B", "独立性策略"), ("P0-C", "稳定版人类审阅包（7 项治理前置）"), ("P0-D", "托管原始件")]:
    p = p_items[key]
    notes = p.get("resolutions") or p.get("defects") or []
    defects = "<ul>" + "".join(f"<li>{e(d)}</li>" for d in notes) + "</ul>" if notes else ""
    boundary = p.get("boundary") or p.get("binary") or p.get("limitation") or ""
    p0_rows.append(f"""
    <tr>
      <td><b>{e(key)}</b><br><span class="sub">{e(label)}</span></td>
      <td class="{'pass' if p['verdict']=='pass' else 'fail'}"><b>{e(p['verdict'])}</b></td>
      <td>{e(p['fact'])}{defects}<div class="boundary">{e(boundary)}</div></td>
    </tr>""")

open_items = "".join(f"<li>{e(x)}</li>" for x in V["blocking_items"])
retained = "".join(f"<li>{e(x)}</li>" for x in V["r32_to_r33"]["retained_open"])

counts = V["counts"]
stage = json.loads((OUT / "stage-ledger.json").read_text(encoding="utf-8"))
stage_rows = "".join(
    f'<tr><td><b>{e(s["stage"])}</b></td><td class="{"pass" if s["verdict"]=="pass" else "fail"}"><b>{e(s["verdict"])}</b></td><td>{e("；".join(s["sub"]))}</td></tr>'
    for s in stage["stages"]
)

html_doc = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VERDICT-69 R33 增量独立审核包</title>
<style>
  :root {{ --ink:#1a2233; --mut:#5b6577; --line:#d9dee8; --bg:#f6f7fa; --pass:#177245; --fail:#b42318; --card:#fff; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font:15px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif; }}
  .wrap {{ max-width:1080px; margin:0 auto; padding:28px 22px 60px; }}
  h1 {{ font-size:24px; margin:0 0 6px; }}
  .meta {{ color:var(--mut); font-size:13px; }}
  .verdict-hero {{ margin:22px 0; padding:26px 24px; background:var(--card); border:1px solid var(--line); border-left:6px solid var(--fail); border-radius:12px; }}
  .verdict-hero .big {{ font-size:30px; font-weight:700; color:var(--fail); }}
  .grid {{ display:grid; grid-template-columns:repeat(5,1fr); gap:12px; margin:18px 0; }}
  .card {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px; }}
  .card .n {{ font-size:22px; font-weight:700; }}
  .card .t {{ color:var(--mut); font-size:12px; }}
  section {{ margin:26px 0; }}
  h2 {{ font-size:18px; border-bottom:2px solid var(--line); padding-bottom:6px; }}
  table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:10px; overflow:hidden; }}
  th,td {{ border-top:1px solid var(--line); padding:10px 12px; vertical-align:top; text-align:left; }}
  th {{ background:#eef1f6; font-size:13px; }}
  .pass {{ color:var(--pass); }} .fail {{ color:var(--fail); }}
  .sub {{ color:var(--mut); font-size:12px; }}
  .boundary {{ margin-top:8px; padding-top:8px; border-top:1px dashed var(--line); color:var(--mut); font-size:12.5px; }}
  pre {{ background:#0f172a; color:#e2e8f0; padding:12px; border-radius:8px; overflow:auto; font-size:12.5px; }}
  ul {{ margin:6px 0; padding-left:20px; }}
  .sign {{ background:var(--card); border:1px dashed var(--line); border-radius:10px; padding:18px; }}
  .sign table {{ border:none; }}
  .note {{ color:var(--mut); font-size:12.5px; }}
  .img-zero {{ color:var(--mut); font-size:12.5px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>VERDICT-69 · R33 增量独立审核包（严格二元）</h1>
  <div class="meta">审核人：fixed-reviewer-agent（AI，非人类审批人；不代签、不 seal、不伪造外部第三方）｜ 日期：{e(V['reviewed_at'])}</div>
  <div class="meta">审核候选 tag：{e(V['candidate_tag'])} = <code>{e(V['candidate_tag_commit'])}</code>｜ 复核 HEAD：<code>{e(V['head'])}</code></div>

  <div class="verdict-hero">
    <div class="meta">最终验收结论（首屏）</div>
    <div class="big">{e(V['final_verdict_label'])}</div>
    <div>增量范围：{e(V['audit_scope'])}</div>
  </div>

  <div class="grid">
    <div class="card"><div class="n">{counts['requirements_pass']}/{counts['requirements_pass']+counts['requirements_fail']}</div><div class="t">需求通过（fail {counts['requirements_fail']}）</div></div>
    <div class="card"><div class="n">{counts['constraints_pass']}/{counts['constraints_pass']+counts['constraints_fail']}</div><div class="t">约束（fail {counts['constraints_fail']}）</div></div>
    <div class="card"><div class="n">{counts['H_pass']}/{counts['H_total']}</div><div class="t">H 条目（fail {counts['H_fail']}）</div></div>
    <div class="card"><div class="n">{counts['WB_pass']}/{counts['WB_total']}</div><div class="t">WB 条目（fail {counts['WB_fail']}）</div></div>
    <div class="card"><div class="n">{counts['nc_closed']}/{counts['nc_total']}</div><div class="t">NC 关闭（open {counts['nc_open']}）</div></div>
  </div>

  <section>
    <h2>P0-A / B / C / D 逐项二元对照</h2>
    <table>
      <thead><tr><th>项</th><th>二元</th><th>实测证据 / 缺陷</th></tr></thead>
      <tbody>{''.join(p0_rows)}</tbody>
    </table>
  </section>

  <section>
    <h2>阶段二元（STAGE-0 ~ 4）</h2>
    <table>
      <thead><tr><th>阶段</th><th>二元</th><th>证据摘录</th></tr></thead>
      <tbody>{stage_rows}</tbody>
    </table>
  </section>

  <section>
    <h2>本地复跑摘录（独立复跑，非自述照抄）</h2>
    <div class="card">
      <div class="t">全量 pytest（复核 HEAD 4f529d5，R33b）：608 passed / 0 failed / exit 0 / 195.60s</div>
      <pre>{excerpt('pytest-full-r33b.log', 6)}</pre>
      <div class="t">unittest discover（11 OK）</div>
      <pre>{excerpt('unittest-r33b.log', 3)}</pre>
      <div class="t">lock status（带基线）/ cli verify</div>
      <pre>{excerpt('lock-status-r33b.log', 2)}
{excerpt('cli-verify-r33b.log', 2)}</pre>
      <div class="t">layers / first gate / R1–R7</div>
      <pre>{excerpt('layers-r33b.log', 1)}
{excerpt('first-gate-r33b.log', 2)}
{excerpt('ci-r1r7-r33b.log', 8)}</pre>
      <div class="t">clean-clone reproduce.sh（env -i）</div>
      <pre>{excerpt('reproduce-cleanclone.log', 12)}</pre>
    </div>
  </section>

  <section>
    <h2>维持未关闭项（不得据本轮交接件关闭）</h2>
    <ul>{open_items}</ul>
    <div class="note">R33 维持 open：{retained}</div>
  </section>

  <section>
    <h2>边界与不可变核实</h2>
    <ul>
      <li>冻结层 diff（a38d3ed..HEAD，engine/core/meta/seal/terminal）= 0 行。</li>
      <li>4945098..HEAD 无 v2/locks、无历史 VERDICT、无既有审核包改动；本轮无新 DECISION；seal.lock 保持 DECISION-L 后值 c0cc178a…ad6542。</li>
      <li>取证基准为 committed HEAD 4f529d5；git diff f07afcb..4f529d5 共 7 文件（新增 r33/MANIFEST.json，更新 stable-review POINTER/MANIFEST/ARCHIVE/RELEASE/PACKET，test-first-manifest.json 6 行随 prose 同步）。diff 中无 v2/locks、无 DECISION、无历史 VERDICT、无既有审核包改动；本审核产出仅为 reviewer-20261220-r33/ 与裁决书。旧 VERDICT-55–68 与 reviewer-20261219-r32 只读保留未变。</li>
      <li>审核期间作者并行提交的治理文档事后已并入 1a71b2b/9543048/f07afcb/4f529d5，不构成越界或未提交漂移。</li>
    </ul>
  </section>

  <section>
    <h2>证据图与局限</h2>
    <div class="img-zero">本包内嵌截图数量：0（未伪造图片；R18 提交件 6 张 1440×900 截图与 R12 复用图作为仓库只读引用，不在本包内嵌）。</div>
    <ul>
      <li>仅核验本地下载托管件，未联网回拉服务端；托管 head 为 9543048，tag 后文档/证据修复提交 f07afcb/4f529d5 本身未在托管 CI/v2-seal 重跑；tag 本身不打到托管 CI。</li>
      <li>未取得外部第三方参照实现或外部黄金向量；第二 oracle 两遍干净环境确定性本轮未重跑（R32 证据保留只读）；45 步浏览器 E2E 本轮未重跑。</li>
      <li>clean-clone 基线 captured_from_commit 1a71b2b；首跑一次 test_ui_e2e_browser palette 时序 flake，隔离复跑与全量复跑通过，expected notes 如实记录未掩盖。</li>
    </ul>
  </section>

  <section>
    <h2>稳定版人类终审签署区（空白 · 禁止 AI 填写）</h2>
    <div class="sign">
      <div class="note">资格：≥2 名互异、非作者人类；测试版代理审批（mentor-agent / independent-auditor）不得代签。</div>
      <table>
        <thead><tr><th>署名人类 #1</th><th>机构/角色</th><th>日期</th><th>放行结论</th><th>保留意见</th><th>签名</th></tr></thead>
        <tbody><tr><td></td><td></td><td></td><td></td><td></td><td></td></tr></tbody>
      </table>
      <table style="margin-top:10px">
        <thead><tr><th>署名人类 #2</th><th>机构/角色</th><th>日期</th><th>放行结论</th><th>保留意见</th><th>签名</th></tr></thead>
        <tbody><tr><td></td><td></td><td></td><td></td><td></td><td></td></tr></tbody>
      </table>
      <div class="note" style="margin-top:10px">人类终审结论（须人类填写）：____________________________________</div>
    </div>
  </section>
</div>
</body>
</html>"""

(OUT / "audit-pack.html").write_text(html_doc, encoding="utf-8")
# 自检：外链、标签平衡
ext = re.findall(r'https?://[^"\'\s)]+', html_doc)
for tag in ("html", "head", "body", "table", "section", "style"):
    op = len(re.findall(rf"<{tag}[ >]", html_doc)); cl = len(re.findall(rf"</{tag}>", html_doc))
    assert op == cl, (tag, op, cl)
print("html written; external links:", len(ext), "; tags balanced")
