"""引擎 · 事件信封（I4，8 字段）。

所有事件共用外壳；类别五类正交：Command / Event / State / Timer / Control（v0.7 F-EVT-02）。
"""
from __future__ import annotations

import itertools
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
        seq = next(self._seq)
        return Envelope(
            id=f"{category}:{seq}",
            ts=ts,
            seq=seq,
            category=category,
            kind=kind,
            subject=subject,
            payload=payload or {},
            meta=meta or {},
        )
