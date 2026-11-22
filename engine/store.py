"""状态存储：按统一体 id 存取序列化字节，引擎不解析内容。"""

from __future__ import annotations

import hashlib


class StateStore:
    """字节级状态快照存储。"""

    def __init__(self):
        self._data: dict[str, bytes] = {}

    def put(self, body_id: str, data: bytes) -> None:
        """写入某统一体的状态字节。"""
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("状态必须是字节: %s" % body_id)
        self._data[body_id] = bytes(data)

    def get(self, body_id: str) -> bytes | None:
        """读取某统一体的状态字节，不存在返回 None。"""
        return self._data.get(body_id)

    def ids(self) -> list[str]:
        """已存储的统一体 id 列表，按字典序。"""
        return sorted(self._data)

    def total_bytes(self) -> int:
        """全部快照字节总数。"""
        return sum(len(data) for data in self._data.values())

    def digest(self) -> str:
        """按 id 排序后对 id + NUL + data 做 sha256，用于重放逐字节比较。"""
        hasher = hashlib.sha256()
        for body_id in self.ids():
            hasher.update(body_id.encode("utf-8"))
            hasher.update(b"\0")
            hasher.update(self._data[body_id])
        return hasher.hexdigest()
