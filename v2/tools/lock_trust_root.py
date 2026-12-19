"""最小自锁信任根（CON-L9，≤200 行）：只读哈希清单 + 审批单判定，不递归保护自己。"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SEALED_GROUPS = ("engine", "core", "meta", "formation", "body_form", "test_stub", "terminal")
REQUIRED_FIELDS = ("id", "title", "author", "status", "changed_files", "sha256_before", "sha256_after",
                   "evidence", "document_basis", "rollback", "approvers")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def group_files(root: Path, group: str) -> list[Path]:
    base = root / ("seal/formation.py" if group == "formation" else "seal/body_form.py" if group == "body_form"
                   else "tests/stub.py" if group == "test_stub" else group)
    if base.is_dir():
        return sorted(p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    return [base]


def scan(root: Path | str | None = None) -> dict[str, dict[str, str]]:
    base = Path(root) if root else ROOT
    out: dict[str, dict[str, str]] = {}
    for group in SEALED_GROUPS:
        rows: dict[str, str] = {}
        for path in group_files(base, group):
            rows[path.relative_to(base).as_posix()] = sha256_file(path)
        out[group] = rows
    return out


def verify_manifest(manifest: dict[str, dict[str, str]], root: Path | str | None = None) -> list[str]:
    base = Path(root) if root else ROOT
    problems: list[str] = []
    for group, rows in manifest.items():
        for rel, expected in rows.items():
            path = base / rel
            if not path.exists():
                problems.append(f"missing:{rel}")
            elif path.is_dir():
                problems.append(f"not_file:{rel}")
            elif sha256_file(path) != expected:
                problems.append(f"mismatch:{rel}")
    return problems


def decision_problems(decision: dict[str, Any]) -> list[str]:
    missing = [key for key in REQUIRED_FIELDS if key not in decision]
    if missing:
        return [f"missing_fields:{missing}"]
    problems: list[str] = []
    if decision.get("status") != "approved":
        problems.append("status_not_approved")
    approvers = decision.get("approvers")
    author = decision.get("author")
    if not isinstance(author, str) or not author.strip():
        problems.append("author_empty")
    if not isinstance(approvers, list) or len(approvers) != 2:
        problems.append("approvers_count_not_2")
        return problems
    if len(set(approvers)) != 2:
        problems.append("approvers_not_distinct")
    if author in approvers:
        problems.append("author_self_approval")
    return problems


def pending_items(pending: list[dict[str, Any]] | dict[str, Any] | None) -> list[dict[str, Any]]:
    if isinstance(pending, dict):
        return list(pending.get("items") or [])
    return list(pending or [])


def trust_check(root: Path | str | None = None) -> dict[str, Any]:
    """只读检查：清单逐个字节比对 + 审批单合法性 + 待审批项；绝不写盘、不递归自测。"""
    base = Path(root) if root else ROOT
    lock_path = base / "locks/seal.lock.json"
    pending_path = base / "locks/PENDING-APPROVALS.json"
    decisions_dir = base / "locks/decisions"
    if not lock_path.exists():
        return {"ok": False, "mismatches": ["missing:locks/seal.lock.json"], "invalid_decisions": [], "pending": []}
    manifest = json.loads(lock_path.read_text(encoding="utf-8"))
    mismatches = verify_manifest(manifest, base)
    invalid: list[str] = []
    if decisions_dir.is_dir():
        for path in sorted(decisions_dir.glob("DECISION-*.json")):
            try:
                problems = decision_problems(json.loads(path.read_text(encoding="utf-8")))
            except Exception as exc:
                problems = [f"unreadable:{type(exc).__name__}"]
            if problems:
                invalid.append(f"{path.name}:{','.join(problems)}")
    pending = pending_items(json.loads(pending_path.read_text(encoding="utf-8"))) if pending_path.exists() else []
    return {"ok": not mismatches and not invalid, "mismatches": mismatches, "invalid_decisions": invalid, "pending": pending}
