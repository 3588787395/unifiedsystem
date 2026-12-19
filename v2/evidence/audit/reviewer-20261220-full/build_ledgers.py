#!/usr/bin/env python3
"""reviewer 台账生成：requirements / stage / nc / verdict（VERDICT-52 配套）。"""
import json, pathlib, datetime

OUT = pathlib.Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261220-full")
OUT.mkdir(parents=True, exist_ok=True)

REVIEWED_AT = "2026-12-20 (Asia/Shanghai)"

requirements = [
    {
        "id": "REQ-01", "requirement": "活系统最终验收（任务书 §〇）",
        "source": "任务书 §〇 你的角色与本轮目标",
        "status": "部分", "blocking": True,
        "evidence": [
            "CLI run 可起真实引擎；demo 证据 evidence.json progress.green=15/total=15，gate_passed=true，verify_mismatches=[]",
            "e2e-result.json ok=true，console_errors=[]，page_errors=[]；final_state probe_present=true / generated_py_count=15",
            "collect_six.py 真实 spawn 引擎、60 ticks、snapshot/restore 前后状态比对（C5）",
            "全量 pytest 493 passed（reviewer 复跑 raw/pytest-full.log，101.15s）"
        ],
        "gaps": [
            "阶段3 业务 0/15、阶段4 未开始（tasks.md T3/T4 全部 unchecked）",
            "纯配置门禁 G4 未完整满足（见 REQ-17 / NC-12），尚不能称可延伸活系统",
            "最终验收条件（全阶段交付）未达成"
        ],
        "rationale": "可跑的演示与真实数据存在，但最终验收要求阶段0–4全部收口；当前阶段3/4 未开始、纯配置门禁部分未过，故最终验收未达成，记部分（阻断性）。"
    },
    {
        "id": "REQ-02", "requirement": "唯一实体架构 / 元统一体按配置生成产物代码（GENERATED 头+哈希，手改无效）",
        "source": "任务书 §〇/§二；docs v7.0/v10.0/v17.0",
        "status": "部分", "blocking": True,
        "evidence": [
            "生产 v2/artifacts 14 个 .generated.py 全部 compile 通过；内部 sha256 自校验 14/14 一致",
            "loader.py 生成产物优先加载、校验哈希、缓存/失效；factor_calc 已脱离 operators.factory 独立生成",
            "meta_body.render_artifact() 同时产出可执行 code 与冻结描述符"
        ],
        "gaps": [
            "12 个业务体中仅 factor_calc(1/12) 由生成产物实现；其余 11 个运行期仍回落手写 operators.factory",
            "operators.py 仍 1277 行、RESOURCE_SCHEMAS 仍 15 项，未新增手写业务条目，但运行期业务实现主要仍来自手写注册表"
        ],
        "rationale": "“只写配置→元统一体生成产物代码”链路已部分打通，但运行期生成化覆盖率 1/12，未达到 REQ-02 完整口径，记部分（阻断）。"
    },
    {
        "id": "REQ-03", "requirement": "手写核心常数达标 / 不写产物代码 / 不绕校验器",
        "source": "任务书 §二.1/§三 速查表/§五.1",
        "status": "部分", "blocking": False,
        "evidence": [
            "loc 实测：engine 332 / meta 607≤660 / seed 157≤800 / formation 286≤300 / body_form 104≤200 / stub 27≤100（raw/loc.log）",
            "新增产物由 meta 按 behavior DSL 生成；未发现手写业务算子冒充纯配置"
        ],
        "gaps": [
            "新增算子仍依赖手写 factory 回落路径，违反“不写代码只写配置”的延伸口径",
            "派生约束 L9 最小自锁基线 ≤200 行信任根与测试未落地（NC-03）"
        ],
        "rationale": "六项手写核心行数达标，但纯配置延伸与信任根派生约束未闭环，记部分。"
    },
    {
        "id": "REQ-04", "requirement": "三结界（阵法/色身/测试统一体）与结界锁定",
        "source": "任务书 §二.2/§三/§四阶段0/§五.2",
        "status": "部分", "blocking": False,
        "evidence": [
            "故意违规 37 项、色身 17 项、环境 18 项测试全过；cli check rules=[]、problems=[]、operator_layer ok checked=14",
            "校验管线先于写入；workbench 临时副本校验后才提交"
        ],
        "gaps": [
            "lock.py status exit=1 / LOCK_MISMATCH，11 项差异（raw/lock-status.log）；阶段0“上锁/重封”未闭环",
            "A–H 审批 pending、approvers/signer 为空；未执行 seal"
        ],
        "rationale": "结界可拦/可测成立，但锁治理未收口，记部分（边界开放项 NC-08）。"
    },
    {
        "id": "REQ-05", "requirement": "8 字段、R1–R16 协议与生成流（30 合法往返 / 2 非法被拒 / 哈希一致）",
        "source": "任务书 §三；docs v10.0/v11.0/v17.0/v21.0",
        "status": "已验证", "blocking": False,
        "evidence": [
            "test_stage2_fullspace 75 passed（focused 复跑 108 passed 含全空间）；32 形态表/30 合法往返/F00+F16 被拒/三表示一致",
            "formation 违规全部拦截；cli check 14 体表单 F24–F31"
        ],
        "gaps": [],
        "rationale": "协议全空间与生成流在当前工作树测试通过，记已验证。"
    },
    {
        "id": "REQ-06", "requirement": "事件/状态/快照/延迟/定时确定性（投递/背压/树形快照/图版本/唯一定时器/回放字节一致）",
        "source": "任务书 §三；docs v11.0/v19.0/v22.0",
        "status": "部分", "blocking": False,
        "evidence": [
            "快照/恢复、回放、定时序列、背压账目（block/drop/pending_block）测试通过；backpressure_s9 13 passed",
            "collect_six snapshot()/restore() 前后状态一致（C5）"
        ],
        "gaps": [
            "语义矩阵 S9 背压“下游拥塞反压上游、上游降速”强=0/弱=0，未命中；链式反压上游语义无断言",
            "S11 删除检验、S12 容器编译期消除、S15 UI/无UI 同源 仅弱断言命中（矩阵 r27-semantic-matrix.txt）"
        ],
        "rationale": "事务/快照/定时有测试，但规范场景“背压沿订阅链反压上游”未验证，记部分。"
    },
    {
        "id": "REQ-07", "requirement": "可视化即开发（画布=元统一体 ui；配置变更→画布更新；红绿状态与进度系统计算）",
        "source": "任务书 §三/§五.3/§五.7；docs v17.0/v24.0",
        "status": "部分", "blocking": False,
        "evidence": [
            "R7 新增配置工作台：创建/编辑 body/stream JSON→校验→测试→保存生成→应用到运行期；HTTP API 接通",
            "真实 Chromium E2E：01–04 截图，console/page error 0；after 画布出现 probe.rsi14 卡片"
        ],
        "gaps": [
            "完整 H1–H25 自由设计器未实现：无自由拓扑拖拽连线、无 state schema 向导/定时表单、无撤销重做/自动保存、无 diff 审查/发布向导/回滚审计时间线/评论协作/AI 面板/命令面板/状态栏",
            "REQ-16 完整设计目标未达成"
        ],
        "rationale": "最小配置闭环骨架已可用，但完整可视化开发能力未落地，记部分。"
    },
    {
        "id": "REQ-08", "requirement": "完成六件事判据（产物存在/哈希一致/测试通过/端到端真实数据/快照恢复/删除可跑）",
        "source": "任务书 §二.3/§三 快查表",
        "status": "已验证", "blocking": False,
        "evidence": [
            "阶段2 14/14 绿卡；test_stage2_delete 13 passed；demo probe.rsi14 C1–C6 全 true",
            "verify_artifacts 14/14 无 mismatch；evidence.json verify_mismatches=[]"
        ],
        "gaps": [],
        "rationale": "六件事证据链在既有体与 demo 新算子上均成立，记已验证。"
    },
    {
        "id": "REQ-09", "requirement": "测试统一体与先测后开发（先测后造；测试是统一体；故意违规≥7 全拦；测试桩≤100）",
        "source": "任务书 §三/§五.5；docs v20.0/v22.0",
        "status": "部分", "blocking": False,
        "evidence": [
            "pytest 493 项；故意违规/环境测试全过；测试桩 stub 27≤100",
            "测试经引擎统一体承载"
        ],
        "gaps": [
            "L1–L5 五层测试分层报告工具（test_layers_report.py）与证据目录 v2/evidence/test-layers/ 均不存在（NC-07）",
            "“先测后开发”文件头/时间戳留档未落地（NC-07）"
        ],
        "rationale": "测试存在且通过，但五层报告与先测后开发流程证据缺失，记部分。"
    },
    {
        "id": "REQ-10", "requirement": "配置干预事务与 AI 协作防错（下一事务生效；AI 只改配置/资源；无第二通道/第9字段）",
        "source": "任务书 §五.6；docs v15.0/v21.0/v25.0",
        "status": "部分", "blocking": False,
        "evidence": [
            "ConfigChange 下一事务 hot_sync 应用；workbench 事务写入口带备份与异常回滚",
            "协议与测试约束第二数据通道/第9字段；未见侧门"
        ],
        "gaps": [
            "A1–A6 生命周期状态机/变更记录/回滚演练/schema migration/全链路审计未实现（NC-05）",
            "AI 面板与审计链属后续，当前不存在"
        ],
        "rationale": "事务与防错骨架成立，演化/审计链未闭环，记部分。"
    },
    {
        "id": "REQ-11", "requirement": "四入口（UI/CLI/AI/API）同配置同 schema 同哈希、不绕校验器",
        "source": "任务书 §四阶段4；docs v7.0 §6.2",
        "status": "后续阶段", "blocking": False,
        "evidence": [
            "tasks.md T4-7 四入口一致性 unchecked；无四入口同哈希证据文件"
        ],
        "gaps": [
            "AI/API 入口未实现；四入口生成同一哈希的比对未做"
        ],
        "rationale": "阶段4 任务，当前未开始；保留在最终收口计划，不计阶段2门禁。"
    },
    {
        "id": "REQ-12", "requirement": "自举 B1–B4 与收口回滚（种子生成→自再生→N≥20 等价→自描述；B6 回滚）",
        "source": "任务书 §四阶段4；docs v8.0/v22.0",
        "status": "后续阶段", "blocking": False,
        "evidence": [
            "tasks.md T4-1..T4-4、T4-9 全部 unchecked；无 B1–B4/回滚演练证据"
        ],
        "gaps": ["自举环未闭合；回滚脚本未实施"],
        "rationale": "阶段4 任务，未开始；方案 PLAN-B 属未来阶段，当前不虚报。"
    },
    {
        "id": "REQ-13", "requirement": "五阶段硬门禁与每阶段四件汇报（不过不进下一阶段；六件事证据/画布截图/测试输出/下阶段计划）",
        "source": "任务书 §四/§六",
        "status": "不合格（阻断）", "blocking": True,
        "evidence": [
            "tasks.md 阶段3 T3-1..15、阶段4 T4-1..9 全部 unchecked",
            "阶段2 纯配置门禁未通过（G4 部分）；阶段0 锁未闭环",
            "阶段3/4 四件汇报（六件事/截图/测试/计划）基本缺失"
        ],
        "gaps": [
            "阶段2 未满足进入阶段3 的门禁；阶段3 禁止启动；阶段4 不可达",
            "各阶段四件汇报未按规范齐备"
        ],
        "rationale": "顺序门禁当前卡在阶段2：纯配置门禁部分未过、阶段3/4 未启动，记不合格（阻断）。"
    },
    {
        "id": "REQ-14", "requirement": "铁律 7 条与禁造假（不写产物代码/不改 GENERATED/不绕校验；禁静态截图/假动画/伪造数据/第二通道/第9字段/跳过测试/口头完成）",
        "source": "任务书 §五 铁律1–7",
        "status": "已验证", "blocking": False,
        "evidence": [
            "复核所引画布/测试均来自真实引擎事件与 pytest 输出；demo 计数器/投递流可追溯",
            "未见伪造运行数据、假动画或静态截图交差；GENERATED 头+哈希由 meta 生成"
        ],
        "gaps": [],
        "rationale": "本轮复核未发现造假行为；锁治理按边界单列，不影响本铁律判定。"
    },
    {
        "id": "REQ-15", "requirement": "阶段3 量化交易域业务语义铺开（100 算子/容器 A–I/池与流契约/linter≥30/CI R1–R7）",
        "source": "任务书 §一.1/§四阶段3；docs v0.7/v0.5",
        "status": "后续阶段", "blocking": False,
        "evidence": [
            "生产配置仅 14 个通用统一体（含 meta.self/term.display）；无 100 算子/容器模板/池生命周期模板/流契约模板",
            "tasks.md T3-1..15 全 unchecked；无 linter≥30 规则库、无 CI R1–R7 全过证据"
        ],
        "gaps": ["阶段3 业务 0/15，尚未开始收编与横向扩展"],
        "rationale": "阶段3 任务，当前未完成；不得以阶段2 演示宣称业务铺开完成。"
    },
    {
        "id": "REQ-16", "requirement": "后续设计文档目标：H1–H25 人工界面完整规格 + 自由设计工作台 v2.0 验收 1–14（不写代码/不读 YAML/不开终端完成创建/配置/测试/生成/审查/发布/回滚/审计/协作）",
        "source": "docs v6.0（H1–H25）、v2.0（验收1–14）、v5.0；spec §11.3",
        "status": "不合格（阻断）", "blocking": True,
        "evidence": [
            "现有工作台为固定 15 体列表 + 单一 rolling_indicator 模板，仅骨架表单/校验/测试/生成/应用",
            "无 H1–H25 Playwright 25/25 走查证据；无 WB v2.0 §11 14 条逐条跑通与录屏"
        ],
        "gaps": [
            "自由拓扑编辑（拖入/移动/连线/8 槽表单/state schema/延时环检测）未实现",
            "diff 审查/发布向导/回滚审计时间线/评论协作/AI 面板/命令面板/底部面板/状态栏未实现",
            "不得以监控面板/协议视图冒充完整设计器"
        ],
        "rationale": "用户明确“后就只能配置，不再手写代码”，完整配置工作台是阶段3 前置；当前仅骨架，记不合格（阻断）。"
    },
    {
        "id": "REQ-17", "requirement": "纯配置可延伸门禁（新增业务体/算子/池/回测只能经配置与界面；meta 生成可执行代码并被运行期加载；界面完成编辑→校验→测试→生成→应用；新算子端到端跑通、核心零改动、重生成一致）",
        "source": "用户 2026-12-19 指示 + 任务书 §二.1/§二.2/§三/§四阶段3",
        "status": "不合格（阻断）", "blocking": True,
        "evidence": [
            "G1 CLI 写入口、G2 界面闭环、G3 可执行产物、G5 端到端新算子、G6 重生成一致/下一事务生效：reviewer 独立复跑确认成立",
            "demo probe.rsi14：validate→测试17输出→生成 .py→hot_sync→20 根 BarEvent→factor.rsi14→画布卡片；evidence 15/15、C1–C6 全 true",
            "engine git status/diff 空；6 引擎源文件哈希与 lead 日志一致"
        ],
        "gaps": [
            "G4 运行期加载生成产物未完整满足：12 业务体仅 factor_calc(1/12) 由生成代码实现，11 体仍回落手写 operators.factory；operators.py 1277 行/15 schemas 未变",
            "探针 blocker 仅判定 all_business_depend_on_handwritten==false，未校验生成化覆盖率与运行期实际加载生成产物，口径弱于 §13.2 判据4",
            "§13.2 要求六项必须同时满足、缺一即阻断；判据4 部分未过 → 门禁未通过，NC-12 不能关闭"
        ],
        "rationale": "R7 消除了 R6 五项阻断中的 G1/G2/G3/G5/G6；但 G4 生成化覆盖不足、探针判定偏弱，纯配置门禁尚未成立，记不合格（阻断）。"
    },
]

