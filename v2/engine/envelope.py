"""引擎 · 事件信封（I4，8 字段）。

所有事件共用外壳；类别五类正交：Command / Event / State / Timer / Control（v0.7 F-EVT-02）。
"""
from __future__ import annotations

import copy
import itertools
import math
import threading
from dataclasses import dataclass, field
from typing import Any

CATEGORIES: tuple[str, ...] = ("Command", "Event", "State", "Timer", "Control")


class FrozenDict(dict):
    """构造后不可变字典（I4：payload 一经构造不可修改）。仍是 dict，可 JSON 序列化。"""
    def _deny(self, *args: Any, **kwargs: Any) -> Any:
        raise TypeError("事件 payload/meta 不可变：构造后禁止修改")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = _deny
    __ior__ = _deny

    def __deepcopy__(self, memo: dict[int, Any]) -> "FrozenDict":
        return self


class FrozenList(list):
    """构造后不可变列表。"""
    def _deny(self, *args: Any, **kwargs: Any) -> Any:
        raise TypeError("事件 payload 不可变：构造后禁止修改")

    __setitem__ = __delitem__ = append = extend = insert = pop = remove = clear = reverse = sort = _deny
    __iadd__ = __imul__ = _deny

    def __deepcopy__(self, memo: dict[int, Any]) -> "FrozenList":
        return self


_FREEZE_LOCK = threading.RLock()


def _snapshot_dict(value: dict[Any, Any]) -> dict[Any, Any]:
    """原子浅拷贝快照：C 层 dict.copy 在 GIL 下一次性完成，避免直接迭代被并发改写。"""
    with _FREEZE_LOCK:
        return dict.copy(value)


def _snapshot_list(value: list[Any]) -> list[Any]:
    with _FREEZE_LOCK:
        return list.copy(value)


def freeze(value: Any) -> Any:
    if isinstance(value, FrozenDict) or isinstance(value, FrozenList):
        return value
    if isinstance(value, dict):
        # 先复制再递归冻结：并发线程改写原字典时不会触发 dictionary changed size during iteration。
        snapshot = _snapshot_dict(value)
        return FrozenDict({str(k): freeze(v) for k, v in snapshot.items()})
    if isinstance(value, list):
        snapshot = _snapshot_list(value)
        return FrozenList(freeze(v) for v in snapshot)
    if isinstance(value, tuple):
        return tuple(freeze(v) for v in value)
    return copy.deepcopy(value)


def thaw(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: thaw(v) for k, v in value.items()}
    if isinstance(value, list):
        return [thaw(v) for v in value]
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return copy.deepcopy(value)


@dataclass(frozen=True, slots=True)
class Envelope:
    id: str
    ts: float
    seq: int
    category: str
    kind: str
    subject: str
    payload: Any = field(default_factory=FrozenDict)
    meta: Any = field(default_factory=FrozenDict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", freeze(self.payload))
        object.__setattr__(self, "meta", freeze(self.meta))

    def as_dict(self) -> dict[str, Any]:
        """返回事件副本（修改副本不影响原事件；原事件本身不可变）。"""
        return {
            "id": self.id,
            "ts": self.ts,
            "seq": self.seq,
            "category": self.category,
            "kind": self.kind,
            "subject": self.subject,
            "payload": thaw(self.payload),
            "meta": thaw(self.meta),
        }


class EnvelopeFactory:
    """生成确定性信封：seq 单调递增，id = 类别:序号。"""

    def __init__(self) -> None:
        self._seq = itertools.count(1)

    def make(
        self,
        category: str,
        kind: str,
        subject: str,
        payload: dict[str, Any] | None = None,
        ts: float = 0.0,
        meta: dict[str, Any] | None = None,
    ) -> Envelope:
        if category not in CATEGORIES:
            raise ValueError(f"非法事件类别: {category}")
        if not isinstance(kind, str) or not kind or not isinstance(subject, str) or not subject:
            raise ValueError("事件 kind/subject 必须是非空字符串")
        if isinstance(ts, bool) or not isinstance(ts, (int, float)) or not math.isfinite(float(ts)):
            raise ValueError(f"非法事件时间戳: {ts!r}")
        if payload is not None and not isinstance(payload, dict):
            raise TypeError(f"事件 payload 必须是字典: {type(payload).__name__}")
        if meta is not None and not isinstance(meta, dict):
            raise TypeError(f"事件 meta 必须是字典: {type(meta).__name__}")
        seq = next(self._seq)
        return Envelope(
            id=f"{category}:{seq}",
            ts=float(ts),
            seq=seq,
            category=category,
            kind=kind,
            subject=subject,
            payload=freeze(payload) if payload is not None else FrozenDict(),
            meta=freeze(meta) if meta is not None else FrozenDict(),
        )
