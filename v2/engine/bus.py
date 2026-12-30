"""引擎 · 流与事件总线（事件投递 + 背压传导）。

订阅表是数据；引擎不按类型分派；背压只传信号不做判断（v11.0 §3.1/§3.3）。
"""
from __future__ import annotations

from collections import deque
from typing import Any, Callable, Iterable

from .envelope import freeze


class Stream:
    """单条流的实现（可替换：内存 / 文件 / broker，阶段 0 只做内存）。"""

    __slots__ = ("name", "schema", "payload", "backpressure", "capacity", "buffer", "sent", "dropped", "backpressure_hits")

    def __init__(self, name: str, schema: str, payload: str, backpressure: str = "block", capacity: int = 1024) -> None:
        if not isinstance(name, str) or not name:
            raise ValueError("流 name 必须是非空字符串")
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
            raise ValueError(f"流 capacity 必须是正整数: {capacity!r}")
        if backpressure not in ("block", "drop", "alert"):
            raise ValueError(f"非法背压策略: {backpressure!r}")
        self.name = name
        self.schema = schema
        self.payload = payload
        self.backpressure = backpressure
        self.capacity = capacity
        self.buffer: deque[dict[str, Any]] = deque()
        self.sent = 0
        self.dropped = 0
        self.backpressure_hits = 0

    def push(self, event: dict[str, Any]) -> str:
        """投递一条事件；事件入总线即冻结复制，后续任何共享引用都不能回写（I4）。"""
        if not isinstance(event, dict):
            raise TypeError(f"事件必须是字典: {type(event).__name__}")
        self.sent += 1
        if len(self.buffer) >= self.capacity:
            self.backpressure_hits += 1
            if self.backpressure == "drop":
                self.dropped += 1
                return "drop"
            return "block"
        self.buffer.append(freeze(event))
        return "ok"

    def drain(self) -> list[dict[str, Any]]:
        out = list(self.buffer)
        self.buffer.clear()
        return out