stage_ledger = [
    {
        "stage": "STAGE-0", "name": "阶段 0 · 纲与结界",
        "status": "不合格（前置未闭环）",
        "gates": [
            {"gate": "文档/约束基线", "status": "部分", "note": "约束总表声称 128 条、表内可解析数据行 108，差额未补齐（NC-10）"},
            {"gate": "三结界可拦", "status": "通过", "note": "故意违规 37/色身17/环境18 测试全过；cli check rules=[]"},
            {"gate": "结界锁定", "status": "未通过", "note": "lock.py status exit=1 / LOCK_MISMATCH 11 项；审批 pending、未 seal"}
        ],
        "four_reports": {"six_things": "部分（结界测试证据，无阶段0 六件事归档）", "canvas_screenshot": "无阶段0 专属画布截图", "test_output": "37/17/18/12 套件通过", "next_plan": "待人类终审后两名互异非作者人类签署→重封→重跑门禁"},
        "evidence": ["raw/lock-status.log", "raw/cli-check.json", "raw/loc.log"],
        "gaps": ["阶段0 上锁/重封未闭环；约束总表差额未修清"]
    },
    {
        "stage": "STAGE-1", "name": "阶段 1 · 纵向打通",
        "status": "仅手写演示，不可延伸",
        "gates": [
            {"gate": "C1–C6 六条标准", "status": "时点通过/当前锁未过", "note": "3 体端到端 MA20、快照回放；当前用锁校验 exit1，引擎零改动须复验"},
            {"gate": "配置驱动可执行产物", "status": "未通过", "note": "tick_source/factor_calc/sink.factor 经手写 registry；仅 factor_calc 本轮迁生成实现"}
        ],
        "four_reports": {"six_things": "C1–C6 测试 18 passed", "canvas_screenshot": "阶段1 画布证据散见 stage2 目录", "test_output": "test_stage1_vertical 等通过", "next_plan": "随阶段2 门禁复验"},
        "evidence": ["v2/tests/test_stage1_vertical.py", "tasks.md 阶段1 退出说明"],
        "gaps": ["不能证明后续纯配置能造 100 算子/池/回测"]
    },
    {
        "stage": "STAGE-2", "name": "阶段 2 · 协议全空间 + 语义完备",
        "status": "暂扣 / 不合格（未满足恢复条件）",
        "gates": [
            {"gate": "协议全空间 32 形态", "status": "通过", "note": "test_stage2_fullspace 75 passed；30 合法/2 非法"},
            {"gate": "15 语义 + 10 场景", "status": "部分", "note": "S9 链式反压上游 0/0；S11/S12/S15 仅弱断言"},
            {"gate": "删除检验 13", "status": "通过", "note": "test_stage2_delete 13 passed"},
            {"gate": "纯配置可延伸门禁 REQ-17", "status": "未通过", "note": "G4 生成化 1/12、11 体回落手写 factory；探针口径弱于 §13.2"},
            {"gate": "meta/engine diff=0", "status": "通过", "note": "engine git status/diff 空；meta 607 行≤660"}
        ],
        "four_reports": {"six_things": "14/14 绿卡 + demo probe C1–C6", "canvas_screenshot": "01–04 截图（pure-config-rsi14-20261219）", "test_output": "全量 493 passed", "next_plan": "G4 补齐生成化覆盖、探针判据对齐 §13.2 后，再提请阶段2 恢复终审"},
        "evidence": ["raw/pytest-full.log", "raw/probe-rerun.log", "v2/evidence/stage2/pure-config-rsi14-20261219/"],
        "gaps": ["S9 链式反压语义未命中；纯配置门禁 G4 未完整满足；NC-12 未关闭"]
    },
    {
        "stage": "STAGE-3", "name": "阶段 3 · 业务铺开（纯配置）",
        "status": "禁止启动（被 REQ-17 / NC-12 阻断）",
        "gates": [
            {"gate": "T3-1 代码分类审计", "status": "未开始", "note": "tasks.md unchecked"},
            {"gate": "T3-2/3 收编手写统一体/算子", "status": "未开始", "note": "11 业务体仍回落手写 registry"},
            {"gate": "T3-5 100 算子模板 / T3-6 容器 A-I / T3-7 池生命周期 / T3-8 流契约 / T3-9 配置线", "status": "未开始", "note": "无对应模板与配置"},
            {"gate": "T3-10 linter≥30 / T3-11 策略模板 / T3-12 装配收编", "status": "未开始", "note": "无规则库与装配编译器证据"},
            {"gate": "T3-13 全量回归 / T3-14 手写归属纲+测试 / T3-15 CI R1–R7", "status": "未开始", "note": "无 CI R1–R7 全过证据"}
        ],
        "four_reports": {"six_things": "无阶段3 六件事归档", "canvas_screenshot": "无阶段3 画布", "test_output": "无阶段3 套件", "next_plan": "阶段2 门禁通过且 G4 补齐后，方可 T3-1"},
        "evidence": ["tasks.md T3-1..T3-15 全部 unchecked"],
        "gaps": ["阶段3 业务 0/15；前置纯配置门禁未通过"]
    },
    {
        "stage": "STAGE-4", "name": "阶段 4 · 自举与收口",
        "status": "未开始（更不可达）",
        "gates": [
            {"gate": "T4-1 种子生成 L1 / T4-2 L1 生成 L1′", "status": "未开始", "note": "无 B1/B2 证据"},
            {"gate": "T4-3 N≥20 行为等价 / T4-4 schema 自描述", "status": "未开始", "note": "无 B3/B4 证据"},
            {"gate": "T4-5/6/7 四入口同源 / T4-8 管线门禁 / T4-9 自举回滚 B6", "status": "未开始", "note": "无四入口同哈希与回滚演练"}
        ],
        "four_reports": {"six_things": "无", "canvas_screenshot": "无", "test_output": "无", "next_plan": "阶段3 收口后再启动阶段4"},
        "evidence": ["tasks.md T4-1..T4-9 全部 unchecked"],
        "gaps": ["自举环未闭合；四入口同源与回滚未实施"]
    },
]

