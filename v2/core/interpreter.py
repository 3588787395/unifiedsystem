"""声明式 Program 解释器（唯一执行通道，P1）。

契约：
    fn(state, events) -> (state, events)

- 输入/输出 state 为六槽 `SixSlotState`；所有写操作经六槽固定原语 + owner token；
- 表达式是类型化 AST，不求值字符串、不 import、不调用任意 host callable；
- emit 必须落在调用方声明的输出端口；
- call_child 只允许折叠子体，子体状态存在父体 C 槽并按 child_id 隔离 owner；
- guard 失败：回滚当前 handler，产出 `ProblemEvent(DYN-GUARD-01)`；
- 状态机非法转移：回滚当前 handler，state 不变，产出 `StateRejectEvent(DYN-STATE-01)`；
- 嵌套循环通过 for_each 有界执行（max_iterations 上限 1024）。
"""
from __future__ import annotations

import copy
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .program_schema import ProgramValidationError, validate_param_values, validate_program
from .six_slot import (
    SLOT_NAMES,
    BodyStateToken,
    PrimitiveViolation,
    SixSlotState,
    emit as primitive_emit,
    put,
    remove,
    stat_gauge,
    stat_inc,
)

PROBLEM_STREAM = "engine.problems"

# 可选的运行时剖面采集：仅在调用方设置 ContextVar 时累加，不改变执行语义/结果。
EXEC_METRICS: ContextVar[dict[str, int] | None] = ContextVar("v2_exec_metrics", default=None)


def _metric(key: str) -> None:
    m = EXEC_METRICS.get()
    if m is not None:
        m[key] = m.get(key, 0) + 1

# 文档定位（稳定；错误事件用于测试/界面定位）
DOC_FN = "docs/deepseek_txt_20261212_379502.txt"
DOC_SLOT = "docs/deepseek_text_20261109_27e47a.txt"


class ProgramExecutionError(RuntimeError):
    code = "DYN-PROGRAM-01"


class GuardRejected(Exception):
    pass


class StateTransitionRejected(Exception):
    def __init__(self, machine: str, current: Any, event: str) -> None:
        self.machine = machine
        self.current = current
        self.event = event
        super().__init__(f"非法状态迁移 {machine}: {current!r} --{event}--> ?")


@dataclass(frozen=True)
class CompiledProgram:
    body_id: str
    program: dict[str, Any]
    params: dict[str, Any]
    declared_outputs: tuple[str, ...]
    folded_children: tuple[str, ...]

    @property
    def state_schema(self) -> dict[str, dict[str, dict[str, Any]]]:
        return self.program["stateSchema"]

    @property
    def machines(self) -> dict[str, dict[str, Any]]:
        return self.program["machines"]

    @property
    def handlers(self) -> list[dict[str, Any]]:
        return self.program["handlers"]

    @property
    def timers(self) -> list[dict[str, Any]]:
        return self.program["timers"]


def compile_program(
    program: dict[str, Any],
    *,
    params: dict[str, Any] | None = None,
    body_id: str = "<program>",
    declared_outputs: Iterable[str] = (),
    folded_children: Iterable[str] = (),
) -> CompiledProgram:
    """校验并绑定参数/端口，返回不可变 CompiledProgram（不改调用方 dict）。"""
    if not isinstance(body_id, str) or not body_id:
        raise ProgramValidationError("PRG-001", "body_id 必须是非空字符串", "body_id")
    outputs = tuple(str(x) for x in declared_outputs)
    folded = tuple(str(x) for x in folded_children)
    normalized = validate_program(program, declared_outputs=outputs, folded_children=folded)
    bound = validate_param_values(normalized["paramSchema"], params)
    return CompiledProgram(body_id=body_id, program=normalized, params=bound,
                           declared_outputs=outputs, folded_children=folded)


