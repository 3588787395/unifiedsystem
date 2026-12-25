"""引擎 · 唯一循环。

五件事，全部在此，行数为常数：
    1. 唯一定时器触发（先续订、再发布 TimerEvent）
    2. 事件投递（订阅表是数据，无类型分支；统一体递归在 fn 内）
    3. 背压传导（只传信号）
    4. 字节级树形快照存取（不解析内容）
    5. 图版本切换（唯一变更点）

引擎不认识算子/池/画布/日志；任何需要引擎改代码的需求都是抽象错误。
"""
from __future__ import annotations

import json
from typing import Any, Callable

from .bus import Bus
from .envelope import EnvelopeFactory
from .snapshot import SnapshotStore
from .timer import TimerHeap

RENDER_STREAM = "meta.render.frames"
TO_BUS_STREAM = "engine.to_bus"


class Engine:
    OBSERVATION_LIMIT = 4096

    def __init__(
        self,
        bus: Bus,
        timer: TimerHeap,
        snapshots: SnapshotStore,
        clock: Callable[[], float],
    ) -> None:
        self.bus = bus
        self.timer = timer
        self.snapshots = snapshots
        self.clock = clock
        self.envelopes = EnvelopeFactory()
        self.bodies: dict[str, Any] = {}
        self.graph_version = 1
        self.loop_count = 0
        self.counters: dict[str, dict[str, int]] = {}
        self.trace: list[dict[str, Any]] = []
        self.deliveries: list[dict[str, Any]] = []
        self.op_trace: list[dict[str, Any]] = []
        self.event_trace: list[dict[str, Any]] = []

    # ================================================= 1. 唯一定时器
    def tick(self) -> int:
        now = self.clock()
        fired = 0
        while True:
            event = self.timer.step(now)
            if event is None:
                break
            self.publish(TO_BUS_STREAM, self._envelope("Timer", "TimerEvent", event["body_id"], event, now))
            fired += 1
        return fired

    # ================================================= 2. 事件投递
    def deliver(self) -> int:
        batch = self.bus.next_batch()
        routed = 0
        _batch_ids = {e.get("id") for _, e in batch}
        for stream_name, event in batch:
            for body_id in tuple(self.bus.subscribers(stream_name)):
                if body_id not in self.bodies:
                    raise KeyError(f"订阅者未注册统一体: {body_id}")
                body = self.bodies[body_id]
                count = self.counters.setdefault(body_id, {"in": 0, "out": 0})
                count["in"] += 1
                import copy as _copy
                prev_state = _copy.deepcopy(body.state)
                import time as _time
                _t0 = _time.perf_counter()
                state, out = body.fn(body, event, self)
                _elapsed_ms = round((_time.perf_counter() - _t0) * 1000.0, 4)
                state, out = self._state_transition(body_id, body, event, prev_state, state, out)
                body.state = state
                _slots = ("L", "E", "C", "B", "S", "V")
                _diff = {k: {"before": prev_state.get(k) if isinstance(prev_state, dict) else None,
                             "after": state.get(k) if isinstance(state, dict) else None}
                         for k in _slots if not isinstance(prev_state, dict) or not isinstance(state, dict) or prev_state.get(k) != state.get(k)}
                _def_slots = ("L", "E", "C", "B", "S", "V")
                def _slot_view(st):
                    if isinstance(st, dict) and any(k in st for k in _def_slots):
                        return {k: st.get(k) for k in _def_slots}
                    return {"L": st, "E": {}, "C": {}, "B": {}, "S": {}, "V": {}}
                _vb, _va = _slot_view(prev_state), _slot_view(state)
                _slot_diff = {k: {"before": _vb.get(k), "after": _va.get(k)} for k in _def_slots if _vb.get(k) != _va.get(k)}
                _outputs = []
                out_item_by_stream = {}
                for out_item in out:
                    out_stream = out_item.get("stream", "")
                    if not out_stream:
                        raise ValueError(f"{body_id} 产出事件缺 stream")
                    _env = self._envelope(out_item.get("category", "Event"), out_item.get("kind", "Event"), body_id, out_item.get("payload", {}), self.clock(), out_item.get("meta", {}))
                    self.publish(out_stream, _env)
                    _outputs.append({"id": _env["id"], "seq": _env["seq"], "stream": out_stream, "kind": out_item.get("kind", "Event"),
                                     "payload": out_item.get("payload", {})})
                    out_item_by_stream[out_stream] = _env["id"]
                    count["out"] += 1
                    self._remember(self.deliveries, {"from": body_id, "stream": out_stream, "kind": out_item.get("kind", "Event")})
                self._remember(self.op_trace, {"seq": event.get("seq"), "event_id": event.get("id"), "kind": event.get("kind"),
                                               "subject": event.get("subject"), "body": body_id, "stream": stream_name,
                                               "state_before": _vb, "state_after": _va,
                                               "state_diff": _slot_diff, "raw_diff": _diff, "outputs": _outputs,
                                               "elapsed_ms": _elapsed_ms})
                _hit = next((_e for _e in reversed(self.event_trace) if _e.get("id") == event.get("id")), None)
                if _hit is not None:
                    _hit.setdefault("deliveries", []).append({"consumer": body_id, "outputs": _outputs, "ts": self.clock()})
                    _hit.update({"status": "delivered", "consumer": body_id, "outputs": _outputs})
                else:
                    self._remember(self.event_trace, {"id": event.get("id"), "seq": event.get("seq"), "kind": event.get("kind"),
                                                      "subject": event.get("subject"), "payload": event.get("payload"),
                                                      "stream": stream_name, "queue": f"bus:{stream_name}", "queue_depth": 0,
                                                      "producer": event.get("subject"), "consumers": [body_id], "status": "delivered",
                                                      "consumer": body_id, "outputs": _outputs,
                                                      "deliveries": [{"consumer": body_id, "outputs": _outputs, "ts": self.clock()}]})
                routed += 1
        for _rec in reversed(self.event_trace):
            if _rec.get("id") in _batch_ids and _rec.get("status") not in ("dropped",):
                _dels = _rec.get("deliveries") or []
                _rec["status"] = "delivered" if _dels else "no_consumer"
                _rec["queue_depth"] = 0
        return routed

    # ================================================= 3. 背压传导（无判断，只登记）
    def publish(self, stream_name: str, envelope: dict[str, Any]) -> str:
        signal = self.bus.publish(stream_name, envelope)
        _st = self.bus.streams.get(stream_name)
        _subj = str(envelope.get("subject") or "")
        _producer = f"body:{_subj}" if _subj in self.bodies else (_subj or "unknown")
        _status = "dropped" if signal == "drop" else ("blocked" if signal not in ("ok",) else "enqueued")
        self._remember(self.event_trace, {"id": envelope.get("id"), "seq": envelope.get("seq"), "kind": envelope.get("kind"),
                                          "subject": envelope.get("subject"), "payload": envelope.get("payload"),
                                          "stream": stream_name, "queue": f"bus:{stream_name}",
                                          "queue_depth": len(_st.buffer) if _st is not None else 0,
                                          "producer": _producer, "consumers": list(self.bus.subscribers(stream_name)),
                                          "status": _status, "signal": signal, "ts": self.clock(), "deliveries": [], "outputs": []})
        if signal != "ok":
            self._remember(self.trace, {"seq": envelope["seq"], "kind": "backpressure", "stream": stream_name, "signal": signal})
        return signal

    # ================================================= 4. 字节级树形快照
    def snapshot(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for body_id, body in self.bodies.items():
            # 引擎不解析 state：只接受统一体自持状态给出的 bytes
            raw = body.snapshot_bytes() if hasattr(body, "snapshot_bytes") else json.dumps(body.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
            out.append(self.snapshots.put(body_id, raw, str(body.version)))
        return out

    def _decode_body_snapshots(self) -> dict[str, Any]:
        planned: dict[str, Any] = {}
        for body_id, body in self.bodies.items():
            meta = self.snapshots.meta(body_id)
            if str(meta.get("version")) != str(body.version):
                raise ValueError(f"快照版本不匹配: {body_id} 快照={meta.get('version')} 实例={body.version}")
            planned[body_id] = self.snapshots.get(body_id)  # 原样 bytes，引擎不解析
        return planned

    def restore(self) -> dict[str, Any]:
        planned = self._decode_body_snapshots()
        # 两阶段：先全量只读校验（不修改任何 body），任一损坏/缺快照则整体失败保持原状态
        for body_id, body in self.bodies.items():
            raw = planned[body_id]
            if hasattr(body, "preview_restore_bytes"):
                body.preview_restore_bytes(raw)
            else:
                json.loads(raw.decode("utf-8"))
        restored: dict[str, Any] = {}
        for body_id, body in self.bodies.items():
            raw = planned[body_id]
            restored[body_id] = body.restore_bytes(raw) if hasattr(body, "restore_bytes") else json.loads(raw.decode("utf-8"))
            if not hasattr(body, "restore_bytes"): body.state = restored[body_id]
        return restored

    # ================================================= 5. 图版本切换（唯一变更点）
    def switch_graph_version(self, reason: str) -> int:
        self.graph_version += 1
        self._remember(self.trace, {"seq": 0, "kind": "graph_version", "version": self.graph_version, "reason": reason})
        return self.graph_version

    # ================================================= 循环
    def step(self) -> None:
        self.loop_count += 1
        self.tick()
        self.deliver()

    def run(self, steps: int = 1) -> None:
        for _ in range(steps):
            self.step()

    # ================================================= 登记（扩展点一）
    def add_body(self, body: Any) -> None:
        self.bodies[body.id] = body


    # ================================================= 观测窗口
    def _remember(self, bucket: list[dict[str, Any]], item: dict[str, Any]) -> None:
        """观测账本使用有界滑动窗口，不改变业务状态/投递语义（E4 观测边界）。"""
        bucket.append(item)
        overflow = len(bucket) - self.OBSERVATION_LIMIT
        if overflow > 0:
            del bucket[:overflow]

    # ================================================= 信封
    def _state_transition(self, body_id: str, body: Any, event: dict[str, Any], prev_state: Any, state: Any, out: Any) -> tuple[Any, Any]:
        """TXT-63：声明 S/T 时拒绝非法转移，保持原 state 并产出 StateRejectEvent。"""
        _schema = (getattr(body, "definition", {}) or {}).get("state")
        if isinstance(_schema, dict) and isinstance(_schema.get("schema"), dict):
            _schema = _schema.get("schema")
        if not (isinstance(_schema, dict) and (_schema.get("transitions") or _schema.get("states"))):
            return state, out
        from ..core.state_machine import check_transition
        _ok, _why = check_transition(_schema, prev_state, str(event.get("kind") or ""), state)
        if _ok:
            return state, out
        _prods = ((getattr(body, "definition", {}) or {}).get("produce") or {})
        _streams = _prods.get("streams", []) if isinstance(_prods, dict) else (_prods or [])
        _st = next((str(x.get("stream")) for x in _streams if isinstance(x, dict) and x.get("stream")), "")
        if _st:
            out = list(out) + [{"stream": _st, "kind": "StateRejectEvent", "payload": {"body_id": body_id, "event": event.get("kind"), "from": prev_state, "to": state, "reason": _why}}]
        self._remember(self.trace, {"seq": event.get("seq"), "kind": "StateRejectEvent", "body": body_id, "reason": _why})
        return prev_state, out

    def _envelope(self, category: str, kind: str, subject: str, payload: dict[str, Any], ts: float, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        env = self.envelopes.make(category, kind, subject, payload, ts, meta)
        return env.as_dict()

    # ================================================= 观测
    def render_frames(self) -> list[dict[str, Any]]:
        frames: list[dict[str, Any]] = []
        self.bus.walk(lambda name, event: frames.append(event["payload"]) if name == RENDER_STREAM else None)
        return frames

    def stats(self) -> dict[str, Any]:
        return {
            "loop": self.loop_count,
            "graph_version": self.graph_version,
            "delivered": self.bus.delivered,
            "bodies": sorted(self.bodies),
            "counters": self.counters,
            "timer": self.timer.stats(),
            "streams": self.bus.stats(),
        }

def remove_body(engine: Any, body_id: str) -> bool:
    """引擎模块生命周期函数（不扩展 Engine 公共 API，保持 E5 契约）：移除统一体及其总线/定时挂载；幂等。"""
    existed = body_id in engine.bodies
    engine.bodies.pop(body_id, None)
    engine.counters.pop(body_id, None)
    engine.bus.unsubscribe(body_id)
    engine.timer.unregister(body_id)
    return existed
