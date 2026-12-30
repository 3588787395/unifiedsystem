"""声明式 Program 协议校验（P1 核心契约）。

Program 是资源配置里的数据，不是可执行 Python：
- 只允许有限节点：事件处理（when）、固定原语语句、纯表达式 AST；
- 禁止 eval/exec、字符串代码、动态 import、任意 host callable；
- 参数由 paramSchema 校验；状态字段必须先由 stateSchema 声明；
- 发射目标必须落在统一体已声明 produce 端口上；call_child 只允许折叠子体。

错误码（稳定，供加载/编译/测试统一断言；不得用自然语言变化替代码）：
    PRG-001  Program 顶层结构非法
    PRG-002  params 不满足 paramSchema
    PRG-003  表达式节点/运算符非法
    PRG-004  状态路径未在 stateSchema 声明或槽非法
    PRG-005  语句/事件匹配/发射端口非法
    PRG-006  调用未折叠子体/子体未声明
"""
from __future__ import annotations

import copy
from typing import Any

from .six_slot import SLOTS

PROGRAM_VERSION = 1

TOP_LEVEL_KEYS = frozenset({"version", "paramSchema", "stateSchema", "machines", "handlers", "timers"})
PARAM_TYPES = frozenset({"int", "float", "number", "string", "str", "bool", "boolean", "list", "array", "dict", "map"})
SCALAR_TYPES = frozenset({"int", "float", "number", "string", "str", "bool", "boolean"})
STATE_TYPES = frozenset({"int", "float", "number", "string", "str", "bool", "boolean", "list", "array", "dict", "map"})
PARAM_SPEC_KEYS = frozenset({"type", "required", "default", "min", "max", "enum"})
STATE_FIELD_SPEC_KEYS = frozenset({"type", "default"})
MACHINE_KEYS = frozenset({"states", "initial", "edges"})
EDGE_KEYS = frozenset({"event", "from", "to"})


class ProgramValidationError(ValueError):
    """Program 校验失败；携带稳定错误码与定位。"""

    def __init__(self, code: str, message: str, where: str = "$") -> None:
        self.code = code
        self.where = where
        super().__init__(f"{code} @ {where}: {message}")


# ---------------------------------------------------------------- 类型/参数
def _is_type(value: Any, typ: str) -> bool:
    if typ == "int":
        return isinstance(value, int) and not isinstance(value, bool)
    if typ == "float":
        return isinstance(value, float)
    if typ == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if typ in ("string", "str"):
        return isinstance(value, str)
    if typ in ("bool", "boolean"):
        return isinstance(value, bool)
    if typ in ("list", "array"):
        return isinstance(value, list)
    if typ in ("dict", "map"):
        return isinstance(value, dict)
    return False


def _fail(code: str, where: str, message: str) -> None:
    raise ProgramValidationError(code, message, where)


def validate_param_schema(schema: Any, where: str = "paramSchema") -> dict[str, dict[str, Any]]:
    if schema is None:
        return {}
    if not isinstance(schema, dict):
        _fail("PRG-001", where, "paramSchema 必须是对象")
    out: dict[str, dict[str, Any]] = {}
    for name, raw in schema.items():
        w = f"{where}.{name}"
        if not isinstance(name, str) or not name:
            _fail("PRG-001", where, "参数名必须是非空字符串")
        if not isinstance(raw, dict):
            _fail("PRG-001", w, "参数定义必须是对象")
        extra = set(raw) - PARAM_SPEC_KEYS
        if extra:
            _fail("PRG-001", w, f"参数定义出现未知键: {sorted(extra)}")
        typ = raw.get("type")
        if typ not in PARAM_TYPES:
            _fail("PRG-001", w, f"参数 type 非法: {typ!r}")
        required = raw.get("required", False)
        if not isinstance(required, bool):
            _fail("PRG-001", w, "required 必须是 bool")
        spec = {"type": typ, "required": required}
        if "enum" in raw:
            enum = raw["enum"]
            if not isinstance(enum, list) or not enum:
                _fail("PRG-001", w, "enum 必须是非空数组")
            for i, v in enumerate(enum):
                if not _is_type(v, typ):
                    _fail("PRG-001", f"{w}.enum[{i}]", f"枚举值与 type={typ} 不匹配")
            spec["enum"] = copy.deepcopy(enum)
        for bound in ("min", "max"):
            if bound in raw:
                v = raw[bound]
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    _fail("PRG-001", f"{w}.{bound}", "min/max 必须是数字")
                spec[bound] = v
        if "min" in spec and "max" in spec and spec["min"] > spec["max"]:
            _fail("PRG-001", w, "min 不得大于 max")
        if "default" in raw:
            dv = raw["default"]
            if not _is_type(dv, typ):
                _fail("PRG-001", f"{w}.default", f"默认值与 type={typ} 不匹配")
            if "enum" in spec and dv not in spec["enum"]:
                _fail("PRG-001", f"{w}.default", "默认值不在 enum 内")
            if isinstance(dv, (int, float)) and not isinstance(dv, bool):
                if "min" in spec and dv < spec["min"]:
                    _fail("PRG-001", f"{w}.default", "默认值小于 min")
                if "max" in spec and dv > spec["max"]:
                    _fail("PRG-001", f"{w}.default", "默认值大于 max")
            spec["default"] = copy.deepcopy(dv)
        out[name] = spec
    return out


