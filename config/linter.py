"""结构 linter L1–L10 + 端口契约 E-PORT-01..17 + 设计规范负面规则 17.3/13.5.2/17.6/17.10/17.43（任务 17 缺口 11）：规则清单、命中详情、修复建议与提升建议。"""

from __future__ import annotations

import copy
import inspect

from sdk.composite import CompositeBody
from sdk.container import is_pure

MAX_POOL_CAPACITY = 100
POOL_READ_KINDS = ("pool.snapshot", "pool.delta", "pool.sorted", "pool.alert")

DEFAULT_THRESHOLDS = {"children": 5, "fn_lines": 200, "subscriptions": 8}

RULES = [
    {
        "id": "L1",
        "title": "纯组织容器无本层 state",
        "level": "error",
        "description": "纯组织容器的 S=∅：不得有本层 state 或 local_state。",
    },
    {
        "id": "L2",
        "title": "纯组织容器无产出事件",
        "level": "error",
        "description": "纯组织容器只转发，不产出新 kind（out_kinds 必须为空）。",
    },
    {
        "id": "L3",
        "title": "定时注册唯一",
        "level": "error",
        "description": "同一 (body_id, kind) 只能有一条定时注册，折叠代理与子体声明不得冲突。",
    },
    {
        "id": "L4",
        "title": "折叠/展开合法性",
        "level": "warning",
        "description": "折叠态子体必须有 dispatch 规则命中，timers 必须指向存在的子体。",
    },
    {
        "id": "L5",
        "title": "schema 类型匹配",
        "level": "error",
        "description": "物化体 Delta→Snapshot、池 chain 订阅、阈值信号产出 Command 必须匹配流语义。",
    },
    {
        "id": "L6",
        "title": "提升阈值提示",
        "level": "warning",
        "description": "子体数>5 / fn 行数>200 / 订阅数>8 时提示提升或拆分。",
    },
    {
        "id": "L7",
        "title": "订阅无悬空流",
        "level": "error",
        "description": "订阅/产出必须引用已声明流；无生产者的流给出警告。",
    },
    {
        "id": "L8",
        "title": "图版本切换边界",
        "level": "warning",
        "description": "业务统一体不得直接消费 ctl；ctrl kind 只允许 ctrl.graph.switch。",
    },
    {
        "id": "L9",
        "title": "池容量上限",
        "level": "error",
        "description": "池容量必须在 (0, %d] 区间。" % MAX_POOL_CAPACITY,
    },
    {
        "id": "L10",
        "title": "载荷语义一致",
        "level": "warning",
        "description": "out_kinds 必须落在产出流 schema；池四读 kind 齐全；Delta 不得被当快照写。",
    },
    {
        "id": "E-PORT-01",
        "title": "端口声明流不一致",
        "level": "error",
        "description": "声明的端口流必须已注册且落在该统一体的 subscribe/produce 列表内。",
    },
    {
        "id": "E-PORT-02",
        "title": "kind 集合与流 schema 不兼容",
        "level": "error",
        "description": "In 端口声明 kind 集与 filter kind 集必须落在流 schema。",
    },
    {
        "id": "E-PORT-03",
        "title": "端口语义不一致",
        "level": "error",
        "description": "显式 expect_sem 必须与流 semantics 一致（inherit 豁免）。",
    },
    {
        "id": "E-PORT-04",
        "title": "版本迁移缺位",
        "level": "error",
        "description": "生产方显式版本不在消费方版本区间时必须声明 adapter。",
    },
    {
        "id": "E-PORT-05",
        "title": "分区键错位",
        "level": "error",
        "description": "显式 key 与流 key 不一致时必须声明 Sharder 或 Join。",
    },
    {
        "id": "E-PORT-06",
        "title": "顺序要求不满足",
        "level": "error",
        "description": "order_req=FIFO 的 In 端口不得落在 Causal 流。",
    },
    {
        "id": "E-PORT-07",
        "title": "不可丢端口落在可丢流",
        "level": "error",
        "description": "droppable=false 的 In 端口不得落在 Latest 可丢流。",
    },
    {
        "id": "E-PORT-08",
        "title": "池接口错用",
        "level": "error",
        "description": "非池体不得订阅 pool.command；池体不得产出 pool.command；非池体不得产出池读流。",
    },
    {
        "id": "E-PORT-09",
        "title": "折叠调用参数不匹配",
        "level": "error",
        "description": "折叠 dispatch kind 必须落在父订阅 schema ∪ 定时代理；有订阅的子体必须有路由覆盖。",
    },
    {
        "id": "E-PORT-10",
        "title": "消除后不等价",
        "level": "error",
        "description": "消除记录必须带等价标记；重接消费者必须保持订阅；清空流不得仍有产出。",
    },
    {
        "id": "E-PORT-11",
        "title": "端口迁移记录不完整",
        "level": "error",
        "description": "版本切换记录必须携带六字段 port_map（在 sdk.refactor/tools.refactor 侧校验）。",
    },
    {
        "id": "E-PORT-12",
        "title": "未注册端口族",
        "level": "error",
        "description": "声明的端口族必须在 §16 端口族注册表内。",
    },
    {
        "id": "E-PORT-13",
        "title": "端口方向错用",
        "level": "error",
        "description": "统一体不得产出 timer.ticks；out-only 族不得声明为 In 端口，in-only 族不得声明为 Out 端口。",
    },
    {
        "id": "E-PORT-14",
        "title": "双向端口未拆",
        "level": "error",
        "description": "端口声明不得使用 direction=inout/both，必须拆成 in/out 两侧。",
    },
    {
        "id": "E-PORT-15",
        "title": "TimerIn 来源非定时注册",
        "level": "error",
        "description": "订阅 timer.ticks 必须自带注册（timer_registrations/timer_specs）或声明消费面（filter/端口 subjects）。",
    },
    {
        "id": "E-PORT-16",
        "title": "Observation 落在 Bounded 主路径",
        "level": "error",
        "description": "显式 Observation 角色的 In 端口必须落在 Latest 旁路流，不得落在 Bounded 主路径。",
    },
    {
        "id": "E-PORT-17",
        "title": "跨进程缺边界容器",
        "level": "error",
        "description": "CrossProcess 端口声明必须伴随 DSL processes 边界。",
    },
    {
        "id": "17.3",
        "title": "自造状态合并规则",
        "level": "error",
        "description": "禁止统一体自造状态合并规则（DSL merge_rules 非空即命中）；只能调用固定原语 put/apply_delta/remove/upsert/transition/stat_*/register_timer/emit/call_child。",
    },
    {
        "id": "13.5.2",
        "title": "增量算法未交叉验证",
        "level": "warning",
        "description": "形态 B 增量算法（form=B 或 incremental）必须开启 cross_validate 增量 vs 批量交叉验证；窗口/累加器状态放 L 槽经函数签名显式传入传出；未验证配置显示「未验证」警告。",
    },
    {
        "id": "17.6",
        "title": "自建定时机制",
        "level": "error",
        "description": "禁止统一体绕过唯一定时器自建定时机制（DSL self_timer 即命中）；定时必须经 timer_specs/timer_registrations 注册由唯一定时器驱动。",
    },
    {
        "id": "17.10",
        "title": "统计跨体共享",
        "level": "error",
        "description": "禁止统计跨体共享可变状态（DSL shared_stats 非空即命中）；共享统计必须事件化（Metric/Attention/Alert 端口产出，订阅者各自维护 S 槽）。",
    },
    {
        "id": "17.43",
        "title": "优化器在每事件热点路径",
        "level": "error",
        "description": "【v1.4】禁止把优化器函数（form=D 或 optimizer）放在每事件热点路径；必须按周期调用（只订阅 timer.ticks 或经 timer_specs 周期注册）。",
    },
    {
        "id": "4.4",
        "title": "模块开关与依赖规则",
        "level": "error",
        "description": "【v4.0/v3-6】modules 只取 11 键（subscribe/produce/timers/children/snapshot/migration/observe/view/ui/persist/control），值为布尔或 {on: 布尔}。十条依赖规则（显式声明才检查，未声明键默认开）：#1 produce 关→observe/view 可关（无产出体不发布/不渲染）；#2 subscribe 关→control 可关（无订阅体不接受控制）；#3 subscribe+timers 关→children 可关（无源无定时无子体）；#4 children 开须声明子体；#5 view 开须 produce 开；#6 ui 开须 view 开；#7 snapshot 开须声明 state.schema；#8 migration 开须声明 state{version,migration}；#9 observe 开须 produce 开；#10 control 开须 subscribe 开。children=off 合法（编译产无子体叶子体）。",
    },
]

