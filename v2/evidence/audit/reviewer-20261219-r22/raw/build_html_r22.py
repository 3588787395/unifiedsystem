"""R22 audit-pack.html：自包含、无外链；首屏二元结论+关键未关闭事实+计数；逐条对照矩阵；内嵌真实截图；签署区未签。"""
from __future__ import annotations
import json, pathlib, hashlib, base64, html

ROOT = pathlib.Path(__file__).resolve().parents[5]
R22 = ROOT / "v2/evidence/audit/reviewer-20261219-r22"
OUT = R22 / "audit-pack.html"

def load(n): return json.loads((R22 / f"{n}.json").read_text(encoding="utf-8"))
cl=load("constraints-ledger"); rl=load("requirements-ledger"); hw=load("hwb-ledger"); nc=load("nc-ledger"); st=load("stage-ledger"); vd=json.loads((R22/"verdict.json").read_text(encoding="utf-8"))
LB={"pass":"通过","fail":"不通过"}
def esc(x): return html.escape(str(x or ""))

def ev(e):
    if not e: return "—"
    if isinstance(e, list):
        return "<br>".join(ev(x) for x in e)
    g=e.get("gap")
    if g:
        desc=g.get('desc') or e.get('excerpt'); impact=g.get('impact'); retest=g.get('retest')
        return f"<span class='gap'>缺口：{esc(desc)}</span><br><span class='impact'>影响：{esc(impact)}</span><br><span class='retest'>复验：{esc(retest)}</span>"
    if e.get("kind")=="gap":
        return f"<span class='gap'>缺口：{esc(e.get('excerpt',''))}</span><br><span class='ref'>{esc(e.get('ref') or '—')}</span>"
    return f"<span class='ev'>{esc(e.get('excerpt',''))}</span><br><span class='ref'>{esc(e.get('evidence_file') or e.get('ref') or '—')}</span>"

# 图片（R18 本轮真实截图 4 + R12 只读复用 3）
IMAGES = [
 ("v2/evidence/ui-e2e-r18/01-canvas.png", "R18 本轮 · 打开画布首屏（图元 541）"),
 ("v2/evidence/ui-e2e-r18/02-validated.png", "R18 本轮 · 工作台校验 ok（problems=[]，测试 outputs_count=26）"),
 ("v2/evidence/ui-e2e-r18/03-applied.png", "R18 本轮 · 生成并应用 probe.ui_r18.generated.py"),
 ("v2/evidence/ui-e2e-r18/04-canvas-after-apply.png", "R18 本轮 · 关闭工作台后画布含新体、sink 收帧"),
 ("v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-protocol.png", "R12 只读复用 · 协议可视化层（R1–R16 chip、32 形态、泡内/泡外计数）"),
 ("v2/evidence/audit/reviewer-20261220-r12/raw/VIZ-boundary-blocked.png", "R12 只读复用 · 三层结界与汽泡外被拦红卡"),
 ("v2/evidence/audit/reviewer-20261220-r12/raw/H-WB-walkthrough.png", "R12 只读复用 · H1–H25 / WB 工作台全屏；R22 不依赖此图下结论"),
]
imgs_html=[]
for rel,cap in IMAGES:
    p=ROOT/rel; b=p.read_bytes(); sha=hashlib.sha256(b).hexdigest()
    b64=base64.b64encode(b).decode()
    imgs_html.append(f"<figure><img src='data:image/png;base64,{b64}' alt='{esc(cap)}'/><figcaption>{esc(cap)}<br>sha256 `{sha}` · {esc(rel)}</figcaption></figure>")

def rows(entries, idkey, textkey):
    out=[]
    for x in entries:
        v=x["verdict"]; cls="pass" if v=="pass" else "fail"
        out.append(f"<tr><td class='id'>{esc(x[idkey])}</td><td><span class='{cls}'>{LB[v]}</span></td><td>{esc(x.get(textkey,''))}</td><td class='evcol'>{ev(x.get('evidence'))}</td></tr>")
    return "\n".join(out)

req_rows=rows(rl["requirements"],"id","goal")
con_rows=rows(cl["constraints"],"id","text")
def hwb_rows(entries):
    out=[]
    for x in entries:
        v=x["verdict"]; cls="pass" if v=="pass" else "fail"
        tests="；".join(x.get("backend_tests") or [])
        out.append(f"<tr><td class='id'>{esc(x['id'])}</td><td><span class='{cls}'>{LB[v]}</span></td><td>{esc(x.get('status',''))}<br><span class='ref'>{esc(tests)}</span></td><td class='evcol'>{ev(x.get('evidence'))}</td></tr>")
    return "\n".join(out)
