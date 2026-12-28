#!/usr/bin/env python3
"""静态规范扫描（L2/L10/M4/M6/M7/M5 支撑）：只读源码与配置，输出可复核 JSON。"""
from __future__ import annotations
import ast, hashlib, json, re, sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _files(root: Path, rel: str, pat: str = "*.py") -> list[Path]:
    return sorted(p for p in (root / rel).rglob(pat) if "__pycache__" not in p.parts)


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


# ---------------- L2 手写核心白名单 ----------------
L2_CORE = {
    "engine": ["v2/engine/*.py"],
    "meta": ["v2/meta/*.py", "v2/core/*.py", "v2/seal/formation.py", "v2/seal/body_form.py", "v2/seeds/seed_core.py", "v2/tests/stub.py"],
}


def scan_l2(root: Path = ROOT) -> dict[str, Any]:
    files = []
    for group, pats in L2_CORE.items():
        for pat in pats:
            for p in sorted(root.glob(pat)):
                if p.is_file():
                    files.append({"group": group, "path": p.relative_to(root).as_posix(), "sha256": _sha(p), "lines": len(p.read_text(encoding="utf-8").splitlines())})
    outside = []
    core_symbols = {"Engine": "class Engine", "MetaBody": "class MetaBody", "compile_eliminate": "def compile_eliminate", "derive": "def derive"}
    allowed = {f["path"] for f in files}
    for p in _files(root, "v2"):
        rel = p.relative_to(root).as_posix()
        if rel in allowed or "/tests/" in rel or "/tools/" in rel or "/evidence/" in rel or "/artifacts/" in rel:
            continue
        text = p.read_text(encoding="utf-8")
        for name, needle in core_symbols.items():
            if needle in text:
                outside.append({"path": rel, "symbol": name})
    return {"ok": not outside, "core_groups": list(L2_CORE.keys()), "core_file_count": len(files),
            "core_files": files, "third_core_symbols_outside_whitelist": outside,
            "rule": "手写核心仅 engine + meta（含核心常数协议/阵法/色身/种子/最小桩）；核心外不得定义核心符号"}


# ---------------- L10 种子核心白名单扫描 ----------------
def scan_l10(root: Path = ROOT) -> dict[str, Any]:
    p = root / "v2/seeds/seed_core.py"
    text = p.read_text(encoding="utf-8")
    tree = ast.parse(text)
    defs = [n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))]
    allowed_defs = {"load_seed", "plan", "meta_seed_body", "streams"}
    forbidden = ["Runtime", "TerminalServer", "Workbench", "four_entry", "subprocess", "argparse", "fastapi", "uvicorn",
                 "def build", "make_signal_source", "make_ma20", "rolling_indicator", "materializer", "dashboard_view"]
    hits = [f for f in forbidden if f in text]
    lines = len(text.splitlines())
    return {"ok": lines <= 800 and set(defs) <= allowed_defs and not hits,
            "path": p.relative_to(root).as_posix(), "sha256": _sha(p), "lines": lines,
            "defs": defs, "allowed_defs": sorted(allowed_defs), "forbidden_hits": hits,
            "rule": "种子核心只允许 load_seed/plan/meta_seed_body/streams，不含完整模块/管线/四入口/业务算子模板"}


# ---------------- M4 元统一体依赖白名单 ----------------
# R114 冗余清理：旧 v2/meta/runtime.py（build_engine/spawn 遗留）已删除，元核心为 6 文件
META_CORE_FILES = ["meta_body.py", "assemble.py", "codegen.py", "resolver.py", "config_loader.py", "canvas.py"]
META_ALLOWED = {
    "__future__", "typing", "json", "pathlib", "yaml", "time", "os", "sys", "re", "hashlib", "collections", "dataclasses",
    "v2.core.invariants", "v2.core.protocol", "v2.core.hash", "v2.seal.formation", "v2.seal.body_form",
    "v2.resources.codegen_templates", "v2.resources.operators", "v2.resources.loader",
    "v2.engine.bus", "v2.engine.engine", "v2.engine.envelope", "v2.engine.snapshot", "v2.engine.timer",
    "v2.seeds.seed_core", "v2.terminal.server", "v2.ui.canvas_design", "v2.ui.boundary", "v2.ui.protocol_visual",
    "v2.meta", "v2.meta.canvas", "v2.meta.assemble", "v2.meta.resolver", "v2.meta.meta_body",
}
META_ALLOWED_PREFIXES = ("v2.meta.", "v2.core.", "v2.ui.")


def _imports(text: str) -> list[str]:
    tree = ast.parse(text); out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            base = ("." * n.level) + (n.module or "")
            # 解析相对 import 到 v2.* 绝对路径
            if n.level:
                # 这些文件都在 v2/meta/
                rel = n.module or ""
                base = "v2.meta." + rel if rel else "v2.meta"
            out.append(base)
    return out


def allowed_meta_import(module: str) -> bool:
    if module in META_ALLOWED or any(module.startswith(p) for p in META_ALLOWED_PREFIXES):
        return True
    # submodule imports in meta package e.g. from .canvas import cv
    if module.startswith("v2.meta.") or module == "v2.meta":
        return True
    return False