nc_ledger = [
    {"id": "NC-01", "title": "人工界面完整度 H1–H25 未实现", "severity": "P2（阶段3 前置）", "r6_status": "后续设计（部分缺口）", "current_status": "partial",
     "evidence": ["现有工作台仅固定列表 + 单模板骨架；无自由拓扑/向导/撤销/审查/发布/审计/协作"],
     "gaps": ["H1–H25 25 条 Playwright 走查与截图未做"], "plan_review": "按 PLAN-H-UI 三批补齐；不得以监控面板/协议视图冒充设计器。"},
    {"id": "NC-02", "title": "自由设计工作台 v2.0 验收 1–14 未实现", "severity": "P2（阶段3 前置）", "r6_status": "后续设计（部分缺口）", "current_status": "partial",
     "evidence": ["无空白起步/拖拽连线/编辑统一体事件流 state 函数定时的自由拓扑编辑"],
     "gaps": ["WB v2.0 §11 14 条逐条跑通与录屏未做"], "plan_review": "按 PLAN-WB 先交付编辑数据模型与持久化，再接校验 linter/编译产物面板。"},
    {"id": "NC-03", "title": "派生约束 L9 最小自锁基线 ≤200 行信任根缺失", "severity": "P1", "r6_status": "PLAN-L9 通过（待落地复验）", "current_status": "open",
     "evidence": ["lock.py 仍 557 行；v2/tests/test_lock_trust_root.py 不存在"],
     "gaps": ["≤200 行只读信任根模块与行数预算/篡改/缺失审批测试未落地"], "plan_review": "PLAN-L9 落地后跑 pytest 入口 + loc + 锁哈希不变复验。"},
    {"id": "NC-04", "title": "派生约束 K5 软约束、M8 ResourceProtocol 未完整验证", "severity": "P1", "r6_status": "PLAN-K5/M8 通过（待落地复验）", "current_status": "open",
     "evidence": ["loader.py 仍 key→fn 映射；RESOURCE_SCHEMAS 仅 provides/params；test_k5_soft_warning.py / test_resource_protocol.py 不存在"],
     "gaps": ["K5 复合度告警路径；M8 八字段 + selfTest/describe 协议测试未落地"], "plan_review": "PLAN-K5/PLAN-M8 落地后按入口复验。"},
    {"id": "NC-05", "title": "派生约束 A1–A6 演化/版本/审计未覆盖", "severity": "P1", "r6_status": "PLAN-A 通过（后续）", "current_status": "open",
     "evidence": ["无生命周期状态机 API/变更记录/回滚演练/migration 拒绝恢复测试/全链路审计时间线"],
     "gaps": ["A1–A6 实现与双路径（API+界面）验收未做"], "plan_review": "随设计器/发布阶段补生命周期模块与审计链；不得以审批 pending 代替实现。"},
    {"id": "NC-06", "title": "B1–B6 自举与阶段4 未到期但需保留路线", "severity": "P2", "r6_status": "PLAN-B 通过（后续）", "current_status": "open",
     "evidence": ["T4-1..4/9 unchecked；无 B1–B4/回滚证据"],
     "gaps": ["自举环与回滚演练未实施"], "plan_review": "阶段4 按 B1→B2→B3(N≥20)→B4→B6 实施并出独立裁决。"},
    {"id": "NC-07", "title": "T2/T3 测试五层能力 / 先测后开发证据不足", "severity": "P2", "r6_status": "PLAN-T2/T3 通过（待落地复验）", "current_status": "open",
     "evidence": ["v2/evidence/test-layers/ 不存在；v2/tools/test_layers_report.py 不存在"],
     "gaps": ["L1–L5 分层报告与先测后开发时间戳留档未落地"], "plan_review": "PLAN-T2 定义五层判据打标出报告；PLAN-T3 留先写测试记录与时间戳。"},
    {"id": "NC-08", "title": "阶段0 G6 锁治理仍待人类终审（边界事实）", "severity": "P1（边界）", "r6_status": "PLAN-G6 通过（owner 人类）", "current_status": "open",
     "evidence": ["lock.py status exit=1 / LOCK_MISMATCH 11 项；seal.lock sha 6c42de22…ac22890 未变；PENDING-APPROVALS sha 3acc7e6b…0deaf5；三审批 pending、无 approvers/signer"],
     "gaps": ["设计阶段锁未重封；AI 不代签、不执行 seal"], "plan_review": "人类终审后两名互异非作者人类签署→重封→重跑 pytest/故意违规/status。"},
    {"id": "NC-09", "title": "旧审核包（r3 及以前）缺审核结构/进度/缺口/封存", "severity": "P0（流程，已替代）", "r6_status": "PACKAGE-R4 通过", "current_status": "closed",
     "evidence": ["R4 起审核包已含需求逐条/进度/NC/封存备份；旧包仅历史留存"],
     "gaps": [], "plan_review": "保持旧包历史留存，不再作为主审核包。"},
    {"id": "NC-10", "title": "文档一致性：约束总表声称 128 条、表内可解析数据行 108（差额未清）", "severity": "P1", "r6_status": "PLAN-DOC-01 通过（待落地复验）", "current_status": "open",
     "evidence": ["2-约束总表.md 顶部声明 128；12 组表格正则数据行 108；缺行未在表内"],
     "gaps": ["29（按口径）差额未判定漏排还是算术错误；无“解析行数=声明值”自动计数测试"], "plan_review": "PLAN-DOC-01：补回漏排行并给出处，或修汇总计数并加计数校验测试。"},
    {"id": "NC-11", "title": "r4 审核包因果倒置（派生条目/H/WB 被当需求矩阵）", "severity": "P0（流程，已修正）", "r6_status": "已被 R6 超期重判：层级纠正成立", "current_status": "closed",
     "evidence": ["R5 重构需求源/阶段门禁/派生台账；spec §12 固化需求层级与规范顺序"],
     "gaps": [], "plan_review": "保持派生条目挂父需求、不与需求源混列。"},
    {"id": "NC-12", "title": "纯配置可延伸链断裂：界面/产物/运行期/端到端", "severity": "P0 阻断（阶段3 禁止启动）", "r6_status": "待 reviewer 复核（VERDICT-50）", "current_status": "partial",
     "evidence": [
         "已关闭：G1 CLI 写入口、G2 界面闭环、G3 可执行产物、G5 新算子端到端、G6 重生成一致/下一事务生效（reviewer 独立复跑确认）",
         "未关闭：G4 运行期生成化仅 1/12（factor_calc 独立生成），11 业务体仍回落手写 operators.factory；operators.py 1277 行/15 schemas",
         "探针 blocker 仅判 all_business_depend_on_handwritten==false，未覆盖生成化覆盖率与运行期实际加载生成产物，口径弱于 §13.2 判据4"
     ],
     "gaps": ["G4 未完整满足；按 §13.2 缺一即阻断，门禁未通过，NC-12 不得关闭"],
     "plan_review": "补齐生成化覆盖（更多业务体由生成产物运行期加载、不回落手写 factory），探针判据对齐 §13.2 全部六条，复验全绿后再提请阶段2 恢复。"},
    {"id": "NC-13", "title": "R5 复核未验证纯配置可延伸/界面可配置，错给阶段2 通过", "severity": "P0（审核流程）", "r6_status": "待 reviewer 复核（VERDICT-50）", "current_status": "closed",
     "evidence": ["审核教训已固化入 spec §12/§13：每轮必须跑只读探针确认 UI 可写/产物可执行/运行期不依赖新增手写源码"],
     "gaps": ["门禁本身仍开放，由 NC-12 承接"], "plan_review": "本 NC 作为流程发现关闭；阶段门禁恢复以 NC-12 关闭为准。"},
]

