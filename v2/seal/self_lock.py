"""最小自锁基线（≤200 行，手写信任根）：L1 类型 / L2 链接 / L3 测试证据 / L4 运行时断言 / L5 人工审批状态。

诚实边界：本模块只校验与报告；高风险核心改动的 L5 人工审批尚未完成，不代签。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from ..core import invariants
from ..core.compiler import MODULE_KEYS
from ..core.hash import sha256_bytes

ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = Path(__file__).resolve().with_name("self_lock_baseline.json")
_BASE_HASHED = (
    "v2/core/protocol.py", "v2/core/invariants.py", "v2/core/six_slot.py",
    "v2/core/program_schema.py", "v2/core/interpreter.py", "v2/core/compiler.py",
    "v2/core/program_runtime.py", "v2/core/engine_ops.py", "v2/core/observer.py",
    "v2/engine/engine.py", "v2/engine/bus.py", "v2/engine/timer.py", "v2/engine/snapshot.py",
    "v2/meta/program_meta.py", "v2/meta/meta_body.py",
)
# 扩展哈希范围到 meta/seal/ui/resources 全量真实活动文件（不含自锁自身，避免自指）
_EXTRA_HASHED = tuple(
    p.relative_to(ROOT).as_posix()
    for d in ("v2/meta", "v2/seal", "v2/ui", "v2/resources")
    for p in sorted((ROOT / d).glob("*.py"))
    if p.name != "self_lock.py"
)
HASHED_FILES = tuple(dict.fromkeys((*_BASE_HASHED, *_EXTRA_HASHED)))
META_ALLOWED_IMPORTS = ("..core", "..engine", "..resources", ".config_loader", ".config_reuse", ".config_transaction", ".program_meta")
FORBIDDEN = (
    ("business_kind", re.compile(r"BEHAVIOR_KINDS|rolling_indicator|trading_signal|exec\s*\(|eval\s*\(")),
    ("ninth_protocol", re.compile(r"FP9|REQUIRED_FIELDS\s*=.*[^0-9a-zA-Z_]FP9")),
)


def _sha(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def check_types(inv: Any = None) -> list[str]:
    inv = inv or invariants
    failures: list[str] = []
    if tuple(inv.SKELETON) != ("id", "role", "version", "contract", "state", "modules"):
        failures.append("L1 六骨架字段被改动")
    if len(tuple(inv.PROTOCOLS)) != 8 or tuple(inv.PROTOCOLS)[-1] != "FP8_selftest":
        failures.append("L1 8 协议固定为 FP1..FP8 被破坏")
    if len(tuple(MODULE_KEYS)) != 11 or len(set(MODULE_KEYS)) != 11:
        failures.append("L1 11 模块固定被破坏")
    if tuple(inv.ENVELOPE) != ("id", "ts", "seq", "category", "kind", "subject", "payload", "meta"):
        failures.append("L1 事件信封 8 字段被改动")
    if tuple(inv.TIMER_REG) != ("body_id", "kind", "interval", "end_time"):
        failures.append("L1 定时注册结构被改动")
    if len(tuple(inv.RESOURCE_METHODS)) != 8:
        failures.append("L1 资源协议 8 方法被改动")
    return failures


def load_baseline(path: Path = BASELINE_PATH) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def build_baseline(root: Path = ROOT) -> dict[str, Any]:
    hashes = {rel: _sha(root / rel) for rel in HASHED_FILES if (root / rel).exists()}
    return {"schema": "self-lock-baseline.v1", "hashes": hashes,
            "approval_required": True, "approvals": []}


def check_baseline(root: Path = ROOT, baseline: dict[str, Any] | None = None) -> list[str]:
    base = baseline or load_baseline()
    failures: list[str] = []
    if not isinstance(base, dict) or not isinstance(base.get("hashes"), dict):
        return ["L2 自锁基线缺失或非法"]
    for rel in HASHED_FILES:
        path = root / rel
        if not path.exists():
            failures.append(f"L2 核心文件缺失: {rel}")
            continue
        want = (base.get("hashes") or {}).get(rel)
        got = _sha(path)
        if want != got:
            failures.append(f"L2 核心基线哈希被改动: {rel}")
    return failures


def check_imports(root: Path = ROOT) -> list[str]:
    failures: list[str] = []
    target = root / "v2" / "meta" / "meta_body.py"
    if target.exists():
        text = target.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*(?:from|import)\s+([^\s]+)", text, flags=re.M):
            mod = m.group(1)
            if not any(mod.startswith(p) for p in META_ALLOWED_IMPORTS) and not mod.startswith(("__future__", "typing")):
                failures.append(f"L2 meta_body 越界依赖: {mod}")
    return failures


def scan_forbidden(text: str, where: str = "<text>") -> list[str]:
    failures: list[str] = []
    for label, pat in FORBIDDEN:
        m = pat.search(text)
        if m:
            failures.append(f"B 禁止清单命中 {label} @ {where}: {m.group(0)!r}")
    return failures


def check_forbidden(root: Path = ROOT) -> list[str]:
    failures: list[str] = []
    for rel in ("v2/meta/program_meta.py", "v2/meta/meta_body.py"):
        path = root / rel
        if path.exists():
            failures.extend(scan_forbidden(path.read_text(encoding="utf-8"), rel))
    return failures


def check_test_evidence_catalog(root: Path = ROOT) -> list[str]:
    import yaml
    req = root / "v2" / "tests" / "unified" / "requirements.yaml"
    if not req.exists():
        return ["L3 行为需求清单缺失"]
    try:
        data = yaml.safe_load(req.read_text(encoding="utf-8")) or {}
        rows = data.get("requirements") or []
    except Exception as exc:
        return [f"L3 行为需求清单不可解析: {exc}"]
    missing = [r.get("requirement_id") for r in rows if not r.get("test_ids") or not r.get("expected_observable")]
    return [f"L3 需求缺行为证据: {x}" for x in missing[:8]]


def check_runtime_assertions() -> list[str]:
    failures: list[str] = []
    try:
        invariants.assert_envelope({"id": "1", "ts": 0, "seq": 0, "category": "Event", "kind": "x", "subject": "s", "payload": {}, "meta": {}})
        invariants.assert_timer_registration({"body_id": "b", "kind": "k", "interval": 1, "end_time": "inf"})
    except invariants.InvariantViolation as exc:
        failures.append(f"L4 合法结构被误拒: {exc}")
    for bad in ({"id": "1"}, {"id": "1", "ts": 0, "seq": 0, "category": "Event", "kind": "x", "subject": "s", "payload": {}}):
        try:
            invariants.assert_envelope(bad)
            failures.append("L4 缺字段事件未被运行时断言拦截")
        except invariants.InvariantViolation:
            pass
    return failures


def run_self_lock(root: Path = ROOT) -> dict[str, Any]:
    layers = {"L1_types": check_types(), "L2_baseline": check_baseline(root),
              "L2_imports": check_imports(root), "L2_forbidden": check_forbidden(root),
              "L3_evidence": check_test_evidence_catalog(root), "L4_runtime": check_runtime_assertions()}
    failures = [f for items in layers.values() for f in items]
    base = load_baseline() or {}
    approval_pending = bool(base.get("approval_required")) and not (base.get("approvals") or [])
    checks = [{"name": k, "failures": len(v)} for k, v in layers.items()]
    checks.append({"name": "L5_human_approval", "required": True, "pending": approval_pending})
    report = {"stage": "self-lock", "checks": checks, "failures": failures,
              "uncovered_clauses": ["L5 人工审批未完成（不代签）"] if approval_pending else [],
              "approval_pending": approval_pending}
    report["evidence_hash"] = hashlib.sha256(json.dumps(report, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return report