class Bus:
    """事件总线：流表 + 订阅表（数据）+ 背压计数。"""

    def __init__(self) -> None:
        self.streams: dict[str, Stream] = {}
        self.subscriptions: dict[str, list[str]] = {}
        self.subscription_entries: dict[tuple[str, str], dict[str, Any]] = {}
        self.delivered = 0
        self.backpressure: dict[str, int] = {}
        # E1–E8 基线状态（不改变旧 Stream/BackpressureStream 类的替换边界）
        self._pending: dict[str, deque[dict[str, Any]]] = {}
        self._pending_capacity: dict[str, int] = {}
        self._seen_idem: dict[str, set[str]] = {}
        self._last_seq: dict[str, int] = {}
        self._delta_generation: dict[str, int] = {}
        self._idem_duplicates: dict[str, int] = {}
        self._order_rejections: dict[str, int] = {}
        self._resync_requests: dict[str, int] = {}

    # ---- 流 ----
    def declare(self, contract: dict[str, Any]) -> Stream:
        if not isinstance(contract, dict):
            raise TypeError("流契约必须是字典")
        name = contract["name"]
        if not isinstance(name, str) or not name:
            raise ValueError("流 name 必须是非空字符串")
        raw_capacity = contract.get("capacity", 1024)
        if isinstance(raw_capacity, bool) or not isinstance(raw_capacity, int) or raw_capacity <= 0:
            raise ValueError(f"流 capacity 必须是正整数: {raw_capacity!r}")
        payload = contract.get("payloadSemantics", "snapshot")
        if payload not in ("snapshot", "delta", "command"):
            raise ValueError(f"非法 payloadSemantics: {payload!r}")
        if payload == "delta" and not contract.get("deltaBaseline"):
            raise ValueError(f"delta 流 {name} 必须声明 deltaBaseline（E2）")
        existing = self.streams.get(name)
        if existing is not None and existing.payload != payload:
            raise ValueError(
                f"流 {name} payloadSemantics 不可运行期切换: {existing.payload!r} -> {payload!r}（E1）")
        pending_capacity = contract.get("pendingCapacity", raw_capacity)
        if isinstance(pending_capacity, bool) or not isinstance(pending_capacity, int) or pending_capacity <= 0:
            raise ValueError(f"流 pendingCapacity 必须是正整数: {pending_capacity!r}")
        stream = Stream(
            name=name,
            schema=contract.get("schema", "json"),
            payload=payload,
            backpressure=contract.get("backpressure", "block"),
            capacity=raw_capacity,
        )
        self.streams[name] = stream
        self._pending[name] = deque()
        self._pending_capacity[name] = pending_capacity
        self._seen_idem.setdefault(name, set())
        self._delta_generation.setdefault(name, 0)
        self._idem_duplicates.setdefault(name, 0)
        self._order_rejections.setdefault(name, 0)
        self._resync_requests.setdefault(name, 0)
        return stream

    def declared(self, name: str) -> bool:
        return name in self.streams

    # ---- 订阅 ----
    def subscribe(self, body_id: str, stream_name: str, backpressure: str | None = None,
                  filter: dict[str, Any] | None = None, contract: dict[str, Any] | None = None) -> None:
        """登记订阅条目：保存 filter、订阅级背压与流契约快照；违约拒绝。"""
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"订阅 body_id 必须是非空字符串: {body_id!r}")
        if not isinstance(stream_name, str) or stream_name not in self.streams:
            raise KeyError(f"订阅未声明流: {stream_name}")
        stream = self.streams[stream_name]
        if filter is not None and not isinstance(filter, dict):
            raise ValueError("订阅 filter 必须是对象或 null")
        policy = backpressure if backpressure is not None else getattr(stream, "backpressure", "block")
        if policy not in ("block", "drop", "alert"):
            raise ValueError(f"非法订阅背压策略: {policy!r}")
        stream_policy = getattr(stream, "backpressure", "block")
        if backpressure is not None and stream_policy and backpressure != stream_policy:
            raise ValueError(f"订阅背压与流契约冲突: {body_id} 声明 {backpressure!r}，流 {stream_name} 契约为 {stream_policy!r}")
        entry_contract = {
            "schema": getattr(stream, "schema", None),
            "payloadSemantics": getattr(stream, "payload", "snapshot"),
            "backpressure": stream_policy,
            "capacity": getattr(stream, "capacity", None),
        }
        if contract:
            entry_contract.update(dict(contract))
        self.subscription_entries[(stream_name, body_id)] = {
            "body_id": body_id, "stream": stream_name, "filter": (dict(filter) if filter else None),
            "backpressure": policy, "contract": entry_contract,
        }
        self.subscriptions.setdefault(stream_name, [])
        if body_id not in self.subscriptions[stream_name]:
            self.subscriptions[stream_name].append(body_id)

    def subscription_entry(self, stream_name: str, body_id: str) -> dict[str, Any] | None:
        return self.subscription_entries.get((stream_name, body_id))

    def accepts(self, stream_name: str, body_id: str, event: dict[str, Any]) -> bool:
        """运行时按订阅条目过滤：未声明 filter 则接收，字段不匹配则不投递。"""
        entry = self.subscription_entries.get((stream_name, body_id))
        if not entry:
            return True
        flt = entry.get("filter")
        if not flt:
            return True
        for key, expected in flt.items():
            cur: Any = event
            if isinstance(event, dict) and key in event:
                cur = event[key]
            else:
                for part in str(key).split("."):
                    if isinstance(cur, dict) and part in cur:
                        cur = cur[part]
                    else:
                        cur = None
                        break
            if cur != expected:
                return False
        return True

    def subscribers(self, stream_name: str) -> list[str]:
        return self.subscriptions.get(stream_name, [])

    def unsubscribe(self, body_id: str) -> int:
        """移除某统一体在全部流上的订阅（幂等；公开生命周期 API）。"""
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"取消订阅 body_id 必须是非空字符串: {body_id!r}")
        removed = 0
        for stream_name, subs in self.subscriptions.items():
            while body_id in subs:
                subs.remove(body_id)
                removed += 1
            self.subscription_entries.pop((stream_name, body_id), None)
        return removed

    # ---- 投递 ----
    @staticmethod
    def _idempotency_key(event: dict[str, Any]) -> str | None:
        meta = event.get("meta")
        if isinstance(meta, dict):
            for key in ("idempotencyKey", "idempotency_key"):
                value = meta.get(key)
                if isinstance(value, str) and value:
                    return value
        for key in ("idempotency_key", "idempotencyKey"):
            value = event.get(key)
            if isinstance(value, str) and value:
                return value
        return None

    def publish(self, stream_name: str, event: dict[str, Any]) -> str:
        if not isinstance(stream_name, str) or stream_name not in self.streams:
            raise KeyError(f"发布未声明流: {stream_name}")
        if not isinstance(event, dict):
            raise TypeError(f"事件必须是字典: {type(event).__name__}")
        stream = self.streams[stream_name]
        self._pending.setdefault(stream_name, deque())
        self._pending_capacity.setdefault(stream_name, getattr(stream, "capacity", 1024))
        self._seen_idem.setdefault(stream_name, set())
        self._delta_generation.setdefault(stream_name, 0)
        self._idem_duplicates.setdefault(stream_name, 0)
        self._order_rejections.setdefault(stream_name, 0)
        self._resync_requests.setdefault(stream_name, 0)
        # E4 幂等：重复幂等键丢弃，不重复执行 fn
        idem = self._idempotency_key(event)
        if idem is not None and idem in self._seen_idem[stream_name]:
            self._idem_duplicates[stream_name] += 1
            return "duplicate"
        # E5 顺序：同流 seq 必须严格递增
        seq = event.get("seq")
        if isinstance(seq, int) and not isinstance(seq, bool):
            last = self._last_seq.get(stream_name)
            if last is not None and seq <= last:
                self._order_rejections[stream_name] += 1
                raise ValueError(f"流 {stream_name} 事件乱序: seq={seq} <= last_seq={last}（E5）")
        # E2 delta 基线：base_generation 不匹配则拒绝应用并登记 ResyncRequest
        if stream.payload == "delta":
            payload = event.get("payload")
            base = payload.get("base_generation") if isinstance(payload, dict) else None
            current = self._delta_generation[stream_name]
            if isinstance(base, bool) or not isinstance(base, int) or base != current:
                self._resync_requests[stream_name] += 1
                return "resync"
        signal = stream.push(event)
        if signal == "block":
            # E7 背压：基线 Stream 不保留事件，总线 pending 有界保留，避免静默丢件
            if not hasattr(stream, "pending_block"):
                pending = self._pending[stream_name]
                if len(pending) < self._pending_capacity[stream_name]:
                    pending.append(freeze(event))
                else:
                    stream.dropped += 1
        if signal in ("ok", "block"):
            if idem is not None:
                self._seen_idem[stream_name].add(idem)
            if isinstance(seq, int) and not isinstance(seq, bool):
                self._last_seq[stream_name] = seq
            if stream.payload == "delta" and isinstance(event.get("payload"), dict):
                base = event["payload"].get("base_generation")
                if isinstance(base, int) and not isinstance(base, bool):
                    self._delta_generation[stream_name] = base + 1
        elif signal == "drop":
            if idem is not None:
                self._seen_idem[stream_name].add(idem)
        if signal != "ok":
            self.backpressure[stream_name] = self.backpressure.get(stream_name, 0) + 1
        return signal

    def _promote_pending(self, name: str) -> None:
        stream = self.streams[name]
        pending = self._pending.get(name)
        if not pending or hasattr(stream, "pending_block"):
            return
        while pending and len(stream.buffer) < stream.capacity:
            event = pending.popleft()
            stream.buffer.append(event)
            stream.sent += 1

    def next_batch(self) -> list[tuple[str, dict[str, Any]]]:
        batch: list[tuple[str, dict[str, Any]]] = []
        for name, stream in self.streams.items():
            self._promote_pending(name)
            for event in stream.drain():
                batch.append((name, event))
        self.delivered += len(batch)
        return batch

    def walk(self, fn: Callable[[str, dict[str, Any]], None]) -> None:
        for name, stream in self.streams.items():
            for event in list(stream.buffer):
                fn(name, event)

    def has_pending(self) -> bool:
        """总线中是否仍有待投递事件（含基线 pending）。"""
        for name, stream in self.streams.items():
            if stream.buffer:
                return True
            if getattr(stream, "pending_block", None):
                return True
            if self._pending.get(name):
                return True
        return False

    def stats(self) -> dict[str, Any]:
        return {
            name: {"sent": s.sent, "dropped": s.dropped, "backpressure": s.backpressure_hits,
                   "queued": len(s.buffer), "pending": len(self._pending.get(name, ())),
                   "duplicates": self._idem_duplicates.get(name, 0),
                   "order_rejections": self._order_rejections.get(name, 0),
                   "resync_requests": self._resync_requests.get(name, 0)}
            for name, s in self.streams.items()
        }

    def snapshot_state(self) -> dict[str, Any]:
        """基线快照登记流拓扑与总线 pending；BackpressureBus 覆写为完整账目快照。"""
        return {"streams": list(self.streams), "subscriptions": {k: list(v) for k, v in self.subscriptions.items()},
                "pending": {name: list(queue) for name, queue in self._pending.items()},
                "last_seq": dict(self._last_seq), "delta_generation": dict(self._delta_generation)}

    def restore_state(self, state: dict[str, Any]) -> None:
        return None


def route(bus: Bus, events: Iterable[tuple[str, dict[str, Any]]]) -> list[str]:
    """把一个批次按订阅表展开成 (stream, subscriber) 列表。"""
    out: list[str] = []
    for stream_name, _event in events:
        for sub in bus.subscribers(stream_name):
            out.append(f"{stream_name}->{sub}")
    return out
