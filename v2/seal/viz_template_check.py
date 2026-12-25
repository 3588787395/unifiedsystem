"""可视化模板 V1–V6 强制检查（TXT-68 / TXT-126）。"""
from __future__ import annotations
import ast, time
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
    candidates = [t for t in rows if isinstance(t.get("applies_to"), list) and category in t.get("applies_to")]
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
    _raw_defaults = tpl.get("defaults")
    if _raw_defaults is None:
        _defaults = {}
    elif not isinstance(_raw_defaults, dict):
        errors.append({"code": "V6", "detail": "defaults 必须为对象"})
        _defaults = {}
    else:
        _defaults = dict(_raw_defaults)
    p = dict(_defaults)
    if params is not None and not isinstance(params, dict):
        errors.append({"code": "V6", "detail": "params 必须为对象"})
    elif params:
        p.update(params)
    _safe = {"str": str, "int": int, "float": float, "bool": bool, "len": len, "min": min, "max": max, "sum": sum, "sorted": sorted, "round": round, "abs": abs}
    _render_ast = None
    if isinstance(tpl.get("render"), str) and not any(e["code"] == "V4" for e in errors):
        try: _render_ast = ast.parse(tpl["render"], mode="eval")
        except SyntaxError: _render_ast = None
    def _mk_render(base):
        def _render(*args, **kw):
            if _render_ast is None: raise ValueError("render 无效")
            vals = {**_safe, **base, **kw}
            for key, val in zip(list(slot), args): vals[key] = val
            return eval(compile(_render_ast, "<render>", "eval"), {"__builtins__": {}}, vals)
        return _render
    _render = _mk_render(p)
    _render_default = _mk_render(_defaults)
    st = tpl.get("self_test")
    ok_test = False
    if callable(st):
        ok_test = False  # 纯配置禁止可调用 self_test（无法静态验证/变异鉴别）
    elif isinstance(st, str):
        try:
            tree = ast.parse(st, mode="eval")
            has_runtime_ref = any(isinstance(n, (ast.Call, ast.Name, ast.Attribute)) and (not isinstance(n, ast.Name) or n.id not in {"True", "False", "None"}) for n in ast.walk(tree))
            if has_runtime_ref and not any(isinstance(n, (ast.Attribute, ast.Lambda)) for n in ast.walk(tree)):
                _code = compile(tree, "<self_test>", "eval")
                def _eval_st(_d, _mut=False):
                    try:
                        return eval(_code, {"__builtins__": {}}, {**_safe, **_d, "render": _mk_render(_d)}) is True
                    except Exception:
                        return False  # 自测/变异求值抛错均不通过；变异时即视为被杀死
                ok_test = _eval_st(_defaults) is True
                if ok_test:
                    mutated = []
                    for _k, _v in _defaults.items():
                        if isinstance(_v, str): _mv = "__mutated__"
                        elif isinstance(_v, bool): _mv = not _v
                        elif isinstance(_v, int): _mv = _v + 1
                        elif isinstance(_v, float): _mv = _v + 1.5
                        elif isinstance(_v, list): _mv = []
                        elif isinstance(_v, dict): _mv = {}
                        else: _mv = "x"
                        mutated.append(_eval_st({**_defaults, _k: _mv}, True))
                    ok_test = any(m is False for m in mutated)
        except Exception:
            ok_test = False
    if not ok_test:
        errors.append({"code": "V5", "detail": "self_test 未实际运行或未返回 True"})
    for key, typ in slot.items():
        if key not in p:
            errors.append({"code": "V6", "detail": f"缺少参数 {key}"}); continue
        expected = {"str": str, "int": int, "float": (int, float), "bool": bool, "list": list, "dict": dict}.get(str(typ), None)
        if expected and not isinstance(p[key], expected):
            errors.append({"code": "V6", "detail": f"参数 {key} 类型应为 {typ}"})
    # 元测试：render 可求值且结果为字符串/数字；anomaly_rules 规则全部可调用且通过
    if not any(e["code"] == "V4" for e in errors) and isinstance(tpl.get("render"), str):
        try:
            _val = _render()
            if not isinstance(_val, (str, int, float, bool, list, dict)):
                errors.append({"code": "V4", "detail": "render 求值结果类型非法"})
        except Exception as exc:
            errors.append({"code": "V4", "detail": f"render 元测试求值失败: {exc}"})
    _rules = tpl.get("anomaly_rules") or []
    if not isinstance(_rules, list):
        errors.append({"code": "V5", "detail": "anomaly_rules 必须为列表"})
        _rules = []
    for i, rule in enumerate(_rules):
        ok_rule = False
        if callable(rule):
            ok_rule = False  # 纯配置禁止可调用规则
        elif isinstance(rule, str):
            try:
                _tree = ast.parse(rule, mode="eval")
                if not any(isinstance(n, (ast.Call, ast.Attribute, ast.Lambda)) for n in ast.walk(_tree)):
                    _safe = {"str": str, "int": int, "float": float, "bool": bool, "len": len, "min": min, "max": max, "sum": sum, "sorted": sorted, "round": round, "abs": abs}
                    ok_rule = bool(eval(compile(_tree, "<anomaly_rule>", "eval"), {"__builtins__": {}}, {**_safe, **p}))
            except Exception: ok_rule = False
        if not ok_rule:
            errors.append({"code": "V5", "detail": f"anomaly_rules[{i}] 元测试未通过"})
    return {"ok": not errors, "errors": errors, "template": tpl.get("name")}


_LAST_TEMPLATE_TEST_RESULTS: list[dict[str, Any]] = []


def template_self_test_events(templates: Any, categories: list[str]) -> list[dict[str, Any]]:
    """通过 EnvelopeFactory 产出正式 8 字段 TestResultEvent，并记录到统一结果登记表。"""
    from ..engine.envelope import EnvelopeFactory
    factory = EnvelopeFactory()
    events: list[dict[str, Any]] = []
    global _LAST_TEMPLATE_TEST_RESULTS
    _LAST_TEMPLATE_TEST_RESULTS = []
    from ..runtime.test_registry import discard_test_results
    discard_test_results(lambda e: str((e.get("payload") or {}).get("test_id", "")).startswith("viz_template::"))
    for cat in sorted(set(categories)):
        res = check_visual_templates(templates, cat)
        payload = {"test_id": f"viz_template::{cat}", "all_ok": bool(res["ok"]), "template": res.get("template"),
                   "checks": [{"name": e["code"], "ok": False, "detail": e["detail"]} for e in res["errors"]] or [{"name": "V1-V6", "ok": True}]}
        env = factory.make("Event", "TestResultEvent", "meta.self", payload, ts=time.time())
        _ev = env.as_dict()
        events.append(_ev)
        _LAST_TEMPLATE_TEST_RESULTS.append(payload)
        from ..runtime.test_registry import register_test_event
        register_test_event(_ev)
    return events


def last_template_test_results() -> list[dict[str, Any]]:
    return list(_LAST_TEMPLATE_TEST_RESULTS)
