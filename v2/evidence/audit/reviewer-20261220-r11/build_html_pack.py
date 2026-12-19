# -*- coding: utf-8 -*-
"""生成自包含 HTML 审核包：VERDICT-53 结论 + 台账 + 真实截图（base64）+ 未签终审区。"""
from __future__ import annotations
import base64, json
from pathlib import Path

OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261220-r11")
raw = OUT / "raw"

def b64(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()

req = json.loads((OUT / "requirements-ledger.json").read_text(encoding="utf-8"))
stg = json.loads((OUT / "stage-ledger.json").read_text(encoding="utf-8"))
nc = json.loads((OUT / "nc-ledger.json").read_text(encoding="utf-8"))
vd = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

def esc(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

req_rows = "".join(
    f"<tr><td>{r['id']}</td><td>{esc(r['goal'])}</td><td><b>{esc(r['status'])}</b></td>"
    f"<td>{'<br>'.join(esc(g) for g in r['gaps'])}</td></tr>"
    for r in req["requirements"]
)
stg_rows = "".join(
    f"<tr><td><b>{s['stage']}</b></td><td>{esc(s['status'])}</td>"
    f"<td>{'<br>'.join(esc(g) for g in s['gaps'])}</td></tr>"
    for s in stg["stages"]
)
nc_rows = "".join(
    f"<tr><td>{n['id']}</td><td>{esc(n['title'])}</td><td>{n['severity']}</td>"
    f"<td><b>{esc(n['current_status'])}</b></td><td>{'<br>'.join(esc(g) for g in n['gaps'])}</td></tr>"
    for n in nc["ncs"]
)
block = "".join(f"<li>{esc(b)}</li>" for b in vd["blocking_items"])
opens = "".join(f"<li>{esc(o)}</li>" for o in vd["open_items"])
m = vd["measured"]

shots = [
    ("协议可视化层（R1–R16 / 32 形态 / 泡内泡外计数）", b64(raw / "VIZ-boundary-protocol.png")),
    ("结界三层与汽泡外被拦配置（红卡）", b64(raw / "VIZ-boundary-blocked.png")),
    ("H1–H25 / WB v2.0 工作台走查全屏", b64(raw / "H-WB-walkthrough.png")),
]
shot_html = "".join(
    f"<figure><figcaption>{esc(t)}</figcaption><img src='{u}'/></figure>" for t, u in shots
)

html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>VERDICT-53 · R11 全量审核包</title>
<style>
:root{{--bg:#0b1220;--card:#121d31;--line:#24344f;--txt:#dbe7f7;--mut:#8ea2c0;--red:#ff6b6b;--grn:#2ecc71;--yel:#e0b341}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--txt);font:14px/1.6 -apple-system,"Segoe UI",sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:17px;margin:28px 0 12px;border-left:3px solid #5b8def;padding-left:10px}}
.sub{{color:var(--mut)}} .card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:14px 0}}
.verdict{{display:flex;gap:14px;flex-wrap:wrap}} .vbox{{flex:1;min-width:180px;border:1px solid var(--line);border-radius:10px;padding:14px;text-align:center}}
.vbox .k{{color:var(--mut);font-size:12px}} .vbox .v{{font-size:18px;font-weight:700;margin-top:6px;color:var(--red)}}
table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{border:1px solid var(--line);padding:8px;vertical-align:top;text-align:left}}
th{{background:#0e1829;color:var(--mut)}} ul{{margin:6px 0}} figure{{margin:16px 0;background:#0e1829;border:1px solid var(--line);border-radius:10px;padding:12px}}
figcaption{{color:var(--mut);margin-bottom:8px}} img{{max-width:100%;border-radius:8px}}
.sig{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}} .sig div{{border:1px dashed var(--line);border-radius:10px;padding:14px;color:var(--mut)}}
.tag{{display:inline-block;padding:2px 8px;border-radius:6px;font-size:12px}} .t-red{{background:#3a1414;color:var(--red)}} .t-yel{{background:#33290f;color:var(--yel)}} .t-grn{{background:#123322;color:var(--grn)}}
code{{background:#0e1829;padding:1px 5px;border-radius:4px}}
</style></head><body><div class="wrap">

<h1>VERDICT-53 · R8/R9/R10/R11 后全量独立复核审核包</h1>
<div class="sub">复核日期 2026-12-20 ｜ 固定 reviewer（AI，非人类审批人）｜ HEAD <code>84d8786d</code> ｜ 证据目录 <code>v2/evidence/audit/reviewer-20261220-r11/</code></div>

<div class="card verdict">
  <div class="vbox"><div class="k">阶段 2 恢复</div><div class="v">不能 · 不合格</div></div>
  <div class="vbox"><div class="k">阶段 3 启动</div><div class="v">禁止 · 未完成</div></div>
  <div class="vbox"><div class="k">阶段 4 达成</div><div class="v">未达成</div></div>
  <div class="vbox"><div class="k">最终验收</div><div class="v">未达成 · 不合格</div></div>
</div>
<div class="card">本轮 AI 审核结论：阶段 2 仍不合格、阶段 3 禁止作为已完成阶段启动、阶段 4 未收口、最终验收未达成。人类终审/审批是程序事实边界，<b>不构成放过未完成项的理由</b>。本轮未执行 seal、未伪造审批、未生成合格封存备份。</div>

<h2>独立复跑实测</h2>
<div class="card"><ul>
<li>pytest：<b>{m['pytest']}</b></li>
<li>loc：{m['loc']}</li>
<li>R8 探针：{m['probe_r8']}</li>
<li>G4 运行期：{m['g4_runtime']}</li>
<li>CLI：{m['cli_check']}；{m['cli_verify']}</li>
<li>锁：{m['lock_status']}；引擎 diff：{m['engine_diff']}</li>
<li>分层：{m['layers']}</li>
<li>阶段3 模板：{m['stage3_templates']}</li>
<li>阶段4 自举：{m['stage4_bootstrap']}</li>
<li>浏览器走查：{m['walkthrough']}</li>
</ul></div>

<h2>阻断项（P0）</h2><div class="card"><ul>{block}</ul></div>
<h2>开放项 / 保留</h2><div class="card"><ul>{opens}</ul></div>

<h2>17 条需求源判定</h2>
<div class="card"><table><tr><th>ID</th><th>目标</th><th>状态</th><th>缺口</th></tr>{req_rows}</table></div>

<h2>阶段 0–4 门禁</h2>
<div class="card"><table><tr><th>阶段</th><th>状态</th><th>缺口</th></tr>{stg_rows}</table></div>

<h2>NC-01–13 复核</h2>
<div class="card"><table><tr><th>NC</th><th>标题</th><th>严重度</th><th>状态</th><th>缺口</th></tr>{nc_rows}</table></div>

<h2>真实运行态截图（独立 Chromium 走查）</h2>
<div class="card">{shot_html}</div>

<h2>人类终审签署区（未签 · AI 不代签）</h2>
<div class="card sig">
  <div>终审人：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>角色 / 资质：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>日期：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>签名 / 审批哈希：<br><br>＿＿＿＿＿＿＿＿</div>
</div>
<div class="sub" style="margin-top:10px">治理事实：seal.lock.json <code>6c42de22…ac22890</code>；PENDING-APPROVALS <code>3acc7e6b…0deaf5</code>；三单 pending、approvers=[]。历史裁决 VERDICT-42–52 与 r4–r7 包只读未改。</div>

</div></body></html>"""

(OUT / "audit-pack.html").write_text(html, encoding="utf-8")
print("wrote audit-pack.html", len(html), "bytes")
