#!/usr/bin/env python3
"""Build self-contained audit-pack.html for R34 (0 external links, 0 images, blank sign-off)."""
from __future__ import annotations
import json, os, html, re

BASE = "/home/user/Doubao/chats/38461119290187010/unifiedsystem"
OUT = os.path.join(BASE, "v2/evidence/audit/reviewer-20261220-r34")
RAW = os.path.join(OUT, "raw")

v = json.load(open(os.path.join(OUT, "verdict.json"), encoding="utf-8"))
req = json.load(open(os.path.join(OUT, "requirements-ledger.json"), encoding="utf-8"))
con = json.load(open(os.path.join(OUT, "constraints-ledger.json"), encoding="utf-8"))
hwb = json.load(open(os.path.join(OUT, "hwb-ledger.json"), encoding="utf-8"))
nc = json.load(open(os.path.join(OUT, "nc-ledger.json"), encoding="utf-8"))

def excerpt(name, pattern=None, n=1):
    p = os.path.join(RAW, name)
    if not os.path.exists(p):
        return "(日志缺失)"
    lines = open(p, encoding="utf-8", errors="replace").read().splitlines()
    if pattern:
        hits = [l for l in lines if re.search(pattern, l)]
        lines = hits[-n:] or lines[-n:]
    else:
        lines = lines[-n:]
    return html.escape("\n".join(lines).strip())

def gate_row(label, log, pattern, result, note=""):
    ex = excerpt(log, pattern)
    return f"<tr><td><strong>{html.escape(label)}</strong></td><td class='res'>{html.escape(result)}</td><td><pre class='ex'>{ex}</pre></td><td class='ref'>raw/{html.escape(log)}</td><td>{html.escape(note)}</td></tr>"

gates = [
    ("全量 pytest", "pytest-full.log", r"passed|failed", "617 passed / 0 failed, exit 0", "全量 v2/tests 独立复跑 179.77s"),
    ("unittest discover", "unittest.log", r"Ran|OK", "11 tests OK, exit 0", ""),
    ("五层分层", "layers.log", r"L1", "L1 12 / L2 3 / L3 7 / L4 36 / L5 3, unclassified=[]", ""),
    ("先测后开发门禁", "first-gate.log", r"checked|violations", "checked 39, violations=[], exit 0", ""),
    ("锁（带基线）", "lock-status.log", r"结界|LOCK", "LOCK_OK, exit 0", "V2_BASELINE_LOCK=base-lock-before-r24.json"),
    ("锁（无基线 fail-closed）", "lock-no-baseline.log", r"结界|LOCK", "fail-closed, exit 1", "env -u V2_BASELINE_LOCK"),
    ("独立性检查", "independence.log", r"decisions_checked", "ok=true, 13 单, issues=[]", ""),
    ("CI R1–R7", "ci-r1r7.log", r"R1|all|true", "R1–R7 全部 true, exit 0", ""),
    ("外部参照向量", "ext-vectors.log", r"WAITING", "WAITING_EXTERNAL_INPUT, ok=false", "无占位外部向量"),
    ("cli verify", "cli-verify.log", r"mismatches", "ok=true, mismatches=[]", ""),
    ("独立 oracle", "oracle.log", r"mutation_detected", "ok=true, 15 产物, mutation_detected=true", ""),
    ("T2-8 行为等价", "t28.log", r"equivalent|oracle", "13/13 equivalent, discrimination/spec oracle true", ""),
    ("Stage3 活部署", "stage3.log", r"all_done|live_effect", "100/100 live effect, all_done=true, legacy_factory_calls=0", ""),
    ("Stage4 独立自举/回滚", "stage4.log", r"rollback_ok|all_ok|engine_participates", "B3 n=20, rollback_ok=true, engine_participates=false, all_ok=true", ""),
    ("干净克隆复现", "reproduce-cleanclone.log", r"passed|rc=0", "lock/unittest/layers/independence/ext/v10/pytest 全 rc=0；617 passed", "env -i, checkout ea2645d"),
]

