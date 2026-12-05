"""DSL 类型系统：配置期校验流六元组与统一体 schema。

纯函数 ``validate_dsl_types`` 返回问题清单；``assert_types`` 在存在 error 时抛
``ConfigError``（画布不渲染该图）。所有检查都在构建任何统一体之前完成。
"""

from __future__ import annotations

from sdk.container import ConfigError

SEMANTICS = ("Snapshot", "Delta", "Command")
ORDERS = ("FIFO", "Causal")
BUFFERS = ("Bounded", "Latest")

# 内置恒定注册流（与 graph.METRICS_STREAM 字面一致；此处不 import graph 以免
# 循环依赖）：compile_graph 尾部对未声明图恒补注册——T2 校验 DSL 声明面时把
# 该流视为已声明（任务 8/P8-H24：看板统一体订阅 MetricEvent 即订阅本流）。
BUILTIN_STREAMS = frozenset({"sys.metrics"})

FIX_STREAM = "补齐流的 name/schema/semantics/order/buffer/capacity 六元组"
FIX_BODY = "补齐统一体的 id/type/subscribe/produce 声明"
FIX_POOL = "池容量必须为正整数、到期时长为正、segments 非空、phases 为五元组"
FIX_PURE = "纯组织节点只转发：移除本层 state/定时/产出，改用 forwarder"


def _issue(rule, message, fix, level="error", body="", stream=""):
    """构造一条类型问题；body/stream 仅用于稳定排序与定位。"""
    return {
        "rule": str(rule),
        "level": str(level),
        "message": str(message),
        "fix": str(fix),
        "body": str(body or ""),
        "stream": str(stream or ""),
    }


def _is_int(value) -> bool:
    """严格整数（排除 bool）。"""
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value) -> bool:
    """严格数值（排除 bool）。"""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _resolve_types(known_types):
    """延迟导入类型工厂表，避免 config.graph ↔ typesystem 循环导入。"""
    if known_types is not None:
        return known_types
    from config.graph import TYPE_FACTORIES

    return TYPE_FACTORIES


def _check_streams(raw, issues) -> dict:
    """T1/T5：校验流六元组并返回 name → 描述字典。"""
    if not isinstance(raw, list) or not raw:
        issues.append(_issue("T1", "streams 必须是非空列表", FIX_STREAM))
        return {}
    stream_map = {}
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            issues.append(_issue("T1", "第 %d 条流必须是 JSON 对象" % index, FIX_STREAM))
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name:
            issues.append(_issue("T1", "第 %d 条流必须声明非空字符串 name" % index, FIX_STREAM))
            continue
        if name in stream_map:
            issues.append(
                _issue("T5", "流名重复: %s" % name, "每个流名只能声明一次", stream=name)
            )
            continue
        schema = item.get("schema")
        if (
            not isinstance(schema, list)
            or not schema
            or not all(isinstance(kind, str) and kind for kind in schema)
        ):
            issues.append(
                _issue("T1", "流 %s 的 schema 必须是非空字符串列表" % name, FIX_STREAM, stream=name)
            )
        semantics = item.get("semantics")
        if semantics not in SEMANTICS:
            issues.append(
                _issue(
                    "T1",
                    "流 %s 的 semantics 必须是 %s 之一: %r" % (name, "/".join(SEMANTICS), semantics),
                    FIX_STREAM,
                    stream=name,
                )
            )
        order = item.get("order")
        if order not in ORDERS:
            issues.append(
                _issue(
                    "T1",
                    "流 %s 的 order 必须是 %s 之一: %r" % (name, "/".join(ORDERS), order),
                    FIX_STREAM,
                    stream=name,
                )
            )
        buffer = item.get("buffer")
        if buffer not in BUFFERS:
            issues.append(
                _issue(
                    "T1",
                    "流 %s 的 buffer 必须是 %s 之一: %r" % (name, "/".join(BUFFERS), buffer),
                    FIX_STREAM,
                    stream=name,
                )
            )
        capacity = item.get("capacity")
        if not _is_int(capacity) or capacity <= 0:
            issues.append(
                _issue("T1", "流 %s 的 capacity 必须是正整数: %r" % (name, capacity), FIX_STREAM, stream=name)
            )
        stream_map[name] = {
            "name": name,
            "schema": list(schema) if isinstance(schema, list) else [],
            "semantics": semantics,
            "order": order,
            "buffer": buffer,
            "capacity": capacity,
        }
    return stream_map


