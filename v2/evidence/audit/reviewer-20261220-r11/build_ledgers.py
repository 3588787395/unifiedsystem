# -*- coding: utf-8 -*-
"""VERDICT-53 台账构建：17 需求源 / 阶段 0–4 / NC-01–13 / 裁决 / 进度。
独立复核基线：2026-12-20，reviewer-20261220-r11。结论以本轮实测为准。
"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
OUT = ROOT / "v2/evidence/audit/reviewer-20261220-r11"
OUT.mkdir(parents=True, exist_ok=True)

# ---------- 17 条需求源 ----------
requirements = [
    {
        "id": "REQ-01",
        "goal": "活系统最终验收（任务书 §〇）",
        "source": "任务书 §〇 你的角色与本轮目标",
        "status": "部分",
        "blocking": True,
        "evidence": [
            "pytest 528 passed（raw/pytest-full.log，exit 0）",
            "v2/config 14 体 / 18 流；真实 Chromium 走查 H1–H25 25/25、WB 14/14、VIZ 4/4（raw/H-WB-walkthrough.json）",
            "阶段3 模板 100/100 编译但未部署到活运行；阶段4 自举为进程内计算",
        ],
        "gaps": [
            "阶段3 业务统一体未在活引擎运行；阶段4 自举/回滚未真正演练",
            "锁治理 exit1 / 12 项 MISMATCH，seal 未执行，审批 pending",
        ],
        "rationale": "可启动、画布可见、测试全绿的演示层成立；但可延伸业务闭环与最终收口未达成，最终验收未达成。",
    },
    {
        "id": "REQ-02",
        "goal": "唯一实体架构（任务书 §〇/§二；v7.0）",
        "source": "任务书 §〇/§二；docs v7.0/v10.0/v17.0",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "独立运行期核查：12 个业务体全部由 v2gen_ 生成模块加载（raw/g4-runtime-check.json：loaded_generated=12/12，legacy_runtime=[]）",
            "14 个 .generated.py 全部 compile 通过、内部哈希 14/14 一致；.generated.txt 保留 JSON 描述符",
            "engine git status/diff 为空（零改动）",
        ],
        "gaps": [
            "meta.self、term.display 两个常驻体的 .generated.py 仍包裹 operators.factory（非独立生成实现）",
            "100 个阶段3 模板未作为运行体部署；唯一实体架构在业务铺开层未闭合",
        ],
        "rationale": "R7 的“只依赖手写注册表”已消除大半；常驻内核与已部署业务之间的生成边界仍需显式收口。",
    },
    {
        "id": "REQ-03",
        "goal": "手写核心常数与不写产物代码（任务书 §二/§三/§五）",
        "source": "任务书 §二.1/§三 速查表/§五.1",
        "status": "已验证",
        "blocking": False,
        "evidence": [
            "loc 实测：engine 332 / meta 637≤660 / seed 157≤800 / formation 286≤300 / body_form 104≤200 / stub 27≤100（raw/loc.log）",
            "产物带 GENERATED 头＋sha256 自校验哈希；loader 篡改拒绝（KeyError）",
            "未发现手改 GENERATED 产物或绕校验生成",
        ],
        "gaps": [
            "operators.py 1277 行 / 15 个 RESOURCE_SCHEMAS 作为兼容回落仍保留（业务运行期已不加载）",
        ],
        "rationale": "行数上限与产物哈希纪律实测达标；legacy 回落留存为技术债，不计入阻断。",
    },
    {
        "id": "REQ-04",
        "goal": "三结界与结界锁定（任务书 §二.2/§三/§四/§五.2）",
        "source": "任务书 §二.2/§三/§四阶段0/§五.2",
        "status": "部分",
        "blocking": True,
        "evidence": [
            "阵法/色身/环境违规测试随全量 528 passed 通过；cli check ok=true, problems=[]",
            "R1–R16 规则条与 32 形态在协议汽泡真实绘制（raw/VIZ-boundary-protocol.png）",
        ],
        "gaps": [
            "lock.py status exit 1，LOCK_MISMATCH 12 项（raw/lock-status.log）；seal.lock.json 未重封",
            "PENDING-APPROVALS 三张审批单 pending、approvers=[]、无 signer；未执行 seal、未伪造审批",
        ],
        "rationale": "校验结界成立，但阶段0“上锁”治理未闭环；不得声称锁定完成。",
    },
    {
        "id": "REQ-05",
        "goal": "8 字段、R1–R16 协议与生成流（任务书 §三；v10.0/v17.0）",
        "source": "任务书 §三 速查表；docs v10.0/v11.0/v17.0/v21.0",
        "status": "已验证",
        "blocking": False,
        "evidence": [
            "test_stage2_fullspace / test_anomaly_rules 等随 528 passed；30 合法形态往返、F00/F16 非法被拒并报规则号",
            "loader 重生成哈希一致；cli verify mismatches=[]",
        ],
        "gaps": [],
        "rationale": "协议字段、规则条、形态表与生成流实测达标。",
    },
    {
        "id": "REQ-06",
        "goal": "事件/状态/快照/延迟/定时确定性（任务书 §三；v11.0/v19.0/v22.0）",
        "source": "任务书 §三；docs v11.0/v19.0/v22.0",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "test_backpressure_s9（13 用例）、test_stage2_delay_feedback（34）、快照/回放/定时测试随 528 passed",
            "evolution LifecycleStore 支持快照/恢复/版本切换",
        ],
        "gaps": [
            "S9 背压用例断言强度偏弱；回放字节一致与定时序列两次一致的强断言覆盖不足",
        ],
        "rationale": "确定性骨架成立；背压与回放的强等价证据需补强。",
    },
    {
        "id": "REQ-07",
        "goal": "可视化即开发（任务书 §三/§五.3/§五.7；v24.0）",
        "source": "任务书 §三/§五.3/§五.7；docs v17.0/v24.0",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "工作台闭环：校验/保存/删除/Definition/edge/refactor/DSL 导入均有 HTTP 路由并在真实浏览器走查通过（test_r9_ui_backend/test_designer_api/test_boundary_visual_sync 33 passed）",
            "terminal 源码无 yaml/load_config/meta 引用（test_terminal_contract 4 用例），只画元统一体下发图元",
            "三层结界 + 汽泡外红色被拦 + 协议全屏层由 boundary.py 真实派生",
        ],
        "gaps": [
            "“配置变更→画布 <25ms”未在独立走查中测量；进度红绿由系统计算的口径部分依赖前端",
            "完整人工界面深度并入 REQ-16 逐项核查",
        ],
        "rationale": "只读面板已纠正为可闭环工作台；性能与时延口径仍需实测固化。",
    },
    {
        "id": "REQ-08",
        "goal": "完成六件事判据（任务书 §二.3/§三）",
        "source": "任务书 §二.3/§三 快查表",
        "status": "已验证",
        "blocking": False,
        "evidence": [
            "14 体六件事证据归档；删除检验随 528 passed；rsi14 演示六件事 15/15",
        ],
        "gaps": [],
        "rationale": "完成度以产物/哈希/测试/端到端/快照/删除六件事为准，已落地。",
    },
    {
        "id": "REQ-09",
        "goal": "测试统一体与先测后开发（任务书 §五.5/§三）",
        "source": "任务书 §三/§五.5；docs v20.0/v22.0",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "L1–L5 五层报告落盘：L1 6 / L2 3 / L3 6 / L4 23 / L5 3，unclassified=[]（raw/layers.log、test-layers/report.json）",
            "test-first 台账 38 条（测试 sha256 + mtime_ns）",
        ],
        "gaps": [
            "先测后开发 mtime 顺序仅留档，未由 CI 门禁机器强制；提交工作流未挂校验",
            "committed CI 用 unittest discover 实际跑 0 测试（测试为 pytest-only）",
        ],
        "rationale": "五层测试报告与先测留档已补齐；门禁强制与测试协议口径仍有缺口。",
    },
    {
        "id": "REQ-10",
        "goal": "配置干预事务与 AI 协作防错（任务书 §五.6；v15.0/v25.0）",
        "source": "任务书 §五.6；docs v15.0/v21.0/v25.0",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "ConfigChange 事务在下一事务生效（test_pure_config_workbench 等）",
            "evolution 审计链（hash chain）、A1 状态机、A2 变更记录、A5 回滚、A6 schema 闸门实现（test_evolution_lifecycle 5 用例）",
            "AI 建议/拒绝/采纳走校验管线，未发现第二数据通道或第 9 字段",
        ],
        "gaps": [
            "多角色审计历史的持久化与并发深度未单独验证",
        ],
        "rationale": "防错管线与审计链骨架成立；持久化深度待补。",
    },
    {
        "id": "REQ-11",
        "goal": "四入口同配置同哈希（任务书 §四阶段4；v7.0）",
        "source": "任务书 §四阶段4；docs v7.0 §6.2",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "stage4/T4-5-8-four-entry.json：CLI/API/AI/UI 四入口 digest 一致（unique=1）；UI 路径经真实 Chromium",
            "test_stage3_stage4_growth 5 用例通过",
        ],
        "gaps": [
            "四入口哈希一致基于同一 payload 串行计算，未做跨入口独立重生成比对",
            "四入口未在阶段4 收口门禁下正式验收",
        ],
        "rationale": "四入口同管线证据存在；等价强度与收口验收不足。",
    },
    {
        "id": "REQ-12",
        "goal": "自举 B1–B4 与收口回滚（任务书 §四阶段4；v8.0/v22.0）",
        "source": "任务书 §四阶段4；docs v8.0/v22.0",
        "status": "部分",
        "blocking": True,
        "evidence": [
            "bootstrap.json：B1 种子→L1 14 体、B2 L1→L1'、B3 N=20 配置 digest 唯一=1、B4 schema 自校验；engine_participates=false",
            "B6 回滚仅在 LifecycleStore 临时目录做状态迁移演练",
        ],
        "gaps": [
            "B3 的 20 个 digest 为重复读取同一配置的稳定性，不是从生成产物独立再生的行为等价",
            "无独立自举环（种子→生成→再生成→可回种子）的端到端演练；回滚脚本未对真实产物树恢复验证",
        ],
        "rationale": "自举四项有进程内计算结果，但等价口径弱、回滚未实测，不能判定阶段4 达成。",
    },
    {
        "id": "REQ-13",
        "goal": "五阶段硬门禁与每阶段四件汇报（任务书 §四/§六）",
        "source": "任务书 §四/§六",
        "status": "不合格（阻断）",
        "blocking": True,
        "evidence": [
            "tasks.md T3-1..15 / T4-1..9 全部勾选，但阶段3 证据为编译/计划层，阶段4 证据为进程内计算",
            "锁门禁 exit1/12 MISMATCH；verify_artifacts --all exit 1（definitions/business.default 校验未过）",
        ],
        "gaps": [
            "阶段3 活运行业务 0/100；阶段4 未真正收口；每阶段四件汇报（命令/六件事/截图/测试/计划）未逐阶段在门禁下齐备归档",
        ],
        "rationale": "门禁顺序被勾选与自述部分替代；硬门禁未过，阶段3/4 不得视为通过。",
    },
    {
        "id": "REQ-14",
        "goal": "铁律 7 条与禁造假（任务书 §五）",
        "source": "任务书 §五 铁律1–7",
        "status": "已验证",
        "blocking": False,
        "evidence": [
            "本轮独立复跑：探针/测试/loc/CLI/锁/浏览器走查均为真实运行产物；未发现测试桩、硬编码数据、只读面板冒充、假动画或伪造运行数据",
            "ui/ 为纯派生几何可视化，不含业务算子规则",
        ],
        "gaps": [
            "verify_artifacts 对 definitions 库报红（见 REQ-13/NC 清单），属定义库缺陷，不属造假",
        ],
        "rationale": "未见伪造运行数据；铁律执行记录成立。",
    },
    {
        "id": "REQ-15",
        "goal": "背景业务语义：量化交易域（任务书 §一；v0.7/v0.5）",
        "source": "任务书 §一.1/§四阶段3；docs v0.7/v0.5",
        "status": "部分",
        "blocking": True,
        "evidence": [
            "100 算子模板全部 render_artifact + compile 通过、100 个互不相同代码 sha256（stage3/T3-5-11-templates.json，本轮内存复算一致）",
            "9 容器 / 6 流契约 / 3 配置线 / 4 策略 / 30 linter 规则 / 5 注入探针全部命中",
        ],
        "gaps": [
            "100 模板均为编译/计划验证，未部署为活运行体（活配置仅 14 体）；无模板端到端真实数据流证据",
            "CI R1–R7 未在托管环境真实跑绿；committed CI 测试发现 0 用例；定义库 verify 报红",
            "T3-1/T3-2/T3-3/T3-4 手写统一体/算子/UI 收编，缺运行期“删除手写后业务仍跑”的对照证据",
        ],
        "rationale": "阶段3 业务铺开停留在模板与计划层，未完成活系统业务交付。",
    },
    {
        "id": "REQ-16",
        "goal": "H1–H25 与自由设计工作台 v2.0 验收 1–14",
        "source": "docs v6.0（H1–H25）、v2.0（验收1–14）、v5.0；spec §11.3",
        "status": "部分",
        "blocking": False,
        "evidence": [
            "独立 Chromium 走查：H 25/25、WB 14/14、VIZ 4/4，console/page error=[]（raw/H-WB-walkthrough.json、raw/walkthrough-indep.log）",
            "后端路由覆盖 validate/body/delete/test/apply/publish/rollback/definitions/edge/refactor/collab/artifact/dsl/expr/autofix/ai_propose",
        ],
        "gaps": [
            "协作、AI 辅助、命令面板、撤销/重做等项的后端持久化/并发深度未单独验证；走查为单次会话动作",
            "未与完整设计文档逐条语义比对（部分交互可能为前端示意）",
        ],
        "rationale": "界面动作广度已通过独立浏览器复现；后端深度与语义符合性待补。",
    },
    {
        "id": "REQ-17",
        "goal": "纯配置可延伸门禁（阶段2→3 硬门禁）",
        "source": "用户 2026-12-19 指示 + 任务书 §二.1/§二.2/§三/§四阶段3",
        "status": "部分",
        "blocking": True,
        "evidence": [
            "R8 探针复跑 exit=0、pure_config_ready=true、blockers=[]；探针产物与 lead 原件逐字节一致后已还原",
            "独立运行期核查 12/12 业务体由生成模块加载，无 legacy 运行期回落；G1/G2/G3/G5/G6 有真实实现与浏览器证据",
            "rsi14 演示：新增配置→结界→生成→六件事→画布可见，engine/meta/core diff=0",
        ],
        "gaps": [
            "探针 G4 分类以源码是否 import factory 为据，未校验运行期实际加载生成产物（本轮已用 g4-runtime-check 补强）",
            "两个常驻体仍走 factory 包裹；定义库 verify 报红；阶段3 模板未活部署；治理锁未封",
        ],
        "rationale": "纯配置门禁在当前 14 体活系统上技术绿灯，但外围缺陷与治理未闭环，不能据此宣布阶段2 恢复/阶段3 启动。",
    },
]

# ---------- 阶段 0–4 ----------
stages = [
    {
        "stage": "STAGE-0",
        "gates": ["文档/约束/锁落地", "三结界可拦", "上锁须 diff+理由+影响面书面批准"],
        "four_reports": {"six_things": "缺阶段0 独立归档", "canvas_screenshot": "无", "test_output": "528 passed（治理族测试随全量）", "next_plan": "锁重封 + 审批闭环"},
        "status": "部分",
        "evidence": ["阵法/色身/环境违规测试通过；cli check problems=[]", "lock status exit1 / 12 MISMATCH；审批 pending approvers=[]"],
        "gaps": ["阶段0 锁定治理未闭环；四件汇报未独立归档"],
    },
    {
        "stage": "STAGE-1",
        "gates": ["等价 3 体", "六件事证据", "删除检验"],
        "four_reports": {"six_things": "14 体六件事归档", "canvas_screenshot": "VIZ 截图", "test_output": "528 passed", "next_plan": "进入阶段2"},
        "status": "部分",
        "evidence": ["test_stage1_vertical 18 用例通过；产物哈希一致", "legacy operators.py 回落留存"],
        "gaps": ["等价性对照（独立实现 vs 手写）证据不足"],
    },
    {
        "stage": "STAGE-2",
        "gates": ["15 语义/10 场景", "6 体由元生成", "删除检验", "纯配置门禁 G1–G6", "引擎/元 diff=0"],
        "four_reports": {"six_things": "14/14 绿卡", "canvas_screenshot": "VIZ-boundary-*.png", "test_output": "528 passed；探针 pure_config_ready=true", "next_plan": "阶段3 前置收口"},
        "status": "部分",
        "evidence": ["探针复跑绿灯；12/12 业务体运行期生成加载；engine diff 空；工作台浏览器闭环", "cli verify mismatches=[]"],
        "gaps": ["治理锁 exit1/12 MISMATCH 未重封；定义库 verify 报红；常驻体 factory 包裹；阶段2 不能正式恢复"],
    },
    {
        "stage": "STAGE-3",
        "gates": ["100 算子/容器/池/流契约", "linter≥30", "策略 4 类", "CI R1–R7", "全量回归"],
        "four_reports": {"six_things": "模板编译级，无活运行六件事", "canvas_screenshot": "无模板业务画布", "test_output": "100 模板编译 + growth 5 用例", "next_plan": "模板部署为活运行体并回归"},
        "status": "未完成（部分证据）",
        "evidence": ["100/100 模板编译、100 独立哈希；9 容器/6 流/3 线/4 策略/30 规则/5 探针命中", "test_stage3_stage4_growth 5 用例通过"],
        "gaps": ["活运行业务 0/100；CI 未托管跑绿；定义库 verify 报红；手写收编缺运行期对照"],
    },
    {
        "stage": "STAGE-4",
        "gates": ["B1–B4 自举", "四入口同哈希", "管线门禁阻断", "回滚演练", "引擎不参与自举"],
        "four_reports": {"six_things": "进程内自举计算", "canvas_screenshot": "无自举环截图", "test_output": "growth 5 用例", "next_plan": "独立自举环 + 真实回滚恢复"},
        "status": "未完成（部分证据）",
        "evidence": ["B1–B4 进程内计算；四入口 digest unique=1；engine_participates=false", "B6 仅临时目录状态迁移"],
        "gaps": ["B3 等价为同配置复读稳定性；无独立再生行为等价；回滚未对真实产物树演练；管线门禁未在 CI 阻断"],
    },
]

# ---------- NC-01–13 ----------
ncs = [
    {"id": "NC-01", "title": "H1–H25 人工界面完整规格未实现", "severity": "P1", "r6_status": "open", "current_status": "partial",
     "evidence": ["独立 Chromium H 25/25 通过；后端路由齐备", "部分项后端持久化/并发深度未验证"],
     "gaps": ["协作/AI/面板/撤销重做深度；与设计文档逐条语义比对"], "plan_review": "补后端深度测试与设计文档逐条映射，不得把前端动作勾选当完成。"},
    {"id": "NC-02", "title": "自由设计工作台 v2.0 验收 1–14 未实现", "severity": "P1", "r6_status": "open", "current_status": "partial",
     "evidence": ["WB 14/14 浏览器走查通过；任意拓扑/容器/子边/删除/DSL/编译计划/观测/回滚审计有路由"],
     "gaps": ["配置期编译器与运行态只读镜像的边界测试不足"], "plan_review": "补镜像只读契约与编译器计划一致性测试。"},
    {"id": "NC-03", "title": "L9 信任根 ≤200 行且测试覆盖", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["lock_trust_root.py 100 行≤200；test_lock_trust_root 4 用例通过（篡改/缺失/审批人/只读）"],
     "gaps": [], "plan_review": "保持信任根边界；lock.py 编排层不纳入信任根。"},
    {"id": "NC-04", "title": "K5/M8 协议测试与软告警", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["test_k5_soft_warning 3 用例、test_resource_protocol 3 用例通过"],
     "gaps": [], "plan_review": "保持协议字段与软告警回归。"},
    {"id": "NC-05", "title": "A1–A6 演化审计/AI 面板/审计链未实现", "severity": "P1", "r6_status": "open", "current_status": "partial",
     "evidence": ["evolution.py 状态机/变更记录/回滚/schema 闸门/哈希链实现；test_evolution_lifecycle 5 用例"],
     "gaps": ["审计历史持久化、多角色/并发审计链未独立验证"], "plan_review": "补持久化审计链与并发写入测试。"},
    {"id": "NC-06", "title": "阶段4 B1–B6 自举/回滚未实现", "severity": "P1", "r6_status": "open", "current_status": "partial",
     "evidence": ["B1–B4 进程内计算；engine_participates=false；B6 临时目录迁移"],
     "gaps": ["B3 非独立再生等价；无真实产物树回滚演练；自举环未端到端"], "plan_review": "构建种子→生成→再生→回种子的独立自举环并留字节/哈希证据。"},
    {"id": "NC-07", "title": "T2/T3 L1–L5 报告与先测后开发留档", "severity": "P2", "r6_status": "open", "current_status": "partial",
     "evidence": ["L1 6/L2 3/L3 6/L4 23/L5 3，unclassified=[]；test-first 38 条"],
     "gaps": ["mtime 顺序未由 CI 强制；CI 测试发现 0 用例（pytest-only）"], "plan_review": "把先测顺序纳入门禁校验，统一 CI 测试协议。"},
    {"id": "NC-08", "title": "G6 人类审批未闭环（程序事实）", "severity": "P0", "r6_status": "open", "current_status": "open",
     "evidence": ["seal.lock.json sha 6c42de22…ac22890；PENDING-APPROVALS 3acc7e6b…0deaf5；三单 pending、approvers=[]、无 signer；未执行 seal"],
     "gaps": ["需人类书面批准后重封；AI 不代签"], "plan_review": "程序事实单列；审批闭环前不得宣布阶段通过或封存。"},
    {"id": "NC-09", "title": "旧包替代与历史包只读", "severity": "P2", "r6_status": "closed", "current_status": "closed",
     "evidence": ["r4/r5/r6/r7 包抽检哈希未变；历史裁决 VERDICT-42–52 复算一致"],
     "gaps": [], "plan_review": "保持历史包只读。"},
    {"id": "NC-10", "title": "约束总表文档差额（128 vs 表内）", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["test_constraint_table_count 2 用例通过：声明 99 = 分组和 99 = 解析数据行 99，唯一 ID 无冲突"],
     "gaps": ["4-审核规范.md 仅同步至 §13.5，缺 §13.6/13.7/13.8（P2 文档回写）"], "plan_review": "回写 R8–R11 规范章节并保持 spec/审核规范双侧一致。"},
    {"id": "NC-11", "title": "r4 因果倒置（需求源 vs 派生约束）", "severity": "P2", "r6_status": "closed", "current_status": "closed",
     "evidence": ["需求源/派生约束分层在 requirements-ledger 保留；规范顺序未再倒置"],
     "gaps": [], "plan_review": "保持分层口径。"},
    {"id": "NC-12", "title": "纯配置链断裂（R6 五项阻断）", "severity": "P0", "r6_status": "blocking", "current_status": "partial",
     "evidence": ["G1 CLI 可写 / G2 界面闭环 / G3 可执行产物 / G5 新算子端到端 / G6 重生成一致与下一事务生效 已由真实实现消除并复核", "G4：12/12 业务体运行期由生成模块加载（独立 g4-runtime-check），探针 pure_config_ready=true", "R7 旧缺口 1/12 已补齐"],
     "gaps": ["常驻 2 体仍 factory 包裹；探针 G4 仅源码口径，未校验运行期加载（已补强但未固化进探针）", "定义库 verify 报红；阶段3 模板未活部署；治理锁未封"],
     "plan_review": "把运行期加载校验纳入探针；收口常驻体边界；修复定义库后再评纯配置门禁关闭。"},
    {"id": "NC-13", "title": "R5 审核失职（流程缺陷）", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["本轮独立复核不沿用 lead 自述；探针/测试/浏览器/哈希均复跑"],
     "gaps": [], "plan_review": "维持固定 reviewer 独立复核流程。"},
]

verdict = {
    "reviewed_at": "2026-12-20",
    "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
    "stage2_recovery": "no",
    "stage3_start": "no",
    "stage4_acceptance": "no",
    "final_acceptance": "no",
    "verdict": "不合格 / 未完成：阶段2 不满足正式恢复条件；阶段3 禁止作为已完成阶段启动；阶段4 未达成；最终验收未达成。",
    "sealed": False,
    "blocking_items": [
        "P0-1 治理锁未闭环：lock status exit1 / 12 MISMATCH；审批 pending、approvers=[]；seal 未执行（NC-08/REQ-04）",
        "P0-2 definitions/business.default 在 verify_artifacts --all 下 exit 1：position.margin.alert 流契约缺失、sys.metrics 悬空流；CI 产物哈希门禁报红",
        "P0-3 阶段3 100 模板仅编译/计划层，活运行业务 0/100；CI R1–R7 未托管跑绿；committed CI unittest discover 实际 0 用例",
        "P0-4 阶段4 B3 等价为同配置复读稳定性，非独立再生行为等价；回滚未对真实产物树演练；自举环未端到端（REQ-12/NC-06）",
    ],
    "open_items": [
        "NC-01/02 H/WB 后端深度与设计文档语义映射待补",
        "NC-05 审计链持久化/并发待补",
        "NC-07 先测后开发未纳入 CI 强制；测试协议口径待统一",
        "REQ-06 S9 背压/回放字节强断言待补强",
        "REQ-10 审计历史持久化待补",
        "LIMIT-01 任务书全文不在工作树，判定以工作树 spec/审核规范/历史裁决口径为准",
    ],
    "measured": {
        "pytest": "528 passed (exit 0, raw/pytest-full.log)",
        "loc": "engine 332 / meta 637≤660 / seed 157 / formation 286 / body_form 104 / stub 27",
        "probe_r8": "exit 0, pure_config_ready=true, blockers=[]",
        "g4_runtime": "12/12 business bodies loaded from v2gen_ generated module; legacy_runtime=[]",
        "cli_check": "ok=true, rules=[], problems=[]",
        "cli_verify": "mismatches=[]",
        "lock_status": "exit 1, LOCK_MISMATCH 12",
        "engine_diff": "git status/diff v2/engine 为空",
        "layers": "L1 6 / L2 3 / L3 6 / L4 23 / L5 3, unclassified=[]",
        "stage3_templates": "100/100 compiled, 100 distinct code sha256",
        "stage4_bootstrap": "B1 14 bodies, B3 unique digests=1, engine_participates=false",
        "walkthrough": "H 25/25, WB 14/14, VIZ 4/4, console/page error=[]",
    },
    "boundary_hashes": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-52": "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe",
        "r7_probe-result": "09694496c331dea52cca460eedfb1d503c1f911d10157a5c61d19ad7a7472a7d",
        "r6_requirements": "eef6b7b913acc6e0fbde037433f290d9868949be926b05daef24fea75da009a6",
    },
}

progress = {
    "round": "R8→R11 后全量复核（VERDICT-53）",
    "reviewed_at": "2026-12-20",
    "prior": {
        "VERDICT-50": "纯配置阻断（R6 五项阻断）",
        "VERDICT-51": "R7 六项判据复核（G4 仅 1/12）",
        "VERDICT-52": "全需求源复核：阶段2 不合格、阶段3 禁止、最终验收未达成",
    },
    "this_round": {
        "probe_r8": "12/12 业务体运行期生成加载；探针绿灯",
        "pytest": "528 passed",
        "stage3": "模板编译/计划层证据，未活部署",
        "stage4": "进程内自举计算，等价口径弱",
        "h_wb": "独立浏览器 25/14/4 通过",
        "visual": "三层结界/协议层/被拦红卡真实派生",
    },
    "remaining": ["P0 治理锁闭环", "P0 定义库 verify 修复", "P0 模板活部署与 CI 跑绿", "P0 独立自举环与回滚演练", "P1 审计链/H-WB 深度", "P2 规范回写与先测门禁"],
    "seal_status": "未封存（不合格；未生成合格封存备份）",
}

for name, obj in [
    ("requirements-ledger.json", {"total": 17, "by_status": {}, "requirements": requirements}),
    ("stage-ledger.json", {"stages": stages}),
    ("nc-ledger.json", {"total": 13, "ncs": ncs}),
    ("verdict.json", verdict),
    ("progress.json", progress),
]:
    if name == "requirements-ledger.json":
        from collections import Counter
        obj["by_status"] = dict(Counter(r["status"] for r in requirements))
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    print("wrote", name)

print("requirements by_status:", {r["id"]: r["status"] for r in requirements})
