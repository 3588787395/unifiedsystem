"""v1.4 统一体负面清单静态门禁（27e47a §5/§7/§10/§12/§13/§14/§17）。

只对显式声明契约版本 v1.4 的源码执行；旧算子兼容层不在此强制。
所有错误码稳定可测；linter 只读，不改源码/状态。
"""
from __future__ import annotations

import ast
import inspect
from typing import Any, Iterable

FIXED_PRIMITIVES = frozenset({
    "put", "apply_delta", "remove", "upsert", "transition", "stat_inc", "stat_add",
    "stat_observe", "stat_gauge", "register_timer", "cancel_timer", "update_timer",
    "emit", "call_child",
})
FORBIDDEN_IMPORTS = frozenset({"threading", "concurrent", "schedule", "apscheduler", "asyncio"})
FORBIDDEN_CALLS = frozenset({"ThreadPoolExecutor", "ProcessPoolExecutor", "Timer", "schedule"})
FORBIDDEN_IO_CALLS = frozenset({"open", "eval", "exec", "compile", "__import__", "input"})
FORBIDDEN_IO_MODULES = frozenset({"os", "sys", "pathlib", "subprocess", "socket", "requests", "urllib", "http", "shutil", "sqlite3"})


def _call_name(node: ast.Call) -> str:
    f = node.func
    if isinstance(f, ast.Name):
        return f.id
    if isinstance(f, ast.Attribute):
        return f.attr
    return ""


def _is_attr(node: ast.AST, root: str, attr: str) -> bool:
    return isinstance(node, ast.Attribute) and node.attr == attr and isinstance(node.value, ast.Name) and node.value.id == root


