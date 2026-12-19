# -*- coding: utf-8 -*-
"""R12 + R13 + R14 Addendum 自包含 HTML 审核包：VERDICT-54 结论 + 台账 + 真实截图(base64) + 未签终审区。

R13 收口 P2-a/b/d/g；R14 收口 P2-f。保留：P0-1 人类治理事实 + P2-c 托管 CI 未触发 + P2-e T2-8 独立性保留。
台账读取自 verdict.json / progress.json / requirements-ledger.json / stage-ledger.json / nc-ledger.json。
"""
from __future__ import annotations
import base64, json
from pathlib import Path

OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261220-r12")
raw = OUT / "raw"

def b64(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()

req = json.loads((OUT / "requirements-ledger.json").read_text(encoding="utf-8"))
stg = json.loads((OUT / "stage-ledger.json").read_text(encoding="utf-8"))
nc = json.loads((OUT / "nc-ledger.json").read_text(encoding="utf-8"))
vd = json.loads((OUT / "verdict.json").read_text(encoding="utf-8"))

def esc(x):
    return str(x).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def ul(items):
    return "<br>".join(esc(g) for g in items) if items else "—"

req_rows = "".join(
    f"<tr><td>{r['id']}</td><td>{esc(r['goal'])}</td><td><b>{esc(r['status'])}</b></td>"
    f"<td>{ul(r['gaps'])}</td></tr>" for r in req["requirements"])
stg_rows = "".join(
    f"<tr><td><b>{s['stage']}</b></td><td>{esc(s['status'])}</td>"
    f"<td>{ul(s['gaps'])}</td></tr>" for s in stg["stages"])
nc_rows = "".join(
    f"<tr><td>{n['id']}</td><td>{esc(n['title'])}</td><td>{n['severity']}</td>"
    f"<td><b>{esc(n['current_status'])}</b></td><td>{ul(n['gaps'])}</td></tr>" for n in nc["ncs"])
block = "".join(f"<li>{esc(b)}</li>" for b in vd["blocking_items"])
opens = "".join(f"<li>{esc(o)}</li>" for o in vd["open_items"])
m = vd["measured"]

# R13 + R14 已关闭项（合并 verdict.json r13/r14 记录）
r13 = vd.get("r13", {})
r14 = vd.get("r14", {})
closed = list(r13.get("closed", [])) + list(r14.get("closed", []))
closed_rows = "".join(
    f"<tr><td><b>{esc(c['id'])}</b></td><td><span class='tag t-grn'>{esc(c['verdict'])}</span></td>"
    f"<td>{esc(c['evidence'])}</td></tr>" for c in closed)
retained = "".join(f"<li>{esc(o)}</li>" for o in r14.get("retained", r13.get("retained", [])))

shots = [
    ("协议可视化层（R1–R16 / 32 形态 / 泡内泡外计数）", b64(raw / "VIZ-boundary-protocol.png")),
    ("结界三层与汽泡外被拦配置（红卡）", b64(raw / "VIZ-boundary-blocked.png")),
    ("H1–H25 / WB v2.0 工作台走查全屏", b64(raw / "H-WB-walkthrough.png")),
]
shot_html = "".join(f"<figure><figcaption>{esc(t)}</figcaption><img src='{u}'/></figure>" for t, u in shots)

html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>VERDICT-54 · R12 + R13 + R14 Addendum 审核包</title>
<style>
:root{{--bg:#0b1220;--card:#121d31;--line:#24344f;--txt:#dbe7f7;--mut:#8ea2c0;--red:#ff6b6b;--grn:#2ecc71;--yel:#e0b341}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--txt);font:14px/1.6 -apple-system,"Segoe UI",sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px}}
h1{{font-size:22px;margin:0 0 6px}} h2{{font-size:17px;margin:28px 0 12px;border-left:3px solid #5b8def;padding-left:10px}}
.sub{{color:var(--mut)}} .card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:14px 0}}
.verdict{{display:flex;gap:14px;flex-wrap:wrap}} .vbox{{flex:1;min-width:180px;border:1px solid var(--line);border-radius:10px;padding:14px;text-align:center}}
.vbox .k{{color:var(--mut);font-size:12px}} .vbox .v{{font-size:17px;font-weight:700;margin-top:6px}}
.g{{color:var(--grn)}} .y{{color:var(--yel)}} .r{{color:var(--red)}}
table{{width:100%;border-collapse:collapse;font-size:13px}} th,td{{border:1px solid var(--line);padding:8px;vertical-align:top;text-align:left}}
th{{background:#0e1829;color:var(--mut)}} ul{{margin:6px 0}} figure{{margin:16px 0;background:#0e1829;border:1px solid var(--line);border-radius:10px;padding:12px}}
figcaption{{color:var(--mut);margin-bottom:8px}} img{{max-width:100%;border-radius:8px}}
.sig{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}} .sig div{{border:1px dashed var(--line);border-radius:10px;padding:14px;color:var(--mut)}}
.tag{{display:inline-block;padding:2px 8px;border-radius:6px;font-size:12px}} .t-red{{background:#3a1414;color:var(--red)}} .t-yel{{background:#33290f;color:var(--yel)}} .t-grn{{background:#123322;color:var(--grn)}}
code{{background:#0e1829;padding:1px 5px;border-radius:4px}} .note{{border-left:3px solid var(--yel);padding-left:10px}}
</style></head><body><div class="wrap">

<h1>VERDICT-54 · R12 全量独立复核 + R13 / R14 Addendum 增量审核包</h1>
<div class="sub">复核日期 2026-12-20 ｜ 固定 reviewer（AI，非人类审批人）｜ HEAD <code>{vd['head'][:8]}</code> ｜ R12 证据目录 <code>reviewer-20261220-r12/</code> ｜ R13 <code>reviewer-20261220-r13/raw/</code> ｜ R14 <code>reviewer-20261220-r14/raw/</code></div>

<div class="card verdict">
  <div class="vbox"><div class="k">阶段 2 恢复</div><div class="v g">是 · 达标</div></div>
  <div class="vbox"><div class="k">阶段 3 启动</div><div class="v g">是 · 已实测活部署</div></div>
  <div class="vbox"><div class="k">阶段 4</div><div class="v y">证据级达成</div></div>
  <div class="vbox"><div class="k">最终验收</div><div class="v r">未达成 · 待治理闭环</div></div>
</div>
<div class="card note">本轮 AI 裁决：<b>技术/规范复核有条件通过（证据级 CONDITIONAL PASS）</b>。阶段2 恢复达标；阶段3 已具备启动条件且实测 100/100；阶段4 独立自举/真回滚 + 运行期加载校验证据达成。<b>R13 收口 P2-a/b/d/g，R14 收口 P2-f</b>；<b>最终验收未达成</b>，仅剩 <b>P0-1 人类治理程序事实</b> 与 <b>P2-c / P2-e</b> 挂账（T2-8 独立性保留继续挂账）。技术判定不被人类审批 pending 替代；最终放行与治理封存须人类终审。本轮未执行 seal、未伪造/代签审批；§11.6 仅生成进度封存备份，不替代 <code>seal.lock.json</code>。</div>

<h2>增量复核：已关闭项（技术闭环，附独立复跑证据）</h2>
<div class="card"><table><tr><th>编号</th><th>结论</th><th>源码 / 实测证据</th></tr>{closed_rows}</table></div>

<h2>R14 后继续挂账（未关闭，不得写成通过）</h2><div class="card"><ul>{retained}</ul></div>

<h2>独立复跑实测（本轮亲自运行，非采信日志自述）</h2>
<div class="card"><ul>
<li>pytest：<b>{m['pytest']}</b></li>
<li>定向测试：{m['targeted_tests']}</li>
<li>verify_artifacts：{m['verify_artifacts']}</li>
<li>CI R1–R7：{m['ci_r1_r7']}</li>
<li>阶段3 活部署：{m['stage3_live']}</li>
<li>阶段4 独立自举/回滚：{m['stage4_independent']}</li>
<li>先测门禁：{m['test_first_gate']}</li>
<li>loc：{m['loc']}</li>
<li>分层：{m['layers']}</li>
<li>R8 探针：{m['probe_r8']}</li>
<li>stage34：{m['stage34']}</li>
<li>四入口独立进程：{m['four_entry']}</li>
<li>unittest 桥接：{m['unittest_bridge']}</li>
<li>锁：{m['lock_status']}；{m['lock_pending']}</li>
<li>引擎 diff：{m['engine_diff']}</li>
<li>浏览器走查：{m['walkthrough']}</li>
</ul></div>

<h2>P0 阻断项（人类程序事实，单列）</h2><div class="card"><ul>{block}</ul></div>
<h2>开放项 / P2 保留意见（R14 后）</h2><div class="card"><ul>{opens}</ul></div>

<h2>① 17 条需求源判定（需求源，非派生条目）</h2>
<div class="card"><table><tr><th>ID</th><th>目标</th><th>状态</th><th>缺口 / 保留</th></tr>{req_rows}</table></div>

<h2>② 规范顺序与阶段 0–4 门禁</h2>
<div class="card"><table><tr><th>阶段</th><th>状态</th><th>缺口 / 保留</th></tr>{stg_rows}</table></div>

<h2>③ 派生实现条目台账（NC-01–13 / 约束 99 / H1–H25 / WB14，非需求源）</h2>
<div class="card"><table><tr><th>NC</th><th>标题</th><th>严重度</th><th>状态</th><th>缺口</th></tr>{nc_rows}</table></div>
<div class="card" style="margin-top:12px">
<ul>
<li>约束总表：声明 99 = 分组和 99 = 解析数据行 99，唯一 ID 无冲突（test_constraint_table_count 通过）。</li>
<li>H1–H25：映射表 25/25；23 后端实测 + 2 项豁免带依据；浏览器走查 25/25。</li>
<li>WB v2.0 验收 1–14：映射表 14/14 全部后端实测；浏览器走查 14/14。</li>
</ul></div>

<h2>④ 缺口意见 / 完善方案（R14 后挂账项，未包装通过）</h2>
<div class="card"><ul>
<li>P2-c：推送触发托管 GitHub Actions 并归档 CI 日志；验收：<code>github_hosted_triggered=true</code> 并有托管跑绿记录。</li>
<li>P2-e：引入未读过实现的一方另写可比实现或外部字节级黄金向量，消除 T2-8 独立性保留。</li>
<li>P0-1：人类书面审批闭环后按规范 seal 重封；AI 不代签、不伪造审批人。</li>
</ul>
<p class="sub">已关闭（技术闭环）：R13 — P2-a（stage4 接入 v2-seal.yml 步骤）、P2-b（stage3 12 拍观测 + six_3 落盘测试）、P2-d（unittest 桥接 5 用例）、P2-g（运行期加载校验固化入探针/阶段4）；R14 — P2-f（四入口独立子进程 + 独立工作树，config/artifact 双摘要一致）。</p></div>

<h2>⑤ 进度封存备份（§11.6，非治理审批）</h2>
<div class="card">进度封存包位于 <code>v2/evidence/audit-review-r12-20261220/SEALED-PROGRESS/</code>（tar.gz + SEAL-MANIFEST.json + ARCHIVE.sha256 + RESTORE.md）。该备份是进度档案，不写入、不替代 <code>v2/locks/seal.lock.json</code>，不得当作治理审批或锁启用；历史备份只增不改，R13/R14 复核其四件 sha256 未变。</div>

<h2>真实运行态截图（独立 Chromium 走查，沿用 R12 证据）</h2>
<div class="card">{shot_html}</div>

<h2>⑥ 人类终审签署区（未签 · AI 不代签）</h2>
<div class="card sig">
  <div>终审人：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>角色 / 资质：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>日期：<br><br>＿＿＿＿＿＿＿＿</div>
  <div>签名 / 审批哈希：<br><br>＿＿＿＿＿＿＿＿</div>
</div>
<div class="sub" style="margin-top:10px">治理事实：seal.lock.json <code>6c42de22…ac22890</code>；PENDING-APPROVALS <code>3acc7e6b…0deaf5</code>；三单 pending、approvers=[]。历史裁决 VERDICT-42–53 与 r4–r7、r8–r11 证据原件只读未改。</div>

</div></body></html>"""

(OUT / "audit-pack.html").write_text(html, encoding="utf-8")
print("wrote audit-pack.html", len(html), "bytes")
