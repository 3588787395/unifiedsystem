#!/usr/bin/env python3
"""R6 阻断审核：纯配置可延伸门禁 FAIL。用户 2026-12-19 指示：
“完全不合格，你必须知道，后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置。”
R6 撤回 R5 阶段2通过结论，判阶段2暂扣/不合格，阶段3禁止启动。"""
import json, datetime, html
from pathlib import Path
ROOT = Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
OUT = Path(__file__).resolve().parent
R5 = ROOT/'v2/evidence/audit-review-r5-20261219'
now = '2026-12-19T02:10:00+08:00'
probe = json.loads((OUT/'raw/probe.log').read_text(encoding='utf-8'))
r5req = json.loads((R5/'requirements-source.json').read_text(encoding='utf-8'))['requirements']
reqs = []
for r in r5req:
    x = dict(r)
    if x['id'] == 'REQ-02':
        x['status'] = '不合格（阻断）'
        x['opinion'] = 'R5 曾标“已验证”，现撤回：探针证明当前“只写配置→元统一体生成产物代码”不成立。meta.self 只生成 JSON 描述符 .generated.txt（无 def/class，非可执行代码），运行期 ResourceLoader/operators.factory 仍依赖手写 v2/resources/operators.py（1277 行，15 个 RESOURCE_SCHEMAS）。'
    elif x['id'] == 'REQ-03':
        x['status'] = '部分（不合格）'
        x['opinion'] = '六项手写核心行数达标不等于纯配置成立：产物仅为描述符，业务实现未由元统一体生成；后续新增算子仍需手写 operators.py，违反“不写代码只写配置”。'
    elif x['id'] == 'REQ-07':
        x['status'] = '不合格（阻断）'
        x['opinion'] = '当前画布仅只读展示 + 协议可视化/闸门开关两个按钮；显示终端无配置写入/编辑/校验/测试/生成/应用/发布接口（server.respond 只处理 hello/detail/protocol-table；无 do_POST/do_PUT/do_DELETE），无法完成后续纯配置操作。'
    elif x['id'] == 'REQ-13':
        x['status'] = '不合格（阶段2暂扣）'
        x['opinion'] = 'R6 撤回 R5“阶段2通过供人类终审”结论：阶段2 的协议全空间测试虽 485 passed，但未验证“后续仅配置可延伸”这一前置门禁；纯配置探针 5 项阻断，阶段3禁止启动。'
    elif x['id'] == 'REQ-16':
        x['stage'] = '前置阻断（由“后续目标”上调，配置工作台能力为阶段3前置）'
        x['status'] = '不合格（阻断）'
        x['opinion'] = '【层级再纠正】此前把 H1–H25/工作台当作后续可选设计目标不成立。当前用户明确“后就只能配置，不再手写代码”；后续纯配置至少要求配置编辑/校验/测试/生成/发布工作台与可视化派生能力，现界面只读、无写接口，成为阶段3硬阻断。完整 H1–H25 可在阶段3/4分批，但“纯配置最小闭环界面”必须在阶段3前完成。'
    elif x['id'] == 'REQ-01':
        x['opinion'] = '阶段2“活系统”系 12 个业务体全部依赖手写 operators.py 的演示，不能作为可延伸的活系统；阶段3/4未开始且当前被纯配置门禁阻断，最终验收不合格/未达成。'
    x['status'] = x.get('status','')
    reqs.append(x)
