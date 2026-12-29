"""运行时 · 背压流实现（S9-A2，全部在冻结 engine/ 之外）。

冻结引擎 `engine/bus.py` 只提供基线内存流；E5「替换流实现」是既定扩展点。
本模块用**子类**实现背压语义（pending_block 缓冲、精确计数、快照入树、可观测），
`engine/` 文件字节保持与冻结锁一致（引擎零改动门禁）。

语义与取舍（DECISION-D-s9-backpressure，待人类审批）：
  A-1 pending_block 不计入 I14 的 cap_s（Q_s=buffer），但在途上界 = capacity + pendingCapacity = 2·cap；
  A-2 策略权威在流契约层；订阅项 backpressure 只复述，冲突 → ValueError；
  A-3 block 下 pending 满则拒绝投递并计入 dropped/overflow（有界优先于不丢件）；
  A-4 不改 engine/ 行数：逻辑落在 runtime/backpressure.py。
"""
from __future__ import annotations

import hashlib
import json
import threading
from collections import deque
from typing import Any

from ..engine.bus import Bus, Stream
from ..engine.engine import Engine
from ..engine.timer import TimerHeap

# 总线状态（队列 / pending_block / 背压计数）在快照树里的保留键（$ 开头，避免与真实 body_id 冲突）
BUS_SNAPSHOT_ID = "$bus"


class BackpressureStream(Stream):
    """有界缓冲 + pending_block 暂存 + 完整账目（sent+pending+dropped==pushed）。"""

    __slots__ = ("pending_capacity", "pending_block", "blocked", "promoted", "overflow", "pushed")

    def __init__(self, name: str, schema: str, payload: str, backpressure: str = "block", capacity: int = 1024) -> None:
        super().__init__(name, schema, payload, backpressure, capacity)
        self.pending_capacity = capacity
        self.pending_block: deque[dict[str, Any]] = deque()
        self.blocked = 0
        self.promoted = 0
        self.overflow = 0
        self.pushed = 0

    def push(self, event: dict[str, Any]) -> str:
        if not isinstance(event, dict):
            raise TypeError(f"事件必须是字典: {type(event).__name__}")
        self.pushed += 1
        if len(self.buffer) >= self.capacity:
            self.backpressure_hits += 1
            if self.backpressure == "drop":
                self.dropped += 1
                return "drop"
            self.blocked += 1
            if len(self.pending_block) >= self.pending_capacity:
                self.dropped += 1
                self.overflow += 1
                return "block"
            self.pending_block.append(event)
            return "block"
        self.buffer.append(event)
        self.sent += 1
        return "ok"

    def drain(self) -> list[dict[str, Any]]:
        out = list(self.buffer)
        self.buffer.clear()
        while self.pending_block and len(self.buffer) < self.capacity:
            self.buffer.append(self.pending_block.popleft())
            self.sent += 1
            self.promoted += 1
        return out