# ---------------------------------------------------------------- state helpers
def _new_state(program: CompiledProgram, initial: Any) -> SixSlotState:
    if isinstance(initial, SixSlotState):
        state = initial.copy()
        if state.owner_of() is None:
            state.bind_owner(program.body_id)
        elif state.owner_of() != program.body_id:
            raise PrimitiveViolation(f"state owner 不匹配: {state.owner_of()} != {program.body_id}")
    elif initial is None:
        state = SixSlotState(owner=program.body_id)
    elif isinstance(initial, dict):
        state = SixSlotState(initial, owner=program.body_id)
    else:
        raise ProgramExecutionError(f"state 必须是 SixSlotState/dict/None，得到 {type(initial).__name__}")
    actor = BodyStateToken(program.body_id)
    for slot, fields in program.state_schema.items():
        cell = state.raw_slot(slot)
        for field, spec in fields.items():
            if field not in cell:
                put(state, slot, field, copy.deepcopy(spec["default"]), actor=actor)
    # 状态机当前状态属于解释器运行时结构，由 transition 原语独占修改
    machines_initial = {name: spec["initial"] for name, spec in program.machines.items()}
    existing = state.raw_slot("L").get("_machines")
    if not isinstance(existing, dict):
        if machines_initial:
            put(state, "L", "_machines", machines_initial, actor=actor)
    else:
        for name, init in machines_initial.items():
            existing.setdefault(name, init)
    return state


def _raw_get(state: SixSlotState, slot: str, field: str) -> Any:
    return state.raw_slot(slot).get(field)


def _event_path(event: dict[str, Any], path: str, default: Any = ..., has_default: bool = False) -> Any:
    cur: Any = event
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                if has_default:
                    return default
                raise ProgramExecutionError(f"DYN-EXPR-01: event 路径不存在: {path}")
        else:
            if has_default:
                return default
            raise ProgramExecutionError(f"DYN-EXPR-01: event 路径不存在: {path}")
    return cur


def _state_value(state: SixSlotState, path: str, default: Any = ..., has_default: bool = False) -> Any:
    parts = path.split(".")
    slot, field = parts[0], parts[1]
    if slot not in SLOT_NAMES or len(parts) != 2:
        raise ProgramExecutionError(f"DYN-STATE-READ: 非法状态路径 {path!r}")
    cell = state.raw_slot(slot)
    if field in cell:
        return cell[field]
    if has_default:
        return default
    raise ProgramExecutionError(f"DYN-STATE-READ: 状态字段不存在: {path}")


def _num(value: Any, op: str) -> float | int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProgramExecutionError(f"DYN-EXPR-02: {op} 需要数字，得到 {type(value).__name__}")
    return value


