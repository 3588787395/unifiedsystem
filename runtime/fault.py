"""运行中故障注入与失败隔离（E3）：健康台账 + 守卫统一体。

规则（R4）：
- 单次失败：状态不变、产出丢弃（返回 (state, [])），引擎继续投递；
- 连续失败达到阈值（默认 3 次）→ 隔离（quarantined，粘性），
  后续调用直接返回 (state, []) 不再执行内层体；
- 超时判定在体完成后用墙钟测量（无看门狗线程）；
- 只包裹声明故障的叶子统一体；复合体与未声明者原样返回。
"""

from __future__ import annotations

import threading
import time

from sdk.composite import CompositeBody

QUARANTINE_THRESHOLD = 3
DEFAULT_DEADLINE_MS = 30.0


class HealthLedger:
    """健康台账：按统一体记录健康状态（线程安全，供只读旁路读取）。"""

    def __init__(self):
        self._lock = threading.Lock()
        self._entries: dict[str, dict] = {}

    def register(self, body_id: str, status: str = "healthy") -> None:
        """登记统一体（装配期），缺省健康。"""
        with self._lock:
            self._entries[str(body_id)] = {
                "status": str(status),
                "failures": 0,
                "last_error": "",
                "last_ms": 0.0,
            }

    def record(self, body_id: str, status: str, last_error: str = "",
               last_ms: float = 0.0, failures: int | None = None) -> dict:
        """记录一次健康判定；failures 显式传入（None 时 healthy 归零、其余保留）。"""
        with self._lock:
            entry = self._entries.setdefault(
                str(body_id),
                {"status": "healthy", "failures": 0, "last_error": "", "last_ms": 0.0},
            )
            entry["status"] = str(status)
            entry["last_error"] = str(last_error)
            entry["last_ms"] = float(last_ms)
            if failures is not None:
                entry["failures"] = int(failures)
            elif str(status) == "healthy":
                entry["failures"] = 0
            return dict(entry)

    def entry(self, body_id: str) -> dict:
        """单统一体健康条目（未登记视为健康）。"""
        with self._lock:
            data = self._entries.get(str(body_id))
            if data is None:
                return {"status": "healthy", "failures": 0, "last_error": "", "last_ms": 0.0}
            return dict(data)

    def summary(self) -> dict:
        """全部条目深拷贝（遥测/图谱用）。"""
        with self._lock:
            return {key: dict(value) for key, value in self._entries.items()}


class GuardedBody:
    """守卫统一体：代理内层体，注入故障并按 R4 处理失败/超时/隔离。"""

    def __init__(self, inner, fault: dict, ledger: HealthLedger):
        self.inner = inner
        self.fault = dict(fault or {})
        self.ledger = ledger
        self.failures = 0
        self.quarantined = False
        self.deadline_ms = float(self.fault.get("deadline_ms", DEFAULT_DEADLINE_MS))
        self.ledger.register(inner.id)

    def __getattr__(self, name):
        return getattr(self.inner, name)

    @property
    def state(self):
        return self.inner.state

    @state.setter
    def state(self, value):
        self.inner.state = value

    def _fail(self, error: str) -> None:
        """失败计数；达到阈值转隔离（粘性），台账同步。"""
        self.failures += 1
        if self.failures >= QUARANTINE_THRESHOLD:
            self.quarantined = True
            self.ledger.record(self.inner.id, "quarantined", error, 0.0, self.failures)
        else:
            self.ledger.record(self.inner.id, "failed", error, 0.0, self.failures)

    def fn(self, state, events):
        """调用内层体；失败/超时按 R4 丢弃产出并保持状态不变。"""
        if self.quarantined:
            # 隔离粘性：不再执行内层体，保留首次隔离原因与失败计数
            entry = self.ledger.entry(self.inner.id)
            self.ledger.record(
                self.inner.id, "quarantined", entry["last_error"], 0.0, self.failures
            )
            return (state, [])
        ftype = str(self.fault.get("type") or "raise")
        if ftype == "raise":
            self._fail("注入异常: %s" % self.fault.get("message", "fault"))
            return (state, [])
        start = time.perf_counter()
        try:
            if ftype == "sleep":
                time.sleep(float(self.fault.get("seconds", 0.05)))
            outputs = self.inner.fn(state, events)
        except Exception as exc:  # 内层体异常同样计入失败
            self._fail("%s: %s" % (type(exc).__name__, exc))
            return (state, [])
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        if elapsed_ms > self.deadline_ms:
            self._fail("超时 %.1fms > %.1fms" % (elapsed_ms, self.deadline_ms))
            return (state, [])
        self.failures = 0
        self.ledger.record(self.inner.id, "healthy", "", elapsed_ms)
        return outputs


def guard_body(body, faults: dict, ledger: HealthLedger):
    """按声明包裹叶子统一体；复合体与未声明故障者原样返回。"""
    if isinstance(body, CompositeBody):
        return body
    fault = (faults or {}).get(body.id)
    if not fault:
        return body
    return GuardedBody(body, fault, ledger)