class BackpressureBus(Bus):
    """替换流实现：declare 产出 BackpressureStream；订阅校验契约复述；快照含队列。"""

    def declare(self, contract: dict[str, Any]) -> Stream:
        if not isinstance(contract, dict):
            raise TypeError("流契约必须是字典")
        name = contract["name"]
        capacity = contract.get("capacity", 1024)
        pending_capacity = contract.get("pendingCapacity", capacity)
        for label, value in (("capacity", capacity), ("pendingCapacity", pending_capacity)):
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"流 {label} 必须是正整数: {value!r}")
        policy = contract.get("backpressure", "block")
        if policy not in ("block", "drop", "alert"):
            raise ValueError(f"非法背压策略: {policy!r}")
        stream = BackpressureStream(
            name=name,
            schema=contract.get("schema", "json"),
            payload=contract.get("payloadSemantics", "snapshot"),
            backpressure=policy,
            capacity=capacity,
        )
        stream.pending_capacity = pending_capacity
        self.streams[name] = stream
        return stream

    def subscribe(self, body_id: str, stream_name: str, backpressure: str | None = None) -> None:
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"订阅 body_id 必须是非空字符串: {body_id!r}")
        if not isinstance(stream_name, str) or stream_name not in self.streams:
            raise KeyError(f"订阅未声明流: {stream_name}")
        contract = self.streams[stream_name].backpressure
        if backpressure is not None and backpressure != contract:
            raise ValueError(f"订阅背压与流契约冲突: {body_id} 声明 {backpressure!r}，流 {stream_name} 契约为 {contract!r}")
        self.subscriptions.setdefault(stream_name, [])
        if body_id not in self.subscriptions[stream_name]:
            self.subscriptions[stream_name].append(body_id)

    def stats(self) -> dict[str, Any]:
        return {
            name: {
                "pushed": s.pushed,
                "sent": s.sent,
                "dropped": s.dropped,
                "blocked": s.blocked,
                "promoted": s.promoted,
                "overflow": s.overflow,
                "backpressure": s.backpressure_hits,
                "queued": len(s.buffer),
                "pending": len(s.pending_block),
                "capacity": s.capacity,
                "pending_capacity": s.pending_capacity,
                "policy": s.backpressure,
            }
            for name, s in self.streams.items()
        }

    def snapshot_state(self) -> dict[str, Any]:
        return {
            "streams": {
                name: {
                    "buffer": list(s.buffer),
                    "pending_block": list(s.pending_block),
                    "sent": s.sent,
                    "dropped": s.dropped,
                    "blocked": s.blocked,
                    "promoted": s.promoted,
                    "overflow": s.overflow,
                    "pushed": s.pushed,
                    "backpressure_hits": s.backpressure_hits,
                }
                for name, s in self.streams.items()
            },
            "subscriptions": {k: list(v) for k, v in self.subscriptions.items()},
            "delivered": self.delivered,
            "backpressure": dict(self.backpressure),
        }

    @staticmethod
    def _count(value: Any, label: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"快照计数非法 {label}: {value!r}")
        return value

    def restore_state(self, state: dict[str, Any]) -> None:
        if not isinstance(state, dict):
            raise TypeError("总线快照必须是字典")
        raw_streams = state.get("streams")
        if not isinstance(raw_streams, dict):
            raise ValueError("总线快照缺少 streams 字典")
        if set(raw_streams) != set(self.streams):
            raise ValueError(f"总线快照流集合不匹配: {sorted(raw_streams)} != {sorted(self.streams)}")
        planned: dict[str, dict[str, Any]] = {}
        count_keys = ("sent", "dropped", "blocked", "promoted", "overflow", "pushed", "backpressure_hits")
        for name, row in raw_streams.items():
            stream = self.streams[name]
            if not isinstance(row, dict):
                raise ValueError(f"流快照非法: {name}")
            missing = [k for k in ("buffer", "pending_block", *count_keys) if k not in row]
            if missing:
                raise ValueError(f"流快照缺字段 {name}: {missing}")
            buffer = row["buffer"]
            pending = row["pending_block"]
            if not isinstance(buffer, list) or not isinstance(pending, list):
                raise ValueError(f"流快照队列必须是列表: {name}")
            if any(not isinstance(e, dict) for e in (*buffer, *pending)):
                raise ValueError(f"流快照队列元素必须是字典: {name}")
            if len(buffer) > stream.capacity or len(pending) > stream.pending_capacity:
                raise ValueError(f"流快照队列越界: {name}")
            counts = {k: self._count(row[k], f"{name}.{k}") for k in count_keys}
            if counts["pushed"] != counts["sent"] + len(pending) + counts["dropped"]:
                raise ValueError(f"流快照账目不守恒: {name}")
            planned[name] = {"buffer": buffer, "pending_block": pending, **counts}
        raw_subs = state.get("subscriptions")
        if not isinstance(raw_subs, dict):
            raise ValueError("总线快照缺少 subscriptions 字典")
        subs: dict[str, list[str]] = {}
        for name, members in raw_subs.items():
            if name not in self.streams or not isinstance(members, list):
                raise ValueError(f"总线快照订阅项非法: {name!r}")
            if any(not isinstance(m, str) or not m for m in members) or len(set(members)) != len(members):
                raise ValueError(f"总线快照订阅者非法: {name}")
            subs[name] = list(members)
        delivered = self._count(state.get("delivered", 0), "delivered")
        raw_bp = state.get("backpressure", {})
        if not isinstance(raw_bp, dict):
            raise ValueError("总线快照 backpressure 必须是字典")
        bp: dict[str, int] = {}
        for name, value in raw_bp.items():
            if not isinstance(name, str) or name not in self.streams:
                raise ValueError(f"总线快照 backpressure 含未声明流键: {name!r}")
            bp[name] = self._count(value, f"backpressure.{name}")
        for name, row in planned.items():
            stream = self.streams[name]
            stream.buffer = deque(row["buffer"])
            stream.pending_block = deque(row["pending_block"])
            for k in count_keys:
                setattr(stream, k, row[k])
        self.subscriptions = subs
        self.delivered = delivered
        self.backpressure = bp


_TRACE_LIMIT_KEYS = ("payload", "state_before", "state_after", "state_diff", "outputs", "outputs_by_consumer", "deliveries")
_TRACE_VALUE_LIMIT = 1200
# 同一次投递里，同一个大 payload 会先进入 event_trace 再进入 op_trace 的 outputs；
# 观测账本必须保留截断摘要，但没必要对同一个只读对象重复 json.dumps（159KB 渲染帧重复两次约 5ms）。
# 仅在一次 deliver 内复用（结束后清空），不跨投递缓存，避免状态变更导致摘要陈旧或长持大对象。
_TRACE_SUMMARY_CACHE: dict[tuple[int, int], tuple[Any, Any]] = {}


