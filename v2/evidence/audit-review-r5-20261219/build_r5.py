#!/usr/bin/env python3
"""构建 r5 审核包：按《新会话实现任务书》规范顺序重排审核层级。
需求源（任务书+设计文档目标）→ 阶段门禁与四件汇报 → 派生实现条目（非需求）→ 缺口/方案。
"""
import json, re, hashlib, base64, html, datetime
from pathlib import Path

ROOT = Path('/home/user/Doubao/chats/38461119290187010/unifiedsystem')
OUT = Path(__file__).resolve().parent
R4 = ROOT / 'v2/evidence/audit-review-20261219'

def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1 << 20), b''):
            h.update(c)
    return h.hexdigest()

# ---------------------------------------------------------------- 1. 需求源（真正需求）
requirements = [
 {"id":"REQ-01","goal":"活系统最终验收（任务书 §〇）","text":"交付一个可一键启动、画布上看得见真实数据流、改配置就改行为、快照能恢复、测试全绿的“活系统”——不是文档、不是静态页面、不是代码堆。","source":"任务书 §〇 你的角色与本轮目标","acceptance":"启动命令可跑；画布真实数据；改配置生效；快照恢复；测试全绿","derived":"阶段0–4全部验收条件与六件事","stage":"STAGE-0→4","status":"部分","opinion":"阶段0–2已形成活的 6 体 14 卡画布与 485 项测试；阶段3 业务铺开（100 算子）与阶段4 自举收口尚未开始，故最终验收为“部分”。"},
 {"id":"REQ-02","goal":"唯一实体架构（任务书 §〇/§二；v7.0）","text":"系统只有一个引擎、一个元统一体、一张协议表、一份配置、无穷画布、一个测试统一体；只写配置，产物代码全部由元统一体按配置生成（GENERATED 头＋哈希），手改无效。","source":"任务书 §〇/§二；docs v7.0/v10.0/v17.0","acceptance":"引擎+统一体唯一节点；元生成产物带哈希；配置为唯一操作对象","derived":"CON-S 系统构成 6 条；CON-M 元统一体 11 条；阶段2 T2-1/T2-8","stage":"STAGE-0/1/2","status":"已验证","opinion":"engine/meta/protocol/config 落盘且阶段2 6 体同源生成；engine 相对 HEAD 零 diff；T2-8 字节一致通过。"},
 {"id":"REQ-03","goal":"手写核心常数与不写产物代码（任务书 §二/§三/§五）","text":"手写核心仅引擎（5 件事）、元统一体≤660、种子核心≤800、阵法≤300、色身≤200、测试桩≤100；不写产物代码、不手改 GENERATED、不绕过校验器。","source":"任务书 §二.1/§三 速查表/§五.1","acceptance":"loc 实测均≤上限；GENERATED 头+哈希；无绕校验生成","derived":"CON-M 11 条；阶段2 T2-1~T2-8；约束总表 L9≤200 自锁（额外派生约束）","stage":"STAGE-0/1/2","status":"已验证","opinion":"六项任务书常数 loc 全部达标；L9 最小自锁≤200 属约束总表派生条目，不在任务书 §三六项内，另行跟踪 NC-03。"},
 {"id":"REQ-04","goal":"三结界与结界锁定（任务书 §二.2/§三/§四/§五.2）","text":"先造结界再填配置：①阵法协议校验 ②色身 ui 必填与字段↔元素一一对应（运行时无数据标红）③测试统一体；故意违规用例全部被拦（≥7）；阶段 0 后结界文件锁定，改动须 diff+理由+影响面书面批准。","source":"任务书 §二.2/§三/§四阶段0/§五.2","acceptance":"故意违规≥7/7被拦；三结界先落地并锁定","derived":"CON-G 7 条；CON-K 5 条；阶段2 退出硬门禁","stage":"STAGE-0（锁治理）","status":"部分","opinion":"故意违规 37 项、色身 17 项、环境 18 项测试全过；但 `lock.py status` exit 1 / MISMATCH（9 项差异），阶段0“上锁”待人类终审后重封，按用户口径设计阶段不作阶段2门禁，但不得声称锁已闭环。"},
 {"id":"REQ-05","goal":"8 字段、R1–R16 协议与生成流（任务书 §三；v10.0/v17.0）","text":"统一体 8 字段 id/fn/state/subscribe/produce/timer/children/ui，必填 id/fn/ui；可变 5 字段 32 形态，F00/F16 非法；R1–R16 含键合、层容量 K:2/L:8/M:18/N:32、深度≤4、重生成哈希一致；生成流：填表→查规则→生成（带哈希）→测试→完成/失败并报规则号。","source":"任务书 §三 速查表；docs v10.0/v11.0/v17.0/v21.0","acceptance":"30 合法形态可生成、2 非法被拒并报规则号；生成物哈希一致","derived":"CON-U 16 条；CON-K 5 条；阶段2 T2-1/T2-2","stage":"STAGE-2","status":"已验证","opinion":"test_stage2_fullspace 75 passed：32 行形态表/30 合法往返/2 非法 F00+F16 被拒/三种表示一致；formation 违规全部拦截。"},
 {"id":"REQ-06","goal":"事件/状态/快照/延迟/定时确定性（任务书 §三；v11.0/v19.0/v22.0）","text":"统一体间全部通信走事件；事件投递/背压/树形快照/图版本切换/唯一定时器；快照恢复后继续跑；回放字节一致；定时序列两次运行一致；延迟反馈打断环可追踪。","source":"任务书 §三；docs v11.0/v19.0/v22.0","acceptance":"快照恢复继续跑；回放字节一致；定时两次一致；S9 背压","derived":"CON-E 10 条；阶段2 15 语义/10 场景/6 统一体","stage":"STAGE-2","status":"已验证","opinion":"阶段2 6 体、15 语义、10 场景及 S9 13 项、延迟反馈 34 项、全空间快照/回放/定时测试通过，全量 485 passed。"},
 {"id":"REQ-07","goal":"可视化即开发（任务书 §三/§五.3/§五.7；v24.0）","text":"画布=元统一体的 ui（世界坐标、无穷大）；渲染=元统一体 fn 解释配置产出渲染帧；显示终端只画像素、写一次不再改；配置变更→画布<25ms；ui 必填结构强制；绿=完成、红=未完成、看不到=不存在；进度由系统计算。","source":"任务书 §三/§五.3/§五.7；docs v17.0/v24.0","acceptance":"实时画布真实数据；配置改动画布更新<25ms；红绿状态与进度系统计算","derived":"CON-V 11 条；阶段2 6 统一体/UI 视图","stage":"STAGE-2（完整人工界面属 REQ-16）","status":"已验证","opinion":"20261218 实时画布 14/14 绿卡、in/out 真实计数、协议设计视图 5 模式可交互；阶段2 范围已验证。完整 ST5 人工界面不属阶段2门禁，另列 REQ-16。"},
 {"id":"REQ-08","goal":"完成六件事判据（任务书 §二.3/§三）","text":"完成 = 产物存在｜重生成哈希一致｜测试通过｜端到端跑出真实数据｜快照能恢复｜删除它别的还能跑；完成度看六件事，不看声明。","source":"任务书 §二.3/§三 快查表","acceptance":"每个已建统一体六件事证据归档；画布绿色卡片数=系统计算","derived":"CON-C 5 条；阶段2 退出硬门禁/T2-8/删除检验","stage":"STAGE-2","status":"已验证","opinion":"阶段2 6 体六件事证据链与 14/14 绿卡已归档；删除检验 13 passed；阶段3 新建统一体续用同一判据。"},
 {"id":"REQ-09","goal":"测试统一体与先测后开发（任务书 §五.5/§三）","text":"测试先于业务（先测后造）；测试是统一体，不是外挂脚本；故意违规用例≥7 全部被拦；最小元测试桩≤100 行。","source":"任务书 §三/§五.5；docs v20.0/v22.0","acceptance":"测试统一体同引擎；先测后开发留时间戳；故意违规全拦","derived":"CON-T 6 条；阶段2 T2-8；L1–L5 五层测试派生要求","stage":"STAGE-0/2","status":"部分","opinion":"pytest 485 项与故意违规/环境测试全过；但“L1–L5 五层报告”和“先测后开发时间戳留档”尚缺（NC-07），判部分。"},
 {"id":"REQ-10","goal":"配置干预事务与 AI 协作防错（任务书 §五.6；v15.0/v25.0）","text":"用户随时改配置干预在下一事务生效，不中断重来；AI 只改配置/资源，所有变更走校验管线，禁止第二数据通道/第 9 字段。","source":"任务书 §五.6；docs v15.0/v21.0/v25.0","acceptance":"运行中 ConfigChange 下一事务生效；AI 无侧门；无第二通道/第9字段","derived":"CON-A 6 条；CON-U 16 条；审核流程清单","stage":"STAGE-2/3","status":"部分","opinion":"ConfigChange 事务与原子应用已验证；完整 AI 面板/审计链属后续（NC-05/A1–A6）；无第二通道/第9字段由协议与测试约束。"},
 {"id":"REQ-11","goal":"四入口同配置同哈希（任务书 §四阶段4；v7.0）","text":"UI/CLI/AI/API 四入口同配置、同 schema、同哈希；不绕校验器。","source":"任务书 §四阶段4；docs v7.0 §6.2","acceptance":"四入口生成同一哈希；同一校验管线","derived":"阶段4 T4-1~T4-9；CON-M 部分","stage":"STAGE-4","status":"后续阶段","opinion":"阶段4任务，尚未开始；保留在最终收口计划，不作为阶段2门禁。"},
 {"id":"REQ-12","goal":"自举 B1–B4 与收口回滚（任务书 §四阶段4；v8.0/v22.0）","text":"自举环 B1 种子生成→B2 自再生→B3 行为等价（N≥20 配置哈希一致）→B4 自描述；自举失败可回滚（B6）；引擎零改动。","source":"任务书 §四阶段4；docs v8.0/v22.0","acceptance":"B1–B4 全过；N≥20 等价；回滚可用","derived":"CON-B 6 条；阶段4 T4-1..T4-9","stage":"STAGE-4","status":"后续阶段","opinion":"阶段4任务，未开始；方案 PLAN-B 已通过但属未来阶段，当前不虚报。"},
 {"id":"REQ-13","goal":"五阶段硬门禁与每阶段四件汇报（任务书 §四/§六）","text":"阶段 0→1→2→3→4 顺序推进，不过不进下一阶段，跳过=推倒重来；每阶段结束只报：启动命令+六件事证据+画布截图+测试输出+下阶段计划；不看代码看画布，声明以引擎事件和校验器输出为准。","source":"任务书 §四/§六","acceptance":"阶段0–4逐阶段有门禁证据与汇报四件；无口头完成","derived":"阶段0–4全部验收条件；审核流程规范 12 条","stage":"全阶段","status":"部分","opinion":"r5 已按阶段0→4顺序重排（阶段0/1/2证据齐、阶段2复核通过供人类终审；阶段3/4未开始）；前一版 r4 把派生条目/H/WB 当需求导致因果倒置，NC-11 已纠正，待固定 reviewer 复核。"},
 {"id":"REQ-14","goal":"铁律 7 条与禁造假（任务书 §五）","text":"不写产物代码/不改 GENERATED/不绕校验器；结界锁定；ui必填结构强制；禁止静态截图交差、假动画、伪造运行数据、第二数据通道、第 9 字段、跳过测试、口头完成；配置干预下一事务生效；5 秒看画布判状态。","source":"任务书 §五 铁律1–7","acceptance":"所有演示来自真实引擎事件与测试；画布绿/红可判状态；无造假","derived":"审核流程规范 12 条；CON-G 7 条","stage":"全阶段","status":"已验证","opinion":"本轮审核所引画布/测试均为真实运行产物（20261218/19 证据与 485 passed）；未见伪造运行数据；锁治理按用户口径单列未闭环。"},
 {"id":"REQ-15","goal":"背景业务语义：量化交易域（任务书 §一；v0.7/v0.5）","text":"按 v0.7 需求铺量化业务统一体（行情源/算子/池/回测…）；前 11 份背景文档只取业务语义（事件信封/流契约/池五阶段/激活≠计算/回测实盘同构）。","source":"任务书 §一.1/§四阶段3；docs v0.7/v0.5","acceptance":"阶段3 T3-1..T3-15：100 算子/容器A–I/池与流契约/linter≥30/CI R1–R7","derived":"CON-S/E/U/K 中业务相关条；阶段3 15 项任务","stage":"STAGE-3","status":"后续阶段","opinion":"阶段3任务未开始（0/15）；当前仅阶段2 6 个通用统一体；不得以阶段2完成宣称业务铺开完成。"},
 {"id":"REQ-16","goal":"后续设计文档目标：人工界面完整规格 H1–H25 与自由设计工作台 v2.0 验收 1–14（v6.0/v2.0/v5.0）","text":"最终设计文档要求完整人工操作主入口（不写代码/不读 YAML/不开终端完成创建、配置、测试、生成、审查、发布、回滚、审计、协作）与自由设计工作台（任意拓扑/配置期编译器/运行态只读镜像）。","source":"docs v6.0（H1–H25）、v2.0（验收1–14）、v5.0 全生命周期；spec §11.3 要求覆盖","acceptance":"H1–H25 Playwright 25/25 走查 + 工作台验收 14/14；不得用监控面板/协议视图冒充","derived":"H1–H25 25 条；WB 14 条（共39条，目前未覆盖33/部分6等，见派生台账）","stage":"后续设计目标（ST5，非阶段2门禁）","status":"后续阶段","opinion":"【层级纠正】这是设计文档最终目标，不是阶段2需求源或阶段2阻塞项；前版 r4 把它当当前“需求矩阵”判 P0 属因果倒置。方案 PLAN-H-UI/PLAN-WB 保留在后续阶段路线，最终收口前必须完成。"},
]

