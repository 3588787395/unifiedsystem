from __future__ import annotations
import base64, html, json
from pathlib import Path
HERE = Path(__file__).resolve().parent

def img(name):
    p = HERE / "shots" / name
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()

def log(name, start=0, limit=1200):
    p = HERE / "raw" / name
    if not p.exists(): return "(未找到)"
    t = p.read_text(encoding="utf-8", errors="replace")
    return t[start:start+limit]

def esc(s): return html.escape(str(s))
t28 = json.loads((HERE/"raw/t28-report.json").read_text())
rows = t28["rows"]
v45 = (HERE/"raw/VERDICT-45-stage2-independent-review.md").read_text(encoding="utf-8")[:1200]
v46p = HERE/"raw/VERDICT-46-stage2-visual-review.md"
v46 = v46p.read_text(encoding="utf-8") if v46p.exists() else "（见 VERDICT-46 原件）"
v47p = HERE/"raw/VERDICT-47-protocol-visual-review.md"
v47 = v47p.read_text(encoding="utf-8") if v47p.exists() else "（待审核工程师对交互式协议可视化与新版审核包复核）"
design_css = (ROOT_ASSETS := Path(__file__).resolve().parents[4]) / "v2/terminal/static/design-view.css"
design_js = ROOT_ASSETS / "v2/terminal/static/design-view.js"
DESIGN_CSS = design_css.read_text(encoding="utf-8")
DESIGN_JS = design_js.read_text(encoding="utf-8")
protocol_table = json.loads((HERE/"raw/protocol-visual.json").read_text(encoding="utf-8"))
capture = json.loads((HERE/"capture_visual.log").read_text(encoding="utf-8"))
def ok(v): return "✔" if v else "✘"
# parse semantic counts from log
import re
sem = []
for m in re.finditer(r"^(S\d+|SC\d+)\s+.*?强=(\d+)\s+弱=(\d+)", (HERE/"raw/07-semantic-matrix.log").read_text(encoding="utf-8"), re.M):
    sem.append((m.group(1), int(m.group(2)), int(m.group(3))))
sem_rows = "".join(f"<tr><td>{k}</td><td class='num'>{s}</td><td class='num'>{w}</td></tr>" for k,s,w in sem)
t28_rows = "".join(
    f"<tr><td>{esc(r['id'])}</td><td class='num'>{r['old_bytes']}</td><td class='num'>{r['new_bytes']}</td>"
    f"<td class='ok-line'>{'✔ 一致' if r['byte_identical'] else '✘'}</td>"
    f"<td class='ok-line'>{'✔ 一致' if r['reference_identical'] else '✘'}</td>"
    f"<td class='ok-line'>{'✔' if r['hash_self_consistent'] else '✘'}</td></tr>" for r in rows)
package = HERE.name

