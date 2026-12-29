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
        self._hierarchy: dict[str, dict[str, Any]] = {}

    def set_hierarchy(self, rows: Iterable[dict[str, Any]]) -> None:
        """登记运行单元父子关系（折叠子体非独立槽，不应出现在运行层级中）。"""
        hierarchy: dict[str, dict[str, Any]] = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                continue
            if row.get("folded") or row.get("eliminated"):
                continue
            children = [c for c in (row.get("children") or []) if isinstance(c, str)]
            hierarchy[row["id"]] = {"parent": row.get("parent"), "children": children}
        self._hierarchy = hierarchy

    def put(self, body_id: str, state_bytes: bytes, version: str, *,
            parent: str | None = None, children: list[str] | None = None) -> dict[str, Any]:
        if not isinstance(body_id, str) or not body_id:
            raise ValueError(f"快照 body_id 必须是非空字符串: {body_id!r}")
        if not isinstance(version, str) or not version:
            raise ValueError(f"快照 version 必须是非空字符串: {version!r}")
        if not isinstance(state_bytes, (bytes, bytearray)):
            raise TypeError(f"快照内容必须是 bytes/bytearray: {type(state_bytes).__name__}")
        raw = bytes(state_bytes)
        h = self._hierarchy.get(body_id, {})
        if parent is None:
            parent = h.get("parent")
        if children is None:
            children = list(h.get("children") or [])
        if parent is not None and (not isinstance(parent, str) or not parent):
            raise ValueError(f"快照 parent 必须是非空字符串: {parent!r}")
        if not isinstance(children, list) or any(not isinstance(c, str) or not c for c in children):
            raise ValueError("快照 children 必须是字符串数组")
        slot = {"body_id": body_id, "version": version, "hash": sha256_bytes(raw), "bytes": raw,
                "parent": parent, "children": list(children)}
        self._slots[body_id] = slot
        return {"body_id": body_id, "version": version, "hash": slot["hash"], "size": len(state_bytes),
                "parent": parent, "children": list(children)}

    def get(self, body_id: str) -> bytes:
        slot = self._slots[body_id]
        data: bytes = slot["bytes"]
        if sha256_bytes(data) != slot["hash"]:
            raise ValueError(f"快照校验失败: {body_id}")
        return bytes(data)

    def meta(self, body_id: str) -> dict[str, Any]:
        slot = self._slots[body_id]
        return {"body_id": body_id, "version": slot["version"], "hash": slot["hash"],
                "parent": slot.get("parent"), "children": list(slot.get("children") or [])}

    def ids(self) -> list[str]:
        return sorted(self._slots)

    def tree_digest(self) -> str:
        """整棵快照树的确定性摘要（回放比对用）。"""
        return sha256_bytes(canonical([self.meta(i) for i in self.ids()]))

    def validate_tree(self, required: Iterable[str] | None = None) -> None:
        """S5 树形校验：父/子槽必须存在且一致，不得成环，无缺失子体快照。"""
        ids = set(self._slots)
        req = set(required) if required is not None else set()
        missing = sorted(req - ids)
        if missing:
            raise KeyError(f"缺少统一体快照: {missing}（S3）")
        for body_id, slot in self._slots.items():
            parent = slot.get("parent")
            if parent is not None:
                if parent not in ids:
                    raise ValueError(f"快照父体缺失: {body_id}.parent={parent}（S5）")
                if body_id not in (self._slots[parent].get("children") or []):
                    raise ValueError(f"快照父子清单不一致: {parent} 未列出 {body_id}（S5）")
            for child in slot.get("children") or []:
                if child not in ids:
                    raise ValueError(f"快照子体缺失: {body_id}.children 缺少 {child}（S5）")
                if self._slots[child].get("parent") != body_id:
                    raise ValueError(f"快照子体父指针不一致: {child}.parent != {body_id}（S5）")
        # 环检测
        for start in ids:
            seen: set[str] = set()
            cur: str | None = start
            while cur is not None:
                if cur in seen:
                    raise ValueError(f"快照树出现环: {start}（S5）")
                seen.add(cur)
                cur = self._slots[cur].get("parent")
        for body_id, row in self._hierarchy.items():
            if body_id in ids:
                for child in row.get("children") or []:
                    if child in req and child not in ids:
                        raise ValueError(f"快照树缺少子体快照: {child}（S5）")

    def tree(self) -> list[dict[str, Any]]:
        """返回确定性树形清单（父在前，子按 id 排序）。"""
        self.validate_tree()
        children: dict[str | None, list[str]] = {}
        for body_id, slot in self._slots.items():
            parent = slot.get("parent")
            if parent is not None and parent not in self._slots:
                parent = None
            children.setdefault(parent, []).append(body_id)
        out: list[dict[str, Any]] = []

        def visit(body_id: str, depth: int) -> None:
            slot = self._slots[body_id]
            out.append({"body_id": body_id, "parent": slot.get("parent"), "depth": depth,
                        "children": sorted(children.get(body_id, [])),
                        "version": slot["version"], "hash": slot["hash"]})
            for child in sorted(children.get(body_id, [])):
                visit(child, depth + 1)

        for root in sorted(children.get(None, [])):
            visit(root, 0)
        if len(out) != len(self._slots):
            raise ValueError("快照树存在环或孤儿槽（S5）")
        return out

    def dump(self, directory: str | Any) -> dict[str, Any]:
        """S4 持久化落盘：每槽 bytes 文件 + manifest.json（含版本/哈希/树形关系）。"""
        from pathlib import Path
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        manifest_rows = []
        for body_id in sorted(self._slots):
            slot = self._slots[body_id]
            filename = body_id.replace("/", "__").replace("\\", "__") + ".bin"
            (root / filename).write_bytes(slot["bytes"])
            manifest_rows.append({
                "body_id": body_id, "file": filename, "version": slot["version"],
                "hash": slot["hash"], "parent": slot.get("parent"),
                "children": list(slot.get("children") or []),
            })
        manifest = {"schema": "snapshot-tree/1", "slots": manifest_rows}
        (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True), encoding="utf-8")
        return {"ok": True, "path": str(root), "bodies": len(manifest_rows)}

    @classmethod
    def load(cls, directory: str | Any) -> "SnapshotStore":
        from pathlib import Path
        root = Path(directory)
        raw = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        if raw.get("schema") != "snapshot-tree/1":
            raise ValueError("快照清单 schema 非法")
        store = cls()
        for row in raw.get("slots") or []:
            data = (root / row["file"]).read_bytes()
            if sha256_bytes(data) != row["hash"]:
                raise ValueError(f"持久快照哈希不符: {row['body_id']}")
            store.put(row["body_id"], data, row["version"], parent=row.get("parent"),
                      children=row.get("children") or [])
        store.validate_tree()
        return store

    def restore_all(self, bodies: Iterable[Any]) -> dict[str, Any]:
        """字节级恢复全部统一体：委托各 body.restore_bytes，不在引擎边界 json 解码。"""
        bodies = list(bodies)
        self.validate_tree([b.id for b in bodies])
        planned = {b.id: self.get(b.id) for b in bodies}
        out: dict[str, Any] = {}
        for body in bodies:
            raw = planned[body.id]
            if hasattr(body, "restore_bytes"):
                out[body.id] = body.restore_bytes(raw)
            else:
                raise TypeError(f"统一体 {body.id} 缺少 restore_bytes，拒绝在引擎边界解析字节")
        return out
