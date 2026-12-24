"""动态状态空间 T/S 校验（TXT-63 / D1–D4）。"""
from __future__ import annotations
from typing import Any

def state_phase(state: Any) -> Any:
    if isinstance(state, dict):
        return state.get("phase", state.get("state", state.get("status")))
    return state

def check_transition(schema: Any, old_state: Any, event_kind: str, new_state: Any) -> tuple[bool, str]:
    """返回 (合法?, 原因)。未声明 states/transitions 时保持兼容直接通过。"""
    if not isinstance(schema, dict): return True, ""
    states = schema.get("states") or []
    trans = schema.get("transitions") or []
    if not states and not trans: return True, ""
    old_p, new_p = state_phase(old_state), state_phase(new_state)
    if states and new_p not in states:
        return False, f"目标状态 {new_p!r} 不在 S={states!r}"
    if schema.get("monotonic") and isinstance(states, list) and old_p in states and new_p in states:
        if states.index(new_p) < states.index(old_p):
            return False, f"单调状态回退 {old_p!r}->{new_p!r}"
    for t in trans:
        if isinstance(t, dict):
            tf, te, tt = t.get("from"), t.get("event") or t.get("event_kind"), t.get("to")
        elif isinstance(t, (list, tuple)) and len(t) == 3:
            tf, te, tt = t
        else:
            continue
        if tf == old_p and te == event_kind and tt == new_p:
            break
    else:
        if trans:
            return False, f"非法转移 ({old_p!r}, {event_kind!r}, {new_p!r}) ∉ T"
    for inv in schema.get("invariants") or []:
        if callable(inv):
            try:
                if not inv(new_state): return False, "违反 invariant"
            except Exception as e:
                return False, f"invariant 异常: {e}"
    return True, ""