def _eval(expr: Any, state: SixSlotState, event: dict[str, Any], params: dict[str, Any],
          env: dict[str, Any]) -> Any:
    if expr is None or isinstance(expr, (str, int, float, bool)):
        return expr
    if not isinstance(expr, dict):
        raise ProgramExecutionError(f"DYN-EXPR-03: 非法表达式值 {type(expr).__name__}")
    if set(expr) == {"lit"}:
        return copy.deepcopy(expr["lit"])
    if set(expr) == {"param"}:
        return copy.deepcopy(params[expr["param"]])
    if set(expr) == {"var"}:
        return copy.deepcopy(env[expr["var"]])
    if set(expr) == {"list"}:
        return [_eval(v, state, event, params, env) for v in expr["list"]]
    if set(expr) == {"dict"}:
        return {k: _eval(v, state, event, params, env) for k, v in expr["dict"].items()}
    if "state" in expr:
        if "default" in expr:
            default = _eval(expr["default"], state, event, params, env)
            return _state_value(state, expr["state"], default=default, has_default=True)
        return _state_value(state, expr["state"])
    if "event" in expr:
        if "default" in expr:
            default = _eval(expr["default"], state, event, params, env)
            return _event_path(event, expr["event"], default=default, has_default=True)
        return _event_path(event, expr["event"])
    op = expr["op"]
    args = expr.get("args", [])
    if op == "and":
        return all(bool(_eval(a, state, event, params, env)) for a in args)
    if op == "or":
        return any(bool(_eval(a, state, event, params, env)) for a in args)
    vals = [_eval(a, state, event, params, env) for a in args]
    if op == "not":
        return not bool(vals[0])
    if op in ("add", "sub", "mul", "div", "mod"):
        a, b = _num(vals[0], op), _num(vals[1], op)
        if op == "add":
            return a + b
        if op == "sub":
            return a - b
        if op == "mul":
            return a * b
        if b == 0:
            raise ProgramExecutionError("DYN-EXPR-04: 除以零")
        if op == "div":
            return a / b
        return a % b
    if op in ("eq", "ne", "lt", "le", "gt", "ge"):
        a, b = vals[0], vals[1]
        if op == "eq":
            return a == b
        if op == "ne":
            return a != b
        if isinstance(a, bool) or isinstance(b, bool):
            raise ProgramExecutionError(f"DYN-EXPR-05: {op} 不支持 bool 比较")
        try:
            if op == "lt":
                return a < b
            if op == "le":
                return a <= b
            if op == "gt":
                return a > b
            return a >= b
        except TypeError as exc:
            raise ProgramExecutionError(f"DYN-EXPR-05: 无法比较 {type(a).__name__} 与 {type(b).__name__}") from exc
    if op == "len":
        value = vals[0]
        if not isinstance(value, (list, dict, str)):
            raise ProgramExecutionError("DYN-EXPR-06: len 需要数组/对象/字符串")
        return len(value)
    if op == "get":
        obj, key = vals[0], vals[1]
        default = vals[2] if len(vals) == 3 else None
        has_default = len(vals) == 3
        if isinstance(obj, dict):
            if key in obj:
                return obj[key]
            if has_default:
                return default
            raise ProgramExecutionError(f"DYN-EXPR-07: 键不存在: {key!r}")
        if isinstance(obj, list):
            if isinstance(key, int) and not isinstance(key, bool) and -len(obj) <= key < len(obj):
                return obj[key]
            if has_default:
                return default
            raise ProgramExecutionError(f"DYN-EXPR-07: 列表下标不存在: {key!r}")
        raise ProgramExecutionError("DYN-EXPR-07: get 需要对象或列表")
    if op == "contains":
        container, needle = vals[0], vals[1]
        if isinstance(container, (list, dict, str)):
            return needle in container
        raise ProgramExecutionError("DYN-EXPR-08: contains 需要数组/对象/字符串")
    if op == "sum":
        value = vals[0]
        if not isinstance(value, list):
            raise ProgramExecutionError("DYN-EXPR-09: sum 需要数组")
        total: int | float = 0
        for item in value:
            total += _num(item, "sum")
        return total
    if op in ("min", "max"):
        values = vals[0] if len(vals) == 1 and isinstance(vals[0], list) else vals
        if not values:
            raise ProgramExecutionError(f"DYN-EXPR-09: {op} 空数组")
        return min(values) if op == "min" else max(values)
    if op == "round":
        value = _num(vals[0], "round")
        digits = int(_num(vals[1], "round")) if len(vals) == 2 else 0
        return round(value, digits)
    if op == "to_int":
        if isinstance(vals[0], bool):
            raise ProgramExecutionError("DYN-EXPR-10: to_int 不接受 bool")
        return int(vals[0])
    if op == "to_float":
        if isinstance(vals[0], bool):
            raise ProgramExecutionError("DYN-EXPR-10: to_float 不接受 bool")
        return float(vals[0])
    if op == "to_str":
        return str(vals[0])
    if op == "concat":
        items = vals
        if all(isinstance(v, str) for v in items):
            return "".join(items)
        if all(isinstance(v, list) for v in items):
            out: list[Any] = []
            for v in items:
                out.extend(v)
            return out
        raise ProgramExecutionError("DYN-EXPR-11: concat 需要全字符串或全数组")
    raise ProgramExecutionError(f"DYN-EXPR-12: 未实现运算符 {op}")


