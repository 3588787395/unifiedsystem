# -*- coding: utf-8 -*-
"""R18 审核包 HTML（VERDICT-57）生成器：自包含、内嵌真实截图与日志摘录。"""
from __future__ import annotations
import base64, hashlib, json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R18 = AUD / "reviewer-20261220-r18"
RAW = R18 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def readj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

verdict = readj(R18 / "verdict.json")
reqs = readj(R18 / "requirements-ledger.json")["requirements"]
cons = readj(R18 / "constraints-ledger.json")["constraints"]
hwb = readj(R18 / "hwb-ledger.json")
ncs = readj(R18 / "nc-ledger.json")["ncs"]
stages = readj(R18 / "stage-ledger.json")["stages"]

def ev_path(ev: dict) -> Path | None:
    f = ev.get("evidence_file")
    if not f:
        return None
    f = f.split(":")[0]
    if f.startswith("raw/"):
        return RAW / f[4:]
    return ROOT / f

def ev_sha(ev: dict) -> str:
    p = ev_path(ev)
    return sha(p)[:16] if p and p.exists() else "—"

def esc(x):
    return str(x if x is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

def ev_cell(ev: dict) -> str:
    if not ev:
        return "<span class='mut'>—</span>"
    k = ev["kind"]
    ref = f"<code>{esc(ev['ref'])}</code>" if ev.get("ref") else ""
    ex = f"<div>{esc(ev['excerpt'])}</div>" if ev.get("excerpt") else ""
    f = ev.get("evidence_file")
    sh = f"<div class='mut'>证据：{esc(f)}（sha256 {ev_sha(ev)}…）</div>" if f else ""
    if k == "gap":
        g = ev["gap"]
        return (f"<span class='fail'><b>不通过·缺口</b></span>{ex}"
                f"<div>缺口：{esc(g['desc'])}</div>"
                f"<div>影响：{esc(g['impact'])}</div>"
                f"<div>复验条件：{esc(g['retest'])}</div>")
    return f"{ref}{ex}{sh}"

# ---- 截图：R18 本轮真实 Chromium E2E（4 张）；R12 只读复用（3 张，标来源 sha/轮次） ----
R18_EVID = ROOT / "v2/evidence/ui-e2e-r18"
SHOTS = [
 (R18_EVID / "01-canvas.png", "19c339aeee53e7125c9553a99ec7562bfb3900bc4b186739a7b7b2aceff4fd78",
  "R18 真实 Chromium E2E 01：打开画布首屏，图元 541。来源：本轮重跑生成，未伪造。"),
 (R18_EVID / "02-validated.png", "ba4a0fdfb826c0ca3cc669e108fbd9e34f79f846de0b1e9954ddc8b93fde6a77",
  "R18 E2E 02：工作台校验 ok 页（validate problems=[]；测试 outputs_count=26）。"),
 (R18_EVID / "03-applied.png", "6c40da4e656aaf9d49cff494e4a3514d1f1c5545af2c378a54d15cfdb0bae839",
  "R18 E2E 03：生成并应用 probe.ui_r18.generated.py（含 def build）后。"),
 (R18_EVID / "04-canvas-after-apply.png", "39fd38112cde51c8224d71f700c0bf2bcf5b5ae58b9fa771177f2d4647223777",
  "R18 E2E 04：关闭工作台后画布含新体 probe.ui_r18，sink 收到帧。"),
 (AUD / "reviewer-20261220-r12/raw/VIZ-boundary-protocol.png", "d38f1dded36b975878aeb99d6c76767b48682cd1f888ad8d8ffa3793734c6455",
  "R12 独立 Chromium 走查：协议可视化层（R1–R16 chip、32 形态、泡内/泡外计数、协议总览）。来源：reviewer-20261220-r12，本轮只读复用。"),
 (AUD / "reviewer-20261220-r12/raw/VIZ-boundary-blocked.png", "03ea3f5345798c5914271bed73a1584b1d78bd86faf99d17366dd32d12c73951",
  "R12 走查：三层结界与汽泡外被拦红卡。来源：reviewer-20261220-r12，本轮只读复用。"),
 (AUD / "reviewer-20261220-r12/raw/H-WB-walkthrough.png", "1d5fc7ba53cd191dc72585ac05ea454302dcc400271023636b28149796243008",
  "R12 走查：H1–H25 / WB v2.0 工作台全屏。来源：reviewer-20261220-r12，本轮只读复用；R18 已另做真实浏览器 E2E，不依赖此图下结论。"),
]
def b64(p: Path) -> str:
    return "data:image/png;base64," + base64.b64encode(p.read_bytes()).decode()

c = verdict["counts"]
m = verdict["measured"]

def req_rows_html():
    out = []
    for r in reqs:
        ev = "<br>".join(ev_cell(e) for e in r["evidence"])
        gaps = "<br>".join(esc(g) for g in r["gaps"]) if r["gaps"] else "<span class='mut'>—</span>"
        out.append(f"<tr><td>{r['id']}</td><td>{esc(r['goal'])}</td>"
                   f"<td class='{r['verdict']}'><b>{esc(r['label'])}</b></td><td>{ev}</td><td>{gaps}</td></tr>")
    return "".join(out)

def cons_rows_html():
    out = []
    for x in cons:
        out.append(f"<tr><td>{x['id']}</td><td>{esc(x['group'])}</td><td>{esc(x['text'])}</td>"
                   f"<td class='{x['verdict']}'><b>{'通过' if x['verdict']=='pass' else '不通过'}</b></td>"
                   f"<td>{ev_cell(x['evidence'])}</td></tr>")
    return "".join(out)

def hwb_rows_html():
    out = []
    for x in hwb["H"] + hwb["WB"]:
        out.append(f"<tr><td>{x['id']}</td><td>{x['kind']}</td><td>{x['status']}</td>"
                   f"<td>{esc(', '.join(x['backend_tests']))}</td>"
                   f"<td class='{x['verdict']}'><b>{'通过' if x['verdict']=='pass' else '不通过'}</b></td>"
                   f"<td>{ev_cell(x['evidence'])}</td></tr>")
    return "".join(out)

def nc_rows_html():
    out = []
    for n in ncs:
        out.append(f"<tr><td>{n['id']}</td><td>{esc(n['title'])}</td><td>{n['severity']}</td>"
                   f"<td class='{n['verdict']}'><b>{'关闭' if n['closed'] else '未关闭'}</b></td>"
                   f"<td>{esc(n['note'])}</td></tr>")
    return "".join(out)

def stage_rows_html():
    out = []
    for s in stages:
        out.append(f"<tr><td><b>{s['stage']}</b></td>"
                   f"<td class='{s['verdict']}'><b>{'通过' if s['verdict']=='pass' else '不通过'}</b></td>"
                   f"<td>{'<br>'.join(esc(x) for x in s['sub'])}</td>"
                   f"<td>{'<br>'.join(esc(x) for x in s['gaps']) or '<span class=mut>—</span>'}</td></tr>")
    return "".join(out)

shots_html = "".join(
    f"<figure><img src='{b64(p)}' alt='{p.name}'/><figcaption>{esc(cap)}<br>sha256 <code>{sha_}</code></figcaption></figure>"
    for p, sha_, cap in SHOTS)

cmd_rows = "".join([
 f"<tr><td>锁校验</td><td><code>python3 v2/tools/lock.py status</code></td><td>exit 1</td><td>LOCK_MISMATCH 12（lock-status.log）</td></tr>",
 f"<tr><td>产物校验</td><td><code>python3 tools/verify_artifacts.py --all</code></td><td>exit 0</td><td>0 不一致；引擎基线九文件全等</td></tr>",
 f"<tr><td>CI R1–R7</td><td><code>python3 v2/tools/ci_r1_r7.py</code></td><td>exit 0</td><td>R1–R7 全部 true</td></tr>",
 f"<tr><td>行数常数</td><td><code>python3 v2/tools/loc.py</code></td><td>exit 0</td><td>332/639/157/286/104/27 全达标</td></tr>",
 f"<tr><td>分层报告</td><td><code>python3 v2/tools/test_layers_report.py</code></td><td>exit 0</td><td>L1 7/L2 3/L3 6/L4 30/L5 3，unclassified=[]</td></tr>",
 f"<tr><td>先测门禁</td><td><code>python3 v2/tools/test_first_gate.py check</code></td><td>exit 0</td><td>21 对 ok，0 违规</td></tr>",
 f"<tr><td>自举探针</td><td><code>python3 v2/tools/bootstrap_probe.py</code></td><td>exit 0</td><td>l1_regen_equal=true；14/14 加载；engine_participates=false</td></tr>",
 f"<tr><td>全量测试</td><td><code>python3 -m pytest v2/tests -q</code></td><td>exit 0</td><td>{esc(m['pytest_full'])}</td></tr>",
 f"<tr><td>治理测试</td><td><code>python3 -m pytest v2/tests/test_governance.py -q</code></td><td>exit 0</td><td>23 passed</td></tr>",
 f"<tr><td>unittest discover</td><td><code>python3 -X utf8 -m unittest discover -s v2/tests -q</code></td><td>exit 0</td><td>10 tests OK</td></tr>",
 f"<tr><td>T2-8 行为</td><td><code>python3 v2/tools/t28_behavior_compare.py</code></td><td>exit 0</td><td>12/12 等价；discrimination 5/5；spec_oracle_ok=true</td></tr>",
 f"<tr><td>阶段3 活部署</td><td><code>python3 v2/tools/stage3_live_deploy.py</code></td><td>exit 0</td><td>100/100 live_effect_observed；85 event+15 sink；zero_unexpected=[]</td></tr>",
 f"<tr><td>阶段4 独立自举</td><td><code>python3 v2/tools/stage4_independent.py</code></td><td>exit 0</td><td>20 子进程哈希全等；rollback_ok=true；rollback_tree_identical=true</td></tr>",
 f"<tr><td>静态约束 R18</td><td><code>pytest v2/tests/test_constraint_static_r18.py</code> + loader 用例</td><td>exit 0</td><td>5 passed（S5/V6/V7/V11 + loader 偏好生成）</td></tr>",
 f"<tr><td>浏览器 E2E</td><td><code>python3 -X utf8 v2/tools/ui_e2e_browser.py</code></td><td>exit 0</td><td>10 步全 true；probe.ui_r18 进引擎；sink 收帧；4 张 1440×900 PNG</td></tr>",
])

P = verdict["p_items"]

HTML = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>VERDICT-57 R18 严格终审</title><style>
:root{{--bg:#0f1115;--card:#181b22;--line:#2a2f3a;--txt:#e6e9ef;--mut:#9aa3b2;--pass:#2e9e6b;--fail:#d64545;}}
*{{box-sizing:border-box}} body{{margin:0;background:var(--bg);color:var(--txt);font:15px/1.6 -apple-system,Segoe UI,Roboto,Noto Sans CJK,sans-serif}}
.wrap{{max-width:1180px;margin:0 auto;padding:28px}}
h1{{font-size:26px}} h2{{margin-top:38px;border-left:3px solid #4a6cf7;padding-left:10px}}
.card{{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;margin:16px 0}}
.verdict{{font-size:28px;font-weight:800;color:var(--fail);text-align:center;padding:18px;border:2px solid var(--fail);border-radius:12px;background:#241316}}
table{{border-collapse:collapse;width:100%;font-size:13px}} th,td{{border:1px solid var(--line);padding:7px;vertical-align:top}} th{{background:#1f232c}}
td.pass,.pass{{color:var(--pass)}} td.fail,.fail{{color:var(--fail)}}
code{{background:#10131a;padding:1px 5px;border-radius:5px}}
.mut{{color:var(--mut)}} figure{{margin:14px 0}} img{{max-width:100%;border-radius:10px;border:1px solid var(--line)}}
figcaption{{color:var(--mut);font-size:12px;margin-top:6px}}
.sign{{border:1px dashed var(--line);border-radius:12px;padding:18px;margin-top:24px;color:var(--mut)}}
ul{{margin:6px 0}}
</style></head><body><div class="wrap">

<h1>VERDICT-57 · R18 严格终审复核（统一体系统 v2）</h1>
<p class="mut">审阅轮次 R18 · 审阅人 fixed-reviewer-agent（AI，非人类审批人）· 日期 2026-12-20<br>
检出 HEAD <code>{verdict['head']}</code>（父 <code>{verdict['head_parent']}</code>）；整改生产提交 <code>{verdict['production_head']}</code>（祖父 <code>{verdict['head_grandparent']}</code>）。6d2f4a9..2d6de28 仅审核台账/证据/截图与构建脚本，引擎零改动。<br>
口径：严格二元 pass/fail，不继承 R12–R17 宽松结论，关键命令独立复跑，逐条直接证据。</p>

<h2>最终验收结论：不通过 / 不合格</h2>
<div class="verdict">最终验收：不通过 / 不合格</div>

<div class="card">
<b>关键未关闭事实与计数</b>
<ul>
<li>全量测试 <b>{esc(m['pytest_full'])}</b>；治理测试 23 passed；unittest discover 10 OK；T2-8 12/12 等价、变异自检 5/5、独立 oracle 通过。</li>
<li><b>P0-6 结界上锁闭环不通过</b>：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（NC-08）。</li>
<li><b>P2-c 未关闭</b>：托管最新运行仍针对 48e38b1——CI 50443001372 success；v2-seal 50443001375 第 6 步锁校验 failure（12 项锁差量），第 7–12 步 skipped；整改生产提交 6d2f4a9 及检出 HEAD 2d6de28 均未重跑托管。</li>
<li><b>P2-e 未关闭</b>：生成体与库内 legacy 基线行为等价 12/12，已补变异分辨力负向自检 5/5 与独立规范 oracle；仍缺外部第三方独立参照/黄金向量，独立性保留。</li>
<li>R18 新增：真实 Chromium E2E 10 步全 true、engine_errors=[]；新算子 probe.ui_r18 未写 RESOURCE_SCHEMAS；codegen 删除 operators.factory 回落分支；静态约束 S5/V6/V7/V11 通过。</li>
<li>需求 {c['requirements_pass']}/17 通过 / {c['requirements_fail']} 不通过；约束 {c['constraints_pass']}/99 通过 / {c['constraints_fail']} 不通过；H {c['H_pass']}/25 通过 / {c['H_fail']} 不通过；WB {c['WB_pass']}/14 通过 / {c['WB_fail']} 不通过；NC {c['nc_closed']}/13 关闭 / {c['nc_open']} 未关闭。</li>
</ul>
</div>

<h2>1. 复跑命令总表（R18 独立实测）</h2>
<table><tr><th>门禁</th><th>命令</th><th>退出</th><th>实测摘录 / 日志</th></tr>{cmd_rows}</table>

<h2>2. 阶段裁决（二元）</h2>
<table><tr><th>阶段</th><th>裁决</th><th>实测子项</th><th>缺口 / 未执行</th></tr>{stage_rows_html()}</table>

<h2>3. 需求逐条对照矩阵（17 条）</h2>
<table><tr><th>编号</th><th>需求</th><th>裁决</th><th>直接证据 / 日志摘录</th><th>缺口</th></tr>{req_rows_html()}</table>

<h2>4. 规范逐条对照矩阵（通过/不通过+证据+截图/日志摘录）</h2>
<table><tr><th>编号</th><th>分组</th><th>约束原文</th><th>裁决</th><th>直接证据 / 日志摘录（文件路径+sha256）</th></tr>{cons_rows_html()}</table>

<h2>5. H1–H25 / WB1–14 逐条对照矩阵</h2>
<table><tr><th>编号</th><th>类</th><th>映射状态</th><th>映射后端测试</th><th>裁决</th><th>证据 / 缺口</th></tr>{hwb_rows_html()}</table>

<h2>6. 不符合项 NC-01–13</h2>
<table><tr><th>编号</th><th>标题</th><th>严重级</th><th>R18 裁决</th><th>说明</th></tr>{nc_rows_html()}</table>

<h2>7. 未关闭 P 项与复验条件</h2>
<table><tr><th>项</th><th>状态</th><th>事实（实测）</th><th>独立性核验 / 影响 / 复验</th></tr>
{"".join(f"<tr><td><b>{p['id']}</b></td><td class='fail'><b>未关闭</b></td><td>{esc(p['fact'])}</td><td>{esc(p.get('independence',''))}<br>影响：{esc(p['impact'])}<br>复验：{esc(p['reopen'])}</td></tr>" for p in P)}
</table>

<h2>8. 截图（R18 本轮真实 E2E 4 张；R12 只读复用 3 张，标来源 sha/轮次）</h2>
{shots_html}

<h2>9. 边界核对与脏工作树来源</h2>
<div class="card">
<ul>
<li>只读核验：未改生产实现/配置/锁/审批单/历史 VERDICT-42–56/既有封存四件；未执行 seal；未代签/伪造审批；未写凭据。</li>
<li>检出 HEAD `{verdict['head']}` 由 `{verdict['head_parent']}` 提交；整改生产提交 `{verdict['production_head']}`（feat: R18 browser E2E workbench, codegen no legacy fallback, static constraint tests, 574 passed）；其后两个提交为审核文档/证据。</li>
<li><code>git diff 48e38b1 HEAD -- v2/engine/</code> 与 <code>git diff 6d2f4a9 HEAD -- v2/engine/</code> 均为空，引擎零改动。工作树另存在未提交改动（非本 reviewer 编写，未 revert/未 commit，见 raw/dirty-tree.log）：<code>v2/meta/codegen.py</code> 精简为通用壳并委托到未跟踪的 <code>v2/resources/codegen_templates.py</code>；未跟踪 R19 工具 <code>v2/tools/progress_board.py</code> 与测试 <code>v2/tests/test_progress_board_r19.py</code>；探针/报告工具重生成的 <code>v2/evidence/test-layers/*</code>、<code>v2/tests/test-first-manifest.json</code>、<code>v2/tests/test_constraint_static_r18.py</code>、<code>v2/tools/test_layers_report.py</code>、<code>v2/evidence/progress/progress.json</code>。复核者未 revert/commit 他人改动；未提交拆分/R19 产物不计入 R18 已闭环证据。</li>
<li>verify_artifacts 引擎基线九文件 0 不一致；全量 574/0 针对当前已提交工作树复跑。</li>
<li>凭据扫描：托管日志凭据被 GitHub 掩码 <code>***</code>，无明文 token/authorization。</li>
</ul>
</div>

<div class="sign">
<b>终审签署区（未签署）</b><br>
本裁决由 AI reviewer 独立复跑生成，<b>不构成人类审批或验收结论</b>。人类书面审批与终审签署须在治理闭环后由具名责任人完成；当前签署区留空。
</div>
</div></body></html>"""

(R18 / "audit-pack.html").write_text(HTML, encoding="utf-8")
print("html written", len(HTML))
