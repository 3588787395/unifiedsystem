"""元统一体 · 8 槽装配（配置 → 统一体定义）。

无类型分支、无片段语义分类、无内容解析（v10.0 §4.3 F6）：
只读 8 个槽，空槽跳过（None），必填槽缺失报错。
"""
from __future__ import annotations

from typing import Any, Callable

from ..core.invariants import ASSEMBLY_REQUIRED
from ..core.protocol import OPTIONAL_FIELDS, REQUIRED_FIELDS
from ..seal.formation import compile_eliminate as eliminate_modules, normalize_modules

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
        "children": _assemble_children(config, resolver),
    }
    definition["forward_only"] = _pure_marker(config)
    try:
        modules = normalize_modules(config.get("modules"), str(config.get("id") or "<unknown>"))
        eliminate_modules(definition, modules)
    except ValueError as exc:
        raise AssemblyError(str(exc)) from exc
    if resolver is not None:
        definition["fn"] = resolver.resolve(definition["contract"]["fnRef"])
    if unexpected:
        raise AssemblyError(f"出现 8 字段之外的字段（第 9 字段）: {sorted(unexpected)} @ {config.get('id')}")
    return definition


def _inline_child_placeholder(body: Any, event: dict[str, Any], engine: Any) -> tuple[Any, list[Any]]:
    """内聚子体由父体生成实现内联读写 state；此 fn 仅占位（不回落手写 operators 注册表）。"""
    raise RuntimeError(f"内聚子体 {getattr(body, 'id', '?')} 由父体生成代码内联执行，不应被引擎直接调用")


def _assemble_children(config: dict[str, Any], resolver: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for child in config.get("children") or []:
        if config.get("behavior"):
            cd = assemble(child, None)
            cd["fn"] = _inline_child_placeholder
            out.append(cd)
        else:
            out.append(assemble(child, resolver))
    return out


def _pure_marker(config: dict[str, Any]) -> bool:
    """配置显式标注纯组织：container.pure/pure_organizer 或 advanced.forward_only。"""
    container = config.get("container")
    return (isinstance(container, dict) and (container.get("pure") or container.get("pure_organizer"))) or (isinstance(config.get("advanced"), dict) and config["advanced"].get("forward_only") is True)


def _is_pure_container(definition: dict[str, Any]) -> bool:
    """纯组织容器（v0.5 E19/S12）：显式标注 + S=∅ + 无定时 + 无产出 + 有子体。"""
    return (definition.get("forward_only") is True and not definition.get("state") and not definition.get("timer") and not definition.get("produce") and bool(definition.get("children")))


def _ports_equivalent(definition: dict[str, Any], child_rows: list[dict[str, Any]]) -> bool:
    """E-PORT-10：容器订阅流须由提升后的子体覆盖，否则订阅表不等价，不得消除。"""
    produced = {item.get("stream") for row in child_rows for item in (row.get("produce") or {}).get("streams", [])}
    need = {item.get("stream") for item in (definition.get("subscribe") or {}).get("streams", [])}
    return need <= produced


def _flatten_live(definition: dict[str, Any], records: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """递归展开；纯组织容器编译期消除并提升子体（父端口重写到子体）。"""
    children = definition.get("children") or []
    if _is_pure_container(definition):
        child_rows = [row for child in children for row in _flatten_live(child, records)]
        if _ports_equivalent(definition, child_rows):
            subscribe = (definition.get("subscribe") or {}).get("streams", [])
            for row in child_rows:
                if not row.get("subscribe"):
                    row["subscribe"] = {"streams": []}
                streams = row["subscribe"].setdefault("streams", [])
                seen = {item.get("stream") for item in streams}
                for item in subscribe:
                    if item.get("stream") not in seen:
                        streams.append(item)
                        seen.add(item.get("stream"))
                row["_forwarded_from"] = definition["id"]
            if records is not None:
                records.append({"id": definition["id"], "_eliminated": True, "forwarded_to": [r["id"] for r in child_rows], "equivalent": True, "reason": "S=∅ ∧ f=forward"})
            return child_rows
        if records is not None:
            records.append({"id": definition["id"], "_eliminated": False, "equivalent": False, "reason": "E-PORT-10 订阅表不等价"})
    row = {k: definition.get(k) for k in ("id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest", "fn")}
    return [row] + [r for child in children for r in _flatten_live(child, records)]


def flatten(definition: dict[str, Any]) -> list[dict[str, Any]]:
    """装配结果 → 扁平 body 表；运行时只认这张表，不再看配置树（编译期固化）。"""
    return _flatten_live(definition)


def compile_eliminate(definitions: dict[str, Any] | list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """S12 纯组织容器编译期消除：返回 (扁平行, 消除记录)。"""
    units = definitions if isinstance(definitions, list) else [definitions]
    records: list[dict[str, Any]] = []
    rows = [row for unit in units for row in _flatten_live(unit, records)]
    return rows, records


_META_KEYS = frozenset({"category", "pos", "description", "advanced", "source", "params", "effects", "test_suite", "ui_state", "ui_ports", "ui_fn", "ui_timer", "ui_children", "ui_notes", "_form", "_declared_fields", "slot", "form", "role", "version", "modules", "container", "behavior"})


class BodyInstance:
    """运行期统一体：8 槽定义 + 实例 state + 可调用 fn。"""

    __slots__ = ("definition", "state", "fn", "id", "version")

    def __init__(self, definition: dict[str, Any], fn: Callable[..., Any] | None, state: dict[str, Any]) -> None:
        self.definition = definition
        self.state = state
        self.fn = fn
        self.id = definition["id"]
        self.version = definition["version"]

    # 统一体显式生命周期（TXT-43）：自持状态；快照只以 bytes 进出
    def init(self) -> "BodyInstance": return self
    def step(self, event: dict[str, Any] | None = None, engine: Any = None) -> tuple[Any, list[Any]]:
        if self.fn is None:
            return self.state, []
        state, out = self.fn(self.state, [event or {}])
        self.state = state
        return state, out
    def snapshot_bytes(self) -> bytes:
        import json as _json
        return _json.dumps(self.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    def preview_restore_bytes(self, raw: bytes) -> Any:
        import json as _json
        if not isinstance(raw, (bytes, bytearray)): raise TypeError("快照恢复只接受 bytes")
        return _json.loads(bytes(raw).decode("utf-8"))
    def restore_bytes(self, raw: bytes) -> Any:
        self.state = self.preview_restore_bytes(raw); return self.state
    def destroy(self) -> bool:
        self.state = {}; return True

    def __repr__(self) -> str:  # pragma: no cover - 调试用
        return f"BodyInstance({self.id})"