# ---------------------------------------------------------------- statements
def _exec_statements(
    stmts: list[dict[str, Any]],
    state: SixSlotState,
    event: dict[str, Any],
    program: CompiledProgram,
    actor: BodyStateToken,
    children: dict[str, Any] | None,
    env: dict[str, Any],
    outputs: list[dict[str, Any]],
) -> None:
    for stmt in stmts:
        _metric("statements")
        op = stmt["op"]
        if op == "guard":
            if not bool(_eval(stmt["expr"], state, event, program.params, env)):
                raise GuardRejected()
            continue
        if op == "if":
            if bool(_eval(stmt["cond"], state, event, program.params, env)):
                _exec_statements(stmt["then"], state, event, program, actor, children, env, outputs)
            elif "else" in stmt:
                _exec_statements(stmt["else"], state, event, program, actor, children, env, outputs)
            continue
        if op == "set":
            path = stmt["path"]
            slot, field = path.split(".")
            value = _eval(stmt["expr"], state, event, program.params, env)
            put(state, slot, field, value, actor=actor)
            continue
        if op == "inc":
            path = stmt["path"]
            slot, field = path.split(".")
            delta = _eval(stmt["expr"], state, event, program.params, env) if "expr" in stmt else 1
            if isinstance(delta, bool) or not isinstance(delta, (int, float)):
                raise ProgramExecutionError(f"DYN-PRIM-01: inc 增量必须是数字: {delta!r}")
            cur = _raw_get(state, slot, field)
            if isinstance(cur, bool) or not isinstance(cur, (int, float)):
                raise ProgramExecutionError(f"DYN-PRIM-01: inc 目标必须是数字: {path}={cur!r}")
            put(state, slot, field, cur + delta, actor=actor)
            continue
        if op == "append":
            path = stmt["path"]
            slot, field = path.split(".")
            value = _eval(stmt["expr"], state, event, program.params, env)
            cur = _raw_get(state, slot, field)
            if not isinstance(cur, list):
                raise ProgramExecutionError(f"DYN-PRIM-02: append 目标必须是数组: {path}")
            new_value = cur + [value]
            if "max" in stmt and len(new_value) > stmt["max"]:
                new_value = new_value[-stmt["max"]:]
            put(state, slot, field, new_value, actor=actor)
            continue
        if op == "remove":
            slot, field = stmt["path"].split(".")
            remove(state, slot, field, actor=actor)
            continue
        if op == "transition":
            machine = stmt["machine"]
            event_name = stmt.get("event", stmt.get("on"))
            machines_state = state.raw_slot("L").get("_machines") or {}
            cur = machines_state.get(machine)
            edges = program.machines[machine]["edges"]
            target = None
            for edge in edges:
                if edge["event"] == event_name and edge["from"] in (cur, "*"):
                    target = edge["to"]
                    break
            if target is None:
                raise StateTransitionRejected(machine, cur, event_name)
            updated = dict(machines_state)
            updated[machine] = target
            put(state, "L", "_machines", updated, actor=actor)
            continue
        if op == "emit":
            payload = _eval(stmt.get("payload", {"dict": {}}), state, event, program.params, env)
            if not isinstance(payload, dict):
                raise ProgramExecutionError("DYN-PRIM-03: emit payload 必须是对象")
            outputs.append(primitive_emit(program.declared_outputs, stmt["stream"], stmt["kind"],
                                          payload, subject=program.body_id))
            continue
        if op == "stat_inc":
            delta = _eval(stmt.get("delta", 1), state, event, program.params, env)
            if isinstance(delta, bool) or not isinstance(delta, int):
                raise ProgramExecutionError("DYN-PRIM-04: stat_inc delta 必须是 int")
            stat_inc(state, stmt["name"], delta, actor=actor)
            continue
        if op == "stat_gauge":
            value = _eval(stmt["value"], state, event, program.params, env)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ProgramExecutionError("DYN-PRIM-04: stat_gauge 值必须是数字")
            stat_gauge(state, stmt["name"], value, actor=actor)
            continue
        if op == "for_each":
            items = _eval(stmt["list"], state, event, program.params, env)
            if not isinstance(items, list):
                raise ProgramExecutionError("DYN-PRIM-05: for_each.list 必须求值为数组")
            limit = stmt.get("max_iterations", 64)
            if len(items) > limit:
                raise ProgramExecutionError(f"DYN-PRIM-05: for_each 长度 {len(items)} 超过上限 {limit}")
            item_name = stmt.get("item", "item")
            index_name = stmt.get("index", "index")
            for i, item in enumerate(items):
                _metric("loop_iterations")
                sub_env = dict(env)
                sub_env[item_name] = item
                sub_env[index_name] = i
                _exec_statements(stmt["do"], state, event, program, actor, children, sub_env, outputs)
            continue
        if op == "call_child":
            child_id = stmt["child"]
            child_event = _eval(stmt["event"], state, event, program.params, env)
            if not isinstance(child_event, dict):
                raise ProgramExecutionError("DYN-PRIM-06: call_child.event 必须求值为对象")
            if child_id not in program.folded_children:
                raise ProgramExecutionError(f"DYN-PRIM-06: 子体未折叠: {child_id}")
            state.require_owner(actor)
            child_raw = state.raw_slot("C").get(child_id)
            child_impl = (children or {}).get(child_id)
            if child_impl is None:
                raise ProgramExecutionError(f"DYN-PRIM-06: 缺少折叠子体实现: {child_id}")
            if isinstance(child_impl, CompiledProgram):
                child_state_in = SixSlotState(child_raw, owner=child_id) if child_raw is not None else None
                child_state, child_outs = execute(child_impl, child_state_in, [child_event], children=(children or {}))
                put(state, "C", child_id, child_state.raw_slots(), actor=actor)
            elif callable(child_impl):
                child_state_in = SixSlotState(child_raw, owner=child_id) if child_raw is not None else SixSlotState(owner=child_id)
                res = child_impl(child_state_in, [child_event])
                if not isinstance(res, tuple) or len(res) != 2:
                    raise ProgramExecutionError("DYN-PRIM-06: 子体 fn 必须返回 (state, events)")
                child_state, child_outs = res
                raw = child_state.raw_slots() if isinstance(child_state, SixSlotState) else dict(child_state)
                put(state, "C", child_id, raw, actor=actor)
            else:
                raise ProgramExecutionError("DYN-PRIM-06: 子体实现不可调用")
            if not isinstance(child_outs, list):
                raise ProgramExecutionError("DYN-PRIM-06: 子体输出必须是事件数组")
            outputs.extend(child_outs)
            continue
        raise ProgramExecutionError(f"DYN-PRIM-07: 未实现语句 {op}")


