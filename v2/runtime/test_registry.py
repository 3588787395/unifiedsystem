"""统一测试结果注册表（TXT-12 / TXT-126）：模板自测与定义测试事件汇入同一注册表。"""
from __future__ import annotations
import json, os, tempfile
from pathlib import Path
from typing import Any

_MAX_EVENTS = 2000
# overflow 摊销压缩：文件允许短暂超出 cap 到 cap+slack，超过阈值再一次性原子压缩，避免每条全量重写
_COMPACT_SLACK = 64
_SCOPE_DIR = Path(__file__).resolve().parent


def _resolve_default_path() -> Path:
    """默认持久化路径：优先 V2_TEST_REGISTRY_PATH，否则工作区 runtime/.test-registry.jsonl。"""
    return Path(os.environ.get("V2_TEST_REGISTRY_PATH") or (_SCOPE_DIR / ".test-registry.jsonl"))


_DEFAULT_PATH = _resolve_default_path()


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
_FILE_LINES: dict[Path, int] = {}


def _line_count(path: Path) -> int:
    if not path.exists():
        return 0
    try:
        return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    except Exception:
        return 0


def _close_handle(path: Path) -> None:
    fh = _HANDLES.pop(path, None)
    if fh is not None:
        try: fh.close()
        except Exception: pass


def _persist(path: Path) -> None:
    _close_handle(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n" for e in _RESULTS)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(data); fh.flush(); os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try: tmp.unlink()
            except OSError: pass
    _FILE_LINES[path] = len(_RESULTS)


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
        cur = _FILE_LINES.get(p)
        if cur is None:
            cur = _line_count(p); _FILE_LINES[p] = cur
        if overflow and cur + 1 > _MAX_EVENTS + _COMPACT_SLACK:
            _persist(p)
        else:
            fh = _HANDLES.get(p)
            if fh is None or fh.closed:
                fh = p.open("a", encoding="utf-8"); _HANDLES[p] = fh
            fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n"); fh.flush()
            _FILE_LINES[p] = cur + 1


def compact_test_registry() -> None:
    """显式原子压缩注册表文件到最新 _MAX_EVENTS 条（与内存视图一致）。"""
    paths = [_DEFAULT_PATH]
    env_path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if env_path and Path(env_path) != _DEFAULT_PATH:
        paths.append(Path(env_path))
    for p in paths:
        _persist(p)


def discard_test_results(predicate) -> None:
    """移除不再适用的旧测试结果（如重跑某 body/模板类别），持久化新视图。"""
    _RESULTS[:] = [e for e in _RESULTS if not predicate(e)]
    _persist(_DEFAULT_PATH)
    env_path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if env_path and Path(env_path) != _DEFAULT_PATH:
        _persist(Path(env_path))


def registry_events() -> list[dict[str, Any]]:
    return [dict(e) for e in _RESULTS]


def registry_payloads() -> list[dict[str, Any]]:
    return [dict(e.get("payload") or {}) for e in _RESULTS]


def reset_test_registry() -> None:
    _RESULTS.clear()
    _FILE_LINES.clear()
    _close_handle(_DEFAULT_PATH)
    _DEFAULT_PATH.parent.mkdir(parents=True, exist_ok=True)
    _DEFAULT_PATH.write_text("", encoding="utf-8")
    _FILE_LINES[_DEFAULT_PATH] = 0
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path:
        p = Path(path)
        _close_handle(p)
        if p.exists():
            p.write_text("", encoding="utf-8")
        _FILE_LINES[p] = 0
