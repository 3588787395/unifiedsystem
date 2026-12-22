"""S6 统一体捕获声明 / 手写逃生口闸门（默认关闭，仅 advanced:true + 审批可开）。"""
from __future__ import annotations
import json
import re
from pathlib import Path
from typing import Any

APPROVALS_NAME = "ESCAPE-APPROVALS.json"
GENERATED_HEADER = "# GENERATED - DO NOT EDIT"


def _approvals(root: Path) -> list[dict[str, Any]]:
    for cand in (Path(root) / "locks" / APPROVALS_NAME, Path(root).parent / "locks" / APPROVALS_NAME):
        if cand.exists():
            try: return json.loads(cand.read_text(encoding="utf-8")).get("items", [])
            except Exception: return []
    return []


def _human_approver(approver: Any) -> bool:
    if not isinstance(approver, str):
        return False
    a = approver.strip()
    if not a:
        return False
    if a.startswith("human:"):
        return len(a) > 6
    if ":" in a:
        return False
    low = a.lower()
    if any(tok in low for tok in ("agent", "auditor", "workbench", "assistant", "system", "bot")):
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_.\-\u4e00-\u9fff]+", a))


def _approved(items: list[dict[str, Any]], kind: str, target: str) -> bool:
    for it in items:
        if it.get("kind") != kind or it.get("target") != target or it.get("status") != "approved": continue
        aps = it.get("approvers") or []; author = it.get("author")
        if (isinstance(aps, list) and len(aps) >= 2 and len(set(aps)) == len(aps)
                and author and author not in aps and all(_human_approver(a) for a in aps)
                and _human_approver(author)):
            return True
    return False


def enforce_bodies(root: Path, bodies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """load_config 调用：advanced:true 的手写定义默认拒绝，除非有有效审批记录。"""
    items = _approvals(root)
    for b in bodies:
        adv = b.get("advanced")
        if adv:
            if not _approved(items, "body", str(b.get("id"))):
                raise ValueError(f"手写逃生口默认关闭：body {b.get('id')} 声明 advanced:true 但无有效审批（需 {APPROVALS_NAME} 中 2 名互异非作者审批人）")
    return bodies


def audit_artifacts(artifacts_dir: str | Path, root: str | Path | None = None) -> dict[str, Any]:
    """产物默认必须是生成物（GENERATED 头 + hash 行）；手写产物默认拒绝，除非有审批记录。"""
    art = Path(artifacts_dir); items = _approvals(Path(root) if root else art.parent.parent)
    rows = []; bad = []
    for p in sorted(art.glob("*.generated.py")):
        text = p.read_text(encoding="utf-8", errors="replace")
        manual = ("# HANDWRITTEN" in text) or (not text.startswith(GENERATED_HEADER)) or ("# hash: sha256:" not in text)
        approved = _approved(items, "artifact", p.name) if manual else True
        rows.append({"file": p.name, "generated_header": text.startswith(GENERATED_HEADER), "hash_line": "# hash: sha256:" in text, "manual": manual, "approved": approved})
        if manual and not approved: bad.append(p.name)
    return {"ok": not bad, "checked": len(rows), "handwritten_rejected": bad, "rows": rows, "escape_default": "off"}