reqs.append({'id':'REQ-17','goal':'纯配置可延伸门禁（阶段2→3 硬门禁；用户 2026-12-19 指示）','text':'后续新增业务统一体/算子/池/回测只能通过配置与界面完成，不再手写代码；元统一体必须按配置生成可执行统一体代码并被运行期加载；界面必须能完成配置编辑→校验→测试→生成→应用到画布；纯配置新增一个业务算子可端到端跑通且引擎/核心零改动、重生成哈希一致。','source':'用户 2026-12-19 指示「完全不合格…后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置」+ 任务书 §二.1/§二.2/§三/§四阶段3','acceptance':'探针 pure_config_ready=true：①CLI/UI 可写配置并完成校验/测试/生成/应用；②meta 产物为可执行统一体代码且运行期加载它；③配置新增算子无需改任何源码；④新统一体六件事全过并上真实画布；⑤engine/meta 核心 diff=0','derived':'探针 blockers 5 项清零；H1–H25/工作台最小配置闭环；阶段3 T3-1..T3-15 前置','stage':'STAGE-2→3 过渡门禁','status':'不合格（阻断）','opinion':'探针 5 项阻断全部成立：CLI 无配置写命令；终端无写/生成/测试/发布接口；meta 产物只是 JSON 描述符；新增 sdk.factor.rsi14 直接 KeyError 未注册；12 个业务体全部依赖手写 operators.factory。阶段2结论撤回，阶段3禁止启动。'})

# 需求状态统计
def counts(rows):
    d={}
    for r in rows:
        k=r['status'].split('（')[0]; d[k]=d.get(k,0)+1
    return d

stages = [
 {'id':'STAGE-0','name':'阶段 0 · 纲与结界','status':'不合格（前置未闭环）','color':'bad',
  'text':'原证据（37/17/18/12 tests、loc 达标）只证明结界可拦/可测，不证明“配置能生成可执行统一体”。meta.self 产物仅为 JSON 描述符；运行期依赖手写 operators.py；锁 status exit1/9 差异仍未闭环。纯配置门禁 REQ-17 未通过。'},
 {'id':'STAGE-1','name':'阶段 1 · 纵向打通','status':'仅手写演示，不可延伸','color':'bad',
  'text':'3 体 tick_source/factor_calc/sink.factor 依赖手写 operators.factory 注册表，不是配置驱动的可执行产物；不能证明后续纯配置能造 100 算子/池/回测。C1–C6 测试 18 passed 仅覆盖既有手写实现。'},
 {'id':'STAGE-2','name':'阶段 2 · 协议全空间 + 语义完备','status':'暂扣 / 不合格（R5 结论撤回）','color':'bad',
  'text':'协议全空间 75 passed、全量 485 passed、6体/15语义/10场景/画布 14/14 绿仍是事实，但审的是既有手写实现；未验证“纯配置可延伸”与“配置工作台可操作”。探针 5 项阻断；因此阶段2不满足“可以进入阶段3”的门禁，结论撤回为暂扣/不合格。'},
 {'id':'STAGE-3','name':'阶段 3 · 业务铺开（纯配置）','status':'禁止启动（被 REQ-17 阻断）','color':'bad',
  'text':'阶段3 只能用配置铺 100 算子/容器A–I/池/回测；当前界面只读、无写接口、meta 不生成可执行代码、运行期只认手写 factory，无法执行。'},
 {'id':'STAGE-4','name':'阶段 4 · 自举与收口','status':'未开始（更不可达）','color':'bad',
  'text':'B1–B4 自举依赖元统一体可生成完整可执行 L1；当前只生成描述符，前置阻断未清除。'},
]
ncs = json.loads((R5/'nonconformance.json').read_text(encoding='utf-8'))
# R6 新增阻断与非符合项置顶
nc12 = {'id':'NC-12','level':'P0 阻断（纯配置链断裂）','title':'纯配置可延伸链完全断裂：界面只读、meta 只生成描述符、运行期只认手写代码','severity':'P0 阻断（阶段3禁止启动）','req_ids':'REQ-02 / REQ-03 / REQ-07 / REQ-16 / REQ-17',
 'issue':'探针实测：①CLI 仅有 check/apply/verify/render/run，不能创建/编辑配置（无 write 路径）；②显示终端只有“协议可视化/闸门开关”两个按钮；WebSocket 只发 hello/detail/protocol-table；server.respond 只处理这三类，无 do_POST/do_PUT/do_DELETE，无保存/校验/测试/生成/应用/发布接口；③meta.self 的 render_artifact 只输出 JSON 描述符 .generated.txt（1,032 B，无 def/class，非可执行代码）；④运行期 ResourceLoader 只从手写 operators.RESOURCE_SCHEMAS/factory 取实现（15 个、1,277 行），12 个业务体全部依赖该手写注册表；⑤在内存配置中新增 sdk.factor.rsi14 直接 KeyError“未注册的业务资源”。因此后续“只配置不写代码”无法进行。',
 'opinion_and_plan':'【意见】这不是“后续优化项”，而是阶段2→3 的硬门禁失败：当前阶段2通过结论撤回，阶段3禁止启动；在纯配置链打通前禁止以任何形式手写新业务代码来铺阶段3。\n【完善方案（须批准，不得擅自手写绕过）】按任务书 §五.2 提交核心/设计变更申请，获批后按阶段0标准修复并重新封存结界：①元统一体生成器：配置→生成可执行统一体代码（GENERATED 头+哈希+真实函数体），而不是 JSON 描述符；②运行期：加载生成产物/受控资源，禁止依赖手写 operators.factory；③配置工作台：界面提供创建/编辑统一体与流契约→实时阵法/色身校验→测试→生成（哈希/diff）→应用到画布；④配置写入口唯一化：UI/CLI/AI/API 同配置同哈希，写配置走事务与审批；⑤验收探针（必须全绿）：pure_config_ready=true，纯配置新增一个算子（如 sdk.factor.rsi14）无需改任何源码即可通过结界、生成可执行代码、六件事全过并出现在真实画布，core diff=0；随后才允许阶段3 T3-1。\n【当前动作】生产代码/配置/锁未改；等待人类批准核心修复方案或给出指示。',
 'owner':'lead + 人类审批','review_status':'待固定 reviewer 复核（VERDICT-50）','plans':['PLAN-PURE-CONFIG-GATE']}
