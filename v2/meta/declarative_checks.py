"""P4：声明式资源线检查（从旧 workbench 抽出的常数检查，无业务生成路径）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any


def composite_warnings(config: dict[str, Any]) -> list[str]:
    """K5 能量最低软约束：复合过多只产生软告警、不改变校验 ok。统计 children 总数与嵌套深度。"""
    bodies = {str(b.get("id")): b for b in (config.get("bodies") or []) if isinstance(b, dict)}
    edges: dict[str, list[str]] = {bid: [str(c) for c in (b.get("children") or [])] for bid, b in bodies.items()}

    def depth(bid: str, seen: frozenset[str]) -> int:
        if bid in seen:
            return 0
        kids = edges.get(bid, [])
        return 0 if not kids else 1 + max(depth(k, seen | {bid}) for k in kids)

    total_children = sum(len(v) for v in edges.values())
    max_depth = max((depth(bid, frozenset()) for bid in bodies), default=0)
    warnings: list[str] = []
    if total_children > 8:
        warnings.append(f"复合过多: children 总数 {total_children} > 8（K5 软告警，不阻断）")
    if max_depth > 2:
        warnings.append(f"复合过多: 嵌套深度 {max_depth} > 2（K5 软告警，不阻断）")
    return warnings


def validate_behavior(body: dict[str, Any]) -> list[str]:
    """旧业务生成路径 → Python handler 已被删除；残留即 CFG 错误。"""
    if body.get("behavior") is None:
        return []
    return [f"CFG-BEHAVIOR-REMOVED: {body.get('id', '<unknown>')}: 旧业务生成路径已删除，请改写为声明式 Program 资源（fn + params + 订阅/产出）"]


def operator_layer_check(config: dict[str, Any], operators_path: Path | None = None) -> dict[str, Any]:
    """只认 resources/programs/*.yaml 与两个内建入口，不读取旧 operators.py。"""
    try:
        from ..resources.program_loader import ProgramLibrary
        programs = ProgramLibrary(Path(__file__).resolve().parents[1] / "resources" / "programs")
        known = set(programs.keys()) | {"meta.generator", "terminal.display"}
    except Exception as exc:
        return {"ok": False, "errors": [f"声明式资源库不可用: {exc}"], "checked": 0}
    errors: list[str] = []
    checked = 0
    stack = list(config.get("bodies", []))
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
            continue
        if not isinstance(node, dict):
            continue
        stack.extend(node.get("children") or [])
        ref = node.get("fn")
        if not isinstance(ref, str) or not ref:
            continue
        checked += 1
        if node.get("behavior") is not None:
            errors.extend(f"{node.get('id', '<unknown>')}: {e}" for e in validate_behavior(node))
            continue
        if ref not in known:
            errors.append(f"{node.get('id', '<unknown>')}: {ref}: KeyError: 未在声明式资源线登记")
    return {"ok": not errors, "errors": errors, "checked": checked}
