"""事件信封：八字段固定、五类正交分类、确定性 JSON 序列化。"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass

# 五类正交事件分类
CATS = ("Cmd", "Evt", "St", "Tmr", "Ctrl")

# 信封恰好八个字段，顺序固定
FIELDS = ("id", "ts", "seq", "cat", "kind", "subject", "payload", "meta")


@dataclass(frozen=True)
class Event:
    """不可变事件信封。"""

    id: str
    ts: float
    seq: int
    cat: str
    kind: str
    subject: str
    payload: dict
    meta: dict


def _json_copy(value) -> dict:
    """用 JSON 往返做深拷贝，保证载荷与外部对象隔离。"""
    return json.loads(json.dumps(value, ensure_ascii=False))


def new_event(
    cat: str,
    kind: str,
    subject: str,
    payload: dict | None = None,
    meta: dict | None = None,
    ts: float = 0.0,
    seq: int = -1,
) -> Event:
    """构造事件信封；cat 非法时抛 ValueError，seq 为 -1 表示待引擎分配。"""
    if cat not in CATS:
        raise ValueError("非法事件分类: %r，必须是 %s 之一" % (cat, "/".join(CATS)))
    return Event(
        id=uuid.uuid4().hex,
        ts=float(ts),
        seq=int(seq),
        cat=cat,
        kind=str(kind),
        subject=str(subject),
        payload=_json_copy({} if payload is None else payload),
        meta=_json_copy({} if meta is None else meta),
    )


def event_to_dict(event: Event) -> dict:
    """转为普通字典，字段集合与信封严格一致。"""
    return {
        "id": event.id,
        "ts": event.ts,
        "seq": event.seq,
        "cat": event.cat,
        "kind": event.kind,
        "subject": event.subject,
        "payload": dict(event.payload),
        "meta": dict(event.meta),
    }


def event_from_dict(data: dict) -> Event:
    """从字典还原信封，缺省 payload/meta 视为空对象。"""
    cat = str(data["cat"])
    if cat not in CATS:
        raise ValueError("非法事件分类: %r" % (cat,))
    return Event(
        id=str(data["id"]),
        ts=float(data["ts"]),
        seq=int(data["seq"]),
        cat=cat,
        kind=str(data["kind"]),
        subject=str(data["subject"]),
        payload=_json_copy(data.get("payload") or {}),
        meta=_json_copy(data.get("meta") or {}),
    )


def event_dumps(event: Event) -> str:
    """确定性序列化：键排序、无多余空白、保留非 ASCII。"""
    return json.dumps(
        event_to_dict(event),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def event_loads(text: str) -> Event:
    """反序列化为事件信封。"""
    return event_from_dict(json.loads(text))
