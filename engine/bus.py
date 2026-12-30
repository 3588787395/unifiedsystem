"""内存事件总线：流六元组、有界队列、背压与丢弃计数。

流本身不携带业务语义：schema 只是允许的 kind 集合，供结构校验与路由使用。
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

# 顺序语义
ORDER_FIFO = "FIFO"
ORDER_CAUSAL = "Causal"
# 缓冲语义
BUFFER_BOUNDED = "Bounded"
BUFFER_LATEST = "Latest"
# 载荷语义
SEM_SNAPSHOT = "Snapshot"
SEM_DELTA = "Delta"
SEM_COMMAND = "Command"


@dataclass
class StreamSpec:
    """流六元组：schema / key / order / buffer / semantics / capacity。"""

    name: str
    schema: frozenset
    key: str = "subject"
    order: str = ORDER_FIFO
    buffer: str = BUFFER_BOUNDED
    semantics: str = SEM_SNAPSHOT
    capacity: int = 64

    def __post_init__(self) -> None:
        self.schema = frozenset(self.schema)
        self.capacity = int(self.capacity)


class StreamQueue:
    """单个流的有界队列，满时按缓冲策略拒绝或覆盖最旧。"""

    def __init__(self, spec: StreamSpec):
        self.spec = spec
        self._queue: deque = deque()
        self.pushed = 0
        self.backpressure = 0
        self.dropped = 0
        self._watermark = -1

    def push(self, event) -> bool:
        """入队；Bounded 满则拒绝并计背压，Latest 满则覆盖最旧并计丢弃。"""
        self.pushed += 1
        if event.seq >= 0 and event.seq > self._watermark:
            self._watermark = event.seq
        if len(self._queue) >= self.spec.capacity:
            if self.spec.buffer == BUFFER_LATEST:
                self._queue.popleft()
                self.dropped += 1
                self._queue.append(event)
                return True
            self.backpressure += 1
            return False
        self._queue.append(event)
        return True

    def drain(self, limit: int | None = None) -> list:
        """按 FIFO 取出事件，默认全部取出。"""
        if limit is None:
            limit = len(self._queue)
        out = []
        while self._queue and len(out) < limit:
            out.append(self._queue.popleft())
        return out

    def watermark(self) -> int:
        """已见过的最大事件序号，-1 表示尚未入队。"""
        return self._watermark

    def peek(self) -> list:
        """当前在队事件的快照（不取出）；落盘在途事件用。"""
        return list(self._queue)

    def stats(self) -> dict:
        """流运行状态，供只读旁路读取。"""
        return {
            "stream": self.spec.name,
            "depth": len(self._queue),
            "capacity": self.spec.capacity,
            "buffer": self.spec.buffer,
            "order": self.spec.order,
            "semantics": self.spec.semantics,
            "pushed": self.pushed,
            "backpressure": self.backpressure,
            "dropped": self.dropped,
            "watermark": self._watermark,
        }


class EventBus:
    """单一总线上的一组内存流。"""

    def __init__(self):
        self._queues: dict[str, StreamQueue] = {}

    def add_stream(self, spec: StreamSpec) -> None:
        """注册流；重名或非法容量直接报错。"""
        if spec.name in self._queues:
            raise ValueError("流已存在: %s" % spec.name)
        if spec.capacity < 1:
            raise ValueError("流容量必须为正: %s" % spec.name)
        self._queues[spec.name] = StreamQueue(spec)

    def stream(self, name: str) -> StreamQueue:
        """取流队列；未注册抛 KeyError。"""
        if name not in self._queues:
            raise KeyError("流未注册: %s" % name)
        return self._queues[name]

    def peek(self, name: str) -> list:
        """按流名取在队事件快照（不取出）；未注册抛 KeyError。"""
        return self.stream(name).peek()

    def streams(self) -> list[str]:
        """返回全部流名，按注册顺序。"""
        return list(self._queues)

    def push(self, stream: str, event) -> bool:
        """向指定流推入一个事件，返回是否被接受。"""
        return self.stream(stream).push(event)

    def push_all(self, stream: str, events) -> int:
        """批量推入，返回被拒绝（计入背压）的事件数量。"""
        queue = self.stream(stream)
        rejected = 0
        for event in events:
            if not queue.push(event):
                rejected += 1
        return rejected

    def next_batch(self) -> dict[str, list]:
        """排空每个流形成一批；单流单批不超过其容量，键按注册顺序。"""
        return {
            name: queue.drain(limit=queue.spec.capacity)
            for name, queue in self._queues.items()
        }

    def watermarks(self) -> list[dict]:
        """每条流的水位与容量统计。"""
        return [queue.stats() for queue in self._queues.values()]

    def backpressure_total(self) -> int:
        """全部流累计背压次数。"""
        return sum(queue.backpressure for queue in self._queues.values())
