"""引擎 · 事件信封（I4，8 字段）。

所有事件共用外壳；类别五类正交：Command / Event / State / Timer / Control（v0.7 F-EVT-02）。
"""
from __future__ import annotations

import copy
import itertools
import math
from dataclasses import dataclass, field
from typing import Any

CATEGORIES: tuple[str, ...] = ("Command", "Event", "State", "Timer", "Control")


@dataclass(slots=True)
class Envelope:
    id: str
    ts: float
    seq: int
    category: str
    kind: str
    subject: str
    payload: dict[str, Any] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "ts": self.ts,
            "seq": self.seq,
            "category": self.category,
            "kind": self.kind,
            "subject": self.subject,
            "payload": self.payload,
            "meta": self.meta,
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
            payload=copy.deepcopy(payload) if payload is not None else {},
            meta=copy.deepcopy(meta) if meta is not None else {},
        )