RULE_IDS = tuple(rule["id"] for rule in RULES)


def _issue(rule, level, body, message, fix, stream=""):
    """构造一条 linter 命中。"""
    return {
        "rule": str(rule),
        "level": str(level),
        "body": str(body or ""),
        "stream": str(stream or ""),
        "message": str(message),
        "fix": str(fix),
    }


def _stream_map(compiled) -> dict:
    """流名 → 流规格。"""
    return {spec.name: spec for spec in compiled.streams}


def _pure_bodies(compiled) -> list:
    """纯组织统一体：容器标注 pure 或 forward_only。"""
    out = []
    for body in compiled.bodies:
        if is_pure(body) or getattr(body, "forward_only", False):
            out.append(body)
    return out


def _check_l1(compiled, issues, hits) -> None:
    for body in _pure_bodies(compiled):
        local = getattr(body, "local_state", None)
        if dict(body.state or {}) or (local and dict(local)):
            hits.append(body.id)
            issues.append(
                _issue(
                    "L1",
                    "error",
                    body.id,
                    "纯组织容器 %s 存在本层 state（%d 字节）" % (body.id, len(body.serialize(body.state))),
                    "移除本层 state，改为转发或在父容器聚合",
                )
            )


def _check_l2(compiled, issues, hits) -> None:
    for body in _pure_bodies(compiled):
        kinds = list(getattr(body, "out_kinds", None) or [])
        if kinds:
            hits.append(body.id)
            issues.append(
                _issue(
                    "L2",
                    "error",
                    body.id,
                    "纯组织容器 %s 产出新 kind: %s" % (body.id, ",".join(kinds)),
                    "纯组织只转发，不产出新 kind",
                )
            )


