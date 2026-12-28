"""自动扫描真实源码，并把每个模块/类/函数映射到活的生命系统十环（实时、零游离）。

唯一事实来源：
- ``v2/living_system/life_model.json``：架构 v3.0 的十环、99 条约束成就与基线职责模型；
- 当前仓库的真实 Python AST：模块/类/函数/方法/嵌套闭包、签名、行号、调用关系。
新函数自动归类（同文件/同模块基线环 → 路径规则 → 治理环兜底），删除的函数不残留。
"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

MODEL_PATH = Path(__file__).resolve().parent / "life_model.json"
ARCH_PATH = Path(__file__).resolve().parent / "life_architecture.json"
ROOT = Path(__file__).resolve().parents[2]
EXCLUDE_PARTS = {".git", "__pycache__", ".pytest_cache", ".trae", "node_modules", ".venv", ".mypy_cache"}
TIER_LABELS = {
    "runtime": "运行体",
    "tools": "治理工具",
    "tests": "测试验证",
    "evidence": "证据脚本",
}
TIER_ORDER = ("runtime", "tools", "tests", "evidence")
TIER_STATUS = {
    "runtime": "核心流程",
    "tools": "治理/证据支撑",
    "tests": "验证/代际保真",
    "evidence": "证据归档（非运行）",
}
_LOCK = threading.Lock()
_CACHE: dict[str, Any] = {"sig": None, "data": None}
_MODEL_CACHE: dict[str, Any] | None = None
_ARCH_CACHE: dict[str, Any] | None = None


def _load_model() -> dict[str, Any]:
    global _MODEL_CACHE
    if _MODEL_CACHE is None:
        _MODEL_CACHE = json.loads(MODEL_PATH.read_text(encoding="utf-8"))
    return _MODEL_CACHE


def _load_arch() -> dict[str, Any]:
    global _ARCH_CACHE
    if _ARCH_CACHE is None:
        _ARCH_CACHE = json.loads(ARCH_PATH.read_text(encoding="utf-8"))
    return _ARCH_CACHE


def _tier_for(rel: str) -> str:
    p = rel.replace("\\", "/")
    if p.startswith("v2/tests/") or p.startswith("tests/"):
        return "tests"
    if p.startswith("v2/tools/") or p.startswith("tools/"):
        return "tools"
    if p.startswith("v2/evidence/") or p.startswith("evidence/"):
        return "evidence"
    return "runtime"


def _group_for(rel: str) -> str:
    p = rel.replace("\\", "/")
    parts = p.split("/")
    if len(parts) >= 3 and parts[0] == "v2":
        return parts[1]
    if len(parts) >= 2 and parts[0] in ("tests", "tools", "evidence"):
        return parts[0]
    return parts[0] if len(parts) > 1 else "root"


# 根目录旧构型（经典统一体系统）与 R114 新增模块的明确归档：
# 每个文件按真实职责落到生命环，不落“默认兜底”，避免把整仓函数粗放归到同一环。
_MODULE_HINTS: dict[str, tuple[str, str]] = {
    "run.py": ("LS-10", "自动规则：系统服务与工作台入口"),
    "engine/core.py": ("LS-02", "自动规则：引擎核心循环"),
    "engine/envelope.py": ("LS-03", "自动规则：事件信封与信号"),
    "engine/trace.py": ("LS-03", "自动规则：运行追踪信号"),
    "engine/time_source.py": ("LS-04", "自动规则：时间源与节律"),
    "engine/store.py": ("LS-05", "自动规则：事件存储记忆"),
    "engine/body.py": ("LS-05", "自动规则：状态字节序列化记忆"),
    "runtime/streams.py": ("LS-04", "自动规则：流与背压内稳"),
    "runtime/partition.py": ("LS-04", "自动规则：分区调度内稳"),
    "runtime/fault.py": ("LS-07", "自动规则：故障隔离韧性"),
    "plan/meta_proto_mini_engine.py": ("LS-02", "自动规则：引擎原型代谢"),
    "market/tdx.py": ("LS-01", "自动规则：外部行情摄入边界"),
    "hooks/verify_staged.py": ("LS-10", "自动规则：暂存校验治理"),
    "hooks/install.py": ("LS-06", "自动规则：保护锁免疫"),
    "fixtures.py": ("LS-08", "自动规则：示例夹具验证"),
    "v2/core/six_slot.py": ("LS-01", "自动规则：六槽状态契约边界"),
    "v2/runtime/refactor_gates.py": ("LS-06", "自动规则：重构演化门禁免疫"),
    "bodies/business.py": ("LS-02", "自动规则：业务代谢算子链"),
    "bodies/pool_demo.py": ("LS-02", "自动规则：池演示代谢"),
    "bodies/demo.py": ("LS-02", "自动规则：演示业务代谢"),
    "bodies/delay.py": ("LS-04", "自动规则：延迟反馈内稳"),
    "bodies/designer.py": ("LS-10", "自动规则：设计器治理"),
    "bodies/collab.py": ("LS-10", "自动规则：协作治理"),
    "bodies/ai_gateway.py": ("LS-10", "自动规则：AI 网关治理"),
    "bodies/registry.py": ("LS-10", "自动规则：注册表治理"),
    "bodies/definition_browser.py": ("LS-03", "自动规则：定义浏览感知"),
    "bodies/view.py": ("LS-03", "自动规则：视图感知"),
    "bodies/monitor.py": ("LS-03", "自动规则：监控感知"),
    "bodies/replay.py": ("LS-03", "自动规则：回放感知"),
    "bodies/audit.py": ("LS-05", "自动规则：审计记忆"),
    "bodies/gate.py": ("LS-06", "自动规则：门禁免疫"),
    "bodies/tester.py": ("LS-08", "自动规则：测试验证繁殖"),
    "bodies/generator.py": ("LS-08", "自动规则：生成繁殖"),
    "config/designer.py": ("LS-10", "自动规则：配置设计器治理"),
    "config/cli.py": ("LS-10", "自动规则：配置 CLI 治理"),
    "config/linter.py": ("LS-06", "自动规则：配置校验免疫"),
    "config/safefixes.py": ("LS-06", "自动规则：安全修复免疫"),
    "config/xvalidate.py": ("LS-06", "自动规则：交叉校验免疫"),
    "config/generate.py": ("LS-08", "自动规则：配置生成繁殖"),
    "config/migration.py": ("LS-08", "自动规则：配置迁移繁殖"),
    "config/testing.py": ("LS-08", "自动规则：配置测试验证"),
}


def _auto_ring(rel: str, tier: str, qualname: str) -> tuple[str, str]:
    """确定性自动归类：无基线时按真实路径职责落到生命环，保证绝不会游离。"""
    p = rel.replace("\\", "/").lower()
    q = qualname.lower()
    hint = _MODULE_HINTS.get(p)
    if hint:
        return hint
    if tier == "tests":
        return "LS-08", "自动规则：测试与代际验证"
    if tier == "evidence":
        return "LS-05", "自动规则：证据归档记忆"
    if tier == "tools":
        return "LS-10", "自动规则：治理与审查工具"
    rules = (
        (("core/protocol", "seal/formation", "seal/body_form", "seal/port", "seal/properties", "boundary", "port_registry"), "LS-01", "自动规则：边界与选择"),
        (("engine/bus", "engine/engine", "backpressure", "resources/loader", "resources/operators", "metabolism"), "LS-02", "自动规则：能量与代谢"),
        (("ui/", "terminal/", "observer", "observation", "debug_panel", "visual", "trading_data"), "LS-03", "自动规则：感知与信号"),
        (("control", "timer", "homeostasis"), "LS-04", "自动规则：内稳态与节律"),
        (("snapshot", "seed", "evolution", "_fcntl", "test_registry", "memory"), "LS-05", "自动规则：记忆与遗传"),
        (("v14_linter", "life_gate", "escape_gate", "invariants", "immune", "seal/viz_template_check"), "LS-06", "自动规则：免疫与完整性"),
        (("resilience", "rollback", "restore", "recovery", "repair"), "LS-07", "自动规则：修复与韧性"),
        (("meta/", "pipeline", "artifacts/", "generate", "workbench", "compile"), "LS-08", "自动规则：繁殖与生成"),
        (("state_machine", "lifecycle", "delete", "archive", "retire", "death"), "LS-09", "自动规则：死亡与退役"),
        (("ai_", "review", "governance", "claims", "human_review"), "LS-10", "自动规则：演化与治理"),
    )
    if p.startswith("bodies/"):
        return "LS-02", "自动规则：业务算子代谢"
    if p.startswith("config/"):
        return "LS-01", "自动规则：配置与定义边界"
    if p.startswith("formulas/") or p.startswith("sdk/"):
        return "LS-02", "自动规则：公式与算子代谢"
    if p.startswith("backtest/"):
        return "LS-08", "自动规则：回测与代际验证"
    hay = p + " " + q
    for keys, ring, basis in rules:
        if any(k in hay for k in keys):
            return ring, basis
    if tier == "runtime":
        if p.startswith("v2/living_system/"):
            return "LS-03", "自动规则：系统自感知说明书"
        return "LS-01", "自动规则：运行体默认边界"
    return "LS-10", "自动规则：默认治理兜底"


class _Scanner(ast.NodeVisitor):
    def __init__(self, rel: str) -> None:
        self.rel = rel
        self.classes: list[dict[str, Any]] = []
        self.functions: list[dict[str, Any]] = []
        self._scope: list[tuple[str, str]] = []  # (kind, name)
        self._fn_stack: list[dict[str, Any]] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        parent_names = [n for _, n in self._scope]
        qual = ".".join(parent_names + [node.name]) if parent_names else node.name
        self.classes.append({
            "file": self.rel, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno),
            "qualname": qual, "name": node.name, "doc": (ast.get_docstring(node) or "").strip(),
            "method_count": sum(isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)) for x in node.body),
        })
        self._scope.append(("class", node.name))
        self.generic_visit(node)
        self._scope.pop()

    def _visit_fn(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        parent_kinds = [k for k, _ in self._scope]
        names = [n for _, n in self._scope]
        if parent_kinds and parent_kinds[-1] == "class":
            stype = "method"
            qual = ".".join(names + [node.name])
            cls_name = names[-1] if names else ""
        elif any(k == "function" for k in parent_kinds):
            stype = "nested_function"
            qual = ".".join(names) + ".<locals>." + node.name
            cls_name = ""
        else:
            stype = "function"
            qual = ".".join(names + [node.name]) if names else node.name
            cls_name = ""
        try:
            sig = ast.unparse(node.args)
        except Exception:
            sig = ""
        entry = {
            "file": self.rel, "line": node.lineno, "end_line": getattr(node, "end_lineno", node.lineno),
            "symbol_type": stype, "class": cls_name, "qualname": qual, "name": node.name,
            "signature": sig, "doc": (ast.get_docstring(node) or "").strip(), "_raw_callees": set(),
        }
        self.functions.append(entry)
        self._scope.append(("function", node.name))
        self._fn_stack.append(entry)
        self.generic_visit(node)
        self._fn_stack.pop()
        self._scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_fn(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_fn(node)

    def visit_Call(self, node: ast.Call) -> None:
        if self._fn_stack:
            fn = node.func
            name = ""
            if isinstance(fn, ast.Name):
                name = fn.id
            elif isinstance(fn, ast.Attribute):
                name = fn.attr
            if name:
                cs = self._fn_stack[-1]["_raw_callees"]
                if len(cs) < 80:
                    cs.add(name)
        self.generic_visit(node)


def _git_py_files(root: Path) -> list[Path] | None:
    """Git 仓库快路径：`git ls-files -- '*.py'` 只取已跟踪源码（毫秒级）。

    非 Git 目录（临时 mini 仓库/审查夹具）返回 None，回退 os.walk。
    未被跟踪的临时/审计脚本不属于生产说明书范围（VERDICT-99 M-04 性能边界）。
    """
    if not (root / ".git").exists():
        return None
    try:
        import subprocess
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z", "--", "*.py"],
                             capture_output=True, timeout=30, check=True).stdout.decode("utf-8")
    except Exception:
        return None
    files = [root / rel for rel in out.split("\0") if rel]
    files = [p for p in files if not any(part in EXCLUDE_PARTS for part in p.relative_to(root).parts)]
    return sorted((p for p in files if p.is_file()), key=lambda x: x.as_posix())


def _iter_py_files(root: Path) -> list[Path]:
    fast = _git_py_files(root)
    if fast is not None:
        return fast
    files: list[Path] = []
    import os
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDE_PARTS)
        for name in filenames:
            if name.endswith(".py"):
                files.append(Path(dirpath) / name)
    return sorted(files, key=lambda x: x.as_posix())


def _baseline_indexes(model: dict[str, Any]) -> tuple[dict[str, Any], dict[tuple[str, str, str], list[dict[str, Any]]], dict[tuple[str, str], list[dict[str, Any]]]]:
    mods = {str(m.get("file") or ""): m for m in model.get("baseline_modules", [])}
    by_name: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    by_qual: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for f in model.get("baseline_functions", []):
        by_name[(str(f.get("file") or ""), str(f.get("symbol_type") or ""), str(f.get("name") or ""))].append(f)
        q = str(f.get("qualname") or "").replace(".<locals>..", ".<locals>.")
        by_qual[(str(f.get("file") or ""), q)].append(f)
    for v in by_name.values():
        v.sort(key=lambda x: int(x.get("line") or 0))
    for v in by_qual.values():
        v.sort(key=lambda x: int(x.get("line") or 0))
    return mods, by_name, by_qual


_REF_RE = re.compile(r"`([^`]+)`")
_LS_ID_RE = re.compile(r"(LC-\d{2}|LF-\d{2})")


def _ref_tokens(value: Any) -> list[str]:
    """从架构文档单元格中取出反引号里的真实代码路径（去掉 ::符号 与 :行号）。"""
    out: list[str] = []
    for m in _REF_RE.findall(str(value or "")):
        t = m.strip().split("::", 1)[0].strip()
        t = re.sub(r":\d+(?:-\d+)?$", "", t)
        if not t or t.startswith("http"):
            continue
        if "/" in t or t.endswith(".py"):
            out.append(t.lstrip("./"))
    return out


def _resolve_token_files(tokens: list[str], module_files: set[str]) -> list[str]:
    found: set[str] = set()
    for t in tokens:
        if t in module_files:
            found.add(t)
            continue
        if "/" in t:
            for f in module_files:
                if f.startswith(t):
                    found.add(f)
    return sorted(found)


def _build_arch_view(arch: dict[str, Any], modules: list[dict[str, Any]], functions: list[dict[str, Any]]) -> dict[str, Any]:
    """把架构文档表格与原仓真实模块/函数自动绑定：每行附 _files 与 _func_count。"""
    module_files = {m["file"] for m in modules}
    per_file: Counter[str] = Counter(f["file"] for f in functions)
    out: dict[str, Any] = {}
    for key, val in arch.items():
        if key.startswith("_"):
            continue
        if isinstance(val, list) and val and isinstance(val[0], dict):
            rows = []
            for row in val:
                toks: list[str] = []
                for v in row.values():
                    if isinstance(v, str):
                        toks.extend(_ref_tokens(v))
                files = _resolve_token_files(toks, module_files)
                rows.append({**row, "_files": files[:40], "_func_count": int(sum(per_file.get(f, 0) for f in files))})
            out[key] = rows
        else:
            out[key] = val
    return out


def _build_lc_lf_index(model: dict[str, Any], ring_defs: list[dict[str, Any]]) -> dict[str, Any]:
    """LC-01…13 / LF-01…15 → 承载它们生命环（来自各环 lc_lf 字段）。"""
    index: dict[str, dict[str, Any]] = {}
    for rid in [f"LC-{i:02d}" for i in range(1, 14)] + [f"LF-{i:02d}" for i in range(1, 16)]:
        index[rid] = {"id": rid, "rings": []}
    for r in ring_defs:
        ids = _LS_ID_RE.findall(str(r.get("lc_lf") or ""))
        for cid in ids:
            if cid in index:
                index[cid]["rings"].append(r["code"])
    return index


def _resolve_life_process(model: dict[str, Any], functions: list[dict[str, Any]], rings: dict[str, Any]) -> dict[str, Any]:
    """42 步关键链路（架构文档附-3.1）逐条绑定当前仓库真实函数；函数若被删除/改名如实记 exists=false。"""
    by_id = {f["id"]: f for f in functions}
    by_file_q: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    by_file_name: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for f in functions:
        by_file_q[(f["file"], f["qualname"])].append(f)
        by_file_name[(f["file"], f["name"])].append(f)
    steps: list[dict[str, Any]] = []
    resolved = 0
    for s in model.get("key_chain", []):
        fid = str(s.get("id") or "")
        f = by_id.get(fid)
        basis = "id"
        if f is None or f.get("file") != s.get("file"):
            cand = by_file_q.get((str(s.get("file") or ""), str(s.get("qualname") or "")))
            if not cand:
                cand = by_file_name.get((str(s.get("file") or ""), str(s.get("qualname") or "").split(".")[-1]))
            f = cand[0] if cand else None
            basis = "file+qualname"
        if f is not None:
            resolved += 1
        ls = str(f.get("primary_ls")) if f else str(s.get("primary_ls") or "")
        steps.append({
            "step": int(s.get("step") or len(steps) + 1),
            "stage": str(s.get("stage") or ""),
            "doc_file": str(s.get("file") or ""),
            "doc_qualname": str(s.get("qualname") or ""),
            "exists": f is not None,
            "found_by": basis if f is not None else "",
            "function_id": f.get("id") if f else "",
            "file": f.get("file") if f else str(s.get("file") or ""),
            "qualname": f.get("qualname") if f else str(s.get("qualname") or ""),
            "name": f.get("name") if f else str(s.get("qualname") or "").split(".")[-1],
            "line": f.get("line") if f else 0,
            "signature": f.get("signature") if f else "",
            "doc": _doc_line(f.get("doc") or "") if f else "",
            "primary_ls": ls,
            "life_system": str(f.get("life_system")) if f else str((rings.get(ls) or {}).get("name") or ""),
        })
    steps.sort(key=lambda x: x["step"])
    return {"steps": steps, "total": len(steps), "resolved": resolved, "all_resolved": resolved == len(steps) and len(steps) > 0}


def _duplicate_definitions(functions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同一文件内完全同签名（同名同参数）的重复定义 = 残留零散。属性 getter/setter 签名不同，不算重复。"""
    seen: dict[tuple[str, str, str], dict[str, Any]] = {}
    dups: list[dict[str, Any]] = []
    for f in functions:
        key = (f["file"], f["qualname"], str(f.get("signature") or ""))
        if key in seen:
            dups.append({"file": f["file"], "qualname": f["qualname"], "line": f["line"], "first_line": seen[key]["line"], "signature": f.get("signature") or ""})
        else:
            seen[key] = f
    return dups


