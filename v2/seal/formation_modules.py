"""阵法辅助 · 模块开关归一/装配期消除（由 formation.validate 调用的纯函数）。"""
from __future__ import annotations

from typing import Any

# 模块开关（v4.0 §2.1/§3.3）：词键 + M 码；依赖与前置声明
MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "migration", "observe", "view", "ui", "persist", "control")
MODULE_CODES = {"M1": "subscribe", "M2": "produce", "M3": "timer", "M4": "children", "M5": "snapshot", "M6": "migration", "M7": "observe", "M8": "view", "M9": "ui", "M10": "persist", "M11": "control"}
MODULE_DEP = {"view": "produce", "ui": "view", "observe": "produce", "control": "subscribe"}
MODULE_REQ = {"snapshot": "schema", "migration": "version"}
# 模块开关 → contract.effects 中应剔除的记号（v4.0 未规定 observe/persist/control 记号；既有统一体仅 StateUpdate/EventProduce，故为空操作，保留供扩展）
MODULE_EFFECTS = {"observe": "Observe", "control": "Control"}
OFF_MARKERS = ("snapshot", "view", "persist")


def _module_switches(node: dict[str, Any], nid: str, fail: Any) -> dict[str, bool] | None:
    """读取 modules 块；只保留**显式声明**的键（未声明键默认开，不触发依赖违约）。"""
    raw = node.get("modules")
    if raw is None:
        return None
    try:
        table = normalize_modules(raw, nid)
    except ValueError as exc:
        fail("R17", nid, str(exc))
        return {}
    keys = raw if isinstance(raw, list) else list(raw)
    explicit = {_word_key(key, nid) for key in keys}
    return {key: value for key, value in table.items() if key in explicit}


def _word_key(key: Any, where: str) -> str:
    word = MODULE_CODES.get(key, key if key in MODULE_KEYS else ("timer" if key == "timers" else ""))
    if not word:
        raise ValueError(f"modules 键非法 {key!r} @ {where}（11 键或 M1–M11）")
    return word


def normalize_modules(raw: Any, where: str = "<unknown>") -> dict[str, bool]:
    """归一 modules 块为完整 11 键表（缺省全开，向后兼容）；列表写法=仅列出的为开。"""
    table = {key: True for key in MODULE_KEYS}
    if raw is None:
        return table
    if isinstance(raw, list):
        on = {_word_key(key, where) for key in raw}
        return {key: (key in on) for key in table}
    if not isinstance(raw, dict):
        raise ValueError(f"modules 必须是对象或列表 @ {where}")
    for key, value in raw.items():
        word = _word_key(key, where)
        if isinstance(value, dict):
            if "on" not in value:
                raise ValueError(f"modules.{key} 值须为布尔或 {{on: 布尔}} @ {where}")
            table[word] = value["on"] is not False
        elif isinstance(value, bool):
            table[word] = value
        else:
            raise ValueError(f"modules.{key} 值须为布尔或 {{on: 布尔}} @ {where}")
    return table


def _module_switches(node: dict[str, Any], nid: str, fail: Any) -> dict[str, bool] | None:
    """读取 modules 块；只保留**显式声明**的键（未声明键默认开，不触发依赖违约）。"""
    raw = node.get("modules")
    if raw is None:
        return None
    try:
        table = normalize_modules(raw, nid)
    except ValueError as exc:
        fail("R17", nid, str(exc))
        return {}
    keys = raw if isinstance(raw, list) else list(raw)
    explicit = {_word_key(key, nid) for key in keys}
    return {key: value for key, value in table.items() if key in explicit}




# ---- 字段/UI/拓扑辅助（由 formation.validate 调用）----
from ..core.protocol import OPTIONAL_FIELDS, REQUIRED_FIELDS

MARKERS = frozenset({"ui_state", "ui_ports", "ui_fn", "ui_timer", "ui_children", "ui_notes"})
ELEMENT_FIELDS = {"title": "id", "role": "role", "fn": "fn", "state": "state", "in_port": "subscribe", "out_port": "produce", "timer": "timer", "children": "children"}

def fields_of(body: dict[str, Any]) -> set[str]:
    """已填的可变字段 + fn（R6 的“必须被 ui 覆盖”集合）。"""
    keys = {"fn"}
    for field in OPTIONAL_FIELDS:
        if not is_empty(body.get(field)):
            keys.add(field)
    return keys



def ui_present(body: dict[str, Any]) -> set[str]:
    """ui 中出现的元素所覆盖的功能字段集合（U3）。"""
    ui = body.get("ui")
    if not isinstance(ui, dict):
        return set()
    covered: set[str] = set()
    for key, element in ui.items():
        if key in MARKERS:
            continue
        field = ELEMENT_FIELDS.get(key, element.get("field") if isinstance(element, dict) else None)
        if field:
            covered.add(field)
        elif key in REQUIRED_FIELDS or key in OPTIONAL_FIELDS:
            covered.add(key)
    return covered



def _refs(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    out: list[str] = []
    for item in items:
        out.append(item.get("stream", "") if isinstance(item, dict) else str(item))
    return out



def _topology(unit: dict[str, Any]) -> tuple[set[str], set[str]]:
    """一个顶层统一体（含子体）的产出流集合与订阅流集合。"""
    produced: set[str] = set()
    consumed: set[str] = set()
    for node, _d, _p in walk(unit):
        produced |= set(_refs(node.get("produce")))
        consumed |= set(_refs(node.get("subscribe")))
    return produced, consumed


_DEFAULT_KNOWN: set[str] | None = None




def is_empty(value: Any) -> bool:
    return value is None or value == [] or value == {}


def walk(body: dict[str, Any], depth: int = 1, parent: str = "") -> list[tuple[dict[str, Any], int, str]]:
    nodes = [(body, depth, parent)]
    children = body.get("children")
    for child in children if isinstance(children, list) else []:
        if isinstance(child, dict):
            nodes.extend(walk(child, depth + 1, body.get("id") or ""))
    return nodes
