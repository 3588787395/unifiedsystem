"""统一测试结果注册表（TXT-12 / TXT-126）：模板自测与定义测试事件汇入同一注册表。"""
from __future__ import annotations
import json, os, tempfile
from pathlib import Path
from typing import Any

_MAX_EVENTS = 2000
_DEFAULT_PATH = Path(os.environ.get("V2_TEST_REGISTRY_PATH") or (Path(tempfile.gettempdir()) / "unifiedsystem-test-registry.jsonl"))


def _load() -> list[dict[str, Any]]:
    if not _DEFAULT_PATH.exists():
        return []
    out = []
    try:
        for line in _DEFAULT_PATH.read_text(encoding="utf-8").splitlines():
            if line.strip():
                row = json.loads(line)
                if isinstance(row, dict): out.append(row)
    except Exception:
        out = []
    return out[-_MAX_EVENTS:]


_RESULTS: list[dict[str, Any]] = _load()


def _persist(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in _RESULTS), encoding="utf-8")
    tmp.replace(path)


def register_test_event(event: dict[str, Any]) -> None:
    """登记 TestResultEvent；默认持久化到共享 JSONL（有界 2000 条），设置环境变量时同步写入指定路径。"""
    _RESULTS.append(dict(event))
    if len(_RESULTS) > _MAX_EVENTS:
        del _RESULTS[:-_MAX_EVENTS]
    _persist(_DEFAULT_PATH)
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path and Path(path) != _DEFAULT_PATH:
        _persist(Path(path))


def registry_events() -> list[dict[str, Any]]:
    return [dict(e) for e in _RESULTS]


def registry_payloads() -> list[dict[str, Any]]:
    return [dict(e.get("payload") or {}) for e in _RESULTS]


def reset_test_registry() -> None:
    _RESULTS.clear()
    if _DEFAULT_PATH.exists():
        _DEFAULT_PATH.write_text("", encoding="utf-8")
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path:
        p = Path(path)
        if p.exists():
            p.write_text("", encoding="utf-8")