def _doc_line(doc: str, limit: int = 110) -> str:
    first = (doc or "").strip().splitlines()[0].strip() if (doc or "").strip() else ""
    return first[:limit]


def scan_root(root: Path, model: dict[str, Any] | None = None) -> dict[str, Any]:
    """扫描任意根目录的真实 Python AST；测试可用临时目录验证新增/删除自动映射。"""
    root = Path(root).resolve()
    model = model if model is not None else _load_model()
    rings = {r["code"]: r for r in model.get("life_rings", [])}
    mods_base, by_name, by_qual = _baseline_indexes(model)
    files = _iter_py_files(root)
    modules: list[dict[str, Any]] = []
    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []
    parse_errors: list[str] = []
    used_ids: set[str] = set()
    used_base: set[int] = set()  # id(list_obj) of consumed baseline dicts
    name_cursor: dict[tuple[str, str, str], int] = defaultdict(int)

    for path in files:
        rel = path.relative_to(root).as_posix()
        try:
            src = path.read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(src)
        except Exception as exc:
            parse_errors.append(f"{rel}: {type(exc).__name__}: {exc}")
            continue
        module_name = rel[:-3].replace("/", ".")
        tier = _tier_for(rel)
        group = _group_for(rel)
        sc = _Scanner(rel)
        sc.visit(tree)
        mod_base = mods_base.get(rel)
        if mod_base:
            tier = str(mod_base.get("tier") or tier)
            group = str(mod_base.get("group") or group)
        mod_ring = str(mod_base.get("primary_ls") or _auto_ring(rel, tier, "")[0]) if mod_base else _auto_ring(rel, tier, "")[0]
        if mod_ring not in rings:
            mod_ring = "LS-10"
        modules.append({
            "file": rel, "module": module_name, "tier": tier, "group": group,
            "lines": len(src.splitlines()), "class_count": len(sc.classes), "callable_count": len(sc.functions),
            "primary_ls": mod_ring, "life_system": rings[mod_ring]["name"],
            "status": str((mod_base or {}).get("status") or TIER_STATUS.get(tier, "核心流程")),
            "role": str((mod_base or {}).get("role") or f"{module_name} 自动扫描模块"),
        })

        # 基线类按文件+限定名匹配；新类自动继承模块主环
        by_base_class = {str(c.get("qualname") or ""): c for c in model.get("baseline_classes", []) if str(c.get("file") or "") == rel}
        for c in sc.classes:
            cbase = by_base_class.get(c["qualname"])
            ls = str((cbase or {}).get("primary_ls") or mod_ring)
            if ls not in rings:
                ls = mod_ring
            classes.append({
                "id": f"C-{hashlib.sha1((rel + '::' + c['qualname']).encode()).hexdigest()[:8]}",
                "file": rel, "line": c["line"], "end_line": c["end_line"], "qualname": c["qualname"],
                "name": c["name"], "doc": _doc_line(c["doc"]), "tier": tier,
                "primary_ls": ls, "life_system": rings[ls]["name"], "mapping_basis": "架构基线" if cbase else "自动规则",
            })

        # 函数：优先按规范化限定名精确匹配；嵌套/同名重载再按同名字最近行号匹配
        sc.functions.sort(key=lambda x: (int(x["line"]), x["qualname"]))
        for f in sc.functions:
            key = (rel, f["symbol_type"], f["name"])
            base = None
            nq = f["qualname"].replace(".<locals>..", ".<locals>.")
            for cand in by_qual.get((rel, nq), []):
                if id(cand) not in used_base:
                    base = cand
                    break
            if base is None:
                arr = [x for x in (by_name.get(key) or []) if id(x) not in used_base]
                if arr:
                    base = min(arr, key=lambda x: abs(int(x.get("line") or 0) - int(f["line"])))
            if base is not None:
                used_base.add(id(base))

            if base is not None:
                ls = str(base.get("primary_ls") or mod_ring)
                if ls not in rings:
                    ls = mod_ring
                fid = str(base.get("id") or "")
                if not fid or fid in used_ids:
                    fid = "A" + hashlib.sha1((rel + "::" + f["qualname"] + "::" + str(f["line"])).encode()).hexdigest()[:8]
                entry = {
                    "id": fid, "tier": tier, "group": group, "file": rel, "module": module_name,
                    "line": f["line"], "end_line": f["end_line"], "symbol_type": f["symbol_type"],
                    "class": f["class"], "qualname": f["qualname"], "name": f["name"],
                    "signature": f["signature"], "doc": f["doc"],
                    "primary_ls": ls, "life_system": rings[ls]["name"],
                    "lc_lf": str(base.get("lc_lf") or rings[ls].get("lc_lf") or ""),
                    "constraint": str(base.get("constraint") or rings[ls].get("constraint") or ""),
                    "responsibility": str(base.get("responsibility") or (_doc_line(f["doc"]) or f"{f['name']}：{rings[ls]['desc']}")),
                    "constraint_achievement": str(base.get("constraint_achievement") or rings[ls].get("achievement") or ""),
                    "contribution": str(base.get("contribution") or f"{rings[ls]['name']}：{rings[ls].get('achievement') or ''}"),
                    "status": str(base.get("status") or TIER_STATUS.get(tier, "核心流程")),
                    "disposition": str(base.get("disposition") or "保留"),
                    "improvement": str(base.get("improvement") or "—"),
                    "mapping_basis": "架构基线匹配",
                    "_raw_callees": sorted(f["_raw_callees"]),
                }
            else:
                ls, basis = _auto_ring(rel, tier, f["qualname"])
                if mod_base and str(mod_base.get("primary_ls") or "") in rings:
                    ls = str(mod_base["primary_ls"])
                    basis = "自动规则：继承同模块主环"
                if ls not in rings:
                    ls = "LS-10"
                fid = "A" + hashlib.sha1((rel + "::" + f["qualname"]).encode()).hexdigest()[:8]
                if fid in used_ids:
                    fid = "A" + hashlib.sha1((rel + "::" + f["qualname"] + "::" + str(f["line"])).encode()).hexdigest()[:8]
                resp = _doc_line(f["doc"]) or f"{f['name']}：{rings[ls]['desc']}"
                entry = {
                    "id": fid, "tier": tier, "group": group, "file": rel, "module": module_name,
                    "line": f["line"], "end_line": f["end_line"], "symbol_type": f["symbol_type"],
                    "class": f["class"], "qualname": f["qualname"], "name": f["name"],
                    "signature": f["signature"], "doc": f["doc"],
                    "primary_ls": ls, "life_system": rings[ls]["name"],
                    "lc_lf": str(rings[ls].get("lc_lf") or ""), "constraint": str(rings[ls].get("constraint") or ""),
                    "responsibility": resp,
                    "constraint_achievement": str(rings[ls].get("achievement") or ""),
                    "contribution": f"{rings[ls]['name']}：{resp[:80]}",
                    "status": TIER_STATUS.get(tier, "核心流程"), "disposition": "保留", "improvement": "—",
                    "mapping_basis": basis,
                    "_raw_callees": sorted(f["_raw_callees"]),
                }
            used_ids.add(entry["id"])
            functions.append(entry)

    # 调用/被调用引用解析（真实 AST 调用名 → 仓库内真实符号）
    by_simple: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_file_name: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for f in functions:
        by_simple[f["name"]].append(f)
        by_file_name[(f["file"], f["name"])].append(f)
    callers: dict[str, list[dict[str, Any]]] = defaultdict(list)
    caller_seen: dict[str, set[str]] = defaultdict(set)
    for f in functions:
        cands: list[dict[str, Any]] = []
        seen: set[str] = set()
        for n in f["_raw_callees"]:
            pool = by_file_name.get((f["file"], n)) or by_simple.get(n, [])
            hit = 0
            for x in pool:
                if x["id"] == f["id"] or x["id"] in seen:
                    continue
                seen.add(x["id"])
                cands.append(x)
                hit += 1
                if hit >= 3 or len(cands) >= 30:
                    break
            if len(cands) >= 30:
                break
        cands = cands[:30]
        f["_callee_ids"] = [x["id"] for x in cands]
        for x in cands:
            if f["id"] not in caller_seen[x["id"]] and len(callers[x["id"]]) < 30:
                caller_seen[x["id"]].add(f["id"])
                callers[x["id"]].append(f)
        f["callees"] = [{"id": x["id"], "qualname": x["qualname"], "name": x["name"], "file": x["file"], "line": x["line"]} for x in cands]
    for f in functions:
        cs = callers.get(f["id"], [])
        f["callers"] = [{"id": x["id"], "qualname": x["qualname"], "name": x["name"], "file": x["file"], "line": x["line"]} for x in cs]
        f["caller_count"] = len(cs)
        f["callee_count"] = len(f.get("callees", []))

    # 统计与完备性
    ring_counts = Counter(f["primary_ls"] for f in functions)
    tier_counts = Counter(f["tier"] for f in functions)
    status_counts = Counter(f["status"] for f in functions)
    orphan_list = [f["id"] for f in functions if f.get("primary_ls") not in rings]
    constraints = model.get("constraints", [])
    ring_constraints = {c: sum(1 for x in constraints if x.get("primary_ls") == c) for c in rings}
    ring_defs = []
    for r in model.get("life_rings", []):
        code = r["code"]
        ring_defs.append({**r, "function_count": ring_counts.get(code, 0), "constraint_count": ring_constraints.get(code, 0)})

    # 架构图：真实层级 → 生命环聚合
    tier_nodes = []
    links_counter: dict[tuple[str, str], int] = defaultdict(int)
    for tier in TIER_ORDER:
        tms = [m for m in modules if m["tier"] == tier]
        tfs = [f for f in functions if f["tier"] == tier]
        groups = Counter(m["group"] for m in tms)
        tier_nodes.append({
            "id": f"tier:{tier}", "tier": tier, "label": TIER_LABELS.get(tier, tier),
            "modules": len(tms), "classes": sum(m["class_count"] for m in tms),
            "functions": len(tfs), "groups": [{"name": k, "modules": v} for k, v in groups.most_common(12)],
        })
        for f in tfs:
            links_counter[(tier, f["primary_ls"])] += 1
    links = [{"source": f"tier:{t}", "target": ring, "tier": t, "ring": ring, "count": n} for (t, ring), n in sorted(links_counter.items())]

    # 生命循环：十环闭合顺序
    ring_codes = [r["code"] for r in model.get("life_rings", [])]
    cycle_nodes = []
    for i, code in enumerate(ring_codes):
        r = rings[code]
        cycle_nodes.append({
            "id": code, "code": code, "order": i + 1, "name": r["name"], "en": r.get("en", ""),
            "lc_lf": r.get("lc_lf", ""), "desc": r.get("desc", ""), "constraint": r.get("constraint", ""),
            "achievement": r.get("achievement", ""), "function_count": ring_counts.get(code, 0),
        })
    cycle_edges = []
    for i, code in enumerate(ring_codes):
        nxt = ring_codes[(i + 1) % len(ring_codes)]
        cycle_edges.append({
            "source": code, "target": nxt,
            "label": f"{rings[code]['name']} → {rings[nxt]['name']}",
            "source_functions": ring_counts.get(code, 0), "target_functions": ring_counts.get(nxt, 0),
        })

    # 可完善聚合与冗余清单（仅当前源码中真实存在的函数）
    imp_groups: dict[str, dict[str, Any]] = {}
    for f in functions:
        imp = str(f.get("improvement") or "").strip()
        if imp and imp != "—":
            g = imp_groups.setdefault(imp, {"improvement": imp, "count": 0, "files": set(), "function_ids": []})
            g["count"] += 1
            g["files"].add(f["file"])
            g["function_ids"].append(f["id"])
    improvements = [{"improvement": g["improvement"], "count": g["count"], "files": sorted(g["files"]), "function_ids": g["function_ids"][:200]} for g in sorted(imp_groups.values(), key=lambda x: (-x["count"], x["improvement"]))]
    redundant = [{
        "id": f["id"], "file": f["file"], "line": f["line"], "qualname": f["qualname"],
        "symbol_type": f["symbol_type"], "status": f["status"], "disposition": f["disposition"],
        "improvement": f["improvement"],
    } for f in functions if f.get("status") == "冗余候选" or ("合并" in str(f.get("disposition") or "")) or ("删除" in str(f.get("disposition") or ""))]
    baseline_redundant_cleaned = []
    for r in model.get("redundant_baseline", []):
        if not any(f["file"] == r.get("file") and (f["qualname"] == r.get("qualname") or f["name"] == r.get("qualname", "").split(".")[-1]) for f in functions):
            baseline_redundant_cleaned.append({**r, "cleaned": True})

    mapped = sum(1 for f in functions if f.get("primary_ls") in rings)
    sum_ring_counts = sum(ring_counts.values())
    dup_defs = _duplicate_definitions(functions)
    arch_view = _build_arch_view(_load_arch(), modules, functions)
    lc_lf_index = _build_lc_lf_index(model, ring_defs)
    life_process = _resolve_life_process(model, functions, rings)
    checks = {
        "all_functions_have_ring": mapped == len(functions),
        "no_orphans": len(orphan_list) == 0,
        "ring_sum_equals_total": sum_ring_counts == len(functions),
        "ten_rings_complete": len(ring_defs) == 10 and [r["code"] for r in ring_defs] == ring_codes,
        "cycle_closed": len(cycle_edges) == 10 and all(e["source"] in rings and e["target"] in rings for e in cycle_edges),
        "constraints_present": len(constraints) > 0,
        "architecture_links_present": len(links) > 0,
        "no_redundant_candidates": len(redundant) == 0,
        "no_duplicate_definitions": len(dup_defs) == 0,
    }
    if Path(root).resolve() == ROOT.resolve():
        # 这两项只对完整仓库（default ROOT）有意义；迷你夹具仓不参与架构主链/文档完备判据
        checks["life_process_resolved"] = life_process["all_resolved"]
        checks["arch_model_complete"] = (
            len(arch_view.get("realms") or []) >= 3 and len(arch_view.get("skandhas") or []) == 5
            and len(arch_view.get("elements") or []) == 4 and len(arch_view.get("five_phases") or []) == 5
            and len(arch_view.get("yin_yang") or []) == 14 and len(arch_view.get("lc") or []) == 13
            and len(arch_view.get("lf") or []) == 15
        )
    stats = {
        "modules": len(modules), "classes": len(classes), "functions": len(functions),
        "mapped": mapped, "orphans": len(orphan_list), "missing": len(functions) - mapped,
        "by_tier": {t: tier_counts.get(t, 0) for t in TIER_ORDER},
        "by_ring": {c: ring_counts.get(c, 0) for c in ring_codes},
        "by_status": dict(status_counts),
        "improvement_functions": sum(g["count"] for g in improvements),
        "redundant_candidates": len(redundant),
        "baseline_redundant_cleaned": len(baseline_redundant_cleaned),
        "constraints": len(constraints),
        "parse_errors": len(parse_errors),
        "mapping_basis": dict(Counter(f["mapping_basis"] for f in functions)),
        "duplicate_definitions": len(dup_defs),
        "life_process_total": life_process["total"],
        "life_process_resolved": life_process["resolved"],
        "arch_lc": len(arch_view.get("lc") or []),
        "arch_lf": len(arch_view.get("lf") or []),
        "arch_linked_rows": sum(1 for k in ("realms", "skandhas", "elements", "five_phases", "sheng", "ke", "lc", "lf") for r in (arch_view.get(k) or []) if r.get("_func_count", 0) > 0),
    }
    return {
        "scanned_at": time.time(), "root": str(root), "model_schema": model.get("schema_version"),
        "stats": stats, "completeness": {"complete": all(checks.values()), "checks": checks, "orphans": orphan_list[:50]},
        "life_rings": ring_defs, "constraints": constraints,
        "architecture": {"tiers": tier_nodes, "rings": [{"id": r["code"], "label": r["name"], "function_count": r["function_count"]} for r in ring_defs], "links": links},
        "cycle": {"nodes": cycle_nodes, "edges": cycle_edges},
        "improvements": improvements, "redundant": redundant, "redundant_cleaned": baseline_redundant_cleaned,
        "parse_errors": parse_errors[:20],
        "duplicate_definitions": dup_defs,
        "arch_model": arch_view, "lc_lf_index": lc_lf_index, "life_process": life_process,
        "_modules": modules, "_classes": classes, "_functions": functions,
    }


