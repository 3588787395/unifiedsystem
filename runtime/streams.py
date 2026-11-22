"""可替换流实现（E1/E2）：链路、传输流与跨进程总线。

引擎流语义完全继承 engine/bus.StreamQueue，本模块只做「运输」：
- Link：str 负载的最小传输协议（内存 / 进程管道两种实现）；
- TransportStream：继承内存流，在收发两端挂链路——
  * 出站（send_link）：本方接受的产出按 event_dumps 序列化外送；
    A 侧拒收即不外送（R2 降级：出站容量由生产方分区裁决）；
  * 到达（recv_link）：pump 把对端事件泵入本地队列，队列满则
    拒收并计背压（R2：到达容量由消费方分区裁决）；
  * 回环（loop_link）：单进程内 push→send、pump→recv 全程经过
    序列化往返，与内存流逐字节等价（E1 字节等价校验用）；
- XProcBus：EventBus 子类；loopback=True 时全部流走回环链路，
  普通模式与 EventBus 行为一致（仅流类型不同）。
"""

from __future__ import annotations

from dataclasses import replace

from engine.bus import BUFFER_LATEST, EventBus, StreamQueue
from engine.envelope import event_dumps, event_loads


class MemoryLink:
    """进程内回环链路：str 负载 FIFO。"""

    def __init__(self):
        self._inbox: list[str] = []
        self._closed = False

    def send(self, payload: str) -> None:
        """入环（同进程同线程使用，不加锁）。"""
        if self._closed:
            raise RuntimeError("链路已关闭")
        self._inbox.append(str(payload))

    def recv_all(self) -> list[str]:
        """取出并清空全部在途负载。"""
        out = self._inbox
        self._inbox = []
        return out

    def pending(self) -> int:
        """在途负载数（回环容量判定用）。"""
        return len(self._inbox)

    def take_first(self) -> str | None:
        """取走最旧负载（Latest 覆盖语义用）。"""
        if not self._inbox:
            return None
        return self._inbox.pop(0)

    def close(self) -> None:
        self._closed = True


class PipeLink:
    """multiprocessing 管道链路：str 负载按 UTF-8 字节往返。"""

    def __init__(self, conn):
        self.conn = conn

    def send(self, payload: str) -> None:
        """外送负载；对端已关闭时静默丢弃（分区降级，R2）。"""
        try:
            if self.conn.closed:
                return
            self.conn.send_bytes(str(payload).encode("utf-8"))
        except (BrokenPipeError, OSError):
            pass

    def recv_all(self) -> list[str]:
        """取走当前可读的全部完整负载。"""
        out: list[str] = []
        while True:
            try:
                if not self.conn.poll(0):
                    break
                payload = self.conn.recv_bytes()
            except (EOFError, OSError):
                break
            out.append(payload.decode("utf-8"))
        return out

    def close(self) -> None:
        """关闭管道端（幂等）。"""
        try:
            self.conn.close()
        except OSError:
            pass


class TransportStream(StreamQueue):
    """挂链路的流：运输层 + 与基类一致的缓冲/水位/背压语义。

    三种装配形态：
    - 无链路：与 StreamQueue 行为一致（xproc 分区的本地流）；
    - send_link：本方产出外送（A 出站，R2 由 A 容量裁决）；
    - recv_link / loop_link：对端事件泵入（B 到达 / E1 回环）。
    """

    def __init__(self, spec, loop_link=None, send_link=None, recv_link=None,
                 mark_from: str | None = None):
        super().__init__(spec)
        self.loop_link = loop_link
        self.send_link = send_link
        self.recv_link = recv_link
        self.mark_from = mark_from
        self.relayed = 0
        self.received = 0

    def push(self, event) -> bool:
        """入队（基类语义）；接受后经 send_link 外送，回环流走 _push_loop。"""
        if self.loop_link is not None:
            return self._push_loop(event)
        ok = super().push(event)
        if ok and self.send_link is not None:
            self.send_link.send(event_dumps(event))
            self.relayed += 1
        return ok

    def _push_loop(self, event) -> bool:
        """回环入环：与基类 push 同构，只是队列换成链路（本地不入队）。"""
        self.pushed += 1
        if event.seq >= 0 and event.seq > self._watermark:
            self._watermark = event.seq
        link = self.loop_link
        if link.pending() + len(self._queue) >= self.spec.capacity:
            if self.spec.buffer == BUFFER_LATEST:
                oldest = link.take_first()
                if oldest is None and self._queue:
                    self._queue.popleft()
                self.dropped += 1
                link.send(event_dumps(event))
                return True
            self.backpressure += 1
            return False
        link.send(event_dumps(event))
        return True

    def pump(self) -> int:
        """把链路在途负载泵入本地队列，返回泵入条数（帧首调用）。"""
        link = self.loop_link if self.loop_link is not None else self.recv_link
        if link is None:
            return 0
        moved = 0
        for payload in link.recv_all():
            event = event_loads(payload)
            if self.mark_from is not None:
                event = replace(
                    event,
                    meta={**event.meta, "via": "xproc", "from_proc": self.mark_from},
                )
            if event.seq >= 0 and event.seq > self._watermark:
                self._watermark = event.seq
            if len(self._queue) >= self.spec.capacity:
                self.backpressure += 1
                continue
            self._queue.append(event)
            moved += 1
            self.received += 1
        return moved

    def close_links(self) -> None:
        """关闭全部链路（子进程退出前调用，幂等）。"""
        for link in (self.loop_link, self.send_link, self.recv_link):
            if link is not None:
                link.close()

    def stats(self) -> dict:
        """基类统计 + 运输层计数（relayed 外送 / received 泵入）。

        回环流的 depth 计入链路在途（与基类在队口径一致，E1 等价）；
        跨进程流在途管道字节不可见（R2：容量由两端各自裁决）。
        """
        data = super().stats()
        if self.loop_link is not None:
            data["depth"] = len(self._queue) + self.loop_link.pending()
        data["relayed"] = self.relayed
        data["received"] = self.received
        return data


class XProcBus(EventBus):
    """可替换总线：流实现为 TransportStream；loopback 全流序列化回环。"""

    def __init__(self, loopback: bool = False):
        super().__init__()
        self.loopback = bool(loopback)

    def add_stream(self, spec) -> None:
        """注册流（基类校验一致）；loopback 流挂回环链路。"""
        if spec.name in self._queues:
            raise ValueError("流已存在: %s" % spec.name)
        if spec.capacity < 1:
            raise ValueError("流容量必须为正: %s" % spec.name)
        if self.loopback:
            self._queues[spec.name] = TransportStream(spec, loop_link=MemoryLink())
        else:
            self._queues[spec.name] = TransportStream(spec)

    def next_batch(self) -> dict[str, list]:
        """先泵入链路在途事件，再按注册顺序排空每条流（与基类同序）。"""
        for queue in self._queues.values():
            queue.pump()
        return {
            name: queue.drain(limit=queue.spec.capacity)
            for name, queue in self._queues.items()
        }

    def close(self) -> None:
        """关闭全部流的链路（进程退出前调用）。"""
        for queue in self._queues.values():
            queue.close_links()