def _timer_registrations(body) -> list:
    """统一体声明的定时注册（复合体代理 + 叶子 timer_specs）。"""
    regs = []
    if hasattr(body, "timer_registrations"):
        regs.extend(list(body.timer_registrations()))
    for spec in getattr(body, "timer_specs", None) or []:
        regs.append(
            {
                "body_id": getattr(body, "id", ""),
                "kind": str(spec.get("kind")),
                "interval": spec.get("interval"),
                "end_time": spec.get("end_time"),
            }
        )
    return regs


def _check_l3(compiled, issues, hits) -> None:
    seen = {}
    for body in compiled.bodies:
        for reg in _timer_registrations(body):
            key = (str(reg.get("body_id")), str(reg.get("kind")))
            if key in seen:
                hits.append("%s::%s" % key)
                issues.append(
                    _issue(
                        "L3",
                        "error",
                        body.id,
                        "定时注册重复: body=%s kind=%s（首次声明于 %s）"
                        % (key[0], key[1], seen[key]),
                        "同一 (body, kind) 只保留一条注册；折叠代理与子体声明取其一",
                    )
                )
            else:
                seen[key] = body.id


def _check_l4(compiled, issues, hits) -> None:
    for body in compiled.bodies:
        if isinstance(body, CompositeBody):
            if body.folded:
                routed = {rule["child"] for rule in body.dispatch}
                for child in body.children:
                    if child.subscribe and child.id not in routed:
                        hits.append("%s→%s" % (body.id, child.id))
                        issues.append(
                            _issue(
                                "L4",
                                "warning",
                                body.id,
                                "折叠复合体 %s 的子体 %s 没有任何 dispatch 规则命中" % (body.id, child.id),
                                "为子体增加 dispatch 规则或改为展开态",
                            )
                        )
            for spec in body.timers:
                child_id = str(spec.get("child") or spec.get("body_id") or body.id)
                if child_id not in body.child_table:
                    hits.append("%s→%s" % (body.id, child_id))
                    issues.append(
                        _issue(
                            "L4",
                            "error",
                            body.id,
                            "复合体 %s 的 timers 指向不存在的子体 %s" % (body.id, child_id),
                            "修正 timers.child 或补上对应子体",
                        )
                    )
            if not body.folded and not compiled.expanded:
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L4",
                        "warning",
                        body.id,
                        "复合体 %s 声明为展开态但编译未展开" % body.id,
                        "调用 compile_graph(dsl, expand=True) 使子体独立订阅",
                    )
                )


