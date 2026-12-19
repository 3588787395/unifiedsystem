# -*- coding: utf-8 -*-
"""R12 复核台账生成：requirements / stage / nc / verdict / progress。
全部结论来自 reviewer-20261220-r12/raw 本轮独立复跑与源码核查，不引用 lead 自述。"""
from __future__ import annotations
import json, hashlib, time
from pathlib import Path

OUT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem/v2/evidence/audit/reviewer-20261220-r12")
RAW = OUT / "raw"

def w(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")

# ---------- 17 条需求源 ----------
requirements = [
    {"id": "REQ-01", "goal": "活系统最终验收（任务书 §〇）", "source": "任务书 §〇 你的角色与本轮目标",
     "status": "部分", "blocking": False,
     "evidence": [
        "pytest 551 passed exit 0（raw/pytest-full.log，178.96s）",
        "独立 Chromium 走查 H 25/25、WB 14/14、VIZ 4/4，console/page error=[]（raw/H-WB-walkthrough.json）",
        "阶段3 100/100 模板活部署六件事；阶段4 20 子进程独立自举+真回滚证据达成"],
     "gaps": [
        "最终验收未在治理闭环下达成：审批 pending、seal 未封（NC-08 人类程序事实）",
        "托管 GitHub Actions 未触发，仅本地同源证据；T2-8 独立性保留意见未消除"],
     "rationale": "可启动、画布可见、测试全绿的可延伸活系统技术闭环已实测；但最终放行须人类终审与治理封存，技术判定不替代该程序事实。"},
    {"id": "REQ-02", "goal": "唯一实体架构（任务书 §〇/§二；v7.0）", "source": "任务书 §〇/§二；docs v7.0/v10.0/v17.0",
     "status": "已验证", "blocking": False,
     "evidence": [
        "14/14 .generated.py 无 operators.factory 导入（ci_r1_r7 R1；raw/ci-r1-r7.log）",
        "meta.self/term.display 产物 RESIDENT_KERNEL=True，build() 占位调用即抛错；运行时由 meta.fn/terminal.fn 真实绑定（test_resident_kernel_boundary_no_factory_wrapper 通过）",
        "engine git status/diff 为空（零改动）"],
     "gaps": ["legacy operators.py 注册表作为兼容回落留存为技术债，业务运行期已不加载"],
     "rationale": "常驻内核与生成业务体边界已收口；唯一实体架构在 14 体与 100 模板生成层闭合。"},
    {"id": "REQ-03", "goal": "手写核心常数与不写产物代码（任务书 §二/§三/§五）", "source": "任务书 §二.1/§三 速查表/§五.1",
     "status": "已验证", "blocking": False,
     "evidence": [
        "loc 实测：engine 332 / meta 639≤660 / seed 157≤800 / formation 286≤300 / body_form 104≤200 / stub 27≤100（raw/loc.log）",
        "产物 GENERATED 头 + sha256 自校验哈希；loader 篡改拒绝；未发现手改生成物"],
     "gaps": [],
     "rationale": "行数上限与产物哈希纪律实测达标。"},
    {"id": "REQ-04", "goal": "三结界与结界锁定（任务书 §二.2/§三/§四/§五.2）", "source": "任务书 §二.2/§三/§四阶段0/§五.2",
     "status": "部分", "blocking": True,
     "evidence": [
        "阵法/色身/环境违规测试随 551 passed；cli check ok=true, problems=[]",
        "R1–R16 规则条与 32 形态在协议汽泡真实绘制（raw/VIZ-boundary-protocol.png）"],
     "gaps": [
        "lock.py status exit 1 / LOCK_MISMATCH 12 项（raw/lock-status.log）；seal.lock.json 未重封",
        "PENDING-APPROVALS 三单 pending、approvers=[]、无 signer；未执行 seal、未伪造审批"],
     "rationale": "校验结界成立；阶段0“上锁”治理未闭环，属人类程序事实，不得声称锁定完成。"},
    {"id": "REQ-05", "goal": "8 字段、R1–R16 协议与生成流（任务书 §三；v10.0/v17.0）", "source": "任务书 §三 速查表；docs v10.0/v11.0/v17.0/v21.0",
     "status": "已验证", "blocking": False,
     "evidence": ["30 合法形态往返、F00/F16 非法被拒并报规则号；loader 重生成哈希一致；cli verify mismatches=[]（raw/verify-artifacts.log）"],
     "gaps": [], "rationale": "协议字段、规则条、形态表与生成流实测达标。"},
    {"id": "REQ-06", "goal": "事件/状态/快照/延迟/定时确定性（任务书 §三；v11.0/v19.0/v22.0）", "source": "任务书 §三；docs v11.0/v19.0/v22.0",
     "status": "已验证", "blocking": False,
     "evidence": [
        "test_determinism_strong_assertions：S9 背压有界账目精确断言（queued/pending/blocked/overflow/dropped/sent/pushed 守恒）；定时序列两次运行精确期望值；两独立引擎回放 deliveries/states/frames/trace 逐字节一致；快照恢复逐字节相等（raw/new-tests.log）"],
     "gaps": [], "rationale": "背压账目、定时序列、回放字节一致与快照恢复均为强断言，确定性证据达标。"},
    {"id": "REQ-07", "goal": "可视化即开发（任务书 §三/§五.3/§五.7；v24.0）", "source": "任务书 §三/§五.3/§五.7；docs v17.0/v24.0",
     "status": "部分", "blocking": False,
     "evidence": [
        "工作台闭环 HTTP 路由齐备；真实浏览器走查 25/14/4（raw/H-WB-walkthrough.json）",
        "terminal 源码无 yaml/load_config/meta 引用，只画元统一体下发图元；三层结界+汽泡外红色被拦+协议全屏层真实派生"],
     "gaps": ["“配置变更→画布 <25ms”时延未在独立走查中测量固化"],
     "rationale": "只读面板已纠正为可闭环工作台；时延口径仍需实测固化。"},
    {"id": "REQ-08", "goal": "完成六件事判据（任务书 §二.3/§三）", "source": "任务书 §二.3/§三 快查表",
     "status": "已验证", "blocking": False,
     "evidence": ["14 体六件事归档；阶段3 100/100 六件事（产物存在/重生成哈希一致/合成测试/真实端到端/快照往返/删除热同步）；删除检验随 551 passed"],
     "gaps": ["六件事之四 e2e 在 19 体上以内部状态计数器判定（见阶段3 保留项 P2-b）"],
     "rationale": "六件事判据已按产物/哈希/测试/端到端/快照/删除六类落地；e2e 强度保留项挂账。"},
    {"id": "REQ-09", "goal": "测试统一体与先测后开发（任务书 §五.5/§三）", "source": "任务书 §三/§五.5；docs v20.0/v22.0",
     "status": "部分", "blocking": False,
     "evidence": [
        "L1 6/L2 3/L3 6/L4 28/L5 3，unclassified=[]（raw/layers.log、test-layers/report.json）",
        "test-first-manifest 11 对；check exit 0，0 violations（raw/test-first-gate.log）；负例实测：mtime 违规与 sha 篡改均 exit 1 并定位原因"],
     "gaps": [
        "v2-seal.yml 未挂 stage4_independent 步骤；unittest discover 桥接仅 1 用例（raw/unittest-bridge.log）；测试主体仍 pytest-only"],
     "rationale": "五层报告与先测门禁已落地并具备拒绝能力；CI 覆盖广度与测试协议口径仍有缺口。"},
    {"id": "REQ-10", "goal": "配置干预事务与 AI 协作防错（任务书 §五.6；v15.0/v25.0）", "source": "任务书 §五.6；docs v15.0/v21.0/v25.0",
     "status": "已验证", "blocking": False,
     "evidence": [
        "test_audit_concurrency_persistence：多角色重启回溯、16 线程 120 条无重号/无断链、24 子进程并发、内容篡改/删行/prev_hash 篡改均检出（raw/new-tests.log）",
        "AuditChain 进程内 RLock + 跨进程 fcntl.flock，O_APPEND+fsync；AI 建议/拒绝/采纳走校验管线，无第二数据通道"],
     "gaps": [], "rationale": "审计链持久化、多角色回溯与并发深度已独立验证。"},
    {"id": "REQ-11", "goal": "四入口同配置同哈希（任务书 §四阶段4；v7.0）", "source": "任务书 §四阶段4；docs v7.0 §6.2",
     "status": "部分", "blocking": False,
     "evidence": ["stage34 four_entry_ok=true；CLI/API/AI/UI 四入口 digest 一致（raw/stage34-evidence.log）"],
     "gaps": ["四入口哈希基于同 payload 串行计算，跨入口独立重生成比对强度有限"],
     "rationale": "四入口同管线证据存在；独立重生成等价强度待后续补强。"},
    {"id": "REQ-12", "goal": "自举 B1–B4 与收口回滚（任务书 §四阶段4；v8.0/v22.0）", "source": "任务书 §四阶段4；docs v8.0/v22.0",
     "status": "已验证", "blocking": False,
     "evidence": [
        "stage4_independent exit 0：B1 种子→L1、B2 再生等价、B3 N=20 独立子进程（PYTHONHASHSEED=0..19）L1/行为/schema 哈希全等、逐体行为一致、B4 schema 自描述；engine_participates=false；回滚树逐文件哈希与种子一致（48 config + 43 artifact，野文件移除）（raw/stage4-independent.log、lead 证据 0024b5…）"],
     "gaps": ["T2-8 保留：20 子进程证明跨进程确定性与引擎不参与，不等价于规格独立重实现（见 T2-8 保留意见）"],
     "rationale": "独立自举环与真实产物树回滚已实测达成；独立性边界按 T2-8 单列保留。"},
    {"id": "REQ-13", "goal": "五阶段硬门禁与每阶段四件汇报（任务书 §四/§六）", "source": "任务书 §四/§六",
     "status": "部分", "blocking": False,
     "evidence": [
        "阶段3 活部署 100/100；阶段4 独立自举/回滚；verify_artifacts exit 0；R1–R7 全 true；全量 551 passed"],
     "gaps": [
        "阶段0 上锁治理未闭环（lock exit1/12 MISMATCH）；每阶段四件汇报归档仍需在人类终审下逐阶段齐备"],
     "rationale": "阶段3/4 技术门禁实测通过；治理门禁与四件汇报归档未在闭环下完成。"},
    {"id": "REQ-14", "goal": "铁律 7 条与禁造假（任务书 §五）", "source": "任务书 §五 铁律1–7",
     "status": "已验证", "blocking": False,
     "evidence": ["本轮独立复跑：探针/测试/loc/CLI/锁/浏览器走查均为真实运行产物；未发现测试桩、硬编码数据、只读面板冒充、假动画或伪造运行数据；证据 JSON 复跑后已还原 lead 原件并复算哈希"],
     "gaps": [], "rationale": "未见伪造运行数据；铁律执行记录成立。"},
    {"id": "REQ-15", "goal": "背景业务语义：量化交易域（任务书 §一；v0.7/v0.5）", "source": "任务书 §一.1/§四阶段3；docs v0.7/v0.5",
     "status": "部分", "blocking": False,
     "evidence": [
        "100 模板 12 kinds、100 互不相同代码 sha256；linter R01–R30 共 30 规则；5 类注入探针逐项拦截；4 类策略（raw/stage34-evidence.log）",
        "100/100 模板装入临时活引擎完成六件事（raw/stage3-live.log）"],
     "gaps": [
        "19/100 模板观察窗口内无下游事件产出，six_4 靠内部状态计数器判定；模板运行于临时引擎而非生产 v2/config",
        "手写统一体/算子/UI 收编后，缺运行期“删除手写后业务仍跑”的对照证据"],
     "rationale": "阶段3 业务铺开已从编译/计划层进到活引擎实测；e2e 产出与收编对照仍有保留项。"},
    {"id": "REQ-16", "goal": "H1–H25 与自由设计工作台 v2.0 验收 1–14", "source": "docs v6.0（H1–H25）、v2.0（验收1–14）、v5.0；spec §11.3",
     "status": "已验证", "blocking": False,
     "evidence": [
        "test_h_wb_backend_depth 12 项：undo/redo 跨会话持久化、多角色协作、AI 拒绝/采纳、命令面板+全局搜索、编译期编译器/运行态只读镜像、审计 diff、H24 同引擎；映射表 H25+WB14 全覆盖，后端测试引用全部可解析，2 项豁免带依据（raw/new-tests.log、semantics-mapping.json）",
        "浏览器走查 H 25/25、WB 14/14、VIZ 4/4"],
     "gaps": [], "rationale": "后端深度与语义映射已补；界面动作广度与后端契约双重复现。"},
    {"id": "REQ-17", "goal": "纯配置可延伸门禁（阶段2→3 硬门禁）", "source": "用户 2026-12-19 指示 + 任务书 §二.1/§二.2/§三/§四阶段3",
     "status": "已验证", "blocking": False,
     "evidence": [
        "R8 探针复跑 exit 0，pure_config_ready=true，blockers=[]，source_files_unchanged_during_probe=true（raw/probe-rerun.log）",
        "工作台写路径/生成/运行期加载打通；常驻体 factory 包裹已去除；定义库 verify exit 0；探针产物与 lead 原件逐字节一致后已还原"],
     "gaps": ["运行期加载校验仍以源码/运行期核查佐证，未固化进探针本身"],
     "rationale": "纯配置链在当前 14 体活系统技术绿灯，阶段2→3 技术门禁通过。"},
]

# ---------- 阶段 0–4 ----------
stages = [
    {"stage": "STAGE-0", "gates": ["文档/约束/锁落地", "三结界可拦", "上锁须 diff+理由+影响面书面批准"],
     "four_reports": {"six_things": "结界规则 R1–R16 随 551 passed；违规全拦", "canvas_screenshot": "VIZ-boundary-protocol.png",
                      "test_output": "551 passed", "next_plan": "人类终审后按规范重封上锁"},
     "status": "部分",
     "evidence": ["lock status exit 1 / 12 MISMATCH（raw/lock-status.log）", "seal.lock.json sha 6c42de22…ac22890 未变"],
     "gaps": ["上锁治理未闭环：三单 pending、approvers=[]；需人类书面批准后 seal（AI 不代签）"]},
    {"stage": "STAGE-1", "gates": ["等价 3 体", "六件事证据", "删除检验"],
     "four_reports": {"six_things": "14 体六件事归档", "canvas_screenshot": "H-WB-walkthrough.png",
                      "test_output": "551 passed", "next_plan": "进入阶段2"},
     "status": "已验证",
     "evidence": ["source→calc→sink 纵向打通；engine git status/diff 为空"],
     "gaps": []},
    {"stage": "STAGE-2", "gates": ["15 语义/10 场景", "6 体由元生成", "删除检验", "纯配置门禁 G1–G6", "引擎/元 diff=0"],
     "four_reports": {"six_things": "14/14 绿卡", "canvas_screenshot": "VIZ-boundary-blocked.png",
                      "test_output": "551 passed；探针 pure_config_ready=true", "next_plan": "进入阶段3"},
     "status": "已验证",
     "evidence": ["R8 探针 exit 0 blockers=[]；12/12 业务体运行期由生成模块加载；verify 0 不一致；常驻边界收口"],
     "gaps": ["运行期加载校验未固化进探针（P2 技术债）"]},
    {"stage": "STAGE-3", "gates": ["100 算子/容器/池/流契约", "linter≥30", "策略 4 类", "CI R1–R7", "全量回归"],
     "four_reports": {"six_things": "100/100 模板活部署六件事（raw/stage3-live.log）", "canvas_screenshot": "H-WB-walkthrough.png",
                      "test_output": "551 passed；stage34 100 模板/12 kinds/100 distinct", "next_plan": "补 e2e 下游事件观测与收编对照"},
     "status": "已验证",
     "evidence": ["114 活体 / snapshot_bodies=115 / all_done=true；linter R01–R30；CI R1–R7 全 true"],
     "gaps": ["19 体观察窗口零下游事件；six_3 隔离 exec 合成测试；临时引擎（P2-b）"]},
    {"stage": "STAGE-4", "gates": ["B1–B4 自举", "四入口同哈希", "管线门禁阻断", "回滚演练", "引擎不参与自举"],
     "four_reports": {"six_things": "20 子进程跨进程哈希一致；真回滚树一致", "canvas_screenshot": "无自举环画布截图（后端证据）",
                      "test_output": "551 passed", "next_plan": "纳入 CI 步骤；消除 T2-8 独立性保留"},
     "status": "已验证",
     "evidence": ["B1–B4 true；engine_participates=false；rollback_tree_identical=true；48+43 文件恢复、野文件移除"],
     "gaps": ["stage4 未接入 v2-seal.yml（P2-a）；T2-8 独立性保留（P2-e）"]},
]

# ---------- NC-01–13 ----------
ncs = [
    {"id": "NC-01", "title": "H1–H25 人工界面完整规格未实现", "severity": "P1", "r6_status": "open", "current_status": "closed",
     "evidence": ["后端深度 12 项测试通过；映射 H25 全覆盖；浏览器走查 25/25"], "gaps": [],
     "plan_review": "关闭：后端持久化/协作/AI/面板/撤销重做深度已由 test_h_wb_backend_depth 覆盖并逐条映射。"},
    {"id": "NC-02", "title": "自由设计工作台 v2.0 验收 1–14 未实现", "severity": "P1", "r6_status": "open", "current_status": "closed",
     "evidence": ["compile_state 配置期编译器 / runtime_views 运行态只读镜像（readonly=true, mutates_config=false）有测试；WB14 映射全覆盖"], "gaps": [],
     "plan_review": "关闭：编译器计划一致性与只读镜像契约已测试。"},
    {"id": "NC-03", "title": "L9 信任根 ≤200 行且测试覆盖", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["lock_trust_root.py 100 行≤200；test_lock_trust_root 通过"], "gaps": [], "plan_review": "保持信任根边界。"},
    {"id": "NC-04", "title": "K5/M8 协议测试与软告警", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["test_k5_soft_warning / test_resource_protocol 随 551 passed"], "gaps": [], "plan_review": "保持协议字段与软告警回归。"},
    {"id": "NC-05", "title": "A1–A6 演化审计/AI 面板/审计链未实现", "severity": "P1", "r6_status": "open", "current_status": "closed",
     "evidence": ["AuditChain RLock+flock；120 线程/24 子进程并发；篡改/断链/prev_hash 检出；跨实例回溯"], "gaps": [],
     "plan_review": "关闭：持久化与并发深度已独立验证。"},
    {"id": "NC-06", "title": "阶段4 B1–B6 自举/回滚未实现", "severity": "P1", "r6_status": "open", "current_status": "closed",
     "evidence": ["20 独立子进程跨进程 L1/行为/schema 哈希一致；真实临时产物树篡改/删除/新增/改配置后回滚逐文件一致；引擎不参与"],
     "gaps": ["T2-8：不证明规格独立重实现"], "plan_review": "关闭（证据级）；独立性边界见 T2-8 保留意见单列。"},
    {"id": "NC-07", "title": "T2/T3 L1–L5 报告与先测后开发留档", "severity": "P2", "r6_status": "open", "current_status": "partial",
     "evidence": ["L1 6/L2 3/L3 6/L4 28/L5 3 unclassified=[]；manifest 11 对；gate 拒绝能力实测"],
     "gaps": ["stage4 未入 CI；unittest 桥接仅 1 用例；测试主体 pytest-only"],
     "plan_review": "把 stage4 与统一测试协议纳入 CI；提升 unittest 桥接覆盖。"},
    {"id": "NC-08", "title": "G6 人类审批未闭环（程序事实）", "severity": "P0", "r6_status": "open", "current_status": "open",
     "evidence": ["seal.lock.json 6c42de22…ac22890；PENDING-APPROVALS 3acc7e6b…0deaf5；三单 pending、approvers=[]、无 signer；未执行 seal"],
     "gaps": ["需人类书面批准后重封；AI 不代签"],
     "plan_review": "程序事实单列；审批闭环前不得宣布阶段通过或治理封存。技术/规范达标判定不被此 pending 替代。"},
    {"id": "NC-09", "title": "旧包替代与历史包只读", "severity": "P2", "r6_status": "closed", "current_status": "closed",
     "evidence": ["VERDICT-52/53 复算一致；r4–r7、r8–r11 证据原件只读未改"], "gaps": [], "plan_review": "保持历史包只读。"},
    {"id": "NC-10", "title": "约束总表文档差额（128 vs 表内）", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["test_constraint_table_count 通过：声明 99=分组和 99=解析行 99；spec §13.9 与审核规范 §13.6–13.9 双侧一致；spec §6.5 新增"],
     "gaps": [], "plan_review": "关闭：文档回写双侧一致。"},
    {"id": "NC-11", "title": "r4 因果倒置（需求源 vs 派生约束）", "severity": "P2", "r6_status": "closed", "current_status": "closed",
     "evidence": ["需求源/派生约束分层保留；规范顺序未再倒置"], "gaps": [], "plan_review": "保持分层口径。"},
    {"id": "NC-12", "title": "纯配置链断裂（R6 五项阻断）", "severity": "P0", "r6_status": "blocking", "current_status": "closed",
     "evidence": ["G1–G6 已由真实实现消除；探针 exit 0 blockers=[]；常驻 2 体 factory 包裹已去除；定义库 verify 绿；100 模板活部署"],
     "gaps": ["运行期加载校验未固化进探针；19 体下游事件未观测"],
     "plan_review": "关闭（技术门禁绿灯）；遗留技术债与 e2e 观测列入 P2 保留项。"},
    {"id": "NC-13", "title": "R5 审核失职（流程缺陷）", "severity": "P2", "r6_status": "open", "current_status": "closed",
     "evidence": ["本轮独立复核不沿用 lead 自述；探针/测试/浏览器/哈希均复跑并抽查源码"], "gaps": [], "plan_review": "维持固定 reviewer 独立复核流程。"},
]

w("requirements-ledger.json", {"total": 17, "by_status": {s: sum(1 for r in requirements if r["status"] == s) for s in {r["status"] for r in requirements}},
                              "requirements": requirements})
w("stage-ledger.json", {"stages": stages})
w("nc-ledger.json", {"total": 13, "by_status": {s: sum(1 for n in ncs if n["current_status"] == s) for s in {n["current_status"] for n in ncs}}, "ncs": ncs})

verdict = {
    "reviewed_at": "2026-12-20",
    "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
    "round": "R12 (VERDICT-53 重做后独立复核)",
    "head": "84d8786d6f71187d2a5e7789d5ea62717f2774e0",
    "stage2_recovery": "yes",
    "stage3_start": "yes",
    "stage4_acceptance": "evidence-level-pass",
    "final_acceptance": "no",
    "verdict": "技术/规范复核：有条件通过（证据级 CONDITIONAL PASS）。阶段2 恢复达标；阶段3 已具备启动条件且实测活部署 100/100；阶段4 独立自举/真回滚证据达成；最终验收未达成——治理审批/锁 seal 未闭环（人类程序事实），托管 CI 未跑，T2-8 独立性保留未消除。技术判定不被人类审批 pending 替代，最终放行与治理封存须人类终审。",
    "sealed_progress": True,
    "blocking_items": [
        "B1 (P0, 人类程序事实 / NC-08/REQ-04)：lock status exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]；seal 未执行；需人类书面审批闭环后重封，AI 不代签、不伪造。"
    ],
    "open_items": [
        "P2-a：stage4_independent 未接入 v2-seal.yml CI 步骤，阶段4 门禁仅本地证据，未外部强制",
        "P2-b：19/100 模板观察窗口内无下游事件产出，six_4_live_e2e 以内部状态计数器判定；six_3 为隔离 exec(compile(...)) 合成测试；模板运行于临时引擎",
        "P2-c：托管 GitHub Actions 未触发（github_hosted_triggered=false），仅本地同源证据 ci-local-evidence.json",
        "P2-d：unittest discover -s v2/tests 桥接仅 1 用例，测试主体 pytest-only",
        "P2-e：T2-8 独立性保留：同作者生成器/比对器，14/14 仅证明一致性与比对器分辨力，不证明独立实现或字节语义正确",
        "P2-f：REQ-11 四入口哈希基于同 payload 串行计算，跨入口独立重生成比对强度有限",
        "P2-g：运行期加载校验未固化进 R8 探针；手写统一体/算子/UI 收编缺运行期对照证据"
    ],
    "measured": {
        "pytest": "551 passed (exit 0, 178.96s, raw/pytest-full.log)",
        "verify_artifacts": "--all exit 0, 0 项不一致；引擎基线九文件全等（raw/verify-artifacts.log）",
        "ci_r1_r7": "exit 0, R1–R7 全 true；复跑 JSON 与 lead 逐字节一致（raw/ci-r1-r7.log）",
        "stage3_live": "exit 0, templates 100/100, live_bodies 114, snapshot_bodies 115, six_totals 100/100, all_done=true（raw/stage3-live.log）",
        "stage4_independent": "exit 0, B1/B2/B4 true, N=20 子进程 L1/行为/schema 哈希全等, engine_participates=false, rollback_tree_identical=true（raw/stage4-independent.log）",
        "test_first_gate": "check exit 0, 11 对 0 violations；负例 mtime 违规/sha 篡改均 exit 1 定位（raw/test-first-gate.log）",
        "loc": "engine 332 / meta 639≤660 / seed 157 / formation 286 / body_form 104 / stub 27（raw/loc.log）",
        "layers": "L1 6 / L2 3 / L3 6 / L4 28 / L5 3, unclassified=[]（raw/layers.log）",
        "probe_r8": "exit 0, pure_config_ready=true, blockers=[], source_files_unchanged=true（raw/probe-rerun.log）",
        "stage34": "exit 0, 100 模板 / 12 kinds / 100 distinct, 5 类探针拦截, four_entry_ok=true（raw/stage34-evidence.log）",
        "new_tests": "15 passed（audit 4 + h-wb + determinism，raw/new-tests.log）",
        "unittest_bridge": "Ran 1 test OK（raw/unittest-bridge.log）",
        "lock_status": "exit 1, LOCK_MISMATCH 12（raw/lock-status.log）",
        "lock_pending": "三单 pending, approvers=[], 无 signer/approved_by（raw/lock-pending.log）",
        "engine_diff": "git status/diff v2/engine 为空",
        "walkthrough": "H 25/25, WB 14/14, VIZ 4/4, console_errors=[], page_errors=[]（raw/H-WB-walkthrough.json）"
    },
    "boundary_hashes": {
        "seal.lock.json": "6c42de22903decd865757e51bd5399b1967b1f6865d4c57d7d0962cd5ac22890",
        "PENDING-APPROVALS.json": "3acc7e6bca297b3ad6f6848d345a70ab9323d6c52f1184398c6995c3550deaf5",
        "VERDICT-52": "7dde7ba806a38e583ab1f9d34e6effbbf4949b41311d1c9e79fabd02197c43fe",
        "VERDICT-53": "788fa82bc10f0f1188ce877b184a60947d022c6eff4deb842a534271efc1aa6a",
        "R12_REWORK_REPORT": "ef27c6a4420c0113e9d6201429a7284acb4db0e422450d94bbb2374db0554b83"
    },
    "evidence_sha256": {
        "live-deploy-evidence.json": "1c8c8c270ad033e0dbebc9364a6274a46da3af3656538da6839623bddcc62bbc",
        "independent-bootstrap-rollback.json": "0024b5accaee58273a2e8487e2c99b2f7d77d48ecc8b4e5c567530f678ae50af",
        "r1-r7-result.json": "0c77bfc2cf2f4b0aa9602aa3f37dd068cfe4d6687516c3083bb2251f826877b5",
        "semantics-mapping.json": "fd68c4504e159af3683e103792033f9b60e79e0daa8e793ffbb3fdd9ded22d5a",
        "T2-8": "4a4ec72ba7d62b8f3a6ba97f94e24d4b98bb7f3942f7fe8a32592732e4ccfaaf"
    }
}
w("verdict.json", verdict)

progress = {
    "round": "R12", "reviewed_at": "2026-12-20", "verdict": "VERDICT-54",
    "changed_since_r11": ["P0-2 定义库流契约/悬空流修复", "P0-3 阶段3 100 模板活部署", "P0-4 阶段4 20 子进程独立自举+真回滚",
                          "P1-5 审计链持久化/并发", "P1-6 H/WB 后端深度+映射", "P1-7 先测门禁", "P2-8/9/10/11 规范回写/强断言/常驻边界/T2-8"],
    "verified_requirements": f"{sum(1 for r in requirements if r['status']=='已验证')}/17",
    "green_bodies": "14/14 常驻+生成业务体；100/100 模板活部署",
    "new_gaps": verdict["open_items"],
    "sealed_backup_id": None,
    "verdict_id": "VERDICT-54"
}
w("progress.json", progress)
print("ledgers written:", OUT)
