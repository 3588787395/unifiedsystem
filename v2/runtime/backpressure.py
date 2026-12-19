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

import json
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
        name = contract["name"]
        capacity = int(contract.get("capacity", 1024))
        stream = BackpressureStream(
            name=name,
            schema=contract.get("schema", "json"),
            payload=contract.get("payloadSemantics", "snapshot"),
            backpressure=contract.get("backpressure", "block"),
            capacity=capacity,
        )
        stream.pending_capacity = int(contract.get("pendingCapacity", capacity))
        self.streams[name] = stream
        return stream

    def subscribe(self, body_id: str, stream_name: str, backpressure: str | None = None) -> None:
        if stream_name not in self.streams:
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

    def restore_state(self, state: dict[str, Any]) -> None:
        for name, row in (state.get("streams") or {}).items():
            stream = self.streams.get(name)
            if stream is None:
                continue
            stream.buffer = deque(row.get("buffer") or ())
            stream.pending_block = deque(row.get("pending_block") or ())
            stream.sent = int(row.get("sent", 0))
            stream.dropped = int(row.get("dropped", 0))
            stream.blocked = int(row.get("blocked", 0))
            stream.promoted = int(row.get("promoted", 0))
            stream.overflow = int(row.get("overflow", 0))
            stream.pushed = int(row.get("pushed", 0))
            stream.backpressure_hits = int(row.get("backpressure_hits", 0))
        subs = state.get("subscriptions") or {}
        if subs:
            self.subscriptions = {k: list(v) for k, v in subs.items()}
        self.delivered = int(state.get("delivered", 0))
        self.backpressure = dict(state.get("backpressure") or {})


class BackpressureEngine(Engine):
    """不修改 `engine/engine.py`：在运行时子类里追加
    (1) out 只记真实进队列的投递，block/drop 另计；
    (2) 快照树包含总线队列（BUS_SNAPSHOT_ID）；
    (3) stats 暴露 trace / 背压信号。
    """

    def deliver(self) -> int:
        batch = self.bus.next_batch()
        routed = 0
        for stream_name, event in batch:
            for body_id in self.bus.subscribers(stream_name):
                body = self.bodies[body_id]
                count = self.counters.setdefault(body_id, {"in": 0, "out": 0})
                count["in"] += 1
                state, out = body.fn(body, event, self)
                body.state = state
                for out_item in out:
                    out_stream = out_item.get("stream", "")
                    if not out_stream:
                        raise ValueError(f"{body_id} 产出事件缺 stream")
                    signal = self.publish(
                        out_stream,
                        self._envelope(out_item.get("category", "Event"), out_item.get("kind", "Event"), body_id, out_item.get("payload", {}), self.clock(), out_item.get("meta", {})),
                    )
                    if signal != "ok":
                        count[signal] = count.get(signal, 0) + 1
                        continue
                    count["out"] += 1
                    self.deliveries.append({"from": body_id, "stream": out_stream, "kind": out_item.get("kind", "Event")})
                routed += 1
        return routed

    def snapshot(self) -> list[dict[str, Any]]:
        out = super().snapshot()
        bus_bytes = json.dumps(self.bus.snapshot_state(), sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        out.append(self.snapshots.put(BUS_SNAPSHOT_ID, bus_bytes.encode("utf-8"), "1.0.0"))
        return out

    def restore(self) -> dict[str, Any]:
        restored = super().restore()
        if BUS_SNAPSHOT_ID in self.snapshots.ids():
            self.bus.restore_state(json.loads(self.snapshots.get(BUS_SNAPSHOT_ID).decode("utf-8")))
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