def _check_l5(compiled, issues, hits) -> None:
    streams = _stream_map(compiled)
    for body in compiled.bodies:
        dsl_type = getattr(body, "dsl_type", "")
        if dsl_type == "materializer":
            spec_in = streams.get(getattr(body, "input_stream", ""))
            spec_out = streams.get(getattr(body, "output_stream", ""))
            if spec_in is not None and spec_in.semantics != "Delta":
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L5",
                        "error",
                        body.id,
                        "物化体 %s 的输入流 %s 语义为 %s，应为 Delta"
                        % (body.id, spec_in.name, spec_in.semantics),
                        "把输入流改为 Delta，或改用普通映射统一体",
                        stream=spec_in.name,
                    )
                )
            if spec_out is not None and spec_out.semantics != "Snapshot":
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L5",
                        "error",
                        body.id,
                        "物化体 %s 的输出流 %s 语义为 %s，应为 Snapshot"
                        % (body.id, spec_out.name, spec_out.semantics),
                        "把输出流改为 Snapshot",
                        stream=spec_out.name,
                    )
                )
        if dsl_type == "pool" and getattr(body, "chain_from_delta", False):
            # R1（任务11 工作1）：链吸收流可配置（PoolBody.chain_stream，默认
            # pool.delta；停留池经 pool.resident.delay1 延迟闭环订
            # pool.delta.delay）。订阅校验对准链流本身，而非硬编码流名。
            chain_stream = str(getattr(body, "chain_stream", "") or "pool.delta")
            if chain_stream not in body.subscribe:
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L5",
                        "error",
                        body.id,
                        "池 %s 声明 chain_from_delta 但未订阅 %s" % (body.id, chain_stream),
                        "在 subscribe 中加入 %s，或关闭 chain_from_delta" % chain_stream,
                        stream=chain_stream,
                    )
                )
        if dsl_type == "signal_threshold":
            for name in body.produce:
                spec = streams.get(name)
                if spec is not None and spec.semantics != "Command":
                    hits.append(body.id)
                    issues.append(
                        _issue(
                            "L5",
                            "error",
                            body.id,
                            "阈值信号体 %s 的产出流 %s 语义为 %s，应为 Command"
                            % (body.id, name, spec.semantics),
                            "把信号产出流改为 Command 语义",
                            stream=name,
                        )
                    )


def _fn_lines(body) -> int:
    """fn 源码行数；动态函数取不到源码时按 0 处理。"""
    try:
        source = inspect.getsource(body.fn)
    except (OSError, TypeError, IndentationError):
        return 0
    return len(source.splitlines())


def _check_l6(compiled, issues, hits, thresholds, promotions) -> None:
    rows = []
    for body in compiled.bodies:
        reasons = []
        children = len(body.children) if isinstance(body, CompositeBody) else 0
        subscriptions = len(body.subscribe)
        fn_lines = _fn_lines(body)
        if children > thresholds["children"]:
            reasons.append("子体数 %d > %d" % (children, thresholds["children"]))
        if fn_lines > thresholds["fn_lines"]:
            reasons.append("fn 行数 %d > %d" % (fn_lines, thresholds["fn_lines"]))
        if subscriptions > thresholds["subscriptions"]:
            reasons.append("订阅数 %d > %d" % (subscriptions, thresholds["subscriptions"]))
        if not reasons:
            continue
        rows.append(
            {
                "body": body.id,
                "children": children,
                "subscriptions": subscriptions,
                "fn_lines": fn_lines,
                "reasons": reasons,
            }
        )
        for reason in reasons:
            hits.append(body.id)
            issues.append(
                _issue(
                    "L6",
                    "warning",
                    body.id,
                    "提升阈值提示：%s %s" % (body.id, reason),
                    "评估提升为独立统一体或拆分复合体（保留语义差异记录）",
                )
            )
    promotions.extend(sorted(rows, key=lambda item: item["body"]))


def _dsl_subscriptions(nodes) -> list:
    """递归取 DSL 节点的 (id, subscribe, produce)。"""
    rows = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        rows.append(
            (
                str(node.get("id") or ""),
                list(node.get("subscribe") or []),
                list(node.get("produce") or []),
            )
        )
        if isinstance(node.get("children"), list):
            rows.extend(_dsl_subscriptions(node["children"]))
    return rows


def _check_l7(compiled, dsl, issues, hits) -> None:
    streams = set(_stream_map(compiled))
    if dsl is not None:
        for node_id, subs, prods in _dsl_subscriptions(dsl.get("bodies") or []):
            for name in subs:
                if name not in streams:
                    hits.append(node_id)
                    issues.append(
                        _issue(
                            "L7",
                            "error",
                            node_id,
                            "统一体 %s 订阅了未声明的流 %s" % (node_id, name),
                            "在 streams 中声明该流或修正订阅",
                            stream=name,
                        )
                    )
            for name in prods:
                if name not in streams:
                    hits.append(node_id)
                    issues.append(
                        _issue(
                            "L7",
                            "error",
                            node_id,
                            "统一体 %s 产出了未声明的流 %s" % (node_id, name),
                            "在 streams 中声明该流或修正产出",
                            stream=name,
                        )
                    )
    producers = {}
    for body in compiled.bodies:
        for name in body.produce:
            producers.setdefault(name, []).append(body.id)
    # 任务 6（6.10）：内部指标流由引擎常量注册（装配侧通道，非 DSL 声明），
    # 惰性导入避免循环依赖；其生产者是引擎本身，不参与 L7 生产者检查。
    from config.graph import INTERNAL_STREAMS

    for spec in compiled.streams:
        if spec.name in INTERNAL_STREAMS:
            continue
        if not producers.get(spec.name):
            hits.append(spec.name)
            issues.append(
                _issue(
                    "L7",
                    "warning",
                    spec.name,
                    "流 %s 无生产者（无生产者）" % spec.name,
                    "确认该流由外部注入，或补一个产出统一体",
                    stream=spec.name,
                )
            )