def _string_list(node, key, body_id, issues) -> list:
    """T2：subscribe/produce 必须是字符串列表（缺省视为空）。"""
    if key not in node:
        return []
    value = node.get(key)
    if not isinstance(value, list) or not all(isinstance(name, str) and name for name in value):
        issues.append(
            _issue("T2", "统一体 %s 的 %s 必须是字符串列表" % (body_id, key), FIX_BODY, body=body_id)
        )
        return []
    return list(value)


def _check_refs(names, stream_map, body_id, issues) -> None:
    """T2：订阅/产出必须引用已声明的流（内置恒定注册流视为已声明）。"""
    for name in names:
        if name in stream_map or name in BUILTIN_STREAMS:
            continue
        issues.append(
            _issue(
                "T2",
                "统一体 %s 引用了未声明的流 %s" % (body_id, name),
                "在 streams 中声明该流，或修正统一体的订阅/产出",
                body=body_id,
                stream=name,
            )
        )


def _check_materializer(node, params, subs, prods, stream_map, body_id, issues) -> None:
    """T3：物化体参数与输入/输出语义。"""
    in_stream = str(params.get("input_stream") or (subs[0] if subs else ""))
    out_stream = str(params.get("output_stream") or (prods[0] if prods else ""))
    out_kind = str(params.get("out_kind") or "")
    if not in_stream or not out_stream or not out_kind:
        issues.append(
            _issue(
                "T3",
                "物化统一体 %s 必须声明 input_stream/output_stream/out_kind" % body_id,
                "补齐 params.input_stream/params.output_stream/params.out_kind",
                body=body_id,
            )
        )
        return
    spec_in = stream_map.get(in_stream)
    if spec_in is not None and spec_in["semantics"] != "Delta":
        issues.append(
            _issue(
                "T3",
                "物化统一体 %s 的输入流 %s 必须是 Delta 语义（当前 %s）"
                % (body_id, in_stream, spec_in["semantics"]),
                "把输入流语义改为 Delta，或改用普通映射统一体",
                body=body_id,
                stream=in_stream,
            )
        )
    spec_out = stream_map.get(out_stream)
    if spec_out is not None and spec_out["semantics"] != "Snapshot":
        issues.append(
            _issue(
                "T3",
                "物化统一体 %s 的输出流 %s 必须是 Snapshot 语义（当前 %s）"
                % (body_id, out_stream, spec_out["semantics"]),
                "把输出流语义改为 Snapshot",
                body=body_id,
                stream=out_stream,
            )
        )


def _check_pool(params, body_id, issues) -> None:
    """T3：池参数合法（容量上限由 linter L9 负责）。"""
    capacity = params.get("capacity", 8)
    if not _is_int(capacity) or capacity <= 0:
        issues.append(
            _issue("T3", "池统一体 %s 的 capacity 必须是正整数: %r" % (body_id, capacity), FIX_POOL, body=body_id)
        )
    expire = params.get("expire_seconds", 6.0)
    if not _is_number(expire) or float(expire) <= 0:
        issues.append(
            _issue(
                "T3",
                "池统一体 %s 的 expire_seconds 必须为正数: %r" % (body_id, expire),
                FIX_POOL,
                body=body_id,
            )
        )
    segments = params.get("segments")
    if segments is not None and (not isinstance(segments, (list, tuple)) or not segments):
        issues.append(
            _issue("T3", "池统一体 %s 的 segments 必须是非空列表" % body_id, FIX_POOL, body=body_id)
        )
    phases = params.get("phases")
    if phases is not None and (not isinstance(phases, (list, tuple)) or len(phases) != 5):
        issues.append(
            _issue("T3", "池统一体 %s 的 phases 必须是五元组" % body_id, FIX_POOL, body=body_id)
        )