def _signature(root: Path) -> tuple[Any, ...]:
    """缓存签名：Git 仓库用「索引 blob sha + 工作区未暂存改动 stat」，跨 clean clone 稳定且毫秒级。"""
    if (root / ".git").exists():
        try:
            import subprocess
            idx = subprocess.run(["git", "-C", str(root), "ls-files", "-s", "-z", "--", "*.py"],
                                 capture_output=True, timeout=30, check=True).stdout.decode("utf-8")
            rows = []
            for entry in idx.split("\0"):
                if not entry:
                    continue
                meta, rel = entry.split("\t", 1)
                if any(part in EXCLUDE_PARTS for part in Path(rel).parts):
                    continue
                parts = meta.split()
                rows.append((rel, parts[1] if len(parts) > 1 else ""))
            diff = subprocess.run(["git", "-C", str(root), "diff", "--name-only", "-z", "--", "*.py"],
                                  capture_output=True, timeout=30, check=True).stdout.decode("utf-8")
            extra = []
            for rel in sorted(x for x in diff.split("\0") if x):
                try:
                    st = (root / rel).stat()
                    extra.append((rel, st.st_mtime_ns, st.st_size))
                except OSError:
                    extra.append((rel, "missing", 0))
            return (tuple(sorted(rows)), tuple(extra))
        except Exception:
            pass
    sig = []
    for p in _iter_py_files(root):
        try:
            st = p.stat()
            sig.append((p.relative_to(root).as_posix(), st.st_mtime_ns, st.st_size))
        except OSError:
            continue
    return tuple(sig)


