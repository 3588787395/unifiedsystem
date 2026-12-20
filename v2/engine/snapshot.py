"""引擎 · 字节级树形快照存取（按 body_id，不解析内容）。

规则（v22.0 S1–S5）：快照含 state_bytes + version + hash；恢复时校验 hash；
复合统一体的子体各自按 body_id 独立存取。
"""
from __future__ import annotations

import json
from typing import Any, Iterable

from ..core.hash import canonical, sha256_bytes


class SnapshotStore:
    def __init__(self) -> None:
        self._slots: dict[str, dict[str, Any]] = {}

    def put(self, body_id: str, state_bytes: bytes, version: str) -> dict[str, Any]:
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"快照 body_id 必须是非空字符串: {body_id!r}")
        if not isinstance(version, str) or not version:
            raise ValueError(f"快照 version 必须是非空字符串: {version!r}")
        if not isinstance(state_bytes, (bytes, bytearray)):
            raise TypeError(f"快照内容必须是 bytes/bytearray: {type(state_bytes).__name__}")
        raw = bytes(state_bytes)
        slot = {"body_id": body_id, "version": version, "hash": sha256_bytes(raw), "bytes": raw}
        self._slots[body_id] = slot
        return {"body_id": body_id, "version": version, "hash": slot["hash"], "size": len(state_bytes)}

    def get(self, body_id: str) -> bytes:
        slot = self._slots[body_id]
        data: bytes = slot["bytes"]
        if sha256_bytes(data) != slot["hash"]:
            raise ValueError(f"快照校验失败: {body_id}")
        return bytes(data)

    def meta(self, body_id: str) -> dict[str, Any]:
        slot = self._slots[body_id]
        return {"body_id": body_id, "version": slot["version"], "hash": slot["hash"]}

    def ids(self) -> list[str]:
        return sorted(self._slots)

    def tree_digest(self) -> str:
        """整棵快照树的确定性摘要（回放比对用）。"""
        return sha256_bytes(canonical([self.meta(i) for i in self.ids()]))

    def restore_all(self, bodies: Iterable[Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for body in bodies:
            raw = self.get(body.id)
            out[body.id] = json.loads(raw.decode("utf-8"))
        return out
