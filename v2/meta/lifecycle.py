"""统一体全生命周期六态状态机（v5.0 §8；G6 通用管线）。

状态顺序固定：
    Draft → Validated → Generated → Tested → Published → Archived
约束：
    - 任何转换只能经本 API；不得跳级、不得回退（Archived 终态，可恢复由新版本 Draft 承担）；
    - 每次转换写入不可变审计（序号/前后状态/操作者/入口/证据摘要/时间）；
    - 证据必须满足进入条件；缺失证据拒绝且不改变当前状态；
    - 落盘采用写临时文件再原子替换，读回可复原审计。
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Any, Callable

STATES = ("Draft", "Validated", "Generated", "Tested", "Published", "Archived")
NEXT_STATE = {STATES[i]: STATES[i + 1] for i in range(len(STATES) - 1)}
ALLOWED_ENTRY = ("api", "cli", "ui", "scheduler", "agent")


class LifecycleError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def _digest(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _check_evidence(target: str, evidence: dict[str, Any]) -> None:
    if target == "Validated":
        if evidence.get("valid") is not True or not evidence.get("schema_version"):
            raise LifecycleError("GOV-LIFE-01", "Validated 需要 schema 校验通过且记录 schema_version")
    elif target == "Generated":
        if not isinstance(evidence.get("artifact_hash"), str) or len(evidence["artifact_hash"]) < 16:
            raise LifecycleError("GOV-LIFE-01", "Generated 需要产物哈希锁定")
    elif target == "Tested":
        if evidence.get("tests_passed") is not True or not evidence.get("test_report_digest"):
            raise LifecycleError("GOV-LIFE-01", "Tested 需要全部测试通过及测试报告摘要")
    elif target == "Published":
        if not isinstance(evidence.get("rollback_token"), str) or not evidence["rollback_token"]:
            raise LifecycleError("GOV-LIFE-01", "Published 需要发布清单、回滚点与审计")
    elif target == "Archived":
        if not isinstance(evidence.get("reason"), str) or not evidence["reason"].strip():
            raise LifecycleError("GOV-LIFE-01", "Archived 需要归档原因")


class LifecycleStore:
    """持久化生命周期账本；一个 item_id 对应一份定义版本链。"""

    def __init__(self, path: str | os.PathLike[str], clock: Callable[[], float] | None = None) -> None:
        self.path = Path(path)
        self.clock = clock or time.time
        self._data: dict[str, Any] = {"schema": "unified-lifecycle/1", "seq": 0, "items": {}}
        if self.path.exists():
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict) or loaded.get("schema") != "unified-lifecycle/1":
                raise LifecycleError("GOV-LIFE-01", "生命周期账本格式非法")
            self._data = loaded

    # ------------------------------------------------------------ 读取
    def state(self, item_id: str) -> str | None:
        item = self._data["items"].get(item_id)
        return None if item is None else item["state"]

    def get(self, item_id: str) -> dict[str, Any] | None:
        item = self._data["items"].get(item_id)
        return None if item is None else json.loads(json.dumps(item, ensure_ascii=False))

    def history(self, item_id: str) -> list[dict[str, Any]]:
        item = self._data["items"].get(item_id)
        return [] if item is None else list(item["audit"])

    def keys(self) -> list[str]:
        return list(self._data["items"].keys())

    # ------------------------------------------------------------ 写入
    def draft(self, item_id: str, payload: dict[str, Any], *, actor: str, source: str = "api") -> dict[str, Any]:
        if not isinstance(item_id, str) or not item_id.strip():
            raise LifecycleError("GOV-LIFE-01", "item_id 必填")
        if item_id in self._data["items"]:
            raise LifecycleError("GOV-LIFE-01", f"定义已存在，不覆写 Draft: {item_id}")
        self._check_source(source)
        record = {"item_id": item_id, "state": "Draft", "payload_digest": _digest(payload),
                  "audit": []}
        self._data["items"][item_id] = record
        self._append_audit(item_id, None, "Draft", actor, source, {"payload_digest": record["payload_digest"]})
        self._save()
        return self.get(item_id)  # type: ignore[return-value]

    def amend_draft(self, item_id: str, payload: dict[str, Any], *, actor: str, source: str = "api") -> dict[str, Any]:
        """Draft 定义内容更新时同步 payload_digest；不产生状态转换审计。"""
        record = self._data["items"].get(item_id)
        if record is None:
            raise LifecycleError("GOV-LIFE-01", f"定义不存在: {item_id}")
        self._check_source(source)
        if record["state"] != "Draft":
            raise LifecycleError("GOV-LIFE-01", f"只有 Draft 可修订内容，当前 {record['state']}")
        record["payload_digest"] = _digest(payload)
        record["amended_by"] = {"actor": actor, "source": source}
        self._save()
        return self.get(item_id)  # type: ignore[return-value]

    def transition(self, item_id: str, target: str, evidence: dict[str, Any], *, actor: str, source: str = "api") -> dict[str, Any]:
        record = self._data["items"].get(item_id)
        if record is None:
            raise LifecycleError("GOV-LIFE-01", f"定义不存在: {item_id}")
        self._check_source(source)
        current = record["state"]
        expected = NEXT_STATE.get(current)
        if target not in STATES or expected != target:
            raise LifecycleError("GOV-LIFE-01", f"非法生命周期转换: {current} → {target}（只允许下一态 {expected}）")
        if not isinstance(evidence, dict):
            raise LifecycleError("GOV-LIFE-01", "转换证据必须是对象")
        _check_evidence(target, evidence)
        record["state"] = target
        self._append_audit(item_id, current, target, actor, source, evidence)
        self._save()
        return self.get(item_id)  # type: ignore[return-value]

    # ------------------------------------------------------------ 内部
    @staticmethod
    def _check_source(source: str) -> None:
        if source not in ALLOWED_ENTRY:
            raise LifecycleError("GOV-LIFE-01", f"未知入口来源: {source!r}")

    def _append_audit(self, item_id: str, before: str | None, after: str, actor: str, source: str, evidence: dict[str, Any]) -> None:
        self._data["seq"] += 1
        self._data["items"][item_id]["audit"].append({
            "seq": self._data["seq"], "item_id": item_id, "from": before, "to": after,
            "actor": actor, "source": source, "ts": float(self.clock()),
            "evidence_digest": _digest(evidence),
        })

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + f".tmp.{os.getpid()}")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, sort_keys=True, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)