def validate_param_values(schema: dict[str, dict[str, Any]], params: dict[str, Any] | None,
                          where: str = "params") -> dict[str, Any]:
    if params is None:
        params = {}
    if not isinstance(params, dict):
        _fail("PRG-002", where, "params 必须是对象")
    extra = set(params) - set(schema)
    if extra:
        _fail("PRG-002", where, f"出现未声明参数: {sorted(extra)}")
    bound: dict[str, Any] = {}
    for name, spec in schema.items():
        w = f"{where}.{name}"
        if name in params:
            value = params[name]
            if not _is_type(value, spec["type"]):
                _fail("PRG-002", w, f"类型应为 {spec['type']}，实际 {type(value).__name__}")
        elif "default" in spec:
            value = copy.deepcopy(spec["default"])
        elif spec.get("required"):
            _fail("PRG-002", w, "必填参数缺失")
        else:
            continue
        if "enum" in spec and value not in spec["enum"]:
            _fail("PRG-002", w, f"取值 {value!r} 不在 enum 内")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            if "min" in spec and value < spec["min"]:
                _fail("PRG-002", w, f"取值 {value!r} 小于 min={spec['min']}")
            if "max" in spec and value > spec["max"]:
                _fail("PRG-002", w, f"取值 {value!r} 大于 max={spec['max']}")
        bound[name] = value
    return bound


# ---------------------------------------------------------------- 状态 schema / 机器
def validate_state_schema(schema: Any, where: str = "stateSchema") -> dict[str, dict[str, dict[str, Any]]]:
    if schema is None:
        return {}
    if not isinstance(schema, dict):
        _fail("PRG-004", where, "stateSchema 必须是对象")
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for slot, fields in schema.items():
        ws = f"{where}.{slot}"
        if slot not in SLOTS:
            _fail("PRG-004", ws, f"未知六槽: {slot!r}")
        if slot == "C":
            _fail("PRG-004", ws, "C 槽由 call_child 管理，不得在 stateSchema 中直接声明")
        if not isinstance(fields, dict):
            _fail("PRG-004", ws, "槽字段表必须是对象")
        out_fields: dict[str, dict[str, Any]] = {}
        for field, raw in fields.items():
            wf = f"{ws}.{field}"
            if not isinstance(field, str) or not field or field == "_machines":
                _fail("PRG-004", wf, "状态字段名非法")
            if not isinstance(raw, dict):
                _fail("PRG-004", wf, "字段定义必须是对象")
            extra = set(raw) - STATE_FIELD_SPEC_KEYS
            if extra:
                _fail("PRG-004", wf, f"字段定义出现未知键: {sorted(extra)}")
            typ = raw.get("type")
            if typ not in STATE_TYPES:
                _fail("PRG-004", wf, f"字段 type 非法: {typ!r}")
            spec: dict[str, Any] = {"type": typ}
            if "default" in raw:
                if not _is_type(raw["default"], typ):
                    _fail("PRG-004", f"{wf}.default", f"默认值与 type={typ} 不匹配")
                spec["default"] = copy.deepcopy(raw["default"])
            else:
                spec["default"] = _empty_value(typ)
            out_fields[field] = spec
        out[slot] = out_fields
    return out


def _empty_value(typ: str) -> Any:
    if typ == "int":
        return 0
    if typ in ("float", "number"):
        return 0.0
    if typ in ("string", "str"):
        return ""
    if typ in ("bool", "boolean"):
        return False
    if typ in ("list", "array"):
        return []
    return {}