def lint_v14_source(source: str, *, folded_children: Iterable[str] = (), declared_outputs: Iterable[str] = (),
                    strict_state: bool = True) -> dict[str, Any]:
    """对单个 fn 源码做 AST 检查；返回 ok/codes/problems。"""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {"ok": False, "codes": ["V14-PARSE"], "problems": [{"code": "V14-PARSE", "lineno": getattr(exc, "lineno", 0), "detail": str(exc)}]}
    problems: list[dict[str, Any]] = []

    def bad(code: str, node: ast.AST, detail: str) -> None:
        problems.append({"code": code, "lineno": getattr(node, "lineno", 0), "detail": detail})

    folded = set(folded_children)
    outputs = set(declared_outputs)
    kind_compares = 0
    for node in ast.walk(tree):
        # R2 效果隔离：fn 只允许改 state + 产出 events，禁止 IO/文件/网络/动态执行/调用其它统一体
        if isinstance(node, ast.Import):
            if any(a.name.split(".")[0] in FORBIDDEN_IO_MODULES for a in node.names):
                bad("V14-NO-IO", node, "R2 禁止 fn 做 IO/访问外部进程、文件或网络")
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in FORBIDDEN_IO_MODULES:
            bad("V14-NO-IO", node, "R2 禁止 fn 做 IO/访问外部进程、文件或网络")
        if isinstance(node, ast.Call) and _call_name(node) in FORBIDDEN_IO_CALLS:
            bad("V14-NO-IO", node, f"R2 禁止动态执行/IO 调用 {_call_name(node)}")
        # 1 第二条调度器/独立算子引擎/线程池/绕开唯一定时器
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] in FORBIDDEN_IMPORTS:
                    bad("V14-NO-SECOND-SCHEDULER", node, f"禁止引入第二调度器/线程池模块: {a.name}")
        if isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in FORBIDDEN_IMPORTS:
            bad("V14-NO-SECOND-SCHEDULER", node, f"禁止引入第二调度器/线程池模块: {node.module}")
        if isinstance(node, ast.Call):
            name = _call_name(node)
            if name in FORBIDDEN_CALLS:
                bad("V14-NO-SECOND-SCHEDULER", node, f"禁止第二定时器/调度器调用 {name}")
            if name == "sleep":
                bad("V14-NO-SECOND-TIMER", node, "禁止 fn 内自建 sleep 定时")
            if name == "register" and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Attribute) and node.func.value.attr == "timer":
                bad("V14-NO-SECOND-TIMER", node, "禁止绕固定原语直接写 engine.timer.register")
            if name in ("get", "pop", "setdefault") and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id in ("globals", "vars"):
                bad("V14-NO-GLOBAL", node, "禁止 fn 遍历/读取全局映射")
            if name == "factory" and isinstance(node.func, ast.Attribute):
                bad("V14-NO-SECOND-ENGINE", node, "禁止在统一体内调用独立算子引擎 factory")
            if name == "next_trigger" or (isinstance(node.func, ast.Name) and node.func.id == "next_trigger"):
                bad("V14-NO-NEXT-TRIGGER", node, "禁止返回/调用 next_trigger")
            if name == "call_child" and node.args:
                cid = node.args[0].value if isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str) else None
                if cid is not None and cid not in folded:
                    bad("V14-CALL-CHILD-NOT-FOLDED", node, f"展开态禁止直接 call_child({cid!r})")
            if name == "emit" and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                port = node.args[0].value
                if outputs and port not in outputs:
                    bad("V14-EMIT-UNDECLARED", node, f"emit 到未声明端口 {port!r}")
            if name == "update" and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id in ("state", "self"):
                bad("V14-NO-SELF-MERGE", node, "禁止统一体自造 state 合并规则（只能调用固定原语）")
            if isinstance(node.func, ast.Attribute) and node.func.attr in ("fn",):
                # 直接 child.fn(...) / other.fn(...) 绕过 call_child
                if isinstance(node.func.value, ast.Name) and node.func.value.id not in ("self",):
                    bad("V14-CALL-CHILD-DIRECT", node, "禁止绕过 call_child 直接调用子体 fn")
        # 2 next_trigger 返回/赋值
        if isinstance(node, ast.Return) and node.value is not None:
            if isinstance(node.value, ast.Name) and node.value.id == "next_trigger":
                bad("V14-NO-NEXT-TRIGGER", node, "禁止返回 next_trigger")
            if isinstance(node.value, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "next_trigger" for k in node.value.keys):
                bad("V14-NO-NEXT-TRIGGER", node, "禁止返回含 next_trigger 的结构")
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "next_trigger":
                    bad("V14-NO-NEXT-TRIGGER", node, "禁止参与定时续订 next_trigger")
        # 3 隐式全局/跨体直接访问
        if isinstance(node, ast.Global):
            bad("V14-NO-GLOBAL", node, "禁止 fn 使用 global 共享可变状态")
        if isinstance(node, ast.Attribute) and node.attr == "bodies" and isinstance(node.value, ast.Name) and node.value.id in ("engine", "e"):
            bad("V14-NO-CROSS-BODY", node, "禁止 fn 直接遍历/访问 engine.bodies")
        if isinstance(node, ast.Attribute) and node.attr == "fn" and isinstance(node.value, ast.Name) and node.value.id not in ("self",):
            bad("V14-CALL-CHILD-DIRECT", node, "禁止绕过 call_child 直接引用/调用子体 fn")
        if isinstance(node, ast.Attribute) and node.attr == "state":
            base = node.value
            if isinstance(base, ast.Name) and base.id not in ("self", "body", "state") and base.id not in ("err",):
                bad("V14-NO-CROSS-BODY", node, f"禁止跨体直接读写 {base.id}.state；跨体只经事件流")
        if isinstance(node, ast.Attribute) and node.attr in ("trace", "event_trace", "op_trace") and isinstance(node.value, ast.Name) and node.value.id == "engine":
            bad("V14-NO-GLOBAL-TRAVERSE", node, f"禁止遍历引擎全局 {node.attr}")
        # 4 自造合并规则 / 绕过原语直接改 state
        if strict_state and isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for t in targets:
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id in ("state", "body"):
                    bad("V14-STATE-DIRECT-WRITE", node, "禁止绕过固定原语直接 state[...] 写")
                if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "state":
                    bad("V14-STATE-DIRECT-WRITE", node, "禁止绕过固定原语直接 state.attr 写")
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Subscript) and isinstance(t.value.value, ast.Name) and t.value.value.id == "state":
                    if isinstance(t.value.slice, ast.Constant) and t.value.slice.value == "B":
                        bad("V14-B-RUNTIME-MUTATION", node, "禁止运行时热改 B 槽")
        if isinstance(node, ast.Attribute) and node.attr == "update" and isinstance(node.value, ast.Name) and node.value.id == "state":
            bad("V14-NO-SELF-MERGE", node, "禁止统一体自造 state 合并规则")
        if isinstance(node, ast.Delete):
            for t in node.targets:
                if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == "state":
                    bad("V14-STATE-DIRECT-WRITE", node, "禁止绕过固定原语直接 del state[...]")
        # 5 fn 内按角色/类型分派；fn 名/字符串分派
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Call):
            if isinstance(node.left.func, ast.Attribute) and node.left.func.attr == "get" and isinstance(node.left.func.value, ast.Name) and node.left.func.value.id in ("event", "payload"):
                if node.left.args and isinstance(node.left.args[0], ast.Constant) and node.left.args[0].value in ("kind", "role", "type"):
                    kind_compares += 1
        if isinstance(node, ast.Compare) and any(isinstance(c, ast.Constant) and c.value in ("fn", "fn_name", "fnRef") for c in [node.left, *node.comparators]):
            bad("V14-NO-STRING-FN-DISPATCH", node, "禁止按函数名字符串分派")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" and len(node.args) >= 2:
            if isinstance(node.args[1], ast.Name):
                bad("V14-NO-STRING-FN-DISPATCH", node, "禁止按动态函数名字符串分派")
        # 6 绕过 emit 直接 append 产出（严格态）
        if strict_state and isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ("append", "extend"):
            if isinstance(node.func.value, ast.Name) and node.func.value.id in ("outputs", "events", "out"):
                if node.args and isinstance(node.args[0], ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "stream" for k in node.args[0].keys):
                    bad("V14-EMIT-BYPASS", node, "禁止绕过固定 emit 自造产出结构")
        # 7 纯组织容器写 L/E/S 槽（通过显式 state 写入已捕获；再查槽常量写入）
        # 8 统计跨体共享可变状态：识别全局可变 dict 定义
    if kind_compares >= 2:
        bad_code = "V14-NO-ENGINE-DISPATCH"
        problems.append({"code": bad_code, "lineno": 1, "detail": f"fn 内按 kind/role 分支 {kind_compares} 次（疑似引擎级分派）"})
    # 9 模块级可变缓存（隐式全局缓存/跨调用缓存）
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            val = stmt.value
            if isinstance(val, (ast.Dict, ast.List, ast.Set)) or (isinstance(val, ast.Call) and _call_name(val) in ("dict", "list", "set", "OrderedDict", "defaultdict")):
                problems.append({"code": "V14-NO-IMPLICIT-CACHE", "lineno": getattr(stmt, "lineno", 0), "detail": "禁止模块级可变缓存/隐式全局状态"})
    codes = sorted({p["code"] for p in problems})
    return {"ok": not problems, "codes": codes, "problems": problems}


