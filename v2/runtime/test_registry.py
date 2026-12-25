"""统一测试结果注册表（TXT-12 / TXT-126）：模板自测与定义测试事件汇入同一注册表。"""
from __future__ import annotations
import json, os, tempfile
from pathlib import Path
from typing import Any

_MAX_EVENTS = 2000
_SCOPE_DIR = Path(__file__).resolve().parent
_DEFAULT_PATH = Path(os.environ.get("V2_TEST_REGISTRY_PATH") or (_SCOPE_DIR / ".test-registry.jsonl"))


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
_HANDLES: dict[Path, Any] = {}


def _close_handle(path: Path) -> None:
    fh = _HANDLES.pop(path, None)
    if fh is not None:
        try: fh.close()
        except Exception: pass


def _persist(path: Path) -> None:
    _close_handle(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in _RESULTS), encoding="utf-8")
    tmp.replace(path)


def register_test_event(event: dict[str, Any]) -> None:
    """登记 TestResultEvent；默认按工作区隔离持久化 JSONL（上限 2000），超出时裁剪并重写。"""
    _RESULTS.append(dict(event))
    overflow = len(_RESULTS) > _MAX_EVENTS
    if overflow:
        del _RESULTS[:-_MAX_EVENTS]
    paths = [_DEFAULT_PATH]
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path and Path(path) != _DEFAULT_PATH:
        paths.append(Path(path))
    for p in paths:
        p.parent.mkdir(parents=True, exist_ok=True)
        if overflow:
            _persist(p)
        else:
            fh = _HANDLES.get(p)
            if fh is None or fh.closed:
                fh = p.open("a", encoding="utf-8"); _HANDLES[p] = fh
            fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"); fh.flush()


def discard_test_results(predicate) -> None:
    """移除不再适用的旧测试结果（如重跑某 body/模板类别），持久化新视图。"""
    _RESULTS[:] = [e for e in _RESULTS if not predicate(e)]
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
    _close_handle(_DEFAULT_PATH)
    _DEFAULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    _DEFAULT_PATH.write_text("", encoding="utf-8")
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path:
        p = Path(path)
        _close_handle(p)
        if p.exists():
            p.write_text("", encoding="utf-8")
