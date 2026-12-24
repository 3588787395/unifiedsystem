"""可视化模板 V1–V6 强制检查（TXT-68 / TXT-126）。"""
from __future__ import annotations
import ast
from typing import Any

_PURE_BAD = {"open", "exec", "eval", "__import__", "input", "compile"}

def _pure_render(render: Any) -> bool:
    if callable(render):
        return True
    if not isinstance(render, str) or not render.strip():
        return False
    try:
        tree = ast.parse(render, mode="eval")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.NamedExpr, ast.Lambda)):
            return False
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _PURE_BAD:
            return False
    return True

def check_visual_templates(templates: Any, category: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """对某类别执行 V1–V6；任一失败返回 code 与定位，调用方必须拒绝生成。"""
    errors: list[dict[str, str]] = []
    rows = []
    if isinstance(templates, dict):
        rows = [dict(v, name=k) if isinstance(v, dict) else {} for k, v in templates.items()]
    elif isinstance(templates, list):
        rows = [dict(v) for v in templates if isinstance(v, dict)]
    candidates = [t for t in rows if category in (t.get("applies_to") or [])]
    if not rows or not candidates:
        return {"ok": False, "errors": [{"code": "V1", "detail": f"类别 {category} 无可视化模板"}], "template": None}
    tpl = candidates[0]
    if not (tpl.get("applies_to") and category in tpl["applies_to"]):
        errors.append({"code": "V2", "detail": "applies_to 未包含当前类别"})
    slot = tpl.get("slot_schema")
    if not isinstance(slot, dict) or not slot:
        errors.append({"code": "V3", "detail": "slot_schema 缺失或非法"})
        slot = {}
    if not _pure_render(tpl.get("render")):
        errors.append({"code": "V4", "detail": "render 非纯函数或包含禁止副作用"})
    st = tpl.get("self_test")
    ok_test = False
    if callable(st):
        try: ok_test = bool(st())
        except Exception: ok_test = False
    elif isinstance(st, bool):
        ok_test = st
    elif isinstance(st, dict):
        ok_test = bool(st.get("passed"))
    if not ok_test:
        errors.append({"code": "V5", "detail": "self_test 未通过"})
    p = params if params is not None else (tpl.get("defaults") or {})
    for key, typ in slot.items():
        if key not in p:
            errors.append({"code": "V6", "detail": f"缺少参数 {key}"}); continue
        expected = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}.get(str(typ), None)
        if expected and not isinstance(p[key], expected):
            errors.append({"code": "V6", "detail": f"参数 {key} 类型应为 {typ}"})
    return {"ok": not errors, "errors": errors, "template": tpl.get("name")}