def lint_v14_callable(fn: Any, **kw: Any) -> dict[str, Any]:
    try:
        src = inspect.getsource(fn)
    except (OSError, TypeError) as exc:
        return {"ok": False, "codes": ["V14-SOURCE-UNAVAILABLE"], "problems": [{"code": "V14-SOURCE-UNAVAILABLE", "lineno": 0, "detail": str(exc)}]}
    # 去掉公共缩进
    import textwrap
    return lint_v14_source(textwrap.dedent(src), **kw)


def lint_v14_config(config: dict[str, Any], resolver_source: Any = None) -> dict[str, Any]:
    """只检查显式声明 advanced.contract=v1.4 的体；旧兼容体跳过。"""
    problems: list[dict[str, Any]] = []
    checked = 0
    for body in config.get("bodies") or []:
        adv = body.get("advanced") if isinstance(body.get("advanced"), dict) else {}
        if adv.get("contract") != "v1.4":
            continue
        checked += 1
        fn = body.get("fn")
        func = resolver_source(fn) if callable(resolver_source) and isinstance(fn, str) else resolver_source
        if not callable(func) and adv.get("source"):
            res = lint_v14_source(str(adv["source"]), folded_children=adv.get("folded_children") or [], declared_outputs=[p.get("stream") for p in (body.get("produce") or []) if isinstance(p, dict)])
        elif callable(func):
            res = lint_v14_callable(func, folded_children=adv.get("folded_children") or [], declared_outputs=[p.get("stream") for p in (body.get("produce") or []) if isinstance(p, dict)])
        else:
            res = {"ok": True, "codes": [], "problems": []}
        for p in res.get("problems") or []:
            problems.append({"body": body.get("id"), **p})
    return {"ok": not problems, "checked": checked, "codes": sorted({p["code"] for p in problems}), "problems": problems}
