"""A1–A6 演化/版本/审计链：生命周期状态机、原子变更记录、回滚、migration 门禁、哈希链审计。"""
from __future__ import annotations

from ._fcntl_compat import fcntl
import hashlib
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .meta.lifecycle import LifecycleError, LifecycleStore as _ApiLifecycleStore

_APPEND_LOCK = threading.RLock()

STATES = ("Draft", "Validated", "Generated", "Tested", "Published", "Archived")
ALLOWED = {
    "Draft": {"Validated"},
    "Validated": {"Generated"},
    "Generated": {"Tested"},
    "Tested": {"Published"},
    "Published": {"Archived"},
    "Archived": set(),
}
RISK_LEVELS = ("low", "medium", "high")


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


class AuditChain:
    """追加式哈希链审计日志：每条记录带 prev_hash，可逐条验证是否被改/删/插。

    持久化：直接落盘 JSONL，任何新实例可从磁盘完整回溯（多角色 actor/role 随记录保存）。
    并发安全：进程内 RLock + 跨进程 fcntl.flock 独占锁覆盖“读尾哈希→算哈希→O_APPEND 写→fsync”
    整个临界区，保证并发追加不产生重号/分叉/损坏行。
    """

    def __init__(self, audit_dir: Path | str) -> None:
        self.dir = Path(audit_dir)
        self.log_path = self.dir / "audit-chain.jsonl"
        self.lock_path = self.dir / "audit-chain.lock"

    @contextmanager
    def _exclusive(self):
        self.dir.mkdir(parents=True, exist_ok=True)
        with _APPEND_LOCK:
            fd = os.open(str(self.lock_path), os.O_CREAT | os.O_RDWR, 0o644)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX)
                yield
            finally:
                try:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                finally:
                    os.close(fd)

    def _rows_unlocked(self) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        out = []
        for line in self.log_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
        return out

    def _last_hash_unlocked(self) -> str:
        rows = self._rows_unlocked()
        return rows[-1]["hash"] if rows else "0" * 64

    def _last_hash(self) -> str:
        with self._exclusive():
            return self._last_hash_unlocked()

    def append(self, kind: str, data: dict[str, Any]) -> dict[str, Any]:
        with self._exclusive():
            rows = self._rows_unlocked()
            prev = rows[-1]["hash"] if rows else "0" * 64
            record = {"seq": len(rows) + 1, "ts": time.time(), "kind": kind, "data": data, "prev_hash": prev}
            record["hash"] = hashlib.sha256((prev + "|" + _canonical({k: record[k] for k in ("seq", "ts", "kind", "data")})).encode("utf-8")).hexdigest()
            line = (json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
            fd = os.open(str(self.log_path), os.O_CREAT | os.O_WRONLY | os.O_APPEND, 0o644)
            try:
                os.write(fd, line)
                os.fsync(fd)
            finally:
                os.close(fd)
            return record

    def count(self) -> int:
        with self._exclusive():
            return len(self._rows_unlocked())

    def entries(self, kind: str | None = None) -> list[dict[str, Any]]:
        with self._exclusive():
            rows = self._rows_unlocked()
        return [r for r in rows if kind is None or r.get("kind") == kind]

    def verify(self) -> dict[str, Any]:
        with self._exclusive():
            raw = self.log_path.read_bytes() if self.log_path.exists() else b""
        rows: list[dict[str, Any]] = []
        problems: list[str] = []
        for lineno, raw_line in enumerate(raw.split(b"\n"), 1):
            if not raw_line.strip():
                continue
            try:
                line = raw_line.decode("utf-8")
            except UnicodeDecodeError as exc:
                problems.append(f"第 {lineno} 行 UTF-8 损坏: {exc}")
                continue
            try:
                row = json.loads(line)
            except Exception as exc:
                problems.append(f"第 {lineno} 行 JSON 损坏: {exc}")
                continue
            if not isinstance(row, dict):
                problems.append(f"第 {lineno} 行损坏: 记录不是对象")
                continue
            rows.append(row)
        if not rows:
            return {"ok": not problems, "count": 0, "problems": problems}
        prev = "0" * 64
        for i, r in enumerate(rows, 1):
            body = {k: r.get(k) for k in ("seq", "ts", "kind", "data")}
            want = hashlib.sha256((prev + "|" + _canonical(body)).encode("utf-8")).hexdigest()
            if r.get("prev_hash") != prev:
                problems.append(f"seq {i}: prev_hash 断链")
            if r.get("hash") != want:
                problems.append(f"seq {i}: hash 不符")
            if r.get("seq") != i:
                problems.append(f"seq {i}: 序号被改")
            prev = r.get("hash", "")
        return {"ok": not problems, "count": len(rows), "problems": problems}


class LifecycleStore:
    """P5 兼容门面：六态状态机只委托 `v2.meta.lifecycle.LifecycleStore`（Definition API 同一事实源）。

    不再维护第二套 ALLOWED/状态机；只读方法保留给旧调用者，所有状态转换必须满足
    Draft→Validated→Generated→Tested→Published→Archived 逐级证据门禁且不可回退。
    """

    def __init__(self, audit_dir: Path | str) -> None:
        self.dir = Path(audit_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "lifecycle-governance.json"
        self._api = _ApiLifecycleStore(self.state_path)
        self.chain = AuditChain(self.dir)

    @staticmethod
    def _latest_key(keys: list[str], body_id: str) -> str | None:
        matched = [k for k in keys if k == body_id or k.startswith(f"{body_id}@v")]
        if not matched:
            return None
        def ver(k: str) -> int:
            if k == body_id:
                return 1
            try:
                return int(k.split("@v", 1)[1])
            except Exception:
                return 0
        return max(matched, key=ver)

    def _states(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for k in self._api.keys():
            bid = k.split("@v", 1)[0]
            st = self._api.state(k)
            if st:
                out[bid] = st
        return out

    def state_of(self, body_id: str) -> str:
        key = self._latest_key(self._api.keys(), body_id)
        return (self._api.state(key) if key else None) or "Draft"

    def transition(self, body_id: str, to_state: str, actor: str = "system", reason: str = "", **extra: Any) -> dict[str, Any]:
        if to_state not in STATES:
            raise ValueError(f"未知生命周期状态: {to_state}")
        key = self._latest_key(self._api.keys(), body_id)
        cur = self.state_of(body_id)
        if key is None:
            self._api.draft(body_id, {"id": body_id}, actor=actor, source="api")
            key = body_id
        evidence = {"reason": reason, **extra}
        try:
            self._api.transition(key, to_state, evidence, actor=actor, source="api")
        except LifecycleError as exc:
            raise ValueError(str(exc)) from exc
        event = self.chain.append("lifecycle", {"body_id": body_id, "from": cur, "to": to_state,
                                                "actor": actor, "reason": reason, **extra, "item_id": key})
        return {"ok": True, "body_id": body_id, "from": cur, "to": to_state, "event": event}

    def record_change(self, body_id: str, *, before: Any, after: Any, reason: str, test_result: Any = None,
                      risk: str = "low", actor: str = "ai", **extra: Any) -> dict[str, Any]:
        if risk not in RISK_LEVELS:
            raise ValueError(f"risk 必须是 {RISK_LEVELS}")
        import difflib
        diff = "".join(difflib.unified_diff(
            json.dumps(before, ensure_ascii=False, sort_keys=True, indent=2).splitlines(True),
            json.dumps(after, ensure_ascii=False, sort_keys=True, indent=2).splitlines(True),
            fromfile=f"{body_id}:before", tofile=f"{body_id}:after"))
        rec = {"body_id": body_id, "diff": diff, "reason": str(reason or "").strip(), "test_result": test_result,
               "risk": risk, "actor": actor, **extra}
        if not rec["reason"]:
            raise ValueError("变更必须填写理由")
        event = self.chain.append("change", rec)
        return {"ok": True, "event": event, "diff_bytes": len(diff.encode("utf-8"))}

    def record_rollback(self, body_id: str, *, from_version: str, to_version: str,
                        reason: str = "rollback", test_result: Any = None) -> dict[str, Any]:
        # P5：回滚不是回退旧状态，而是开启新版本 Draft 重走生命周期。
        keys = self._api.keys()
        key = self._latest_key(keys, body_id)
        version = 1
        if key and "@v" in key:
            try:
                version = int(key.split("@v", 1)[1]) + 1
            except Exception:
                version = 1
        elif key is not None:
            version = 2
        new_key = body_id if key is None else f"{body_id}@v{version}"
        self._api.draft(new_key, {"id": body_id, "rollback_from": from_version, "rollback_to": to_version},
                        actor="definition-api", source="api")
        event = self.chain.append("rollback", {"body_id": body_id, "from": from_version, "to": to_version,
                                               "reason": reason, "test_result": test_result, "new_item_id": new_key})
        return {"ok": True, "event": event, "state": "Draft", "item_id": new_key}

    def audit_timeline(self, body_id: str | None = None) -> list[dict[str, Any]]:
        rows = self.chain.entries()
        if body_id is None:
            return rows
        return [r for r in rows if str(r.get("data", {}).get("body_id", "")) == body_id]


def schema_change_gate(old: dict[str, Any], new: dict[str, Any], *, migration: str | None = None, old_version: str = "1.0.0", new_version: str = "1.0.0") -> dict[str, Any]:
    """A6：破坏性 schema 变更（删字段）必须升主版本且提供 migration，否则拒绝恢复。"""
    old_fields = list(old.get("fields") or [])
    new_fields = list(new.get("fields") or [])
    destructive = [f for f in old_fields if f not in new_fields]
    if not destructive:
        return {"ok": True, "destructive": False, "problems": []}
    problems: list[str] = []
    try:
        old_major = int(str(old_version).split(".")[0]); new_major = int(str(new_version).split(".")[0])
    except Exception:
        old_major, new_major = 0, 0
    if new_major <= old_major:
        problems.append(f"破坏性变更必须升主版本: {old_version} -> {new_version}")
    if not (isinstance(migration, str) and migration.strip()):
        problems.append("破坏性变更缺少 migration，拒绝恢复")
    return {"ok": not problems, "destructive": True, "removed_fields": destructive, "problems": problems}


def restore_snapshot(snapshot: dict[str, Any], current: dict[str, Any], *, migration: str | None = None) -> dict[str, Any]:
    """恢复前门禁：schema 破坏性变化无 migration 直接拒绝恢复。"""
    gate = schema_change_gate(snapshot.get("state") or {}, current.get("state") or {}, migration=migration,
                              old_version=str(snapshot.get("state", {}).get("version", "1.0.0")),
                              new_version=str(current.get("state", {}).get("version", "1.0.0")))
    if not gate["ok"]:
        return {"ok": False, "stage": "restore", "problems": gate["problems"]}
    if migration and gate["destructive"]:
        return {"ok": True, "stage": "restored", "migrated": migration}
    return {"ok": True, "stage": "restored", "migrated": None}