def _check_l8(compiled, issues, hits) -> None:
    streams = _stream_map(compiled)
    for body in compiled.bodies:
        if not body.id.startswith("sys.") and "ctl" in body.subscribe:
            hits.append(body.id)
            issues.append(
                _issue(
                    "L8",
                    "warning",
                    body.id,
                    "业务统一体 %s 直接订阅 ctl" % body.id,
                    "图切换只经引擎批次边界处理",
                    stream="ctl",
                )
            )
        for kind in getattr(body, "out_kinds", None) or []:
            if str(kind).startswith("ctrl.") and kind != "ctrl.graph.switch":
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L8",
                        "error",
                        body.id,
                        "统一体 %s 产出非切换 ctrl kind: %s" % (body.id, kind),
                        "ctrl kind 只允许 ctrl.graph.switch，其余走标准事件",
                        stream="ctl",
                    )
                )
    # ctl 流本身必须是 Command 语义
    spec = streams.get("ctl")
    if spec is not None and spec.semantics != "Command":
        hits.append("ctl")
        issues.append(
            _issue(
                "L8",
                "warning",
                "ctl",
                "ctl 流语义为 %s，应为 Command" % spec.semantics,
                "把 ctl 流改为 Command 语义",
                stream="ctl",
            )
        )


def _check_l9(compiled, issues, hits) -> None:
    for body in compiled.bodies:
        if getattr(body, "dsl_type", "") != "pool" and not hasattr(body, "pool_summary"):
            continue
        capacity = getattr(body, "capacity", None)
        if capacity is None:
            capacity = (body.state or {}).get("capacity")
        try:
            capacity = int(capacity)
        except (TypeError, ValueError):
            capacity = 0
        if capacity <= 0 or capacity > MAX_POOL_CAPACITY:
            hits.append(body.id)
            issues.append(
                _issue(
                    "L9",
                    "error",
                    body.id,
                    "池 %s 容量 %d 越界，必须满足 0 < capacity <= %d"
                    % (body.id, capacity, MAX_POOL_CAPACITY),
                    "把池容量调整到 1–%d" % MAX_POOL_CAPACITY,
                )
            )


def _check_l10(compiled, issues, hits) -> None:
    streams = _stream_map(compiled)
    for body in compiled.bodies:
        if is_pure(body) or getattr(body, "forward_only", False):
            continue
        for kind in getattr(body, "out_kinds", None) or []:
            matched = [
                name
                for name in body.produce
                if name in streams and kind in streams[name].schema
            ]
            if not matched:
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L10",
                        "error",
                        body.id,
                        "统一体 %s 的 out_kind=%s 不在任何产出流 schema" % (body.id, kind),
                        "把该 kind 加入产出流 schema，或修正 out_kinds",
                    )
                )
        if getattr(body, "dsl_type", "") == "pool" or hasattr(body, "pool_summary"):
            kinds = set(getattr(body, "out_kinds", None) or [])
            missing = [kind for kind in POOL_READ_KINDS if kind not in kinds]
            if missing:
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L10",
                        "error",
                        body.id,
                        "池 %s 缺少读接口 kind: %s" % (body.id, ",".join(missing)),
                        "池必须产出 snapshot/delta/sorted/alert 四种读事件",
                    )
                )
        # Delta 消费方不得直接当快照写（materializer / pool / entity_store 豁免）
        delta_subs = [
            name for name in body.subscribe
            if name in streams and streams[name].semantics == "Delta"
        ]
        if delta_subs and not (
            getattr(body, "dsl_type", "") in ("materializer", "pool")
            or hasattr(body, "entity_summary")
            or hasattr(body, "pool_summary")
        ):
            writes_snapshot = [
                name for name in body.produce
                if name in streams and streams[name].semantics == "Snapshot"
            ]
            if writes_snapshot:
                hits.append(body.id)
                issues.append(
                    _issue(
                        "L10",
                        "warning",
                        body.id,
                        "统一体 %s 消费 Delta 流 %s 并直接写快照流 %s"
                        % (body.id, ",".join(delta_subs), ",".join(writes_snapshot)),
                        "改用 materializer 汇聚 Delta 后再产出 Snapshot",
                        stream=delta_subs[0],
                    )
                )


# 设计规范负面规则（任务 17 缺口 11）：17.3/13.5.2/17.6/17.10/17.43
# 读 DSL 声明面（负面向样例可构造），引擎与 SDK 零改动。