nc13 = {'id':'NC-13','level':'P0 审核失职（R5 错判）','title':'R5 复核未验证“纯配置可延伸/界面可配置”，错误给出阶段2通过结论','severity':'P0 审核流程','req_ids':'REQ-13 / REQ-17',
 'issue':'R5 只核对了既有配置的快照、哈希、测试与只读画布，未验证新增业务统一体能否仅靠配置与界面完成；把 H1–H25/工作台当作后续设计目标而非阶段3前置；因此对“当前界面和功能无法完成后面纯配置”这一核心失败模式失明，给出“阶段2复核通过供人类终审”的错误结论。',
 'opinion_and_plan':'【意见】R5 阶段2通过结论撤回；审核规范追加“纯配置可延伸门禁”为阶段2→3 必经硬门禁：每轮必须运行只读探针（新算子/新流/新界面配置）并确认 UI 可写、生成产物可执行、运行期不依赖新增手写源码。\n【完善方案】R6 已重判：需求源新增 REQ-17；REQ-02/03/07/13/16 状态下调为不合格/阻断；阶段0–4全部标红/阻断（阶段4未开始）；新增 NC-12/NC-13；spec §13 固化门禁与探针。验收：固定 reviewer VERDICT-50 确认 R5 撤回与 R6 阻断判定；后续修复后重新探针全绿才可恢复阶段2/3评审。',
 'owner':'lead + reviewer','review_status':'待固定 reviewer 复核（VERDICT-50）','plans':['PLAN-AUDIT-PURE-CONFIG']}
ncs = [nc12, nc13] + ncs
for x in ncs:
    if x['id']=='NC-11': x['review_status']='已被 R6 超期重判：R5 层级纠正成立，但阶段2通过结论因纯配置阻断撤回（见 NC-12/13）'
    if x['id']=='NC-01': x['review_status']='R6 重定位：完整 H1–H25 仍可分批，但配置编辑/校验/测试/生成/应用最小闭环界面已上调为阶段3前置（NC-12）'
    if x['id']=='NC-02': x['review_status']='R6 重定位：自由工作台完整验收可分批，但纯配置可用的工作台能力已上调为阶段3前置（NC-12）'

docs = {'probe': probe, 'requirements': reqs, 'stages': stages, 'ncs': ncs,
        'summary': {'req_total':len(reqs),'req_counts':counts(reqs),'pure_config_ready':probe['pure_config_ready'],'blockers':probe['blockers'],'nc_total':len(ncs)}}
