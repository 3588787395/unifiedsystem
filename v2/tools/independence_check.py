#!/usr/bin/env python3
"""G2 身份分离机器检查：作者非审批、审批互异、参照产物范围审批人不得与参照作者重叠。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from v2.tools.lock import classify_risk  # 审批人数与风险分级单一事实源
DECISIONS = ROOT / "v2/locks/decisions"
REF_AUTHORS = ROOT / "v2/specs/reference-authors.json"
OUT = ROOT / "v2/evidence/r33/independence-check.json"


def load_refs(path: Path = REF_AUTHORS) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _norm(p: str) -> str:
    p = p.strip().replace("\\", "/")
    if p.startswith("./"):
        p = p[2:]
    return p


def _touches(files: list[str], prefix: str) -> bool:
    pre = _norm(prefix).rstrip("/")
    for f in files:
        fn = _norm(str(f))
        if fn == pre or fn.startswith(pre + "/") or fn.startswith(pre):
            return True
    return False


def check_decision(doc: dict, ref_doc: dict) -> list[dict]:
    issues: list[dict] = []
    did = doc.get("id") or doc.get("decision_id") or "<unknown>"
    status = doc.get("status")
    author = doc.get("author")
    approvers = doc.get("approvers") or []
    files = doc.get("changed_files") or []
    if status == "approved":
        low_auto = (not approvers) and classify_risk(files).get("tier") == "low" and int(classify_risk(files).get("required_approvers", 0)) == 0
        if not isinstance(approvers, list) or (not low_auto and (len(approvers) != 2 or len(set(approvers)) != 2)):
            issues.append({"decision": did, "rule": "two_distinct_approvers",
                           "detail": f"approved 单需要恰好 2 名互异审批人（仅低风险自动登记且 approvers=[] 时除外），当前 {approvers}"})
        if author and author in approvers:
            issues.append({"decision": did, "rule": "author_not_approver",
                           "detail": f"作者 {author} 不得作为审批人: {approvers}"})
        for ref in ref_doc.get("references", []):
            paths = ref.get("paths") or []
            if not any(_touches(files, p) for p in paths):
                continue
            authors = set(ref.get("authors") or [])
            overlap = sorted(set(approvers) & authors)
            if overlap:
                issues.append({"decision": did, "rule": "reference_author_not_approver",
                               "reference": ref.get("id"), "detail": f"审批范围包含参照产物 {paths}，审批人与参照作者重叠: {overlap}"})
    return issues


def check_all(decisions_dir: Path = DECISIONS, ref_path: Path = REF_AUTHORS) -> dict:
    ref_doc = load_refs(ref_path)
    rows, all_issues = [], []
    files = sorted(Path(decisions_dir).glob("*.json"))
    for p in files:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            all_issues.append({"decision": p.name, "rule": "parse", "detail": str(exc)})
            continue
        did = doc.get("id") or doc.get("decision_id") or p.stem
        issues = check_decision(doc, ref_doc)
        all_issues.extend(issues)
        rows.append({"file": p.name, "id": did, "status": doc.get("status"), "author": doc.get("author"),
                     "approvers": doc.get("approvers") or [], "changed_files_count": len(doc.get("changed_files") or []),
                     "issues": issues})
    return {
        "schema": "v2.independence.check.v1",
        "ok": not all_issues,
        "decisions_checked": len(rows),
        "approved_checked": sum(1 for r in rows if r["status"] == "approved"),
        "issues": all_issues,
        "decisions": rows,
        "reference_authors": ref_doc.get("references", []),
        "external_reference_slots": ref_doc.get("external_reference_slots", []),
        "policy": "v2/specs/independence-policy.md",
        "boundary_note": "机器规则验证角色分离结构；完全独立判定仍待外部参照方入场，不替代稳定版人类终审。",
    }


def main() -> int:
    rep = check_all()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": rep["ok"], "decisions_checked": rep["decisions_checked"], "issues": rep["issues"]}, ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