def _summarize_trace_value(value: Any, limit: int = _TRACE_VALUE_LIMIT) -> Any:
    """大状态/配置只留摘要（小对象原样保留）：观测账本有界，条目本身也必须轻量。"""
    ck = (id(value), limit)
    hit = _TRACE_SUMMARY_CACHE.get(ck)
    if hit is not None and hit[0] is value:
        return hit[1]
    try:
        raw = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        return str(value)[:limit]
    if len(raw) <= limit:
        out: Any = value
    else:
        keys = list(value.keys())[:24] if isinstance(value, dict) else None
        out = {"_truncated": True, "bytes": len(raw), "sha256": hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16],
               "preview": raw[: max(160, limit // 3)]}
        if keys is not None:
            out["keys"] = keys
    if isinstance(value, (dict, list)) and len(_TRACE_SUMMARY_CACHE) < 32:
        _TRACE_SUMMARY_CACHE[ck] = (value, out)
    return out


def _compact_output_list(value: Any) -> Any:
    """输出列表保持 list 形状（CLI/详情按列表遍历），只压缩每项里的大 payload。"""
    if not isinstance(value, list):
        return _summarize_trace_value(value)
    out = []
    for x in value[:64]:
        if isinstance(x, dict):
            row = dict(x)
            for k in ("payload", "state", "output", "value"):
                if k in row:
                    row[k] = _summarize_trace_value(row[k])
            out.append(row)
        else:
            out.append(_summarize_trace_value(x))
    return out


def _compact_outputs_by_consumer(value: Any) -> Any:
    if not isinstance(value, dict):
        return _summarize_trace_value(value)
    return {str(k): _compact_output_list(v) for k, v in list(value.items())[:64]}


def _compact_deliveries(value: Any) -> Any:
    if not isinstance(value, list):
        return _summarize_trace_value(value)
    out = []
    for x in value[:64]:
        if isinstance(x, dict):
            row = dict(x)
            if "outputs" in row:
                row["outputs"] = _compact_output_list(row["outputs"])
            out.append(row)
        else:
            out.append(_summarize_trace_value(x))
    return out


def _compact_slot_state(value: Any) -> Any:
    """逐槽压缩 state_before/state_after，使同一大状态对象在 state_diff 中可复用摘要。

    小状态原样保留；大状态每个槽单独变摘要（仍保持 L/E/C/B/S/V 槽结构，不丢差异定位能力）。
    """
    if isinstance(value, dict):
        return {str(k): _summarize_trace_value(v) for k, v in list(value.items())[:32]}
    return _summarize_trace_value(value)


def _compact_state_diff(value: Any) -> Any:
    """逐槽压缩 diff 的 before/after：复用同一次投递已算过的 state_before/after 摘要。

    小状态保持原值（差异语义不变）；大状态的 before/after 分别变摘要，避免把两份完整大状态再次 json.dumps。
    """
    if not isinstance(value, dict):
        return _summarize_trace_value(value)
    out: dict[str, Any] = {}
    for k, v in list(value.items())[:64]:
        if isinstance(v, dict) and ("before" in v or "after" in v):
            row = dict(v)
            if "before" in row:
                row["before"] = _summarize_trace_value(row["before"])
            if "after" in row:
                row["after"] = _summarize_trace_value(row["after"])
            out[str(k)] = row
        else:
            out[str(k)] = _summarize_trace_value(v)
    return out


def _trace_item(item: Any) -> Any:
    if not isinstance(item, dict):
        return item
    out = None
    for key in _TRACE_LIMIT_KEYS:
        if key not in item:
            continue
        val = item.get(key)
        if key == "outputs":
            compact = _compact_output_list(val)
        elif key == "deliveries":
            compact = _compact_deliveries(val)
        elif key == "outputs_by_consumer":
            compact = _compact_outputs_by_consumer(val)
        elif key == "state_diff":
            compact = _compact_state_diff(val)
        elif key in ("state_before", "state_after"):
            compact = _compact_slot_state(val)
        else:
            compact = _summarize_trace_value(val)
        if compact is not val:
            if out is None:
                out = dict(item)
            out[key] = compact
    if out is None:
        return item
    # 多消费者事件的时间线也可能很长：保留首尾，仍可核对深度变化
    tl = out.get("depth_timeline")
    if isinstance(tl, list) and len(tl) > 64:
        out["depth_timeline"] = tl[:16] + [{"_truncated": len(tl) - 32}] + tl[-16:]
    return out


class BackpressureEngine(Engine):
    """不修改 `engine/engine.py`：在运行时子类里追加
    (1) out 只记真实进队列的投递，block/drop 另计；
    (2) 快照树包含总线队列（BUS_SNAPSHOT_ID）；
    (3) stats 暴露 trace / 背压信号；
    (4) 观测账本条目只保留小状态原文、大状态摘要，防止常驻内存随运行时长膨胀。
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._deliver_lock = threading.RLock()

    def __getstate__(self) -> dict[str, Any]:
        d = self.__dict__.copy(); d.pop("_deliver_lock", None); return d

    def __setstate__(self, d: dict[str, Any]) -> None:
        self.__dict__.update(d); self._deliver_lock = threading.RLock()

    def _remember(self, bucket: list[dict[str, Any]], item: dict[str, Any]) -> None:
        super()._remember(bucket, _trace_item(item))

    def deliver(self) -> int:
        # 与 HTTP/设计器派发线程共享同一引擎：投递批次消费流（next_batch 会 drain 全部流）必须串行，
        # 否则后台 tick 线程可能抢走 designer.render.frames 等输出帧或重复投递同一批事件。
        with self._deliver_lock:
            _TRACE_SUMMARY_CACHE.clear()
            try:
                return self._deliver_once()
            finally:
                _TRACE_SUMMARY_CACHE.clear()

    def _deliver_once(self) -> int:
        from ..core.observer import record_op, finalize_batch
        batch = self.bus.next_batch()
        routed, batch_ids = 0, {e.get("id") for _, e in batch}
        for stream_name, event in batch:
            for body_id in tuple(self.bus.subscribers(stream_name)):
                if body_id not in self.bodies:
                    raise KeyError(f"订阅者未注册统一体: {body_id}")
                body = self.bodies[body_id]
                count = self.counters.setdefault(body_id, {"in": 0, "out": 0})
                count["in"] += 1
                import copy as _copy, time as _time
                prev_state = _copy.deepcopy(body.state)
                _t0 = _time.perf_counter()
                state, out = body.fn(body, event, self)
                elapsed_ms = round((_time.perf_counter() - _t0) * 1000.0, 4)
                state, out = self.observer.transition(self, body_id, body, event, prev_state, state, out)
                body.state = state
                observed_outputs = []
                for out_item in out:
                    out_stream = out_item.get("stream", "")
                    if not out_stream:
                        raise ValueError(f"{body_id} 产出事件缺 stream")
                    env = self._envelope(out_item.get("category", "Event"), out_item.get("kind", "Event"), body_id, out_item.get("payload", {}), self.clock(), out_item.get("meta", {}))
                    signal = self.publish(out_stream, env)
                    # 观测账本引用事件实际入队的那份 payload（与 event_trace 同一对象），
                    # 便于一次投递内复用截断摘要且避免额外持有旧的业务 payload 引用。
                    observed_outputs.append({"id": env["id"], "seq": env["seq"], "stream": out_stream, "kind": out_item.get("kind", "Event"), "payload": env["payload"]})
                    if signal != "ok":
                        count[signal] = count.get(signal, 0) + 1
                        continue
                    count["out"] += 1
                    self._remember(self.deliveries, {"from": body_id, "stream": out_stream, "kind": out_item.get("kind", "Event")})
                record_op(self, event, stream_name, body_id, prev_state, state, observed_outputs, elapsed_ms)
                routed += 1
        finalize_batch(self, batch_ids)
        return routed

    def snapshot(self) -> list[dict[str, Any]]:
        out = super().snapshot()
        bus_bytes = json.dumps(self.bus.snapshot_state(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        out.append(self.snapshots.put(BUS_SNAPSHOT_ID, bus_bytes.encode("utf-8"), "1.0.0"))
        return out

    def restore(self) -> dict[str, Any]:
        planned = self._decode_body_snapshots()
        if BUS_SNAPSHOT_ID in self.snapshots.ids():
            raw = self.snapshots.get(BUS_SNAPSHOT_ID)
            try:
                bus_state = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ValueError("总线快照解码失败") from exc
            self.bus.restore_state(bus_state)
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

    def stats(self) -> dict[str, Any]:
        result = super().stats()
        result["trace"] = list(self.trace)
        result["backpressure_signals"] = [t for t in self.trace if t.get("kind") == "backpressure"]
        return result


class ObservableTimerHeap(TimerHeap):
    """不修改 `engine/timer.py`：只读暴露运行中定时（B 单 UI 可视化依赖）。"""

    def stats(self) -> dict[str, Any]:
        result = super().stats()
        result["running"] = [(i[2], i[3], i[0]) for i in self._heap]
        return result
