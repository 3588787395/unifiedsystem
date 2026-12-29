"""引擎 · 唯一定时器堆。

契约（v22.0 T2–T7、v11.0 §3.2）：
    1. 全局只有一个堆；
    2. 触发时先算 next = now + interval，若 next <= end_time 先 push，再发布 TimerEvent；
    3. 不调用统一体 fn，不等待处理结果；
    4. 不返回 next_trigger；
    5. 堆不快照（回放靠重放 TimerEvent 或重建）。
"""
from __future__ import annotations

import heapq
import math
from typing import Any

INF = float("inf")


class TimerHeap:
    """唯一计时堆。元素: (next_ts, seq, body_id, kind, interval, end_time)。"""

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, str, str, float, float]] = []
        self._seq = 0
        self.renewals = 0
        self.fired = 0
        self.sequence: list[tuple[str, str, float]] = []
        self.rejected: list[str] = []

    # ---- 注册 ----
    @staticmethod
    def _number(value: Any) -> float | None:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        f = float(value)
        return None if math.isnan(f) else f

    def register(self, body_id: str, kind: str, interval: float, end_time: float, now: float) -> bool:
        if not isinstance(body_id, str) or not body_id or not isinstance(kind, str) or not kind:
            self.rejected.append("body_id/kind invalid")
            return False
        iv, et, nw = self._number(interval), self._number(end_time), self._number(now)
        if iv is None or not math.isfinite(iv) or iv <= 0:
            self.rejected.append(f"{body_id}:{kind} interval invalid")
            return False
        if et is None or et == float("-inf") or nw is None or not math.isfinite(nw):
            self.rejected.append(f"{body_id}:{kind} end_time/now invalid")
            return False
        if et != INF and et <= nw:
            self.rejected.append(f"{body_id}:{kind} end_time<=now")
            return False
        self._seq += 1
        heapq.heappush(self._heap, (nw + iv, self._seq, body_id, kind, iv, et))
        return True

    def unregister(self, body_id: str) -> int:
        """移除某统一体的全部定时条目并恢复堆序（幂等；公开生命周期 API）。"""
        if not isinstance(body_id, str) or not body_id:
            return 0
        before = len(self._heap)
        self._heap[:] = [item for item in self._heap if item[2] != body_id]
        removed = before - len(self._heap)
        if removed:
            heapq.heapify(self._heap)
        return removed

    def cancel(self, body_id: str, kind: str | None = None) -> int:
        """按 (body_id, kind) 取消定时条目；kind 为空时等价 unregister（幂等）。"""
        if not isinstance(body_id, str) or not body_id:
            return 0
        if kind is None:
            return self.unregister(body_id)
        if not isinstance(kind, str) or not kind:
            return 0
        before = len(self._heap)
        self._heap[:] = [item for item in self._heap if not (item[2] == body_id and item[3] == kind)]
        removed = before - len(self._heap)
        if removed:
            heapq.heapify(self._heap)
        return removed

    def update(self, body_id: str, kind: str, *, interval: float | None = None,
               end_time: float | None = None, now: float) -> bool:
        """按 (body_id, kind) 原子更新周期/截止时间；非法参数不改动堆（返回 False）。

        新下一次触发时刻 = now + interval（与 hot_update 真实的 now 时钟语义一致）；
        找不到条目或任一参数非法时整次更新失败，原条目保持不动。
        """
        if not isinstance(body_id, str) or not body_id or not isinstance(kind, str) or not kind:
            return False
        matches = [item for item in self._heap if item[2] == body_id and item[3] == kind]
        if not matches:
            return False
        old = matches[0]
        new_iv = old[4] if interval is None else self._number(interval)
        new_et = old[5] if end_time is None else self._number(end_time)
        nw = self._number(now)
        if new_iv is None or not math.isfinite(new_iv) or new_iv <= 0:
            return False
        if new_et is None or new_et == float("-inf") or nw is None or not math.isfinite(nw):
            return False
        if new_et != INF and new_et <= nw:
            return False
        # 先校验完成，再替换；失败原子性不依赖调用方
        self._heap[:] = [item for item in self._heap if not (item[2] == body_id and item[3] == kind)]
        self._seq += 1
        heapq.heappush(self._heap, (nw + new_iv, self._seq, body_id, kind, new_iv, new_et))
        heapq.heapify(self._heap)
        return True

    # ---- 触发 ----
    def earliest(self) -> float:
        return self._heap[0][0] if self._heap else INF

    def pop_min(self) -> tuple[str, str, float, float, float] | None:
        if not self._heap:
            return None
        next_ts, _seq, body_id, kind, interval, end_time = heapq.heappop(self._heap)
        return body_id, kind, next_ts, interval, end_time

    def step(self, now: float) -> dict[str, Any] | None:
        """单步：若最早触发时刻 <= now，先续订再发布。返回 TimerEvent 载荷。"""
        nw = self._number(now)
        if nw is None or not math.isfinite(nw):
            raise ValueError(f"非法定时时钟: {now!r}")
        now = nw
        if self.earliest() > now:
            return None
        popped = self.pop_min()
        assert popped is not None
        body_id, kind, _ts, interval, end_time = popped
        nxt = now + interval
        if nxt <= end_time:
            self._seq += 1
            heapq.heappush(self._heap, (nxt, self._seq, body_id, kind, interval, end_time))
            self.renewals += 1
        self.fired += 1
        self.sequence.append((body_id, kind, now))
        return {"body_id": body_id, "kind": kind, "ts": now, "interval": interval, "end_time": end_time}

    # ---- 观测（v0.7 F-OBS-08）----
    def size(self) -> int:
        return len(self._heap)

    def stats(self) -> dict[str, Any]:
        return {
            "size": self.size(),
            "earliest": self.earliest() if self._heap else None,
            "renewals": self.renewals,
            "fired": self.fired,
            "rejected": list(self.rejected),
        }

    # ---- 不快照：显式拒绝 ----
    def snapshot_state(self) -> None:
        raise RuntimeError("定时器堆不是业务状态，不快照（T7）")