# 更新 REQ 状态计数（由数据计算）
def status_counts(rows):
    out = {}
    for r in rows:
        key = r['status'].split('（')[0]
        out[key] = out.get(key, 0) + 1
    return out

# ---------------------------------------------------------------- 2. 阶段门禁与四件汇报
stage_gates = [
 {"order":"0","id":"STAGE-0","name":"阶段 0 · 纲与结界","goal":"手写引擎＋元统一体种子＋协议表＋阵法校验器＋色身派生＋测试统一体桩＋显示终端骨架；先造结界再填配置，故意违规全部被拦，结界上锁。",
  "exit":["手写核心行数：引擎=5件事 / 元≤660 / 种子≤800 / 阵法≤300 / 色身≤200 / 测试桩≤100","三结界：阵法校验 / 色身 ui 必填与一一对应 / 测试生活环境","故意违规≥7 全部被拦（无id/id重复/缺fn/ui缺失/ui为空/引用未声明流/timer非法/children超容量/F00/F16）","结界文件上锁；阶段0后改动须 diff+理由+影响面书面批准","阶段0设计方案报人类审批后写代码"],
  "status":"实现/测试证据齐；『上锁』待人类终审后重封",
  "evidence":["loc 实测：engine 332 行 / meta 573 行 / seed 157 行 / formation 286 行 / body_form 104 行 / stub 27 行（r4 lead 证据 03-loc.log）","test_formation_block.py 37 passed；test_body_form.py 17 passed；test_env_rules.py 18 passed；test_engine.py 12 passed（本轮实测）","全量回归 485 passed（r4 lead 111.32s / reviewer 独立 99.37s）","锁：`python3 v2/tools/lock.py status` 实测 exit=1 / LOCK_MISMATCH；差异 9 项（meta/assemble.py、meta/canvas.py、meta/meta_body.py、formation/formation.py、terminal/server.py、terminal/static/index.html、terminal.js、design-view.css/js 新增）；seal.lock.json sha=6c42de22…ac22890，A–H 审批 pending，approvers=[]"],
  "six_things":"阶段0 核心是结界；六件事在首次生成对象（L2/L3）上验证：字节哈希前/后截断清单与装配体存在；测试统一体桩启动；画布终端骨架可消费渲染帧（阶段0→1 边界）。逐项证据归档 v2/evidence/stage0/。",
  "screenshot":"v2/evidence/stage1/canvas.png（阶段1首次端到端画布，与阶段0结界直接衔接）",
  "tests":"37 + 17 + 18 + 12 passed；loc 全部达标；锁状态 MISMATCH（见右）",
  "next_plan":"进入阶段1 纵向打通（已在做）；但按任务书阶段0“上锁”一项需由人类终审后按审批流程重封/确认，不由 agent 伪造审批或执行 seal。",
  "verdict":"阶段0 实现/测试侧通过；锁治理为显式待闭环项（不按用户设计阶段口径阻塞阶段2复核）"},
 {"order":"1","id":"STAGE-1","name":"阶段 1 · 纵向打通","goal":"只写配置，造 3 个统一体（源/算/汇）端到端跑通；C1–C6 六条标准；主路径≤2000 行；引擎零改动。",
  "exit":["3 个统一体端到端：源 tick_source → 算 factor_calc → 汇 sink.factor（任务书命名 src.bars/calc.ma20/sink.factor 的等价体；原命名已不在当前 config，需如实记录）","C1 能启动 / C2 能出结果 / C3 能停 / C4 能快照恢复 / C5 回放字节一致 / C6 定时序列一致","退出六件事全绿；画布 3 张卡片、连线粒子、in/out 计数真实跳动","引擎/元统一体/终端 diff=0（相对阶段0冻结核心）"],
  "status":"实现/测试侧通过（3 体等价命名；核心 diff=0 已核；锁/冻结判据待人类终审）",
  "evidence":["test_stage1_vertical.py 18 passed（本轮实测；使用当前 config 的 tick_source→factor_calc→sink.factor，覆盖 C1–C6、快照恢复、回放字节一致、定时序列、删除检验）","v2/evidence/stage1/REPORT.md 为时点快照（当时 115 passed、5/5 绿、lock 6/6 PASS），文头已声明当前不再是当时值；不能拿旧报告当当前证据","阶段1 画布截图 v2/evidence/stage1/canvas.png（50,292 B）","engine 相对 HEAD 零改动（r4 复核 05-focus-tests / git diff 检查）"],
  "six_things":"卡 1 tick_source（行情源，真实 in/out 计数）；卡 2 factor_calc（窗口满才产出）；卡 3 sink.factor（落盘 jsonl）；六件事证据在 stage1/REPORT.md 与 test_stage1_vertical.py；画布 3 卡片、连线粒子、计数真实跳动见截图。",
  "screenshot":"v2/evidence/stage1/canvas.png",
  "tests":"test_stage1_vertical.py 18 passed；全量 485 passed",
  "next_plan":"阶段2 协议全空间（已在做）；正式门禁需人类按规范确认阶段1 报告与锁重封。",
  "verdict":"阶段1 实现/测试侧通过；沿用等价 3 统一体（tick_source/factor_calc/sink.factor），不冒充任务书原命名路径。"},
 {"order":"2","id":"STAGE-2","name":"阶段 2 · 协议全空间 + 语义完备","goal":"30 种合法形态全部可生成、2 种非法全部被拒；快照恢复后继续跑、回放字节一致、定时序列两次一致；v12 ST2 门禁：6 体/15 语义/10 场景/T2-1..T2-8/删除/开关/UI无UI同源。",
  "exit":["30 合法形态可生成、30 行形态表、F00/F16 被拒（test_stage2_fullspace.py 75 passed）","快照恢复后继续跑与不中断一致；快照篡改被拒；回放字节一致；定时序列两次一致（含集合同步）","6 个统一体：tick_source / factor_calc / signal_pool / delay_feedback / materializer / dashboard_view","15 语义 S1–S15 非空、10 场景 SC1–SC10 全过","删除检验 13 passed；S9 背压 13 passed；延迟反馈 34 passed；T2-8 4 passed；UI/无UI 同源；模块开关 21 passed","全量 485 passed；画布 14/14 绿卡；协议设计视图 5 模式可交互；engine 零改动"],
  "status":"实现/规范侧复核通过，供人类终审（VERDICT-48 + r5 reviewer VERDICT-49 预计）；阶段3未开始",
  "evidence":["v2/evidence/stage2/lead-20261219-r4/01-pytest-full.log：485 passed 111.32s；reviewer 独立 485 passed 99.37s","test_stage2_fullspace.py 75 passed；test_stage2_delete.py 13 passed；test_backpressure_s9.py 13 passed；test_stage2_delay_feedback.py 34 passed；test_signal_pool.py 29 passed；test_dashboard_view.py 28 passed；test_module_switch.py 21 passed；test_compile_elimination.py 9 passed；test_t28_bytes.py 4 passed（本轮实测，均为阶段2覆盖证据）","协议设计视图：v2/evidence/stage2/visual-review-20261218/VISUAL-REVIEW.html（6 模式/交互），r5 复用其真实截图","全量口径：485 passed（r4 记录）；本轮抽样复跑 177 passed（stage2_fullspace+stage1+formation+body_form+engine+env_rules）"],
  "six_things":"14/14 绿卡（6 业务体+核心/视图共 14 卡）；产物存在、重生成哈希一致、测试通过、端到端真实数据、快照能恢复、删除它别的还能跑——六项逐项取证见 v2/evidence/stage2 与 lead-20261219-r4。",
  "screenshot":"v2/evidence/stage2/visual-review-20261218/shots/01-live-canvas.png；v2/evidence/stage2/visual-review-20261218/shots/04-protocol-design-overview.png",
  "tests":"全量 485 passed（r4）；本轮复跑 stage2_fullspace 75 / stage1 18 / formation 37 / body_form 17 / engine 12 / env_rules 18 passed",
  "next_plan":"阶段3 业务铺开（T3-1..T3-15：代码分类/收编手写统一体/100 算子/容器A–I/池/流契约/配置模板/linter≥30/策略模板/装配收编/回归/CI R1–R7）。进入前按规范由人类完成阶段0–2终审与锁治理；未获人类批准前不开始阶段3。",
  "verdict":"阶段2 实现/规范侧复核通过，供人类终审；后续设计规格 H/WB 不作为阶段2缺口计入。"},
 {"order":"3","id":"STAGE-3","name":"阶段 3 · 业务铺开","goal":"按 v0.7 业务需求用配置铺量化业务统一体（行情源/算子/池/回测…）；收编手写统一体、算子与 UI，100 算子/容器 A–I/池/流契约/配置模板/linter≥30/策略模板/回归/CI。",
  "exit":["T3-1..T3-15 全部完成（见 v2/tasks.md）","每新增一个：六件事＋结界全过＋核心 diff=0","核心行数常数不随业务增长（L0/L1 零改动）"],
  "status":"未开始（0/15）","evidence":["v2/config/bodies 当前只有阶段2 6 个通用统一体；无阶段3 业务算子/池/回测配置","tasks.md 阶段3 15 项任务与门禁已列，未开工"],
  "six_things":"未开始；无可报告六件事证据。","screenshot":"无（阶段未开始，不用阶段2 截图冒充）。","tests":"未开始。","next_plan":"待人类批准阶段2终审与阶段3启动后，从 T3-1 代码分类/T3-2 收编手写统一体开始；每个新增统一体执行六件事门禁。","verdict":"未开始；不在本轮审核范围，不计入阶段2结论。"},
 {"order":"4","id":"STAGE-4","name":"阶段 4 · 自举与收口","goal":"自举环 B1–B4（种子生成→自再生→行为等价→自描述）；UI/CLI/AI/API 四入口同配置同哈希；完成度档案（每统一体六件事证据归档）；自举回滚 B6。",
  "exit":["B1–B4 全过；N≥20 配置等价","四入口同配置同哈希","完成度档案与回滚门禁","引擎不参与自举、零改动"],
  "status":"未开始（0/9）","evidence":["v2/tasks.md 阶段4 T4-1..T4-9 已列；当前无自举实现/测试"],"six_things":"未开始。","screenshot":"无（阶段未开始）。","tests":"未开始。","next_plan":"待阶段3 收口并经人类批准后按 T4-1..T4-9 执行 B1–B4 与四入口同源收口。","verdict":"未开始；保留为最终收口目标，不以方案 PLAN-B 通过冒充已实现。"},
]

