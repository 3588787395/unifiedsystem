"""可插拔调试观察器（E/N/O/T/U/P/F trace 采集），避免观测逻辑膨胀引擎核心。"""
from __future__ import annotations
from typing import Any

SLOTS = ("L", "E", "C", "B", "S", "V")


def slot_view(state: Any) -> dict[str, Any]:
    if isinstance(state, dict) and any(k in state for k in SLOTS):
        return {k: state.get(k) for k in SLOTS}
    return {"L": state, "E": {}, "C": {}, "B": {}, "S": {}, "V": {}}


def record_publish(engine: Any, stream: str, envelope: dict[str, Any], signal: str) -> None:
    st = engine.bus.streams.get(stream)
    subj = str(envelope.get("subject") or "")
    producer = f"body:{subj}" if subj in engine.bodies else (subj or "unknown")
    status = "dropped" if signal == "drop" else ("blocked" if signal != "ok" else "enqueued")
    depth = len(st.buffer) if st is not None else 0
    engine._remember(engine.event_trace, {
        "id": envelope.get("id"), "seq": envelope.get("seq"), "kind": envelope.get("kind"),
        "subject": envelope.get("subject"), "payload": envelope.get("payload"), "stream": stream,
        "queue": f"bus:{stream}", "queue_depth": depth, "queue_depth_enqueued": depth,
        "depth_timeline": [{"phase": "enqueued", "depth": depth, "signal": signal, "ts": engine.clock()}],
        "producer": producer, "consumers": list(engine.bus.subscribers(stream)), "status": status,
        "signal": signal, "ts": engine.clock(), "deliveries": [], "outputs": []})


def record_op(engine: Any, event: dict[str, Any], stream: str, body_id: str, prev_state: Any,
              state: Any, outputs: list[dict[str, Any]], elapsed_ms: float) -> None:
    vb, va = slot_view(prev_state), slot_view(state)
    diff = {k: {"before": vb.get(k), "after": va.get(k)} for k in SLOTS if vb.get(k) != va.get(k)}
    engine._remember(engine.op_trace, {
        "seq": event.get("seq"), "event_id": event.get("id"), "kind": event.get("kind"),
        "subject": event.get("subject"), "body": body_id, "stream": stream, "state_before": vb,
        "state_after": va, "state_diff": diff, "outputs": outputs, "elapsed_ms": elapsed_ms})
    rec = next((e for e in reversed(engine.event_trace) if e.get("id") == event.get("id")), None)
    delivery = {"consumer": body_id, "outputs": outputs, "ts": engine.clock()}
    if rec is not None:
        rec.setdefault("deliveries", []).append(delivery)
        _st = engine.bus.streams.get(str(event.get("stream") or rec.get("stream") or ""))
        _cur_depth = len(_st.buffer) if _st is not None else 0
        rec.setdefault("depth_timeline", []).append({"phase": "delivered", "consumer": body_id, "depth": _cur_depth, "ts": engine.clock()})
        merged = list(rec.get("outputs") or []) + list(outputs)
        by_consumer = dict(rec.get("outputs_by_consumer") or {})
        by_consumer[body_id] = list(by_consumer.get(body_id) or []) + list(outputs)
        rec.update({"status": "delivered", "consumer": body_id, "outputs": merged,
                    "outputs_by_consumer": by_consumer})
    else:
        engine._remember(engine.event_trace, {
            "id": event.get("id"), "seq": event.get("seq"), "kind": event.get("kind"),
            "subject": event.get("subject"), "payload": event.get("payload"), "stream": stream,
            "queue": f"bus:{stream}", "queue_depth": 0, "producer": event.get("subject"),
            "consumers": [body_id], "status": "delivered", "consumer": body_id, "outputs": outputs,
            "deliveries": [delivery]})


def finalize_batch(engine: Any, batch_ids: set[Any]) -> None:
    for rec in reversed(engine.event_trace):
        if rec.get("id") in batch_ids and rec.get("status") not in ("dropped",):
            rec["status"] = "delivered" if (rec.get("deliveries") or []) else "no_consumer"
            rec.setdefault("depth_timeline", []).append({"phase": "dequeued", "depth": 0, "ts": engine.clock()})
            rec["queue_depth"] = 0


RENDER_STREAM = "meta.render.frames"


class DefaultObserver:
    """默认调试观察器：把引擎的可选观测/旧态守卫委托出核心，不改变投递语义。"""

    def publish(self, engine: Any, stream: str, envelope: dict[str, Any], signal: str) -> None:
        record_publish(engine, stream, envelope, signal)

    def delivered(self, engine: Any, event: dict[str, Any], stream: str, body_id: str,
                  prev_state: Any, state: Any, outputs: list[dict[str, Any]], elapsed_ms: float) -> None:
        record_op(engine, event, stream, body_id, prev_state, state, outputs, elapsed_ms)

    def batch(self, engine: Any, batch_ids: set[Any]) -> None:
        finalize_batch(engine, batch_ids)

    def transition(self, engine: Any, body_id: str, body: Any, event: dict[str, Any],
                   prev_state: Any, state: Any, out: Any) -> tuple[Any, Any]:
        if getattr(body, "handles_own_transitions", False):
            return state, out
        from .engine_ops import apply_transition
        return apply_transition(engine, body_id, body, event, prev_state, state, out)


def frame_view(engine: Any) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    engine.bus.walk(lambda name, event: frames.append(event["payload"]) if name == RENDER_STREAM else None)
    return frames
