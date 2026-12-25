"""动态状态空间 T/S 校验（TXT-63 / TXT-99：阶段单调、Reset、实体唯一、T 全定义）。"""
from __future__ import annotations
import ast
from typing import Any

def state_phase(state: Any) -> Any:
    if isinstance(state, dict):
        return state.get("phase", state.get("state", state.get("status")))
    return state

def _terminal_states(schema: dict[str, Any]) -> set[Any]:
    t = schema.get("terminal_states")
    if isinstance(t, (list, tuple, set)):
        return set(t)
    states = schema.get("states") or []
    if schema.get("monotonic") and isinstance(states, list) and states:
        return {states[-1]}
    return set()

def _eval_safe(expr: str, ns: dict[str, Any]) -> Any:
    tree = ast.parse(expr, mode="eval")
    if any(isinstance(n, (ast.Call, ast.Attribute, ast.Lambda, ast.Import, ast.ImportFrom)) for n in ast.walk(tree)):
        raise ValueError("invariant 表达式不允许调用/属性访问")
    return eval(compile(tree, "<invariant>", "eval"), {"__builtins__": {}}, ns)

def validate_lifecycle_schema(schema: Any) -> tuple[bool, str]:
    """校验生命周期定义：实体映射唯一；若声明 transitions，则 T 对所有 (e,phi,trigger) 全定义。"""
    if not isinstance(schema, dict):
        return True, ""
    if isinstance(schema.get("schema"), dict):
        schema = schema["schema"]  # 接受 {schema:{states/transitions}, version} 包装
    # 实体唯一性：entities 可为 id 列表或 {id: ...} 映射；重复 id 拒绝
    ents = schema.get("entities")
    if isinstance(ents, list):
        ids = [str(e.get("id")) if isinstance(e, dict) else str(e) for e in ents]
        if len(ids) != len(set(ids)):
            return False, "实体映射不唯一：重复实体 id"
    elif isinstance(ents, dict):
        ids = [str(v.get("id")) if isinstance(v, dict) and v.get("id") is not None else str(k) for k, v in ents.items()]
        if len(ids) != len(set(ids)):
            return False, "实体映射不唯一：重复实体 id"
    for inv in schema.get("invariants") or []:
        if not isinstance(inv, str):
            return False, "invariant 必须是可静态校验的安全字符串表达式"
        if isinstance(inv, str):
            try:
                _tree = ast.parse(inv, mode="eval")
            except SyntaxError as exc:
                return False, f"invariant 语法非法: {exc}"
            if any(isinstance(n, (ast.Call, ast.Attribute, ast.Lambda, ast.Import, ast.ImportFrom)) for n in ast.walk(_tree)):
                return False, "invariant 不允许调用/属性访问"
            for n in ast.walk(_tree):
                if isinstance(n, ast.Name) and n.id not in {"state", "new_state", "old_state", "True", "False", "None"}:
                    return False, f"invariant 引用未知名称: {n.id}"
    states = schema.get("states") or []
    trans = schema.get("transitions")
    if not states or not isinstance(trans, list) or not trans:
        return True, ""
    events = schema.get("events")
    triggers = schema.get("triggers")
    evs = list(events) if isinstance(events, (list, tuple)) else []
    trs = list(triggers) if isinstance(triggers, (list, tuple)) else []
    for t in trans:
        if isinstance(t, dict):
            if t.get("event") not in (None, "*") and t.get("event") not in evs: evs.append(t.get("event"))
            if t.get("trigger") not in (None, "*") and t.get("trigger") not in trs: trs.append(t.get("trigger"))
        elif isinstance(t, (list, tuple)) and len(t) == 3 and t[1] not in (None, "*") and t[1] not in evs:
            evs.append(t[1])
    trs = trs or ["*"]
    if not evs:
        return False, "状态机转移表仅含通配符，无法证明事件全集 T 全定义"
    defined = set()
    for t in trans:
        if isinstance(t, dict):
            tf, te, ttr = t.get("from"), t.get("event") or t.get("event_kind") or "*", t.get("trigger") or "*"
        elif isinstance(t, (list, tuple)) and len(t) == 3:
            tf, te, ttr = t[0], t[1], "*"
        else:
            continue
        if tf == "*": defined.add(("*", te, ttr))
        else: defined.add((tf, te, ttr))
    for s in states:
        for e in evs:
            for tr in trs:
                if (s, e, tr) not in defined and (s, e, "*") not in defined and (s, "*", tr) not in defined and (s, "*", "*") not in defined and ("*", e, tr) not in defined and ("*", "*", "*") not in defined:
                    return False, f"状态机 T 未定义: ({s!r}, {e!r}, {tr!r})"
    return True, ""

