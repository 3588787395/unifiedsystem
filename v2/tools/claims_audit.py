"""R50 P1-7：设计主张 → 可执行命令 / 原始证据 / 哈希 映射审计。

拒绝：缺应覆盖条目（当前 R52 为 #1–#200 共 200 条）中任一条、缺 command、缺 evidence、证据哈希不符、或“只有截图/录屏”的伪证据通过项。
用法: python3 v2/tools/claims_audit.py [--map PATH] [--json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MAP = ROOT / "evidence" / "audit" / "claims" / "CLAIMS-MAP.json"
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".webm", ".mp4", ".mov")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit_map(path: Path = DEFAULT_MAP) -> dict:
    issues: list[str] = []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"ok": False, "claims_total": 0, "issues": [f"映射文件不可读: {exc}"], "rows": []}
    rows = data.get("claims") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return {"ok": False, "claims_total": 0, "issues": ["映射缺少 claims 数组"], "rows": []}
    expected_total = data.get("expected_total", 200) if isinstance(data, dict) else 200
    if not isinstance(expected_total, int) or isinstance(expected_total, bool) or expected_total < 1:
        return {"ok": False, "claims_total": 0, "issues": [f"expected_total 非法: {expected_total!r}"], "rows": []}
    by_id: dict[int, dict] = {}
    out_rows = []
    for idx, row in enumerate(rows):
        if not isinstance(row, dict):
            issues.append(f"row[{idx}] 非对象")
            continue
        cid = row.get("id")
        if not isinstance(cid, int) or isinstance(cid, bool):
            issues.append(f"row[{idx}] id 非整数")
            continue
        if cid in by_id:
            issues.append(f"#{cid} 重复")
        by_id[cid] = row
        verdict = row.get("verdict")
        if verdict not in ("PASS", "FAIL", "OPEN"):
            issues.append(f"#{cid} verdict 非法: {verdict!r}")
        command = row.get("command")
        if not isinstance(command, str) or not command.strip():
            issues.append(f"#{cid} 缺少可执行 command")
        evidence = row.get("evidence")
        ev_paths: list[str] = []
        if not isinstance(evidence, list) or not evidence:
            issues.append(f"#{cid} 缺少原始证据")
            evidence = []
        non_image = False
        for ev in evidence:
            p = ev.get("path") if isinstance(ev, dict) else None
            if not isinstance(p, str) or not p.startswith("v2/"):
                issues.append(f"#{cid} 证据路径非法: {p!r}")
                continue
            target = ROOT.parent / p
            if not target.is_file():
                issues.append(f"#{cid} 证据不存在: {p}")
                continue
            if target.suffix.lower() not in IMAGE_SUFFIXES:
                non_image = True
            actual = file_sha256(target)
            if ev.get("sha256") != actual:
                issues.append(f"#{cid} 证据哈希不符: {p}")
            ev_paths.append(p)
        if verdict == "PASS" and evidence and not non_image:
            issues.append(f"#{cid} 仅以截图/录屏作为通过证据（拒绝伪证据）")
        if verdict == "PASS" and not ev_paths:
            issues.append(f"#{cid} PASS 无有效证据")
        out_rows.append({"id": cid, "verdict": verdict, "command": command, "evidence_count": len(ev_paths), "non_image_evidence": non_image})
    missing = [i for i in range(1, expected_total + 1) if i not in by_id]
    extra = [i for i in sorted(by_id) if i < 1 or i > expected_total]
    if missing:
        issues.append(f"缺主张条目: {missing}")
    if extra:
        issues.append(f"越界条目: {extra}")
    return {"ok": not issues and len(by_id) == expected_total, "claims_total": len(by_id), "pass": sum(1 for r in out_rows if r["verdict"] == "PASS"), "fail": sum(1 for r in out_rows if r["verdict"] == "FAIL"), "open": sum(1 for r in out_rows if r["verdict"] == "OPEN"), "issues": issues, "rows": out_rows}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default=str(DEFAULT_MAP))
    ap.add_argument("--json", action="store_true")
    ns = ap.parse_args(argv)
    report = audit_map(Path(ns.map))
    if ns.json:
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    else:
        print(f"ok={report['ok']} total={report.get('claims_total')} pass={report.get('pass')} fail={report.get('fail')} open={report.get('open')} issues={len(report['issues'])}")
        for item in report["issues"]:
            print(f"  - {item}")
        for row in report["rows"]:
            print(f"#{row['id']:02d} {row['verdict']} cmd={row['command']} evidence={row['evidence_count']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
