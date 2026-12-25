"""统一测试结果注册表（TXT-12 / TXT-126）：模板自测与定义测试事件汇入同一注册表。"""
from __future__ import annotations
import json, os
from pathlib import Path
from typing import Any

_RESULTS: list[dict[str, Any]] = []


def register_test_event(event: dict[str, Any]) -> None:
    """登记正式 8 字段 TestResultEvent；若设置 V2_TEST_REGISTRY_PATH 则同步持久化 JSONL。"""
    _RESULTS.append(dict(event))
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path:
        p = Path(path); p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")


def registry_events() -> list[dict[str, Any]]:
    return [dict(e) for e in _RESULTS]


def registry_payloads() -> list[dict[str, Any]]:
    return [dict(e.get("payload") or {}) for e in _RESULTS]


def reset_test_registry() -> None:
    _RESULTS.clear()
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    if path:
        p = Path(path)
        if p.exists():
            p.write_text("", encoding="utf-8")