for name,obj in [('requirements-source-r6.json',{'note':'R6 重判：新增 REQ-17 纯配置门禁；REQ-02/03/07/13/16 下调为不合格/阻断','requirements':reqs,'summary':{'total':len(reqs),'by_status':counts(reqs)}}),
                 ('stage-gates-r6.json',{'note':'R6 撤回 R5 阶段2通过结论：阶段2暂扣/不合格，阶段3禁止启动','stages':stages}),
                 ('nonconformance-r6.json',{'note':'R6 新增 NC-12 纯配置阻断（P0）、NC-13 R5 审核失职（P0阻断）；原11项保留并更新复核状态','nonconformance':ncs}),
                 ('probe-result.json',probe)]:
    (OUT/name).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf-8')

CSS = '''
body{margin:0;background:#0d0f14;color:#e8ecf3;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.6}.wrap{max-width:1300px;margin:0 auto;padding:20px 22px 60px}
h1{font-size:25px;margin:0 0 8px}h2{font-size:18px;margin:18px 0 10px}h3{font-size:15px;color:#ffb4b4;margin:14px 0 6px}
.hero{background:linear-gradient(135deg,#3b0d16,#151018);border:2px solid #b5324b;border-radius:14px;padding:18px 22px;margin-bottom:14px}
.hero .big{font-size:22px;font-weight:800;color:#ff8da3;margin:4px 0 8px}.sub{color:#a7b1c2;font-size:13px}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:12px 0}.card{background:#151925;border:1px solid #2a3245;border-radius:12px;padding:12px}.card .k{font-size:12px;color:#8f9bb0}.card .v{font-size:25px;font-weight:800;margin-top:3px}.red{color:#ff667d}.amb{color:#ffc857}.grn{color:#5fe2a0}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:12px 0}.tab{padding:8px 14px;border-radius:9px;border:1px solid #2d364b;background:#171c2a;cursor:pointer;font-size:13px;color:#c9d3e3}.tab.on{background:#4a1622;border-color:#ff667d;color:#fff;font-weight:700}
section{display:none;background:#121622;border:1px solid #293247;border-radius:12px;padding:16px}section.on{display:block}
.block{background:#2a1118;border:1px solid #8f2c42;border-radius:10px;padding:11px 14px;margin:8px 0}.block b{color:#ff9cb0}
table{width:100%;border-collapse:collapse;font-size:13px}th,td{padding:8px;border-bottom:1px solid #222b3e;text-align:left;vertical-align:top}th{color:#9aa7bd;background:#121622;position:sticky;top:0}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:700;white-space:nowrap}.b-bad{background:#3d121c;color:#ff8096;border:1px solid #8d2f44}.b-ok{background:#103526;color:#6ee7ad;border:1px solid #236e4d}.b-mid{background:#3a3114;color:#ffd166;border:1px solid #816a23}
pre{background:#0a0e16;border:1px solid #26314a;border-radius:10px;padding:12px;overflow:auto;font-size:12px;color:#c6d4ea;max-height:460px}
ul{margin:6px 0 6px 18px}li{margin:4px 0;font-size:13px} code{background:#1c2435;padding:1px 5px;border-radius:4px;font-size:12px}
.stage{border:1px solid #7a273b;background:#1d1117;border-radius:11px;padding:12px 14px;margin:9px 0}.stage .t{font-weight:800;font-size:15px;margin-bottom:4px}.stage p{margin:4px 0;font-size:13px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:900px){.grid{grid-template-columns:1fr 1fr}.two{grid-template-columns:1fr}}
.note{color:#9aa7bd;font-size:12px}.sig{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-top:14px}
'''
def badge(s):
    c='b-bad' if ('不合格' in s or '阻断' in s or '禁止' in s or '暂扣' in s or '不合格' in s) else ('b-ok' if '已验证' in s else 'b-mid')
    return f'<span class="badge {c}">{html.escape(s)}</span>'
