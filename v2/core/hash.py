"""确定性哈希：字节级、跨平台一致（v24.0 §8 增量 diff 与 R12 的基底）。"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical(value: Any) -> bytes:
    """把任意可 JSON 化的值转成规范化字节（sorted keys，无多余空白）。"""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    return sha256_bytes(canonical(value))


def short(value: Any, n: int = 12) -> str:
    return digest(value)[:n]