def validate_machines(machines: Any) -> dict[str, dict[str, Any]]:
    if machines is None:
        return {}
    if not isinstance(machines, dict):
        _fail("PRG-001", "machines", "machines 必须是对象")
    out: dict[str, dict[str, Any]] = {}
    for name, raw in machines.items():
        w = f"machines.{name}"
        if not isinstance(name, str) or not name:
            _fail("PRG-001", "machines", "状态机名必须是非空字符串")
        if not isinstance(raw, dict):
            _fail("PRG-001", w, "状态机定义必须是对象")
        extra = set(raw) - MACHINE_KEYS
        if extra:
            _fail("PRG-001", w, f"状态机出现未知键: {sorted(extra)}")
        states = raw.get("states")
        if not isinstance(states, list) or not states or any(not isinstance(s, str) or not s for s in states):
            _fail("PRG-001", f"{w}.states", "states 必须是非空字符串数组")
        initial = raw.get("initial", states[0])
        if initial not in states:
            _fail("PRG-001", f"{w}.initial", "initial 必须在 states 内")
        edges = raw.get("edges")
        if not isinstance(edges, list) or not edges:
            _fail("PRG-001", f"{w}.edges", "edges 必须是非空数组")
        norm_edges: list[dict[str, str]] = []
        for i, edge in enumerate(edges):
            we = f"{w}.edges[{i}]"
            if not isinstance(edge, dict):
                _fail("PRG-001", we, "edge 必须是对象")
            e = set(edge) - EDGE_KEYS
            if e:
                _fail("PRG-001", we, f"edge 出现未知键: {sorted(e)}")
            ev = edge.get("event")
            frm = edge.get("from")
            to = edge.get("to")
            if not isinstance(ev, str) or not ev:
                _fail("PRG-001", f"{we}.event", "event 必须是非空字符串")
            if frm != "*" and frm not in states:
                _fail("PRG-001", f"{we}.from", "from 必须是状态或 *")
            if to not in states:
                _fail("PRG-001", f"{we}.to", "to 必须在 states 内")
            norm_edges.append({"event": ev, "from": frm, "to": to})
        out[name] = {"states": list(states), "initial": initial, "edges": norm_edges}
    return out


# ---------------------------------------------------------------- 表达式
EXPR_OPS = frozenset({
    "add", "sub", "mul", "div", "mod", "eq", "ne", "lt", "le", "gt", "ge",
    "and", "or", "not", "len", "get", "contains", "sum", "min", "max", "round",
    "to_int", "to_float", "to_str", "concat",
})
EXPR_NODE_KEYS = frozenset({"op", "args", "param", "state", "event", "lit", "list", "dict", "var", "default"})
EVENT_ROOTS = frozenset({"payload", "kind", "id", "category", "subject", "seq", "ts", "meta"})