req_rows=''.join(f"<tr><td><b>{r['id']}</b></td><td>{html.escape(r['goal'])}</td><td>{html.escape(r['source'])}</td><td>{html.escape(r['stage'])}</td><td>{badge(r['status'])}</td><td>{html.escape(r['opinion'])}</td></tr>" for r in sorted(reqs,key=lambda x:int(x['id'].split('-')[1])))
stage_html=''.join(f"<div class='stage'><div class='t'>{html.escape(s['name'])} &nbsp; {badge(s['status'])}</div><p>{html.escape(s['text'])}</p></div>" for s in stages)
nc_rows=''.join(f"<tr><td><b>{x['id']}</b></td><td>{html.escape(x['level'])}</td><td>{html.escape(x['title'])}</td><td>{html.escape(x['severity'])}</td><td>{html.escape(x.get('review_status',''))}</td></tr>" for x in ncs)
nc_detail=''.join(f"<details {'open' if x['id'] in ('NC-12','NC-13') else ''}><summary><b>{x['id']}</b> · {html.escape(x['title'])}</summary><div style='padding:8px 4px;font-size:13px'><p><b>问题：</b>{html.escape(x['issue'])}</p><p style='white-space:pre-wrap'><b>意见与方案：</b>{html.escape(x['opinion_and_plan'])}</p></div></details>" for x in ncs)
blockers=''.join(f"<div class='block'><b>阻断 {i+1}</b> · {html.escape(b)}</div>" for i,b in enumerate(probe['blockers']))
html_doc=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>统一体系统 · R6 阻断审核（纯配置不合格）</title><style>{CSS}</style></head><body><div class="wrap">
<div class="hero"><h1>统一体系统 · R6 阻断审核包 <span class="badge b-bad">R5 阶段2通过结论撤回</span></h1>
<div class="big">结论：完全不合格 — 纯配置可延伸门禁 FAIL；阶段2 暂扣；阶段3 禁止启动</div>
<div class="sub">触发（2026-12-19 用户指示）：“完全不合格，你必须知道，后就只能配置，不再手写代码。现在的界面和功能根本无法完成后面的纯配置。”<br>
本包为只读审计与整改方案；未修改生产代码/配置/锁/审批/历史裁决，未手写任何新业务/界面代码。</div></div>
<div class="grid">
<div class="card"><div class="k">纯配置就绪（探针）</div><div class="v red">FAIL</div><div class="note">pure_config_ready=false</div></div>
<div class="card"><div class="k">阻断项</div><div class="v red">{len(probe['blockers'])}</div><div class="note">CLI/UI/生成器/运行期/资源注册</div></div>
<div class="card"><div class="k">需求源·不合格/阻断</div><div class="v red">{counts(reqs).get('不合格',0)}<span style="font-size:13px"> / {len(reqs)}</span></div><div class="note">另有 REQ-03 部分（不合格）；合计 6 条受影响</div></div>
<div class="card"><div class="k">阶段门禁</div><div class="v red">0–3 阻断</div><div class="note">阶段2暂扣，阶段3禁止启动</div></div></div>
<div class="tabs"><div class="tab on" data-id="t1" onclick="sw('t1',this)">① 不合格判定与探针证据</div><div class="tab" data-id="t2" onclick="sw('t2',this)">② 需求源重判（{len(reqs)}条）</div><div class="tab" data-id="t3" onclick="sw('t3',this)">③ 阶段门禁全部阻断</div><div class="tab" data-id="t4" onclick="sw('t4',this)">④ 缺口与整改方案（{len(ncs)}项）</div></div>
<section id="t1" class="on"><h2>为什么 R5 完全不合格：5 项纯配置阻断（只读探针实测）</h2>
{blockers}
<h3>探针关键输出</h3><pre>{html.escape(json.dumps({k:probe[k] for k in ['cli_commands','cli_can_write_config','ui_toolbar_buttons','ui_ws_send_types','server_respond_types','server_has_post_put_delete','ui_has_generate_endpoint','artifact_sample','resource_schemas','operators_py_lines','probe_new_config_only_operator','all_business_bodies_depend_on_handwritten_registry','blockers','pure_config_ready']},ensure_ascii=False,indent=2))}</pre>
<h3>结论</h3><ul>
<li><b>当前界面只读：</b>只有“协议可视化 / 闸门开关”两个按钮；WebSocket 只发 hello/detail/protocol-table；终端无 POST/PUT/DELETE、无配置保存/校验/测试/生成/应用/发布接口。</li>
<li><b>当前功能不可纯配置延伸：</b>CLI 只有 check/apply/verify/render/run，不能创建/编辑配置；meta.self 产物只是 JSON 描述符（<code>tick_source.generated.txt</code> 1,032 B，无 def/class，不是可执行代码）；运行期业务实现全部来自手写 <code>v2/resources/operators.py</code>（1,277 行、15 个手写注册项）。</li>
<li><b>探针复现：</b>仅在内存中新增配置 <code>sdk.factor.rsi14</code> 即 <code>KeyError: '未注册的业务资源: sdk.factor.rsi14'</code>——后续 100 算子/池/回测纯配置必须改 Python，直接违反“后就只能配置，不再手写代码”。</li>
<li><b>R6 处置：</b>撤回 R5“阶段2实现/规范侧复核通过供人类终审”；阶段2 暂扣/不合格；阶段3 禁止启动；不擅自动生产代码——按任务书 §五.2，核心修复须提交变更申请并经人类书面批准。</li></ul></section>
<section id="t2"><h2>需求源重判：纯配置成为核心门禁</h2><p class="note">原 16 条需求源保留，新增 REQ-17“纯配置可延伸门禁”；REQ-02/03/07/13/16 下调为不合格/阻断；REQ-16 的最小配置工作台能力由“后续目标”上调为阶段3前置。全部 17 条为需求源（任务书+用户指示+设计文档目标）。</p><table><thead><tr><th>ID</th><th>需求目标</th><th>出处</th><th>阶段</th><th>状态</th><th>R6 审核意见</th></tr></thead><tbody>{req_rows}</tbody></table></section>
<section id="t3"><h2>阶段门禁重判：全部阻断</h2>{stage_html}<h3>整改顺序（批准后）</h3><ul><li>阶段0/核心修复申请（diff+理由+影响面）→ 人类书面批准 → 按阶段0标准修复元统一体生成可执行代码、运行期加载生成产物、配置写入口唯一化 → 重新验证结界与故意违规全拦。</li><li>配置工作台最小闭环（编辑/校验/测试/生成/应用，界面生成由色身/ui派生，禁止手写第二数据通道）。</li><li>跑 <code>probe_pure_config.py</code> 必须 <code>pure_config_ready=true</code>；再以纯配置新增一个业务算子端到端六件事全过、上真实画布、核心 diff=0。</li><li>纯配置门禁通过后才恢复阶段2终审并允许阶段3 T3-1。</li></ul></section>
<section id="t4"><h2>缺口与方案：P0 阻断置顶</h2><table><thead><tr><th>ID</th><th>层级</th><th>缺口/事项</th><th>严重度</th><th>复核状态</th></tr></thead><tbody>{nc_rows}</tbody></table><h3>NC-12 / NC-13 详情</h3>{nc_detail}</section>
<div class="sig"><div class="card"><div class="k">Lead 自审</div><div class="note">R5 结论撤回；R6 探针与阻断判定待 fixed reviewer 复核。</div></div><div class="card"><div class="k">固定 reviewer</div><div class="note">待 VERDICT-50：确认纯配置阻断、R5 撤回与阶段3禁令。</div></div><div class="card"><div class="k">人类审批</div><div class="note">待书面批准核心修复变更申请/给出下一步指示；批准前生产代码不动。</div></div></div>
<p class="note">本包不修改 r5 原始文件、不改历史裁决、不改锁/审批、不执行 seal；R5 仅历史留存并被本 R6 阻断结论覆盖。</p></div>
<script>function sw(id,el){{document.querySelectorAll('section').forEach(s=>s.classList.toggle('on',s.id===id));document.querySelectorAll('.tab').forEach(t=>t.classList.toggle('on',t===el));}}</script></body></html>'''
(OUT/'AUDIT-REVIEW-R6.html').write_text(html_doc,encoding='utf-8')
print('built R6', (OUT/'AUDIT-REVIEW-R6.html').stat().st_size, 'req',len(reqs),'nc',len(ncs))
