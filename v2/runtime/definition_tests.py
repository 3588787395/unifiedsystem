"""定义级测试清单加载与版本校验（TXT-12）。"""
from __future__ import annotations
import json
from pathlib import Path
from typing import Any

SCHEMA = "definition-tests.v1"

def load_definition_tests(config_dir: Path | str, body_id: str, definition_version: str | None = None) -> list[dict[str, Any]]:
    """读取指定统一体的 tests.json；版本或归属不符即拒绝，不静默跳过。"""
    p = Path(config_dir) / "bodies" / body_id / "tests" / "tests.json"
    if not p.exists():
        raise ValueError(f"缺少定义测试清单: {p}")
    d = json.loads(p.read_text(encoding="utf-8"))
    if d.get("schema") != SCHEMA:
        raise ValueError(f"tests.json schema 非法: {d.get('schema')!r}")
    if str(d.get("body_id") or "") != body_id:
        raise ValueError(f"tests.json body_id 与目录不一致: {d.get('body_id')!r} != {body_id!r}")
    if definition_version is not None and str(d.get("definition_version") or "") != definition_version:
        raise ValueError(f"tests.json 定义版本过期: {d.get('definition_version')!r} != {definition_version!r}")
    cases = d.get("cases")
    if not isinstance(cases, list) or not cases or not all(isinstance(c, dict) and c.get("name") and c.get("kind") for c in cases):
        raise ValueError("tests.json cases 为空或字段缺失")
    return cases

def load_all(config_dir: Path | str, body_ids: list[str]) -> dict[str, list[dict[str, Any]]]:
    return {bid: load_definition_tests(config_dir, bid) for bid in body_ids}