def _validate_expr(expr: Any, state_schema: dict[str, dict[str, dict[str, Any]]],
                   param_names: set[str], vars_in_scope: set[str], where: str) -> None:
    if isinstance(expr, (str, int, float, bool)) or expr is None:
        return
    if isinstance(expr, list):
        _fail("PRG-003", where, "数组字面量必须写成 {\"list\": [...]}，避免与节点混淆")
    if not isinstance(expr, dict):
        _fail("PRG-003", where, f"表达式不能是 {type(expr).__name__}")
    keys = set(expr)
    if keys == {"lit"}:
        return
    if keys == {"param"}:
        name = expr["param"]
        if name not in param_names:
            _fail("PRG-003", where, f"引用未声明参数: {name!r}")
        return
    if keys == {"var"}:
        name = expr["var"]
        if name not in vars_in_scope:
            _fail("PRG-003", where, f"引用作用域外变量: {name!r}")
        return
    if keys == {"list"}:
        if not isinstance(expr["list"], list):
            _fail("PRG-003", where, "list 节点必须是数组")
        for i, item in enumerate(expr["list"]):
            _validate_expr(item, state_schema, param_names, vars_in_scope, f"{where}.list[{i}]")
        return
    if keys == {"dict"}:
        if not isinstance(expr["dict"], dict):
            _fail("PRG-003", where, "dict 节点必须是对象")
        for k, v in expr["dict"].items():
            if not isinstance(k, str):
                _fail("PRG-003", where, "dict 键必须是字符串")
            _validate_expr(v, state_schema, param_names, vars_in_scope, f"{where}.dict.{k}")
        return
    if "state" in expr:
        extra = keys - {"state", "default"}
        if extra:
            _fail("PRG-003", where, f"state 引用出现未知键: {sorted(extra)}")
        if "default" in expr:
            _validate_expr(expr["default"], state_schema, param_names, vars_in_scope, f"{where}.default")
        _validate_state_path(expr["state"], state_schema, where)
        return
    if "event" in expr:
        extra = keys - {"event", "default"}
        if extra:
            _fail("PRG-003", where, f"event 引用出现未知键: {sorted(extra)}")
        if "default" in expr:
            _validate_expr(expr["default"], state_schema, param_names, vars_in_scope, f"{where}.default")
        path = expr["event"]
        if not isinstance(path, str) or not path:
            _fail("PRG-003", where, "event 路径必须是非空字符串")
        root = path.split(".", 1)[0]
        if root not in EVENT_ROOTS:
            _fail("PRG-003", where, f"event 引用根非法: {root!r}")
        return
    if "op" in expr:
        extra = keys - {"op", "args"}
        if extra:
            _fail("PRG-003", where, f"op 节点出现未知键: {sorted(extra)}")
        op = expr["op"]
        if op not in EXPR_OPS:
            _fail("PRG-003", where, f"未知表达式运算符: {op!r}")
        args = expr.get("args")
        if not isinstance(args, list):
            _fail("PRG-003", where, "op.args 必须是数组")
        arity = {
            "not": (1, 1), "len": (1, 1), "sum": (1, 1), "min": (1, None), "max": (1, None),
            "round": (1, 2), "to_int": (1, 1), "to_float": (1, 1), "to_str": (1, 1),
            "get": (2, 3), "contains": (2, 2), "concat": (1, None),
        }.get(op, (2, 2))
        if len(args) < arity[0] or (arity[1] is not None and len(args) > arity[1]):
            _fail("PRG-003", where, f"运算符 {op} 参数数量非法: {len(args)}")
        for i, arg in enumerate(args):
            _validate_expr(arg, state_schema, param_names, vars_in_scope, f"{where}.args[{i}]")
        return
    _fail("PRG-003", where, f"未知表达式节点: {sorted(keys)}")


def _validate_state_path(path: Any, state_schema: dict[str, dict[str, dict[str, Any]]], where: str) -> tuple[str, str]:
    if not isinstance(path, str) or not path:
        _fail("PRG-004", where, "state 路径必须是非空字符串")
    parts = path.split(".")
    if len(parts) != 2:
        _fail("PRG-004", where, f"state 路径必须为 <slot>.<field>: {path!r}")
    slot, field = parts[0], parts[1]
    if slot not in SLOTS:
        _fail("PRG-004", where, f"未知六槽: {slot!r}")
    if slot == "C":
        _fail("PRG-004", where, "C 槽子体状态只能经 call_child 访问")
    if field not in state_schema.get(slot, {}):
        _fail("PRG-004", where, f"状态字段未在 stateSchema 声明: {path!r}")
    return slot, field


# ---------------------------------------------------------------- 语句
WRITE_OPS = frozenset({"set", "inc", "append", "remove", "transition", "emit", "call_child", "stat_inc", "stat_gauge", "for_each"})
STATEMENT_OPS = WRITE_OPS | {"guard", "if"}


