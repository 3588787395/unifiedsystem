"""色身 · 可视化派生器（结界第二层，≤200 行，纯函数）。

输入：过阵法的单节点配置（+ 模板统一体的 ui）。
输出：ui 状态 = {elements, covered, missing, empty}，每个已填字段对应一个可视元素。
规则来源：v23.0 §2.2（10 条派生）、v17.0 U2/U3/U4、v16.0 C1–C10。

- 继承：模板 ui 的元素全部继承，可扩展、不可删除；继承后为空 → 生成失败。
- 一一对应：配了字段但无对应元素 → 该字段 missing（生成失败）。
- 未配字段 → 元素存在但显示“—”，标灰（empty=True）。
- 运行时无真实数据 → 标红（由运行时判定，本模块只给“需要数据”的标记）。
"""
from __future__ import annotations

from typing import Any

from .formation import MARKERS, is_empty

# 字段 → ui 元素（v23.0 §2.2 派生规则；同时是 U3 一一对应表）
DERIVE: tuple[tuple[str, str, bool], ...] = (
    ("id", "title", False),
    ("role", "role", False),
    ("fn", "fn", False),
    ("state", "state", True),
    ("subscribe", "in_port", True),
    ("produce", "out_port", True),
    ("timer", "timer", True),
    ("children", "children", True),
)

TEMPLATE_UI: dict[str, dict[str, Any]] = {
    "card": {"title": True, "role": True, "test_dot": True, "gear": True, "problem_badge": True, "warn": True},
    "ports": {"in_port": True, "out_port": True},
    "state": {"state": True},
    "timer": {"timer": True},
    "footer": {"fn": True, "children": True},
    "anomaly": {"red_box": True, "warn_text": True},
}

PLACEHOLDER = "—"


def _template_elements(tmpl: Any) -> set[str]:
    if not isinstance(tmpl, dict):
        return set()
    out: set[str] = set()
    for group in tmpl.values():
        if isinstance(group, dict):
            for k, v in group.items():
                if v is not False:
                    out.add(str(k))
        elif isinstance(group, str):
            out.add(group)
    return out


def derive(node: dict[str, Any], template: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """派生单个统一体的色身。template 为模板统一体的 ui（继承源）；节点可用 template 字段显式引用。"""
    node_template = node.get("template") if isinstance(node.get("template"), dict) else None
    tmpl = template or node_template or TEMPLATE_UI
    inherited = _template_elements(tmpl)
    overrides = {k: v for k, v in (node.get("ui") or {}).items() if k not in MARKERS} if isinstance(node.get("ui"), dict) else {}

    elements: dict[str, dict[str, Any]] = {}
    for field, element, needs_data in DERIVE:
        present = not is_empty(node.get(field)) if field != "id" else bool(node.get("id"))
        elements[element] = {
            "field": field,
            "present": bool(present),
            "empty": not present,
            "needs_data": needs_data,
            "display": _display(field, node) if present else PLACEHOLDER,
        }
    # 模板统一体的全部自定义 ui 元素必须继承（可扩展，不可删除）
    for name in sorted(inherited):
        if name in elements:
            continue
        if overrides.get(name) is False:
            continue  # 被显式删除；check_derivation 会报模板元素不可删除
        elements[name] = {
            "field": name,
            "present": True,
            "empty": False,
            "needs_data": False,
            "display": overrides.get(name) if isinstance(overrides.get(name), (str, int, float)) else "继承",
        }

    missing = sorted(f for f, _e, _d in DERIVE if not elements[_e]["present"] and f in _required_presence(node))
    # 继承：模板元素在派生结果里必须“可派生”；只有模板元素的标签写在实例 ui 里才算被显式要求
    required_elements = [k for k in _explicitly_required(node) if k not in elements]
    if required_elements:
        missing.extend(required_elements)
    extensions = sorted(k for k in overrides if k not in elements and k not in inherited)

    covered = sorted({e["field"] for e in elements.values() if e["present"] and e["field"] in set(f for f, _e, _d in DERIVE)})
    return {
        "elements": elements,
        "covered": covered,
        "missing": sorted(set(missing)),
        "lost": required_elements,
        "extensions": extensions,
        "red": sorted(e["field"] for e in elements.values() if e["empty"] and e["needs_data"]),
        "inherited": sorted(inherited),
    }


def _required_presence(node: dict[str, Any]) -> set[str]:
    """必须存在对应元素的字段（U3）：fn 恒需；其余配了就要有。"""
    required = {"id", "fn"}
    for field in ("state", "subscribe", "produce", "timer", "children"):
        if not is_empty(node.get(field)):
            required.add(field)
    return required


def _explicitly_required(node: dict[str, Any]) -> set[str]:
    """实例 ui 里显式写出的元素名 → 必须真实派生出来（不能写了却不画）。"""
    ui = node.get("ui")
    if not isinstance(ui, dict):
        return set()
    names: set[str] = set()
    for group in TEMPLATE_UI.values():
        for name in group:
            if ui.get(name) not in (None, False):
                names.add(name)
    for name in DERIVE:
        if ui.get(name[1]) not in (None, False):
            names.add(name[1])
    return names


def _display(field: str, node: dict[str, Any]) -> str:
    if field == "subscribe":
        return ", ".join(_name(i) for i in node.get("subscribe") or [])
    if field == "produce":
        return ", ".join(_name(i) for i in node.get("produce") or [])
    if field == "timer":
        timers = node.get("timer") or []
        return ", ".join(f"{t.get('kind')}@{t.get('interval')}s" for t in timers) or PLACEHOLDER
    if field == "state":
        state = node.get("state") or {}
        return f"schema={state.get('schema')} v{state.get('version')}"
    if field == "children":
        return f"{len(node.get('children') or [])} 个子体"
    return str(node.get(field) or PLACEHOLDER)


def _name(item: Any) -> str:
    return item.get("stream", "?") if isinstance(item, dict) else str(item)


def check_derivation(node: dict[str, Any], derived: dict[str, Any]) -> list[str]:
    """C10：派生后检查覆盖，缺元素即生成失败；继承后为空即失败。

    除“派生结果是否含该元素”外，还要看实例 ui 是否**显式写出了**该元素——
    写了却派生不出来，同样是缺元素（不能靠默认派生悄悄补上）。
    """
    problems: list[str] = []
    declared = node.get("ui") if isinstance(node.get("ui"), dict) else {}
    for field in sorted(derived["missing"]):
        problems.append(f"字段 {field} 已配置但无对应 ui 元素")
    # 已填功能字段必须在派生结果中存在对应元素（U3 一一对应）
    for field, element, _needs in DERIVE:
        present = field == "id" or not is_empty(node.get(field))
        if present and element not in derived["elements"]:
            problems.append(f"字段 {field} 缺 ui 元素 {element}")
        if present and declared.get(element) is not None and not derived["elements"].get(element, {}).get("present", False):
            problems.append(f"ui 显式声明了 {element}，但字段 {field} 无法派生该元素")
    for name in derived.get("inherited") or []:
        if name not in derived.get("elements", {}):
            problems.append(f"模板元素 {name} 被删除（模板统一体 ui 不可删除，只能扩展）")
    for key in derived["extensions"]:
        element = declared.get(key)
        if isinstance(element, dict) and element.get("field") and element["field"] not in node:
            problems.append(f"扩展元素 {key} 指向不存在的字段 {element['field']}")
    if is_empty(derived["elements"]):
        problems.append("继承后色身为空")
    return problems