def _disk_cache_path(root: Path, sig: tuple[Any, ...]) -> Path | None:
    """进程外扫描缓存（/tmp，非仓库文件）：同一签名下冷启动 overview 直接命中，避免 HTTP 超时。"""
    try:
        import tempfile
        key = hashlib.sha1((str(root) + "|" + repr(sig)).encode("utf-8")).hexdigest()
        d = Path(tempfile.gettempdir()) / "v2-living-manual-cache"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{key}.pkl"
    except Exception:
        return None


def get_manual(root: Path | None = None, force: bool = False) -> dict[str, Any]:
    import pickle
    root = Path(root).resolve() if root is not None else ROOT
    sig = _signature(root)
    with _LOCK:
        if not force and _CACHE["data"] is not None and _CACHE["sig"] == sig:
            return _CACHE["data"]
        cp = _disk_cache_path(root, sig)
        if not force and cp is not None and cp.is_file():
            try:
                cached = pickle.loads(cp.read_bytes())
                if isinstance(cached, dict) and cached.get("root") == str(root) and "_functions" in cached:
                    _CACHE["sig"] = sig
                    _CACHE["data"] = cached
                    return cached
            except Exception:
                pass
        data = scan_root(root)
        _CACHE["sig"] = sig
        _CACHE["data"] = data
        if cp is not None:
            try:
                import os
                tmp = cp.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_bytes(pickle.dumps(data, protocol=pickle.HIGHEST_PROTOCOL))
                os.replace(tmp, cp)
            except Exception:
                pass
        return data