def _validate_statements(stmts: Any, state_schema, param_names: set[str], vars_in_scope: set[str],
                         machines: dict[str, Any], declared_outputs: set[str] | None,
                         folded_children: set[str] | None, where: str) -> None:
    if not isinstance(stmts, list) or not stmts:
        _fail("PRG-005", where, "do 必须是非空语句数组")
    for i, stmt in enumerate(stmts):
        ws = f"{where}[{i}]"
        if not isinstance(stmt, dict):
            _fail("PRG-005", ws, "语句必须是对象")
        op = stmt.get("op")
        if op not in STATEMENT_OPS:
            _fail("PRG-005", ws, f"未知语句 op: {op!r}")
        if op == "guard":
            if set(stmt) != {"op", "expr"}:
                _fail("PRG-005", ws, "guard 语句只接受 expr")
            _validate_expr(stmt["expr"], state_schema, param_names, vars_in_scope, f"{ws}.expr")
        elif op == "if":
            if set(stmt) - {"op", "cond", "then", "else"} or "cond" not in stmt or "then" not in stmt:
                _fail("PRG-005", ws, "if 语句需要 cond、then，可选 else")
            _validate_expr(stmt["cond"], state_schema, param_names, vars_in_scope, f"{ws}.cond")
            _validate_statements(stmt["then"], state_schema, param_names, vars_in_scope, machines,
                                 declared_outputs, folded_children, f"{ws}.then")
            if "else" in stmt:
                _validate_statements(stmt["else"], state_schema, param_names, vars_in_scope, machines,
                                     declared_outputs, folded_children, f"{ws}.else")
        elif op in ("set", "inc"):
            if set(stmt) - {"op", "path", "expr"} or "path" not in stmt:
                _fail("PRG-005", ws, f"{op} 语句需要 path 与 expr")
            _validate_state_path(stmt["path"], state_schema, ws)
            if "expr" in stmt:
                _validate_expr(stmt["expr"], state_schema, param_names, vars_in_scope, f"{ws}.expr")
            elif op == "inc":
                pass
            else:
                _fail("PRG-005", ws, "set 语句需要 expr")
        elif op == "append":
            if set(stmt) - {"op", "path", "expr", "max"} or "path" not in stmt or "expr" not in stmt:
                _fail("PRG-005", ws, "append 语句需要 path、expr，可选 max")
            _validate_state_path(stmt["path"], state_schema, ws)
            _validate_expr(stmt["expr"], state_schema, param_names, vars_in_scope, f"{ws}.expr")
            if "max" in stmt:
                if isinstance(stmt["max"], bool) or not isinstance(stmt["max"], int) or stmt["max"] <= 0:
                    _fail("PRG-005", ws, "append.max 必须是正整数")
        elif op == "remove":
            if set(stmt) != {"op", "path"} or "path" not in stmt:
                _fail("PRG-005", ws, "remove 语句需要 path")
            _validate_state_path(stmt["path"], state_schema, ws)
        elif op == "transition":
            if set(stmt) - {"op", "machine", "event", "on"} or "machine" not in stmt:
                _fail("PRG-005", ws, "transition 语句需要 machine 与 event")
            if stmt["machine"] not in machines:
                _fail("PRG-005", ws, f"未知状态机: {stmt['machine']!r}")
            trigger = stmt.get("event", stmt.get("on"))
            if not isinstance(trigger, str) or not trigger:
                _fail("PRG-005", ws, "transition.event 必须是非空字符串")
        elif op == "emit":
            if set(stmt) - {"op", "stream", "kind", "payload"} or "stream" not in stmt or "kind" not in stmt:
                _fail("PRG-005", ws, "emit 语句需要 stream、kind、payload")
            if not isinstance(stmt["stream"], str) or not stmt["stream"]:
                _fail("PRG-005", ws, "emit.stream 必须是非空字符串")
            if declared_outputs is not None and stmt["stream"] not in declared_outputs:
                _fail("PRG-005", ws, f"emit 到未声明输出端口: {stmt['stream']!r}")
            if not isinstance(stmt["kind"], str) or not stmt["kind"]:
                _fail("PRG-005", ws, "emit.kind 必须是非空字符串")
            _validate_expr(stmt.get("payload", {"dict": {}}), state_schema, param_names, vars_in_scope, f"{ws}.payload")
        elif op == "call_child":
            if set(stmt) - {"op", "child", "event"} or "child" not in stmt or "event" not in stmt:
                _fail("PRG-005", ws, "call_child 语句需要 child、event")
            child = stmt["child"]
            if not isinstance(child, str) or not child:
                _fail("PRG-005", ws, "call_child.child 必须是非空字符串")
            if folded_children is not None and child not in folded_children:
                _fail("PRG-006", ws, f"call_child 只允许折叠子体: {child!r}")
            _validate_expr(stmt["event"], state_schema, param_names, vars_in_scope, f"{ws}.event")
        elif op == "stat_inc":
            if set(stmt) - {"op", "name", "delta"} or "name" not in stmt:
                _fail("PRG-005", ws, "stat_inc 需要 name")
            if not isinstance(stmt["name"], str) or not stmt["name"]:
                _fail("PRG-005", ws, "stat_inc.name 必须是非空字符串")
            if "delta" in stmt:
                _validate_expr(stmt["delta"], state_schema, param_names, vars_in_scope, f"{ws}.delta")
        elif op == "stat_gauge":
            if set(stmt) != {"op", "name", "value"} or "name" not in stmt:
                _fail("PRG-005", ws, "stat_gauge 需要 name、value")
            if not isinstance(stmt["name"], str) or not stmt["name"]:
                _fail("PRG-005", ws, "stat_gauge.name 必须是非空字符串")
            _validate_expr(stmt["value"], state_schema, param_names, vars_in_scope, f"{ws}.value")
        elif op == "for_each":
            if set(stmt) - {"op", "list", "item", "index", "do", "max_iterations"} or "list" not in stmt or "do" not in stmt:
                _fail("PRG-005", ws, "for_each 需要 list、do，可选 item/index/max_iterations")
            item = stmt.get("item", "item")
            index = stmt.get("index", "index")
            if not isinstance(item, str) or not item or not isinstance(index, str) or not index or item == index:
                _fail("PRG-005", ws, "for_each item/index 必须是非空且不同的字符串")
            if item in vars_in_scope or index in vars_in_scope:
                _fail("PRG-005", ws, "for_each 变量名不得遮蔽外层作用域")
            mi = stmt.get("max_iterations", 64)
            if isinstance(mi, bool) or not isinstance(mi, int) or mi <= 0 or mi > 1024:
                _fail("PRG-005", ws, "for_each.max_iterations 必须是 1..1024 整数")
            _validate_expr(stmt["list"], state_schema, param_names, vars_in_scope, f"{ws}.list")
            _validate_statements(stmt["do"], state_schema, param_names, vars_in_scope | {item, index},
                                 machines, declared_outputs, folded_children, f"{ws}.do")