h_rows=hwb_rows(hw["H"]); wb_rows=hwb_rows(hw["WB"])
nc_rows="\n".join(
    f"<tr><td class='id'>{esc(x['id'])}</td><td><span class='{'pass' if x['closed'] else 'fail'}'>{LB[x['verdict']]}</span></td><td>{esc(x.get('title',''))}</td><td class='evcol'>{esc(x.get('note',''))}</td></tr>" for x in nc["ncs"])
st_rows="\n".join(
    f"<tr><td class='id'>{esc(s['stage'])}</td><td><span class='{'pass' if s['verdict']=='pass' else 'fail'}'>{LB[s['verdict']]}</span></td><td>{esc('；'.join(s['gaps']))}</td></tr>" for s in st["stages"])

c=vd["counts"]
p_items="\n".join(f"<li><b>{esc(p['id'])}</b>：{esc(p['fact'])}<br><span class='impact'>影响：{esc(p['impact'])}</span>；<span class='retest'>复验：{esc(p['reopen'])}</span></li>" for p in vd["p_items"])

# 日志摘录
def log(name):
    p=R22/"raw"/name
    if not p.exists(): return ""
    txt=p.read_text(encoding="utf-8",errors="replace").strip().splitlines()
    return "<br>".join(esc(x) for x in txt[:12])