def _check_composite(node, params, body_id, stream_map, known_types, issues, seen_ids) -> None:
    """T3：复合体 children/dispatch/folded，并递归校验子体。"""
    children = node.get("children")
    if not isinstance(children, list) or not children:
        issues.append(
            _issue("T3", "复合统一体 %s 必须声明非空 children" % body_id, FIX_BODY, body=body_id)
        )
        return
    if "folded" in node and not isinstance(node.get("folded"), bool):
        issues.append(
            _issue("T3", "复合统一体 %s 的 folded 必须是布尔值" % body_id, FIX_BODY, body=body_id)
        )
    child_ids = set()
    for child in children:
        if isinstance(child, dict) and isinstance(child.get("id"), str):
            child_ids.add(child["id"])
    dispatch = node.get("dispatch")
    if dispatch is not None:
        if not isinstance(dispatch, list):
            issues.append(
                _issue("T3", "复合统一体 %s 的 dispatch 必须是列表" % body_id, FIX_BODY, body=body_id)
            )
        else:
            for rule in dispatch:
                if not isinstance(rule, dict) or not isinstance(rule.get("child"), str):
                    issues.append(
                        _issue(
                            "T3",
                            "复合统一体 %s 的 dispatch 规则必须含 child" % body_id,
                            "dispatch 规则写成 {child, kinds, subjects}",
                            body=body_id,
                        )
                    )
                elif rule["child"] not in child_ids:
                    issues.append(
                        _issue(
                            "T3",
                            "复合统一体 %s 的 dispatch 指向不存在的子体 %s" % (body_id, rule["child"]),
                            "修正 dispatch.child 或补上对应子体",
                            body=body_id,
                        )
                    )
    for child in children:
        _check_body(child, stream_map, known_types, issues, seen_ids, parent=body_id)


def _check_body(node, stream_map, known_types, issues, seen_ids, parent="") -> None:
    """T2/T3/T4：递归校验一个统一体节点。"""
    if not isinstance(node, dict):
        issues.append(_issue("T2", "统一体节点必须是 JSON 对象", FIX_BODY))
        return
    body_id = node.get("id")
    if not isinstance(body_id, str) or not body_id:
        issues.append(_issue("T2", "统一体必须声明非空字符串 id", FIX_BODY))
        return
    if body_id in seen_ids:
        issues.append(_issue("T2", "统一体 id 重复: %s" % body_id, "每个统一体 id 必须唯一", body=body_id))
        return
    seen_ids.add(body_id)
    body_type = node.get("type")
    if not isinstance(body_type, str) or body_type not in known_types:
        issues.append(
            _issue(
                "T2",
                "统一体 %s 的类型未知: %r" % (body_id, body_type),
                "type 必须是已注册类型: %s" % ", ".join(sorted(known_types)),
                body=body_id,
            )
        )
        return
    subs = _string_list(node, "subscribe", body_id, issues)
    prods = _string_list(node, "produce", body_id, issues)
    _check_refs(subs, stream_map, body_id, issues)
    _check_refs(prods, stream_map, body_id, issues)
    params = node.get("params")
    if params is None:
        params = {}
    elif not isinstance(params, dict):
        issues.append(_issue("T3", "统一体 %s 的 params 必须是 JSON 对象" % body_id, FIX_BODY, body=body_id))
        params = {}

    if body_type == "materializer":
        _check_materializer(node, params, subs, prods, stream_map, body_id, issues)
    elif body_type == "pool":
        _check_pool(params, body_id, issues)
    elif body_type == "signal_threshold":
        threshold = params.get("threshold", 2)
        if not _is_number(threshold):
            issues.append(
                _issue(
                    "T3",
                    "阈值信号体 %s 的 threshold 必须是数值: %r" % (body_id, threshold),
                    "把 params.threshold 写成数值",
                    body=body_id,
                )
            )
    elif body_type == "forwarder":
        if len(subs) != 1 or len(prods) != 1:
            issues.append(
                _issue(
                    "T3",
                    "纯转发体 %s 必须恰好声明 1 个订阅流与 1 个产出流" % body_id,
                    "subscribe/produce 各写一条流",
                    body=body_id,
                )
            )
    elif body_type == "composite":
        _check_composite(node, params, body_id, stream_map, known_types, issues, seen_ids)

    # T4：纯组织节点不得声明本层 state/定时/产出，fn 必须是转发
    container = node.get("container")
    container = container if isinstance(container, dict) else {}
    pure = (
        node.get("pure") is True
        or container.get("pure") is True
        or container.get("pure_organizer") is True
    )
    if pure:
        if body_type != "forwarder" and not node.get("forward_only"):
            issues.append(
                _issue(
                    "T4",
                    "纯组织节点 %s 的 fn 必须是转发（使用 forwarder 类型）" % body_id,
                    FIX_PURE,
                    body=body_id,
                )
            )
        if node.get("local_state") or node.get("state_schema"):
            issues.append(
                _issue("T4", "纯组织节点 %s 不得声明本层 state/local_state" % body_id, FIX_PURE, body=body_id)
            )
        if node.get("timers"):
            issues.append(
                _issue("T4", "纯组织节点 %s 不得注册定时" % body_id, FIX_PURE, body=body_id)
            )
        if container.get("local_state_schema"):
            issues.append(
                _issue(
                    "T4",
                    "纯组织节点 %s 不得声明 container.local_state_schema" % body_id,
                    FIX_PURE,
                    body=body_id,
                )
            )
        if container.get("produces"):
            issues.append(
                _issue("T4", "纯组织节点 %s 不得声明 container.produces" % body_id, FIX_PURE, body=body_id)
            )
        if params.get("out_kinds"):
            issues.append(
                _issue("T4", "纯组织节点 %s 的 out_kinds 必须为空" % body_id, FIX_PURE, body=body_id)
            )