gate_rows = "\n".join(gate_row(*g) for g in gates)

p0 = []
for it in v["p_items"]:
    verdict = html.escape(it["verdict"])
    cls = "pass" if it["verdict"] == "pass" else "fail"
    defects = ""
    if it.get("non_blocking_defects"):
        rows = "".join(
            f"<li><strong>{html.escape(d['id'])} · {html.escape(d['severity'])}</strong> — {html.escape(d['location'])}<br>{html.escape(d['evidence'])}<br><span class='note'>影响：{html.escape(d['impact'])}</span></li>"
            for d in it["non_blocking_defects"])
        defects = f"<ul class='defects'>{rows}</ul>"
    p0.append(f"<tr><td><strong>{html.escape(it['id'])}</strong></td><td class='{cls}'>{verdict}</td><td>{html.escape(it['fact'])}{defects}</td></tr>")
p0_rows = "\n".join(p0)

open_fails = [r for r in req["requirements"] if r["verdict"] == "fail"]
open_ncs = [n for n in nc["ncs"] if n["state"] == "open"]
open_rows = "\n".join(f"<li><strong>{html.escape(r['id'])}</strong> {html.escape(r['goal'])} — fail/open 维持</li>" for r in open_fails)
open_rows += "\n".join(f"<li><strong>{html.escape(n['id'])}</strong> {html.escape(n['title'])} — open 维持</li>" for n in open_ncs)

c = v["counts"]
ledger_summary = f"""
<table class='led'>
<tr><th>台账</th><th>总数</th><th>通过/关闭</th><th>未通过/开放</th></tr>
<tr><td>需求 REQ</td><td>{c['requirements_pass']+c['requirements_fail']}</td><td>{c['requirements_pass']}</td><td>{c['requirements_fail']}</td></tr>
<tr><td>约束</td><td>{c['constraints_pass']+c['constraints_fail']}</td><td>{c['constraints_pass']}</td><td>{c['constraints_fail']}</td></tr>
<tr><td>界面 H</td><td>{c['H_total']}</td><td>{c['H_pass']}</td><td>{c['H_fail']}</td></tr>
<tr><td>工作台 WB</td><td>{c['WB_total']}</td><td>{c['WB_pass']}</td><td>{c['WB_fail']}</td></tr>
<tr><td>非规则项 NC</td><td>{c['nc_total']}</td><td>{c['nc_closed']}</td><td>{c['nc_open']}</td></tr>
</table>"""

