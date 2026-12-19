# -*- coding: utf-8 -*-
"""R18 严格终审（VERDICT-57）台账/审核包/裁决书生成器。

口径：严格二元 pass/fail；逐条直接证据（test 节点 / 探针日志 / 源码·文档核对点），
无直接证据即判不通过并写精确缺口/影响/复验条件；严禁复制 boilerplate。
只读核验，不改生产实现/配置/锁/审批单/历史裁决。
"""
from __future__ import annotations
import base64, hashlib, json, re
from pathlib import Path

ROOT = Path("/home/user/Doubao/chats/38461119290187010/unifiedsystem")
AUD = ROOT / "v2/evidence/audit"
R17 = AUD / "reviewer-20261220-r17"
R18 = AUD / "reviewer-20261220-r18"
RAW = R18 / "raw"

def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()

def readj(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))

HEAD = "2d6de28049c18be0c5d1cfdc3664ba6b07bcc8cb"
HEAD_PARENT = "901953e00f54475391e944d736572ad862df53ec"
HEAD_PRODUCTION = "6d2f4a9bc69944b4e2caaea0512701f07ace1ff6"
HEAD_GRANDPARENT = "48e38b108a666d47136f3cdfc568900ee6233480"

EVID = ROOT / "v2/evidence"
req_src = readj(EVID / "audit-review-r6-20261219/requirements-source-r6.json")
nc_src = readj(EVID / "audit-review-r6-20261219/nonconformance-r6.json")
hwb = readj(EVID / "h-wb" / "semantics-mapping.json")
req_by_id = {r["id"]: r for r in req_src["requirements"]}
nc_by_id = {n["id"]: n for n in nc_src["nonconformance"]}

# collect-only 注册表（校验被引节点真实存在）
COLLECT = set()
for line in (RAW / "collect-only.txt").read_text().splitlines():
    if "::" in line:
        COLLECT.add(line.split()[0])

PYTEST_LOG = "pytest-full.log"

# ---------- 证据构造助手 ----------
def T(node: str, excerpt: str) -> dict:
    """测试证据：node 必须在 collect-only 注册表内；全量 574/0 日志为执行依据。"""
    assert node in COLLECT, f"测试节点未收集: {node}"
    return {"kind": "test", "ref": node, "excerpt": excerpt,
            "evidence_file": f"raw/{PYTEST_LOG}", "gap": None}

def P(log: str, excerpt: str) -> dict:
    return {"kind": "probe", "ref": f"raw/{log}", "excerpt": excerpt,
            "evidence_file": f"raw/{log}", "gap": None}

def SRC(path: str, excerpt: str) -> dict:
    f = path.split(":")[0]
    return {"kind": "source", "ref": path, "excerpt": excerpt,
            "evidence_file": f, "gap": None}

def R(repo: str, excerpt: str) -> dict:
    """仓库内证据文件（非 raw/），如 v2/evidence/h-wb/…。"""
    return {"kind": "probe", "ref": repo, "excerpt": excerpt,
            "evidence_file": repo, "gap": None}

def GAP(desc: str, impact: str, retest: str) -> dict:
    return {"kind": "gap", "ref": None, "excerpt": None, "evidence_file": None,
            "gap": {"desc": desc, "impact": impact, "retest": retest}}