def scan_m4(root: Path = ROOT) -> dict[str, Any]:
    bad = []; files = []
    for name in META_CORE_FILES:
        p = root / "v2/meta" / name
        if not p.exists():
            bad.append({"file": name, "module": "<missing>"}); continue
        text = p.read_text(encoding="utf-8")
        mods = _imports(text)
        files.append({"path": p.relative_to(root).as_posix(), "sha256": _sha(p), "imports": sorted(set(mods))})
        for m in mods:
            if not allowed_meta_import(m):
                bad.append({"file": name, "module": m})
    # 负向用例：白名单外 import 必须被拒
    negative_rejected = not allowed_meta_import("subprocess") and not allowed_meta_import("v2.evolution")
    return {"ok": not bad and negative_rejected, "files": files, "violations": bad,
            "whitelist": sorted(META_ALLOWED), "whitelist_prefixes": list(META_ALLOWED_PREFIXES),
            "negative_import_subprocess_rejected": negative_rejected,
            "rule": "元统一体核心只允许 8 不变量/协议/资源模板/核心运行接口白名单；白名单外 import 链接失败"}


# ---------------- M6 三线归属 ----------------
def scan_m6(root: Path = ROOT) -> dict[str, Any]:
    code = [p.relative_to(root).as_posix() for p in _files(root, "v2") if p.relative_to(root).as_posix().split("/")[1] in ("engine", "meta", "core", "seal", "seeds")]
    resources = [p.relative_to(root).as_posix() for p in _files(root, "v2/resources")]
    config = [p.relative_to(root).as_posix() for p in (root / "v2/config").rglob("*") if p.is_file()]
    bad = []
    for rel in resources:
        text = (root / rel).read_text(encoding="utf-8")
        if "from ..meta" in text or "from v2.meta" in text or "from ..engine" in text or "from v2.engine" in text:
            bad.append({"line": "resources", "file": rel, "why": "资源线不得依赖代码线/引擎"})
    for rel in config:
        if rel.endswith(".py"):
            bad.append({"line": "config", "file": rel, "why": "配置线不得含 Python 文件"})
        elif rel.endswith(".yaml"):
            text = (root / rel).read_text(encoding="utf-8")
            if "!!python" in text:
                bad.append({"line": "config", "file": rel, "why": "配置不得含可执行 YAML tag"})
    return {"ok": not bad, "lines": {"code": code, "resources": resources, "config": config}, "violations": bad,
            "rule": "代码线/资源线/配置线按目录与 import 方向分离"}


# ---------------- M7 配置纯数据 R3 ----------------
FORBIDDEN_CONFIG_KEYS = {"def", "lambda", "exec", "eval", "code", "source_code", "python", "__import__"}
LOGIC_PATTERNS = [r"(?m)^\s*(def|class|import|from)\s+", r"\blambda\b", r"\b(exec|eval)\s*\(", r"!!python"]


def scan_config_text(text: str, rel: str = "<mem>") -> dict[str, Any]:
    problems = []
    if "!!python" in text:
        problems.append(f"{rel}: executable YAML tag")
    for pat in LOGIC_PATTERNS:
        if re.search(pat, text):
            problems.append(f"{rel}: logic pattern {pat}")
    try:
        import yaml
        data = yaml.safe_load(text)
    except Exception as e:
        problems.append(f"{rel}: yaml parse error {e}"); data = None
    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if str(k).lower() in FORBIDDEN_CONFIG_KEYS:
                    problems.append(f"{rel}: forbidden key {k}")
                walk(v)
        elif isinstance(x, list):
            for v in x: walk(v)
    walk(data)
    return {"ok": not problems, "problems": problems}


def scan_m7(root: Path = ROOT) -> dict[str, Any]:
    rows = []
    for p in sorted((root / "v2/config").rglob("*.yaml")):
        rel = p.relative_to(root).as_posix(); r = scan_config_text(p.read_text(encoding="utf-8"), rel)
        rows.append({"path": rel, "sha256": _sha(p), **r})
    neg = scan_config_text("id: bad\nlogic: |\n  def evil():\n    import os\ncode: 'x=1'\n", "negative.yaml")
    return {"ok": all(r["ok"] for r in rows) and not neg["ok"], "files": rows, "negative_logic_rejected": not neg["ok"],
            "negative_problems": neg["problems"], "rule": "配置仅数据：拒绝 Python/YAML 逻辑、def/import/lambda/exec/eval 与代码键"}


def run_all(root: Path = ROOT) -> dict[str, Any]:
    out = {"schema": "static.audit.v1", "L2": scan_l2(root), "L10": scan_l10(root), "M4": scan_m4(root), "M6": scan_m6(root), "M7": scan_m7(root)}
    out["ok"] = all(v["ok"] for k, v in out.items() if k in ("L2", "L10", "M4", "M6", "M7"))
    out["sha256"] = hashlib.sha256(json.dumps({k: v["ok"] for k, v in out.items() if isinstance(v, dict) and "ok" in v}, sort_keys=True).encode()).hexdigest()
    return out


if __name__ == "__main__":
    res = run_all()
    p = ROOT / "v2/evidence/static/static-audit.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: res[k]["ok"] if isinstance(res[k], dict) else res[k] for k in res}, ensure_ascii=False))
    raise SystemExit(0 if res["ok"] else 1)
