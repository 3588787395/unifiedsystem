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
        self.delivered = 0
        self.backpressure: dict[str, int] = {}

    # ---- 流 ----
    def declare(self, contract: dict[str, Any]) -> Stream:
        if not isinstance(contract, dict):
            raise TypeError("流契约必须是字典")
        name = contract["name"]
        raw_capacity = contract.get("capacity", 1024)
        if isinstance(raw_capacity, bool) or not isinstance(raw_capacity, int) or raw_capacity <= 0:
            raise ValueError(f"流 capacity 必须是正整数: {raw_capacity!r}")
        stream = Stream(
            name=name,
            schema=contract.get("schema", "json"),
            payload=contract.get("payloadSemantics", "snapshot"),
            backpressure=contract.get("backpressure", "block"),
            capacity=raw_capacity,
        )
        self.streams[name] = stream
        return stream

    def declared(self, name: str) -> bool:
        return name in self.streams

    # ---- 订阅 ----
    def subscribe(self, body_id: str, stream_name: str) -> None:
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"订阅 body_id 必须是非空字符串: {body_id!r}")
        if not isinstance(stream_name, str) or stream_name not in self.streams:
            raise KeyError(f"订阅未声明流: {stream_name}")
        self.subscriptions.setdefault(stream_name, [])
        if body_id not in self.subscriptions[stream_name]:
            self.subscriptions[stream_name].append(body_id)

    def subscribers(self, stream_name: str) -> list[str]:
        return self.subscriptions.get(stream_name, [])

    def unsubscribe(self, body_id: str) -> int:
        """移除某统一体在全部流上的订阅（幂等；公开生命周期 API）。"""
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"取消订阅 body_id 必须是非空字符串: {body_id!r}")
        removed = 0
        for subs in self.subscriptions.values():
            while body_id in subs:
                subs.remove(body_id)
                removed += 1
        return removed

    # ---- 投递 ----
    def publish(self, stream_name: str, event: dict[str, Any]) -> str:
        if not isinstance(stream_name, str) or stream_name not in self.streams:
            raise KeyError(f"发布未声明流: {stream_name}")
        signal = self.streams[stream_name].push(event)
        if signal != "ok":
            self.backpressure[stream_name] = self.backpressure.get(stream_name, 0) + 1
        return signal

    def next_batch(self) -> list[tuple[str, dict[str, Any]]]:
        batch: list[tuple[str, dict[str, Any]]] = []
        for name, stream in self.streams.items():
            for event in stream.drain():
                batch.append((name, event))
        self.delivered += len(batch)
        return batch

    def walk(self, fn: Callable[[str, dict[str, Any]], None]) -> None:
        for name, stream in self.streams.items():
            for event in list(stream.buffer):
                fn(name, event)

    def stats(self) -> dict[str, Any]:
        return {
            name: {"sent": s.sent, "dropped": s.dropped, "backpressure": s.backpressure_hits, "queued": len(s.buffer)}
            for name, s in self.streams.items()
        }

    def snapshot_state(self) -> dict[str, Any]:
        """流的业务缓冲不属于快照（定时器堆与流队列都不快照）。"""
        return {"streams": list(self.streams), "subscriptions": {k: list(v) for k, v in self.subscriptions.items()}}

    def restore_state(self, state: dict[str, Any]) -> None:
        return None


def route(bus: Bus, events: Iterable[tuple[str, dict[str, Any]]]) -> list[str]:
    """把一个批次按订阅表展开成 (stream, subscriber) 列表。"""
    out: list[str] = []
    for stream_name, _event in events:
        for sub in bus.subscribers(stream_name):
            out.append(f"{stream_name}->{sub}")
    return out
