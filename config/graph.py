"""图 DSL：把 JSON 描述编译为扁平统一体表与订阅表（引擎唯一入口装配）。"""

from __future__ import annotations

import copy
import importlib
from dataclasses import dataclass, field

from bodies.business import (
    AdjustmentBody,
    AltDataSourceBody,
    AttributionBody,
    BarRouterBody,
    ClockSourceBody,
    CorporateActionSourceBody,
    CrossSectionNormalizerBody,
    DataSnapshotterBody,
    DeduplicatorBody,
    DrawdownControllerBody,
    EventFeatureBody,
    EventDrivenSignalBody,
    FactorCombinerBody,
    FundamentalSourceBody,
    LiquidityEstimatorBody,
    LookaheadCheckerBody,
    MacroSourceBody,
    MeanReversionSignalBody,
    MLInferenceBody,
    SurvivorshipAdjusterBody,
    FactorICBody,
    IndexConstituentSourceBody,
    BarValidatorBody,
    BusinessHotspotScan,
    BusinessHotspotScore,
    CalendarBody,
    CashManagerBody,
    ConstraintHandlerBody,
    DualMaSignalBody,    FieldNormalizerBody,
    FillHandlerBody,
    MarketSourceBody,
    MatcherBody,
    MetricsReportBody,
    MissingValueHandlerBody,
    MomentumFactorBody,
    OrderIntentBody,
    OrderRouterBody,
    OutlierDetectorBody,
    PerformanceBody,
    PortfolioOptimizerBody,
    PositionLedgerBody,
    RankingSignalBody,
    RebalanceSchedulerBody,
    RiskDrawdownBody,
    RiskGateBody,
    SignalConflictResolverBody,
    SignalDecayBody,
    SignalSmootherBody,
    StrategyAllocatorBody,
    TargetPositionGeneratorBody,
    ConcentrationLimitBody,
    IndustryExposureLimitBody,
    VolatilityTargetingBody,
    LiquidityRiskBody,
    CorrelationRiskBody,
    ComplianceCheckBody,
    CircuitBreakerBody,
    StressTesterBody,
    RiskBudgetAllocatorBody,
    OrderSplitterBody,
    OrderStateTrackerBody,
    OrderRetrierBody,
    OrderAmenderBody,
    OrderPrioritizerBody,
    ExecutionAlgoSelectorBody,
    OrderAuditorBody,
    VWAPExecutorBody,
    TWAPExecutorBody,
    POVExecutorBody,
    IcebergExecutorBody,
    SmartOrderRouterBody,
    SlippageEstimatorBody,
    ExecutionAnalyzerBody,
    TransactionCostModelBody,
    MarginCalculatorBody,
    AccountReconcilerBody,
    CorporateActionProcessorBody,
    MultiAccountManagerBody,
    AttributionAnalyzerBody,
    TCAAnalyzerBody,
    RealtimeMonitorBody,
    StrategyHealthMonitorBody,
    MetricsExporterBody,
    TimeAlignerBody,
    TimingSignalBody,
    TurnoverFactorBody,
    VolatilityFactorBody,
    WeightsBody,
)
from bodies.delay import DelayBody
from bodies.demo import (
    DemoClock,
    DemoMapper,
    DemoSink,
    HotspotScan,
    HotspotScore,
)
from bodies.pool_demo import SignalThresholdBody
from bodies.view import VIEW_ROLE_KINDS, ViewBody
from engine.body import Body
from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    ORDER_CAUSAL,
    ORDER_FIFO,
    SEM_COMMAND,
    SEM_DELTA,
    SEM_SNAPSHOT,
    StreamSpec,
)
from engine.envelope import new_event
from sdk.composite import CompositeBody
from sdk.container import ConfigError, annotate, container_from_dict, validate_container
from sdk.forwarder import ForwardBody
from sdk.materializer import MaterializerBody
from sdk.pool import PoolBody
from config.typesystem import assert_types

VALID_ORDER = (ORDER_FIFO, ORDER_CAUSAL)
VALID_BUFFER = (BUFFER_BOUNDED, BUFFER_LATEST)
VALID_SEMANTICS = (SEM_SNAPSHOT, SEM_DELTA, SEM_COMMAND)


@dataclass
class CompiledGraph:
    """编译结果：流清单、可交给引擎的扁平统一体、订阅来源与问题记录。"""

    version: str
    streams: list
    bodies: list
    issues: list
    source_subscriptions: dict
    dsl: dict = field(default_factory=dict, repr=False)
    expanded: bool = False
    seed_states: dict = field(default_factory=dict, repr=False)
    eliminations: list = field(default_factory=list)
    port_decls: dict = field(default_factory=dict, repr=False)


# ---- 类型工厂注册表（可扩展） ----
def _apply_common(body, node, node_type) -> None:
    """把 DSL 通用字段写回统一体（复合体的订阅/产出由并集派生，不覆盖）。"""
    body.id = str(node["id"])
    if node.get("label"):
        body.label = str(node["label"])
    if not isinstance(body, CompositeBody):
        if "subscribe" in node:
            body.subscribe = [str(name) for name in node["subscribe"]]
        if "produce" in node:
            body.produce = [str(name) for name in node["produce"]]
    body.dsl_type = node_type
    body.dsl_role = str(node.get("role") or "")


# ---- v4.0 完备性骨架·模块开关：11 键；四键编译生效（subscribe/produce/timers/children），
# ---- 七键声明镜像（snapshot/migration/observe/view/ui/persist/control）；引擎零改动。----

MODULE_KEYS = (
    "subscribe", "produce", "timers", "children", "snapshot", "migration",
    "observe", "view", "ui", "persist", "control",
)

# ---- v4.0 M7/M11 平台流常量（v3-6 P0-3）：指标/控制流与事件 kind。
# ---- kind 避开 "ctrl." 前缀（linter 对非 graph.switch 的 ctrl.* 产出报 error）。----
METRICS_STREAM = "sys.metrics"
METRICS_KIND = "Mtr"
CONTROL_STREAM = "sys.control"
CONTROL_KIND = "sys.control"
CONTROL_ACTIONS = ("enable", "disable", "hot_update")
VIEW_KIND = "view.changed"
# 任务 4（P0-6 生命周期）：内部生命周期流——定义库七函数请求/产出事件唯一
# 通道（kind 全集见 LIFECYCLE_KINDS）。仅注册总线（run.py _mount），不进
# compile_graph 产物：编译口径/设计器视图/linter 均不感知（tests/test_bench
# 配置流数、test_m5_visual、test_designer 编译视图全不动）。
LIFECYCLE_STREAM = "sys.lifecycle"
LIFECYCLE_KINDS = frozenset({
    # 请求（doc C §4.1 链路表 / 任务 4.5；migrate_designs 为 4.6 迁移入口，
    # publish_design/rollback_design 为 4.6 设计收口——定义库唯一写者口径下
    # 设计版本写入同样经 sys.lifecycle）
    "create_definition", "patch_definition", "archive_definition",
    "restore_definition", "validate", "run_tests", "generate", "publish",
    "migrate_designs", "publish_design", "rollback_design",
    # 任务 9（P1-9 迁移向导）：迁移脚本写入走生命周期（A19 审计留痕；
    # registry 体派发 → DefinitionStore.write_migration，definitions/ 唯一写者）
    "write_migration",
    # 任务 10（P1-10 测试面板）：测试结果事件（doc C §5.3 TestResultEvent；
    # 测试器体 TesterBody 产出，registry 体承接写回——请求-结果关联
    # meta.request 同 definition.changed 先例）
    "test.result",
    # 产出（registry/gate/audit 体）
    "definition.changed", "gate.result", "audit.record",
    # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体产出——索引更新事件
    # （视图角色订阅注册表事件后的镜像广播；任务 12.7 ⑤ 端到端链
    # DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser 的中继事件）
    "index.updated",
    # 任务 3（v3-7 P3/H33 协作）：协作体中继事件（sys.collab 单一通道产出，由
    # _drain_collab 直投 sys.lifecycle——审计体每操作一行留痕）与锁冲突事件
    # （definition_http patch/publish 前置检查直投——请求即审计留痕）。
    "collab.changed", "lock_conflict",
    # 任务 5（v3-7 P5/H13 发布向导）：定义回滚＋自动重新生成请求（doc
    # D:196-197 选目标版本→回滚→自动重新生成→审计；registry 体派发 →
    # DefinitionStore.rollback_definition/generate_artifacts——审计体逐
    # 事件一行，恰 rollback＋regenerate 两条留痕，判据 3）
    "rollback", "regenerate",
})
# 任务 5（P0-1 平台即统一体）：设计器六体内部流——设计器自身也长在统一体
# 树上（bodies/designer.py 六体：input_source/designer/validator/compiler/
# renderer/problem_view）。单一通道 sys.designer.bus（Cmd 请求与 Evt 产物共
# 流，sys.lifecycle 先例）；kind 全集见 DESIGNER_KINDS。仅注册总线（run.py
# _mount 装配六体），不进 compile_graph 产物：编译口径/遥测/回放均不感知。
DESIGNER_BUS_STREAM = "sys.designer.bus"
TIMER_TICKS_STREAM = "timer.ticks"  # 引擎标准定时流（engine/core.py TIMER_STREAM 同值）
DESIGNER_KINDS = frozenset({
    # 请求（HTTP POST /api/designer/event 的 UI 编辑信封；经 input_source 体）
    "user.input",
    # 产出（六体链路；doc A §4 事件流：input→designer→validator/compiler→
    # renderer/problem_view）
    "model.changed", "selection.changed", "view.state", "compile.request",
    "problem.report", "compile.result", "execution.plan",
    # 任务 10（P10/H26/A-18 doc A:187「renderer ──RenderSnapshot───▶ 界面层」）：
    # renderer 产出 kind 落字面 RenderSnapshot（体层产出，引擎零涉——kind 是流
    # 载荷数据；替换成员 render.snapshot，不并存死成员）；载荷＝快照摘要八键
    # （doc A:119 对齐）。外露并入 /api/status 既有 status_view 聚合（spec §4-2
    # 终局裁定；无新通道）。
    "RenderSnapshot",
    # 任务 9（P9/H25 doc A §4:172-175 设计面四视图体）：求值源事件（POST
    # /api/designer/expression 求值成功后 System.console_eval_record 投递——
    # console_view 历史物化）＋四视图体产出（回投总线后无人消费、同轮排空
    # 静止，RenderSnapshot 先例）。
    "console.eval",
    "view.timer", "view.snapshot", "view.refactor", "view.console",
})
# UI 编辑 kind（信封 payload.kind，12 项）：set_model 为提交主路径（ops.js
# 纯渲染化后全量草稿文本提交），细粒度 kind 服务 API 契约与探针；未知 kind
# 路由层 400（与生命周期 kind 命名空间互斥——"validate" 等为 LIFECYCLE_ACTIONS）。
DESIGNER_UI_KINDS = frozenset({
    "set_model", "apply_template",
    "add_node", "move_node", "delete_node",
    "connect", "disconnect",
    "set_property", "delete_property",
    "select", "undo", "redo",
})
# 任务 3（v3-7 P3/H33 协作）：内部协作流——任务/变更集/锁定/批注唯一请求通道
# （kind 全集见 COLLAB_KINDS；协作体 bodies/collab.py 网关面）。仅注册总线
# （run.py _mount），不进 compile_graph 产物（sys.lifecycle 同口径：编译口径/
# 设计器视图/linter 零感知）。协作体产出 collab.changed 由 _drain_collab 直投
# sys.lifecycle 供审计留痕，不回投本流；HTTP 线程经 collab_action 持锁同步排空。
COLLAB_STREAM = "sys.collab"
COLLAB_KINDS = frozenset({
    # 请求（HTTP /api/collab/* REST → collab_action → 协作体单一通道）
    "lock", "unlock", "comment_add",
    "task_create", "task_assign", "task_transition",
    "changeset_register", "changeset_review", "changeset_merge",
})
# 装配侧内部指标流（任务 6 R1 单一数据通道）：遥测/回测/图视图输出全链路剔除，
# 业务图无需声明即可由引擎发布引擎级 MetricEvent；任务 4 增补 sys.lifecycle
# （内部平台流同口径：不出现在引擎级指标载荷 watermarks 行/回放帧流增量）；
# 任务 5 增补 sys.designer.bus（同口径：设计器事件不出现在遥测/回放口径）；
# 任务 12（P1-12＋12.7 平台九体）增补 sys.artifacts（同口径：装配侧注册的
# 平台生成流——生成器体产出，不出现在遥测/回放口径，golden 基线不漂移）；
# 任务 3（v3-7 P3/H33 协作）增补 sys.collab（同口径：协作请求/产出不出现在
# 遥测/回放口径，golden 基线不漂移）。
INTERNAL_STREAMS = frozenset({
    METRICS_STREAM, LIFECYCLE_STREAM, DESIGNER_BUS_STREAM, "sys.artifacts",
    COLLAB_STREAM,
})


def _module_flag(name: str, body_id: str, raw) -> bool:
    """单键归一：bool 或 {"on": bool} → bool；非法值在配置期报错（v4.0 C13）。"""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, dict) and isinstance(raw.get("on"), bool):
        return raw["on"]
    raise ConfigError(
        "模块开关 %s 必须是布尔或 {on: 布尔} 对象（统一体 %s）: %r" % (name, body_id, raw)
    )


def _node_module_flags(node) -> dict:
    """节点 modules 标志归一：顶层节点已归一（值恒布尔），嵌套子节点未经
    normalize_dsl_modules，须本地按同一规则归一（非法形状配置期报错）。"""
    modules = node.get("modules") if isinstance(node, dict) else None
    if not isinstance(modules, dict):
        return {}
    body_id = str(node.get("id") or "?")
    return {
        str(key): _module_flag(str(key), body_id, value)
        for key, value in modules.items()
    }


def _declares_migration(node) -> bool:
    """迁移机件声明探测（M6）：顶层 migration 键或 state.migration 键已声明。

    声明=键存在（空迁移列表也算声明了迁移机件——零步骤的机件仍是机件）。
    state.version（固定 schema 版本）不算迁移机件——固定版本恰是
    migration=off 的语义（版本声明了但无迁移键，合法）。
    """
    state_decl = node.get("state") if isinstance(node.get("state"), dict) else {}
    return "migration" in node or "migration" in state_decl


def normalize_dsl_modules(dsl):
    """v4.0 模块开关归一化：深拷贝 DSL，modules 归一为 {模块名: 布尔}。

    生效键剔除（编译期不生成，v4.0 §3.2）：timers=off → 删节点定时声明；
    children=off → 删子体声明（v3-6 合法化：children=off 的复合体编译为
    无子体叶子体，子体数 0）；migration=off 且节点声明了迁移机件
    （migration / state.migration 非空）→ 配置期 ConfigError（M6：声明
    迁移却关闭迁移模块属自相矛盾配置）。订阅/产出在 ctx.build 后处理
    覆盖（工厂可能从 params 派生，须构建后清空）。幂等；调用方 DSL
    不被原地改写。
    """
    out = copy.deepcopy(dsl) if isinstance(dsl, dict) else dsl
    nodes = out.get("bodies") if isinstance(out, dict) else None
    if not isinstance(nodes, list):
        return out
    for node in nodes:
        if not isinstance(node, dict) or "modules" not in node:
            continue
        body_id = str(node.get("id") or "?")
        modules = node.get("modules")
        if not isinstance(modules, dict):
            raise ConfigError("modules 必须是 {模块名: 布尔} 对象（统一体 %s）" % body_id)
        flags = {}
        for key, raw in modules.items():
            if key not in MODULE_KEYS:
                raise ConfigError(
                    "未知模块开关 %r（统一体 %s；可用: %s）"
                    % (key, body_id, ", ".join(MODULE_KEYS))
                )
            flags[key] = _module_flag(key, body_id, raw)
        node["modules"] = flags
        if not flags.get("children", True) and "children" in node:
            # M4（v3-6）：children=off 合法——子体声明剔除，编译产无子体叶子体。
            del node["children"]
        if not flags.get("timers", True) and "timers" in node:
            del node["timers"]
        if not flags.get("migration", True) and _declares_migration(node):
            raise ConfigError(
                "migration=off 与迁移声明互斥（统一体 %s 声明了迁移机件"
                "却关闭 migration 模块）" % body_id
            )
    return out


