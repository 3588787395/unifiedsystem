"""种子核心（≤800 行）：元统一体的最小可自举子集。

阶段 0 路径：读种子 → 产出运行期装配计划（引擎参数 / 资源表 / 订阅表 / 图）。
B1–B4 自举在阶段 4 实现。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SEED = Path(__file__).parent / "meta.json"


def load_seed(path: Path | None = None) -> dict[str, Any]:
    with Path(path or SEED).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def plan(seed: dict[str, Any]) -> dict[str, Any]:
    return {
        "engine": seed.get("engine", {}),
        "resources": seed.get("resources", []),
        "streams": seed.get("streams", []),
        "bodies": seed.get("bodies", []),
        "graphs": seed.get("graphs", []),
    }


def meta_seed_body(seed: dict[str, Any] | None = None) -> dict[str, Any]:
    """种子里的 L1 元统一体参数组（8 字段）。"""
    data = seed or load_seed()
    bodies = data.get("bodies") or []
    if not bodies:
        raise ValueError("种子缺少 L1 元统一体参数组")
    return bodies[0]


def streams(seed: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    data = seed or load_seed()
    return list(data.get("streams") or [])
