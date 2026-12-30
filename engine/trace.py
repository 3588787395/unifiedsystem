"""只读旁路记录器：环形的 E/N/O/T 观测数据，不含任何业务语义。"""

from __future__ import annotations

import copy
import threading
import time
from collections import deque

from engine.envelope import event_to_dict


class TraceRecorder:
    """线程安全的观测缓冲，供工作台轮询读取。"""

    def __init__(
        self,
        max_events: int = 400,
        max_frames: int = 200,
        max_timers: int = 200,
        max_calls: int = 10,
    ):
        self._lock = threading.Lock()
        self.events: deque = deque(maxlen=max_events)
        self.frames: deque = deque(maxlen=max_frames)
        self.timer_logs: deque = deque(maxlen=max_timers)
        self.calls: dict[str, deque] = {}
        self.subscriptions: dict[str, list] = {}
        self.snapshots: dict[str, dict] = {}
        self.switches: deque = deque(maxlen=50)
        self._event_index: dict[str, dict] = {}
        self._max_calls = max_calls

    # ---- E 类：事件 ----
    def record_event(
        self,
        event,
        status: str,
        body_ids=None,
        iteration=None,
        stream=None,
    ) -> None:
        """记录事件状态流转（排队 → 投递 → 处理），同一 id 原地更新。"""
        envelope = event_to_dict(event)
        with self._lock:
            record = self._event_index.get(event.id)
            if record is None:
                record = {
                    "id": event.id,
                    "seq": event.seq,
                    "ts": event.ts,
                    "cat": event.cat,
                    "kind": event.kind,
                    "subject": event.subject,
                    "status": status,
                    "bodies": list(body_ids or []),
                    "stream": stream,
                    "iteration": iteration,
                    "envelope": envelope,
                }
                self.events.append(record)
                self._event_index[event.id] = record
                if len(self._event_index) > self.events.maxlen * 3:
                    self._event_index = {r["id"]: r for r in self.events}
            else:
                record["status"] = status
                for body_id in body_ids or []:
                    if body_id not in record["bodies"]:
                        record["bodies"].append(body_id)
                if iteration is not None:
                    record["iteration"] = iteration

    # ---- N 类：引擎帧 ----
    def record_frame(self, frame: dict) -> None:
        """记录一次引擎迭代帧。"""
        item = dict(frame)
        item.setdefault("ts", time.time())
        with self._lock:
            self.frames.append(item)

    # ---- O 类：统一体调用 ----
    def record_call(
        self,
        body_id: str,
        input_count: int,
        in_bytes: int,
        out_bytes: int,
        outputs: int,
        elapsed_ms: float,
        iteration=None,
        received=None,
    ) -> None:
        """记录一次统一体函数调用；received 为过滤前事件数，input_count 为实际传入数。"""
        item = {
            "body_id": body_id,
            "iteration": iteration,
            "inputs": int(input_count),
            "input_count": int(input_count),
            "received": int(input_count if received is None else received),
            "in_bytes": int(in_bytes),
            "out_bytes": int(out_bytes),
            "outputs": int(outputs),
            "ms": round(float(elapsed_ms), 4),
        }
        with self._lock:
            queue = self.calls.get(body_id)
            if queue is None:
                queue = deque(maxlen=self._max_calls)
                self.calls[body_id] = queue
            queue.append(item)

    # ---- T 类：定时器 ----
    def record_timer(
        self,
        action: str,
        body_id: str,
        kind: str,
        next_ts: float,
        interval: float,
        end_time: float,
        seq: int,
        ts=None,
    ) -> None:
        """记录一条定时器日志（register/update/cancel/renew/publish/cancel_drop）。"""
        item = {
            "action": str(action),
            "body_id": str(body_id),
            "kind": str(kind),
            "next_ts": float(next_ts),
            "interval": float(interval),
            "end_time": float(end_time),
            "seq": int(seq),
            "ts": time.time() if ts is None else float(ts),
        }
        with self._lock:
            self.timer_logs.append(item)

    def timer_log(self) -> list[dict]:
        """定时器日志的只读副本（供 TimerHeap 面板与 API）。"""
        with self._lock:
            return [copy.deepcopy(item) for item in self.timer_logs]

    # ---- 图版本切换 ----
    def record_switch(self, version: str, iteration=None, staged: bool = False) -> None:
        """记录一次批次边界的图版本切换。"""
        with self._lock:
            self.switches.append(
                {
                    "version": str(version),
                    "iteration": iteration,
                    "staged": bool(staged),
                    "ts": time.time(),
                }
            )

    # ---- 快照 ----
    def record_snapshot(self, body_id: str, nbytes: int, digest: str, iteration=None) -> None:
        """记录某统一体的快照字节数与摘要。"""
        with self._lock:
            self.snapshots[body_id] = {
                "body_id": body_id,
                "bytes": int(nbytes),
                "digest": digest,
                "iteration": iteration,
            }

    def snapshot(self) -> dict:
        """返回可直接 JSON 化的只读副本。"""
        with self._lock:
            return {
                "events": [copy.deepcopy(r) for r in self.events],
                "frames": [copy.deepcopy(r) for r in self.frames],
                "calls": {
                    key: [copy.deepcopy(r) for r in queue]
                    for key, queue in self.calls.items()
                },
                "timers": [copy.deepcopy(r) for r in self.timer_logs],
                "switches": [copy.deepcopy(r) for r in self.switches],
                "subscriptions": copy.deepcopy(self.subscriptions),
                "snapshots": copy.deepcopy(self.snapshots),
            }