HTML=f"""<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>VERDICT-58 R22 严格终审</title>
<style>
:root{{--ink:#1a2330;--line:#d9e0e8;--bg:#f6f8fb;--pass:#1c7a4d;--fail:#b3261e;--card:#fff;}}
*{{box-sizing:border-box}} body{{margin:0;font-family:-apple-system,"Segoe UI","PingFang SC",sans-serif;color:var(--ink);background:var(--bg)}}
.wrap{{max-width:1280px;margin:0 auto;padding:24px}}
.banner{{background:var(--card);border:1px solid var(--line);border-left:6px solid var(--fail);border-radius:12px;padding:22px}}
.banner h1{{margin:0 0 8px;font-size:24px}} .verdict{{font-size:30px;font-weight:800;color:var(--fail)}}
.cards{{display:flex;gap:14px;flex-wrap:wrap;margin:18px 0}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 18px;min-width:120px}}
.card .n{{font-size:26px;font-weight:800}} .card .l{{color:#5a6675;font-size:13px}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:16px 0}}
h2{{font-size:18px;margin:0 0 12px}} table{{border-collapse:collapse;width:100%;font-size:13px}}
th,td{{border:1px solid var(--line);padding:7px 9px;vertical-align:top}} th{{background:#eef2f7}}
.id{{white-space:nowrap;font-weight:700}} .evcol{{min-width:300px}}
.pass{{color:var(--pass);font-weight:700}} .fail{{color:var(--fail);font-weight:700}}
.gap{{color:var(--fail)}} .impact{{color:#8a5a00}} .retest{{color:#3a6ea5}} .ev{{color:var(--ink)}} .ref{{color:#5a6675;font-size:12px}}
ul{{margin:6px 0}} li{{margin:8px 0}}
.gallery{{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}}
figure{{margin:0;background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:10px}}
figure img{{width:100%;border-radius:6px}} figcaption{{font-size:12px;color:#5a6675;margin-top:8px}}
pre{{background:#0f1722;color:#e6edf3;border-radius:8px;padding:12px;font-size:12px;overflow:auto;white-space:pre-wrap}}
.sign{{border:2px dashed var(--line);border-radius:12px;padding:22px;margin-top:16px;color:#5a6675}}
.sign .row{{display:flex;gap:40px;margin-top:14px}}
.small{{font-size:12px;color:#5a6675}}
</style></head><body><div class='wrap'>

<div class='banner'>
<h1>VERDICT-58 · R22 严格终审审核包（统一体系统 v2）</h1>
<div class='verdict'>最终验收结论：不通过</div>
<p class='small'>复核轮次 R22 · 2026-12-19 · 复核人 fixed-reviewer-agent（AI，非人类审批人）。检出 HEAD <code>{esc(vd['head'])}</code>；整改生产提交 <code>{esc(vd['production_head'])}</code>。裁决仅二元；不代签、不 seal、不改生产实现/锁/审批/历史裁决。</p>
</div>

<div class='cards'>
<div class='card'><div class='n'>{c['requirements_pass']}/{c['requirements_pass']+c['requirements_fail']}</div><div class='l'>需求源通过</div></div>
<div class='card'><div class='n'>{c['constraints_pass']}/{c['constraints_pass']+c['constraints_fail']}</div><div class='l'>约束通过</div></div>
<div class='card'><div class='n'>{c['H_pass']}/{c['H_total']}</div><div class='l'>H 通过</div></div>
<div class='card'><div class='n'>{c['WB_pass']}/{c['WB_total']}</div><div class='l'>WB 通过</div></div>
<div class='card'><div class='n'>{c['nc_closed']}/{c['nc_total']}</div><div class='l'>NC 关闭</div></div>
</div>

<section><h2>关键未关闭事实（P0-1 / P2-c / P2-e，未软化）</h2><ul>{p_items}</ul></section>

<section><h2>阶段 0–4 二元裁决</h2><table><tr><th>阶段</th><th>裁决</th><th>缺口</th></tr>{st_rows}</table></section>

<section><h2>17 需求源逐条对照</h2><table><tr><th>ID</th><th>裁决</th><th>目标</th><th>直接证据 / 精确缺口</th></tr>{req_rows}</table></section>

<section><h2>99 约束逐条对照矩阵</h2><table><tr><th>ID</th><th>裁决</th><th>约束</th><th>直接证据 / 精确缺口（影响·复验）</th></tr>{con_rows}</table></section>

<section><h2>H1–H25 逐条</h2><table><tr><th>ID</th><th>裁决</th><th>类型</th><th>证据 / 缺口</th></tr>{h_rows}</table></section>

<section><h2>WB1–14 逐条</h2><table><tr><th>ID</th><th>裁决</th><th>类型</th><th>证据 / 缺口</th></tr>{wb_rows}</table></section>

<section><h2>NC-01–13 逐条</h2><table><tr><th>ID</th><th>裁决</th><th>标题</th><th>说明</th></tr>{nc_rows}</table></section>

<section><h2>本轮复跑日志摘录</h2>
<p class='small'>pytest-full.log（当前工作树 586 passed / 4 failed；4 项均为 stage3 all_done 证据一致性）：</p><pre>{log('pytest-full.log')}</pre>
<p class='small'>lock-status.log（exit 1 / LOCK_MISMATCH 12）：</p><pre>{log('lock-status.log')}</pre>
<p class='small'>stage3-live-deploy.log（live_effect 100/100；six_6=0/100；all_done=false）：</p><pre>{log('stage3-live-deploy.log')}</pre>
<p class='small'>ui-e2e-browser.log（真实 Chromium headless，18 步全 true，engine_errors=[]）：</p><pre>{log('ui-e2e-browser.log')}</pre>
</section>

<section><h2>内嵌真实截图（R18 本轮 4 + R12 只读复用 3；标注 sha / 来源轮次，未伪造）</h2><div class='gallery'>{''.join(imgs_html)}</div></section>

<section><h2>R18 → R22 关闭 / 保留 / 降级 / 纠正</h2>
<ul>
<li><b>本轮关闭：</b>{esc('、'.join(vd['r18_to_r22']['closed']))}</li>
<li><b>保留未关闭：</b>{esc('、'.join(vd['r18_to_r22']['retained_open']))}</li>
<li><b>本轮降级：</b>{esc('、'.join(vd['r18_to_r22']['downgraded']))}</li>
<li><b>纠正：</b>{esc(vd['r18_to_r22']['corrected'])}</li>
</ul>
<p class='small'>未执行/局限：托管未在 82642c2/38009ed 重跑；P0-6 待人类终审；P2-e 外部独立参照/黄金向量未取得；mentor-led-iteration.md 为流程说明，未变更验收判据；工作树未提交改动未 revert/未 commit。旧裁决 VERDICT-55/56/57 只读保留。</p>
</section>

<div class='sign'>
<b>终审签署区（未签）</b>
<div class='row'><div>审核结论：不通过（AI 复核，非人类审批）</div><div>人类审批人：＿＿＿＿＿＿（待 ≥2 人、互异、非作者书面审批）</div><div>签署时间：＿＿＿＿＿＿</div></div>
<p class='small'>本包不含任何伪造审批、签名或 seal；上锁/审批闭环须经真实人类审批链。</p>
</div>

</div></body></html>"""

OUT.write_text(HTML, encoding="utf-8")
print("written", OUT, OUT.stat().st_size)