# ---------------------------------------------------------------- 3. 派生实现条目（非需求源）
r4req = json.loads((R4 / 'requirements.json').read_text(encoding='utf-8'))
par_prefix = {'S':'REQ-02','L':'REQ-03','E':'REQ-06','U':'REQ-05','K':'REQ-05','M':'REQ-02','B':'REQ-12','V':'REQ-07','G':'REQ-04','T':'REQ-09','A':'REQ-10','C':'REQ-08'}
derived = []
for row in r4req['rows']:
    g = row['group']
    if g.startswith('约束总表'):
        layer = '派生实现约束（约束总表）'
        code = row['id'].split('-')[1][0] if '-' in row['id'] else 'S'
        parent = par_prefix.get(code, 'REQ-02')
    elif g.startswith('阶段2'):
        layer = '阶段验收条件（阶段2）'
        parent = 'REQ-05/06/07/08'
    elif g.startswith('人工界面') or g.startswith('自由设计工作台'):
        layer = '后续设计规格（ST5，非阶段2门禁）'
        parent = 'REQ-16'
    elif g.startswith('审核流程'):
        layer = '审核流程规范（派生）'
        parent = 'REQ-13/14'
    else:
        layer = '文档一致性核对'
        parent = 'REQ-13'
    d = dict(row)
    d['layer'] = layer
    d['parent_req'] = parent
    d['is_requirement_source'] = False
    derived.append(d)