def _apply_module_switches(body, node) -> None:
    """v4.0 模块开关生效半边（工厂构建后执行）：编译期消解，运行期无分支。

    复合统一体的订阅/产出由子体并集派生，父体关闭属无意义配置，配置期报错。
    生效半边（v3-6 P0-3）：
      - subscribe=off → 订阅清空（M1：不占订阅表条目）；
      - produce=off → 产出/出类清空 + fn 包装丢弃输出事件（M2：下游 0 事件，
        状态演化保留；包装只消解「2 元组 + 列表」的良构结果，非良构结果
        原样透传——fn 契约检查仍能捕获违约）；
      - timers=off → 两条注册路径实例级清空（M3：不占定时器堆）；
      - snapshot=off → snapshot_parts 编译期置空（M5：引擎 _snapshot 零写入，
        store.ids 不含该体；持久化落盘与恢复自然跳过）；
      - view=off → fn 包装滤除 view.changed 输出 + 出类剔除 + ViewBody
        change_stream 置空并从产出摘除（M8：不产出渲染快照事件）。
    声明键只登记 body.modules（/api/graph bodies[].modules 镜像），无运行期分支。
    """
    modules = node.get("modules")
    if not isinstance(modules, dict):
        return
    flags = _node_module_flags(node)
    body.modules = dict(flags)
    if isinstance(body, CompositeBody):
        for key in ("subscribe", "produce"):
            if not flags.get(key, True):
                raise ConfigError(
                    "复合统一体 %s 的 %s 由子体并集派生，不支持模块关闭（请在子体上关闭）"
                    % (body.id, key)
                )
    if not flags.get("subscribe", True):
        body.subscribe = []
    if not flags.get("produce", True):
        body.produce = []
        body.out_kinds = []
        inner = body.fn

        def _produce_off(state, events, _fn=inner):
            result = _fn(state, events)
            if (
                isinstance(result, tuple)
                and len(result) == 2
                and isinstance(result[1], list)
            ):
                return (result[0], [])
            return result

        body.fn = _produce_off
    if not flags.get("timers", True):
        # 生效键：实例级消解两条注册路径（timer_registrations 方法 / timer_specs 列表），
        # register_system_timers 与 designer._timer_registry 均读到空——关闭即零成本。
        body.timer_specs = []
        body.timer_registrations = lambda: []
    if not flags.get("snapshot", True):
        # M5：快照分片编译期置空——引擎 _snapshot 对空分片零写入，store.ids 不含该体。
        body.snapshot_parts = lambda state: {}
    if not flags.get("view", True):
        inner = body.fn

        def _view_off(state, events, _fn=inner):
            result = _fn(state, events)
            if (
                isinstance(result, tuple)
                and len(result) == 2
                and isinstance(result[1], list)
            ):
                kept = [
                    event
                    for event in result[1]
                    if getattr(event, "kind", None) != VIEW_KIND
                ]
                return (result[0], kept)
            return result

        body.fn = _view_off
        body.out_kinds = [
            kind for kind in (getattr(body, "out_kinds", None) or [])
            if kind != VIEW_KIND
        ]
        # 任务 8（P8-H24）：视图角色体（ViewBody view_role 实例参数）的产出 kind
        # （RenderSnapshotEvent/LogRecordEvent）与 view.changed 同属视图输出——
        # M8=off 一并剔除出类：change_stream 已置空、产出流已从 produce 摘除，
        # 残留出类会被装配校验拒绝（「事件 kind 不在任何产出流 schema」）。
        if getattr(body, "view_role", ""):
            body.out_kinds = []
        change_stream = getattr(body, "change_stream", "")
        if change_stream:
            body.change_stream = ""
            if change_stream in body.produce:
                body.produce = [
                    name for name in body.produce if name != change_stream
                ]


def _wrap_observe(body) -> None:
    """M7 observe 接线（编译期包装，v3-6 P0-3）：包装 body.fn，每拍向 sys.metrics
    追加体级 MetricEvent。

    事件 kind=Mtr、subject=body_id、payload.source=<body_id>（spec §1.2 必带），
    另带体级可观测字段 state_keys/state_bytes/produced。引擎级字段
    （iteration/graph_version/now/backpressure/watermarks/store_bytes/digest/
    timer_entries/stream_pushed）由 Task 6 的 MonitorBody 发布，不在体级包装内。
    包装只处理「2 元组 + dict 状态」的良构结果，非良构结果原样透传——
    fn 契约检查仍能捕获违约。
    """
    inner = body.fn
    body_id = str(body.id)
    serialize = body.serialize

    def _observe(state, events, _fn=inner, _id=body_id, _serialize=serialize):
        result = _fn(state, events)
        if (
            not isinstance(result, tuple)
            or len(result) != 2
            or not isinstance(result[0], dict)
        ):
            return result
        state_out, outs = result
        kept = outs if isinstance(outs, list) else []
        try:
            state_bytes = len(_serialize(state_out))
        except TypeError:
            state_bytes = 0
        metric = new_event(
            "Evt",
            METRICS_KIND,
            _id,
            {
                "source": _id,
                "state_keys": len(state_out),
                "state_bytes": int(state_bytes),
                "produced": len(kept),
            },
            {"module": "observe"},
        )
        return (state_out, kept + [metric])

    body.fn = _observe
    if METRICS_STREAM not in body.produce:
        body.produce = list(body.produce) + [METRICS_STREAM]
    kinds = list(getattr(body, "out_kinds", None) or [])
    if METRICS_KIND not in kinds:
        kinds.append(METRICS_KIND)
    body.out_kinds = kinds


def _children_off_leaf(node) -> Body:
    """M4 children=off 叶子体（v3-6 合法化）：无子体、无订阅产出、状态无子体引用，
    fn 恒空转（状态原样、产出空）。dsl_type 保留 composite 以便设计器镜像来源。"""
    body = Body(
        str(node.get("id")),
        [],
        [],
        {},
        lambda state, events: (state, []),
        label=str(node.get("label") or ""),
    )
    body.dsl_type = "composite"
    body.dsl_role = str(node.get("role") or "")
    body.out_kinds = []
    return body


# ---- v3-6 P0-4 单一漏斗六项骨架（doc C §2.1）：role/version/schemaVersion/
# ---- contract/modules/fn；仅 _CompileContext.build 构造后补齐，引擎零改动。----


def _normalize_fn_decl(node, body_id):
    """归一 DSL fn 声明为 {"ref": str|None, "expr": str|None}。

    node["fn"] 形如 {"ref": "module:attr"} 或 {"expr": "..."}；两者都给时以 ref 为准
    （执行走 ref，expr 仅记录）；均缺省 {"ref": None, "expr": None}。
    非法形状（非对象、ref/expr 非字符串）抛 ConfigError（含体 id）。
    """
    raw = node.get("fn")
    if raw is None:
        return {"ref": None, "expr": None}
    if not isinstance(raw, dict):
        raise ConfigError("fn 声明必须是 {ref|expr} 对象（统一体 %s）: %r" % (body_id, raw))
    ref = raw.get("ref")
    expr = raw.get("expr")
    if ref is not None and not isinstance(ref, str):
        raise ConfigError("fn.ref 必须是字符串 module:attr（统一体 %s）: %r" % (body_id, ref))
    if expr is not None and not isinstance(expr, str):
        raise ConfigError("fn.expr 必须是字符串表达式（统一体 %s）: %r" % (body_id, expr))
    return {"ref": ref or None, "expr": expr or None}


def resolve_body_fn(decl, body_id):
    """配置期解析 fn 声明（v3-6 1.4）：ref → importlib 导入；expr → compile 表达式。

    返回可调用对象；ref 优先（两者都给时 expr 不解析）；两者皆空返回 None。
    任何失败抛 ConfigError（含体 id）：
      - ref 必须形如 module:attr，模块导入失败/属性不存在/目标不可调用均报错；
      - expr 必须可编译（求值变量：state/events/e）。
    """
    ref = (decl or {}).get("ref")
    expr = (decl or {}).get("expr")
    if ref:
        module_name, sep, attr = str(ref).partition(":")
        if not sep or not module_name or not attr:
            raise ConfigError(
                "fn.ref 必须形如 module:attr（统一体 %s）: %r" % (body_id, ref)
            )
        try:
            module = importlib.import_module(module_name)
        except Exception as exc:  # noqa: BLE001 —— 任何导入失败统一为配置错误
            raise ConfigError(
                "fn.ref 模块导入失败（统一体 %s）: %s" % (body_id, exc)
            ) from None
        try:
            target = getattr(module, attr)
        except AttributeError:
            raise ConfigError(
                "fn.ref 属性不存在（统一体 %s）: %s" % (body_id, ref)
            ) from None
        if not callable(target):
            raise ConfigError(
                "fn.ref 目标不可调用（统一体 %s）: %s" % (body_id, ref)
            )
        return target
    if expr:
        try:
            code = compile(str(expr), "<fn.expr:%s>" % body_id, "eval")
        except SyntaxError as exc:
            raise ConfigError(
                "fn.expr 编译失败（统一体 %s）: %s" % (body_id, exc)
            ) from None

        def _expr_fn(state, events):
            e = events[-1] if events else None
            return eval(code, {}, {"state": state, "events": events, "e": e})  # noqa: S307

        return _expr_fn
    return None


def run_body_fn(decl, state, events, body_id=""):
    """执行助手（v3-6 1.4）：执行 fn 声明（ref/expr 同一入口）并归一结果。

    求值结果为 tuple → (state, out_events)；否则 → (result, [])；
    空声明（无 ref/expr）返回 (None, [])。
    """
    fn = resolve_body_fn(decl, body_id)
    if fn is None:
        return None, []
    result = fn(state, events)
    if isinstance(result, tuple):
        return result
    return result, []


def ensure_skeleton(body, node):
    """v3-6 P0-4 六项骨架单一漏斗（doc C §2.1）：统一体构造后幂等补齐实例属性。

    只在 _CompileContext.build 里 _apply_module_switches 之后调用一次；
    复合体子体经 ctx.build 递归构造，同样被覆盖。六项（均为 setattr，不建新字段类型）：
      - role：角色标签，缺省取 body.dsl_role（node.role 由 _apply_common 落入 dsl_role）；
      - version：定义语义化版本，取 node["version"]，缺省 "1.0.0"
        （体级状态版本是 state.version，二者不同源；不造 definitionVersion）；
      - schemaVersion：定义元模型版本，取 node["schemaVersion"]，缺省 "1"；
      - contract：取 node["contract"] 补全为 {"signature", "lifecycle", "fnRef"}；
        fnRef 与 fn.ref 同源（fn.ref 为准；无 fn.ref 时保留已声明值）；
      - modules：body 已有 modules 属性（v4.0 声明镜像）则不动，
        缺省 {k: True for k in MODULE_KEYS}；
      - fn：DSL 声明 {"ref": "module:attr"} 或 {"expr": "..."}，归一为
        {"ref": ..., "expr": ...}；两者都给时以 ref 为准（执行走 ref，expr 仅记录）；
        均缺省 {"ref": None, "expr": None}。
        配置期解析校验：ref → importlib 导入、expr → compile（失败抛 ConfigError 含体 id）；
        注意 body.fn 是引擎派发用可调用对象（engine/core.py），不可覆盖，
        骨架 fn 声明存放在 body.fn_decl（JSON 安全的字符串对），_body_dict 经其暴露 "fn" 键。

    幂等：对同一 (body, node) 重复调用，六项属性值不变（已有属性不覆盖）。

    任务 11（P11/H27/B-2，doc B:73）：六项落定后装配期触发 lifecycle 钩子
    （方案 b——装配层调用，引擎零涉）：lifecycle.init 真值 → 零参调
    body.init() 恰一次（实例哨兵 _lifecycle_init_done，重复装配不双触发）；
    lifecycle.destroy 真值 → 装配期仅校验体有可调用 destroy（关闭期调用见
    run.py System.shutdown）；声明真值而体缺可调用属性 → ConfigError 含体
    id（镜像 fn 错误族）。其余 lifecycle 键（draft 等）惰性透传零行为。
    """
    body_id = str(node.get("id") or getattr(body, "id", "") or "?")
    decl = _normalize_fn_decl(node, body_id)
    resolve_body_fn(decl, body_id)
    if not hasattr(body, "role"):
        body.role = getattr(body, "dsl_role", "")
    if not hasattr(body, "version"):
        body.version = str(node.get("version") or "1.0.0")
    if not hasattr(body, "schemaVersion"):
        body.schemaVersion = str(node.get("schemaVersion") or "1")
    if not hasattr(body, "contract"):
        raw = node.get("contract")
        declared = raw if isinstance(raw, dict) else {}
        fn_ref = decl.get("ref")
        if fn_ref is None:
            fn_ref = declared.get("fnRef") or None
        body.contract = {
            "signature": declared.get("signature") or {},
            "lifecycle": declared.get("lifecycle") or {},
            "fnRef": fn_ref,
        }
    if not hasattr(body, "modules"):
        body.modules = {key: True for key in MODULE_KEYS}
    if not hasattr(body, "fn_decl"):
        body.fn_decl = decl
    # 任务 11（P11/H27/B-2，doc B:73）生命周期钩子（方案 b）：六项骨架落定后
    # 装配期触发——声明见 contract.lifecycle（init/destroy 真值键），钩子本体
    # 是体对象可调用属性（同 fn 先例）；引擎零涉（调用点在装配/关闭层）。
    _run_lifecycle_init(body)
    _check_lifecycle_destroy(body)
    return body


def _run_lifecycle_init(body):
    """任务 11（P11/H27/B-2，doc B:73）lifecycle.init 钩子：装配期恰一次。

    方案 b：只在 ensure_skeleton 六项落定后触发（本函数被其尾部调用），
    引擎零涉。contract.lifecycle.init 真值且体有可调用 init 属性 → 零参
    调用，返回值忽略（体自持 state 就地初始化，无 None 回写歧义）；体实例
    哨兵 _lifecycle_init_done 防 ensure_skeleton 重复调用双触发（幂等契约
    兼容）；声明真值而体缺可调用 init 属性 → ConfigError 含体 id（镜像
    fn 错误族）。其余 lifecycle 键（draft 等）惰性透传零行为。恰一次按体
    实例计：重编译/切换产生新实例各自装配各自 init；restore_snapshots 不
    重建实例故不重触发。
    """
    lifecycle = ((getattr(body, "contract", None) or {}).get("lifecycle") or {})
    if not lifecycle.get("init"):
        return
    if getattr(body, "_lifecycle_init_done", False):
        return
    body_id = str(getattr(body, "id", "") or "?")
    init = getattr(body, "init", None)
    if not callable(init):
        raise ConfigError(
            "统一体 %s 声明 lifecycle.init 钩子但缺可调用 init 属性" % body_id
        )
    init()
    body._lifecycle_init_done = True


def _check_lifecycle_destroy(body):
    """任务 11（P11/H27/B-2，doc B:73）lifecycle.destroy 装配期对称检查。

    关闭期调用在 run.py System.shutdown()（方案 b 关闭层）；装配期仅校验
    声明真值的体有可调用 destroy 属性（关闭时才炸是最坏时机）。纯验证，
    幂等可重入；声明真值而体缺可调用属性 → ConfigError 含体 id（镜像
    fn 错误族）。
    """
    lifecycle = ((getattr(body, "contract", None) or {}).get("lifecycle") or {})
    if not lifecycle.get("destroy"):
        return
    body_id = str(getattr(body, "id", "") or "?")
    if not callable(getattr(body, "destroy", None)):
        raise ConfigError(
            "统一体 %s 声明 lifecycle.destroy 钩子但缺可调用 destroy 属性"
            % body_id
        )


def _factory_demo_mapper(node, ctx):
    body = DemoMapper()
    _apply_common(body, node, "demo_mapper")
    body.out_kinds = ["demo.mapped"]
    return body


def _factory_demo_sink(node, ctx):
    body = DemoSink()
    _apply_common(body, node, "demo_sink")
    body.out_kinds = []
    return body


def _factory_clock_heartbeat(node, ctx):
    body = DemoClock()
    _apply_common(body, node, "clock_heartbeat")
    body.out_kinds = []
    return body