def _public_func(f: dict[str, Any], detail: bool = False) -> dict[str, Any]:
    keys = ("id", "tier", "group", "file", "module", "line", "end_line", "symbol_type", "class",
            "qualname", "name", "signature", "doc", "primary_ls", "life_system", "lc_lf", "constraint",
            "responsibility", "constraint_achievement", "contribution", "status", "disposition",
            "improvement", "mapping_basis", "caller_count", "callee_count")
    out = {k: f.get(k) for k in keys}
    if detail:
        out["callers"] = f.get("callers", [])
        out["callees"] = f.get("callees", [])
        out["has_improvement"] = bool(f.get("improvement") and f.get("improvement") != "—")
    else:
        out["has_improvement"] = bool(f.get("improvement") and f.get("improvement") != "—")
    return out


def overview(root: Path | None = None, force: bool = False) -> dict[str, Any]:
    d = get_manual(root, force=force)
    return {
        "ok": True,
        "generated_at": d["scanned_at"],
        "root": d["root"],
        "model": {"schema_version": d["model_schema"], "rings": len(d["life_rings"]), "constraints": len(d["constraints"])},
        "stats": d["stats"],
        "completeness": d["completeness"],
        "life_rings": d["life_rings"],
        "constraints": d["constraints"],
        "architecture": d["architecture"],
        "cycle": d["cycle"],
        "improvements": d["improvements"],
        "redundant": d["redundant"],
        "redundant_cleaned": d["redundant_cleaned"],
        "parse_errors": d["parse_errors"],
        "duplicate_definitions": d["duplicate_definitions"],
        "arch_model": d["arch_model"],
        "lc_lf_index": d["lc_lf_index"],
        "life_process": d["life_process"],
    }