verdict = {
    "reviewed_at": REVIEWED_AT,
    "reviewer": "固定审核工程师（AI，非人类审批人；不代签、不填审批人）",
    "stage2_recovery": "no",
    "stage3_start": "no",
    "final_acceptance": "no",
    "verdict": "阶段 2 仍不合格 / 未满足恢复条件；阶段 3 禁止启动；最终验收未达成。R6 五项阻断中 G1/G2/G3/G5/G6 已由真实实现消除并经 reviewer 独立复跑确认；G4 运行期生成化仅 1/12，11 体仍回落手写 operators.factory，§13.2 判据4 未完整满足；探针 blocker 口径弱于规范，不足以关闭 NC-12。阶段3 业务 0/15、阶段4 未开始；NC-03/04/05/06/07/08/10 及 OPEN-01/02/LIMIT-01 未闭合。",
    "blocking_items": [
        "REQ-17 / NC-12：纯配置门禁 G4 生成化覆盖不足，运行期业务实现未主要来自生成产物",
        "REQ-16：H1–H25 / 自由工作台 v2.0 完整配置设计器未实现（阶段3 前置）",
        "REQ-13：五阶段顺序门禁卡在阶段2，阶段3/4 未启动",
        "REQ-15：阶段3 量化业务 0/15 未铺开"
    ],
    "open_items": [
        "NC-03 L9 ≤200 行信任根与测试未落地",
        "NC-04 K5 软约束告警 / M8 ResourceProtocol 八字段测试未落地",
        "NC-05 A1–A6 生命周期/版本/审计链未实现",
        "NC-06 B1–B6 自举与回滚（阶段4）未开始",
        "NC-07 L1–L5 测试分层报告工具/目录与先测后开发留档未落地",
        "NC-08 锁治理待人类终审：exit1/MISMATCH 11 项，审批 pending、approvers=[]，未 seal",
        "NC-10 约束总表 128 vs 108 差额未修清",
        "OPEN-01 NC-03/04/07 验收测试与工具未落地（同 NC-03/04/07）",
        "OPEN-02 阶段3 0/15、阶段4 未开始",
        "LIMIT-01 任务书全文不在工作树，判定以工作树 spec/4-审核规范/历史裁决口径为准"
    ],
    "key_sha256": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-51": "d999e242b794c41fb185ca458559311e60052920c11ad84283c62339722008cd",
        "probe-result-r7.json": "09694496c331dea52cca460eedfb1d503c1f911d10157a5c61d19ad7a7472a7d"
    },
    "reproduced": {
        "probe": "exit=0, pure_config_ready=true, blockers=[]（复生产物与 lead 原件逐字节一致后已还原）",
        "pytest": "493 passed in 101.15s",
        "loc": "engine 332 / meta 607≤660 / seed 157 / formation 286 / body_form 104 / stub 27",
        "cli_check": "ok=true, rules=[], problems=[], operator_layer ok checked=14",
        "cli_verify": "ok=true, mismatches=[]",
        "lock_status": "exit=1 / LOCK_MISMATCH 11 项",
        "engine_git": "status 空 / diff --stat HEAD 空",
        "operators": "1277 行 / RESOURCE_SCHEMAS 15 项；生产 .generated.py 14 个全部 compile、内部哈希 14/14 一致",
        "demo": "evidence 15/15、gate_passed=true、verify_mismatches=[]；e2e ok、console/page=[]；demo artifacts 15 个 .py"
    }
}

for name, obj in [("requirements-ledger.json", requirements), ("stage-ledger.json", stage_ledger),
                  ("nc-ledger.json", nc_ledger), ("verdict.json", verdict)]:
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# 统计
from collections import Counter
cnt = Counter(r["status"] for r in requirements)
print("requirements total:", len(requirements), "by_status:", dict(cnt))
print("nc:", Counter(n["current_status"] for n in nc_ledger))
print("written to:", OUT)