def _factory_hotspot_scan(node, ctx):
    body = HotspotScan(body_id=str(node["id"]), label=str(node.get("label") or "热点扫描"))
    _apply_common(body, node, "hotspot_scan")
    body.out_kinds = ["demo.delta"]
    return body


def _factory_hotspot_score(node, ctx):
    body = HotspotScore(body_id=str(node["id"]), label=str(node.get("label") or "热点打分"))
    _apply_common(body, node, "hotspot_score")
    body.out_kinds = []
    return body


def _factory_materializer(node, ctx):
    params = node.get("params") or {}
    input_stream = str(params.get("input_stream") or (node.get("subscribe") or [""])[0])
    output_stream = str(params.get("output_stream") or (node.get("produce") or [""])[0])
    out_kind = str(params.get("out_kind") or "")
    if not input_stream or not output_stream or not out_kind:
        raise ConfigError("物化统一体必须声明 input_stream/output_stream/out_kind")
    spec_in = ctx.stream_map.get(input_stream)
    if spec_in is not None and spec_in.semantics != SEM_DELTA:
        raise ConfigError("物化统一体订阅流必须声明 Delta 语义: %s" % input_stream)
    spec_out = ctx.stream_map.get(output_stream)
    if spec_out is not None and spec_out.semantics != SEM_SNAPSHOT:
        raise ConfigError("物化统一体产出流必须声明 Snapshot 语义: %s" % output_stream)
    body = MaterializerBody(
        str(node["id"]),
        input_stream,
        output_stream,
        out_kind,
        label=str(node.get("label") or ""),
        subject=params.get("subject"),
    )
    _apply_common(body, node, "materializer")
    body.out_kinds = [out_kind]
    return body


def _factory_composite(node, ctx):
    flags = _node_module_flags(node)
    if flags.get("children") is False:
        # M4（v3-6 合法化）：children=off → 编译产无子体叶子体（子体数 0，
        # 不可折叠/展开；订阅/产出/定时声明一并不装配——零成本关闭）。
        return _children_off_leaf(node)
    children_nodes = node.get("children")
    if not children_nodes or not isinstance(children_nodes, list):
        raise ConfigError("复合统一体必须声明 children: %s" % node.get("id"))
    children = [ctx.build(child) for child in children_nodes]
    try:
        body = CompositeBody(
            str(node["id"]),
            children,
            node.get("dispatch") or [],
            folded=bool(node.get("folded", True)),
            label=str(node.get("label") or ""),
            local_state=node.get("local_state"),
            timers=node.get("timers"),
        )
    except ValueError as exc:
        raise ConfigError(str(exc)) from None
    body.dsl_type = "composite"
    body.dsl_role = str(node.get("role") or "")
    body.out_kinds = []
    return body


def _factory_forwarder(node, ctx):
    """纯组织转发体：从 params 或 subscribe/produce 取唯一输入/输出流。"""
    params = node.get("params") or {}
    subs = node.get("subscribe") or []
    prods = node.get("produce") or []
    in_stream = str(params.get("in_stream") or (subs[0] if subs else ""))
    out_stream = str(params.get("out_stream") or (prods[0] if prods else ""))
    if not in_stream or not out_stream:
        raise ConfigError("纯转发体必须声明 in_stream/out_stream: %s" % node.get("id"))
    body = ForwardBody(
        str(node["id"]),
        in_stream,
        out_stream,
        label=str(node.get("label") or ""),
    )
    _apply_common(body, node, "forwarder")
    body.out_kinds = []
    return body