(root_derived := {'generated': datetime.datetime.now().isoformat(timespec='seconds'),
 'note': '以下 195 条是实现需求的条目/验收约束/后续设计规格/审核流程，不是需求源；不得称为“需求”。层级与父需求见 layer/parent_req。',
 'source': str((R4/'requirements.json').relative_to(ROOT)),
 'summary': {'total': len(derived), 'by_layer': {}},
 'rows': derived})
lc = {}
for d in derived:
    lc[d['layer']] = lc.get(d['layer'], 0) + 1
root_derived['summary']['by_layer'] = lc

# ---------------------------------------------------------------- 4. 文档依据（30 份四行摘要）
def parse_summary(path, kind):
    s = path.read_text(encoding='utf-8')
    blocks = re.split(r'\n(?=## \d+\. )', s)[1:]
    docs = []
    for b in blocks:
        lines = b.strip().splitlines()
        head = lines[0].lstrip('# ').strip()
        def field(name):
            m = re.search(r'- \*\*' + re.escape(name) + r'\*\*｜(.+)', b)
            return m.group(1).strip() if m else ''
        ver = field('版本')
        m = re.search(r'([0-9a-f]{6})', head)
        h = m.group(1) if m else ''
        # 特例：0-摘要标题含 20261209_b4af19，取下划线后6位
        m2 = re.search(r'_([0-9a-f]{6})', head)
        if m2: h = m2.group(1)
        docs.append({'kind': kind, 'heading': head, 'version': ver,
                     'failure': field('根治什么失败模式'), 'mechanism': field('核心机制'),
                     'constraint_count': field('硬约束条数'), 'hash6': h,
                     'summary_source': str(path.relative_to(ROOT))})
    return docs
docs = parse_summary(ROOT/'v2/docs/0-摘要_19份现行文档.md', '现行') + parse_summary(ROOT/'v2/docs/1-摘要_11份背景文档.md', '背景')
actual = sorted((ROOT/'docs').glob('deepseek_t*.txt'))
def match_file(h):
    hits = [p for p in actual if h and h in p.name]
    return hits[0].name if hits else ''
for d in docs:
    fn = match_file(d['hash6'])
    d['file'] = fn
    if fn:
        d['bytes'] = (ROOT/'docs'/fn).stat().st_size
        d['sha256'] = sha256(ROOT/'docs'/fn)
    else:
        d['bytes'] = 0; d['sha256'] = ''
# docs 文件与摘要对应检查
docs_ev = {'generated': datetime.datetime.now().isoformat(timespec='seconds'),
  'taskbook_claim_count': 31, 'actual_count': len(actual),
  'note': '任务书称31份；磁盘实有30份（11背景+19现行）；《3-速查表核对.md》已指出该事实偏差。',
  'actual_files': [p.name for p in actual],
  'constraint_total': {'declared_total': 128, 'actual_rows': 99, 'diff': 29, 'note': 'v2/docs/2-约束总表.md 正文称128条、实表99行，差29条；见 NC-10。'},
  'quick_check': {'anchors': 9, 'consistent': 9, 'diff': 0, 'source': 'v2/docs/3-速查表核对.md'},
  'docs': docs}
assert len(docs) == 30, len(docs)

# ---------------------------------------------------------------- 5. 缺口与方案（按层级重定位）
ncs = json.loads((R4 / 'nonconformance.json').read_text(encoding='utf-8'))
def find_nc(i): return next(x for x in ncs if x['id'] == i)
nc1 = find_nc('NC-01'); nc1['severity'] = '后续设计（P2）'; nc1['title'] = '人工界面完整度 H1–H25 未实现（后续设计规格 ST5，非阶段2门禁）'; nc1['issue'] = '【层级纠正】H1–H25 出自 v6.0 人工操作界面完整规格，是后续设计目标（ST5），不是阶段2需求或阶段2阻塞项；r4 将其当作当前“需求矩阵”P0 属因果倒置。当前阶段2 的范围是 6 个协议/语义统一体，不包含完整人工设计器。' + nc1['issue']
nc2 = find_nc('NC-02'); nc2['severity'] = '后续设计（P2）'; nc2['title'] = '自由设计工作台 v2.0 验收 1–14 未实现（后续设计规格，非阶段2门禁）'; nc2['issue'] = '【层级纠正】自由设计工作台 v2.0 出自背景设计文档 v2.0，属后续设计目标；不是阶段2需求源或阶段2 blocker。' + nc2['issue']
nc3 = find_nc('NC-03'); nc3['title'] = '派生约束 L9 最小自锁基线 ≤200 行信任根缺失（约束总表派生条目）'; nc3['issue'] = '【层级澄清】L9 是约束总表派生实现约束，不在任务书 §三六项手写核心常数内；仍为真实派生缺口。' + nc3['issue']
nc4 = find_nc('NC-04'); nc4['title'] = '派生约束 K5 软约束、M8 ResourceProtocol 未完整验证'; nc4['issue'] = '【层级澄清】K5/M8 属约束总表派生实现约束；仍为真实派生缺口。' + nc4['issue']
nc5 = find_nc('NC-05'); nc5['title'] = '派生约束 A1–A6 演化/版本/审计未覆盖（阶段3/4及后续）'; nc5['issue'] = '【层级澄清】A1–A6 属后续演化/审计约束，不阻塞阶段2。' + nc5['issue']
nc6 = find_nc('NC-06'); nc6['title'] = 'B1–B6 自举与阶段4 未到期但需保留路线'; nc6['issue'] = '【层级澄清】B1–B6 对应阶段4，当前未到期；保留路线，不冒充已实现。' + nc6['issue']
nc7 = find_nc('NC-07'); nc7['title'] = '派生要求 T2/T3 测试五层能力/先测后开发证据不足'; nc7['issue'] = '【层级澄清】T2/T3 属测试过程派生要求，不改变阶段2协议全空间结论，但为真实缺口。' + nc7['issue']
nc8 = find_nc('NC-08'); nc8['title'] = '阶段0 G6 锁治理仍待人类终审（不是伪造审批）'; nc8['issue'] = '【层级纠正】任务书阶段0要求上锁；当前实测 lock.py status exit1/MISMATCH 9 项。按用户设计阶段口径不作为阶段2复核门禁，但必须列为阶段0待闭环。' + nc8['issue']
nc9 = find_nc('NC-09'); nc9['title'] = '旧审核包（r3及以前）缺少审核结构/进度/缺口/封存'; nc9['issue'] = nc9['issue']; nc9['reviewer_comment'] = '本审核包已替代旧版 VISUAL-REVIEW.html：195 条派生实现条目台账（非需求源；r4 旧称已纠正）、进度 R1→R4、NC-01–10 意见与方案、SEALED-PROGRESS 封存备份齐备；旧包仅历史留存，不再作为主审核包。'
nc10 = find_nc('NC-10'); nc10['title'] = '文档一致性：约束总表标注 128 条、实表 99 行（差 29）'; nc10['issue'] = nc10['issue']
nc11 = {'id':'NC-11','title':'前版 r4 审核包因果倒置：把 195 条派生实现条目/H/WB 当“需求矩阵”，未按任务书阶段顺序组织审核','severity':'P0（流程/审核层级，本轮已修正待复核）','req_ids':'REQ-13 / REQ-16 / 任务书 §一/§四/§六',
 'issue':'用户指出：“这不是需求，这只是实现需求的一些条目，不要颠倒因果。按规范的顺序来。” r4 的 requirements.json 195 行以“需求”命名，其中 99 条约束总表/44 条阶段2/25 条 H1–H25/14 条 WB/12 条审核流程是派生实现条目或后续设计规格；并把 H1–H25/WB 判 P0 阻塞，导致阶段2被错误呈现为未收口。',
 'opinion_and_plan':'【意见】需求源只能是设计文档业务/体系目标 + 任务书最终验收；审核顺序必须是“读文档摘要→约束总表核对→阶段0→1→2→3→4 门禁与四件汇报”，派生条目仅作追溯台账并挂父需求；H/WB 属后续设计目标，不作为阶段2门禁。\n【完善方案】r5 已重构：①requirements-source.json 16 条真实需求（任务书+设计文档目标）；②stage-gates.json 按阶段0→4含四件汇报；③implementation-items.json 195 条降级为派生条目并补 layer/parent_req/is_requirement_source=false；④nonconformance 重分层（NC-01/02 标后续设计非阶段2门禁，新增 NC-11）；⑤spec.md §12 固化需求层级与规范顺序；⑥doc 30 份四行摘要核对。验收：固定 reviewer 复核层级与阶段顺序并出 VERDICT-49；包内自检 check_r5 全 PASS。',
 'owner':'lead','review_status':'待固定 reviewer 复核（VERDICT-49）','plans':['PLAN-R5-ORDER'],'reviewer_comment':''}
