"""元统一体 · 8 槽装配（配置 → 统一体定义）。

无类型分支、无片段语义分类、无内容解析（v10.0 §4.3 F6）：
只读 8 个槽，空槽跳过（None），必填槽缺失报错。
"""
from __future__ import annotations

from typing import Any, Callable

from ..core.invariants import ASSEMBLY_REQUIRED
from ..core.protocol import OPTIONAL_FIELDS, REQUIRED_FIELDS

Slot = dict[str, Any] | None


class AssemblyError(ValueError):
    """8 槽装配失败：必填槽缺失或字段越界。"""


def read_slots(body: dict[str, Any]) -> dict[str, Slot]:
    state = body.get("state")
    return {
        "FP1_identity": {
            "id": body.get("id"),
            "role": body.get("role"),
            "version": body.get("version"),
            "namespace": str(body.get("id") or "").split(".")[0],
        },
        "FP2_contract": {"fnRef": body.get("fn"), "effects": body.get("effects") or ["StateUpdate", "EventProduce"]},
        "FP3_state": (
            {"schema": state.get("schema"), "version": state.get("version"), "migration": state.get("migration")}
            if state
            else None
        ),
        "FP4_subscribe": {"streams": body.get("subscribe")} if body.get("subscribe") else None,
        "FP5_produce": {"streams": body.get("produce")} if body.get("produce") else None,
        "FP6_timer": {"specs": body.get("timer")} if body.get("timer") else None,
        "FP7_describe": {"ui": body.get("ui"), "paramSchema": body.get("params") or {}},
        "FP8_selftest": {"suite": body.get("test_suite") or ["contract", "snapshot", "property"]},
    }


def assemble(config: dict[str, Any], resolver: Any = None) -> dict[str, Any]:
    """配置 → 统一体定义（L3）。resolver 提供 resolve(fnRef) -> 可调用对象。"""
    slots = read_slots(config)
    for slot in ASSEMBLY_REQUIRED:
        if slots.get(slot) is None:
            raise AssemblyError(f"必填槽缺失 {slot} @ {config.get('id')}")
    unexpected = set(config) - set(REQUIRED_FIELDS) - set(OPTIONAL_FIELDS) - _META_KEYS
    definition: dict[str, Any] = {
        "id": slots["FP1_identity"]["id"],
        "role": slots["FP1_identity"]["role"],
        "version": slots["FP1_identity"]["version"] or "1.0.0",
        "contract": slots["FP2_contract"],
        "state": slots["FP3_state"],
        "subscribe": slots["FP4_subscribe"],
        "produce": slots["FP5_produce"],
        "timer": slots["FP6_timer"],
        "ui": slots["FP7_describe"],
        "selftest": slots["FP8_selftest"],
        "children": [assemble(child, resolver) for child in config.get("children") or []],
    }
    if resolver is not None:
        definition["fn"] = resolver.resolve(definition["contract"]["fnRef"])
    if unexpected:
        raise AssemblyError(f"出现 8 字段之外的字段（第 9 字段）: {sorted(unexpected)} @ {config.get('id')}")
    return definition


def flatten(definition: dict[str, Any]) -> list[dict[str, Any]]:
    """装配结果 → 扁平 body 表；运行时只认这张表，不再看配置树（编译期固化）。"""
    row = {k: definition.get(k) for k in ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest", "fn")}
    flat = [row]
    for child in definition.get("children") or []:
        flat.extend(flatten(child))
    return flat


_META_KEYS = frozenset({"category", "pos", "description", "advanced", "source", "params", "effects", "test_suite", "ui_state", "ui_ports", "ui_fn", "ui_timer", "ui_children", "ui_notes", "_form", "_declared_fields", "slot", "form", "role", "version"})


class BodyInstance:
    """运行期统一体：8 槽定义 + 实例 state + 可调用 fn。"""

    __slots__ = ("definition", "state", "fn", "id", "version")

    def __init__(self, definition: dict[str, Any], fn: Callable[..., Any] | None, state: dict[str, Any]) -> None:
        self.definition = definition
        self.state = state
        self.fn = fn
        self.id = definition["id"]
        self.version = definition["version"]

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"BodyInstance({self.id})"