# ---------------------------------------------------------------- 事件匹配/执行
def _event_stream(event: dict[str, Any]) -> str | None:
    meta = event.get("meta")
    if isinstance(meta, dict) and isinstance(meta.get("stream"), str):
        return meta["stream"]
    stream = event.get("stream")
    return stream if isinstance(stream, str) else None


def _matches_handler(handler: dict[str, Any], event: dict[str, Any]) -> bool:
    when = handler["when"]
    if "kind" in when and event.get("kind") != when["kind"]:
        return False
    if "stream" in when and _event_stream(event) != when["stream"]:
        return False
    return True


def _reject_event(code: str, rule: str, kind: str, body_id: str, message: str, doc_ref: str) -> dict[str, Any]:
    return {
        "stream": PROBLEM_STREAM,
        "kind": kind,
        "payload": {
            "code": code,
            "rule": rule,
            "layer": "RUN",
            "where": body_id,
            "message": message,
            "doc_ref": doc_ref,
            "severity": "error",
        },
        "subject": body_id,
    }


def execute(
    program: CompiledProgram,
    state: Any,
    events: dict[str, Any] | list[dict[str, Any]] | None,
    *,
    children: dict[str, Any] | None = None,
    on_effect: Callable[[str, dict[str, Any]], None] | None = None,
) -> tuple[SixSlotState, list[dict[str, Any]]]:
    """统一签名执行入口：execute(program, state, events) -> (state, out_events)。"""
    if not isinstance(program, CompiledProgram):
        raise TypeError("execute 只接受 compile_program 返回的 CompiledProgram")
    _metric("execute_calls")
    cur = _new_state(program, state)
    actor = BodyStateToken(program.body_id)
    if events is None:
        event_list: list[dict[str, Any]] = []
    elif isinstance(events, dict):
        event_list = [events]
    elif isinstance(events, list):
        event_list = events
    else:
        raise ProgramExecutionError("events 必须是事件对象或数组")
    outputs: list[dict[str, Any]] = []
    for event in event_list:
        if not isinstance(event, dict):
            raise ProgramExecutionError("事件必须是对象")
        # 1) 普通事件按 handlers 顺序匹配；2) TimerEvent 只按 timers.kind 匹配
        timer_specs: list[dict[str, Any]] = []
        if event.get("kind") == "TimerEvent":
            payload = event.get("payload")
            timer_kind = payload.get("kind") if isinstance(payload, dict) else None
            timer_specs = [t for t in program.timers if t["kind"] == timer_kind]
        candidates: list[list[dict[str, Any]]] = []
        if timer_specs:
            candidates = [t["do"] for t in timer_specs]
        else:
            candidates = [h["do"] for h in program.handlers if _matches_handler(h, event)]
        for stmts in candidates:
            before = cur.copy()
            try:
                _exec_statements(stmts, cur, event, program, actor, children, {}, outputs)
                if on_effect is not None and cur != before:
                    on_effect("StateUpdate", {"body_id": program.body_id})
            except GuardRejected:
                cur = before
                outputs.append(_reject_event(
                    "DYN-GUARD-01", "guard", "ProblemEvent", program.body_id,
                    "守卫条件不满足，handler 已跳过且状态未改变", DOC_FN,
                ))
                break
            except StateTransitionRejected as exc:
                cur = before
                outputs.append(_reject_event(
                    "DYN-STATE-01", "D2", "StateRejectEvent", program.body_id,
                    f"非法状态迁移: {exc.machine} {exc.current!r} --{exc.event}--> ?（state 不变）", DOC_FN,
                ))
                break
            except PrimitiveViolation as exc:
                cur = before
                outputs.append(_reject_event(
                    "DYN-PRIM-99", "R1-R8", "ProblemEvent", program.body_id, str(exc), DOC_SLOT,
                ))
                break
    return cur, outputs