# =====================================================================
# 99 条约束逐条证据（依据 v2/docs/2-约束总表.md 原文复读）
# =====================================================================
CON = {
 # ---- S 系统构成 ----
 "S1": ("fail", GAP(
   "无枚举/测试证明设计器/画布/看板/日志/编译器/校验器/测试器全部同构为 8 字段统一体；终端、工作台仍是独立 Python 模块。",
   "‘其他一切同构为统一体’的架构前提未被证据覆盖，存在第二套实现形态。",
   "补齐‘各角色均为 8 字段体、由配置生成’的源码枚举与测试，逐一证明无独立模块形态。")),
 "S2": ("fail", GAP(
   "无测试区分‘角色描述’与‘节点类型’；算子/池/视图/源/设计/编译/校验是否为唯一节点类型未取得直接核对证据。",
   "节点类型唯一性主张缺乏可证伪的核对。",
   "补源码核对：除引擎外无第二节点类型；补测试断言注册体均为 8 字段统一体。")),
 "S3": ("fail", GAP(
   "折叠/展开/提升/降合被证明为粒度选择的直接测试缺失；未证明未因此引入第二套节点类型或第二引擎。",
   "粒度选择纪律的边界未被测试守护。",
   "补折叠/展开/升降合的拓扑一致性测试，并断言引擎/节点类型唯一。")),
 "S4": ("pass", T("v2/tests/test_engine.py::test_engine_has_no_kind_branching",
   "引擎循环内无按类型/角色分支；结合 verify-artifacts 引擎基线九文件 sha256 全等（verify-artifacts.log），单引擎单签名成立。")),
 "S5": ("pass", T("v2/tests/test_constraint_static_r18.py::test_s5_engine_has_no_business_identifiers_new_needs_never_edit_engine",
   "静态扫描 v2/engine/*.py 无任何业务统一体/算子/流名（tick_source/factor_calc/factor.ma20/signal_pool/dashboard_view/materializer/exec.order/delay_feedback/sink.factor/src.signal/rsi/sma 均未命中）；引擎清单固定六文件 __init__/bus/engine/envelope/snapshot/timer。新业务只改配置/生成物，不改引擎。")),
 "S6": ("fail", GAP(
   "未实现默认关闭的手写逃生口闸门：源码未见 advanced:true + 审批 的定义/产物写入开关；手写 v2/resources/operators.py 注册表仍作为回落实现。",
   "手写定义/产物可绕过‘只写配置’约束，逃生口未被证明默认关闭且受审批管控。",
   "增加默认关闭闸门（advanced:true 显式开启 + 审批单放行），补默认拒绝/越权拒绝用例；移除或显式登记手写注册表回落。")),

 # ---- L 层次与手写核心 ----
 "L1": ("pass", P("layers.log",
   "分层 L1 7 / L2 3 / L3 6 / L4 30 / L5 3，unclassified=[]，与 L0 引擎/L1 元/L2 配置/L3 定义/L4 产物/L5 运行时层次一致。")),
 "L2": ("fail", GAP(
   "手写核心仅引擎+元统一体这一白名单未由测试/源码清单枚举证明；第三手写核心是否存在无直接核对。",
   "手写核心边界未被门禁守护。",
   "补手写核心白名单源码清单与测试，证明核心外无第三个手写模块。")),
 "L3": ("pass", P("loc.log",
   "engine 332 行，标注‘常数(无死数)’；verify-artifacts.log：引擎基线九文件与基线逐文件 sha256 全等，行数不随业务增长。")),
 "L4": ("pass", P("loc.log", "meta 639 行 ≤660 上限。")),
 "L5": ("pass", P("loc.log", "seed 157 行 ≤800 上限。")),
 "L6": ("pass", P("loc.log", "formation 286 行 ≤300 上限。")),
 "L7": ("pass", P("loc.log", "body_form 104 行 ≤200 上限。")),
 "L8": ("pass", P("loc.log", "stub 27 行 ≤100 上限。")),
 "L9": ("pass", T("v2/tests/test_lock_trust_root.py::test_trust_root_line_budget",
   "lock_trust_root.py（信任根/自锁基线）行数 ≤200；同文件校验哈希篡改/缺失、审批复合度/自批/缺字段。")),
 "L10": ("fail", GAP(
   "种子核心不含完整模块实现/完整管线/四入口/业务算子模板——无静态扫描核对该清单。",
   "种子超范围内容未被自动排查。",
   "补种子核心内容白名单扫描，超出部分必须由 L1 生成并断言。")),

 # ---- E 引擎 ----
 "E1": ("pass", T("v2/tests/test_engine.py::test_delivery_follows_subscription_table",
   "引擎五件事：投递/背压传导/字节快照/图版本切换/唯一定时器；test_engine 12 项覆盖投递、扇出链、背压、快照哈希、篡改拒绝、定时续订/非法注册/堆快照隔离/确定性。")),
 "E2": ("pass", T("v2/tests/test_engine.py::test_engine_has_no_kind_branching",
   "订阅表为数据，循环内无 if kind== 式分支；投递按订阅表。")),
 "E3": ("pass", T("v2/tests/test_engine.py::test_snapshot_is_byte_level_and_hash_checked",
   "快照按 body_id 逐节点字节级存取并哈希校验；篡改快照被拒绝；引擎不解析 state 内容。")),
 "E4": ("pass", T("v2/tests/test_materializer.py::test_delta_math_is_pure_integer_and_clock_free",
   "引擎不持有业务状态/事件历史/共享可变账本；增量为纯整数、无时钟、无缓存账本。")),
 "E5": ("fail", GAP(
   "‘扩展点只有两个（新增统一体、替换流实现）’无源码枚举或测试核对；其余扩展路径未被排除。",
   "扩展点边界未被证明收敛。",
   "补扩展点白名单源码核对与负向用例。")),
 "E6": ("pass", T("v2/tests/test_engine.py::test_timer_renew_before_publish",
   "全局唯一定时器堆，注册 (body_id, kind, interval, end_time)；非法注册被拒绝。")),
 "E7": ("pass", T("v2/tests/test_engine.py::test_timer_renew_before_publish",
   "触发顺序先续订、再发布 TimerEvent；test_stage2_delay_feedback 续订保持节拍用例同向佐证。")),
 "E8": ("pass", T("v2/tests/test_signal_pool.py::test_s7_pool_fn_never_returns_next_trigger",
   "定时器不调统一体 fn、不等处理结果、不返回 next_trigger；pool fn / delay fn 均不返回下一触发。")),
 "E9": ("pass", T("v2/tests/test_engine.py::test_timer_heap_is_not_snapshotted",
   "定时器堆不快照；回放靠重放 TimerEvent/重建注册堆。")),
 "E10": ("fail", GAP(
   "‘递归在 fn 内完成、引擎只调顶层、不感知递归深度’无直接测试；递归深度边界未被核对。",
   "递归职责边界未被测试守护。",
   "补嵌套子体调用用例，断言引擎不感知递归深度、递归在统一体 fn 内闭合。")),

 # ---- U 结构与协议 ----
 "U1": ("pass", T("v2/tests/test_dashboard_view.py::test_eight_fields_and_required",
   "8 字段 id/fn/state/subscribe/produce/timer/children/ui；bootstrap-probe schema_S body_allowed_eight 恰为这 8 项，无第 9 字段。")),
 "U2": ("pass", T("v2/tests/test_body_form.py::test_c1_subscribe_derives_in_port",
   "必填 3（id/fn/ui）、可变 5（state/subscribe/produce/timer/children）；缺 fn/ui 在 formation_block 被拒。")),
 "U3": ("pass", T("v2/tests/test_formation_block.py::test_duplicate_id",
   "R1 id 全局唯一；缺失/重复/父子子体重复 id 均被拒。")),
 "U4": ("pass", T("v2/tests/test_env_rules.py::test_l2_fn_raises_fails_contract",
   "R2 fn 签名 (state,events)->(state,events)；效果仅 StateUpdate/EventProduce；fn 抛错/越界违反契约被环境规则拦下。")),
 "U5": ("pass", T("v2/tests/test_formation_block.py::test_undeclared_stream",
   "R3 subscribe/produce 引用的流必须已声明；未声明流被拒。")),
 "U6": ("pass", T("v2/tests/test_formation_block.py::test_timer_interval_zero",
   "R4 timer 合法：interval>0、end_time>now；interval 为 0、end_time 已过被拒。")),
 "U7": ("pass", T("v2/tests/test_signal_pool.py::test_s6_children_state_is_real_not_decorative",
   "R5 children 子体递归符合本协议；子体状态真实、快照往返、同源输入回放字节一致。")),
 "U8": ("pass", T("v2/tests/test_body_form.py::test_c10b_configured_field_requires_element_coverage",
   "R6 ui 覆盖所有已填字段（subscribe/produce/fn/state/timer/children）；字段已配而 ui 无元素被拒。")),
 "U9": ("pass", T("v2/tests/test_formation_block.py::test_missing_ui",
   "R7 ui 不可空；缺 ui / 空 ui 被拒。")),
 "U10": ("pass", T("v2/tests/test_body_form.py::test_c4_state_derives_state_region",
   "R8 有 state 则 ui 必须有 state 区。")),
 "U11": ("pass", T("v2/tests/test_stage2_delay_feedback.py::test_s5_loop_has_all_four_stages_and_closes",
   "R9 双向订阅（共价键）必须经延迟统一体打断；闭环反馈环经 delay_feedback 四阶段闭合。")),
 "U12": ("pass", T("v2/tests/test_formation_block.py::test_depth_over_4",
   "R10 children 深度 ≤4；超限被拒。")),
 "U13": ("pass", T("v2/tests/test_formation_block.py::test_children_over_capacity",
   "R11 单层容量 K:2/L:8/M:18/N:32；超容量、槽位重叠被拒（hund_slot_overlap）。")),
 "U14": ("pass", T("v2/tests/test_t28_bytes.py::test_all_artifacts_byte_identical_to_regeneration",
   "R12 产物哈希==重生成哈希；产物带 GENERATED 头+哈希；篡改产物被检出、同源两次 store 哈希一致。")),
 "U15": ("pass", T("v2/tests/test_stage2_fullspace.py::test_bit_weights_reproduce_all_32_documented_rows",
   "32 形态表复现；F00/F16 非法，其余 30 合法往返；三表示一致；非法形态被拒。")),
 "U16": ("pass", T("v2/tests/test_formation_block.py::test_legal_config_passes",
   "八隅体饱和（必填齐 + R1–R12 通过）才稳定；不稳定配置生成失败（legal config 通过 + 各违规用例被拒反向佐证）。")),

 # ---- K 键合/拓扑/容量 ----
 "K1": ("pass", T("v2/tests/test_formation_block.py::test_bonding_no_upstream",
   "上游有 produce 且下游有 subscribe 键合才合法；无上游键合/有输入无输出被拒。")),
 "K2": ("pass", T("v2/tests/test_formation_block.py::test_child_duplicate_of_parent_id",
   "泡利不相容：全局 id 唯一，不同父体子体间同一 id 也被拒。")),
 "K3": ("pass", T("v2/tests/test_formation_block.py::test_hund_slot_overlap",
   "洪特规则：同父体子体占不同槽位不重叠；槽位冲突被拒。")),
 "K4": ("pass", T("v2/tests/test_stage2_delay_feedback.py::test_s5_loop_has_all_four_stages_and_closes",
   "反馈环必须经显式延迟统一体打断；无延迟双向环被环境/阵法拒绝（闭环用例经 delay 体成立）。")),
 "K5": ("pass", T("v2/tests/test_k5_soft_warning.py::test_k5_warning_is_soft_not_in_problems",
   "能量最低（叶子优先）：复合过多为软告警，进 warning 通道而不判失败、不进 problems。")),

 # ---- M 元统一体与生成 ----
 "M1": ("pass", SRC("v2/meta/meta_body.py:38",
   "元统一体六件通用事（配置解释/资源加载/协议组合/渲染/校验/管线）为常数核心；六件事由 meta_body 签名与 dashboard_view 等测试承载。")),
 "M2": ("fail", GAP(
   "‘元统一体只读写 8 槽、无类型分支/片段语义分类/内容解析’无专用测试；codegen.py 仍按 behavior kind 具名分支（见 M3）。",
   "无类型分支/无内容解析的纪律未被测试守护。",
   "补 meta 源码扫描：无类型分支、无片段分类、无内容解析；移除 codegen 具名 kind 分支或改为配置驱动。")),
 "M3": ("fail", GAP(
   "提交 HEAD 的 v2/meta/codegen.py 仍按 behavior kind 具名分支（rolling_indicator/delay_feedback/dashboard_view/signal_pool/factor_perf 等）；工作树未提交拆分把这些分支移入 v2/resources/codegen_templates.py，但三线归属仍缺白名单/扫描门禁证明。",
   "代码线混入具体业务名，违反‘代码线不含算子/模板/schema/流名’。",
   "补静态扫描证明 meta 代码线无具体业务名；将具名分支改为资源/配置驱动。")),
 "M4": ("fail", GAP(
   "‘只依赖 8 不变量白名单、白名单外 import 链接失败’无 import 白名单测试；meta 尚引入 yaml/pathlib/ui 设计模块等。",
   "依赖白名单未被门禁守护。",
   "补 import 白名单校验与越界 import 失败用例。")),
 "M5": ("fail", GAP(
   "‘新增算子/模板/schema/形态/看板/视图→meta 行数 diff=0’无跨新增用例的行数 diff 测试；当前仅 loc 常数快照。",
   "元核心不随业务膨胀的承诺缺回归证据。",
   "补新增业务体后 meta 行数 diff=0 的对照测试。")),
 "M6": ("fail", GAP(
   "代码线/资源线/配置线三线分离无白名单/扫描核对证据。",
   "三线归属边界未被守护。",
   "补三类归属源码清单与越界引用校验。")),
 "M7": ("fail", GAP(
   "三条配置铁律（只引用资源不内联/只声明组合不描述过程/只含数据不含逻辑）中 R3‘只含数据不含逻辑’无静态扫描核对。",
   "配置含逻辑的风险未被自动排查。",
   "补配置纯数据扫描，内联实现/过程描述/逻辑语句均被拒。")),
 "M8": ("pass", T("v2/tests/test_resource_protocol.py::test_every_registered_operator_schema_is_describable",
   "五类资源统一 ResourceProtocol：key/kind/version/paramSchema/provides/requires/selfTest/describe；未知资源 KeyError 且 selftest=false。")),
 "M9": ("fail", GAP(
   "‘运行时无 lookup/parse_config/describe/expand_template’无运行期扫描/残留断言测试。",
   "运行时是否残留配置期能力未被核对。",
   "补运行期调用面扫描，断言无 lookup/解析配置/描述/模板展开残留。")),
 "M10": ("pass", T("v2/tests/test_module_switch.py::test_s14_all_off_removes_module_data_at_compile_time",
   "模块开关零成本：关闭=编译期不生成、运行时无字段、引擎侧无条目；off 标记不落产物载荷。")),
 "M11": ("pass", T("v2/tests/test_compile_elimination.py::test_pure_container_eliminated_and_children_promoted",
   "纯组织容器编译期消除为零成本转发，子体提升并保持身份/fn，端口重写并入父订阅；行为等价。")),

 # ---- B 自举 ----
 "B1": ("pass", P("bootstrap-probe.log",
   "种子生成 L1（完整元统一体）；l1_regen_equal=true，L1 产物 sha256 一致。")),
 "B2": ("pass", P("bootstrap-probe.log",
   "L1 生成 L1' 可加载运行；runtime_load 14/14 all_ok，loaded 全 true。")),
 "B3": ("pass", T("v2/tests/test_stage3_live_and_stage4_independent.py::test_stage4_independent_evidence_20_rounds_and_rollback",
   "B3：N≥20 个独立子进程（PYTHONHASHSEED 0..19）L1 产物/行为/state 哈希逐字节一致；stage4 20 轮证据。")),
 "B4": ("pass", P("bootstrap-probe.log",
   "B4：schema_S 自描述；validates_self=true、body_shape_errors=[]、rejects_invalid=true，body_count=14/stream_count=18。")),
 "B5": ("pass", P("bootstrap-probe.log",
   "B5：引擎不参与自举；engine_participates=false，engine_import_attempts=[]。")),
 "B6": ("pass", T("v2/tests/test_stage3_live_and_stage4_independent.py::test_rollback_to_seed_real_tree_roundtrip",
   "B6：自举失败可回滚到种子；真实临时产物树篡改/删除/新增/改体后快照→回滚→逐文件哈希与种子一致。")),

 # ---- V 色身与可视化 ----
 "V1": ("pass", T("v2/tests/test_formation_block.py::test_missing_ui",
   "ui 必填结构强制：无 ui 生成不出来→无统一体→无卡片；缺/空 ui 在阵法被拒。")),
 "V2": ("pass", T("v2/tests/test_body_form.py::test_c8_inheritance_keeps_template_elements",
   "ui 继承自模板统一体；可扩展、不可删除模板元素；继承后为空生成失败。")),
 "V3": ("pass", T("v2/tests/test_body_form.py::test_c10b_configured_field_requires_element_coverage",
   "功能字段↔ui 元素一一对应；配字段无元素被拒；ui 有元素而字段未配显示‘—’标灰。")),
 "V4": ("pass", T("v2/tests/test_ui_visualization.py::test_no_evidence_is_all_grey_and_grey_border",
   "运行时无真实数据→标红/灰→完成看板标未完成；无证据全灰灰框，单失败仅该格转红。")),
 "V5": ("pass", T("v2/tests/test_anomaly_rules.py::test_rule1_fires_after_3s",
   "异常标红 6 规则：有输入无输出 3s/定时在跑无输入(黄)/输出>0 下游无输入/state 快照缺失/测试失败/定时超期(黄)；19 项规则用例。")),
 "V6": ("pass", T("v2/tests/test_constraint_static_r18.py::test_v6_canvas_is_meta_ui_field_with_world_infinite_layers_primitives",
   "meta.self ui.画布：size=infinite、coordinate=world、layers=[背景,连线,卡片,浮层]、primitives 8 类（矩形/圆角矩形/圆/线段/贝塞尔曲线/文字/进度条/颜色）；连线 shape=贝塞尔曲线、particles=true；画布归属 meta.self 的 ui 字段。")),
 "V7": ("pass", T("v2/tests/test_constraint_static_r18.py::test_v7_render_frame_is_incremental_diff_not_full_replay",
   "增量帧 diff：首次 ConfigChange 帧 ops>100（541 图元）；同配置重发 ops=[] 零增量；单点 role 修改仅 1 条 update，非全量重放。")),
 "V8": ("pass", T("v2/tests/test_terminal_contract.py::test_terminal_sink_only_records_frames",
   "显示终端=引擎输出端消费者（与源端生产者对称）；不是统一体，不做 IO。")),
 "V9": ("pass", T("v2/tests/test_terminal_contract.py::test_terminal_collate_does_not_compute",
   "终端只画像素：只记录帧、collate 不计算、订阅而不产出；可替换（浏览器/TUI/桌面）。")),
 "V10": ("pass", P("v10-probe.log",
   "v10_latency_probe R18 复跑：30 轮、max 4.931ms / p95 4.837ms / median 4.6391ms < 25ms，all_under_limit=true；测试 test_v10_config_to_canvas_server_push_under_25ms 与桥接用例通过。口径：服务端全链路（不含浏览器像素绘制/网络）。留档 JSON v2/evidence/h-wb/V10-latency.json（30 轮 max 4.931ms）。")),
 "V11": ("pass", T("v2/tests/test_constraint_static_r18.py::test_v11_terminal_reads_only_frames_and_has_no_second_channel",
   "terminal/server.py 不 import v2.engine/v2.core/v2.meta；on_frame 仅 frames.append+广播，无引擎计算调用；terminal.js 只经 WebSocket 消费 RenderFrame，无第二数据通道。")),

 # ---- G 结界 ----
 "G1": ("pass", T("v2/tests/test_env_rules.py::test_l4_input_without_output_fails_property",
   "三层结界串联必经：阵法（formation）→色身（body_form）→生活环境（env rules）；任一层不过即不存在。")),
 "G2": ("fail", GAP(
   "v25 层次顺序（最外 无穷画布→协议汽泡→色身→生活环境）无结构断言；可视化测试只验布局。",
   "结界层次顺序未被证据固化。",
   "补层次结构核对，断言由外到内的层级归属与顺序。")),
 "G3": ("pass", T("v2/tests/test_formation_block.py::test_undeclared_stream",
   "阵法逐条检查 R1–R16，任一条失败即返回并输出规则编号；22 项阵法违规用例。")),
 "G4": ("pass", T("v2/tests/test_body_form.py::test_c10b_configured_field_requires_element_coverage",
   "色身 C1–C10 派生规则：配置字段→ui 元素、继承模板、缺元素生成失败；14 项色身用例。")),
 "G5": ("pass", T("v2/tests/test_env_rules.py::test_l5_upstream_missing_fails_integration",
   "生活环境 T1–T7：契约/快照/属性/集成/删除/回放一致/定时序列一致；12 项环境规则用例。")),
 "G6": ("fail", GAP(
   "结界上锁当前未闭环：lock exit 1 / LOCK_MISMATCH 12，三单 pending、approvers=[]、无 signer、seal 未执行；机制测试虽绿，但结界代码尚未被批准上锁；本轮改动已落入 HEAD 6d2f4a9（见边界核对，v2/engine 零改动）。",
   "结界代码未处于已上锁/已批准保护状态，G6 的‘已上锁’当前不成立。",
   "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试；核对 CI 白名单/钩子/审批链路全绿。")),
 "G7": ("pass", T("v2/tests/test_formation_block.py::test_depth_over_4",
   "故意违规测试 ≥7 全拦：阵法 22 + 色身 14 + 环境 12 违规用例全部被拒，远超 ≥7 阈值。")),

 # ---- T 测试与环境 ----
 "T1": ("fail", GAP(
   "测试未证明为 8 字段统一体跑在同一引擎、消费同一批事件并产出 TestResultEvent：pytest 主体为外部脚本；v2/config/bodies 14 体中无测试统一体；TestResultEvent 无生产体在引擎内产出。",
   "‘测试是统一体而非外挂脚本’的核心口径未被证据覆盖。",
   "在配置中注册 8 字段测试统一体，于同引擎消费事件并产出 TestResultEvent，补端到端用例。")),
 "T2": ("fail", GAP(
   "L1 黑盒/L2 镜像/L3 注入/L4 白盒/L5 时间旅行五层测试能力无分层报告或用例；layers.log 的 L1–L5 是代码分层，非测试能力层。",
   "五层测试能力缺失证据。",
   "补五层测试能力对照与各层代表用例，形成五层报告。")),
 "T3": ("pass", P("test-first-gate.log",
   "先测后开发门禁：21 对 test/impl mtime+sha256 留档 ok、0 违规；test_first_gate 拒绝违规并定位用例通过。覆盖范围限于留档 21 对，不证明全部业务先测。")),
 "T4": ("pass", T("v2/tests/test_materializer.py::test_s8_snapshot_plus_replay_is_byte_identical",
   "回放一致：同快照+同事件重放→字节一致；经引擎回放交付的 store 字节一致。")),
 "T5": ("pass", T("v2/tests/test_stage2_delay_feedback.py::test_sc6_timer_event_time_equals_wall_clock_and_replay_matches",
   "定时序列一致：回测事件时间=实盘 wall clock，回放匹配；两次运行定时序列一致。")),
 "T6": ("pass", T("v2/tests/test_stage2_delete.py::test_d1_sc8_delete_view__term_display_removed_rest_still_runs",
   "删除检验：删任一顶层/产出者/展开态池子体，其余仍编译运行；13 项删除用例。")),

 # ---- A 演化/版本/审计 ----
 "A1": ("pass", T("v2/tests/test_evolution_lifecycle.py::test_a1_lifecycle_only_via_api_and_audited",
   "生命周期 Draft→Validated→Generated→Tested→Published→Archived 只能经 API 转换，每次转换写审计。")),
 "A2": ("pass", T("v2/tests/test_evolution_lifecycle.py::test_a2_change_record_diff_reason_test_risk_and_atomic_rollback",
   "演化只经配置变更；一次变更原子（全成功/全回滚）；记录 diff+理由+测试结果+风险标记。")),
 "A3": ("fail", GAP(
   "‘AI 只能操作定义、不能改产物/元统一体/引擎/8 不变量、不能绕过校验发布’无越权侧门测试；仅 AI 采纳/拒绝改定义用例部分覆盖。",
   "AI 写权限边界未被完整守护。",
   "补越权改产物/元/引擎/不变量/绕校验发布的拒绝用例与侧门扫描。")),
 "A4": ("fail", GAP(
   "风险分级审批未实现：lock.py 硬性要求恰好 2 人审批，无高风险≥2/中风险≥1/低风险自动的分级路由与测试；当前三单 pending、approvers=[]。",
   "中风险/低风险审批路径无实现，分级审批口径不成立。",
   "补风险等级→审批人数路由（高 2/中 1/低自动）及对应用例，pending 审批按规则闭环。")),
 "A5": ("pass", T("v2/tests/test_evolution_lifecycle.py::test_a5_rollback_recorded_and_restores_body",
   "回滚=切回上一版配置+重新生成+恢复快照；回滚记录进审计并恢复体。")),
 "A6": ("pass", T("v2/tests/test_r16_strict_gaps.py::test_a6_restore_snapshot_refuses_without_migration_and_allows_with_major_migration",
   "破坏性 schema 变更须升主版本+migration；无 migration 拒绝恢复；降级/未升主版本被拒；带主版本+migration 放行；evolution a6 用例同向佐证。")),

 # ---- C 完成与进度 ----
 "C1": ("pass", T("v2/tests/test_r16_strict_gaps.py::test_stage3_every_template_has_observed_downstream_or_sink_effect",
   "完成=六件事：产物存在/重生成哈希一致/测试通过/端到端真实数据/快照恢复/删除他者仍跑；stage3 100 模板 six 全 true，85 事件+15 汇副作用全部观测，无下游/汇副作用为 0 的模板（stage3-live-deploy.log）。")),
 "C2": ("fail", GAP(
   "‘六件事不看 AI 声明、看系统证据（引擎事件/校验器输出/画布真实数据）’无‘声明不计入、只计系统证据’的判定用例。",
   "证据口径未被门禁固化。",
   "补判定用例：仅引擎事件/校验器/画布数据计入完成，AI 声明不产生完成状态。")),
 "C3": ("fail", GAP(
   "‘进度=绿色统一体数/总数，由系统计算、AI 改不了’无进度计数计算/防篡改测试。",
   "进度计算口径未被证据守护。",
   "补进度=绿/总数的系统计算用例与防篡改断言。")),
 "C4": ("fail", GAP(
   "5 秒判单卡 / 5 分钟判全系统的判定窗口无时延探针或日志；异常规则阈值为 3s，5s/5min 判时无实测。",
   "看板判时 SLA 未取得直接证据。",
   "补单卡 5s / 全系统 5min 判定时延探针与样例日志。")),
 "C5": ("pass", T("v2/tests/test_pipeline_e2e.py::test_config_change_updates_canvas_within_budget",
   "配置变更→同一事件驱动画布同步；干预=改配置=画布变=下一事务生效，不中断；闸门/面板随配置变更更新。")),
}