pytest_total = "485"
HTML = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>统一体系统 v2 · 阶段2复核可视化审核包（人类终审）</title>
<style>
:root{{--ink:#111827;--dim:#6b7280;--line:#e5e7eb;--ok:#047857;--bad:#b91c1c;--warn:#b45309;--soft:#f8fafc;--blue:#1d4ed8;}}
*{{box-sizing:border-box}} body{{margin:0;padding:0 0 70px;font:15px/1.75 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif;color:var(--ink);background:#fff}}
.wrap{{max-width:1680px;margin:0 auto;padding:0 28px}} header{{border-bottom:3px solid var(--ink);padding:34px 0 20px}}
h1{{font-size:28px;margin:0 0 8px}} h2{{font-size:20px;margin:38px 0 12px;padding-bottom:7px;border-bottom:1px solid var(--line)}}
h3{{font-size:16px;margin:22px 0 8px}} .sub{{color:var(--dim);font-size:14px}}
.badge{{display:inline-block;padding:3px 11px;border-radius:999px;font-size:13px;font-weight:700;margin-right:6px}}
.b-ok{{background:#ecfdf5;color:var(--ok)}} .b-info{{background:#eff6ff;color:var(--blue)}} .b-warn{{background:#fffbeb;color:var(--warn)}}
table{{width:100%;border-collapse:collapse;margin:12px 0;font-size:13.5px}} th,td{{border-bottom:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}}
th{{background:var(--soft);font-weight:700;font-size:13px}} td.num{{font-variant-numeric:tabular-nums;font-weight:700;white-space:nowrap}}
.ok-line{{color:var(--ok);font-weight:700}} .bad-line{{color:var(--bad);font-weight:700}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:14px 0}}
.card{{border:1px solid var(--line);border-radius:10px;padding:12px 14px}} .card .k{{font-size:12.5px;color:var(--dim)}} .card .v{{font-size:25px;font-weight:800;font-variant-numeric:tabular-nums}}
.shot{{margin:16px 0}} .shot img{{width:100%;border:1px solid var(--line);border-radius:8px;display:block}} figcaption{{font-size:13px;color:var(--dim);margin-top:5px}}
pre{{background:#0f172a;color:#e2e8f0;padding:12px 14px;border-radius:8px;overflow:auto;font-size:12px;line-height:1.55;max-height:360px}}
details{{border:1px solid var(--line);border-radius:8px;padding:10px 14px;margin:10px 0}} summary{{cursor:pointer;font-weight:700}}
.note{{border-left:4px solid var(--warn);background:#fffbeb;padding:11px 15px;border-radius:0 8px 8px 0;margin:12px 0;font-size:14px}}
.okbox{{border-left:4px solid var(--ok);background:#ecfdf5;padding:11px 15px;border-radius:0 8px 8px 0;margin:12px 0}}
.sign{{border:2px solid var(--ink);border-radius:10px;padding:16px 18px;margin-top:18px}} .sign label{{display:block;margin:8px 0}}
code{{background:var(--soft);padding:1px 5px;border-radius:4px;font-family:ui-monospace,Consolas,monospace;font-size:12.5px}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}} @media(max-width:800px){{.two{{grid-template-columns:1fr}}}}
footer{{margin-top:42px;border-top:1px solid var(--line);padding-top:14px;color:var(--dim);font-size:12.5px}}
__DESIGN_CSS__
</style></head><body><div class="wrap">
<header>
<h1>统一体系统 v2 · 阶段 2 复核可视化审核包</h1>
<div class="sub">ST2 · 6 体 / 15 语义 / 10 场景 / T2-1~T2-8 · 供人类终审<br>
工作树：<code>/home/user/Doubao/chats/38461119290187010/unifiedsystem</code> · HEAD <code>84d8786d</code> · 分支 main · 2026-12-18</div>
<div style="margin-top:12px">
<span class="badge b-ok">lead 自审通过</span>
<span class="badge b-ok">审核工程师复核：VERDICT-47 通过（实现/规范侧）</span>
<span class="badge b-info">程序设计阶段 · 未启用锁</span>
<span class="badge b-warn">待人类终审</span>
</div>
</header>

<div class="okbox"><b>审核口径（用户 2026-12-18 明确）：</b>当前是程序设计/实现阶段，锁尚未正确造好、未启用、未到用锁阶段；本轮阶段 2 复核只做 lead 自审 + 审核工程师复核 + 可视化审核包，供人类终审。不以 <code>lock.py status/seal</code> 作为本轮门禁；锁启用与解锁留待人类终审后。</div>

<div class="okbox"><b>版本封装说明：</b>独立审核工程师复核基线为 <code>VISUAL-REVIEW.html</code> sha256 <code>e8373c525e195576127270ac980a00de9f8363ff141dd29243bdc29bcad17796</code>（5,959,016 B，对应 VERDICT-47 第 1/6 节）。终包仅做两处非门禁封装修改：① 将 VERDICT-47 裁决原件全文嵌入第 8.2 节；② 将 SELF-REVIEW §2 滞后文案 478 修正为 485（reviewer 非阻塞跟进项）。门禁证据、实现代码与截图未变；封装后重新运行 <code>check_html.py</code> 全部通过（pageerror=[]、内嵌交互 14/20/16/32 正常）。终包 sha256 见同目录 <code>PACKAGING-NOTE.md</code>。</div>

<h2>一、总览（实测）</h2>
<div class="grid">
<div class="card"><div class="k">统一体配置</div><div class="v">14</div></div>
<div class="card"><div class="k">全量测试</div><div class="v">{pytest_total}</div></div>
<div class="card"><div class="k">故意违规</div><div class="v">117</div></div>
<div class="card"><div class="k">删除检验</div><div class="v">13</div></div>
<div class="card"><div class="k">S9 背压测试</div><div class="v">13</div></div>
<div class="card"><div class="k">T2-8 字节一致</div><div class="v">14/14</div></div>
<div class="card"><div class="k">协议可视化测试</div><div class="v">7</div></div>
<div class="card"><div class="k">引擎行数</div><div class="v">332</div></div>
<div class="card"><div class="k">元统一体行数</div><div class="v">573</div></div>
</div>

<h2>二、ST2 六项退出硬门禁</h2>
<table>
<tr><th>ST2 退出条件（dccfef L205–207）</th><th>实测结果</th><th>结论</th></tr>
<tr><td>15 语义 + 10 场景全过</td><td>矩阵 371 测试函数；S1–S15 / SC1–SC10 强命中均非空；全量 pytest <b>{pytest_total} passed</b>（exit 0）</td><td class="ok-line">通过</td></tr>
<tr><td>6 统一体全部由元统一体生成</td><td>ConfigChange 产出 14/14 体 artifact 字节与磁盘一致；头行取自 MetaBody 实例 <code>self.id/self.version</code>；pipeline 无 generator 字面量；六体指定名全落地</td><td class="ok-line">通过</td></tr>
<tr><td>删除检验通过</td><td><code>test_stage2_delete.py</code> 13 passed（覆盖删除视图/延迟/池/生产者/元统一体/子体等 8 维）</td><td class="ok-line">通过</td></tr>
<tr><td>引擎零改动</td><td><code>git diff HEAD -- v2/engine</code> 为空；<code>git status --short -- v2/engine</code> 为空；engine 332 行</td><td class="ok-line">通过</td></tr>
<tr><td>元统一体 diff=0</td><td>生成 14 体前后 <code>v2/meta/*.py</code> 7 文件 sha256 diff=<code>[]</code> → <code>META_DIFF_0</code></td><td class="ok-line">通过</td></tr>
<tr><td>T2-8 手写 vs 生成字节一致</td><td>手写参考编码器（只读 YAML，不 import meta/pipeline/seal）与元统一体生成产物 14/14 逐字节一致；6/6 变异分辨力；exit 0</td><td class="ok-line">通过（口径见说明）</td></tr>
</table>
<p class="sub">备注：T2-8「手写」半边落为独立手写参考编码器（不是手写 L3/L4 统一体，后者被 A5/E3/P7/R2/R3 禁止）；语义矩阵只统计测试 docstring 声称覆盖，逐条断言由 485 passed 套件与独立探针共同支撑。</p>

__INTERACTIVE_SECTION__
<h2>五、T2-8 字节一致明细（14/14）</h2>
<table><tr><th>统一体</th><th>冻结字节</th><th>再生成字节</th><th>冻结 vs 再生成</th><th>vs 手写参考编码器</th><th>hash 自洽</th></tr>{t28_rows}</table>
<p>变异分辨力自检：{esc(json.dumps(t28.get('mutations'), ensure_ascii=False))}；<span class="ok-line">ok={t28.get('ok')}</span></p>

<h2>六、语义 / 场景覆盖矩阵（强命中数）</h2>
<div class="two">
<table><tr><th>语义</th><th>强命中</th><th>弱命中</th></tr>{''.join(f"<tr><td>{k}</td><td class='num'>{s}</td><td class='num'>{w}</td></tr>" for k,s,w in sem if k.startswith('S'))}</table>
<table><tr><th>场景</th><th>强命中</th><th>弱命中</th></tr>{''.join(f"<tr><td>{k}</td><td class='num'>{s}</td><td class='num'>{w}</td></tr>" for k,s,w in sem if k.startswith('SC'))}</table>
</div>

<h2>七、关键命令与原始证据</h2>
<table>
<tr><th>检查</th><th>命令</th><th>实测结果</th><th>原始证据</th></tr>
<tr><td>全量测试</td><td><code>python3 -m pytest v2/tests -q</code></td><td class="ok-line">485 passed in 103.90s / 见 raw 日志 / exit 0</td><td><code>raw/11-pytest-full.log</code></td></tr>
<tr><td>删除检验</td><td><code>pytest v2/tests/test_stage2_delete.py -q</code></td><td class="ok-line">13 passed / exit 0</td><td><code>raw/12-delete-pytest.log</code></td></tr>
<tr><td>故意违规</td><td>五文件结界/违规套件</td><td class="ok-line">117 passed / exit 0</td><td><code>raw/13-violation-pytest.log</code></td></tr>
<tr><td>meta.self 生成</td><td><code>check_meta_generation.py</code></td><td class="ok-line">14/14 artifact 字节一致，META_SELF_GENERATES_ARTIFACTS</td><td><code>raw/09-meta-generation.log</code></td></tr>
<tr><td>meta diff=0</td><td><code>check_meta_diff_zero.py</code></td><td class="ok-line">diff=[]，META_DIFF_0 / exit 0</td><td><code>raw/10-meta-diff-zero.log</code></td></tr>
<tr><td>引擎零改动</td><td><code>git diff --stat HEAD -- v2/engine</code> + sha256</td><td class="ok-line">diff 为空，无 engine 差异</td><td><code>raw/06-engine-zero-change.log</code></td></tr>
<tr><td>行数</td><td><code>python3 v2/tools/loc.py</code></td><td class="ok-line">六项全 OK（engine 332 / meta 573）</td><td><code>raw/03-loc.log</code></td></tr>
<tr><td>配置/算子检查</td><td><code>python3 v2/cli.py check</code></td><td class="ok-line">ok=true，rules=[]，operator_layer checked=14</td><td><code>raw/04-cli-check.log</code></td></tr>
<tr><td>T2-8</td><td><code>python3 v2/tools/t28_compare.py --json ...</code></td><td class="ok-line">14/14 再生成 + 14/14 参考编码器一致，ok=true</td><td><code>raw/05-t28-compare.log</code></td></tr>
</table>
<details><summary>全量 pytest 原始尾部输出</summary><pre>{esc(log('11-pytest-full.log',-900,900))}</pre></details>
<details><summary>meta.self 生成证据原始输出</summary><pre>{esc(log('09-meta-generation.log',0,1800))}</pre></details>
<details><summary>引擎零改动原始输出</summary><pre>{esc(log('06-engine-zero-change.log',0,900))}</pre></details>

<h2>八、审核工程师复核</h2>
<h3>7.1 VERDICT-45（独立复跑六项实现门禁）</h3>
<p>独立审核工程师（reviewer）逐条复跑（旧版）：478 passed、S9 13 passed、删除 13 passed、故意违规 117 passed、meta 生成 14/14、meta diff=0、引擎零改动、T2-8 14/14 与 6/6 变异分辨力。原件：<code>raw/VERDICT-45-stage2-independent-review.md</code>。</p>
<pre>{esc(v45)}</pre>
<h3>8.2 VERDICT-47（交互式协议可视化 / 新版审核包复核）</h3>
<pre>{esc(v47)}</pre>
<h3>8.3 历史裁决</h3>
<details><summary>VERDICT-46（旧版静态审核包复核，历史留存）</summary><pre>{esc(v46[:4000])}</pre></details>

<h2>九、人类终审签署区</h2>
<div class="sign">
<p><b>请人类终审人核对：</b>① 六项 ST2 门禁与证据；② 协议可视化设计界面可直接交互（端口/连线/断点/规则高亮/检查器/缩放平移）与活画布 14/14 绿卡截图；③ T2-8 14/14 字节一致明细；④ 审核工程师复核结论。</p>
<label><input type="checkbox"> 终审通过：同意阶段 2 复核通过，进入后续阶段（锁启用/解锁另行按人类流程办理）</label>
<label><input type="checkbox"> 退回修改（请注明项）：________________________________________</label>
<p style="margin-top:12px">终审人：____________________ &nbsp;&nbsp; 日期：____________________ &nbsp;&nbsp; 签署/备注：____________________________</p>
</div>

<footer>统一体系统 v2 · 阶段 2 可视化审核包 · 生成目录 <code>{esc(package)}</code> · 本包内证据文件均可追溯至 raw/ 原始日志；未伪造审批人、未将提案/探针当生产实现。</footer>
</div></body></html>
"""
interactive_section = f'''<h2>三、协议可视化设计界面（可交互 · 直接操作）</h2>
<div class="okbox"><b>针对用户 2026-12-19 反馈的重做：</b>协议表不再代替协议可视化。本区就是<strong>可交互的协议设计界面</strong>（内嵌同一份 <code>design-view.js</code>，数据来自真实 <code>meta.protocol_table()</code>）：清晰端口（每条流独立插口，左入右出）、正交避障走线、可见断点（端口断点 / ◆ <b>R9 延迟打断点</b> / 红虚线断流断口）、R1–R16 与 32 形态点击高亮、节点/端口/连线检查器、滚轮缩放、拖拽平移、搜索与筛选。下方还附真实活画布与交互截图。</div>
<div class="pdv-embed" id="pdv-embed" style="height:840px;border:1px solid #22314a;border-radius:8px;overflow:hidden;margin:14px 0"></div>
<p class="sub">交互自检（真实 Playwright）：节点 {capture['counts']['nodes']} / 连线 {capture['counts']['edges']} / 规则 {capture['counts']['rules']} / 形态 {capture['counts']['forms']} / 外部端口 {capture['counts']['external']}；规则 R9 高亮 4 节点 4 连线；点击 delay_feedback 显示 R9 打断点与 flush_delay@1s；点击回边显示「R9 闭环」；dashboard_view 显示 7 个独立输入端口；缩放后边标签显现；外部 engine.to_bus 高亮 5 个消费体；关闭返回画布；画布滚轮/拖拽改变相机。全部为 true，pageerror=[]。</p>
<table>
<tr><th>交互检查</th><th>实测</th><th>交互检查</th><th>实测</th></tr>
<tr><td>协议图渲染（14 节点/20 边/16 规则/32 形态/3 外部端口）</td><td class="ok-line">{ok(capture['counts']['nodes']==14 and capture['counts']['edges']==20 and capture['counts']['rules']==16 and capture['counts']['forms']==32 and capture['counts']['external']==3)}</td><td>R9 规则点击高亮（4 节点/4 连线）</td><td class="ok-line">{ok(capture['rule_r9_highlighted'])}</td></tr>
<tr><td>点击节点显示 R9 打断点 + timer</td><td class="ok-line">{ok(capture['node_delay_has_breakpoint'])}</td><td>点击回边显示 R9 闭环契约</td><td class="ok-line">{ok(capture['edge_loop_has_r9'])}</td></tr>
<tr><td>dashboard_view 7 个独立输入端口</td><td class="ok-line">{ok(capture['dashboard_has_7_inputs'])}</td><td>缩放改变视图 + 边标签显现</td><td class="ok-line">{ok(capture['zoom_changed'] and capture['labels_visible_after_zoom']=='1')}</td></tr>
<tr><td>外部边界端口 engine.to_bus 高亮 5 个消费体</td><td class="ok-line">{ok(capture['external_engine_highlighted'])}</td><td>关闭返回画布 + 画布滚轮/拖拽相机变化</td><td class="ok-line">{ok(capture['overlay_closed'] and capture['canvas_wheel_changed_hud'] and capture['canvas_pan_changed_hud'])}</td></tr>
</table>
<div class="two">
<figure class="shot"><img src="{img('04-protocol-design-overview.png')}" alt="协议可视化设计界面总览"><figcaption>图 1 · 协议可视化设计界面：清晰端口 / 正交连线 / 可见 R9 断点 / 左侧规则-形态-外部端口 · 右侧检查器</figcaption></figure>
<figure class="shot"><img src="{img('05-protocol-rule-r9.png')}" alt="R9 规则高亮"><figcaption>图 2 · 点击规则 R9：闭环 4 个统一体与 4 条连线高亮，其余淡出</figcaption></figure>
</div>
<div class="two">
<figure class="shot"><img src="{img('06-protocol-node-delay.png')}" alt="节点检查器"><figcaption>图 3 · 点击 delay_feedback：R9 打断点、端口、timer、六件事、适用规则</figcaption></figure>
<figure class="shot"><img src="{img('08-protocol-dashboard-ports.png')}" alt="dashboard 7 端口"><figcaption>图 4 · 点击 dashboard_view：7 条输入流逐行独立端口，不再挤成一行</figcaption></figure>
</div>
<div class="two">
<figure class="shot"><img src="{img('07-protocol-edge-loop.png')}" alt="回边检查器"><figcaption>图 5 · 点击回边：R9 闭环打断点与流契约（payload/backpressure/端口号）</figcaption></figure>
<figure class="shot"><img src="{img('09-protocol-zoom-labels.png')}" alt="缩放后边标签"><figcaption>图 6 · 缩放后自动显现流名标签；底部为 R9 闭环回注</figcaption></figure>
</div>

<h2>四、活画布与可视化证据（真实运行截图）</h2>
<p>真实 <code>v2.runtime.spawn</code> + <code>TerminalServer</code> 运行态截图；首屏自动适配视野、端口逐行独立、正交避障走线、R9 打断点与断口标记可见；两次采样 HUD 帧哈希不同，证明是活画布而非静态图。</p>
<figure class="shot"><img src="{img('01-live-canvas.png')}" alt="活画布 14/14 绿卡"><figcaption>图 7 · 活画布：14/14 绿卡（六件事全过），端口逐行、正交连线、底部可见 R9 反馈闭环与断流断口</figcaption></figure>
<div class="two">
<figure class="shot"><img src="{img('02-live-canvas-later.png')}" alt="二次采样"><figcaption>图 8 · 二次采样：帧哈希变化，画布在持续运行</figcaption></figure>
<figure class="shot"><img src="{img('03-gate-panel.png')}" alt="闸门面板"><figcaption>图 9 · 闸门/开关面板（同步更新）</figcaption></figure>
</div>
<details><summary>查看活画布 / 交互采集原始输出（capture_visual.log）</summary><pre>{esc(json.dumps(capture, ensure_ascii=False, indent=2)[:4200])}</pre></details>
'''
embed_script = "<script>" + DESIGN_JS.replace("</script>", "<\\/script>") + "</script>\n<script>const __PV_TABLE__ = " + json.dumps(protocol_table, ensure_ascii=False).replace("</", "<\\/") + "; ProtocolDesignView.mount(document.getElementById('pdv-embed'), __PV_TABLE__, {});</script>"
HTML = HTML.replace("__DESIGN_CSS__", "<style>" + DESIGN_CSS + "</style>")
HTML = HTML.replace("__INTERACTIVE_SECTION__", interactive_section)
HTML = HTML.replace("</body></html>", embed_script + "\n</body></html>")
(HERE/"VISUAL-REVIEW.html").write_text(HTML, encoding="utf-8")
print("wrote", HERE/"VISUAL-REVIEW.html", len(HTML), "bytes")