# ---------------------------------------------------------------- 顶层入口
def validate_program(program: Any, *, declared_outputs: list[str] | tuple[str, ...] | None = None,
                     folded_children: list[str] | tuple[str, ...] | None = None) -> dict[str, Any]:
    """校验 Program 结构并返回独立副本；不绑定参数值（绑定在 compile_program）。"""
    if not isinstance(program, dict):
        _fail("PRG-001", "$", "Program 必须是对象")
    extra = set(program) - TOP_LEVEL_KEYS
    if extra:
        _fail("PRG-001", "$", f"Program 顶层出现未知键: {sorted(extra)}")
    if program.get("version", PROGRAM_VERSION) != PROGRAM_VERSION:
        _fail("PRG-001", "version", f"只支持 version={PROGRAM_VERSION}")
    if "handlers" not in program or not isinstance(program["handlers"], list):
        _fail("PRG-001", "handlers", "handlers 必须是数组")
    if "timers" in program and not isinstance(program["timers"], list):
        _fail("PRG-001", "timers", "timers 必须是数组")

    param_schema = validate_param_schema(program.get("paramSchema"))
    state_schema = validate_state_schema(program.get("stateSchema"))
    machines = validate_machines(program.get("machines"))
    param_names = set(param_schema)
    outputs = set(declared_outputs) if declared_outputs is not None else None
    folded = set(folded_children) if folded_children is not None else None

    for i, handler in enumerate(program["handlers"]):
        wh = f"handlers[{i}]"
        if not isinstance(handler, dict):
            _fail("PRG-005", wh, "handler 必须是对象")
        if set(handler) - {"when", "do"} or "when" not in handler or "do" not in handler:
            _fail("PRG-005", wh, "handler 只接受 when、do")
        when = handler["when"]
        if not isinstance(when, dict) or set(when) - {"stream", "kind"} or not when:
            _fail("PRG-005", f"{wh}.when", "when 只接受 stream/kind，且不得为空")
        for k, v in when.items():
            if not isinstance(v, str) or not v:
                _fail("PRG-005", f"{wh}.when.{k}", "stream/kind 必须是非空字符串")
        _validate_statements(handler["do"], state_schema, param_names, set(), machines, outputs, folded, f"{wh}.do")
    for i, timer in enumerate(program.get("timers") or []):
        wt = f"timers[{i}]"
        if not isinstance(timer, dict) or set(timer) - {"kind", "do"} or "kind" not in timer or "do" not in timer:
            _fail("PRG-005", wt, "timer 只接受 kind、do")
        if not isinstance(timer["kind"], str) or not timer["kind"]:
            _fail("PRG-005", f"{wt}.kind", "timer kind 必须是非空字符串")
        _validate_statements(timer["do"], state_schema, param_names, set(), machines, outputs, folded, f"{wt}.do")

    return {
        "version": PROGRAM_VERSION,
        "paramSchema": param_schema,
        "stateSchema": state_schema,
        "machines": machines,
        "handlers": copy.deepcopy(program["handlers"]),
        "timers": copy.deepcopy(program.get("timers") or []),
    }