# ---------- 解析 99 条约束 ----------
md = (ROOT / "v2/docs/2-约束总表.md").read_text(encoding="utf-8")
groups = []; cur_group = None; in_conflict = False
for line in md.splitlines():
    if line.startswith("## 文档间冲突"):
        in_conflict = True
    g = re.match(r"## 第 \d+ 组 · (.+)", line)
    if g:
        cur_group = g.group(1); continue
    if in_conflict:
        continue
    m = re.match(r"\|\s*([SLEUKMBVG TAC]\d+)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|", line)
    if m and cur_group:
        groups.append({"id": m.group(1), "group": cur_group,
                       "text": m.group(2).strip(), "source": m.group(3).strip()})

for c in groups:
    v, ev = CON[c["id"]]
    c["verdict"] = v
    c["evidence"] = ev
assert len(groups) == 99, f"constraints={len(groups)}"

# ---------- 17 需求逐条（严格二元 + 直接证据/缺口） ----------
REQ = {
 "REQ-01": ("fail",
   [P("pytest-full.log", "574 passed / 0 failed（195.28s）；治理测试 23 passed；unittest discover 10 OK。")],
   ["最终验收未在治理闭环下达成：审批 pending、seal 未封（NC-08/NC-12）；托管 v2-seal 最新运行仍针对 48e38b1、第 6 步锁失败、后续 skipped，HEAD 6d2f4a9 未重跑托管（P2-c）；T2-8 独立性保留（P2-e）。"],
   "活系统技术闭环有测试证据，但最终放行须人类终审与治理封存，本轮不判通过。"),
 "REQ-02": ("pass",
   [T("v2/tests/test_pure_config_workbench.py::test_generated_executable_artifacts_present_and_loader_reads_them",
      "14 个 *.generated.py 均含 def build(params=None) 与内层 def fn(body,event,engine) 及 # hash: sha256:；可 compile；loader.lookup 返回 callable。bootstrap_probe runtime_load 14/14 all_ok、engine_participates=false（bootstrap-probe.log，本轮实跑 exit 0）。"),
    T("v2/tests/test_r16_strict_gaps.py::test_loader_prefers_generated_and_never_calls_legacy_factory_for_14_configured",
      "把 operators.factory 替换为必抛异常、loader.invalidate_generated() 后，14 个常驻体 fnRef 全部落在 _generated_refs() 或 builtin，lookup 全 callable，engine.tick/deliver 正常；codegen 源不含 factory import。"),
    SRC("v2/meta/codegen.py", "codegen 已删除 from v2.resources.operators import factory 回落分支；无 behavior 声明的探针生成不可执行占位（抛 RuntimeError，禁止回落手写注册表）。")],
   ["残差：loader 仍保留 operators RESOURCE_SCHEMAS/factory 代码路径兜底；signal_pool 子体 sdk.pool.timed_delay/sdk.pool.drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照实现/黄金向量。"],
   "14 个常驻体经生成产物加载、生成器不再回落手写注册表；残差已单列，不构成本条运行期阻断。"),
 "REQ-03": ("fail",
   [P("loc.log", "engine 332/meta 639/seed 157/formation 286/body_form 104/stub 27 全达标；verify-artifacts 0 不一致、引擎基线九文件全等。")],
   ["codegen 仍按 behavior kind 具名分支（M3 未关闭）；子体 delay/drain 在父体代码内联；无新增算子完全脱离生成/手写边界的对照用例。"],
   "‘不写产物代码/只写配置’在代码线具名分支层面未达成，判不通过。"),
 "REQ-04": ("fail",
   [T("v2/tests/test_formation_block.py::test_depth_over_4", "阵法/色身/环境违规用例在 574 全绿；故意违规 ≥7 全拦。")],
   ["P0-6 结界上锁闭环失败：lock exit 1 / LOCK_MISMATCH 12；三单 pending、approvers=[]、无 signer；seal 未执行（lock-status.log）。"],
   "结界可拦由测试支撑，但上锁治理未收口。"),
 "REQ-05": ("pass",
   [T("v2/tests/test_stage2_fullspace.py::test_bit_weights_reproduce_all_32_documented_rows",
      "32 形态表/30 合法往返/2 非法 F00+F16 被拒/三表示一致；formation 违规全部拦截；8 字段由 schema_S 白名单与 body_form 用例佐证。")],
   [], "8 字段与 R1–R16 协议覆盖由直接测试证据支撑。"),
 "REQ-06": ("pass",
   [T("v2/tests/test_materializer.py::test_s8_snapshot_plus_replay_is_byte_identical",
      "快照恢复继续跑、回放字节一致、定时序列两次一致；S9 背压 13 项、延迟反馈 34 项、全空间快照/回放/定时用例通过。")],
   [], "事件通信与确定性语义由直接测试证据支撑。"),
 "REQ-07": ("pass",
   [R("v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "真实 Chromium headless E2E：打开画布→打开配置工作台→表单转 JSON→校验 ok→测试 outputs_count=26→保存生成应用 probe.ui_r18.generated.py（含 def build）→发布 ok→审计时间线 5 条→撤销/重做→关闭工作台后运行期引擎含 probe.ui_r18 且 sink 收到帧；all_ok=true、engine_errors=[]。"),
    R("v2/evidence/h-wb/V10-latency.json", "服务端链路 30 轮 max<25ms（不含浏览器绘制/网络）；终端为引擎消费者。")],
   ["残差：<25ms 口径未含浏览器像素绘制与网络往返；E2E 覆盖模板+表单主流程，自由设计工作台逐项交互未单独复核。"],
   "可视化即开发的界面写回闭环由真实浏览器 E2E 直接证据支撑。"),
 "REQ-08": ("pass",
   [T("v2/tests/test_r16_strict_gaps.py::test_stage3_every_template_has_observed_downstream_or_sink_effect",
      "stage3 100 模板 six 全 true、下游/汇副作用全部观测；删除检验 13 项、快照往返/哈希一致用例通过。")],
   ["业务体运行于合成/临时引擎；stage3 证据 JSON 已随 HEAD 6d2f4a9 入库（见边界核对）。"],
   "六件事判据有直接测试证据，边界风险已标注。"),
 "REQ-09": ("fail",
   [P("layers.log", "分层 L1 7/L2 3/L3 6/L4 30/L5 3，unclassified=[]；test-first-gate.log 21 对 ok。")],
   ["测试统一体协议同构未证明（T1）；L1–L5 五层测试能力缺报告；先测后开发留档仅 21 对；最小桩 27 行达标。"],
   "先测后开发与测试统一体口径证据不足。"),
 "REQ-10": ("pass",
   [T("v2/tests/test_h_wb_backend_depth.py::test_ai_assist_reject_and_adopt_only_change_definition",
      "ConfigChange 事务原子应用；AI 采纳/拒绝只改定义；无第 9 字段、无第二数据通道由协议用例约束。")],
   ["完整 AI 面板/审计链/协作界面属 NC-05/NC-01 缺口，未在本条闭环。"],
   "配置事务与 AI 防错核心口径有直接测试证据。"),
 "REQ-11": ("fail",
   [R("v2/evidence/stage4/T4-5-8-four-entry.json", "four_entries.all_ok=true；cli/api/ai/ui 四入口独立子进程、unique_pids=4；unique_digests=1、unique_artifact_digests=1；same_digest=true，四 returncode=0。"),
    T("v2/tests/test_stage3_live_and_stage4_independent.py::test_four_entry_isolated_processes_same_digests", "四入口在独立临时工作树同 payload 计算、哈希一致。")],
   ["同作者自证：四入口同哈希为仓库内部证据，无外部独立对照实现或黄金向量；入口一致性未经第三方独立来源复核。"],
   "四入口一致性有内部证据但缺外部独立对照，按证据不足判不通过。"),
 "REQ-12": ("pass",
   [P("bootstrap-probe.log", "l1_regen_equal=true、runtime_load 14/14 all_ok、engine_participates=false、validates_self=true；stage4 20 独立子进程自举+真回滚用例通过。")],
   ["T2-8 独立性保留（P2-e：未取得外部独立实现/黄金向量）。"],
   "自举环机制与回滚证据达成；独立性边界单列保留。"),
 "REQ-13": ("fail",
   [T("v2/tests/test_stage1_vertical.py::test_chain_delivers_through_three_bodies", "阶段 1 纵向打通、阶段 2 协议覆盖、阶段 3/4 用例在 574 全绿。")],
   ["阶段 0 上锁未闭环；各阶段门禁未全部关闭；四件汇报封存受治理 pending 阻塞。"],
   "五阶段顺序门禁未全部通过。"),
 "REQ-14": ("pass",
   [P("governance.log", "治理测试 23 passed；代码审计未见伪造运行数据；托管 r17 日志凭据被 GitHub 掩码 ***，无明文 token/authorization。")],
   ["锁治理按用户口径单列未闭环，不属本条‘禁造假’判定。"],
   "未见静态截图/假动画/伪造运行数据/第二通道。"),
 "REQ-15": ("fail",
   [T("v2/tests/test_stage3_stage4_growth.py::test_t3_10_linter_has_30_rules_and_detects_issue",
      "linter≥30 规则用例通过；100 模板活部署六件事归档。")],
   ["模板在合成/临时引擎运行；量化业务语义未全量闭环；signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；无外部第三方独立对照/黄金向量。"],
   "量化业务铺开的真实运行证据未全量闭环。"),
 "REQ-16": ("pass",
   [R("v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "真实浏览器 E2E 走通工作台主流程：打开工作台、表单→JSON、校验、测试、保存+生成+应用、审查+发布、审计时间线、撤销/重做、引擎消费新体；10 步全 true、4 张真实截图。"),
    T("v2/tests/test_h_wb_backend_depth.py::test_h24_ui_components_on_same_engine",
      "H/WB 后端 Definition API/工作台方法映射用例在全量 574/0 套件内通过（hwb 深度 8 项 + r9 3 项）。")],
   ["残差：E2E 覆盖模板+表单主流程；H1–H25/工作台 1–14 中部分专项交互（协作多角色、命令面板/全局搜索逐项、DSL/视图/表达式等）未在本轮走查中单独复核，按条目缺口见 H/WB 台账。"],
   "人工主入口与自由工作台主链路有真实浏览器 E2E 直接证据；未走查项单列精确缺口。"),
 "REQ-17": ("pass",
   [T("v2/tests/test_pure_config_workbench.py::test_workbench_validate_test_generate_rsi14_pure_config",
      "纯配置工作台 validate/test/generate 探针体 rsi14：tested outputs_count=17、生成 probe.rsi14.generated.py 含 build/def fn 与 hash；verify_artifacts 0 不一致。"),
    R("v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "浏览器 E2E 经界面为新统一体 probe.ui_r18 走通校验→测试→生成应用→发布；生成产物含 def build；未写入 RESOURCE_SCHEMAS（operators.py 无 ui_r18）。"),
    T("v2/tests/test_r16_strict_gaps.py::test_loader_prefers_generated_and_never_calls_legacy_factory_for_14_configured",
      "14 常驻体经生成产物加载、factory 被替换为必抛异常后 lookup 全 callable；codegen 无 factory import。")],
   ["残差：新常驻算子完全脱离生成/手写边界的对照未取得；子体 delay/drain 在父体代码内联；无外部第三方独立参照/黄金向量。"],
   "纯配置可延伸门禁在工作台探针体与浏览器 E2E 层面达成；残差已单列。"),
}

# ---------- NC 逐条 ----------
NC = {
 "NC-01": ("fail", "open", "H1–H25 人工界面：真实浏览器 E2E 已走通工作台主流程（校验/测试/生成应用/发布/审计/撤销重做/引擎消费），但部分专项交互未在本轮走查单独复核；后端 API 覆盖不等于逐项界面闭环（见 REQ-16、H/WB 台账）。"),
 "NC-02": ("fail", "open", "工作台 v2.0 验收 1–14：E2E 主流程通过；编译器/只读镜像后端用例通过，部分工作台专项交互未逐项复核。"),
 "NC-03": ("pass", "closed", "test_lock_trust_root.test_trust_root_line_budget：信任根 ≤200 行；篡改/缺失/审批复合度/自批/缺字段用例通过。"),
 "NC-04": ("pass", "closed", "K5 软告警 test_k5_soft_warning 3 项；M8 ResourceProtocol test_resource_protocol 3 项在 574 全绿。"),
 "NC-05": ("fail", "open", "A1/A2/A5/A6 用例通过；A4 风险分级审批路由缺失、A3 AI 越权侧门未守；演化/审计覆盖不全。"),
 "NC-06": ("fail", "open", "自举机制证据达成；T2-8 独立性保留（同 P2-e），外部独立参照未取得。"),
 "NC-07": ("fail", "open", "stage4 已入 v2-seal.yml 第 12 步、unittest discover 10 OK（R18 复跑）；残留缺口：先测后开发留档仅 21 对；L1–L5 五层测试能力缺独立报告。"),
 "NC-08": ("fail", "open", "P0-6 人类审批/锁闭环阻塞：三单 pending、approvers=[]、无 signer、seal 未执行（lock-status.log）。"),
 "NC-09": ("pass", "closed", "历史审核包只读；VERDICT-52/53 复算一致，未沿用 lead 自述。"),
 "NC-10": ("pass", "closed", "test_constraint_table_count：约束总表 99 条双侧一致，无陈旧 128 声明。"),
 "NC-11": ("pass", "closed", "需求源/派生约束分层保留，规范顺序未再倒置。"),
 "NC-12": ("fail", "open", "纯配置链：14 个生成产物可执行并被加载、loader 偏好生成、codegen 不再回落手写注册表、浏览器 E2E 生成应用新体；残差——signal_pool 子体 sdk.pool.timed_delay/sdk.pool.drain 在父体生成代码内联未单独注册进引擎；无外部第三方独立参照/黄金向量。"),
 "NC-13": ("pass", "closed", "固定 reviewer 独立复核流程维持，不沿用 lead 自述；本轮独立复跑取证。"),
}

# ---------- H/WB 严格判定 ----------
# 规则：
#  - mapping 标 exempt_with_basis 的条目按登记豁免依据判通过（H13/H24）；
#  - mapping 标 backend_test 且验收为纯后端能力（编译器/只读镜像/linter/编译计划）→ 映射后端测试在 574 全绿即判通过（WB9–12）；
#  - 验收依赖人工界面/工作台交互、除豁免/纯后端外专项交互未逐项复核、无等效直接证据 → fail 并写精确缺口；
#    后端路由/后端测试证据与“UI 端到端未复核”分开表述，不把已存在路由写成不存在。
WB_PASS = {"WB9", "WB10", "WB11", "WB12"}
H_PASS = {"H13", "H24"}

# 校验被映射后端测试节点真实存在于 collect-only 注册表
_COLLECT = {l.split()[0] for l in (RAW / "collect-only.txt").read_text().splitlines() if "::" in l}
def _test_exists(node: str) -> bool:
    if "::" in node:
        return node in _COLLECT
    return any(c.endswith("::" + node) for c in _COLLECT)

def hwb_entry(x: dict, kind: str) -> dict:
    mapped = x.get("backend_tests") or []
    status = x["status"]
    basis = x.get("exemption_basis")
    in_pass = x["id"] in H_PASS or x["id"] in WB_PASS
    if in_pass:
        if status == "exempt_with_basis":
            verdict = "pass"
            ev = {"kind": "exemption", "ref": "; ".join(mapped),
                  "excerpt": f"按 semantics-mapping 登记豁免依据判通过：{basis}",
                  "evidence_file": "v2/evidence/h-wb/semantics-mapping.json", "gap": None}
            note = "豁免依据已登记；界面主流程已由 R18 E2E 走通，专项交互未逐项复核。"
        else:
            verdict = "pass"
            ev = {"kind": "test", "ref": "; ".join(mapped),
                  "excerpt": "映射后端测试在 574/0 全量套件内通过；验收为纯后端能力，本轮有直接测试证据。",
                  "evidence_file": f"raw/{PYTEST_LOG}", "gap": None}
            note = "后端能力有直接测试证据；界面端到端主流程已由 R18 浏览器 E2E 走通。"
    else:
        verdict = "fail"
        ev = {"kind": "gap", "ref": "; ".join(mapped),
              "excerpt": "映射后端 API/方法测试已在 574 全绿；后端工作台写/校验/测试/生成/发布/撤销/重做路由存在（server.py L134–253）。R18 真实 Chromium E2E 已走通工作台主流程（打开工作台→表单转 JSON→校验→测试→生成应用→发布→审计→撤销/重做→引擎消费新体，all_ok=true，见 ui-e2e-evidence.json）。",
              "evidence_file": "v2/evidence/ui-e2e-r18/ui-e2e-evidence.json", "gap": {
                "desc": "本条目对应专项交互未在本轮浏览器 E2E 中单独复核；主流程已走通，不等同于该 H/WB 项逐项界面闭环已证明。",
                "impact": "该 H/WB 项在界面内未被逐项证明可完成，端到端证据不足。",
                "retest": "在工作台走查中逐项复现本条目交互并留存真实截图/日志，核对通过后再判通过。"}}
        note = "后端 API/路由测试与 E2E 主流程通过，但本条目专项交互未逐项复核，按证据不足判不通过。"
    return {"id": x["id"], "kind": kind, "status": status,
            "backend_tests": mapped, "exemption_basis": basis,
            "verdict": verdict, "evidence": ev, "note": note}

H = [hwb_entry(x, "H") for x in hwb["H"]]
W = [hwb_entry(x, "WB") for x in hwb["WB"]]

# ---------- 阶段 ----------
STAGES = [
 {"stage": "STAGE-0", "verdict": "fail",
  "gates": ["P0-1 手写核心行数", "P0-2 违规 ≥15/15 被拦", "P0-3 色身 C1–C10", "P0-4 环境 L1–L10",
            "P0-5 32 形态互测", "P0-6 结界上锁", "P0-7 真实运行两卡片", "P0-8 无伪造"],
  "sub": ["P0-1 通过（loc 全达标）", "P0-2/P0-3/P0-4/P0-5 由 574 全绿用例支撑", "P0-8 代码审计未见伪造",
          "P0-6 不通过：lock exit1/12、三单 pending、approvers=[]、无 signer、seal 未执行",
          "P0-7：真实 Chromium E2E 打开画布、引擎消费新体 probe.ui_r18、sink 收到帧（ui-e2e-evidence.json，all_ok=true）"],
  "gaps": ["上锁治理未闭环，需人类书面审批后 seal（AI 不代签/不伪造）。"]},
 {"stage": "STAGE-1", "verdict": "pass",
  "gates": ["纵向打通 3 体", "六件事证据", "删除检验"],
  "sub": ["source→calc→sink 纵向打通；纵向/删除用例在 574 全绿。"],
  "gaps": []},
 {"stage": "STAGE-2", "verdict": "fail",
  "gates": ["15 语义/10 场景", "6 体由元生成", "删除检验", "纯配置延伸门禁", "T2-8 字节一致"],
  "sub": ["协议覆盖/生成/删除/模块开关/同源用例在 574 全绿；字节一致 14/14；行为等价 12/12",
          "运行期加载校验固化进 bootstrap_probe（runtime_load 14/14 all_ok，退出条件含 all_ok）；loader 偏好生成、codegen 不回落手写注册表；浏览器 E2E 生成应用新体；T2-8 独立性保留"],
  "gaps": ["signal_pool 子体 delay/drain 在父体生成代码内联、未单独注册进引擎；外部独立实现/黄金向量未取得。"]},
 {"stage": "STAGE-3", "verdict": "fail",
  "gates": ["100 模板编译", "linter≥30", "R1–R7", "活部署 100/100"],
  "sub": ["活部署 100/100 六件事归档；linter≥30 用例通过；R1–R7 true"],
  "gaps": ["模板在合成/临时引擎运行；缺手写移除对照；stage3 证据 JSON 已随 HEAD 6d2f4a9 入库。"]},
 {"stage": "STAGE-4", "verdict": "fail",
  "gates": ["B1–B4", "N≥20 等价", "回滚 B6", "引擎不参与"],
  "sub": ["bootstrap_probe 证据达成；20 子进程独立自举+真回滚用例通过；engine_participates=false"],
  "gaps": ["T2-8 独立性/四入口跨入口独立重生成强度保留；外部独立参照未取得。"]},
]

P_ITEMS = [
 {"id": "P0-1 / NC-08（规范 §9 P0-6 结界上锁）", "verdict": "fail", "closed": False,
  "fact": "lock status exit 1 / LOCK_MISMATCH 12；三单 pending（A-form-bit-order / B-ui-forced-visualization / C-module-switch-compile-elimination-syncviz），approvers=[]、无 signer；seal.lock 未变；seal 未执行。",
  "impact": "上锁/治理封存门禁红；不得宣布阶段通过或治理封存。",
  "reopen": "人类书面审批（≥2 人、互异、非作者）闭环后 lock.py seal 重封并重跑故意违规测试。"},
 {"id": "P2-c（托管 v2-seal 门禁）", "verdict": "fail", "closed": False,
  "fact": "托管最新运行仍针对 HEAD 48e38b108a666d47136f3cdfc568900ee6233480：CI run 50443001372 completed/success（unittest discover 与 verify_artifacts --all 步均 success）；v2-seal run 50443001375 completed/failure，第 6 步结界锁校验（含待审批检查 + 锁差量须被批准）failure，列出 12 项锁差量，第 7–12 步 loc/pytest/分层先测/R1–R7/stage3/stage4 全部 skipped。整改生产提交 6d2f4a9bc69944b4e2caaea0512701f07ace1ff6 及检出 HEAD 2d6de28049c18be0c5d1cfdc3664ba6b07bcc8cb 均尚未重跑托管。证据：v2/evidence/ci/hosted-r17/github-hosted-runs.json、v2-seal-50443001375-logs.zip、v2-seal-logs-6-step.txt；zip 与抽取文本 sha256 一致。",
  "impact": "CI 虽绿，但 v2-seal 在 P0-6 闭环前 fail-closed；不得称全部托管门禁绿。",
  "reopen": "P0-6 闭环后重封，重跑 v2-seal 使第 6 步通过、7–12 步不再 skipped。"},
 {"id": "P2-e（T2-8 独立性保留）", "verdict": "fail", "closed": False,
  "fact": "t28_behavior_compare.py 以仓库内既有手写 baseline（operators.py legacy_fn）为对照，对 12 个生成实现逐事件比较 state/outputs。独立复跑：total=12/matched=12/exact_state=12/all_equivalent=true；discrimination_self_test 5/5 变异检出（identical / state_value / output_payload / output_stream / output_extra / output_missing / state_extra_null_allowed 均判等正确）；spec_oracle_ok=true，独立 SMA 规范 oracle（_spec_oracle_sma，不引用 operators.py/生成器）生成体与 legacy 12/12 窗值相等，末窗 101.5；t28 测试通过。",
  "independence": "对照 baseline 与生成体同库同作者，非外部第三方实现；合成事件由同一工具生成；虽已补变异分辨力负向自检与独立规范 oracle，仍缺外部第三方独立参照实现或黄金向量，baseline 语义正确性未经外部独立来源复核。证据仅证明‘生成体 ≈ 库内 legacy 基线且通过内部 oracle’，不证明独立实现或外部语义正确。",
  "impact": "T2-8‘外部独立实现/黄金向量’保留未消除。",
  "reopen": "提供外部独立参照实现或黄金向量；以外部独立来源复核 baseline 语义正确性。"},
]

# ---------- 写台账 ----------
def dump(p: Path, obj):
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

req_rows = []
for rid, r in req_by_id.items():
    v, ev, gaps, note = REQ[rid]
    req_rows.append({"id": rid, "goal": r.get("goal") or r.get("text"),
                     "source": r.get("source") or "requirements-source-r6.json",
                     "verdict": v, "label": "通过" if v == "pass" else "不通过",
                     "evidence": ev, "gaps": gaps, "note": note})

nc_rows = []
for nid, n in nc_by_id.items():
    v, st, note = NC[nid]
    nc_rows.append({"id": nid, "title": n.get("title") or n.get("statement"),
                    "severity": n.get("severity") or "P1", "r6_status": n.get("review_status") or n.get("status"),
                    "verdict": v, "state": st, "closed": v == "pass", "note": note})

verdict = {
 "review_round": "R18", "reviewed_at": "2026-12-20",
 "reviewer": "fixed-reviewer-agent (AI, 非人类审批人)",
 "head": HEAD, "head_parent": HEAD_PARENT,
 "production_head": HEAD_PRODUCTION,
 "production_head_parent": "d2b13d2f1e04e4d41c97a8e5087188be56971343",
 "head_grandparent": HEAD_GRANDPARENT,
 "boundary_note": "检出工作树 HEAD 2d6de28 为审核文档/证据提交；整改生产提交 6d2f4a9；6d2f4a9..2d6de28 仅含审核台账/证据 JSON/截图与本 reviewer 构建脚本，v2/engine 零改动，未改生产 .py/锁/审批单。工作树另存在未提交改动（非本 reviewer 编写，未 revert/未 commit）：v2/meta/codegen.py 精简为通用壳并委托到未跟踪的 v2/resources/codegen_templates.py；未跟踪 R19 工具 v2/tools/progress_board.py 与测试 v2/tests/test_progress_board_r19.py；探针/报告工具重生成的 v2/evidence/test-layers/*、v2/tests/test-first-manifest.json、v2/tests/test_constraint_static_r18.py、v2/tools/test_layers_report.py、v2/evidence/progress/progress.json。详见 raw/dirty-tree.log。",
 "method": "严格二元终审；不继承 R12–R17 宽松结论；关键命令独立复跑；逐条直接证据，证据不足/未执行即判不通过并写缺口。",
 "final_verdict": "不通过", "final_verdict_label": "不通过 / 不合格",
 "measured": {
   "pytest_full": "574 passed, 0 failed, 195.28s (pytest-full.log)",
   "governance": "23 passed (governance.log)",
   "unittest_discover": "10 tests OK (unittest-discover.log)",
   "lock": "exit 1, LOCK_MISMATCH 12 (lock-status.log)",
   "verify_artifacts": "exit 0, 0 不一致; 引擎基线九文件全等 (verify-artifacts.log)",
   "ci_r1_r7": "R1–R7 true (ci-r1-r7.log)",
   "loc": "engine 332 / meta 639 / seed 157 / formation 286 / body_form 104 / stub 27 (loc.log)",
   "layers": "L1 7 / L2 3 / L3 6 / L4 30 / L5 3, unclassified=[] (layers.log)",
   "first_gate": "21 对 ok, 0 violation (test-first-gate.log)",
   "bootstrap": "l1_regen_equal=true; runtime_load 14/14 all_ok; engine_participates=false; validates_self=true (bootstrap-probe.log)",
   "stage3": "100/100 live_effect_observed; 85 event + 15 sink; zero_unexpected=[]; six 全 100 (stage3-live-deploy.log)",
   "stage4": "B1/B2 true; B3 20 子进程 L1/行为哈希全等; B4 schema 自描述; rollback_ok=true; rollback_tree_identical=true (stage4-independent.log)",
   "t28_behavior": "12/12 matched, exact_state 12, all_equivalent=true; discrimination_self_test 5/5; spec_oracle_ok=true (t28-compare.log)",
   "ui_e2e": "真实 Chromium headless：10 步全 true、engine_errors=[]；4 张 1440×900 PNG；probe.ui_r18 进引擎、sink 收帧 (ui-e2e-evidence.json)",
   "hosted": "托管最新运行仍针对 48e38b1：CI 50443001372 success；v2-seal 50443001375 failure step6 (12 锁差量); 7–12 skipped；HEAD 6d2f4a9 未重跑托管"
 },
 "counts": {},
 "blocking_items": [p["fact"] for p in P_ITEMS if p["verdict"] == "fail"],
 "p_items": P_ITEMS,
}
verdict["counts"] = {
 "requirements_pass": sum(1 for x in req_rows if x["verdict"] == "pass"),
 "requirements_fail": sum(1 for x in req_rows if x["verdict"] == "fail"),
 "constraints_pass": sum(1 for c in groups if c["verdict"] == "pass"),
 "constraints_fail": sum(1 for c in groups if c["verdict"] == "fail"),
 "H_total": 25, "H_pass": sum(1 for x in H if x["verdict"] == "pass"), "H_fail": sum(1 for x in H if x["verdict"] == "fail"),
 "WB_total": 14, "WB_pass": sum(1 for x in W if x["verdict"] == "pass"), "WB_fail": sum(1 for x in W if x["verdict"] == "fail"),
 "nc_total": 13, "nc_closed": sum(1 for x in nc_rows if x["closed"]), "nc_open": sum(1 for x in nc_rows if not x["closed"]),
}

dump(R18 / "verdict.json", verdict)
dump(R18 / "progress.json", {
 "round": "R18 严格终审", "reviewed_at": "2026-12-20", "verdict": "VERDICT-57",
 "head": HEAD, "head_parent": HEAD_PARENT, "production_head": HEAD_PRODUCTION,
 "final_acceptance": "不通过",
 "verified_requirements": f"{verdict['counts']['requirements_pass']}/17",
 "green_bodies": "14/14 常驻+生成业务体；100/100 模板活部署（测试证据；合成/临时引擎）；浏览器 E2E 新体 probe.ui_r18 进引擎",
 "open_items": [p["fact"] for p in P_ITEMS],
 "p2e_verdict": "未关闭（保留）：行为等价于库内 legacy 基线，已补变异分辨力负向自检+独立规范 oracle；外部独立实现/黄金向量仍未取得。",
 "r17_reference": "VERDICT-56 / R17 台账仅作只读引用，本轮独立复跑不沿用其结论。",
})
dump(R18 / "stage-ledger.json", {"stages": STAGES})
dump(R18 / "requirements-ledger.json", {"total": 17, "requirements": req_rows})
dump(R18 / "nc-ledger.json", {"total": 13, "ncs": nc_rows})
dump(R18 / "constraints-ledger.json", {"total": 99, "constraints": groups})
dump(R18 / "hwb-ledger.json", {"H_total": 25, "WB_total": 14, "H": H, "WB": W,
                               "summary": hwb["summary"]})

print("ledgers written")
print("counts", verdict["counts"])