def query_functions(root: Path | None = None, q: str = "", ring: str = "", tier: str = "",
                    status: str = "", improvement: str = "", files: str = "", page: int = 1, page_size: int = 50) -> dict[str, Any]:
    d = get_manual(root)
    funcs = d["_functions"]
    ql = (q or "").strip().lower()
    ring = (ring or "").strip()
    tier = (tier or "").strip()
    status = (status or "").strip()
    file_set = {x.strip() for x in str(files or "").split(",") if x.strip()}
    imp_flag = str(improvement or "").strip().lower() in ("1", "true", "yes", "improved", "has")
    filtered = []
    for f in funcs:
        if ring and f.get("primary_ls") != ring:
            continue
        if tier and f.get("tier") != tier:
            continue
        if file_set and f.get("file") not in file_set:
            continue
        if status and f.get("status") != status:
            continue
        if imp_flag and not (f.get("improvement") and f.get("improvement") != "—"):
            continue
        if ql:
            hay = " ".join(str(f.get(k) or "") for k in ("id", "qualname", "name", "file", "responsibility", "doc", "life_system", "primary_ls", "constraint", "improvement")).lower()
            if ql not in hay:
                continue
        filtered.append(f)
    try:
        page = max(1, int(page))
    except Exception:
        page = 1
    try:
        page_size = max(1, min(500, int(page_size)))
    except Exception:
        page_size = 50
    total = len(filtered)
    pages = max(1, (total + page_size - 1) // page_size)
    if page > pages:
        page = pages
    start = (page - 1) * page_size
    items = [_public_func(f) for f in filtered[start:start + page_size]]
    return {
        "ok": True, "total": total, "page": page, "page_size": page_size, "pages": pages,
        "scanned_at": d["scanned_at"], "functions": items,
        "facets": {
            "rings": d["stats"]["by_ring"],
            "tiers": d["stats"]["by_tier"],
            "statuses": d["stats"]["by_status"],
            "improved": d["stats"]["improvement_functions"],
        },
    }


def function_detail(fid: str, root: Path | None = None) -> dict[str, Any]:
    d = get_manual(root)
    for f in d["_functions"]:
        if f["id"] == fid:
            return {"ok": True, "function": _public_func(f, detail=True)}
    return {"ok": False, "detail": f"未找到函数 {fid}", "function": None}