def _factory_delay(node, ctx):
    """帧批延迟体：params 或 subscribe/produce 取输入/输出流；frames/keep_kinds 校验。"""
    params = node.get("params") or {}
    subs = node.get("subscribe") or []
    prods = node.get("produce") or []
    body_id = str(node["id"])
    in_stream = str(params.get("in_stream") or (subs[0] if subs else ""))
    out_stream = str(params.get("out_stream") or (prods[0] if prods else ""))
    if not in_stream or not out_stream:
        raise ConfigError("延迟统一体必须声明 in_stream/out_stream: %s" % body_id)
    raw_frames = params.get("frames", 1)
    if isinstance(raw_frames, bool) or not isinstance(raw_frames, (int, float, str)):
        raise ConfigError("延迟统一体 frames 必须是正整数: %s（%r）" % (body_id, raw_frames))
    try:
        frames = int(raw_frames)
    except (TypeError, ValueError):
        raise ConfigError("延迟统一体 frames 必须是正整数: %s（%r）" % (body_id, raw_frames)) from None
    if (isinstance(raw_frames, float) and raw_frames != frames) or frames < 1:
        raise ConfigError("延迟统一体 frames 必须为正整数: %s（%r）" % (body_id, raw_frames))
    keep_kinds = params.get("keep_kinds")
    if keep_kinds is not None:
        if isinstance(keep_kinds, str) or not isinstance(keep_kinds, (list, tuple)):
            raise ConfigError(
                "延迟统一体 keep_kinds 必须是 kind 字符串列表: %s（%r）" % (body_id, keep_kinds)
            )
        keep_kinds = [str(kind) for kind in keep_kinds]
    try:
        body = DelayBody(
            body_id,
            in_stream,
            out_stream,
            frames=frames,
            keep_kinds=keep_kinds,
            label=str(node.get("label") or ""),
        )
    except ValueError as exc:
        raise ConfigError("延迟统一体 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "delay")
    body.out_kinds = []
    return body


def _factory_view(node, ctx):
    """界面统一体：命令流/产出流取 params 或订阅/产出首项；layout 校验为种子布局。

    视图角色模式（任务 8/P8-H24）：params.view_role 透传 ViewBody——三视图体
    （dashboard/log/dynamic_graph）实例化，产出 kind 落体层字面；缺省空串＝画板
    命令模式，行为逐字节不变。
    """
    params = node.get("params") or {}
    subs = node.get("subscribe") or []
    prods = node.get("produce") or []
    body_id = str(node["id"])
    command_stream = str(params.get("command_stream") or (subs[0] if subs else ""))
    change_stream = str(params.get("change_stream") or (prods[0] if prods else ""))
    view_role = str(params.get("view_role") or "")
    if not command_stream:
        raise ConfigError("界面统一体必须声明 command_stream 或 subscribe: %s" % body_id)
    try:
        body = ViewBody(
            body_id,
            command_stream=command_stream,
            change_stream=change_stream,
            layout=params.get("layout"),
            label=str(node.get("label") or ""),
            view_role=view_role,
            rotation=params.get("rotation", 200),
        )
    except ValueError as exc:
        raise ConfigError("界面统一体 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "view")
    body.out_kinds = (
        [VIEW_ROLE_KINDS[view_role]] if view_role else ["view.changed"]
    )
    return body


def _factory_signal_threshold(node, ctx):
    params = node.get("params") or {}
    try:
        threshold = float(params.get("threshold", 2))
    except (TypeError, ValueError):
        raise ConfigError("阈值信号体 threshold 必须是数值: %s" % node.get("id")) from None
    extra = params.get("extra_streams") or []
    if not isinstance(extra, list) or not all(isinstance(name, str) and name for name in extra):
        raise ConfigError("阈值信号体 extra_streams 必须是字符串列表: %s" % node.get("id"))
    out_stream = str(params.get("out_stream") or "pool.command")
    body = SignalThresholdBody(
        body_id=str(node["id"]),
        threshold=threshold,
        label=str(node.get("label") or "阈值信号"),
        extra_streams=extra,
    )
    _apply_common(body, node, "signal_threshold")
    for name in extra:
        if name not in body.subscribe:
            body.subscribe.append(name)
    if "out_stream" in params and out_stream not in body.produce:
        body.produce.append(out_stream)
    body.out_kinds = [out_stream]
    return body


def _require_float(params, key, body_id, default):
    """读取数值参数，非法值抛 ConfigError。"""
    value = params.get(key, default)
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ConfigError("统一体 %s 的 %s 必须是数值: %r" % (body_id, key, value)) from None


def _factory_calendar(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    interval = _require_float(params, "interval", body_id, 2.4)
    if interval <= 0.0:
        raise ConfigError("交易日历 interval 必须为正: %s" % body_id)
    body = CalendarBody(
        body_id=body_id,
        label=str(node.get("label") or "交易日历"),
        interval=interval,
    )
    _apply_common(body, node, "calendar")
    body.out_kinds = ["market.session"]
    return body


def _factory_clock_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    mode = str(params.get("mode") or "backtest")
    interval = _require_float(params, "interval", body_id, 1.2)
    try:
        body = ClockSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "时间源"),
            mode=mode,
            interval=interval,
        )
    except ValueError as exc:
        raise ConfigError("时间源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "clock_source")
    body.out_kinds = ["clock.time"]
    return body


def _factory_market_source(node, ctx):
    params = node.get("params") or {}
    seed = params.get("seed", 7)
    try:
        seed = int(seed)
    except (TypeError, ValueError):
        raise ConfigError("行情源 seed 必须是整数: %s" % node.get("id")) from None
    csv_path = params.get("csv_path") or None
    tdx_dir = params.get("tdx_dir") or None
    symbols = params.get("symbols") or None
    if symbols is not None and not isinstance(symbols, list):
        raise ConfigError("行情源 symbols 必须是字符串列表: %s" % node.get("id"))
    start = params.get("start") or None
    end = params.get("end") or None
    loop_groups = params.get("loop_groups")
    channels = params.get("channels") or ["bar"]
    if not isinstance(channels, list) or not channels or not all(
        isinstance(name, str) and name for name in channels
    ):
        raise ConfigError(
            "行情源 channels 必须是非空字符串列表: %s" % node.get("id")
        )
    try:
        body = MarketSourceBody(
            body_id=str(node["id"]),
            label=str(node.get("label") or "行情源"),
            seed=seed,
            csv_path=str(csv_path) if csv_path else None,
            tdx_dir=str(tdx_dir) if tdx_dir else None,
            symbols=[str(item) for item in symbols] if symbols else None,
            start=str(start) if start else None,
            end=str(end) if end else None,
            loop_groups=None if loop_groups is None else bool(loop_groups),
            channels=tuple(channels),
        )
    except ValueError as exc:
        raise ConfigError(str(exc)) from None
    _apply_common(body, node, "market_source")
    body.out_kinds = list(body.produce)
    return body


def _factory_dual_ma(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    fast = int(_require_float(params, "fast", body_id, 5))
    slow = int(_require_float(params, "slow", body_id, 20))
    if fast < 1 or slow <= fast:
        raise ConfigError("双均线需满足 1 <= fast < slow: %s" % body_id)
    min_spread = _require_float(params, "min_spread", body_id, 0.0)
    extra = params.get("extra_streams") or []
    if not isinstance(extra, list) or not all(isinstance(name, str) and name for name in extra):
        raise ConfigError("双均线 extra_streams 必须是字符串列表: %s" % body_id)
    body = DualMaSignalBody(
        body_id=body_id,
        label=str(node.get("label") or "双均线信号"),
        fast=fast,
        slow=slow,
        min_spread=min_spread,
        extra_streams=extra,
    )
    _apply_common(body, node, "dual_ma")
    body.out_kinds = ["pool.command"]
    return body


def _factory_bar_router(node, ctx):
    body = BarRouterBody(body_id=str(node["id"]), label=str(node.get("label") or "行情路由"))
    _apply_common(body, node, "bar_router")
    body.out_kinds = ["market.bar.routed"]
    return body


def _factory_time_aligner(node, ctx):
    body = TimeAlignerBody(
        body_id=str(node["id"]), label=str(node.get("label") or "多源时间对齐")
    )
    _apply_common(body, node, "time_aligner")
    body.out_kinds = ["market.bar.aligned"]
    return body


def _factory_bar_validator(node, ctx):
    body = BarValidatorBody(
        body_id=str(node["id"]), label=str(node.get("label") or "Bar 校验")
    )
    _apply_common(body, node, "bar_validator")
    body.out_kinds = ["market.bar.clean"]
    return body


def _factory_missing_value(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    fields = params.get("fields")
    if fields is not None and (not isinstance(fields, (list, tuple)) or not fields):
        raise ConfigError("缺失值字段列表 fields 必须是非空数组: %s" % body_id)
    try:
        window = int(params.get("window", 20))
    except (TypeError, ValueError):
        raise ConfigError("缺失值均值窗口必须是整数: %s" % body_id) from None
    if window < 2:
        raise ConfigError("缺失值均值窗口至少为 2: %s（got %r）" % (body_id, window))
    try:
        max_pending = int(params.get("max_pending", 8))
    except (TypeError, ValueError):
        raise ConfigError("interp 缓冲上限必须是整数: %s" % body_id) from None
    if max_pending < 1:
        raise ConfigError(
            "interp 缓冲上限必须为正整数: %s（got %r）" % (body_id, max_pending)
        )
    try:
        body = MissingValueHandlerBody(
            body_id=body_id,
            label=str(node.get("label") or "缺失值处理"),
            strategy=str(params.get("strategy") or "ffill"),
            fields=[str(field) for field in fields] if fields else None,
            window=window,
            max_pending=max_pending,
            strict_date=bool(params.get("strict_date", False)),
        )
    except ValueError as exc:
        raise ConfigError("缺失值处理 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "missing_value")
    body.out_kinds = ["market.bar.filled"]
    return body


def _factory_outlier_detector(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    fields = params.get("fields")
    if fields is not None and (not isinstance(fields, (list, tuple)) or not fields):
        raise ConfigError("异常检测字段列表 fields 必须是非空数组: %s" % body_id)
    try:
        window = int(params.get("window", 20))
    except (TypeError, ValueError):
        raise ConfigError("异常检测滚动窗口必须是整数: %s" % body_id) from None
    if window < 2:
        raise ConfigError("异常检测滚动窗口至少为 2: %s（got %r）" % (body_id, window))
    try:
        k = float(params.get("k", 3.0))
    except (TypeError, ValueError):
        raise ConfigError("z-score 阈值 k 必须是数值: %s" % body_id) from None
    if not k > 0.0:
        raise ConfigError("z-score 阈值 k 必须为正数: %s（got %r）" % (body_id, k))
    try:
        min_points = int(params.get("min_points", 5))
    except (TypeError, ValueError):
        raise ConfigError("异常检测最少样本数必须是整数: %s" % body_id) from None
    if min_points < 2:
        raise ConfigError("异常检测最少样本数至少为 2: %s（got %r）" % (body_id, min_points))
    if min_points > window:
        raise ConfigError(
            "异常检测最少样本数不能超过窗口: %s（%r > %r）" % (body_id, min_points, window)
        )
    action = str(params.get("action") or "mark")
    if action not in ("mark", "drop"):
        raise ConfigError("异常动作 action 必须是 mark/drop: %s（got %r）" % (body_id, action))
    try:
        body = OutlierDetectorBody(
            body_id=body_id,
            label=str(node.get("label") or "异常检测"),
            fields=[str(field) for field in fields] if fields else None,
            window=window,
            k=k,
            min_points=min_points,
            action=action,
        )
    except ValueError as exc:
        raise ConfigError("异常检测 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "outlier_detector")
    body.out_kinds = ["market.bar.scored", "clean.outlier.alert"]
    return body


def _factory_field_normalizer(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    symbol_map = params.get("symbol_map")
    if symbol_map is not None and not isinstance(symbol_map, dict):
        raise ConfigError("代码映射表 symbol_map 必须是对象: %s" % body_id)
    currency_map = params.get("currency_map")
    if currency_map is not None and not isinstance(currency_map, dict):
        raise ConfigError("货币映射表 currency_map 必须是对象: %s" % body_id)
    unit_map = params.get("unit_map")
    if unit_map is not None and not isinstance(unit_map, dict):
        raise ConfigError("单位映射表 unit_map 必须是对象: %s" % body_id)
    symbol_rule = str(params.get("symbol_rule") or "suffix")
    if symbol_rule not in ("suffix", "none"):
        raise ConfigError(
            "代码规则 symbol_rule 必须是 suffix/none: %s（got %r）" % (body_id, symbol_rule)
        )
    try:
        body = FieldNormalizerBody(
            body_id=body_id,
            label=str(node.get("label") or "字段标准化"),
            symbol_map={str(k): str(v) for k, v in (symbol_map or {}).items()},
            symbol_rule=symbol_rule,
            currency_map={str(k): str(v) for k, v in (currency_map or {}).items()},
            unit_map=unit_map or {},
        )
    except ValueError as exc:
        raise ConfigError("字段标准化 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "field_normalizer")
    body.out_kinds = ["data.field.normalized"]
    return body


def _factory_deduplicator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    try:
        ttl = float(params.get("ttl", 300.0))
    except (TypeError, ValueError):
        raise ConfigError("去重 TTL 必须是数值: %s" % body_id) from None
    if not ttl > 0.0:
        raise ConfigError("去重 TTL 必须为正数: %s（got %r）" % (body_id, ttl))
    try:
        max_keys = int(params.get("max_keys", 4096))
    except (TypeError, ValueError):
        raise ConfigError("去重键集合上限必须是整数: %s" % body_id) from None
    if max_keys < 1:
        raise ConfigError("去重键集合上限必须为正整数: %s（got %r）" % (body_id, max_keys))
    try:
        body = DeduplicatorBody(
            body_id=body_id,
            label=str(node.get("label") or "事件去重"),
            ttl=ttl,
            max_keys=max_keys,
        )
    except ValueError as exc:
        raise ConfigError("事件去重 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "deduplicator")
    body.out_kinds = ["market.bar.dedup"]
    return body


def _factory_lookahead_checker(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    try:
        tolerance = float(params.get("tolerance", 0.0))
    except (TypeError, ValueError):
        raise ConfigError("前视检查容差必须是数值: %s" % body_id) from None
    if tolerance < 0.0:
        raise ConfigError("前视检查容差必须非负: %s（got %r）" % (body_id, tolerance))
    action = str(params.get("action") or "flag")
    if action not in ("flag", "block"):
        raise ConfigError(
            "前视检查动作必须是 flag/block: %s（got %r）" % (body_id, action)
        )
    try:
        body = LookaheadCheckerBody(
            body_id=body_id,
            label=str(node.get("label") or "前视偏差检查"),
            tolerance=tolerance,
            action=action,
        )
    except ValueError as exc:
        raise ConfigError("前视检查 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "lookahead_checker")
    body.out_kinds = ["market.bar.checked", "clean.lookahead.alert"]
    return body


def _factory_survivorship_adjuster(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    delisted = params.get("delisted")
    if delisted is None:
        delisted = []
    if not isinstance(delisted, list):
        raise ConfigError("退市股票列表必须是数组: %s" % body_id)
    for item in delisted:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(
                "退市股票列表每项必须是非空字符串: %s（got %r）" % (body_id, item)
            )
    try:
        body = SurvivorshipAdjusterBody(
            body_id=body_id,
            label=str(node.get("label") or "幸存者偏差修正"),
            delisted=[str(item).strip() for item in delisted],
        )
    except ValueError as exc:
        raise ConfigError("幸存者偏差修正 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "survivorship_adjuster")
    body.out_kinds = ["data.survivorship.view"]
    return body


def _factory_fundamental_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    symbols = params.get("symbols")
    if symbols is not None:
        if not isinstance(symbols, list) or not symbols:
            raise ConfigError("基本面标的列表必须是非空数组: %s" % body_id)
        for item in symbols:
            if not isinstance(item, str) or not item.strip():
                raise ConfigError(
                    "基本面标的列表每项必须是非空字符串: %s（got %r）" % (body_id, item)
                )
    try:
        body = FundamentalSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "基本面数据源"),
            symbols=None if symbols is None else [str(item).strip() for item in symbols],
        )
    except ValueError as exc:
        raise ConfigError("基本面数据源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "fundamental_source")
    body.out_kinds = ["data.fundamental"]
    return body


def _factory_alt_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    symbols = params.get("symbols")
    if symbols is not None:
        if not isinstance(symbols, list) or not symbols:
            raise ConfigError("另类数据标的列表必须是非空数组: %s" % body_id)
        for item in symbols:
            if not isinstance(item, str) or not item.strip():
                raise ConfigError(
                    "另类数据标的列表每项必须是非空字符串: %s（got %r）" % (body_id, item)
                )
    version = params.get("version")
    if version is not None and (not isinstance(version, str) or not version.strip()):
        raise ConfigError("另类数据版本必须是非空字符串: %s" % body_id)
    confidence = params.get("confidence")
    if confidence is not None:
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            raise ConfigError("置信度必须是数值: %s" % body_id) from None
        if not 0.0 <= confidence <= 1.0:
            raise ConfigError("置信度必须在 [0,1]: %s（got %r）" % (body_id, confidence))
    try:
        body = AltDataSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "另类数据源"),
            symbols=None if symbols is None else [str(item).strip() for item in symbols],
            version="alt-v1" if version is None else str(version).strip(),
            confidence=0.8 if confidence is None else confidence,
        )
    except ValueError as exc:
        raise ConfigError("另类数据源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "alt_source")
    body.out_kinds = ["data.alt"]
    return body


def _factory_macro_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    indicators = params.get("indicators")
    if indicators is not None:
        if not isinstance(indicators, list) or not indicators:
            raise ConfigError("宏观指标列表必须是非空数组: %s" % body_id)
        for row in indicators:
            if (
                not isinstance(row, list)
                or len(row) != 4
                or not isinstance(row[0], str)
                or not row[0].strip()
                or not isinstance(row[3], str)
                or not row[3].strip()
            ):
                raise ConfigError(
                    "宏观指标每项必须是 [名称, 下限, 上限, 单位]: %s（got %r）"
                    % (body_id, row)
                )
    try:
        body = MacroSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "宏观数据源"),
            indicators=indicators,
        )
    except ValueError as exc:
        raise ConfigError("宏观数据源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "macro_source")
    body.out_kinds = ["data.macro"]
    return body


def _factory_corporate_action_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    symbols = params.get("symbols")
    if symbols is not None:
        if not isinstance(symbols, list) or not symbols:
            raise ConfigError("公司行为标的列表必须是非空数组: %s" % body_id)
        for item in symbols:
            if not isinstance(item, str) or not item.strip():
                raise ConfigError(
                    "公司行为标的列表每项必须是非空字符串: %s（got %r）" % (body_id, item)
                )
    for key, name in (("period", "公告周期"), ("horizon", "生效延迟")):
        value = params.get(key)
        if value is None:
            continue
        if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
            raise ConfigError("%s必须是正整数: %s（got %r）" % (name, body_id, value))
    try:
        body = CorporateActionSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "公司行为源"),
            symbols=None if symbols is None else [str(item).strip() for item in symbols],
            period=int(params.get("period", 8)),
            horizon=int(params.get("horizon", 2)),
        )
    except ValueError as exc:
        raise ConfigError("公司行为源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "corporate_action_source")
    body.out_kinds = ["data.corporate_action"]
    return body


def _factory_index_constituent_source(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    symbols = params.get("symbols")
    if symbols is not None:
        if not isinstance(symbols, list) or not symbols:
            raise ConfigError("指数成分候选必须是非空数组: %s" % body_id)
        for item in symbols:
            if not isinstance(item, str) or not item.strip():
                raise ConfigError(
                    "指数成分候选每项必须是非空字符串: %s（got %r）" % (body_id, item)
                )
    period = params.get("period")
    if period is not None:
        if not isinstance(period, int) or isinstance(period, bool) or period <= 0:
            raise ConfigError("调整周期必须是正整数: %s（got %r）" % (body_id, period))
    try:
        body = IndexConstituentSourceBody(
            body_id=body_id,
            label=str(node.get("label") or "指数成分源"),
            symbols=None if symbols is None else [str(item).strip() for item in symbols],
            period=16 if period is None else int(period),
        )
    except ValueError as exc:
        raise ConfigError("指数成分源 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "index_constituent_source")
    body.out_kinds = ["data.index_membership"]
    return body


def _factory_snapshotter(node, ctx):
    body_id = str(node["id"])
    try:
        body = DataSnapshotterBody(
            body_id=body_id,
            label=str(node.get("label") or "数据快照器"),
        )
    except ValueError as exc:
        raise ConfigError("数据快照器 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "snapshotter")
    body.out_kinds = ["data.snapshot"]
    return body


def _factory_turnover_factor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None:
        if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
            raise ConfigError("换手率窗口必须是正整数: %s（got %r）" % (body_id, window))
    try:
        body = TurnoverFactorBody(
            body_id=body_id,
            label=str(node.get("label") or "换手率因子"),
            window=5 if window is None else int(window),
        )
    except ValueError as exc:
        raise ConfigError("换手率因子 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "turnover_factor")
    body.out_kinds = ["factor.turnover"]
    return body


def _factory_factor_combiner(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    weights = params.get("weights")
    try:
        body = FactorCombinerBody(
            body_id=body_id,
            label=str(node.get("label") or "因子合成"),
            weights=weights,
        )
    except ValueError as exc:
        raise ConfigError("因子合成 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "factor_combiner")
    body.out_kinds = ["factor.composite"]
    return body


def _factory_liquidity_estimator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None:
        if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
            raise ConfigError("流动性窗口必须是正整数: %s（got %r）" % (body_id, window))
    try:
        body = LiquidityEstimatorBody(
            body_id=body_id,
            label=str(node.get("label") or "流动性估计"),
            window=5 if window is None else int(window),
        )
    except ValueError as exc:
        raise ConfigError("流动性估计 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "liquidity_estimator")
    body.out_kinds = ["factor.liquidity"]
    return body


def _factory_event_feature(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    history_window = params.get("history_window")
    if history_window is not None:
        if (
            not isinstance(history_window, int)
            or isinstance(history_window, bool)
            or history_window <= 0
        ):
            raise ConfigError("历史窗口必须是正整数: %s（got %r）" % (body_id, history_window))
    try:
        body = EventFeatureBody(
            body_id=body_id,
            label=str(node.get("label") or "事件特征"),
            history_window=12 if history_window is None else int(history_window),
        )
    except ValueError as exc:
        raise ConfigError("事件特征 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "event_feature")
    body.out_kinds = ["feature.event"]
    return body


def _factory_ml_inference(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    weights = params.get("weights")
    try:
        body = MLInferenceBody(
            body_id=body_id,
            label=str(node.get("label") or "模型推理"),
            weights=weights,
            bias=params.get("bias", 0.0),
            version=params.get("version", "linear-v1"),
        )
    except ValueError as exc:
        raise ConfigError("模型推理 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "ml_inference")
    body.out_kinds = ["feature.prediction"]
    return body


def _factory_ranking_signal(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    for name in ("top_n", "bottom_n"):
        value = params.get(name)
        if value is not None:
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ConfigError("前/后 N 必须是正整数: %s（got %r）" % (body_id, value))
    try:
        body = RankingSignalBody(
            body_id=body_id,
            label=str(node.get("label") or "排序信号"),
            top_n=1 if params.get("top_n") is None else int(params["top_n"]),
            bottom_n=1 if params.get("bottom_n") is None else int(params["bottom_n"]),
        )
    except ValueError as exc:
        raise ConfigError("排序信号 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "ranking_signal")
    body.out_kinds = ["signal.ranking"]
    return body


def _factory_timing_signal(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None:
        if not isinstance(window, int) or isinstance(window, bool) or window <= 0:
            raise ConfigError("SMA 窗口必须是正整数: %s（got %r）" % (body_id, window))
    try:
        body = TimingSignalBody(
            body_id=body_id,
            label=str(node.get("label") or "择时信号"),
            window=5 if window is None else int(window),
        )
    except ValueError as exc:
        raise ConfigError("择时信号 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "timing_signal")
    body.out_kinds = ["signal.timing"]
    return body


def _factory_event_driven_signal(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    for name in ("sentiment_threshold", "surprise_threshold", "cooldown"):
        value = params.get(name)
        if value is not None and not isinstance(value, (int, float)):
            raise ConfigError("阈值/冷却参数必须是数值: %s（%s=%r）" % (body_id, name, value))
    try:
        body = EventDrivenSignalBody(
            body_id=body_id,
            label=str(node.get("label") or "事件驱动信号"),
            sentiment_threshold=0.3 if params.get("sentiment_threshold") is None else float(params["sentiment_threshold"]),
            surprise_threshold=1.0 if params.get("surprise_threshold") is None else float(params["surprise_threshold"]),
            cooldown=3.0 if params.get("cooldown") is None else float(params["cooldown"]),
        )
    except ValueError as exc:
        raise ConfigError("事件驱动信号 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "event_driven_signal")
    body.out_kinds = ["signal.event_driven"]
    return body


def _factory_mean_reversion_signal(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None and (not isinstance(window, int) or isinstance(window, bool) or window <= 0):
        raise ConfigError("滚动窗口必须是正整数: %s（got %r）" % (body_id, window))
    entry_z = params.get("entry_z")
    if entry_z is not None and (not isinstance(entry_z, (int, float)) or entry_z <= 0):
        raise ConfigError("偏离度阈值必须为正数: %s（got %r）" % (body_id, entry_z))
    try:
        body = MeanReversionSignalBody(
            body_id=body_id,
            label=str(node.get("label") or "均值回归信号"),
            window=10 if window is None else int(window),
            entry_z=1.5 if entry_z is None else float(entry_z),
        )
    except ValueError as exc:
        raise ConfigError("均值回归信号 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "mean_reversion_signal")
    body.out_kinds = ["signal.mean_reversion"]
    return body


def _factory_signal_smoother(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None and (not isinstance(window, int) or isinstance(window, bool) or window <= 0):
        raise ConfigError("平滑窗口必须是正整数: %s（got %r）" % (body_id, window))
    try:
        body = SignalSmootherBody(
            body_id=body_id,
            label=str(node.get("label") or "信号平滑"),
            window=3 if window is None else int(window),
        )
    except ValueError as exc:
        raise ConfigError("信号平滑 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "signal_smoother")
    body.out_kinds = ["signal.smoothed"]
    return body


def _factory_signal_conflict_resolver(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    try:
        body = SignalConflictResolverBody(
            body_id=body_id,
            label=str(node.get("label") or "信号冲突消解"),
            weights=params.get("weights"),
        )
    except ValueError as exc:
        raise ConfigError("信号冲突消解 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "signal_conflict_resolver")
    body.out_kinds = ["signal.resolved"]
    return body


def _factory_signal_decay(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    for name in ("half_life", "min_strength"):
        value = params.get(name)
        if value is not None and not isinstance(value, (int, float)):
            raise ConfigError("半衰期/失效阈值必须是数值: %s（%s=%r）" % (body_id, name, value))
    try:
        body = SignalDecayBody(
            body_id=body_id,
            label=str(node.get("label") or "信号衰减"),
            half_life=10.0 if params.get("half_life") is None else float(params["half_life"]),
            min_strength=0.1 if params.get("min_strength") is None else float(params["min_strength"]),
        )
    except ValueError as exc:
        raise ConfigError("信号衰减 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "signal_decay")
    body.out_kinds = ["signal.decayed"]
    return body


def _factory_constraint_handler(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    value = params.get("max_weight")
    if value is not None and not isinstance(value, (int, float)):
        raise ConfigError("单票上限必须是数值: %s（%r）" % (body_id, value))
    try:
        body = ConstraintHandlerBody(
            body_id=body_id,
            label=str(node.get("label") or "约束处理"),
            max_weight=0.15 if value is None else float(value),
        )
    except ValueError as exc:
        raise ConfigError("约束处理 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "constraint_handler")
    body.out_kinds = ["portfolio.constrained"]
    return body


def _factory_rebalance_scheduler(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    interval = params.get("interval")
    drift = params.get("drift_threshold")
    if interval is not None and not isinstance(interval, (int, float)):
        raise ConfigError("再平衡间隔必须是数值: %s（%r）" % (body_id, interval))
    if drift is not None and not isinstance(drift, (int, float)):
        raise ConfigError("偏离阈值必须是数值: %s（%r）" % (body_id, drift))
    try:
        body = RebalanceSchedulerBody(
            body_id=body_id,
            label=str(node.get("label") or "再平衡调度"),
            interval=20.0 if interval is None else float(interval),
            drift_threshold=0.05 if drift is None else float(drift),
        )
    except ValueError as exc:
        raise ConfigError("再平衡调度 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "rebalance_scheduler")
    body.out_kinds = ["portfolio.rebalance"]
    return body


def _factory_cash_manager(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    ratio = params.get("cash_ratio")
    if ratio is not None and not isinstance(ratio, (int, float)):
        raise ConfigError("预留现金比例必须是数值: %s（%r）" % (body_id, ratio))
    try:
        body = CashManagerBody(
            body_id=body_id,
            label=str(node.get("label") or "现金管理"),
            cash_ratio=0.05 if ratio is None else float(ratio),
        )
    except ValueError as exc:
        raise ConfigError("现金管理 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "cash_manager")
    body.out_kinds = ["portfolio.cash_adjusted"]
    return body


def _factory_strategy_allocator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    method = params.get("method")
    window = params.get("window")
    warmup = params.get("warmup")
    if method is not None and not isinstance(method, str):
        raise ConfigError("分配方法必须是字符串: %s（%r）" % (body_id, method))
    if window is not None and (not isinstance(window, int) or isinstance(window, bool)):
        raise ConfigError("历史窗口必须是整数: %s（%r）" % (body_id, window))
    if warmup is not None and (not isinstance(warmup, int) or isinstance(warmup, bool)):
        raise ConfigError("预热样本数必须是整数: %s（%r）" % (body_id, warmup))
    try:
        body = StrategyAllocatorBody(
            body_id=body_id,
            label=str(node.get("label") or "多策略资金分配"),
            method="risk_parity" if method is None else str(method),
            window=12 if window is None else int(window),
            warmup=3 if warmup is None else int(warmup),
        )
    except ValueError as exc:
        raise ConfigError("多策略资金分配 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "strategy_allocator")
    body.out_kinds = ["portfolio.strategy_alloc"]
    return body


def _factory_target_position_generator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    lot = params.get("board_lot")
    if lot is not None and (not isinstance(lot, int) or isinstance(lot, bool)):
        raise ConfigError("整手单位必须是整数: %s（%r）" % (body_id, lot))
    try:
        body = TargetPositionGeneratorBody(
            body_id=body_id,
            label=str(node.get("label") or "目标持仓生成"),
            board_lot=100 if lot is None else int(lot),
        )
    except ValueError as exc:
        raise ConfigError("目标持仓生成 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "target_position_generator")
    body.out_kinds = ["portfolio.target_position"]
    return body


def _factory_concentration_limit(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    hhi_limit = params.get("hhi_limit")
    top_n = params.get("top_n")
    top_limit = params.get("top_limit")
    if hhi_limit is not None and not isinstance(hhi_limit, (int, float)):
        raise ConfigError("HHI 上限必须是数值: %s（%r）" % (body_id, hhi_limit))
    if top_n is not None and (not isinstance(top_n, int) or isinstance(top_n, bool)):
        raise ConfigError("前 N 大数量必须是整数: %s（%r）" % (body_id, top_n))
    if top_limit is not None and not isinstance(top_limit, (int, float)):
        raise ConfigError("前 N 大占比上限必须是数值: %s（%r）" % (body_id, top_limit))
    try:
        body = ConcentrationLimitBody(
            body_id=body_id,
            label=str(node.get("label") or "集中度限制"),
            hhi_limit=0.30 if hhi_limit is None else float(hhi_limit),
            top_n=2 if top_n is None else int(top_n),
            top_limit=0.60 if top_limit is None else float(top_limit),
        )
    except ValueError as exc:
        raise ConfigError("集中度限制 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "concentration_limit")
    body.out_kinds = ["risk.concentration_check"]
    return body


def _factory_industry_limit(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    limit = params.get("limit")
    industry_map = params.get("industry_map")
    if limit is not None and not isinstance(limit, (int, float)):
        raise ConfigError("行业敞口上限必须是数值: %s（%r）" % (body_id, limit))
    if industry_map is not None and not isinstance(industry_map, dict):
        raise ConfigError("行业映射必须是字典: %s（%r）" % (body_id, industry_map))
    try:
        body = IndustryExposureLimitBody(
            body_id=body_id,
            label=str(node.get("label") or "行业敞口限制"),
            limit=0.60 if limit is None else float(limit),
            industry_map=None if industry_map is None else dict(industry_map),
        )
    except ValueError as exc:
        raise ConfigError("行业敞口限制 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "industry_limit")
    body.out_kinds = ["risk.industry_check"]
    return body


def _factory_volatility_targeting(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    target_vol = params.get("target_vol")
    max_scale = params.get("max_scale")
    min_scale = params.get("min_scale")
    for name, value in (("目标波动率", target_vol), ("缩放上限", max_scale), ("缩放下限", min_scale)):
        if value is not None and not isinstance(value, (int, float)):
            raise ConfigError("%s必须是数值: %s（%r）" % (name, body_id, value))
    try:
        body = VolatilityTargetingBody(
            body_id=body_id,
            label=str(node.get("label") or "波动率目标"),
            target_vol=0.15 if target_vol is None else float(target_vol),
            max_scale=2.0 if max_scale is None else float(max_scale),
            min_scale=0.1 if min_scale is None else float(min_scale),
        )
    except ValueError as exc:
        raise ConfigError("波动率目标 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "volatility_targeting")
    body.out_kinds = ["risk.vol_target"]
    return body


def _factory_liquidity_risk(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    max_participation = params.get("max_participation")
    if max_participation is not None and not isinstance(max_participation, (int, float)):
        raise ConfigError("参与上限必须是数值: %s（%r）" % (body_id, max_participation))
    try:
        body = LiquidityRiskBody(
            body_id=body_id,
            label=str(node.get("label") or "流动性风控"),
            max_participation=0.10 if max_participation is None else float(max_participation),
        )
    except ValueError as exc:
        raise ConfigError("流动性风控 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "liquidity_risk")
    body.out_kinds = ["risk.liquidity_check"]
    return body


def _factory_correlation_risk(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    threshold = params.get("threshold")
    if window is not None and not isinstance(window, int):
        raise ConfigError("相关窗口必须是整数: %s（%r）" % (body_id, window))
    if threshold is not None and not isinstance(threshold, (int, float)):
        raise ConfigError("相关阈值必须是数值: %s（%r）" % (body_id, threshold))
    try:
        body = CorrelationRiskBody(
            body_id=body_id,
            label=str(node.get("label") or "相关性风控"),
            window=20 if window is None else int(window),
            threshold=0.85 if threshold is None else float(threshold),
        )
    except ValueError as exc:
        raise ConfigError("相关性风控 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "correlation_risk")
    body.out_kinds = ["risk.correlation_check"]
    return body


def _factory_compliance_check(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    restricted_list = params.get("restricted_list", ())
    if not isinstance(restricted_list, (list, tuple)):
        raise ConfigError("禁入名单必须是列表: %s（%r）" % (body_id, restricted_list))
    max_qty = params.get("max_qty")
    disclosure_qty = params.get("disclosure_qty")
    # E-6 修复（b07 E-6）：audit_limit 工厂接线——原先本工厂不读
    # audit_limit（工厂造的体恒为 ctor 缺省 50，DSL 配置面被静默丢弃）；
    # 现仿 max_qty 消息风格校验并透传：None→缺省 50；非 int→ConfigError；
    # 非正 int 由 ctor ValueError 经下方统一包装拒绝。
    audit_limit = params.get("audit_limit")
    for name, value in (
        ("限购数量", max_qty),
        ("披露线", disclosure_qty),
        ("审计环容量", audit_limit),
    ):
        if value is not None and not isinstance(value, int):
            raise ConfigError("%s必须是整数: %s（%r）" % (name, body_id, value))
    try:
        body = ComplianceCheckBody(
            body_id=body_id,
            label=str(node.get("label") or "合规检查"),
            restricted_list=restricted_list,
            max_qty=500 if max_qty is None else int(max_qty),
            disclosure_qty=300 if disclosure_qty is None else int(disclosure_qty),
            audit_limit=50 if audit_limit is None else int(audit_limit),
        )
    except ValueError as exc:
        raise ConfigError("合规检查 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "compliance_check")
    body.out_kinds = ["risk.compliance"]
    return body


def _factory_circuit_breaker(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    vol_spike = params.get("vol_spike")
    cooldown = params.get("cooldown")
    if vol_spike is not None and not isinstance(vol_spike, (int, float)):
        raise ConfigError("波动阈值必须是数值: %s（%r）" % (body_id, vol_spike))
    if cooldown is not None and not isinstance(cooldown, (int, float)):
        raise ConfigError("冷却时长必须是数值: %s（%r）" % (body_id, cooldown))
    try:
        body = CircuitBreakerBody(
            body_id=body_id,
            label=str(node.get("label") or "熔断暂停"),
            vol_spike=0.05 if vol_spike is None else float(vol_spike),
            cooldown=60.0 if cooldown is None else float(cooldown),
        )
    except ValueError as exc:
        raise ConfigError("熔断暂停 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "circuit_breaker")
    body.out_kinds = ["risk.circuit_breaker"]
    return body


def _factory_stress_tester(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    scenarios = params.get("scenarios", ())
    if not isinstance(scenarios, (list, tuple)) or not scenarios:
        raise ConfigError("场景库必须是非空列表: %s（%r）" % (body_id, scenarios))
    for item in scenarios:
        if not isinstance(item, dict) or "name" not in item or "shock" not in item:
            raise ConfigError("场景必须是含 name/shock 的映射: %s（%r）" % (body_id, item))
    try:
        body = StressTesterBody(
            body_id=body_id,
            label=str(node.get("label") or "压力测试"),
            scenarios=scenarios,
        )
    except ValueError as exc:
        raise ConfigError("压力测试 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "stress_tester")
    body.out_kinds = ["risk.stress_report"]
    return body


def _factory_risk_budget_allocator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    risk_budget = params.get("risk_budget")
    if risk_budget is not None and not isinstance(risk_budget, (int, float)):
        raise ConfigError("总风险预算必须是数值: %s（%r）" % (body_id, risk_budget))
    try:
        body = RiskBudgetAllocatorBody(
            body_id=body_id,
            label=str(node.get("label") or "风险预算分配"),
            risk_budget=0.10 if risk_budget is None else float(risk_budget),
        )
    except ValueError as exc:
        raise ConfigError("风险预算分配 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "risk_budget_allocator")
    body.out_kinds = ["risk.risk_budget"]
    return body


def _factory_order_splitter(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    max_child_qty = params.get("max_child_qty")
    if max_child_qty is not None and not isinstance(max_child_qty, int):
        raise ConfigError("单片上限必须是整数: %s（%r）" % (body_id, max_child_qty))
    try:
        body = OrderSplitterBody(
            body_id=body_id,
            label=str(node.get("label") or "订单拆分"),
            max_child_qty=200 if max_child_qty is None else int(max_child_qty),
        )
    except ValueError as exc:
        raise ConfigError("订单拆分 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "order_splitter")
    body.out_kinds = ["order.child"]
    return body


def _factory_order_state_tracker(node, ctx):
    body_id = str(node["id"])
    body = OrderStateTrackerBody(
        body_id=body_id,
        label=str(node.get("label") or "订单状态跟踪"),
    )
    _apply_common(body, node, "order_state_tracker")
    body.out_kinds = ["order.state"]
    return body


def _factory_order_retrier(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    max_retries = params.get("max_retries")
    backoff_base = params.get("backoff_base")
    if max_retries is not None and not isinstance(max_retries, int):
        raise ConfigError("最大重试次数必须是整数: %s（%r）" % (body_id, max_retries))
    if backoff_base is not None and not isinstance(backoff_base, (int, float)):
        raise ConfigError("退避基数必须是数值: %s（%r）" % (body_id, backoff_base))
    try:
        body = OrderRetrierBody(
            body_id=body_id,
            label=str(node.get("label") or "订单重试"),
            max_retries=3 if max_retries is None else int(max_retries),
            backoff_base=1.0 if backoff_base is None else float(backoff_base),
        )
    except ValueError as exc:
        raise ConfigError("订单重试 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "order_retrier")
    body.out_kinds = ["order.retry"]
    return body


def _factory_order_amender(node, ctx):
    body_id = str(node["id"])
    body = OrderAmenderBody(
        body_id=body_id,
        label=str(node.get("label") or "改单撤单"),
    )
    _apply_common(body, node, "order_amender")
    body.out_kinds = ["order.amend"]
    return body


def _factory_order_prioritizer(node, ctx):
    body_id = str(node["id"])
    body = OrderPrioritizerBody(
        body_id=body_id,
        label=str(node.get("label") or "订单优先级"),
    )
    _apply_common(body, node, "order_prioritizer")
    body.out_kinds = ["order.prioritized"]
    return body


def _factory_execution_algo_selector(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    market_max_qty = params.get("market_max_qty")
    vwap_min_qty = params.get("vwap_min_qty")
    if market_max_qty is not None and not isinstance(market_max_qty, int):
        raise ConfigError("市价单量级上限必须是整数: %s（%r）" % (body_id, market_max_qty))
    if vwap_min_qty is not None and not isinstance(vwap_min_qty, int):
        raise ConfigError("VWAP 量级下限必须是整数: %s（%r）" % (body_id, vwap_min_qty))
    try:
        body = ExecutionAlgoSelectorBody(
            body_id=body_id,
            label=str(node.get("label") or "执行算法选择"),
            market_max_qty=100 if market_max_qty is None else int(market_max_qty),
            vwap_min_qty=500 if vwap_min_qty is None else int(vwap_min_qty),
        )
    except ValueError as exc:
        raise ConfigError("执行算法选择 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "execution_algo_selector")
    body.out_kinds = ["order.algo"]
    return body


def _factory_order_auditor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    audit_limit = params.get("audit_limit")
    if audit_limit is not None and not isinstance(audit_limit, int):
        raise ConfigError("审计环容量必须是整数: %s（%r）" % (body_id, audit_limit))
    try:
        body = OrderAuditorBody(
            body_id=body_id,
            label=str(node.get("label") or "订单审计"),
            audit_limit=200 if audit_limit is None else int(audit_limit),
        )
    except ValueError as exc:
        raise ConfigError("订单审计 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "order_auditor")
    body.out_kinds = ["order.audit"]
    return body


def _factory_vwap_executor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    profile_window = params.get("profile_window")
    slices = params.get("slices")
    if profile_window is not None and not isinstance(profile_window, int):
        raise ConfigError("量分布窗口必须是整数: %s（%r）" % (body_id, profile_window))
    if slices is not None and not isinstance(slices, int):
        raise ConfigError("分片数必须是整数: %s（%r）" % (body_id, slices))
    try:
        body = VWAPExecutorBody(
            body_id=body_id,
            label=str(node.get("label") or "VWAP 执行"),
            profile_window=20 if profile_window is None else int(profile_window),
            slices=6 if slices is None else int(slices),
        )
    except ValueError as exc:
        raise ConfigError("VWAP 执行 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "vwap_executor")
    body.out_kinds = ["exec.vwap_slice"]
    return body


def _factory_twap_executor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    time_slices = params.get("time_slices")
    interval = params.get("interval")
    if time_slices is not None and not isinstance(time_slices, int):
        raise ConfigError("时间分片数必须是整数: %s（%r）" % (body_id, time_slices))
    if interval is not None and not isinstance(interval, (int, float)):
        raise ConfigError("时间间隔必须是数值: %s（%r）" % (body_id, interval))
    try:
        body = TWAPExecutorBody(
            body_id=body_id,
            label=str(node.get("label") or "TWAP 执行"),
            time_slices=5 if time_slices is None else int(time_slices),
            interval=1.2 if interval is None else float(interval),
        )
    except ValueError as exc:
        raise ConfigError("TWAP 执行 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "twap_executor")
    body.out_kinds = ["exec.twap_slice"]
    return body


def _factory_pov_executor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    participation = params.get("participation")
    if participation is not None and not isinstance(participation, (int, float)):
        raise ConfigError("参与率必须是数值: %s（%r）" % (body_id, participation))
    try:
        body = POVExecutorBody(
            body_id=body_id,
            label=str(node.get("label") or "POV 执行"),
            participation=0.10 if participation is None else float(participation),
        )
    except ValueError as exc:
        raise ConfigError("POV 执行 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "pov_executor")
    body.out_kinds = ["exec.pov_slice"]
    return body


def _factory_iceberg_executor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    display_qty = params.get("display_qty")
    if display_qty is not None and not isinstance(display_qty, int):
        raise ConfigError("显示量必须是整数: %s（%r）" % (body_id, display_qty))
    try:
        body = IcebergExecutorBody(
            body_id=body_id,
            label=str(node.get("label") or "冰山单执行"),
            display_qty=100 if display_qty is None else int(display_qty),
        )
    except ValueError as exc:
        raise ConfigError("冰山单执行 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "iceberg_executor")
    body.out_kinds = ["exec.iceberg_slice"]
    return body


def _factory_smart_order_router(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    venues = params.get("venues")
    impact_coef = params.get("impact_coef")
    if venues is not None and not isinstance(venues, list):
        raise ConfigError("交易所表必须是列表: %s（%r）" % (body_id, venues))
    if impact_coef is not None and not isinstance(impact_coef, (int, float)):
        raise ConfigError("冲击系数必须是数值: %s（%r）" % (body_id, impact_coef))
    try:
        body = SmartOrderRouterBody(
            body_id=body_id,
            label=str(node.get("label") or "智能路由"),
            venues=venues,
            impact_coef=0.5 if impact_coef is None else float(impact_coef),
        )
    except ValueError as exc:
        raise ConfigError("智能路由 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "smart_order_router")
    body.out_kinds = ["exec.route_decision"]
    return body


def _factory_slippage_estimator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    window = params.get("window")
    if window is not None and not isinstance(window, int):
        raise ConfigError("滑点窗口必须是整数: %s（%r）" % (body_id, window))
    try:
        body = SlippageEstimatorBody(
            body_id=body_id,
            label=str(node.get("label") or "滑点估计"),
            window=20 if window is None else int(window),
        )
    except ValueError as exc:
        raise ConfigError("滑点估计 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "slippage_estimator")
    body.out_kinds = ["exec.slippage"]
    return body


def _factory_execution_analyzer(node, ctx):
    body_id = str(node["id"])
    body = ExecutionAnalyzerBody(
        body_id=body_id,
        label=str(node.get("label") or "执行质量分析"),
    )
    _apply_common(body, node, "execution_analyzer")
    body.out_kinds = ["exec.analysis"]
    return body


def _factory_transaction_cost_model(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    keys = {
        "commission_rate": 0.0002,
        "spread_bp": 2.0,
        "impact_coef": 0.0001,
        "impact_ref_qty": 1000,
    }
    for key, default in keys.items():
        value = params.get(key)
        if value is not None and not isinstance(value, (int, float)):
            raise ConfigError("%s 必须是数值: %s（%r）" % (key, body_id, value))
    try:
        body = TransactionCostModelBody(
            body_id=body_id,
            label=str(node.get("label") or "交易成本模型"),
            commission_rate=keys["commission_rate"] if params.get("commission_rate") is None else float(params["commission_rate"]),
            spread_bp=keys["spread_bp"] if params.get("spread_bp") is None else float(params["spread_bp"]),
            impact_coef=keys["impact_coef"] if params.get("impact_coef") is None else float(params["impact_coef"]),
            impact_ref_qty=keys["impact_ref_qty"] if params.get("impact_ref_qty") is None else float(params["impact_ref_qty"]),
        )
    except ValueError as exc:
        raise ConfigError("交易成本模型 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "transaction_cost_model")
    body.out_kinds = ["exec.cost"]
    return body


def _factory_margin_calculator(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    margin_rate = params.get("margin_rate", 0.5)
    if not isinstance(margin_rate, (int, float)):
        raise ConfigError("margin_rate 必须是数值: %s（%r）" % (body_id, margin_rate))
    try:
        body = MarginCalculatorBody(
            body_id=body_id,
            label=str(node.get("label") or "保证金计算"),
            margin_rate=float(margin_rate),
        )
    except ValueError as exc:
        raise ConfigError("保证金计算 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "margin_calculator")
    body.out_kinds = ["position.margin", "position.margin.alert"]
    return body


def _factory_account_reconciler(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    broker_book = params.get("broker_book", {})
    if not isinstance(broker_book, dict):
        raise ConfigError("broker_book 必须是对象: %s（%r）" % (body_id, broker_book))
    try:
        body = AccountReconcilerBody(
            body_id=body_id,
            label=str(node.get("label") or "账户对账"),
            broker_book={str(key): value for key, value in broker_book.items()},
        )
    except ValueError as exc:
        raise ConfigError("账户对账 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "account_reconciler")
    body.out_kinds = ["position.reconcile", "position.reconcile.alert"]
    return body


def _factory_corporate_action_processor(node, ctx):
    body_id = str(node["id"])
    body = CorporateActionProcessorBody(
        body_id=body_id,
        label=str(node.get("label") or "公司行为处理"),
    )
    _apply_common(body, node, "corporate_action_processor")
    body.out_kinds = ["position.adjustment"]
    return body


def _factory_multi_account_manager(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    account_map = params.get("account_map", {})
    if not isinstance(account_map, dict):
        raise ConfigError("account_map 必须是对象: %s（%r）" % (body_id, account_map))
    default_account = params.get("default_account", "main")
    if not str(default_account):
        raise ConfigError("default_account 不能为空: %s" % body_id)
    try:
        body = MultiAccountManagerBody(
            body_id=body_id,
            label=str(node.get("label") or "多账户管理"),
            account_map={str(key): str(value) for key, value in account_map.items()},
            default_account=str(default_account),
        )
    except ValueError as exc:
        raise ConfigError("多账户管理 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "multi_account_manager")
    body.out_kinds = ["position.account_view"]
    return body


def _factory_attribution_analyzer(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    portfolio = params.get("portfolio")
    benchmark = params.get("benchmark")
    if not isinstance(portfolio, dict) or not isinstance(benchmark, dict):
        raise ConfigError("portfolio/benchmark 必须是对象: %s" % body_id)
    try:
        body = AttributionAnalyzerBody(
            body_id=body_id,
            label=str(node.get("label") or "归因分析"),
            portfolio=portfolio,
            benchmark=benchmark,
        )
    except ValueError as exc:
        raise ConfigError("归因分析 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "attribution_analyzer")
    body.out_kinds = ["perf.attribution"]
    return body


def _factory_tca_analyzer(node, ctx):
    body_id = str(node["id"])
    body = TCAAnalyzerBody(
        body_id=body_id,
        label=str(node.get("label") or "交易成本分析"),
    )
    _apply_common(body, node, "tca_analyzer")
    body.out_kinds = ["perf.tca"]
    return body


def _factory_realtime_monitor(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    max_drawdown_threshold = params.get("max_drawdown_threshold", -0.05)
    var_threshold = params.get("var_threshold", -0.03)
    for key, value in (
        ("max_drawdown_threshold", max_drawdown_threshold),
        ("var_threshold", var_threshold),
    ):
        if not isinstance(value, (int, float)):
            raise ConfigError("%s 必须是数值: %s（%r）" % (key, body_id, value))
    try:
        body = RealtimeMonitorBody(
            body_id=body_id,
            label=str(node.get("label") or "实时监控"),
            max_drawdown_threshold=float(max_drawdown_threshold),
            var_threshold=float(var_threshold),
        )
    except ValueError as exc:
        raise ConfigError("实时监控 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "realtime_monitor")
    body.out_kinds = ["perf.alert"]
    return body


def _factory_strategy_health_monitor(node, ctx):
    body_id = str(node["id"])
    body = StrategyHealthMonitorBody(
        body_id=body_id,
        label=str(node.get("label") or "策略健康度"),
    )
    _apply_common(body, node, "strategy_health_monitor")
    body.out_kinds = ["perf.health_report"]
    return body


def _factory_metrics_exporter(node, ctx):
    body_id = str(node["id"])
    body = MetricsExporterBody(
        body_id=body_id,
        label=str(node.get("label") or "指标导出"),
    )
    _apply_common(body, node, "metrics_exporter")
    body.out_kinds = ["perf.export"]
    return body


def _factory_business_hotspot_scan(node, ctx):
    body = BusinessHotspotScan(
        body_id=str(node["id"]), label=str(node.get("label") or "热点扫描")
    )
    _apply_common(body, node, "business_hotspot_scan")
    body.out_kinds = ["field.update.delta"]
    return body


def _factory_business_hotspot_score(node, ctx):
    body = BusinessHotspotScore(
        body_id=str(node["id"]), label=str(node.get("label") or "热点打分")
    )
    _apply_common(body, node, "business_hotspot_score")
    body.out_kinds = ["field.update"]
    return body


def _factory_momentum(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    roc_period = params.get("roc_period", 6)
    try:
        roc_period = int(roc_period)
    except (TypeError, ValueError):
        raise ConfigError("动量窗口 roc_period 必须是整数: %s" % body_id) from None
    if roc_period < 1:
        raise ConfigError(
            "动量窗口 roc_period 必须是正整数: %s（got %r）" % (body_id, roc_period)
        )
    try:
        body = MomentumFactorBody(
            body_id=body_id,
            label=str(node.get("label") or "动量因子"),
            roc_period=roc_period,
        )
    except ValueError as exc:
        raise ConfigError("动量因子 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "momentum")
    body.out_kinds = ["factor.value"]
    return body


def _factory_ic_tracker(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    lags = params.get("lags") or [1, 2, 3]
    if not isinstance(lags, (list, tuple)) or not lags:
        raise ConfigError("IC 滞后列表必须是非空数组: %s" % body_id)
    try:
        lag_values = tuple(int(lag) for lag in lags)
    except (TypeError, ValueError):
        raise ConfigError("IC 滞后必须是整数: %s" % body_id)
    if any(lag < 1 for lag in lag_values):
        raise ConfigError("IC 滞后必须为正整数: %s（got %r）" % (body_id, lag_values))
    body = FactorICBody(
        body_id=body_id,
        label=str(node.get("label") or "因子 IC 跟踪"),
        factor_name=str(params.get("factor") or "momentum"),
        lags=lag_values,
    )
    _apply_common(body, node, "ic_tracker")
    body.out_kinds = ["factor.ic"]
    return body


def _factory_cross_section_normalizer(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    method = str(params.get("method") or "zscore")
    try:
        body = CrossSectionNormalizerBody(
            body_id=body_id,
            label=str(node.get("label") or "截面归一"),
            method=method,
        )
    except ValueError as exc:
        raise ConfigError("截面归一 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "cross_section_normalizer")
    body.out_kinds = ["factor.normalized"]
    return body


def _factory_volatility(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    std_period = params.get("std_period", 5)
    try:
        std_period = int(std_period)
    except (TypeError, ValueError):
        raise ConfigError("波动率窗口 std_period 必须是整数: %s" % body_id) from None
    if std_period < 1:
        raise ConfigError(
            "波动率窗口 std_period 必须是正整数: %s（got %r）" % (body_id, std_period)
        )
    try:
        body = VolatilityFactorBody(
            body_id=body_id,
            label=str(node.get("label") or "波动率因子"),
            std_period=std_period,
        )
    except ValueError as exc:
        raise ConfigError("波动率因子 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "volatility")
    body.out_kinds = ["factor.value"]
    return body


def _factory_bar_adjuster(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    mode = str(params.get("mode") or "none")
    if mode not in ("none", "forward", "backward"):
        raise ConfigError(
            "复权模式必须是 none/forward/backward: %s（got %r）" % (body_id, mode)
        )
    factors = params.get("factors") or {}
    if not isinstance(factors, dict):
        raise ConfigError("复权因子表必须是对象: %s" % body_id)
    body = AdjustmentBody(
        body_id=body_id,
        label=str(node.get("label") or "复权处理"),
        mode=mode,
        factors=factors,
    )
    _apply_common(body, node, "bar_adjuster")
    body.out_kinds = ["market.bar.adjusted"]
    return body


def _factory_weights(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    weight = _require_float(params, "weight", body_id, 0.2)
    # B06 §2 ② 修复（任务11 工作5，裁定仅本工厂加固、①③④⑤不动）：
    # float("nan") 经 _require_float 放行，且 `NaN <= 0` 判 False——NaN
    # 权重曾静默落入 WeightsBody 向下游传播 NaN。_require_float 为多工厂
    # 共用校验层（test_performance/test_risk_gate/test_risk_drawdown 另有
    # NaN 合法断言），不得在该层拒绝；故仅在本工厂以自不等
    # （value != value）判定并拒绝 NaN。
    if weight != weight:
        raise ConfigError("统一体 %s 的 weight 不能为 NaN: %r" % (body_id, weight))
    if weight <= 0.0:
        raise ConfigError("权重必须为正: %s" % body_id)
    body = WeightsBody(
        body_id=body_id,
        label=str(node.get("label") or "权重计算"),
        source=str(params.get("source") or "pool.resident"),
        weight=weight,
        mode=str(params.get("mode") or "equal"),
    )
    _apply_common(body, node, "weights")
    body.out_kinds = ["portfolio.target"]
    return body


def _factory_portfolio_optimizer(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    try:
        optimize_period = int(params.get("optimize_period", 20))
        optimize_window = int(params.get("optimize_window", 30))
    except (TypeError, ValueError):
        raise ConfigError("组合优化周期必须是整数: %s" % body_id) from None
    if optimize_period < 1:
        raise ConfigError("组合优化 optimize_period 必须为正整数: %s" % body_id)
    if optimize_window < 2:
        raise ConfigError("组合优化 optimize_window 至少为 2: %s" % body_id)
    try:
        body = PortfolioOptimizerBody(
            body_id=body_id,
            label=str(node.get("label") or "组合优化"),
            method=str(params.get("method") or "risk_parity"),
            optimize_period=optimize_period,
            optimize_window=optimize_window,
        )
    except ValueError as exc:
        raise ConfigError("组合优化 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "portfolio_optimizer")
    body.out_kinds = ["portfolio.optimized"]
    return body


def _factory_risk_gate(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    max_weight = _require_float(params, "max_weight", body_id, 0.3)
    if max_weight <= 0.0:
        raise ConfigError("风控闸门 max_weight 必须为正: %s" % body_id)
    try:
        body = RiskGateBody(
            body_id=body_id,
            label=str(node.get("label") or "风控闸门"),
            max_weight=max_weight,
            max_total_weight=params.get("max_total_weight", 1.0),
            max_net_exposure=params.get("max_net_exposure", 1.0),
        )
    except ValueError as exc:
        raise ConfigError("风控闸门 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "risk_gate")
    body.out_kinds = ["order.risk_ok", "risk.rule_hit", "risk.block", "risk.alert"]
    return body


def _factory_risk_drawdown(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    limit = _require_float(params, "limit", body_id, 200000.0)
    if limit <= 0.0:
        raise ConfigError("回撤监控 limit 必须为正: %s" % body_id)
    body = RiskDrawdownBody(
        body_id=body_id,
        label=str(node.get("label") or "回撤监控"),
        limit=limit,
    )
    _apply_common(body, node, "risk_drawdown")
    body.out_kinds = ["risk.rule_hit", "risk.alert"]
    return body


def _factory_drawdown_controller(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    reduce_threshold = _require_float(params, "reduce_threshold", body_id, 0.05)
    clear_threshold = _require_float(params, "clear_threshold", body_id, 0.10)
    reduce_scale = _require_float(params, "reduce_scale", body_id, 0.5)
    if not 0.0 < reduce_threshold <= clear_threshold < 1.0:
        raise ConfigError(
            "回撤阈值需满足 0 < reduce <= clear < 1: %s" % body_id
        )
    if not 0.0 <= reduce_scale < 1.0:
        raise ConfigError("减仓比例需在 [0, 1) 区间: %s" % body_id)
    body = DrawdownControllerBody(
        body_id=body_id,
        label=str(node.get("label") or "净值回撤控制"),
        reduce_threshold=reduce_threshold,
        clear_threshold=clear_threshold,
        reduce_scale=reduce_scale,
    )
    _apply_common(body, node, "drawdown_ctrl")
    body.out_kinds = ["risk.drawdown_ctrl", "risk.alert"]
    return body


def _factory_order_intent(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    notional = _require_float(params, "notional", body_id, 2000.0)
    if notional <= 0.0:
        raise ConfigError("订单意图 notional 必须为正: %s" % body_id)
    body = OrderIntentBody(
        body_id=body_id,
        label=str(node.get("label") or "订单意图生成"),
        notional=notional,
    )
    _apply_common(body, node, "order_intent")
    body.out_kinds = ["order.intent"]
    return body


def _factory_order_router(node, ctx):
    params = node.get("params") or {}
    body = OrderRouterBody(
        body_id=str(node["id"]),
        label=str(node.get("label") or "订单路由"),
        route=str(params.get("route") or "SIM"),
    )
    _apply_common(body, node, "order_router")
    body.out_kinds = ["order.routed"]
    return body


def _factory_matcher(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    fee_rate = _require_float(params, "fee_rate", body_id, 0.0003)
    body = MatcherBody(
        body_id=body_id,
        label=str(node.get("label") or "模拟撮合"),
        fee_rate=fee_rate,
    )
    _apply_common(body, node, "matcher")
    body.out_kinds = ["fill.report"]
    return body


def _factory_fill_handler(node, ctx):
    body = FillHandlerBody(
        body_id=str(node["id"]), label=str(node.get("label") or "成交处理")
    )
    _apply_common(body, node, "fill_handler")
    body.out_kinds = ["position.update"]
    return body


def _factory_position_ledger(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    cash = _require_float(params, "cash", body_id, 1000000.0)
    if cash <= 0.0:
        raise ConfigError("持仓簿初始现金必须为正: %s" % body_id)
    try:
        body = PositionLedgerBody(
            body_id=body_id,
            label=str(node.get("label") or "持仓簿"),
            cash=cash,
            cost_method=str(params.get("cost_method") or "avg"),
        )
    except ValueError as exc:
        raise ConfigError("持仓簿 %s 配置非法: %s" % (body_id, exc)) from None
    _apply_common(body, node, "position_ledger")
    body.out_kinds = ["position.snapshot"]
    return body


def _factory_attribution(node, ctx):
    body = AttributionBody(
        body_id=str(node["id"]), label=str(node.get("label") or "持仓归因")
    )
    _apply_common(body, node, "attribution")
    body.out_kinds = ["metrics.update"]
    return body


def _factory_performance(node, ctx):
    params = node.get("params") or {}
    body_id = str(node["id"])
    initial = _require_float(params, "initial_equity", body_id, 1000000.0)
    if initial <= 0.0:
        raise ConfigError("绩效指标初始净值必须为正: %s" % body_id)
    body = PerformanceBody(
        body_id=body_id,
        label=str(node.get("label") or "绩效指标"),
        initial_equity=initial,
    )
    _apply_common(body, node, "performance")
    body.out_kinds = ["metrics.report"]
    return body


def _factory_metrics_report(node, ctx):
    body = MetricsReportBody(
        body_id=str(node["id"]), label=str(node.get("label") or "绩效报告")
    )
    _apply_common(body, node, "metrics_report")
    body.out_kinds = []
    return body


# ---- 任务 5（P0-1 平台即统一体）：设计器六体工厂。
# ---- 六体是平台单例体（体 id 与角色字面值逐字固定，doc A §3）：DSL 只能以
# ---- 规范化 id 声明；流契约（sys.designer.bus / timer.ticks）须在图 streams
# ---- 声明（与所有体类型同契约）。bodies.designer 惰性导入（规避装配环：
# ---- bodies.designer 模块级导入 config.graph 常量）。装配侧六体由 run.py
# ---- _mount 驻留，DSL 声明同名体经 LIFECYCLE_INFRA_IDS 碰撞过滤让位。----


def _designer_singleton(node, type_name) -> str:
    body_id = str(node["id"])
    if body_id != type_name:
        raise ConfigError(
            "设计器六体是平台单例体（任务 5）：type=%s 必须 id=%s（当前 %r）"
            % (type_name, type_name, body_id)
        )
    return body_id


def _factory_input_source(node, ctx):
    from bodies.designer import InputSourceBody

    _designer_singleton(node, "input_source")
    body = InputSourceBody()
    _apply_common(body, node, "input_source")
    body.dsl_role = "源角色"
    body.out_kinds = ["user.input"]
    return body


def _factory_designer(node, ctx):
    from bodies.designer import DesignerBody

    _designer_singleton(node, "designer")
    body = DesignerBody()
    _apply_common(body, node, "designer")
    body.dsl_role = "设计角色"
    body.out_kinds = ["model.changed", "selection.changed", "view.state", "compile.request"]
    return body


def _factory_validator(node, ctx):
    from bodies.designer import ValidatorBody

    _designer_singleton(node, "validator")
    body = ValidatorBody()
    _apply_common(body, node, "validator")
    body.dsl_role = "校验角色"
    body.out_kinds = ["problem.report"]
    return body


def _factory_compiler(node, ctx):
    from bodies.designer import CompilerBody

    _designer_singleton(node, "compiler")
    body = CompilerBody()
    _apply_common(body, node, "compiler")
    body.dsl_role = "编译角色"
    body.out_kinds = ["compile.result", "execution.plan"]
    return body


def _factory_renderer(node, ctx):
    from bodies.designer import RendererBody

    _designer_singleton(node, "renderer")
    body = RendererBody()
    _apply_common(body, node, "renderer")
    body.dsl_role = "视图角色(物化)"
    body.out_kinds = ["RenderSnapshot"]
    return body


def _factory_problem_view(node, ctx):
    from bodies.designer import ProblemViewBody

    _designer_singleton(node, "problem_view")
    body = ProblemViewBody()
    _apply_common(body, node, "problem_view")
    body.dsl_role = "视图角色"
    body.out_kinds = []
    return body


# ---- 任务 10（P1-10 测试面板）：测试器体工厂（doc C §5.3 平台体；spec 九体表）。
# ---- 平台单例体口径同设计器六体：DSL 只能以规范化 id=tester 声明；
# ---- bodies.tester 惰性导入（规避装配环）。装配侧测试器由 run.py _mount
# ---- 驻留（绑定定义库；DSL 声明同名体经 LIFECYCLE_INFRA_IDS 碰撞过滤让位；
# ---- 编译实例 store=None 为结构占位：十类注册/骨架/角色可见，行为在装配侧）。----


def _factory_tester(node, ctx):
    from bodies.tester import TesterBody

    _designer_singleton(node, "tester")
    body = TesterBody()
    _apply_common(body, node, "tester")
    body.dsl_role = "测试角色"
    body.out_kinds = ["test.result"]
    return body


# ---- 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体工厂（doc C §9:347
# ---- 平台体；spec 九体表 definition_browser 行）。平台单例体口径同测试器体：
# ---- DSL 只能以规范化 id=definition_browser 声明；bodies.definition_browser
# ---- 惰性导入（规避装配环）。装配侧定义浏览器由 run.py _mount 驻留（audit 后
# ---- 位）；纯事件镜像无 store 注入面——DSL 工厂实例与装配实例行为一致。----


def _factory_definition_browser(node, ctx):
    from bodies.definition_browser import DefinitionBrowserBody

    _designer_singleton(node, "definition_browser")
    body = DefinitionBrowserBody()
    _apply_common(body, node, "definition_browser")
    body.dsl_role = "视图角色"
    body.out_kinds = ["index.updated"]
    return body


# ---- 任务 12（P1-12 AI 面板＋12.7 平台九体统一验收）：平台体工厂六件
# ---- （doc C §9:340-348 九体表 registry/gate/audit/generator/ai_gateway 五行
# ---- ＋spec.md:120 回放体 replay；spec §3 九体表）。平台单例体口径同设计器
# ---- 六体/测试器体/定义浏览器体：DSL 只能以规范化 id 声明；bodies.* 惰性导入
# ---- （规避装配环）。装配侧由 run.py _mount 驻留（绑定定义库/审计路径）；
# ---- DSL 声明同名体经 LIFECYCLE_INFRA_IDS 碰撞过滤让位；编译实例 store=None
# ---- 为结构占位（十类注册/骨架/角色可见，行为在装配侧——五禁⑤仅经 API 面）。----


def _factory_registry(node, ctx):
    from bodies.registry import RegistryBody

    _designer_singleton(node, "registry")
    body = RegistryBody(None)
    _apply_common(body, node, "registry")
    body.dsl_role = "注册角色"
    body.out_kinds = ["definition.changed"]
    return body


def _factory_gate(node, ctx):
    from bodies.gate import GateBody

    _designer_singleton(node, "gate")
    body = GateBody(None)
    _apply_common(body, node, "gate")
    body.dsl_role = "控制角色"
    body.out_kinds = ["gate.result"]
    return body


def _factory_audit(node, ctx):
    from bodies.audit import AuditBody

    _designer_singleton(node, "audit")
    body = AuditBody("")
    _apply_common(body, node, "audit")
    body.dsl_role = "视图角色，订阅所有变更事件"
    body.out_kinds = ["audit.record"]
    return body


def _factory_generator(node, ctx):
    from bodies.generator import GeneratorBody

    _designer_singleton(node, "generator")
    body = GeneratorBody(body_id="generator")
    _apply_common(body, node, "generator")
    body.dsl_role = "生成角色"
    body.out_kinds = ["artifact.generated", "artifact.error"]
    return body


def _factory_ai_gateway(node, ctx):
    from bodies.ai_gateway import AiGatewayBody

    _designer_singleton(node, "ai_gateway")
    body = AiGatewayBody(None)
    _apply_common(body, node, "ai_gateway")
    body.dsl_role = "控制角色，白名单工具"
    body.out_kinds = []
    return body


def _factory_replay(node, ctx):
    from bodies.replay import ReplayBody

    _designer_singleton(node, "replay")
    body = ReplayBody()
    _apply_common(body, node, "replay")
    body.dsl_role = "数据管线体"  # spec.md:120（非 doc C §9 九体表行——报告披露）
    body.out_kinds = []
    return body


def _factory_pool(node, ctx):
    params = node.get("params") or {}
    try:
        capacity = int(params.get("capacity", 8))
        expire_seconds = float(params.get("expire_seconds", 6.0))
        leave_grace = float(params.get("leave_grace", 2.0))
        admit_grace = float(params.get("admit_grace", 1.2))
        reside_grace = float(params.get("reside_grace", 1.2))
        alert_threshold = int(params.get("alert_threshold", 2))
        expire_interval = float(params.get("expire_interval", 2.0))
        alert_interval = float(params.get("alert_interval", 3.0))
        sector_interval = float(params.get("sector_interval", 5.0))
    except (TypeError, ValueError):
        raise ConfigError("池统一体参数非法: %s" % node.get("id")) from None
    if capacity <= 0:
        raise ConfigError("池容量必须为正: %s" % node.get("id"))
    if expire_seconds <= 0:
        raise ConfigError("池到期时长必须为正: %s" % node.get("id"))
    segments = params.get("segments")
    if segments is None:
        segments = ("hot", "warm", "cold")
    else:
        segments = tuple(segments)
        if not segments:
            raise ConfigError("池分段不得为空: %s" % node.get("id"))
    phases = params.get("phases")
    if phases is not None:
        phases = tuple(phases)
        if len(phases) != 5:
            raise ConfigError("池阶段必须是五元组: %s" % node.get("id"))
    chain_stream = params.get("chain_stream")
    if chain_stream is None:
        chain_stream = "pool.delta"
    elif not isinstance(chain_stream, str) or not chain_stream:
        raise ConfigError("池链流名称必须是非空字符串: %s" % node.get("id"))
    try:
        body = PoolBody(
            str(node["id"]),
            capacity=capacity,
            expire_seconds=expire_seconds,
            leave_grace=leave_grace,
            admit_grace=admit_grace,
            reside_grace=reside_grace,
            alert_threshold=alert_threshold,
            segments=segments,
            expire_interval=expire_interval,
            alert_interval=alert_interval,
            sector_interval=sector_interval,
            schema_name=str(params.get("schema_name") or "pool.v1"),
            phases=phases,
            label=str(node.get("label") or ""),
            chain_from_delta=bool(params.get("chain_from_delta", False)),
            chain_stream=chain_stream,
            allow_reenter=bool(params.get("allow_reenter", False)),
        )
    except ValueError as exc:
        raise ConfigError(str(exc)) from None
    _apply_common(body, node, "pool")
    body.out_kinds = ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"]
    return body


TYPE_FACTORIES = {
    "demo_mapper": _factory_demo_mapper,
    "demo_sink": _factory_demo_sink,
    "clock_heartbeat": _factory_clock_heartbeat,
    "hotspot_scan": _factory_hotspot_scan,
    "hotspot_score": _factory_hotspot_score,
    "materializer": _factory_materializer,
    "composite": _factory_composite,
    "pool": _factory_pool,
    "signal_threshold": _factory_signal_threshold,
    "dual_ma": _factory_dual_ma,
    "forwarder": _factory_forwarder,
    "delay": _factory_delay,
    "view": _factory_view,
    "calendar": _factory_calendar,
    "clock_source": _factory_clock_source,
    "market_source": _factory_market_source,
    "bar_router": _factory_bar_router,
    "time_aligner": _factory_time_aligner,
    "bar_validator": _factory_bar_validator,
    "missing_value": _factory_missing_value,
    "outlier_detector": _factory_outlier_detector,
    "field_normalizer": _factory_field_normalizer,
    "deduplicator": _factory_deduplicator,
    "lookahead_checker": _factory_lookahead_checker,
    "survivorship_adjuster": _factory_survivorship_adjuster,
    "fundamental_source": _factory_fundamental_source,
    "alt_source": _factory_alt_source,
    "macro_source": _factory_macro_source,
    "corporate_action_source": _factory_corporate_action_source,
    "index_constituent_source": _factory_index_constituent_source,
    "snapshotter": _factory_snapshotter,
    "turnover_factor": _factory_turnover_factor,
    "factor_combiner": _factory_factor_combiner,
    "liquidity_estimator": _factory_liquidity_estimator,
    "event_feature": _factory_event_feature,
    "ml_inference": _factory_ml_inference,
    "ranking_signal": _factory_ranking_signal,
    "timing_signal": _factory_timing_signal,
    "event_driven_signal": _factory_event_driven_signal,
    "mean_reversion_signal": _factory_mean_reversion_signal,
    "signal_smoother": _factory_signal_smoother,
    "signal_conflict_resolver": _factory_signal_conflict_resolver,
    "signal_decay": _factory_signal_decay,
    "constraint_handler": _factory_constraint_handler,
    "rebalance_scheduler": _factory_rebalance_scheduler,
    "cash_manager": _factory_cash_manager,
    "strategy_allocator": _factory_strategy_allocator,
    "target_position_generator": _factory_target_position_generator,
    "concentration_limit": _factory_concentration_limit,
    "industry_limit": _factory_industry_limit,
    "volatility_targeting": _factory_volatility_targeting,
    "liquidity_risk": _factory_liquidity_risk,
    "correlation_risk": _factory_correlation_risk,
    "compliance_check": _factory_compliance_check,
    "circuit_breaker": _factory_circuit_breaker,
    "stress_tester": _factory_stress_tester,
    "risk_budget_allocator": _factory_risk_budget_allocator,
    "order_splitter": _factory_order_splitter,
    "order_state_tracker": _factory_order_state_tracker,
    "order_retrier": _factory_order_retrier,
    "order_amender": _factory_order_amender,
    "order_prioritizer": _factory_order_prioritizer,
    "execution_algo_selector": _factory_execution_algo_selector,
    "order_auditor": _factory_order_auditor,
    "vwap_executor": _factory_vwap_executor,
    "twap_executor": _factory_twap_executor,
    "pov_executor": _factory_pov_executor,
    "iceberg_executor": _factory_iceberg_executor,
    "smart_order_router": _factory_smart_order_router,
    "slippage_estimator": _factory_slippage_estimator,
    "execution_analyzer": _factory_execution_analyzer,
    "transaction_cost_model": _factory_transaction_cost_model,
    "margin_calculator": _factory_margin_calculator,
    "account_reconciler": _factory_account_reconciler,
    "corporate_action_processor": _factory_corporate_action_processor,
    "multi_account_manager": _factory_multi_account_manager,
    "attribution_analyzer": _factory_attribution_analyzer,
    "tca_analyzer": _factory_tca_analyzer,
    "realtime_monitor": _factory_realtime_monitor,
    "strategy_health_monitor": _factory_strategy_health_monitor,
    "metrics_exporter": _factory_metrics_exporter,
    "bar_adjuster": _factory_bar_adjuster,
    "business_hotspot_scan": _factory_business_hotspot_scan,
    "business_hotspot_score": _factory_business_hotspot_score,
    "momentum": _factory_momentum,
    "volatility": _factory_volatility,
    "ic_tracker": _factory_ic_tracker,
    "cross_section_normalizer": _factory_cross_section_normalizer,
    "weights": _factory_weights,
    "portfolio_optimizer": _factory_portfolio_optimizer,
    "risk_gate": _factory_risk_gate,
    "risk_drawdown": _factory_risk_drawdown,
    "drawdown_ctrl": _factory_drawdown_controller,
    "order_intent": _factory_order_intent,
    "order_router": _factory_order_router,
    "matcher": _factory_matcher,
    "fill_handler": _factory_fill_handler,
    "position_ledger": _factory_position_ledger,
    "attribution": _factory_attribution,
    "performance": _factory_performance,
    "metrics_report": _factory_metrics_report,
    # 任务 5（P0-1 平台即统一体）：设计器六体（DSL 可编译；平台单例体）
    "input_source": _factory_input_source,
    "designer": _factory_designer,
    "validator": _factory_validator,
    "compiler": _factory_compiler,
    "renderer": _factory_renderer,
    "problem_view": _factory_problem_view,
    # 任务 10（P1-10 测试面板）：测试器体（DSL 可编译；平台单例体）
    "tester": _factory_tester,
    # 任务 11（P1-11 审查+diff+审计+协作）：定义浏览器体（DSL 可编译；平台单例体）
    "definition_browser": _factory_definition_browser,
    # 任务 12（P1-12＋12.7 平台九体统一验收）：平台体五行（doc C §9:340-348
    # registry/gate/audit/generator/ai_gateway——DSL 可编译；平台单例体）＋
    # 回放体（spec.md:120，另册注册——非 doc C §9 九体表行）
    "registry": _factory_registry,
    "gate": _factory_gate,
    "audit": _factory_audit,
    "generator": _factory_generator,
    "ai_gateway": _factory_ai_gateway,
    "replay": _factory_replay,
}


class _CompileContext:
    """编译上下文：流映射、id 去重、节点递归构建与展开标记。"""

    def __init__(self, stream_map, expand=False):
        self.stream_map = stream_map
        self.seen: set[str] = set()
        self.expand = bool(expand)

    def build(self, node):
        if not isinstance(node, dict):
            raise ConfigError("统一体节点必须是 JSON 对象")
        body_id = node.get("id")
        if not isinstance(body_id, str) or not body_id:
            raise ConfigError("统一体必须声明字符串 id")
        if body_id in self.seen:
            raise ConfigError("统一体 id 重复: %s" % body_id)
        self.seen.add(body_id)
        node_type = node.get("type")
        factory = TYPE_FACTORIES.get(node_type)
        if factory is None:
            raise ConfigError("未知统一体类型: %r（id=%s）" % (node_type, body_id))
        body = factory(node, self)
        _apply_module_switches(body, node)
        ensure_skeleton(body, node)
        self._wire_platform_modules(body, node)
        self._validate_streams(body)
        self._validate_kinds(body)
        container = node.get("container")
        if container:
            spec = container_from_dict(container)
            annotate(body, spec)
            validate_container(spec, body)
        return body

    def _wire_platform_modules(self, body, node) -> None:
        """M7/M11 平台流接线（编译期，v3-6 P0-3）：observe→sys.metrics、
        control→sys.control。缺省语义与 ensure_skeleton 镜像一致：modules 未声
        明的键默认开（body.modules 由 _apply_module_switches / ensure_skeleton 归
        一后作为单一事实来源）。

        - observe 开（produce 未显式关）且 sys.metrics 已声明且 schema 含 Mtr →
          _wrap_observe 包装（每拍一条 MetricEvent，source=<body_id>），并把
          sys.metrics 计入产出、Mtr 计入出类；produce 显式关 → 不接线（依赖
          违约由 linter 4.4 报告，不向已清空的产出表回填）。
        - control 关 → 从订阅摘除 sys.control（M11=off：不接受 Control 事件）；
          control 开且 sys.control 已声明 → 计入订阅（M11=on：Control 事件可
          投递到该体；未声明时 run.post_control_event 会按同一契约懒注册）。
        - 平台流未声明 → 优雅跳过（现有 DSL 不声明这两条流，接线零影响）。
        """
        flags = getattr(body, "modules", None)
        if not isinstance(flags, dict):
            return
        observe_on = flags.get("observe", True)
        if (
            observe_on
            and flags.get("produce", True)
            and METRICS_STREAM in self.stream_map
            and METRICS_KIND in self.stream_map[METRICS_STREAM].schema
        ):
            _wrap_observe(body)
        if flags.get("control", True) is False:
            if CONTROL_STREAM in body.subscribe:
                body.subscribe = [
                    name for name in body.subscribe if name != CONTROL_STREAM
                ]
        elif (
            flags.get("control", True)
            and CONTROL_STREAM in self.stream_map
            and CONTROL_STREAM not in body.subscribe
        ):
            body.subscribe = list(body.subscribe) + [CONTROL_STREAM]

    def _validate_streams(self, body) -> None:
        # METRICS_STREAM：compile_graph 尾部恒定注册（任务 8/P8-H24 看板订阅口径），
        # 编译期体构建先于该注册——订阅校验对内置恒定流放行。
        for name in body.subscribe:
            if name not in self.stream_map and name != METRICS_STREAM:
                raise ConfigError("统一体 %s 订阅了未注册的流 %s" % (body.id, name))
        for name in body.produce:
            if name not in self.stream_map:
                raise ConfigError("统一体 %s 产出了未注册的流 %s" % (body.id, name))

    def _validate_kinds(self, body) -> None:
        kinds = getattr(body, "out_kinds", None) or []
        for kind in kinds:
            matched = [
                name
                for name in body.produce
                if name in self.stream_map and kind in self.stream_map[name].schema
            ]
            if not matched:
                raise ConfigError(
                    "统一体 %s 的事件 kind=%s 不在任何产出流 schema" % (body.id, kind)
                )


def _build_streams(raw) -> list:
    """解析流六元组，任何非法值抛 ConfigError。"""
    if not isinstance(raw, list) or not raw:
        raise ConfigError("图必须声明 streams 列表")
    specs = []
    names = set()
    for item in raw:
        if not isinstance(item, dict) or not item.get("name"):
            raise ConfigError("流必须声明 name")
        name = str(item["name"])
        if name in names:
            raise ConfigError("流名重复: %s" % name)
        names.add(name)
        semantics = str(item.get("semantics", SEM_SNAPSHOT))
        if semantics not in VALID_SEMANTICS:
            raise ConfigError("非法流载荷语义: %r（流 %s）" % (semantics, name))
        buffer = str(item.get("buffer", BUFFER_BOUNDED))
        if buffer not in VALID_BUFFER:
            raise ConfigError("非法缓冲策略: %r（流 %s）" % (buffer, name))
        order = str(item.get("order", ORDER_FIFO))
        if order not in VALID_ORDER:
            raise ConfigError("非法顺序语义: %r（流 %s）" % (order, name))
        try:
            capacity = int(item.get("capacity", 64))
        except (TypeError, ValueError):
            raise ConfigError("流容量必须是整数: %s" % name) from None
        if capacity < 1:
            raise ConfigError("流容量必须为正: %s" % name)
        specs.append(
            StreamSpec(
                name=name,
                schema=frozenset(item.get("schema") or ()),
                key=str(item.get("key", "subject")),
                order=order,
                buffer=buffer,
                semantics=semantics,
                capacity=capacity,
            )
        )
    return specs


def _expand_body(body, ctx) -> list:
    """递归展开复合统一体：子体提升为顶层统一体，父容器被消除。

    展开时把父体声明的 timers 按 child 拆给子体，写成子体属性 ``timer_specs``，
    供运行时按子体 id 直接注册（折叠态仍由 CompositeBody 代理注册）。
    """
    if isinstance(body, CompositeBody):
        for spec in body.timers:
            child_id = str(spec.get("child") or spec.get("body_id") or body.id)
            child = body.child_table.get(child_id)
            if child is None:
                continue
            specs = list(getattr(child, "timer_specs", []) or [])
            specs.append(
                {
                    "kind": str(spec["kind"]),
                    "interval": float(spec.get("interval", 1.0)),
                    "end_time": None
                    if spec.get("end_time") is None
                    else float(spec["end_time"]),
                }
            )
            child.timer_specs = specs
        out = []
        for child in body.children:
            out.extend(_expand_body(child, ctx))
        return out
    return [body]


def _is_pure_forwarder(body) -> bool:
    """纯转发体判据：forward_only ∧ S=∅ ∧ 无定时 ∧ 恰好 1 订阅 + 1 产出。"""
    if not getattr(body, "forward_only", False):
        return False
    if dict(body.state or {}):
        return False
    if getattr(body, "timers", None) or getattr(body, "timer_specs", None):
        return False
    if hasattr(body, "timer_registrations") and body.timer_registrations():
        return False
    if getattr(body, "out_kinds", None):
        return False
    if len(body.subscribe) != 1 or len(body.produce) != 1:
        return False
    return True


def eliminate_pure_bodies(bodies):
    """在订阅表层消除纯转发体，返回 (保留体列表, 消除记录列表)。

    对每个下游保留体把 subscribe 中的 out_stream 原位替换为 in_stream 并去重；
    仅当 out_stream 由该纯转发体独占生产时才消除，避免多个生产者造成歧义。
    """
    kept = list(bodies)
    records = []
    skipped: set[str] = set()
    while True:
        target = None
        for body in kept:
            if body.id in skipped or not _is_pure_forwarder(body):
                continue
            out_stream = body.produce[0]
            others = [
                other
                for other in kept
                if other is not body and out_stream in other.produce
            ]
            if others:
                skipped.add(body.id)
                continue
            target = body
            break
        if target is None:
            break
        in_stream = target.subscribe[0]
        out_stream = target.produce[0]
        rewired = []
        for downstream in kept:
            if downstream is target or out_stream not in downstream.subscribe:
                continue
            fresh = []
            for name in downstream.subscribe:
                replacement = in_stream if name == out_stream else name
                if replacement not in fresh:
                    fresh.append(replacement)
            downstream.subscribe = fresh
            rewired.append(
                {"body": downstream.id, "from": out_stream, "to": in_stream}
            )
        kept = [body for body in kept if body is not target]
        still_produced = any(out_stream in body.produce for body in kept)
        records.append(
            {
                "removed": target.id,
                "in_stream": in_stream,
                "out_stream": out_stream,
                "rewired": rewired,
                "equivalent": True,
                "reason": "S=∅ ∧ f=forward",
                "stream_cleared": not still_produced,
            }
        )
    return kept, records


def compile_graph(dsl, expand=False, eliminate_pure=False) -> CompiledGraph:
    """编译图 DSL；expand=True 递归展开，eliminate_pure=True 消除纯组织转发体。

    v4.0 模块开关：入口先经 normalize_dsl_modules 归一化（深拷贝；生效键剔除），
    调用方 DSL 不被原地改写；订阅/产出关闭在 ctx.build 后处理覆盖。
    """
    if not isinstance(dsl, dict):
        raise ConfigError("图 DSL 必须是 JSON 对象")
    assert_types(dsl)
    dsl = normalize_dsl_modules(dsl)
    version = str(dsl.get("version", "v1"))
    streams = _build_streams(dsl.get("streams"))
    stream_map = {spec.name: spec for spec in streams}
    ctx = _CompileContext(stream_map, expand=expand)

    bodies = []
    for node in dsl.get("bodies") or []:
        bodies.append(ctx.build(node))
    if not bodies:
        raise ConfigError("图必须至少声明一个统一体")

    issues = []
    if expand:
        flattened = []
        for body in bodies:
            if isinstance(body, CompositeBody):
                issues.append("已展开复合统一体: %s" % body.id)
            flattened.extend(_expand_body(body, ctx))
        bodies = flattened
    else:
        for body in bodies:
            if isinstance(body, CompositeBody) and not body.folded:
                issues.append("复合统一体声明为展开态，但未传 expand=True: %s" % body.id)

    eliminations = []
    if eliminate_pure:
        bodies, eliminations = eliminate_pure_bodies(bodies)
        for record in eliminations:
            issues.append("已消除纯组织容器: %s" % record["removed"])

    source_subscriptions = {
        body.id: {
            "subscribe": list(body.subscribe),
            "produce": list(body.produce),
            "type": getattr(body, "dsl_type", "leaf"),
        }
        for body in bodies
    }
    port_decls = {}
    for node in dsl.get("bodies") or []:
        if isinstance(node, dict) and isinstance(node.get("ports"), dict):
            port_decls[str(node.get("id"))] = copy.deepcopy(node["ports"])
    # 任务 6（R1 单一数据通道）：内部指标流缺省注册（仅补流，不改任何体）。
    # 必须置于体构建与 _wire_platform_modules 门控之后——注册早于门控会让
    # M7 observe 平台开关把所有体包上指标产出（体级洪泛、纯组织容器产出新
    # kind 触发 L2、跨分区校验把 sys.metrics 误判为跨分区流）。DSL 显式声明
    # sys.metrics 的图此处为幂等 no-op；未声明的图由 System._mount 挂载
    # MonitorBody/ReplayBody 后经 Engine(metrics_stream=) 使用本流。
    if METRICS_STREAM not in stream_map:
        metrics_spec = StreamSpec(
            METRICS_STREAM,
            schema=frozenset({METRICS_KIND}),
            buffer=BUFFER_LATEST,
            capacity=64,
        )
        streams.append(metrics_spec)
        stream_map[metrics_spec.name] = metrics_spec
    return CompiledGraph(
        version=version,
        streams=streams,
        bodies=bodies,
        issues=issues,
        source_subscriptions=source_subscriptions,
        dsl=copy.deepcopy(dsl),
        expanded=bool(expand),
        eliminations=eliminations,
        port_decls=port_decls,
    )


def container_to_dict(spec) -> dict | None:
    """容器标注转普通字典（供 API / UI）。"""
    if spec is None:
        return None
    return {
        "category": spec.category,
        "name": spec.name,
        "pure_organizer": bool(spec.pure_organizer),
        "local_state_schema": spec.local_state_schema,
        "produces": list(spec.produces),
        "timers": list(spec.timers),
    }


def _body_dict(body, state=None) -> dict:
    """统一体树节点（递归包含子体、dispatch 与容器标注）。"""
    current = body.state if state is None else state
    children_state = current.get("children", {})
    item = {
        "id": body.id,
        "type": getattr(body, "dsl_type", "leaf"),
        "label": body.label,
        "role": getattr(body, "dsl_role", ""),
        "subscribe": list(body.subscribe),
        "produce": list(body.produce),
        "state_bytes": len(body.serialize(current)),
        "container": container_to_dict(getattr(body, "container", None)),
        "modules": dict(getattr(body, "modules", {}) or {}),
        "version": str(getattr(body, "version", "1.0.0")),
        "schemaVersion": str(getattr(body, "schemaVersion", "1")),
        "contract": copy.deepcopy(getattr(body, "contract", {}) or {}),
        "fn": dict(getattr(body, "fn_decl", {}) or {}),
    }
    if isinstance(body, CompositeBody):
        item["folded"] = bool(body.folded)
        item["child_count"] = len(body.children)
        item["dispatch"] = [
            {
                "child": rule["child"],
                "kinds": None if rule["kinds"] is None else list(rule["kinds"]),
                "subjects": None if rule["subjects"] is None else list(rule["subjects"]),
            }
            for rule in body.dispatch
        ]
        item["children"] = [
            _body_dict(child, children_state.get(child.id))
            for child in body.children
        ]
    return item


def dsl_to_dict(compiled: CompiledGraph) -> dict:
    """给 API 用的图描述：流六元组、体树、dispatch 与容器标注。

    任务 6（6.10）：内部指标流是装配侧通道，不进任何编译期视图输出。
    """
    streams = [
        {
            "name": spec.name,
            "schema": sorted(spec.schema),
            "key": spec.key,
            "order": spec.order,
            "buffer": spec.buffer,
            "semantics": spec.semantics,
            "capacity": spec.capacity,
        }
        for spec in compiled.streams
        if spec.name not in INTERNAL_STREAMS
    ]
    return {
        "version": compiled.version,
        "expanded": bool(compiled.expanded),
        "streams": streams,
        "bodies": [_body_dict(body) for body in compiled.bodies],
        "issues": list(compiled.issues),
    }
