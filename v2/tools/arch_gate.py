"""统一架构门禁（P0 薄门禁，不复制旧审计堆）。

子命令：
    requirements     需求追溯全量/原文/测试存在性检查（30 份 docs 未覆盖会如实失败）
    core-boundary    核心白名单/行数预算/依赖方向/业务名扫描
    artifact-hash    生成物哈希与不可手改检查
    delete-check     P4 删除检验（旧业务模板/枚举/生成物是否仍存在）
    zero-core-diff   核心目录相对基线是否有改动（配置/资源提交应为 0）
    test-evidence    运行 requirements 中登记的行为测试（真实 pytest，不跑静态/截图）
    behavior         P7 行为门禁：TestBody/回放/定时/删除检验/四入口同源/真实 Chromium UI E2E
每个子命令输出 GateReport JSON；只以真实检查结果退出，不伪造通过。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DOCS_DIR = ROOT / "docs"
REQUIREMENTS = ROOT / "v2" / "tests" / "unified" / "requirements.yaml"
RULE_CODES = ROOT / "v2" / "seal" / "rule_codes.json"

CORE_FILES = [
    "v2/core/program_schema.py", "v2/core/interpreter.py", "v2/core/compiler.py",
    "v2/core/program_runtime.py", "v2/core/snapshot_codec.py",
    "v2/engine/engine.py", "v2/engine/bus.py", "v2/engine/timer.py", "v2/engine/snapshot.py",
]
CORE_DIFF_PATHS = ["v2/core", "v2/engine", "v2/meta", "v2/seal", "v2/ui", "v2/resources"]
# 预先固化的核心/元体/封条/UI/资源基线提交（1c2aaa5）；之后配置/资源提交核心 diff 必须为 0
CORE_BASELINE_REF = "1c2aaa5"
BANNED_BUSINESS = re.compile(
    r"(behavior\.kind|BEHAVIOR_KINDS|BEHAVIOR_ALLOWED_PARAMS|trading|"
    r"codegen_templates|operators\.factory|RESOURCE_SCHEMAS|AUX_SCHEMAS|exec\(compile\()")
META_FORBIDDEN_IMPORTS = re.compile(
    r"(from\s+\.+seal|import\s+.*\bseal\b|from\s+\.+ui|import\s+.*\bui\b|meta\.codegen|codegen)")
# meta 允许的 seal 规则层依赖白名单：仅装配期模块开关归一与手写逃生口审批规则，逐项固定登记
META_SEAL_ALLOWED = {
    ("v2/meta/assemble.py", "..seal.formation"),
    ("v2/meta/config_loader.py", "..seal.escape_gate"),
}
ENGINE_FORBIDDEN = {
    "state_schema_parse": re.compile(r"apply_transition|check_transition|state_transition|state\.schema|get\(['\"]state['\"]\)"),
    "observer": re.compile(r"record_op|finalize_batch|record_publish"),
    "render": re.compile(r"RENDER_STREAM|render_frames"),
}
BEHAVIOR_CATEGORIES = {
    "test_body": ["v2/tests/unified/test_p5_test_body.py"],
    "test_body_classes": ["v2/tests/unified/test_p5_test_body.py"],
    "replay": ["v2/tests/unified/test_p5_test_body.py", "v2/tests/unified/test_p2_snapshot_migration.py"],
    "timer": ["v2/tests/unified/test_p2_timer.py", "v2/tests/unified/test_p5_protocol_bodies.py"],
    "delete_check": ["v2/tests/unified/test_p5_test_body.py", "v2/tests/unified/test_p5_protocol_bodies.py"],
    "deletion_types": ["v2/tests/unified/test_p5_test_body.py"],
    "four_entry": ["v2/tests/unified/test_p5_four_entry.py"],
    "ui_e2e": ["v2/tests/unified/test_p6_workbench_ui.py", "v2/tests/unified/test_p6_human_interface.py",
               "v2/tests/unified/test_p6_sync_and_completion.py", "v2/tests/unified/test_p6_protocol_runtime_integration.py"],
}
DELETED_REQUIRED_ABSENT = [
    "v2/resources/codegen_templates.py",
    "v2/resources/behavior_catalog.json",
    "v2/resources/operators.py",
    "v2/config-unfolded",
    "v2/systems/trading-life",
    "v2/pipeline.py",
    "v2/growth.py",
    "v2/runtime/spawn.py",
    "v2/runtime/life_gate.py",
    "v2/runtime/definition_tests.py",
    "v2/runtime/control.py",
    "v2/runtime/governance.py",
    "v2/runtime/refactor_gates.py",
    "v2/runtime/resilience.py",
    "v2/runtime/trading_data.py",
    "v2/seal/port_linter.py",
    "v2/seal/port_registry.py",
    "v2/seal/v14_linter.py",
    "v2/resources/workbench_ops.py",
    "v2/seeds/seed_core.py",
    "v2/ui/viewport.py",
    "v2/tools/lock.py",
    "v2/tools/static_audit.py",
    "v2/tools/claims_audit.py",
    "v2/tools/human_review_packet.py",
    "v2/tools/test_first_gate.py",
    "v2/tools/test_layers_report.py",
    "v2/tools/verify_staged.py",
]


def _evidence_hash(report: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(report, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _finish(stage: str, checks: list[dict[str, Any]], failures: list[str],
            uncovered: list[str] | None = None) -> dict[str, Any]:
    report = {"stage": stage, "checks": checks, "failures": failures,
              "uncovered_clauses": uncovered or []}
    report["evidence_hash"] = _evidence_hash(report)
    return report


def _load_yaml(path: Path) -> Any:
    import yaml
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _assertion_expressions(source: str, fn_name: str) -> list[str]:
    import ast as _ast
    try:
        tree = _ast.parse(source)
    except SyntaxError:
        return []
    out: list[str] = []
    for node in _ast.walk(tree):
        if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)) and node.name == fn_name:
            for x in _ast.walk(node):
                if isinstance(x, _ast.Assert):
                    out.append(_ast.unparse(x.test))
                elif isinstance(x, _ast.Call) and isinstance(x.func, _ast.Attribute) and x.func.attr in ("raises", "warns", "fail"):
                    out.append(_ast.unparse(x))
    return out


def run_requirements(root: Path = ROOT) -> dict[str, Any]:
    req_path = root / "v2" / "tests" / "unified" / "requirements.yaml"
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    docs = sorted((root / "docs").glob("*.txt"))
    if not req_path.exists():
        return _finish("requirements", [], ["缺少 requirements.yaml"], [d.name for d in docs])
    try:
        data = _load_yaml(req_path)
    except Exception as exc:
        return _finish("requirements", [], [f"requirements.yaml 解析失败: {exc}"], [d.name for d in docs])
    if not isinstance(data, dict) or data.get("schema") != "unified-architecture-requirements/1":
        failures.append("requirements schema 非法")
    rows = data.get("requirements") if isinstance(data, dict) else None
    if not isinstance(rows, list) or not rows:
        return _finish("requirements", checks, [*failures, "无需求条目"], [d.name for d in docs])
    covered_docs: set[str] = set()
    not_implemented: list[str] = []
    seen_ids: set[str] = set()
    for i, row in enumerate(rows):
        rid = row.get("requirement_id") if isinstance(row, dict) else None
        prefix = f"requirements[{i}]({rid or '?'})"
        if not isinstance(row, dict):
            failures.append(f"{prefix} 非对象"); continue
        if not isinstance(rid, str) or not rid:
            failures.append(f"{prefix} 缺 requirement_id"); continue
        if rid in seen_ids:
            failures.append(f"{prefix} requirement_id 重复")
        seen_ids.add(rid)
        for field in ("doc", "architecture_capability", "test_ids", "status", "expected_observable"):
            if not row.get(field):
                failures.append(f"{prefix} 缺 {field}")
        if row.get("status") not in ("implemented", "not-implemented", "architecture-supported"):
            failures.append(f"{prefix} 非法 status={row.get('status')!r}")
        if row.get("status") == "implemented":
            pos = row.get("behavior_scenarios")
            neg = row.get("negative_scenarios")
            if not isinstance(pos, list) or not pos or not all(isinstance(x, str) and x.strip() for x in pos):
                failures.append(f"{prefix} implemented 缺有效行为场景")
            if not isinstance(neg, list) or not neg or not all(isinstance(x, str) and x.strip() for x in neg):
                failures.append(f"{prefix} implemented 缺有效负向场景")
        elif row.get("status") == "not-implemented":
            not_implemented.append(rid)
            if not isinstance(row.get("gap_note"), str) or not row.get("gap_note", "").strip():
                failures.append(f"{prefix} not-implemented 缺 gap_note")
        if row.get("status") == "implemented":
            ev = row.get("assertion_evidence")
            if not isinstance(ev, list) or not ev:
                failures.append(f"{prefix} implemented 缺断言行为映射 assertion_evidence")
            else:
                if len(ev) < 2:
                    failures.append(f"{prefix} assertion_evidence 至少需要 2 条可观察断言映射")
                for item in ev:
                    if not isinstance(item, dict) or not item.get("test_id") or not item.get("assertion"):
                        failures.append(f"{prefix} assertion_evidence 条目不完整")
                        continue
                    tid = str(item["test_id"])
                    if tid not in (tids := (row.get("test_ids") or [])):
                        failures.append(f"{prefix} assertion_evidence 引用了未登记 test_id: {tid}")
                        continue
                    rel, fn = tid.split("::", 1) if "::" in tid else ("", "")
                    tp = root / rel
                    if not tp.exists():
                        continue
                    exprs = _assertion_expressions(tp.read_text(encoding="utf-8"), fn)
                    if str(item["assertion"]) not in exprs:
                        failures.append(f"{prefix} 断言映射不在测试源码中: {tid}::{str(item['assertion'])[:60]!r}")
        doc_rel = str(row.get("doc") or "")
        doc_file = root / doc_rel
        if not doc_file.exists() or doc_file.parent != root / "docs":
            failures.append(f"{prefix} doc 不存在或不在 docs/: {doc_rel}")
            continue
        covered_docs.add(doc_file.name)
        lines = doc_file.read_text(encoding="utf-8").splitlines()
        ls, le = row.get("line_start"), row.get("line_end")
        if not isinstance(ls, int) or not isinstance(le, int) or ls < 1 or le < ls or le > len(lines):
            failures.append(f"{prefix} 行号范围非法: {ls}-{le} (文档 {len(lines)} 行)")
            continue
        snippet = _normalise("\n".join(lines[ls - 1:le]))
        quote = str(row.get("quote") or "")
        if not quote.strip():
            failures.append(f"{prefix} 缺 quote")
        else:
            parts = [p.strip() for p in re.split(r"\.\.\.|…", quote) if p.strip()]
            missing = [p for p in parts if _normalise(p) not in snippet]
            if missing:
                failures.append(f"{prefix} quote 非原文或超出范围: {missing[0][:60]!r}")
            clause_lines = [ln for ln in lines[ls - 1:le] if any(ch.isalnum() or '\u4e00' <= ch <= '\u9fff' for ch in ln)]
            if len(clause_lines) < 2:
                failures.append(f"{prefix} quote 仍为单行单句登记，需覆盖至少两条原始条款文本行")
        tids = row.get("test_ids") or []
        if not isinstance(tids, list) or not tids:
            failures.append(f"{prefix} test_ids 必须为非空数组")
        else:
            for tid in tids:
                if not isinstance(tid, str) or "::" not in tid:
                    failures.append(f"{prefix} 非法 test_id: {tid!r}"); continue
                rel, fn = tid.split("::", 1)
                if not rel.startswith("v2/tests/unified/"):
                    failures.append(f"{prefix} 行为测试必须位于 v2/tests/unified/: {tid}")
                tp = root / rel
                if not tp.exists():
                    failures.append(f"{prefix} 测试文件不存在: {rel}"); continue
                src = tp.read_text(encoding="utf-8")
                if re.search(r"def\s+" + re.escape(fn) + r"\s*\(", src) is None:
                    failures.append(f"{prefix} 测试函数不存在: {tid}")
    uncovered = sorted(d.name for d in docs if d.name not in covered_docs)
    if uncovered:
        failures.append(f"30 份 docs 未全覆盖：仍有 {len(uncovered)} 份未登记")
    # 无孤儿测试：v2/tests/unified/test_*.py 的每个行为测试必须挂接至少一条需求
    referenced = set()
    for row in rows:
        if isinstance(row, dict):
            for tid in (row.get("test_ids") or []):
                if isinstance(tid, str) and "::" in tid:
                    referenced.add(tid)
    all_tests: set[str] = set()
    # arch_gate 自身的门禁自测不是设计要求行为测试，不挂需求（否则 test-evidence 递归执行自身）
    gate_self_tests = {"test_arch_gate.py"}
    for tp in sorted((root / "v2" / "tests" / "unified").glob("test_*.py")):
        if tp.name in gate_self_tests:
            continue
        relp = tp.relative_to(root).as_posix()
        for m in re.finditer(r"^def (test_[A-Za-z0-9_]+)\s*\(", tp.read_text(encoding="utf-8"), flags=re.M):
            all_tests.add(f"{relp}::{m.group(1)}")
    orphans = sorted(all_tests - referenced)
    if orphans:
        failures.append(f"孤儿测试未被任何需求条目挂接: {orphans[:5]}（共 {len(orphans)} 个）")
    checks.append({"name": "orphan_tests", "count": len(orphans)})
    # 拒绝假满足：测试文件禁止 skip/xfail，且每个 test_* 函数必须有断言或 pytest.raises
    import ast as _ast
    integrity_issues: list[str] = []
    for tp in sorted((root / "v2" / "tests" / "unified").glob("test_*.py")):
        relp = tp.relative_to(root).as_posix()
        tsrc = tp.read_text(encoding="utf-8")
        try:
            import io as _io, tokenize as _tokenize
            code_only = "".join(
                tok.string for tok in _tokenize.generate_tokens(_io.StringIO(tsrc).readline)
                if tok.type not in (_tokenize.STRING, _tokenize.COMMENT)
            )
        except Exception:
            code_only = tsrc
        if re.search(r"@pytest\.mark\.(?:skip|skipif|xfail)\b|\bpytest\.(?:skip|xfail)\s*\(|^pytestmark\s*=|\bimportorskip\s*\(", code_only, flags=re.M):
            integrity_issues.append(f"{relp}: 禁止 skip/xfail/importorskip 标记")
        try:
            tree = _ast.parse(tsrc)
        except SyntaxError as exc:
            integrity_issues.append(f"{relp}: 语法错误 {exc}")
            continue
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                asserts = [x for x in _ast.walk(node) if isinstance(x, _ast.Assert)]
                def _weak(a: _ast.Assert) -> bool:
                    v = a.test
                    if isinstance(v, _ast.Constant):
                        return bool(v.value) is True
                    if isinstance(v, _ast.Compare) and all(isinstance(c, _ast.Constant) for c in [v.left, *v.comparators]):
                        return True
                    return False
                strong_assert = any(not _weak(a) for a in asserts)
                has_raises = any(
                    isinstance(x, _ast.Call) and isinstance(x.func, _ast.Attribute)
                    and x.func.attr in ("raises", "warns", "fail")
                    for x in _ast.walk(node)
                )
                if not asserts and not has_raises:
                    integrity_issues.append(f"{relp}::{node.name}: 测试无断言")
                elif asserts and not strong_assert and not has_raises:
                    integrity_issues.append(f"{relp}::{node.name}: 测试仅含恒真弱断言")
    if integrity_issues:
        failures.append(f"测试真实性门禁拒绝: {integrity_issues[:5]}（共 {len(integrity_issues)} 处）")
    checks.append({"name": "test_integrity", "issues": len(integrity_issues)})
    # 错误码表校验
    rc_path = root / "v2" / "seal" / "rule_codes.json"
    if not rc_path.exists():
        failures.append("缺少 rule_codes.json")
    else:
        try:
            rc = json.loads(rc_path.read_text(encoding="utf-8"))
            codes = rc.get("codes") or []
            for c in codes:
                if c.get("layer") not in rc.get("layers", []):
                    failures.append(f"错误码层级非法: {c.get('code')}")
                if c.get("minimal_test") and "::" in c["minimal_test"]:
                    rel, fn = c["minimal_test"].split("::", 1)
                    tp = root / rel
                    if not tp.exists() or not re.search(r"def\s+" + re.escape(fn) + r"\s*\(", tp.read_text(encoding="utf-8")):
                        failures.append(f"错误码最小负向测试不存在: {c.get('code')} -> {c['minimal_test']}")
        except Exception as exc:
            failures.append(f"rule_codes.json 解析失败: {exc}")
    checks.append({"name": "doc_coverage", "total_docs": len(docs), "covered": len(docs) - len(uncovered)})
    checks.append({"name": "requirements_count", "count": len(rows),
                   "implemented": sum(1 for r in rows if isinstance(r, dict) and r.get("status") == "implemented"),
                   "not_implemented": len(not_implemented)})
    # N7：证据哈希必须绑定每条需求的原文 quote、场景、测试与 assertion_evidence 内容
    digest_fields = ("requirement_id", "doc", "line_start", "line_end", "quote", "architecture_capability",
                     "behavior_scenarios", "negative_scenarios", "test_ids", "status", "expected_observable",
                     "assertion_evidence", "gap_note")
    canonical_rows = [{k: r.get(k) for k in digest_fields} for r in rows if isinstance(r, dict)]
    req_digest = hashlib.sha256(json.dumps(canonical_rows, sort_keys=True, ensure_ascii=False,
                                           separators=(",", ":")).encode()).hexdigest()
    checks.append({"name": "requirements_digest", "sha256": req_digest, "rows": len(canonical_rows)})
    return _finish("requirements", checks, failures, uncovered + not_implemented)


def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def run_core_boundary(root: Path = ROOT) -> dict[str, Any]:
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    total_core_lines = 0
    for rel in CORE_FILES:
        p = root / rel
        if not p.exists():
            failures.append(f"核心文件不存在: {rel}"); continue
        text = p.read_text(encoding="utf-8")
        n = len(text.splitlines())
        total_core_lines += n
        checks.append({"file": rel, "lines": n})
        for m in BANNED_BUSINESS.finditer(text):
            line_no = text[:m.start()].count("\n") + 1
            failures.append(f"{rel}:{line_no} 疑似业务/旧生成禁止项: {m.group(0)!r}")
    meta = root / "v2" / "meta" / "meta_body.py"
    if meta.exists():
        text = meta.read_text(encoding="utf-8")
        n = len(text.splitlines())
        checks.append({"file": "v2/meta/meta_body.py", "lines": n})
        if n > 660:
            failures.append(f"meta_body.py 行数 {n} 超过 660")
        for m in META_FORBIDDEN_IMPORTS.finditer(text):
            failures.append(f"meta_body.py 越界依赖: {m.group(0)!r}")
    # 元统一体真实逻辑分散在多文件：统一预算与 legacy 禁止，避免只检查门面
    meta_dir = root / "v2" / "meta"
    meta_total = 0
    if meta_dir.exists():
        for mp in sorted(meta_dir.glob("*.py")):
            mt = mp.read_text(encoding="utf-8")
            rel_mp = mp.relative_to(root).as_posix()
            meta_total += len(mt.splitlines())
            if "legacy_meta_surface" in mt:
                failures.append(f"meta 仍引用旧 legacy 表面: {mp.name}")
            # N5：forbidden-import 检查覆盖全部 meta 实现文件；seal 仅允许固定规则层白名单
            for m in re.finditer(r"^\s*(?:from|import)\s+([^\s]+)", mt, flags=re.M):
                mod = m.group(1)
                if re.search(r"(?:^|\.)seal(?:$|\.)", mod):
                    if (rel_mp, mod) not in META_SEAL_ALLOWED:
                        failures.append(f"{rel_mp} 越界 seal 依赖（不在规则层白名单）: {mod}")
                if re.search(r"(?:^|\.)ui(?:$|\.)", mod) or "codegen" in mod:
                    failures.append(f"{rel_mp} 越界 ui/codegen 依赖: {mod}")
        checks.append({"name": "meta_total_lines", "lines": meta_total})
        if meta_total > 4200:
            failures.append(f"v2/meta 总行数 {meta_total} 超过 4200")
        if (meta_dir / "legacy_meta_surface.py").exists():
            failures.append("旧 legacy_meta_surface.py 仍存在")
    # 扩大边界/禁词/拼接规避扫描到 meta/seal/ui/resources（核心白名单之外的真实活动代码）
    scanned = 0
    for rel_dir in ("v2/core", "v2/engine", "v2/meta", "v2/seal", "v2/ui", "v2/resources",
                    "v2/systems", "v2/config-unfolded"):
        d = root / rel_dir
        if not d.exists():
            continue
        for sp in sorted(d.glob("*.py")):
            stext = sp.read_text(encoding="utf-8")
            scanned += 1
            rel = sp.relative_to(root).as_posix()
            if rel != "v2/seal/self_lock.py":  # 自锁门禁自身的禁词表定义
                for m in BANNED_BUSINESS.finditer(stext):
                    line_no = stext[:m.start()].count("\n") + 1
                    failures.append(f"{rel}:{line_no} 疑似业务/旧生成禁止项: {m.group(0)!r}")
            if re.search(r"setattr\s*\([^\n]*(?:\+|join\()", stext):
                failures.append(f"{rel} 禁止字符串拼接生成被禁标识符/动态属性")
    checks.append({"name": "extended_scan_files", "count": scanned})
    engine = root / "v2" / "engine" / "engine.py"
    if engine.exists():
        text = engine.read_text(encoding="utf-8")
        for label, pat in ENGINE_FORBIDDEN.items():
            if pat.search(text):
                failures.append(f"engine.py 仍含禁止职责: {label}")
    checks.append({"name": "core_total_lines", "lines": total_core_lines})
    # 核心白名单：v2/core 新文件必须登记
    core_dir = root / "v2" / "core"
    if core_dir.exists():
        allowed = {Path(f).name for f in CORE_FILES if f.startswith("v2/core/")}
        # 旧核心文件只读白名单固定登记（不得从当前 glob 推导，否则新核心文件会自动落入 legacy）
        legacy = {"engine_ops.py", "hash.py", "invariants.py", "observer.py",
                  "protocol.py", "six_slot.py", "state_machine.py"}
        for p in sorted(core_dir.glob("*.py")):
            if p.name not in allowed and p.name not in legacy:
                failures.append(f"未登记核心文件: v2/core/{p.name}")
    return _finish("core-boundary", checks, failures)


def run_artifact_hash(root: Path = ROOT) -> dict[str, Any]:
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    art = root / "v2" / "artifacts"
    marker = "# hash: sha256:"
    if art.exists():
        for p in sorted(art.glob("*.generated.py")):
            text = p.read_text(encoding="utf-8")
            if marker not in text:
                failures.append(f"生成物缺哈希头: {p.name}"); continue
            body, recorded = text.rsplit(marker, 1)
            actual = hashlib.sha256(body.encode("utf-8")).hexdigest()
            if actual != recorded.strip():
                failures.append(f"生成物哈希不符/疑似手改: {p.name}")
            else:
                checks.append({"file": str(p.relative_to(root)), "hash_ok": True})
    forbidden = [rel for rel in ("v2/resources/codegen_templates.py", "v2/meta/codegen.py")
                 if (root / rel).exists()]
    if forbidden:
        failures.append(f"仍存在业务 Python 生成器: {forbidden}")
    # 真实声明式产物：对活动 v2/artifacts/*.plan.json 做重生成字节一致/防手改/防过期检查
    plan_files = sorted(art.glob("*.plan.json")) if art.exists() else []
    cfg = root / "v2" / "config"
    programs = root / "v2" / "resources" / "programs"
    if not plan_files:
        failures.append("artifact-hash 无可验真实生成物: v2/artifacts/*.plan.json 缺失")
    elif not cfg.exists() or not programs.exists():
        failures.append("artifact-hash 缺少 v2/config 或 v2/resources/programs，无法重生成校验")
    else:
        try:
            import tempfile as _tempfile
            for _p in (str(root), str(ROOT)):
                if _p not in sys.path:
                    sys.path.insert(0, _p)
            from v2.meta.program_meta import ProgramMeta
            with _tempfile.TemporaryDirectory() as td:
                gen = ProgramMeta(cfg, programs_dir=programs, artifact_dir=Path(td)).generate()
                if not gen.get("ok"):
                    failures.append(f"artifact-hash 重生成失败: {gen.get('problems')}")
                else:
                    exp_bytes = gen.get("artifact_bytes")
                    gen_path = Path(str(gen.get("path")))
                    on_disk = gen_path.read_bytes()
                    sha = hashlib.sha256(on_disk).hexdigest()
                    if on_disk != exp_bytes or sha != gen.get("artifact_hash"):
                        failures.append("artifact-hash 重生成字节/哈希不一致")
                    expected_name = f"{str(gen.get('plan_hash'))[:16]}.plan.json"
                    active = [p for p in plan_files if p.name == expected_name and p.read_bytes() == on_disk]
                    stale = [p.name for p in plan_files if p.name != expected_name or p.read_bytes() != on_disk]
                    if not active:
                        failures.append(f"artifact-hash 活动产物缺失当前配置生成物: {expected_name}")
                    if stale:
                        failures.append(f"artifact-hash 存在过期或被手改生成物: {stale}")
                    verifier = ProgramMeta(cfg, programs_dir=programs)
                    loaded_ok = verifier.verify_artifact(root / "v2" / "artifacts" / expected_name)
                    if not loaded_ok.get("ok"):
                        failures.append(f"artifact-hash 落盘产物重新加载校验失败: {loaded_ok.get('errors')}")
                    tampered = on_disk[:-1] + (b" " if on_disk[-1:] != b" " else b"\n")
                    tampered_path = Path(td) / ("tampered-" + expected_name)
                    tampered_path.write_bytes(tampered)
                    tamper_result = verifier.verify_artifact(tampered_path)
                    if tamper_result.get("ok"):
                        failures.append("artifact-hash 实际改写落盘产物后重新加载未被拒绝")
                    checks.append({"name": "real_plan_artifact", "file": expected_name,
                                   "artifact_hash": sha, "bytes": len(on_disk),
                                   "regenerated_equal": on_disk == exp_bytes,
                                   "reload_verify_ok": bool(loaded_ok.get("ok")),
                                   "tamper_disk_rejected": not bool(tamper_result.get("ok")),
                                   "tamper_errors": tamper_result.get("errors")})
        except Exception as exc:
            failures.append(f"artifact-hash 真实生成链路异常: {type(exc).__name__}: {exc}")
    return _finish("artifact-hash", checks, failures)


def run_delete_check(root: Path = ROOT) -> dict[str, Any]:
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    for rel in DELETED_REQUIRED_ABSENT:
        exists = (root / rel).exists()
        checks.append({"path": rel, "should_exist": False, "exists": exists})
        if exists:
            failures.append(f"P4 待删除旧业务路径仍存在: {rel}")
    wb = root / "v2" / "workbench.py"
    if wb.exists():
        text = wb.read_text(encoding="utf-8")
        for name in ("BEHAVIOR_KINDS", "BEHAVIOR_ALLOWED_PARAMS", "exec(compile("):
            if name in text:
                failures.append(f"workbench.py 仍含 {name}")
    codegen = root / "v2" / "resources" / "codegen_templates.py"
    if codegen.exists():
        text = codegen.read_text(encoding="utf-8")
        if "_BEHAVIOR_HANDLERS" in text or "def render_code" in text:
            failures.append("codegen_templates.py 仍含业务模板 render_code/_BEHAVIOR_HANDLERS")
    active_art = [p for p in (root / "v2" / "artifacts").glob("*.generated.py") if p.is_file()] if (root / "v2" / "artifacts").exists() else []
    sys_art = sorted((root / "v2" / "systems").glob("*/artifacts/*.generated.py")) if (root / "v2" / "systems").exists() else []
    active_generated = sorted(active_art + sys_art)
    checks.append({"active_generated_py": [str(x.relative_to(root)) for x in active_generated]})
    if active_generated:
        failures.append(f"活动产物目录仍存在旧业务 .generated.py: {[str(x.relative_to(root)) for x in active_generated]}")
    # 已删除源的旧字节码不得继续被 Python 导入机制命中
    stale_pyc: list[str] = []
    if (root / "v2").exists():
        for pyc in sorted((root / "v2").rglob("*.pyc")):
            base = pyc.name.split(".cpython-")[0] + ".py"
            src = pyc.parent.parent / base
            if not src.exists():
                stale_pyc.append(str(pyc.relative_to(root)))
    checks.append({"stale_pyc": stale_pyc})
    if stale_pyc:
        failures.append(f"存在无源文件的旧字节码残留: {stale_pyc[:8]}")
    return _finish("delete-check", checks, failures)


def run_zero_core_diff(root: Path = ROOT, base_ref: str | None = None) -> dict[str, Any]:
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    uncovered: list[str] = []
    ref = base_ref or CORE_BASELINE_REF
    try:
        # 1) 相对固化基线提交，已提交的核心 diff 必须为 0（pending_amendment 声明路径除外）
        out = subprocess.run(["git", "-C", str(root), "diff", "--name-only", f"{ref}..HEAD", "--", *CORE_DIFF_PATHS],
                             capture_output=True, text=True, timeout=30)
        committed = [line.strip() for line in out.stdout.splitlines() if line.strip()]
        # 2) 工作区/暂存区核心改动也必须为 0（pending_amendment 声明路径除外）
        out2 = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", *CORE_DIFF_PATHS],
                              capture_output=True, text=True, timeout=30)
        changed_raw = [line.rstrip() for line in out2.stdout.splitlines() if line.strip()]
        changed = [line[3:] if len(line) > 3 and line[2] == " " else line.strip() for line in changed_raw]
        baseline_path = root / "v2" / "seal" / "self_lock_baseline.json"
        amendment: dict[str, Any] = {}
        approval_pending = False
        try:
            base_doc = json.loads(baseline_path.read_text(encoding="utf-8"))
            approval_pending = bool(base_doc.get("approval_required")) and not (base_doc.get("approvals") or [])
            if isinstance(base_doc.get("pending_amendment"), dict):
                amendment = base_doc["pending_amendment"]
        except Exception:
            amendment = {}
        allowed = set(amendment.get("core_paths") or []) if approval_pending and amendment.get("status") == "pending_human_approval" else set()
        committed_paths = [p for p in committed if p not in allowed]
        changed_paths = [p for p in changed if p not in allowed]
        pending_paths = sorted(set(committed) | set(changed)) if allowed else []
        checks.append({"base_ref": ref, "committed_core_paths": committed_paths,
                       "worktree_core_paths": changed_paths,
                       "pending_human_approval_core_paths": pending_paths,
                       "baseline_frozen": not bool(pending_paths)})
        if committed_paths:
            failures.append(f"相对核心基线 {ref} 存在已提交核心改动（未获人类审批）: {committed_paths}")
        if changed_paths:
            failures.append(f"核心目录存在未提交/已修改文件: {changed_paths}")
        if pending_paths:
            uncovered.append("L5 人类审批未完成：核心/meta 改动保留在 pending_amendment，不固化新基线")
    except Exception as exc:
        failures.append(f"git 检查失败: {exc}")
    return _finish("zero-core-diff", checks, failures, uncovered)


def _junit_outcomes(xml_path: Path, root: Path) -> dict[str, str]:
    """解析真实 pytest JUnit XML，映射为 相对测试文件::函数名 -> passed/failed/skipped。"""
    out: dict[str, str] = {}
    if not xml_path.exists():
        return out
    tree = ET.parse(xml_path)
    for tc in tree.getroot().iter("testcase"):
        cls = str(tc.attrib.get("classname") or "")
        name = str(tc.attrib.get("name") or "")
        if not cls or not name:
            continue
        rel = cls.replace(".", "/") + ".py"
        if not (root / rel).exists():
            parent = rel.rsplit("/", 1)[0] + ".py"
            if (root / parent).exists():
                rel = parent
        status = "passed"
        if tc.find("failure") is not None or tc.find("error") is not None:
            status = "failed"
        elif tc.find("skipped") is not None:
            status = "skipped"
        out[f"{rel}::{name}"] = status
    return out


def run_test_evidence(root: Path = ROOT, run: bool = True) -> dict[str, Any]:
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    req = run_requirements(root)
    if req["failures"] and all("未全覆盖" not in f for f in req["failures"]):
        # 追溯静态错误直接阻断
        failures.extend(req["failures"])
    req_path = root / "v2" / "tests" / "unified" / "requirements.yaml"
    data = _load_yaml(req_path) if req_path.exists() else {}
    files: list[str] = []
    required: list[tuple[str, str, str]] = []
    for row in data.get("requirements") or []:
        if row.get("status") != "implemented":
            continue
        rid = str(row.get("requirement_id") or "")
        evidences = list(row.get("assertion_evidence") or [])
        for tid in row.get("test_ids") or []:
            rel = tid.split("::", 1)[0]
            if rel not in files:
                files.append(rel)
            if not any(t == tid for _, t, _ in required):
                required.append((rid, str(tid), ""))
        for ev in evidences:
            if isinstance(ev, dict) and ev.get("test_id"):
                required.append((rid, str(ev["test_id"]), str(ev.get("assertion") or "")))
    files = [f for f in files if (root / f).exists()]
    if not files:
        failures.append("无可运行的需求行为测试")
    else:
        if run:
            env = os.environ.copy()
            env["V2_GATE_TEST_EVIDENCE_CHILD"] = "1"
            with tempfile.TemporaryDirectory(prefix="v2-test-evidence-") as td:
                junit = Path(td) / "junit.xml"
                proc = subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={junit}", *files],
                                      cwd=str(root), capture_output=True, text=True, timeout=300, env=env)
                checks.append({"pytest_files": files, "returncode": proc.returncode,
                               "tail": (proc.stdout + proc.stderr).splitlines()[-3:]})
                if proc.returncode != 0:
                    tail_lines = (proc.stdout + proc.stderr).splitlines()[-8:]
                    failures.append(f"需求行为测试失败: {tail_lines}")
                outcomes = _junit_outcomes(junit, root)
            # N7/N9：要求证据必须命中真实 pytest 观察结果，形成行为绑定摘要（非纯文本自填）
            observed = []
            missing = []
            for rid, tid, assertion in required:
                st = outcomes.get(tid)
                if st != "passed":
                    missing.append({"requirement_id": rid, "test_id": tid, "outcome": st or "not-executed"})
                observed.append({"requirement_id": rid, "test_id": tid, "assertion": assertion,
                                 "outcome": st or "not-executed"})
            observed_digest = hashlib.sha256(json.dumps(observed, sort_keys=True, ensure_ascii=False,
                                                        separators=(",", ":")).encode()).hexdigest()
            req_digest = next((c.get("sha256") for c in (req.get("checks") or [])
                               if c.get("name") == "requirements_digest"), None)
            binding_digest = hashlib.sha256(json.dumps(
                {"requirements_digest": req_digest, "observed_behavior_digest": observed_digest,
                 "passed_tests": sorted(k for k, v in outcomes.items() if v == "passed")},
                sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
            checks.append({"name": "behavior_binding", "executed_tests": len(outcomes),
                           "required_checks": len(observed), "missing_or_failed": missing[:10],
                           "observed_behavior_digest": observed_digest,
                           "requirements_digest": req_digest,
                           "requirements_behavior_binding_digest": binding_digest})
            if missing:
                failures.append(f"需求断言证据未命中真实 pytest 通过结果: {missing[:8]}（共 {len(missing)} 条）")
        else:
            checks.append({"pytest_files": files, "run": False,
                           "behavior_binding": "static-no-run: not claimed"})
    return _finish("test-evidence", checks, failures)

def run_behavior(root: Path = ROOT, run: bool = True) -> dict[str, Any]:
    """P7：走真实行为测试（TestBody/回放/定时/删除/四入口/UI E2E），不接受静态证据。"""
    failures: list[str] = []
    checks: list[dict[str, Any]] = []
    files: list[str] = []
    for category, paths in BEHAVIOR_CATEGORIES.items():
        missing = [rel for rel in paths if not (root / rel).exists()]
        checks.append({"category": category, "files": paths, "missing": missing})
        if missing:
            failures.append(f"behavior 类别 {category} 缺少测试文件: {missing}")
        for rel in paths:
            if rel not in files and (root / rel).exists():
                files.append(rel)
    if not files:
        failures.append("无可运行的行为测试")
        return _finish("behavior", checks, failures)
    if not run:
        checks.append({"name": "behavior_pytest", "files": files, "run": False})
        return _finish("behavior", checks, failures)
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", *files],
                          cwd=str(root), capture_output=True, text=True, timeout=300)
    tail = (proc.stdout + proc.stderr).splitlines()[-4:]
    checks.append({"name": "behavior_pytest", "files": files, "returncode": proc.returncode, "tail": tail})
    if proc.returncode != 0:
        failures.append(f"P7 行为测试失败: {tail[-1] if tail else 'pytest error'}")
    return _finish("behavior", checks, failures)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="arch_gate.py")
    ap.add_argument("stage", choices=["requirements", "core-boundary", "artifact-hash", "delete-check",
                                      "zero-core-diff", "test-evidence", "self-lock", "behavior"])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--no-run", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root)
    if args.stage == "requirements":
        report = run_requirements(root)
    elif args.stage == "core-boundary":
        report = run_core_boundary(root)
    elif args.stage == "artifact-hash":
        report = run_artifact_hash(root)
    elif args.stage == "delete-check":
        report = run_delete_check(root)
    elif args.stage == "zero-core-diff":
        report = run_zero_core_diff(root)
    elif args.stage == "test-evidence":
        report = run_test_evidence(root, run=not args.no_run)
    elif args.stage == "behavior":
        report = run_behavior(root, run=not args.no_run)
    elif args.stage == "self-lock":
        if str(root) not in sys.path:
            sys.path.insert(0, str(root))
        from v2.seal.self_lock import run_self_lock
        report = run_self_lock(root)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not report["failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