html_doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>VERDICT-70 · R34 严格终审审核包</title>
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
.ref{{color:var(--muted);font-size:12px;white-space:nowrap;}}
.note{{color:var(--muted);}}
.defects{{margin-top:8px;}}
.defects li{{margin:6px 0;}}
.led td{{text-align:center;}}
.signoff{{border:1px dashed var(--line);border-radius:10px;padding:16px;color:var(--muted);}}
.signoff table td{{height:34px;}}
.open{{color:var(--fail);}}
code{{background:#f1f3f6;padding:1px 4px;border-radius:4px;}}
</style>
</head>
<body>
<div class="wrap">

<div class="banner">
  <h1>VERDICT-70 · 统一体系统 v2 R34 严格二元独立审核包</h1>
  <div class="verdict">最终验收结论：不通过 / 不合格</div>
  <div class="meta">
    审核基准 HEAD <code>{html.escape(v['head'])}</code> · 候选 tag <code>{html.escape(v['candidate_tag'])}</code> = <code>{html.escape(v['candidate_tag_commit'])}</code><br>
    审核人：{html.escape(v['reviewer'])} · 日期：{html.escape(v['reviewed_at'])} · 方法：{html.escape(v['method'])[:120]}…<br>
    边界：{html.escape(v['boundary_note'])}
  </div>
</div>

<section>
  <h2>一、P0 逐项二元裁决</h2>
  <table>
    <tr><th>P0 项</th><th>裁决</th><th>事实与证据（实读 diff/代码 + 独立复跑）</th></tr>
    {p0_rows}
  </table>
</section>

<section>
  <h2>二、门禁独立复跑记录（原始日志摘录）</h2>
  <table>
    <tr><th>门禁</th><th>结果</th><th>日志摘录</th><th>原始日志</th><th>备注</th></tr>
    {gate_rows}
  </table>
  <p class="note">注：全量 pytest 617 passed、0 failed；未出现失败用例。外部参照向量维持 WAITING_EXTERNAL_INPUT，不掩盖偶发项。</p>
</section>

<section>
  <h2>三、台账汇总（R34 增量复核，沿用 R32/R33 逐条台账）</h2>
  {ledger_summary}
</section>

<section>
  <h2>四、维持开放项（如实保留，未软化）</h2>
  <ul class="open">
    {open_rows}
    <li><strong>P2-e G1 外部性</strong>：oracle/期望向量/黄金字面量出自同一仓库/会话内代理，无外部第三方实现或独立黄金数据集。</li>
    <li><strong>P2-e G2 身份冲突</strong>：参照方/审批方分离仅落机器规则，完全独立判定待外部参照方入场。</li>
    <li><strong>STAGE-4</strong>：内部 B1–B4/N=20/回滚/引擎不参与已达成；外部独立性、人类终审与阶段四件稳定治理封存未完成。</li>
    <li><strong>稳定版人类终审</strong>：≥2 名互异非作者人类签署未完成；AI/代理不代签。</li>
  </ul>
</section>

<section>
  <h2>五、证据图与归档</h2>
  <p>本审核包内嵌证据图：<strong>0 张</strong>（本轮未生成截图/图表；所有证据以 raw/ 原始日志与清单哈希为准，不伪造图片）。</p>
  <p class="note">托管原始件：CI run 50560490030（head ea2645d，8/8 success）、v2-seal run 50560490015（16/16 success）；tag-push v2-seal 50560723738 zero-base fail-closed 属预期。清单哈希/bytes 见 MANIFEST-r34.json 与各 evidence MANIFEST。</p>
</section>

<section>
  <h2>六、人类签署区（留空，未代签）</h2>
  <div class="signoff">
    <p>本审核包为 AI 固定审核人产出，<strong>不构成人类批准</strong>。下列字段须由 ≥2 名互异、非作者人类终审人现场填写；当前全部留空。</p>
    <table>
      <tr><th>终审人</th><th>身份/独立声明</th><th>利益冲突</th><th>结论（放行 / 附条件 / 拒绝）</th><th>签署</th><th>日期</th></tr>
      <tr><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td></tr>
      <tr><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td><td>&nbsp;</td></tr>
    </table>
    <p class="note">MANIFEST status=DRAFT、signed=false；无预填姓名/结论，无代签/预签。</p>
  </div>
</section>

<section>
  <h2>七、局限与未执行项</h2>
  <ul>
    <li>仅核验本地下载件，未联网回拉服务端 run 结论；post-tag 文档/证据提交 2e1a371 本身未在托管 CI/v2-seal 重跑。</li>
    <li>本轮未重跑 45 步浏览器 E2E 两遍确定性（沿用 R32 提交件只读证据）。</li>
    <li>外部独立参照与人类终审不在本轮可执行范围；相关开放项维持不通过。</li>
    <li>并发工作树漂移（范围边界）：审核基准为 HEAD 2e1a371 / tag ea2645d；会话期间出现 3 个未提交、未纳入基线的并发改动（backpressure.py D2 校验、test 9→10、DECISION-N pending/approvers=[]），非本审核人产出、未独立复验、未审批/seal，不构成本裁决通过依据；D1/D2 在 reviewed baseline 上仍为非阻断残余。</li>
  </ul>
</section>

</div>
</body>
</html>"""

with open(os.path.join(OUT, "audit-pack.html"), "w", encoding="utf-8") as f:
    f.write(html_doc)
print("audit-pack.html written:", len(html_doc), "bytes")
