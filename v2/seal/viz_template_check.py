"""可视化模板 V1–V6 强制检查（TXT-68 / TXT-126）。"""
from __future__ import annotations
import ast
from typing import Any

_PURE_SAFE = {"str", "int", "float", "bool", "len", "min", "max", "sum", "sorted", "round", "abs"}

def _pure_render(render: Any) -> bool:
    # 仅接受可静态验证的纯表达式；任意 callable 无法静态证明纯性，按不通过处理
    if not isinstance(render, str) or not render.strip():
        return False
    try:
        tree = ast.parse(render, mode="eval")
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.NamedExpr, ast.Lambda, ast.Attribute, ast.Await, ast.Yield, ast.ListComp, ast.DictComp, ast.SetComp, ast.GeneratorExp)):
            return False
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _PURE_SAFE:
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
    if not rows:
        return {"ok": False, "errors": [{"code": "V1", "detail": f"类别 {category} 无可视化模板"}], "template": None}
    candidates = [t for t in rows if category in (t.get("applies_to") or [])]
    if not candidates:
        return {"ok": False, "errors": [{"code": "V2", "detail": f"模板 applies_to 未包含类别 {category}"}], "template": None}
    tpl = candidates[0]
    slot = tpl.get("slot_schema")
    valid_types = {"str", "int", "float", "bool", "list", "dict"}
    if not isinstance(slot, dict) or not slot or any(not isinstance(k, str) or str(v) not in valid_types for k, v in slot.items()):
        errors.append({"code": "V3", "detail": "slot_schema 缺失或槽位类型非法"})
        slot = slot if isinstance(slot, dict) else {}
    if not _pure_render(tpl.get("render")):
        errors.append({"code": "V4", "detail": "render 非纯函数或包含禁止副作用/无法静态证明"})
    st = tpl.get("self_test")
    ok_test = False
    if callable(st):
        try: ok_test = st() is True
        except Exception: ok_test = False
    elif isinstance(st, str):
        try:
            tree = ast.parse(st, mode="eval")
            if not any(isinstance(n, (ast.Call, ast.Attribute)) for n in ast.walk(tree)):
                ok_test = eval(compile(tree, "<self_test>", "eval"), {"__builtins__": {}}, {}) is True
        except Exception:
            ok_test = False
    if not ok_test:
        errors.append({"code": "V5", "detail": "self_test 未实际运行或未返回 True"})
    p = dict(tpl.get("defaults") or {})
    if params: p.update(params)
    for key, typ in slot.items():
        if key not in p:
            errors.append({"code": "V6", "detail": f"缺少参数 {key}"}); continue
        expected = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}.get(str(typ), None)
        if expected and not isinstance(p[key], expected):
            errors.append({"code": "V6", "detail": f"参数 {key} 类型应为 {typ}"})
    return {"ok": not errors, "errors": errors, "template": tpl.get("name")}
