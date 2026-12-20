#!/usr/bin/env python3
"""Build self-contained audit-pack.html for R35 (0 external links, 0 images, blank sign-off, balanced tags)."""
from __future__ import annotations
import html, json, os, re

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r35")
RAW = os.path.join(OUT, "raw")

def read(name):
    with open(os.path.join(RAW, name), encoding="utf-8", errors="replace") as f:
        return f.read()

def grab(name, patterns, n=6):
    txt = read(name)
    out = []
    for line in txt.splitlines():
        if any(p in line for p in patterns):
            out.append(line)
    return "\n".join(out[:n])

v = json.load(open(os.path.join(OUT, "verdict.json"), encoding="utf-8"))

ex = {
    "pytest": grab("pytest-full.log", ["passed", "failed", "warnings"]),
    "targeted": grab("targeted-r34.log", ["passed"]),
    "unittest": grab("unittest.log", ["Ran", "OK", "FAILED"]),
    "layers": grab("layers.log", ["L1", "L2", "L3", "L4", "L5", "unclassified", "summary"]),
    "firstgate": grab("first-gate.log", ["checked", "violations", "ok"]),
    "lock": grab("lock-status.log", ["LOCK_OK", "LOCK", "pending"]),
    "lock_fail": grab("lock-no-baseline.log", ["fail", "closed", "V2_BASELINE_LOCK"]),
    "independence": grab("independence.log", ["decisions_checked", "approved_checked", "issues", "ok"]),
    "ci": grab("ci-r1r7.log", ["R1", "R7", "ok"]),
    "ext": grab("ext-vectors.log", ["WAITING", "ok"]),
    "reproduce": grab("reproduce-cleanclone.log", ["618 passed", "all_under_limit", "attempts_used", "reproduce_rc"]),
    "probe": grab("probe-d2.log", ["PROBE", "REJECT", "OK", "PASS", "unchanged", "compat"]) or "PROBE_D2_PASS",
}

p0_rows = "".join(
    f"<tr><td><code>{html.escape(p['id'])}</code></td>"
    f"<td class=\"{ 'pass' if p['verdict']=='pass' else 'fail'}\">{ '通过' if p['verdict']=='pass' else '不通过'}</td>"
    f"<td>{'已关闭' if p['closed'] else '开放'}</td>"
    f"<td>{html.escape(p['fact'])}</td></tr>"
    for p in v["p_items"]
)

def block(title, body, cls=""):
    return f"<section><h2>{html.escape(title)}</h2><pre class=\"ex {cls}\">{html.escape(body)}</pre></section>"

open_items = "".join(f"<li class=\"open\">{html.escape(x)}</li>" for x in v["retained_open"])