def _entity_ids(state: Any) -> list[str] | None:
    if not isinstance(state, dict):
        return None
    ents = state.get("entities")
    if ents is None:
        return None
    if isinstance(ents, dict):
        items = list(ents.values())
    elif isinstance(ents, list):
        items = ents
    else:
        return None
    ids = []
    for i, e in enumerate(items):
        if isinstance(e, dict):
            ids.append(str(e.get("id", i)))
        else:
            ids.append(str(e))
    return ids

def check_transition(schema: Any, old_state: Any, event_kind: str, new_state: Any) -> tuple[bool, str]:
    """返回 (合法?, 原因)。未声明 states/transitions 时保持兼容直接通过。"""
    if not isinstance(schema, dict): return True, ""
    if isinstance(schema.get("schema"), dict):
        schema = schema["schema"]
    for inv in schema.get("invariants") or []:
        if not isinstance(inv, str):
            return False, "invariant 必须是可静态校验的安全字符串表达式"
        if isinstance(inv, str):
            try:
                _tree = ast.parse(inv, mode="eval")
            except SyntaxError as exc:
                return False, f"invariant 语法非法: {exc}"
            if any(isinstance(n, (ast.Call, ast.Attribute, ast.Lambda, ast.Import, ast.ImportFrom)) for n in ast.walk(_tree)):
                return False, "invariant 不允许调用/属性访问"
            for n in ast.walk(_tree):
                if isinstance(n, ast.Name) and n.id not in {"state", "new_state", "old_state", "True", "False", "None"}:
                    return False, f"invariant 引用未知名称: {n.id}"
    states = schema.get("states") or []
    trans = schema.get("transitions") or []
    if not states and not trans: return True, ""
    ok_schema, why = validate_lifecycle_schema(schema)
    if not ok_schema: return False, why
    old_p, new_p = state_phase(old_state), state_phase(new_state)
    is_reset = str(event_kind).lower() == "reset"
    if states and new_p not in states:
        return False, f"目标状态 {new_p!r} 不在 S={states!r}"
    # (i) 阶段单调：终态不再接受非 Reset 转换；Reset 可回到任意合法状态
    if old_p in _terminal_states(schema) and not is_reset:
        return False, f"终态 {old_p!r} 不接受非 Reset 转换 {event_kind!r}"
    if not is_reset and schema.get("monotonic") and isinstance(states, list) and old_p in states and new_p in states:
        if states.index(new_p) < states.index(old_p):
            return False, f"单调状态回退 {old_p!r}->{new_p!r}"
    if trans and not is_reset:
        for t in trans:
            if isinstance(t, dict):
                tf, te, tt = t.get("from"), t.get("event") or t.get("event_kind") or "*", t.get("to")
                ttr = t.get("trigger") or "*"
            elif isinstance(t, (list, tuple)) and len(t) == 3:
                tf, te, tt, ttr = t[0], t[1], t[2], "*"
            else:
                continue
            if (tf in (old_p, "*")) and te in (event_kind, "*") and ttr == "*" and tt in (new_p, "*"):
                break
        else:
            return False, f"非法转移 ({old_p!r}, {event_kind!r}, {new_p!r}) ∉ T"
    # (ii) 实体状态唯一：状态内实体 id 不得重复
    ids = _entity_ids(new_state)
    if ids is not None and len(ids) != len(set(ids)):
        return False, "实体状态不唯一：同一状态内实体 id 重复"
    for inv in schema.get("invariants") or []:
        try:
            if callable(inv):
                if not inv(new_state): return False, "违反 invariant"
            elif isinstance(inv, str):
                if not _eval_safe(inv, {"state": new_state, "new_state": new_state, "old_state": old_state}):
                    return False, f"违反 invariant: {inv}"
        except Exception as e:
            return False, f"invariant 异常: {e}"
    return True, ""
