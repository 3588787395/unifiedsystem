"""引擎可复用操作（快照/恢复/状态转移），保持引擎类常数为薄协调层。"""
from __future__ import annotations
import json
from typing import Any


def _module_enabled(body: Any, name: str) -> bool:
    definition = getattr(body, "definition", None)
    modules = definition.get("modules") if isinstance(definition, dict) else None
    return not (isinstance(modules, dict) and modules.get(name) is False)


def _snapshot_enabled(body: Any) -> bool:
    return _module_enabled(body, "snapshot") and _module_enabled(body, "persist")


def snapshot(engine: Any) -> list[dict[str, Any]]:
    out = []
    for body_id, body in engine.bodies.items():
        if not _snapshot_enabled(body):
            continue
        raw = body.snapshot_bytes() if hasattr(body, "snapshot_bytes") else json.dumps(body.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        out.append(engine.snapshots.put(body_id, raw, str(body.version)))
    return out


def decode(engine: Any) -> dict[str, Any]:
    planned: dict[str, Any] = {}
    required = [bid for bid, body in engine.bodies.items() if _snapshot_enabled(body)]
    if hasattr(engine.snapshots, "validate_tree"):
        engine.snapshots.validate_tree(required)
    for body_id, body in engine.bodies.items():
        if not _snapshot_enabled(body):
            continue
        meta = engine.snapshots.meta(body_id)
        if str(meta.get("version")) != str(body.version):
            raise ValueError(f"快照版本不匹配: {body_id} 快照={meta.get('version')} 实例={body.version}")
        planned[body_id] = engine.snapshots.get(body_id)
    return planned


def restore(engine: Any) -> dict[str, Any]:
    planned = decode(engine)
    for body_id, body in engine.bodies.items():
        if not _snapshot_enabled(body):
            continue
        raw = planned[body_id]
        if hasattr(body, "preview_restore_bytes"):
            body.preview_restore_bytes(raw)
        else:
            json.loads(raw.decode("utf-8"))
    restored: dict[str, Any] = {}
    for body_id, body in engine.bodies.items():
        if not _snapshot_enabled(body):
            continue
        raw = planned[body_id]
        restored[body_id] = body.restore_bytes(raw) if hasattr(body, "restore_bytes") else json.loads(raw.decode("utf-8"))
        if not hasattr(body, "restore_bytes"):
            body.state = restored[body_id]
    return restored


def apply_transition(engine: Any, body_id: str, body: Any, event: dict[str, Any], prev_state: Any, state: Any, out: Any) -> tuple[Any, Any]:
    schema = (getattr(body, "definition", {}) or {}).get("state")
    if isinstance(schema, dict) and isinstance(schema.get("schema"), dict):
        schema = schema["schema"]
    if not (isinstance(schema, dict) and (schema.get("transitions") or schema.get("states"))):
        return state, out
    from .state_machine import check_transition
    ok, why = check_transition(schema, prev_state, str(event.get("kind") or ""), state)
    if ok:
        return state, out
    prods = ((getattr(body, "definition", {}) or {}).get("produce") or {})
    streams = prods.get("streams", []) if isinstance(prods, dict) else (prods or [])
    stream = next((str(x.get("stream")) for x in streams if isinstance(x, dict) and x.get("stream")), "")
    if stream:
        out = list(out) + [{"stream": stream, "kind": "StateRejectEvent", "payload": {"body_id": body_id, "event": event.get("kind"), "from": prev_state, "to": state, "reason": why}}]
    engine._remember(engine.trace, {"seq": event.get("seq"), "kind": "StateRejectEvent", "body": body_id, "reason": why})
    return prev_state, out