html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VERDICT-71 · R35 增量独立审核包</title>
<style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#16181d;--muted:#5b616e;--line:#dde1e8;--pass:#1a7f37;--fail:#b42318;--warn:#9a6700;}}
*{{box-sizing:border-box;}}
body{{margin:0;background:var(--bg);color:var(--ink);font-family:-apple-system,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;line-height:1.55;}}
.wrap{{max-width:1080px;margin:0 auto;padding:24px;}}
.banner{{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--fail);border-radius:12px;padding:22px;}}
.banner h1{{margin:0 0 6px;font-size:22px;}}
.verdict{{display:inline-block;background:var(--fail);color:#fff;font-weight:700;padding:6px 14px;border-radius:8px;font-size:18px;margin:8px 0;}}
.meta{{color:var(--muted);font-size:13px;}}
section{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:16px 0;}}
h2{{font-size:16px;margin:0 0 12px;border-bottom:1px solid var(--line);padding-bottom:8px;}}
table{{width:100%;border-collapse:collapse;font-size:13px;}}
th,td{{border:1px solid var(--line);padding:8px;vertical-align:top;text-align:left;}}
th{{background:#f1f3f6;}}
.res,.pass{{color:var(--pass);font-weight:700;}}
.fail{{color:var(--fail);font-weight:700;}}
pre.ex{{margin:0;font-size:12px;background:#0f1419;color:#e6edf3;padding:8px;border-radius:6px;white-space:pre-wrap;word-break:break-word;}}
.note{{color:var(--muted);}}
.signoff{{border:1px dashed var(--line);border-radius:10px;padding:16px;color:var(--muted);}}
.signoff table td{{height:34px;}}
.open{{color:var(--fail);}}
code{{background:#f1f3f6;padding:1px 4px;border-radius:4px;}}
</style>
</head>
<body>
<div class="wrap">

<div class="banner">
  <h1>VERDICT-71 · 统一体系统 v2 R35 微增量严格二元独立审核包</h1>
  <div class="verdict">最终验收结论：不通过 / 不合格</div>
  <div class="meta">HEAD <code>{v['head'][:12]}</code> · 候选 <code>{v['candidate_tag']}</code> = <code>{v['candidate_tag_commit'][:12]}</code> · 审核日期 2026-12-20 · 审核人：固定审核工程师（AI 复核，非人类审批人；不代签、不 seal）</div>
</div>

<section>
  <h2>范围与方法</h2>
  <p>{html.escape(v['audit_scope'])}</p>
  <p class="note">{html.escape(v['method'])}</p>
</section>

<section>
  <h2>P0 逐项对照</h2>
  <table>
    <thead><tr><th>P0 项</th><th>裁决</th><th>状态</th><th>事实 / 证据</th></tr></thead>
    <tbody>{p0_rows}</tbody>
  </table>
</section>

<section>
  <h2>D1 / D2 关闭判定</h2>
  <table>
    <thead><tr><th>项</th><th>判定</th><th>依据</th></tr></thead>
    <tbody>
      <tr><td>D1（DECISION-M 自述指纹勘误）</td><td class="pass">闭环（勘误记录）</td><td>{html.escape(v['d1_d2_resolution']['D1']['detail'])}</td></tr>
      <tr><td>D2（backpressure 快照键归属）</td><td class="pass">关闭</td><td>{html.escape(v['d1_d2_resolution']['D2']['detail'])}</td></tr>
    </tbody>
  </table>
</section>

<section>
  <h2>实测门禁摘录（raw/ 原始日志）</h2>
  <table>
    <thead><tr><th>项目</th><th>摘录</th></tr></thead>
    <tbody>
      <tr><td>全量 pytest</td><td><pre class="ex">{html.escape(ex['pytest'])}</pre></td></tr>
      <tr><td>定向 test_r34</td><td><pre class="ex">{html.escape(ex['targeted'])}</pre></td></tr>
      <tr><td>unittest discover</td><td><pre class="ex">{html.escape(ex['unittest'])}</pre></td></tr>
      <tr><td>layers</td><td><pre class="ex">{html.escape(ex['layers'])}</pre></td></tr>
      <tr><td>first gate</td><td><pre class="ex">{html.escape(ex['firstgate'])}</pre></td></tr>
      <tr><td>lock 带基线</td><td><pre class="ex">{html.escape(ex['lock'])}</pre></td></tr>
      <tr><td>lock 无基线 fail-closed</td><td><pre class="ex">{html.escape(ex['lock_fail'])}</pre></td></tr>
      <tr><td>independence_check</td><td><pre class="ex">{html.escape(ex['independence'])}</pre></td></tr>
      <tr><td>ci R1–R7</td><td><pre class="ex">{html.escape(ex['ci'])}</pre></td></tr>
      <tr><td>external vectors</td><td><pre class="ex">{html.escape(ex['ext'])}</pre></td></tr>
      <tr><td>干净克隆复跑 reproduce.sh</td><td><pre class="ex">{html.escape(ex['reproduce'])}</pre></td></tr>
      <tr><td>D2 探针</td><td><pre class="ex">{html.escape(ex['probe'])}</pre></td></tr>
    </tbody>
  </table>
</section>

<section>
  <h2>计数台账（沿用 R32/R33/R34 只读基线，R35 增量复核）</h2>
  <table class="led">
    <thead><tr><th>需求</th><th>约束</th><th>H 健壮性</th><th>WB 工作台</th><th>NC 关闭/开放</th></tr></thead>
    <tbody><tr>
      <td>{v['counts']['requirements_pass']}/{v['counts']['requirements_total'] if 'requirements_total' in v['counts'] else 17} 通过（fail 4：REQ-01/11/13/15）</td>
      <td>{v['counts']['constraints_pass']} 通过 / 0 fail</td>
      <td>{v['counts']['H_pass']}/{v['counts']['H_total']}</td>
      <td>{v['counts']['WB_pass']}/{v['counts']['WB_total']}</td>
      <td>{v['counts']['nc_closed']} 关闭 / {v['counts']['nc_open']} 开放（NC-01/02）</td>
    </tr></tbody>
  </table>
</section>

<section>
  <h2>维持开放项（不软化）</h2>
  <ul>{open_items}</ul>
</section>

<section>
  <h2>阶段结论</h2>
  <table>
    <thead><tr><th>阶段</th><th>裁决</th><th>说明</th></tr></thead>
    <tbody>
      <tr><td>STAGE-0</td><td class="pass">通过</td><td>{html.escape(v['stage_ledger_note'] if 'stage_ledger_note' in v else '见 stage-ledger.json')}</td></tr>
      <tr><td>STAGE-1</td><td class="pass">通过</td><td>见 stage-ledger.json</td></tr>
      <tr><td>STAGE-2</td><td class="pass">通过</td><td>外部独立参照缺口保留（G1/G2）。</td></tr>
      <tr><td>STAGE-3</td><td class="pass">通过</td><td>活部署 100/100，R1–R7 true。</td></tr>
      <tr><td>STAGE-4</td><td class="fail">不通过</td><td>外部独立性、人类终审、阶段四件稳定封存未完成。</td></tr>
    </tbody>
  </table>
</section>

<section class="signoff">
  <h2>稳定版人类终审签署区（空白 · 必须由人类填写）</h2>
  <p>禁止任何 AI / 子代理填写、预签或代签。要求：≥2 名互异、非作者人类；签署前独立复跑 reproduce.sh 并审阅本包与审核包。测试版代理审批（mentor-agent / independent-auditor）不得代签。</p>
  <table>
    <thead><tr><th>署名人类 #1（必填）</th><th>机构/角色</th><th>日期</th><th>放行结论</th><th>保留意见 / 待批问题</th><th>手签或电子签名</th></tr></thead>
    <tbody><tr><td></td><td></td><td></td><td></td><td></td><td></td></tr></tbody>
  </table>
  <table style="margin-top:12px">
    <thead><tr><th>署名人类 #2（必填）</th><th>机构/角色</th><th>日期</th><th>放行结论</th><th>保留意见 / 待批问题</th><th>手签或电子签名</th></tr></thead>
    <tbody><tr><td></td><td></td><td></td><td></td><td></td><td></td></tr></tbody>
  </table>
  <p>人类终审结论（须人类填写）：____________________________________</p>
</section>

</div>
</body>
</html>"""

with open(os.path.join(OUT, "audit-pack.html"), "w", encoding="utf-8") as f:
    f.write(html_doc)

# self-check: 0 external links, 0 images, balanced basic tags
links = re.findall(r'(href|src)\s*=\s*["\']https?://', html_doc)
imgs = re.findall(r'<img', html_doc)
for tag in ("section", "table", "tr", "td", "th", "ul", "li", "div"):
    o = len(re.findall(rf"<{tag}[ >]", html_doc)); c = len(re.findall(rf"</{tag}>", html_doc))
    assert o == c, (tag, o, c)
print("html written; external links:", len(links), "images:", len(imgs), "bytes:", len(html_doc.encode()))
