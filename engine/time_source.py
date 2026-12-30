"""时间源适配器：回测（事件时间）与实盘（墙钟）仅适配器不同。

引擎只调用 ``clock.now()``；两种时间源的接口保持一致，差异全部收敛在本文件。
"""

from __future__ import annotations

import time


class BacktestClock:
    """回测时钟：时间由测试/回放显式推进，不读取墙钟。"""

    def __init__(self, start: float = 0.0):
        self._now = float(start)

    def now(self) -> float:
        """当前事件时间。"""
        return self._now

    def advance(self, dt: float) -> float:
        """按事件时间前进 dt 秒，返回新的当前时间。"""
        self._now += float(dt)
        return self._now

    def set_time(self, t: float) -> float:
        """直接设定事件时间（回放定位），返回新的当前时间。"""
        self._now = float(t)
        return self._now


class LiveClock:
    """实盘时钟：直接返回墙钟时间，不接受人为推进。"""

    def __init__(self):
        pass

    def now(self) -> float:
        """当前墙钟时间。"""
        return time.time()

    def advance(self, dt: float) -> float:
        """实盘时间不可推进，返回当前墙钟时间（保持接口一致）。"""
        return self.now()

    def set_time(self, t: float) -> float:
        """实盘时间不可回拨，返回当前墙钟时间（保持接口一致）。"""
        return self.now()