def _collect_subscribers(nodes, out) -> None:
    """递归收集所有节点的订阅流名（含折叠态子体声明）。"""
    for node in nodes:
        if not isinstance(node, dict):
            continue
        for name in node.get("subscribe") or []:
            if isinstance(name, str):
                out.add(name)
        if isinstance(node.get("children"), list):
            _collect_subscribers(node["children"], out)


def _check_command_streams(stream_map, dsl, issues) -> None:
    """T5：Command 流至少被一个统一体订阅，否则 warning（宽松约束）。"""
    subscribers = set()
    _collect_subscribers(dsl.get("bodies") or [], subscribers)
    for name, spec in stream_map.items():
        if spec["semantics"] == "Command" and name not in subscribers:
            issues.append(
                _issue(
                    "T5",
                    "Command 流 %s 没有被任何统一体订阅" % name,
                    "为该 Command 流补一个写入口统一体，或改为非 Command 语义",
                    level="warning",
                    stream=name,
                )
            )


def validate_dsl_types(dsl, known_types=None) -> list:
    """返回全部类型问题（按 rule/body/stream/message 稳定排序）。"""
    if not isinstance(dsl, dict):
        return [_issue("T1", "图 DSL 必须是 JSON 对象", "传入 {version, streams, bodies} 结构")]
    issues = []
    stream_map = _check_streams(dsl.get("streams"), issues)
    known = _resolve_types(known_types)
    bodies = dsl.get("bodies")
    if not isinstance(bodies, list) or not bodies:
        issues.append(_issue("T2", "bodies 必须是非空列表", FIX_BODY))
    else:
        seen_ids = set()
        for node in bodies:
            _check_body(node, stream_map, known, issues, seen_ids)
    _check_command_streams(stream_map, dsl, issues)
    issues.sort(key=lambda item: (item["rule"], item["body"], item["stream"], item["message"]))
    return issues


def assert_types(dsl, known_types=None) -> list:
    """存在 error 时抛 ConfigError（合并消息，最多前 10 条）；返回完整问题清单。"""
    issues = validate_dsl_types(dsl, known_types=known_types)
    errors = [item for item in issues if item["level"] == "error"]
    if errors:
        head = [
            "[%s] %s（修复: %s）" % (item["rule"], item["message"], item["fix"])
            for item in errors[:10]
        ]
        raise ConfigError("配置类型校验失败 %d 项: %s" % (len(errors), "；".join(head)))
    return issues
