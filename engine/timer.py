"""唯一定时器堆：先续订、再发布；不调用统一体、不等待处理结果。

堆键为 ``(next_ts, seq)`` 的字典序。取消采用惰性删除：条目仍留在堆中，
弹出时按 valid 集合跳过并记 ``cancel_drop``。全部公开方法由锁保护，
允许引擎线程与 HTTP 线程并发读取。
"""

from __future__ import annotations

import heapq
import threading
import time
from collections import deque
from dataclasses import dataclass

# end_time 缺省值：表示无限期注册（用大数而非 inf，保证 JSON 可序列化）
ENDLESS = 1e18


@dataclass
class TimerEntry:
    """一次定时注册的当前形态。"""

    body_id: str
    kind: str
    interval: float
    end_time: float
    next_ts: float
    seq: int


class TimerHeap:
    """唯一全局定时器堆。"""

    def __init__(self, clock=None, trace_sink=None):
        self.clock = clock
        self.trace_sink = trace_sink
        self._lock = threading.Lock()
        self._heap: list = []
        self._entries: dict[tuple[str, str], TimerEntry] = {}
        self._valid: set[int] = set()
        self._seq = 0
        self._log: deque = deque(maxlen=200)

    # ---- 内部工具 ----
    def _now(self, now=None) -> float:
        """取当前时间：显式 now 优先，其次注入的时钟，最后墙钟。"""
        if now is not None:
            return float(now)
        if self.clock is not None:
            return float(self.clock.now())
        return time.time()

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _log_action(self, action: str, entry: TimerEntry, next_ts: float) -> None:
        """记录一条定时器日志；续订日志与发布日志由此保证先后顺序。"""
        ts = self._now()
        item = {
            "action": action,
            "body_id": entry.body_id,
            "kind": entry.kind,
            "next_ts": float(next_ts),
            "interval": float(entry.interval),
            "end_time": float(entry.end_time),
            "seq": int(entry.seq),
            "ts": float(ts),
        }
        self._log.append(item)
        sink = self.trace_sink
        if sink is not None:
            sink.record_timer(
                action,
                entry.body_id,
                entry.kind,
                float(next_ts),
                float(entry.interval),
                float(entry.end_time),
                int(entry.seq),
                float(ts),
            )

    def _sorted_entries(self) -> list[TimerEntry]:
        return sorted(self._entries.values(), key=lambda e: (e.next_ts, e.seq))

    @staticmethod
    def _entry_dict(entry: TimerEntry) -> dict:
        return {
            "body": entry.body_id,
            "kind": entry.kind,
            "next": float(entry.next_ts),
            "interval": float(entry.interval),
            "end_time": float(entry.end_time),
            "seq": int(entry.seq),
        }

    def _purge_stale(self) -> None:
        """弹出并丢弃堆顶的失效条目（取消/被替换），记 cancel_drop。"""
        while self._heap and self._heap[0][2].seq not in self._valid:
            _, _, stale = heapq.heappop(self._heap)
            self._log_action("cancel_drop", stale, stale.next_ts)

    # ---- 注册 / 改周期 / 取消 ----
    def register(
        self, body_id, kind, interval, end_time=None, now=None
    ) -> TimerEntry:
        """注册定时器，首次 next_ts = now + interval；同 (body,kind) 覆盖旧注册。"""
        interval = float(interval)
        if interval <= 0:
            raise ValueError("定时器周期必须为正: %r" % (interval,))
        base = self._now(now)
        with self._lock:
            key = (str(body_id), str(kind))
            old = self._entries.get(key)
            if old is not None:
                self._valid.discard(old.seq)
            seq = self._next_seq()
            entry = TimerEntry(
                str(body_id),
                str(kind),
                interval,
                ENDLESS if end_time is None else float(end_time),
                base + interval,
                seq,
            )
            self._entries[key] = entry
            self._valid.add(seq)
            heapq.heappush(self._heap, (entry.next_ts, entry.seq, entry))
            self._log_action("register", entry, entry.next_ts)
        return entry

    def update(self, body_id, kind, interval=None, end_time=None, now=None) -> bool:
        """改周期/结束时间：以当前时间为基准重算 next_ts，并分配新 seq。"""
        with self._lock:
            key = (str(body_id), str(kind))
            old = self._entries.get(key)
            if old is None:
                return False
            new_interval = old.interval if interval is None else float(interval)
            if new_interval <= 0:
                raise ValueError("定时器周期必须为正: %r" % (new_interval,))
            new_end = old.end_time if end_time is None else float(end_time)
            base = self._now(now)
            self._valid.discard(old.seq)
            seq = self._next_seq()
            entry = TimerEntry(
                old.body_id, old.kind, new_interval, new_end, base + new_interval, seq
            )
            self._entries[key] = entry
            self._valid.add(seq)
            heapq.heappush(self._heap, (entry.next_ts, entry.seq, entry))
            self._log_action("update", entry, entry.next_ts)
        return True

    def cancel(self, body_id, kind) -> bool:
        """取消注册：从 valid 集合移除，堆中条目弹出时被惰性丢弃。"""
        with self._lock:
            key = (str(body_id), str(kind))
            old = self._entries.pop(key, None)
            if old is None:
                return False
            self._valid.discard(old.seq)
            self._log_action("cancel", old, old.next_ts)
        return True

    # ---- 读取 ----
    def peek(self) -> TimerEntry | None:
        """最早到期的有效条目。"""
        with self._lock:
            self._purge_stale()
            return self._heap[0][2] if self._heap else None

    def entries(self) -> list[dict]:
        """全部有效注册项，按 (next_ts, seq) 排序。"""
        with self._lock:
            return [self._entry_dict(e) for e in self._sorted_entries()]

    @property
    def size(self) -> int:
        """有效注册项数量。"""
        with self._lock:
            return len(self._entries)

    def snapshot_now(self) -> dict:
        """供 API 读取的完整视图：当前时间、条目、堆规模与日志。"""
        now = self._now()
        with self._lock:
            entries = [self._entry_dict(e) for e in self._sorted_entries()]
            heap_size = len(self._heap)
            fallback = [dict(item) for item in self._log]
        log = self._trace_log() or fallback
        return {
            "now": now,
            "entries": entries,
            "heap_size": heap_size,
            "log": log,
        }

    def _trace_log(self) -> list[dict]:
        """从 trace 旁路读取日志（规范要求的唯一来源）。"""
        sink = self.trace_sink
        if sink is not None and hasattr(sink, "timer_log"):
            return sink.timer_log()
        return []

    # ---- 触发 ----
    def pop_due(self, now) -> tuple[list[TimerEntry], int]:
        """弹出所有到期条目；每个条目先续订（若 next' <= end_time）再返回。"""
        now = float(now)
        due: list[TimerEntry] = []
        renewed = 0
        with self._lock:
            while self._heap and self._heap[0][0] <= now:
                _, seq, entry = heapq.heappop(self._heap)
                if seq not in self._valid:
                    self._log_action("cancel_drop", entry, entry.next_ts)
                    continue
                self._valid.discard(seq)
                key = (entry.body_id, entry.kind)
                if self._entries.get(key) is entry:
                    del self._entries[key]
                next_ts = entry.next_ts + entry.interval
                if next_ts <= entry.end_time:
                    fresh = TimerEntry(
                        entry.body_id,
                        entry.kind,
                        entry.interval,
                        entry.end_time,
                        next_ts,
                        self._next_seq(),
                    )
                    self._entries[key] = fresh
                    self._valid.add(fresh.seq)
                    heapq.heappush(self._heap, (fresh.next_ts, fresh.seq, fresh))
                    self._log_action("renew", fresh, fresh.next_ts)
                    renewed += 1
                due.append(entry)
                self._log_action("publish", entry, entry.next_ts)
        return due, renewed