def _dsl_nodes(nodes) -> list:
    """递归取 DSL 节点字典（含复合体 children），供设计规范负面规则读声明面。"""
    rows = []
    for node in nodes:
        if isinstance(node, dict):
            rows.append(node)
            if isinstance(node.get("children"), list):
                rows.extend(_dsl_nodes(node["children"]))
    return rows


def _is_form_b(node) -> bool:
    """形态 B 增量算法声明：form=B 或 incremental。"""
    return str(node.get("form") or "").upper() == "B" or bool(node.get("incremental"))


def _is_optimizer(node) -> bool:
    """优化器声明：form=D 或 optimizer。"""
    return str(node.get("form") or "").upper() == "D" or bool(node.get("optimizer"))


def _check_17_3(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    for node in _dsl_nodes(dsl.get("bodies") or []):
        if not node.get("merge_rules"):
            continue
        body_id = str(node.get("id") or "")
        hits.append(body_id)
        issues.append(
            _issue(
                "17.3",
                "error",
                body_id,
                "统一体 %s 自造状态合并规则（17.3）：只能调用固定原语" % body_id,
                "移除自造合并规则；状态合并只走固定原语 put/apply_delta/remove/upsert/transition/stat_*/register_timer/emit/call_child",
            )
        )


def _check_13_5_2(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    for node in _dsl_nodes(dsl.get("bodies") or []):
        if not _is_form_b(node) or node.get("cross_validate"):
            continue
        body_id = str(node.get("id") or "")
        hits.append(body_id)
        issues.append(
            _issue(
                "13.5.2",
                "warning",
                body_id,
                "增量算法未交叉验证：统一体 %s 形态 B 滚动/累加状态显示「未验证」（13.5.2）" % body_id,
                "开启 cross_validate 增量 vs 批量交叉验证；窗口/累加器状态放 L 槽经函数签名显式传入传出",
            )
        )


def _check_17_6(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    for node in _dsl_nodes(dsl.get("bodies") or []):
        if not node.get("self_timer"):
            continue
        body_id = str(node.get("id") or "")
        hits.append(body_id)
        issues.append(
            _issue(
                "17.6",
                "error",
                body_id,
                "统一体 %s 绕过唯一定时器自建定时机制（17.6）" % body_id,
                "删除自建定时逻辑；定时经 timer_specs/timer_registrations 注册由唯一定时器驱动",
            )
        )


def _check_17_10(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    for node in _dsl_nodes(dsl.get("bodies") or []):
        stats = node.get("shared_stats")
        if not stats:
            continue
        body_id = str(node.get("id") or "")
        names = ",".join(
            str(item) for item in (stats if isinstance(stats, (list, tuple)) else [stats])
        )
        hits.append(body_id)
        issues.append(
            _issue(
                "17.10",
                "error",
                body_id,
                "统一体 %s 声明跨体共享统计: %s（17.10）" % (body_id, names),
                "共享统计必须事件化：经 Metric/Attention/Alert 端口产出，订阅者各自维护 S 槽",
            )
        )


def _check_17_43(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    for node in _dsl_nodes(dsl.get("bodies") or []):
        if not _is_optimizer(node):
            continue
        event_subs = [
            str(name) for name in (node.get("subscribe") or []) if str(name) != "timer.ticks"
        ]
        if not event_subs:
            continue
        body_id = str(node.get("id") or "")
        hits.append(body_id)
        issues.append(
            _issue(
                "17.43",
                "error",
                body_id,
                "优化器统一体 %s 在每事件热点路径（订阅 %s）（17.43）：必须按周期调用"
                % (body_id, ",".join(event_subs)),
                "优化器只保留 timer.ticks 定时驱动或经 timer_specs 周期注册，不放每事件热点路径",
                stream=event_subs[0],
            )
        )


# v4.0/v3-6 模块依赖规则表（#5/#6/#9/#10）：显式声明时开 key 要求 dep 同开
# （关闭即违约；#1/#2/#3 为合法化负面规则——仅关产出/订阅/定时/子体时干净）。
_MODULE_DEPENDS = {"view": "produce", "ui": "view", "control": "subscribe", "observe": "produce"}


def _module_on(modules, key) -> bool:
    """模块开关取值：布尔 → 布尔；{on} → on；缺省默认开。"""
    raw = modules.get(key, True)
    if isinstance(raw, dict):
        return bool(raw.get("on", True))
    return bool(raw)


def _check_4_4(dsl, issues, hits) -> None:
    if not isinstance(dsl, dict):
        return
    from config.graph import MODULE_KEYS  # 函数内导入：linter → graph 单向依赖

    for node in _dsl_nodes(dsl.get("bodies") or []):
        modules = node.get("modules")
        if modules is None:
            continue
        body_id = str(node.get("id") or "")
        if not isinstance(modules, dict):
            hits.append(body_id)
            issues.append(
                _issue(
                    "4.4",
                    "error",
                    body_id,
                    "统一体 %s 的 modules 必须是 {模块名: 布尔|{on: 布尔}} 对象（4.4）" % body_id,
                    "modules 只取 11 键，值为布尔或 {on: 布尔}",
                )
            )
            continue
        for key, raw in modules.items():
            shape_ok = isinstance(raw, bool) or (
                isinstance(raw, dict) and isinstance(raw.get("on"), bool)
            )
            if not shape_ok or key not in MODULE_KEYS:
                hits.append(body_id)
                issues.append(
                    _issue(
                        "4.4",
                        "error",
                        body_id,
                        "统一体 %s 的模块开关 %s 非法（4.4）: %r" % (body_id, key, raw),
                        "键取 11 键之一（subscribe/produce/timers/children/snapshot/"
                        "migration/observe/view/ui/persist/control），值取布尔或 {on: 布尔}",
                    )
                )
        for key, dep in _MODULE_DEPENDS.items():
            # 显式键依赖语义（v3-6 MF-R3-8）：仅当 key 与 dep 均在 modules 中
            # 显式声明、key 开而 dep 关时报违约——未声明键默认开，不触发
            # （缺省合法化：#1/#2/#3 负面规则要求仅关产出/订阅/定时/子体时干净）。
            if (
                key in modules
                and _module_on(modules, key)
                and dep in modules
                and not _module_on(modules, dep)
            ):
                hits.append(body_id)
                issues.append(
                    _issue(
                        "4.4",
                        "error",
                        body_id,
                        "统一体 %s 模块依赖违约（4.4）: %s 开启要求 %s 同开"
                        % (body_id, key, dep),
                        "同时开启 %s，或关闭 %s" % (dep, key),
                    )
                )
        # 规则 #4（children 显式开须声明子体）：children=off 合法（编译产无子体
        # 叶子体，v3-6 M4），children=on 声明了却无 children 声明属违约。
        if "children" in modules and _module_on(modules, "children") and not node.get("children"):
            hits.append(body_id)
            issues.append(
                _issue(
                    "4.4",
                    "error",
                    body_id,
                    "统一体 %s 声明 children=on 却未声明 children 子体列表（4.4）"
                    % body_id,
                    "声明非空 children 列表，或关闭 children 模块",
                )
            )
        # 规则 #7（snapshot 显式开须声明 state.schema）：声明=键存在。
        if (
            "snapshot" in modules
            and _module_on(modules, "snapshot")
            and not (
                isinstance(node.get("state"), dict)
                and "schema" in node["state"]
            )
        ):
            hits.append(body_id)
            issues.append(
                _issue(
                    "4.4",
                    "error",
                    body_id,
                    "统一体 %s 声明 snapshot=on 却未声明 state.schema（4.4）"
                    % body_id,
                    "声明 state.schema 槽位结构，或关闭 snapshot 模块",
                )
            )
        # 规则 #8（migration 显式开须声明 state{version,migration}）：声明=键存在。
        state_decl = node.get("state") if isinstance(node.get("state"), dict) else {}
        if (
            "migration" in modules
            and _module_on(modules, "migration")
            and not (
                "version" in state_decl and "migration" in state_decl
            )
        ):
            hits.append(body_id)
            issues.append(
                _issue(
                    "4.4",
                    "error",
                    body_id,
                    "统一体 %s 声明 migration=on 却未声明 state{version,migration}（4.4）"
                    % body_id,
                    "声明 state.version 与 state.migration 迁移机件，或关闭 migration 模块",
                )
            )


def lint_graph(compiled, dsl=None, thresholds=None) -> dict:
    """执行 L1–L10，返回规则清单、命中、摘要、提升建议与消除记录。"""
    thresholds = dict(DEFAULT_THRESHOLDS if thresholds is None else thresholds)
    issues = []
    promotions = []
    hits_by_rule = {rule_id: [] for rule_id in RULE_IDS}

    checks = (
        ("L1", _check_l1),
        ("L2", _check_l2),
        ("L3", _check_l3),
        ("L4", _check_l4),
        ("L5", _check_l5),
        ("L7", _check_l7),
        ("L8", _check_l8),
        ("L9", _check_l9),
        ("L10", _check_l10),
    )
    for rule_id, func in checks:
        if rule_id == "L7":
            func(compiled, dsl, issues, hits_by_rule[rule_id])
        else:
            func(compiled, issues, hits_by_rule[rule_id])
    _check_l6(compiled, issues, hits_by_rule["L6"], thresholds, promotions)

    # 设计规范负面规则（缺口 11）：读 DSL 声明面，dsl 缺省时静默跳过
    for rule_id, func in (
        ("17.3", _check_17_3),
        ("13.5.2", _check_13_5_2),
        ("17.6", _check_17_6),
        ("17.10", _check_17_10),
        ("17.43", _check_17_43),
        ("4.4", _check_4_4),
    ):
        func(dsl, issues, hits_by_rule[rule_id])

    from config import ports as _ports  # 函数内导入：linter → ports 单向依赖
    for item in _ports.port_issues(compiled, dsl):
        issues.append(item)
        hits_by_rule.setdefault(item["rule"], []).append(item["body"] or item["stream"])

    issues.sort(key=lambda item: (item["rule"], item["body"], item["message"]))
    rules = []
    for rule in RULES:
        rules.append(
            {
                "id": rule["id"],
                "title": rule["title"],
                "level": rule["level"],
                "description": rule["description"],
                "hits": list(hits_by_rule[rule["id"]]),
            }
        )
    errors = sum(1 for item in issues if item["level"] == "error")
    warnings = sum(1 for item in issues if item["level"] == "warning")
    return {
        "rules": rules,
        "issues": issues,
        "summary": {"errors": errors, "warnings": warnings, "rules": len(RULES)},
        "promotions": promotions,
        "eliminations": list(getattr(compiled, "eliminations", []) or []),
        "thresholds": thresholds,
    }


# ==================== 字段级路径（v3-7 任务 4 / P4-H32） ====================


# 规则 → 体级字段（图 DSL 相对路径；表外规则按体/流兜底推导）
_ISSUE_PATH_FIELDS = {
    "L1": "state",
    "L2": "produce",
    "L3": "timers",
    "L4": "timers",
    "L5": "subscribe",
    "L6": "",
    "L7": "",
    "L8": "subscribe",
    "L9": "params.capacity",
    "L10": "produce",
    "17.3": "",
    "13.5.2": "",
    "17.6": "timers",
    "17.10": "",
    "17.43": "",
    "4.4": "modules",
}


def issue_path(issue) -> str:
    """单条 issue 的字段级路径推导（纯函数；判据 5）。

    图 DSL 相对路径口径：``bodies.<id>.<field>``（体级字段，如
    ``bodies.pool.params.capacity``）/ ``streams.<name>``（流级，L7 悬空流）/
    ``bodies.<id>.ports.<stream>``（E-PORT 端口契约）。E-PORT-01..17 落端口
    域；L1-L10/17.x/13.5.2/4.4 按 _ISSUE_PATH_FIELDS 映射体级字段；兜底：
    有 body → ``bodies.<body>``，有 stream → ``streams.<stream>``，否则空串。
    空串仅当 issue 无体无流（无定位信息的全局提示）。
    """
    if not isinstance(issue, dict):
        return ""
    rule = str(issue.get("rule") or "")
    body = str(issue.get("body") or "")
    stream = str(issue.get("stream") or "")
    if rule.startswith("E-PORT"):
        if body and stream:
            return "bodies.%s.ports.%s" % (body, stream)
        if body:
            return "bodies.%s.ports" % body
        return "streams.%s" % stream if stream else ""
    if rule == "L7":
        if stream:
            return "streams.%s" % stream
        return "bodies.%s.subscribe" % body if body else ""
    if rule in _ISSUE_PATH_FIELDS:
        field = _ISSUE_PATH_FIELDS[rule]
        if not body:
            return "streams.%s" % stream if stream else ""
        return "bodies.%s" % body if not field else "bodies.%s.%s" % (body, field)
    if body:
        return "bodies.%s" % body
    return "streams.%s" % stream if stream else ""


def enrich_issue_paths(lint_report):
    """lint 报告副本富化：每条 issue 增 ``path``（判据 5；纯函数）。

    入参深拷贝后逐条补 ``issue_path``——**绝不改动入参**，也不触碰
    ``lint_graph``/``_issue`` 的 6 键原始输出（三处既有形状断言
    test_m17_gap11_negrules / test_ports / test_designer 钉死 6 键/4 键，
    富化收口在本函数＝外层校验出口）。调用点：``validate_design``
    （config/designer.py）与 ``validate_definition_payload``
    （bodies/designer.py）。非 dict 入参原样返回（编译失败降级 {}）。
    """
    if not isinstance(lint_report, dict):
        return lint_report
    report = copy.deepcopy(lint_report)
    issues = report.get("issues")
    if isinstance(issues, list):
        for issue in issues:
            if isinstance(issue, dict):
                issue["path"] = issue_path(issue)
    return report