ncs.append(nc11)
for x in ncs:
    x['level'] = ('后续设计规格' if x['id'] in ('NC-01','NC-02') else '派生实现约束/过程' if x['id'] in ('NC-03','NC-04','NC-05','NC-06','NC-07','NC-10') else '阶段0锁治理' if x['id']=='NC-08' else '审核流程')

# ---------------------------------------------------------------- 6. 写 JSON
def wjson(name, obj):
    (OUT/name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
wjson('requirements-source.json', {'generated': datetime.datetime.now().isoformat(timespec='seconds'),
  'note':'需求源 = 任务书最终验收 + 设计文档业务/体系目标；不包含派生实现条目。',
  'summary': {'total': len(requirements), 'by_status': status_counts(requirements), 'stages_reached': '3/5（阶段0–2证据齐；阶段3/4未开始；阶段0锁待闭环）'},
  'requirements': requirements})
wjson('stage-gates.json', {'generated': datetime.datetime.now().isoformat(timespec='seconds'),
  'taskbook':'《统一体系统 · 新会话实现任务书》§一→§六','order':'阶段0→1→2→3→4；每阶段四件汇报',
  'stages': stage_gates})
wjson('implementation-items.json', root_derived)
wjson('nonconformance.json', ncs)
wjson('docs-evidence.json', docs_ev)
progress = {'generated': datetime.datetime.now().isoformat(timespec='seconds'),
 'note':'进度分两层：真实需求源16条（本包主进度）；195条派生实现条目仅作追溯台账，不称需求。',
 'requirement_source': {'total': len(requirements), 'by_status': status_counts(requirements)},
 'stage_gates': {'total': len(stage_gates), 'reached': 3, 'stage2_review': '实现/规范侧复核通过，供人类终审（VERDICT-48；r5 待 VERDICT-49）',
   'statuses': {s['id']: s['status'] for s in stage_gates}},
 'derived_items': {'total': len(derived), 'by_layer': lc, 'by_status': r4req['summary'], 'is_requirement_source': False},
 'nonconformance': {'total': len(ncs), 'by_level': {}},
 'seal_backup': {'status':'待 r5 reviewer 复核后封存'}}
nl = {}
for x in ncs: nl[x['level']] = nl.get(x['level'], 0) + 1
progress['nonconformance']['by_level'] = nl
wjson('progress.json', progress)

# ---------------------------------------------------------------- 7. HTML
def b64img(rel):
    p = ROOT / rel
    return 'data:image/png;base64,' + base64.b64encode(p.read_bytes()).decode()

img_s1 = b64img('v2/evidence/stage1/canvas.png')
img_s2 = b64img('v2/evidence/stage2/visual-review-20261218/shots/01-live-canvas.png')
img_s2v = b64img('v2/evidence/stage2/visual-review-20261218/shots/04-protocol-design-overview.png')

DATA = {'reqs': requirements, 'stages': stage_gates, 'derived': derived, 'ncs': ncs, 'docs': docs,
        'summary': {'req_total': len(requirements), 'req_status': status_counts(requirements),
                    'derived_total': len(derived), 'derived_layers': lc,
                    'stage_reached': 3, 'docs_count': len(actual)}}

CSS = r'''
*{box-sizing:border-box} body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:#0b1020;color:#e7ecf7;line-height:1.55}
a{color:#7cc4ff} .wrap{max-width:1440px;margin:0 auto;padding:18px 22px 60px}
header{background:linear-gradient(135deg,#14224a,#0b1020);border:1px solid #27365f;border-radius:14px;padding:18px 22px;margin-bottom:14px}
h1{margin:0 0 6px;font-size:24px} h2{margin:0 0 10px;font-size:18px} h3{margin:14px 0 8px;font-size:15px;color:#a9c0ea}
.sub{color:#9db0d4;font-size:13px} .banner{background:#3a1f2b;border:1px solid #a14565;border-radius:12px;padding:12px 16px;margin:12px 0}
.banner b{color:#ffb3c7} .cards{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:12px 0}
.card{background:#121a33;border:1px solid #27365f;border-radius:12px;padding:12px} .card .k{font-size:12px;color:#9db0d4} .card .v{font-size:26px;font-weight:700;margin-top:3px} .card .v small{font-size:12px;font-weight:400;color:#9db0d4}
.tabs{display:flex;gap:8px;flex-wrap:wrap;margin:14px 0 10px;position:sticky;top:0;z-index:20;background:#0b1020;padding:10px 0}
.tab{padding:9px 14px;border-radius:10px;border:1px solid #27365f;background:#121a33;cursor:pointer;font-size:13px;color:#cdd9ee}
.tab.on{background:#2a4d8f;border-color:#7cc4ff;color:#fff;font-weight:600}
section{display:none;background:#0f162b;border:1px solid #27365f;border-radius:14px;padding:16px}
section.on{display:block}
table{width:100%;border-collapse:collapse;font-size:13px} th,td{padding:8px;border-bottom:1px solid #243153;vertical-align:top;text-align:left} th{color:#9db0d4;font-weight:600;position:sticky;top:52px;background:#0f162b;z-index:5}
tr.click{cursor:pointer} tr.click:hover{background:#182241} tr.sel{background:#1b2b52}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:11px;font-weight:600;white-space:nowrap}
.ok{background:#123c2b;color:#7ff0b0;border:1px solid #24784f} .part{background:#3f3415;color:#ffd47a;border:1px solid #8b6a1b} .todo{background:#26324e;color:#b7c8e6;border:1px solid #40527c} .warn{background:#431f2e;color:#ff9bb9;border:1px solid #8d3658}
.stage{border:1px solid #27365f;border-radius:12px;margin:12px 0;overflow:hidden} .stage-head{padding:11px 14px;display:flex;justify-content:space-between;gap:12px;align-items:center;cursor:pointer;background:#121a33}
.stage-body{padding:12px 14px;display:none} .stage.open .stage-body{display:block}
.stage-name{font-size:15px;font-weight:700} .stage-goal{font-size:12px;color:#9db0d4;margin-top:3px}
ul{margin:6px 0 6px 18px;padding:0} li{margin:3px 0;font-size:13px}
.report4{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-top:10px} .box{background:#121a33;border:1px solid #27365f;border-radius:10px;padding:10px}
.box b{font-size:12px;color:#8fd0ff;display:block;margin-bottom:4px} .box p{margin:4px 0;font-size:13px}
.shot{width:100%;border:1px solid #2c3d68;border-radius:10px;margin-top:8px}
.controls{display:flex;gap:8px;flex-wrap:wrap;margin:8px 0 10px} input,select{background:#121a33;border:1px solid #2b3c66;color:#e7ecf7;border-radius:8px;padding:7px 9px;font-size:13px}
.inspector{margin-top:12px;background:#121a33;border:1px solid #2d4270;border-radius:12px;padding:12px}
.kv{display:grid;grid-template-columns:150px 1fr;gap:6px 12px;font-size:13px} .kv .k{color:#9db0d4}
.note{font-size:12px;color:#9db0d4} code{background:#1a2442;padding:1px 5px;border-radius:5px;font-size:12px}
details{margin:6px 0} summary{cursor:pointer;color:#a9c0ea;font-size:13px}
.scroll{max-height:560px;overflow:auto;border:1px solid #243153;border-radius:10px}
.pending{background:#3f3415;border:1px solid #8b6a1b;border-radius:12px;padding:12px 14px;margin-top:12px}
.sig{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px;margin-top:10px}
@media(max-width:900px){.cards{grid-template-columns:1fr 1fr}.report4{grid-template-columns:1fr}.sig{grid-template-columns:1fr}}
'''

JS = r'''
const DATA = __DATA__;
function badge(s){const t=s.split('（')[0]; const c=(t.includes('已验证')||t.includes('通过')||t.includes('实现/测试侧通过'))?'ok':(t.includes('部分')||t.includes('待')||t.includes('实现/规范侧复核通过'))?'part':'todo'; return `<span class="badge ${c}">${esc(s)}</span>`}
function esc(s){return String(s??'').replace(/[&<>"]/g,m=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[m]))}
function tab(id,btn){document.querySelectorAll('section').forEach(x=>x.classList.toggle('on',x.id===id));document.querySelectorAll('.tab').forEach(x=>x.classList.toggle('on',x.dataset.id===id))}
function openStage(id){document.querySelectorAll('.stage').forEach(x=>x.classList.toggle('open',x.dataset.id===id));}
function initStages(){
  const root=document.getElementById('stageList'); root.innerHTML='';
  DATA.stages.forEach((s,i)=>{
    const d=document.createElement('div'); d.className='stage'+(i===1||i===2?' open':''); d.dataset.id=s.id;
    const shot = s.id==='STAGE-1'?`<img class="shot" src="${window.__IMG_S1__}" alt="阶段1画布截图">` : s.id==='STAGE-2'?`<img class="shot" src="${window.__IMG_S2__}" alt="阶段2实时画布截图"><img class="shot" src="${window.__IMG_S2V__}" alt="阶段2协议设计视图截图">`:'';
    d.innerHTML=`<div class="stage-head" onclick="openStage('${s.id}')"><div><div class="stage-name">阶段 ${s.order} · ${esc(s.name.replace(/^阶段 \d+ · /,''))}</div><div class="stage-goal">${esc(s.goal)}</div></div><div>${badge(s.status)}</div></div>
    <div class="stage-body">
      <h3>退出判据（任务书硬门禁）</h3><ul>${s.exit.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>
      <h3>门禁证据（实测）</h3><ul>${s.evidence.map(x=>`<li>${esc(x)}</li>`).join('')}</ul>
      <h3>阶段汇报 · 固定四件（任务书 §六）</h3>
      <div class="report4">
        <div class="box"><b>① 六件事证据</b><p>${esc(s.six_things)}</p></div>
        <div class="box"><b>② 画布截图</b><p>${esc(s.screenshot)}</p>${shot}</div>
        <div class="box"><b>③ 测试输出</b><p>${esc(s.tests)}</p></div>
        <div class="box"><b>④ 下阶段计划</b><p>${esc(s.next_plan)}</p></div>
      </div>
      <p class="note" style="margin-top:8px"><b>本阶段审核结论：</b>${esc(s.verdict)}</p>
    </div>`;
    root.appendChild(d);
  });
}
function statusSummary(){
  const root=document.getElementById('reqCards'); const st=DATA.summary.req_status; let h='';
  h+=`<div class="card"><div class="k">真实需求源</div><div class="v">${DATA.summary.req_total}<small> 条</small></div></div>`;
  h+=`<div class="card"><div class="k">需求·已验证</div><div class="v">${st['已验证']||0}<small> 条</small></div></div>`;
  h+=`<div class="card"><div class="k">需求·部分</div><div class="v">${st['部分']||0}<small> 条</small></div></div>`;
  h+=`<div class="card"><div class="k">需求·后续阶段</div><div class="v">${st['后续阶段']||0}<small> 条</small></div></div>`;
  h+=`<div class="card"><div class="k">阶段门禁已到</div><div class="v">${DATA.summary.stage_reached}<small>/5（阶段3/4未开始）</small></div></div>`;
  root.innerHTML=h;
}
function renderReqs(){
  const f=(document.getElementById('reqFilter').value||'').trim(); const st=document.getElementById('reqStatus').value;
  const rows=DATA.reqs.filter(r=>(!st||r.status.startsWith(st))&&(!f||JSON.stringify(r).includes(f)));
  document.getElementById('reqCount').textContent=`显示 ${rows.length} / ${DATA.reqs.length} 条真实需求`;
  document.getElementById('reqTable').innerHTML=rows.map(r=>`<tr class="click" onclick="showReq('${r.id}')"><td><b>${r.id}</b></td><td>${esc(r.goal)}</td><td>${esc(r.source)}</td><td>${esc(r.stage)}</td><td>${badge(r.status)}</td><td>${esc(r.derived)}</td></tr>`).join('')||'<tr><td colspan="6">无匹配</td></tr>';
  showReq(rows[0]?.id || '');
}
function showReq(id){
  if(!id){document.getElementById('reqDetail').innerHTML='';return}
  const r=DATA.reqs.find(x=>x.id===id); if(!r)return;
  document.getElementById('reqDetail').innerHTML=`<div class="inspector"><h2>${r.id} · ${esc(r.goal)}</h2>
  <div class="kv"><div class="k">需求原文</div><div>${esc(r.text)}</div><div class="k">出处（需求源头）</div><div>${esc(r.source)}</div>
  <div class="k">验收/完成判据</div><div>${esc(r.acceptance)}</div><div class="k">阶段</div><div>${esc(r.stage)}</div>
  <div class="k">状态</div><div>${badge(r.status)}</div><div class="k">派生实现条目</div><div>${esc(r.derived)}</div>
  <div class="k">审核意见</div><div>${esc(r.opinion)}</div></div></div>`;
}
function renderDerived(){
  const f=(document.getElementById('derFilter').value||'').trim(); const lay=document.getElementById('derLayer').value; const st=document.getElementById('derStatus').value;
  const rows=DATA.derived.filter(r=>(!lay||r.layer===lay)&&(!st||r.status===st)&&(!f||JSON.stringify(r).includes(f)));
  document.getElementById('derCount').textContent=`显示 ${rows.length} / ${DATA.derived.length} 条派生条目（非需求源）`;
  document.getElementById('derTable').innerHTML=rows.map(r=>`<tr class="click" onclick="showDer('${r.id}')"><td>${esc(r.id)}</td><td>${esc(r.parent_req)}</td><td>${esc(r.layer)}</td><td>${esc(r.text)}</td><td>${badge(r.status)}</td></tr>`).join('')||'<tr><td colspan="5">无匹配</td></tr>';
  showDer(rows[0]?.id || '');
}
function showDer(id){
  if(!id){document.getElementById('derDetail').innerHTML='';return}
  const r=DATA.derived.find(x=>x.id===id); if(!r)return;
  document.getElementById('derDetail').innerHTML=`<div class="inspector"><h2>${esc(r.id)} · ${esc(r.group)} <span class="badge todo">派生条目 · 非需求</span></h2>
  <div class="kv"><div class="k">层级</div><div>${esc(r.layer)}</div><div class="k">父需求</div><div>${esc(r.parent_req)}</div>
  <div class="k">原文/条目</div><div>${esc(r.text)}</div><div class="k">出处</div><div>${esc(r.source)}</div>
  <div class="k">实现位置</div><div>${esc(r.impl)}</div><div class="k">验证/证据</div><div>${esc(r.test)}<br>${esc(r.evidence)}</div>
  <div class="k">状态</div><div>${badge(r.status)}</div><div class="k">审核意见</div><div>${esc(r.opinion)}</div>
  ${r.plan?`<div class="k">改进计划</div><div>${esc(r.plan)}</div>`:''}</div></div>`;
}
function renderNc(){
  document.getElementById('ncTable').innerHTML=DATA.ncs.map(x=>`<tr class="click" onclick="showNc('${x.id}')"><td><b>${x.id}</b></td><td>${esc(x.level)}</td><td>${esc(x.title)}</td><td>${esc(x.severity)}</td><td>${esc(x.review_status||'')}</td></tr>`).join('');
  showNc(DATA.ncs.find(x=>x.id==='NC-11')?.id||DATA.ncs[0].id);
}
function showNc(id){
  const x=DATA.ncs.find(y=>y.id===id); if(!x){document.getElementById('ncDetail').innerHTML='';return}
  document.getElementById('ncDetail').innerHTML=`<div class="inspector"><h2>${x.id} · ${esc(x.title)} <span class="badge ${x.id==='NC-11'||x.id==='NC-08'?'warn':'todo'}">${esc(x.level)}</span></h2>
  <div class="kv"><div class="k">严重度/定位</div><div>${esc(x.severity)}</div><div class="k">关联需求/条目</div><div>${esc(x.req_ids||'')}</div>
  <div class="k">问题/意见</div><div>${esc(x.issue)}</div><div class="k">完善方案</div><div style="white-space:pre-wrap">${esc(x.opinion_and_plan)}</div>
  <div class="k">责任</div><div>${esc(x.owner||'')}</div><div class="k">复核状态</div><div>${esc(x.review_status||'')}</div>${x.reviewer_comment?`<div class="k">reviewer 意见</div><div>${esc(x.reviewer_comment)}</div>`:''}</div></div>`;
}
function renderDocs(){
  document.getElementById('docCount').textContent=`四行摘要 ${DATA.docs.length} 份（任务书称31份，磁盘实有${DATA.summary.docs_count}份；已核对）`;
  document.getElementById('docTable').innerHTML=DATA.docs.map((d,i)=>`<tr><td>${i+1}</td><td>${esc(d.kind)}</td><td><b>${esc(d.version)}</b><br>${esc(d.heading)}</td><td><code>${esc(d.file||'（未匹配）')}</code><br><span class="note">${d.bytes?d.bytes+' B · sha '+esc(d.sha256.slice(0,12))+'…':''}</span></td><td>${esc(d.failure)}</td><td>${esc(d.mechanism)}</td><td>${esc(d.constraint_count)}</td></tr>`).join('');
}
document.addEventListener('DOMContentLoaded',()=>{
  initStages(); statusSummary(); renderReqs(); renderDerived(); renderNc(); renderDocs();
  document.getElementById('derLayer').innerHTML='<option value="">全部层级</option>'+Object.keys(DATA.summary.derived_layers).map(k=>`<option>${esc(k)}</option>`).join('');
  document.getElementById('derStatus').innerHTML='<option value="">全部状态</option>'+[...new Set(DATA.derived.map(x=>x.status))].map(k=>`<option>${esc(k)}</option>`).join('');
  document.getElementById('reqStatus').innerHTML='<option value="">全部状态</option>'+[...new Set(DATA.reqs.map(x=>x.status))].map(k=>`<option>${esc(k)}</option>`).join('');
});
'''

JS = JS.replace('__DATA__', json.dumps(DATA, ensure_ascii=False))
JS = JS.replace('window.__IMG_S1__', json.dumps(img_s1)).replace('window.__IMG_S2V__', json.dumps(img_s2v)).replace('window.__IMG_S2__', json.dumps(img_s2))
# 上面的 replace 顺序会导致 S2 变量名成为 S2V 的前缀被替换，重做一次避免破坏
JS = JS.replace('window.__IMG_S2__', json.dumps(img_s2))

# 重新正确构造（防止 __IMG_S2__ 是 __IMG_S2V__ 的前缀）
JS = JS.replace('window.__IMG_S2V__', json.dumps(img_s2v))
# 现在检查是否还残留 window.__IMG
assert 'window.__IMG_' not in JS

HTML = f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>统一体系统 · R5 审核包（按任务书规范顺序）</title><style>{CSS}</style></head><body><div class="wrap">
<header>
<h1>统一体系统 · 审核包 R5 <span class="badge part">按规范顺序重创 · 2026-12-19</span></h1>
<div class="sub">依据：《统一体系统 · 新会话实现任务书》§一→§六 ／ docs/ 30份设计文档（11背景+19现行）／ v2/spec.md §11–§12<br>
顺序：读文档与四行摘要 → 约束总表核对 → 需求源与最终验收 → 阶段0→1→2→3→4 硬门禁与四件汇报 → 派生实现条目台账 → 缺口/方案 → 封存 → 人类终审</div>
</header>
<div class="banner"><b>层级纠正（回应 2026-12-19 用户意见）：</b>“这不是需求，这只是实现需求的一些条目，不要颠倒因果。按规范的顺序来。”<br>
本包不再把 195 条约束/阶段任务/H1–H25/WB 称为“需求”。<b>需求源</b>只有 {len(requirements)} 条（任务书最终验收 + 设计文档业务/体系目标）；195 条降为<b>派生实现条目/验收约束/后续设计规格</b>（见“派生实现条目台账”，逐条挂父需求）；H1–H25 与自由设计工作台属后续设计目标（ST5），不作为阶段2门禁。阶段审核严格按 <b>0→1→2→3→4</b> 与<b>每阶段四件汇报</b>呈现。</div>
<div class="cards" id="reqCards"></div>
<div class="tabs">
  <div class="tab on" data-id="tab-order" onclick="tab('tab-order',this)">① 规范顺序与阶段门禁（0→4）</div>
  <div class="tab" data-id="tab-req" onclick="tab('tab-req',this)">② 需求源与最终验收（{len(requirements)}条）</div>
  <div class="tab" data-id="tab-der" onclick="tab('tab-der',this)">③ 派生实现条目台账（{len(derived)}条·非需求）</div>
  <div class="tab" data-id="tab-nc" onclick="tab('tab-nc',this)">④ 缺口意见与完善方案（{len(ncs)}项）</div>
  <div class="tab" data-id="tab-doc" onclick="tab('tab-doc',this)">⑤ 设计文档四行摘要（{len(docs)}份）</div>
</div>

<section id="tab-order" class="on">
<h2>规范顺序：阶段 0 → 1 → 2 → 3 → 4（顺序不可颠倒、不可跳过）</h2>
<p class="note">每阶段只报四件：①六件事证据 ②画布截图 ③测试输出 ④下阶段计划；声明以引擎事件、校验器输出、画布真实数据为准，不以“我认为/应该/大概”结案。点击阶段卡片展开/收起。阶段3/4 未开始，不用阶段2截图冒充。</p>
<div id="stageList"></div>
<div class="pending"><b>阶段锁治理事实（不掩盖、不伪造）：</b>任务书阶段0 要求结界文件上锁（§四）。当前实测 <code>python3 v2/tools/lock.py status</code> = exit 1 / <code>LOCK_MISMATCH</code>，差异 9 项：meta/assemble.py、meta/canvas.py、meta/meta_body.py、formation/formation.py、terminal/server.py、terminal/static/index.html、terminal/static/terminal.js、terminal/static/design-view.css(新增)、terminal/static/design-view.js(新增)；<code>v2/locks/seal.lock.json</code> sha256=6c42de22…ac22890、A–H 审批 pending、approvers=[]。按用户 2026-12-18 口径：当前是程序设计/实现阶段，锁未造正确、未经人类审核、未启用，<b>不以 lock.py status/seal 作为阶段2门禁</b>，不得伪造审批或执行 seal；但它是阶段0“上锁”待人类终审后闭环的显式事实，不能宣称已闭环。进入正式阶段3前必须先由人类完成阶段0–2终审与锁治理。</div>
<h3>阶段顺序审核结论</h3>
<ul>
<li><b>阶段2 结论：</b>实现/规范侧复核通过，供人类终审（VERDICT-48 + r5 固定 reviewer 复核 VERDICT-49）；阶段2 范围仅包含协议全空间与 v12 ST2 语义完备（6体/15语义/10场景/T2-1..8），不包含 H1–H25 完整人工界面/自由工作台（后续设计目标 REQ-16）。</li>
<li><b>阶段0/1：</b>实现与测试证据齐；保留“上锁待人类终审”“阶段1 3体等价命名（tick_source/factor_calc/sink.factor，原 src.bars/calc.ma20 不在当前 config）”两项事实，不拿旧时点报告当当前证据。</li>
<li><b>阶段3/4：</b>未开始（0/15、0/9），保留路线，不以方案通过或阶段2完成冒充完成。</li>
<li><b>下一步：</b>人类终审阶段0–2 → 按审批流程处理锁重封 → 批准后进入阶段3 T3-1 代码分类/T3-2 收编手写统一体，每新增统一体执行六件事与结界门禁。</li>
</ul>
</section>

<section id="tab-req">
<h2>需求源（真正需求：任务书最终验收 + 设计文档业务/体系目标）</h2>
<p class="note">这里才是需求表：16 条需求源。约束/阶段任务/H/WB 不是需求源，见页签③“派生实现条目台账”。状态为本轮审核实测意见，不伪造完成。</p>
<div class="controls"><input id="reqFilter" placeholder="搜索需求 ID/文本/出处/阶段…" oninput="renderReqs()" style="min-width:320px"><select id="reqStatus" onchange="renderReqs()"></select><span class="note" id="reqCount"></span></div>
<div class="scroll"><table><thead><tr><th>需求ID</th><th>需求（目标）</th><th>出处（源头）</th><th>阶段</th><th>状态</th><th>派生条目（追溯）</th></tr></thead><tbody id="reqTable"></tbody></table></div>
<div id="reqDetail"></div>
</section>

<section id="tab-der">
<h2>派生实现条目 / 约束台账（195 条 · <span style="color:#ffb3c7">不是需求源</span>）</h2>
<div class="banner">本页保留 r4 的 195 条可追溯台账，但已明确降级：约束总表 99 条、阶段2 验收条件 44 条、H1–H25 25 条与工作台 v2.0 14 条（后续设计规格，非阶段2门禁）、审核流程 12 条、文档一致性 1 条。每行已挂 <code>layer</code> 与 <code>parent_req</code>；统计口径独立于需求源，不得与“需求进度”混写。</div>
<div class="controls"><input id="derFilter" placeholder="搜索条目 ID/文本/实现/测试/父需求…" oninput="renderDerived()" style="min-width:320px"><select id="derLayer" onchange="renderDerived()"></select><select id="derStatus" onchange="renderDerived()"></select><span class="note" id="derCount"></span></div>
<div class="scroll"><table><thead><tr><th>条目ID</th><th>父需求</th><th>层级</th><th>条目内容</th><th>状态</th></tr></thead><tbody id="derTable"></tbody></table></div>
<div id="derDetail"></div>
</section>

<section id="tab-nc">
<h2>缺口、明确意见与完善方案（审核工程师职责）</h2>
<p class="note">按层级重定位：NC-01/02 属后续设计规格（非阶段2门禁）；NC-11 为前版 r4 因果倒置纠正（待固定 reviewer VERDICT-49 复核）；其余为派生约束/阶段0锁治理/文档一致性。方案通过 ≠ 缺口关闭，仍待实现与验收。</p>
<div class="scroll"><table><thead><tr><th>编号</th><th>层级</th><th>缺口/事项</th><th>严重度/定位</th><th>复核状态</th></tr></thead><tbody id="ncTable"></tbody></table></div>
<div id="ncDetail"></div>
</section>

<section id="tab-doc">
<h2>设计文档依据：四行摘要 30 份（版本｜根治失败模式｜核心机制｜硬约束条数）</h2>
<p class="note" id="docCount"></p>
<p class="note">任务书说 31 份，实际磁盘 30 份（前 11 背景 20261107–20261123，后 19 现行 v7.0–v25.0 20261209–20261212）。《3-速查表核对.md》9/9 锚点一致 0 出入；《2-约束总表.md》正文称 128 条、实表 99 行差 29（NC-10）。背景 11 份只取业务语义（阶段3 使用），现行 19 份为唯一架构依据。</p>
<div class="scroll"><table><thead><tr><th>#</th><th>类别</th><th>版本/标题</th><th>文件/哈希</th><th>根治什么失败模式</th><th>核心机制</th><th>硬约束条数</th></tr></thead><tbody id="docTable"></tbody></table></div>
<details><summary>约束总表与速查表核对引用</summary><ul>
<li><a href="#" onclick="return false">v2/docs/2-约束总表.md</a>：12 组 99 行实表（S6/L10/E10/U16/K5/M11/B6/V11/G7/T6/A6/C5），正文声明 128 条。</li>
<li><a href="#" onclick="return false">v2/docs/3-速查表核对.md</a>：9/9 锚点一致；指出 3 处任务书事实偏差（文档 30 非 31、背景版本编号、无 v0.6 文件）。</li>
<li><a href="#" onclick="return false">v2/tasks.md</a>：阶段顺序采用任务书 C1 阶段0→4；v12 ST5（H1–H25+审计）/ST6 不在任务书阶段清单。</li></ul></details>
</section>

<div class="sig">
  <div class="card"><div class="k">Lead 自审</div><div style="font-size:13px;margin-top:4px">审核包已按规范顺序重创；r5 待固定 reviewer 复核（VERDICT-49）与人类终审。</div></div>
  <div class="card"><div class="k">固定 reviewer 复核</div><div style="font-size:13px;margin-top:4px">待复核：需求源/派生条目分层、阶段0→4顺序与四件汇报、NC-11纠正。</div></div>
  <div class="card"><div class="k">人类终审</div><div style="font-size:13px;margin-top:4px">待签署：阶段0–2验收、锁治理与阶段3启动批准。</div></div>
</div>
<p class="note" style="margin-top:10px">封存备份：待 reviewer 复核后生成 SEALED-PROGRESS/（仅增不改 r4 历史备份）。所有数据来自已落盘证据与真实测试；本包不伪造审批、不执行 seal、不改历史 VERDICT-42–48。</p>
</div>
<script>{JS}</script></body></html>'''
(OUT/'AUDIT-REVIEW-R5.html').write_text(HTML, encoding='utf-8')
print('built R5 HTML', (OUT/'AUDIT-REVIEW-R5.html').stat().st_size)
