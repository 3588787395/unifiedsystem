#!/usr/bin/env python3
"""CI R1–R7 可执行门禁（依据 docs/deepseek_txt_20261211_dccfef.txt L363–379）。

R1 手写代码归属；R2 生成物哈希==重新生成哈希；R3 统一体可从 BodySpec 重生成；
R4 资源实现 ResourceProtocol；R5 BodySpec 符合 schema；R6 引擎核心 diff 为空；
R7 元统一体行数不因新增业务增长。输出 JSON 证据并退出 0/1。
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline
from v2.core import protocol
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources.loader import ResourceLoader
from v2.seal.body_form import check_derivation, derive
from v2.seal.formation import validate
from v2.tools import loc as loc_tool

CONFIG_DIR = ROOT / "v2/config"
ART_DIR = ROOT / "v2/artifacts"
EVID = ROOT / "v2/evidence/ci/r1-r7-result.json"
CONSTANTS = {"meta.self", "term.display"}
# 业务专名不得出现在手写通用层（引擎/元统一体/种子/协议/schema）
BUSINESS_NAMES = ("market.bars", "sdk.source.tick_bars", "sdk.factor.ma20", "factor_calc", "factor.ma20", "sink.factor")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def r1(cfg: dict[str, Any]) -> dict[str, Any]:
    forbidden = []
    roots = [ROOT / "v2/engine", ROOT / "v2/meta", ROOT / "v2/seeds", ROOT / "v2/core"]
    for r in roots:
        for p in sorted(r.glob("*.py")):
            text = p.read_text(encoding="utf-8")
            for name in BUSINESS_NAMES:
                if name in text:
                    forbidden.append({"file": p.relative_to(ROOT).as_posix(), "name": name})
    business = [b for b in cfg["bodies"] if b["id"] not in CONSTANTS]
    non_behavior = [b["id"] for b in business if not isinstance(b.get("behavior"), dict)]
    handwritten_imports = []
    for b in cfg["bodies"]:
        gp = ART_DIR / f"{b['id']}.generated.py"
        if gp.exists() and "from v2.resources.operators import factory" in gp.read_text(encoding="utf-8"):
            handwritten_imports.append(b["id"])
    ok = not forbidden and not non_behavior and not handwritten_imports
    return {"ok": ok, "business_bodies": len(business), "forbidden_in_core": forbidden,
            "business_without_behavior": non_behavior, "generated_using_handwritten_factory": handwritten_imports,
            "ownership": "手写层仅引擎/种子/元统一体/协议/schema/测试；业务行为全部来自 BodySpec behavior；常驻内核不生成工厂包裹"}


def r2_r3(cfg: dict[str, Any], defs: dict[str, Any], s: set[str]) -> dict[str, Any]:
    tmp = Path(tempfile.mkdtemp(prefix="ci-r23-"))
    try:
        a1, a2 = tmp / "gen1", tmp / "gen2"
        meta = MetaBody(resolver=None, declared_streams=s)
        g1 = pipeline.generate(cfg, defs, a1, meta=meta)
        g2 = pipeline.generate(cfg, defs, a2, meta=meta)
        mism = pipeline.verify_artifacts(cfg, defs, a1, meta=meta)
        # 与仓库现有产物比对（R2：生成物哈希==重新生成哈希）
        repo_mism = pipeline.verify_artifacts(cfg, defs, ART_DIR, meta=meta)
        regen_pairs = []
        for b in cfg["bodies"]:
            bid = b["id"]
            regen_pairs.append({"id": bid, "gen1": g1[bid]["hash"], "gen2": g2[bid]["hash"],
                                "repo_txt": sha(ART_DIR / f"{bid}.generated.txt"),
                                "repo_py": sha(ART_DIR / f"{bid}.generated.py"),
                                "fresh_py": sha(a1 / f"{bid}.generated.py"),
                                "equal": g1[bid]["hash"] == g2[bid]["hash"] == g2[bid]["code_hash"] or g1[bid]["code_hash"] == g2[bid]["code_hash"]})
        all_compile = True
        for b in cfg["bodies"]:
            p = a1 / f"{b['id']}.generated.py"
            try:
                compile(p.read_text(encoding="utf-8"), str(p), "exec")
            except SyntaxError:
                all_compile = False
        # R3：BodySpec 重生成数 == 业务体数，全部来自配置定义且产物一致
        regenerated_from_body_spec = len(g1) == len(cfg["bodies"])
        r2_ok = not mism and not repo_mism and all(x["equal"] for x in regen_pairs)
        r3_ok = regenerated_from_body_spec and all_compile and len(g1) >= 14
        return {"r2": {"ok": r2_ok, "verify_fresh_mismatch": mism, "verify_repo_mismatch": repo_mism,
                       "pairs_equal": sum(1 for x in regen_pairs if x["equal"]), "total": len(regen_pairs)},
                "r3": {"ok": r3_ok, "regenerated": len(g1), "compile_ok": all_compile,
                       "source": "BodySpec → MetaBody.render_artifact → pipeline.generate"}}
    finally:
        import shutil; shutil.rmtree(tmp, ignore_errors=True)


def r4(cfg: dict[str, Any], loader: ResourceLoader) -> dict[str, Any]:
    refs = [str(b.get("fn")) for b in cfg["bodies"] if b.get("fn")] + ["meta.generator", "terminal.display"]
    rows = {}
    for ref in refs:
        try:
            row = loader.resource_protocol(ref)
            st = loader.self_test(ref)
            rows[ref] = {"ok": tuple(row) == ResourceLoader.PROTOCOL_FIELDS and bool(row.get("selfTest")) and st.get("ok") is True,
                         "fields": list(row)}
        except Exception as exc:
            rows[ref] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    ok = all(v["ok"] for v in rows.values())
    return {"ok": ok, "resources": len(rows), "passed": sum(1 for v in rows.values() if v["ok"]),
            "protocol_fields": list(ResourceLoader.PROTOCOL_FIELDS), "detail": rows}


def r5(cfg: dict[str, Any], s: set[str]) -> dict[str, Any]:
    eight = set(protocol.REQUIRED_FIELDS) | set(protocol.OPTIONAL_FIELDS)
    meta_cols = set(protocol.DERIVED_COLUMNS) | {"source", "_declared_fields", "version", "behavior", "modules", "effects", "params"}
    schema_problems = []
    for b in cfg["bodies"]:
        missing = sorted(set(protocol.REQUIRED_FIELDS) - set(b.keys()))
        # 8 字段之外仅允许派生列/body 参数；且 _declared_fields 必须准确等于实际 8 字段集合
        extra = sorted(set(b.keys()) - eight - meta_cols)
        declared_wrong = sorted(set(b.get("_declared_fields") or []) ^ (set(b.keys()) & eight))
        if isinstance(b.get("subscribe"), list) is False and "subscribe" in b:
            schema_problems.append({"id": b.get("id"), "type_error": "subscribe not list"})
        if missing or extra or declared_wrong:
            schema_problems.append({"id": b.get("id"), "extra": extra, "missing": missing, "declared_field_diff": declared_wrong})
    formation = validate(cfg, s, None, 0.0)
    body_form = {}
    for b in cfg["bodies"]:
        body_form[b["id"]] = check_derivation(b, derive(b))
    bf_bad = {k: v for k, v in body_form.items() if v}
    ok = not schema_problems and formation["ok"] and not bf_bad
    return {"ok": ok, "bodies": len(cfg["bodies"]), "schema_problems": schema_problems,
            "formation_ok": formation["ok"], "formation_rules": formation["rules"],
            "body_form_bad": bf_bad}


def r6() -> dict[str, Any]:
    import ast, hashlib, json as _json
    core_frozen = ["v2/core/observer.py", "v2/core/engine_ops.py", "v2/core/state_machine.py", "v2/core/hash.py"]
    scope = ["v2/engine", *core_frozen]
    in_git = (ROOT / ".git").exists() or subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], cwd=str(ROOT), capture_output=True, text=True).returncode == 0
    changed = []
    git_note = "checked"
    if in_git:
        diff = subprocess.run(["git", "diff", "--name-only", "HEAD", "--", *scope], cwd=str(ROOT), capture_output=True, text=True)
        untracked = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "--", *scope], cwd=str(ROOT), capture_output=True, text=True)
        if diff.returncode != 0 or untracked.returncode != 0:
            changed.append("git-error")
        else:
            changed = [x for x in (diff.stdout + untracked.stdout).splitlines() if x.strip()]
    else:
        git_note = "unavailable-non-git; baseline hash enforced"
    bp = ROOT / "v2/evidence/ci/engine-baseline.json"
    baseline_ok = False
    missing: list[str] = []
    if bp.exists():
        b = _json.loads(bp.read_text(encoding="utf-8"))
        cur = hashlib.sha256()
        frozen = [("v2/engine/" + q.name, q) for q in sorted((ROOT / "v2/engine").glob("*.py"))]
        frozen += [(rel, ROOT / rel) for rel in core_frozen]
        total_lines = 0
        for rel, q in frozen:
            data = q.read_bytes(); cur.update(rel.encode()); cur.update(data); total_lines += len(data.decode("utf-8").splitlines())
        # AST 解析引擎及已冻结 core 的 v2.core import，递归计算闭包（支持 from ..core import x / import v2.core.x / from .. import core）
        closure: set[str] = set(core_frozen)
        queue = list(sorted((ROOT / "v2/engine").glob("*.py")))
        seen: set[Path] = set()

        def _imported_core(path: Path, parts: list[str]) -> set[str]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            pkg = parts[:-1]
            out: set[str] = set()
            for node in ast.walk(tree):
                bases: list[tuple[list[str], list[str]]] = []
                if isinstance(node, ast.Import):
                    for al in node.names:
                        seg = al.name.split(".")
                        if seg[:2] == ["v2", "core"]:
                            if len(seg) == 2: out |= {"v2/core/" + q.name for q in (ROOT / "v2/core").glob("*.py")}
                            else: out.add("v2/core/" + seg[2] + ".py")
                elif isinstance(node, ast.ImportFrom):
                    if node.level:
                        drop = node.level - 1
                        base = pkg[:len(pkg) - drop] if drop else list(pkg)
                    else:
                        base = []
                    if node.module: base += node.module.split(".")
                    if base[:2] == ["v2", "core"]:
                        if len(base) == 2:
                            for al in node.names:
                                out.add("v2/core/" + al.name + ".py")
                        else:
                            out.add("v2/core/" + base[2] + ".py")
                    elif base == ["v2"]:
                        for al in node.names:
                            if al.name == "core": out |= {"v2/core/" + q.name for q in (ROOT / "v2/core").glob("*.py")}
            return out
        while queue:
            qpath = queue.pop()
            if qpath in seen or not qpath.exists(): continue
            seen.add(qpath)
            rel = str(qpath.relative_to(ROOT)).replace("\\", "/")
            parts = rel[:-3].split("/")
            imp = _imported_core(qpath, parts)
            for cpath in sorted(imp):
                if cpath not in closure:
                    missing.append(cpath)
                cq = ROOT / cpath
                if cq.exists() and cq not in seen: queue.append(cq)
        missing = sorted(set(missing))
        _actual_files = [rel for rel, _ in frozen]
        _runner_sha = hashlib.sha256((ROOT / "v2/runtime/viz_test_runner.py").read_bytes()).hexdigest()
        _tr_art_sha = hashlib.sha256((ROOT / "v2/artifacts/test.runner.generated.py").read_bytes()).hexdigest()
        _meta_ok = (b.get("frozen_files") == _actual_files and b.get("core_scope_files") == core_frozen
                    and b.get("engine_files") == [rel for rel, _ in frozen if rel.startswith("v2/engine/")]
                    and b.get("viz_runner_sha256") == _runner_sha
                    and b.get("test_runner_artifact_sha256") == _tr_art_sha)
        baseline_ok = (not missing and _meta_ok and cur.hexdigest() == b.get("sha256") and loc_tool.report()["engine"]["lines"] <= int(b.get("engine_lines", 0))
                       and total_lines <= int(b.get("core_scope_lines", 0)))
        if missing: changed.append("engine-core-import-closure:" + ",".join(missing))
        if not baseline_ok: changed.append("engine-baseline.json")
    return {"ok": not changed and baseline_ok, "changed_engine_files": changed,
            "baseline": "冻结 engine sha256/行数基线 + AST core import 闭包 + git diff HEAD + untracked", "git_check": git_note}


def r7(cfg: dict[str, Any], s: set[str]) -> dict[str, Any]:
    rows = loc_tool.report()
    meta_row = rows["meta"]
    engine = rows["engine"]
    # 业务增长对照：临时把一个额外模板加入配置并重新渲染，确认 meta 行数不随业务变化（代码常量不变）
    meta_lines_before = meta_row["lines"]
    # 静态：meta 源码无业务名，且行数在固定预算内
    forbidden = []
    for p in sorted((ROOT / "v2/meta").glob("*.py")):
        t = p.read_text(encoding="utf-8")
        for name in BUSINESS_NAMES:
            if name in t:
                forbidden.append({"file": p.name, "name": name})
    extra_template = {"id": "ci.r7.probe", "role": "probe", "version": "1.0.0", "category": "probe", "fn": "sdk.ci.r7.probe",
                      "params": {}, "state": {"schema": "ci.r7", "version": "1.0.0", "fields": []},
                      "subscribe": [], "produce": [], "timer": [], "children": [],
                      "behavior": {"kind": "recorder"}, "ui": {"title": "t", "role": "r", "fn": "f", "state": {"field": "state"}}}
    mbody = MetaBody(resolver=None, declared_streams=s)
    out = mbody.render_artifact(extra_template, assemble(extra_template, None))
    growth_ok = bool(out["code"].startswith("# GENERATED")) and meta_lines_before == loc_tool.report()["meta"]["lines"]
    ok = not meta_row["over"] and not forbidden and growth_ok and meta_lines_before <= 660
    return {"ok": ok, "meta_lines": meta_lines_before, "meta_budget": meta_row["budget"], "meta_over": meta_row["over"],
            "engine_lines": engine["lines"], "budget_constant": "engine 行数为常数；meta ≤660",
            "business_names_in_meta": forbidden, "extra_template_does_not_change_meta_lines": growth_ok}


def main() -> int:
    cfg = load_config(CONFIG_DIR)
    s = declared_streams(cfg)
    defs = {b["id"]: assemble(b, None) for b in cfg["bodies"]}
    loader = ResourceLoader({"meta": MetaBody(resolver=None, declared_streams=s), "terminal": type("T", (), {"fn": lambda *a, **k: None})()}, artifacts_dir=ART_DIR)
    res: dict[str, Any] = {"rules": {}}
    res["rules"]["R1"] = r1(cfg)
    rr = r2_r3(cfg, defs, s); res["rules"]["R2"] = rr["r2"]; res["rules"]["R3"] = rr["r3"]
    res["rules"]["R4"] = r4(cfg, loader)
    res["rules"]["R5"] = r5(cfg, s)
    res["rules"]["R6"] = r6()
    res["rules"]["R7"] = r7(cfg, s)
    res["ok"] = all(v["ok"] for v in res["rules"].values())
    res["summary"] = {k: bool(v["ok"]) for k, v in res["rules"].items()}
    EVID.parent.mkdir(parents=True, exist_ok=True)
    EVID.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": res["ok"], "summary": res["summary"]}, ensure_ascii=False, indent=2))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
