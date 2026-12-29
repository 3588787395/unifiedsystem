#!/usr/bin/env python3
"""生成新架构审核包（只读、未签署）：绑定当前 commit 与 arch_gate 实测结果。

不修改任何历史 VERDICT/seal/证据；不伪造人工审批或签名。输出：
  REVIEW-PACKET.html / SUMMARY.md / manifest.json
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2.tools import arch_gate  # noqa: E402

ALL_STAGES = ("requirements", "core-boundary", "artifact-hash", "delete-check",
              "zero-core-diff", "self-lock", "test-evidence", "behavior")
RUNNERS = {
    "requirements": lambda root: arch_gate.run_requirements(root),
    "core-boundary": lambda root: arch_gate.run_core_boundary(root),
    "artifact-hash": lambda root: arch_gate.run_artifact_hash(root),
    "delete-check": lambda root: arch_gate.run_delete_check(root),
    "zero-core-diff": lambda root: arch_gate.run_zero_core_diff(root),
    "self-lock": lambda root: __import__("v2.seal.self_lock", fromlist=["run_self_lock"]).run_self_lock(root),
    "test-evidence": lambda root: arch_gate.run_test_evidence(root, run=True),
    "behavior": lambda root: arch_gate.run_behavior(root, run=True),
}


def _git(root: Path, *args: str) -> str:
    p = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return p.stdout.strip()


def collect_gate_reports(root: Path = ROOT, stages: tuple[str, ...] = ALL_STAGES) -> dict[str, Any]:
    reports = {}
    for name in stages:
        fn = RUNNERS[name]
        reports[name] = fn(root)
    return reports


def generate_packet(root: Path = ROOT, out_dir: Path | None = None,
                    stages: tuple[str, ...] = ALL_STAGES) -> dict[str, Any]:
    root = Path(root)
    out = Path(out_dir) if out_dir else root / "v2" / "evidence" / "unified-review-current"
    out.mkdir(parents=True, exist_ok=True)
    commit = _git(root, "rev-parse", "HEAD")
    subject = _git(root, "log", "-1", "--pretty=%s")
    status_lines = [x for x in _git(root, "status", "--short").splitlines() if x.strip()]
    reports = collect_gate_reports(root, stages)
    req_report = reports.get("requirements") or arch_gate.run_requirements(root)
    req_checks = req_report.get("checks") or []
    counts = next((c for c in req_checks if c.get("name") == "requirements_count"), {})
    uncovered = sorted({u for r in reports.values() for u in (r.get("uncovered_clauses") or [])})
    failures = {k: list(v.get("failures") or []) for k, v in reports.items() if v.get("failures")}
    approval_pending = any("L5" in str(u) or "人工审批" in str(u) for u in uncovered)
    manifest: dict[str, Any] = {
        "schema": "unified-review-packet.v1",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "candidate_commit": commit,
        "commit_subject": subject,
        "worktree_status": status_lines,
        "stages": stages,
        "gate_reports": reports,
        "gate_failures": failures,
        "requirements": counts,
        "uncovered_clauses": uncovered,
        "independent_audit": {"status": "pending", "reviewer": "", "commit": "", "verdict": ""},
        "human_approval": {"status": "pending" if approval_pending else "not-required-by-gates",
                           "approvals": [], "signed_by": []},
        "unsigned": True,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    rows = []
    for name in stages:
        r = reports[name]
        fails = r.get("failures") or []
        cls = "pass" if not fails else "fail"
        rows.append(f"<tr class='{cls}'><td>{html.escape(name)}</td><td>{'通过' if not fails else '失败'}</td>"
                    f"<td>{html.escape('; '.join(fails) or '—')}</td>"
                    f"<td>{html.escape(json.dumps(r.get('uncovered_clauses') or [], ensure_ascii=False))}</td></tr>")
    failed_json = json.dumps(failures, ensure_ascii=False)
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>统一体系统 v2 架构重构独立审核包</title>
<style>body{{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;padding:24px}}
table{{border-collapse:collapse;width:100%;margin:12px 0}}td,th{{border:1px solid #334155;padding:8px;text-align:left}}
.pass{{background:#052e16}}.fail{{background:#450a0a}}.warn{{background:#3b2f0b}}.box{{border:1px solid #334155;padding:12px;border-radius:8px;margin:12px 0}}
code{{color:#93c5fd}}h1,h2{{margin:8px 0}}</style></head><body>
<h1>统一体系统 v2 · 架构重构独立审核包</h1>
<div class="box"><b>候选提交：</b><code>{html.escape(commit)}</code> {html.escape(subject)}<br>
<b>生成时间：</b>{html.escape(manifest['generated_at'])}<br>
<b>需求统计：</b>共 {counts.get('count', '?')} / 已实现 {counts.get('implemented', '?')} / 未实现 {counts.get('not_implemented', '?')}<br>
<b>门禁失败：</b>{html.escape(json.dumps(failed_json, ensure_ascii=False))}</div>
<h2>自动门禁实测</h2><table><tr><th>阶段</th><th>结果</th><th>failures</th><th>uncovered</th></tr>{''.join(rows)}</table>
<div class="box warn"><h2>独立审核（待发生）</h2>审核人：____________________　复核提交：____________________　结论：□ PASS □ FAIL<br>说明：本包未伪造独立审核结论，必须由固定独立审核者只读复核本提交后填写。</div>
<div class="box warn"><h2>人类审批（待发生，不代签）</h2>审批人1：____________________　签署时间：____________________<br>
审批人2：____________________　签署时间：____________________<br>
当前 approvals 数量：0；状态：<code>pending</code>。未获真实人类签署前不得宣称计划完成或启用锁。</div>
<h2>工作树状态提示</h2><pre>{html.escape(chr(10).join(status_lines) or 'clean')}</pre>
</body></html>"""
    (out / "REVIEW-PACKET.html").write_text(page, encoding="utf-8")
    summary = [
        "# 统一体系统 v2 架构重构审核摘要", "",
        f"- 候选提交：`{commit}` {subject}",
        f"- 生成时间：{manifest['generated_at']}",
        f"- 需求统计：{counts.get('count', '?')} / implemented {counts.get('implemented', '?')} / not_implemented {counts.get('not_implemented', '?')}",
        f"- 门禁失败：{json.dumps(failures, ensure_ascii=False)}",
        f"- 未覆盖条款：{json.dumps(uncovered, ensure_ascii=False)}",
        "- 独立审核：pending（未伪造）",
        "- 人类审批：pending，approvals=[]，未代签", "",
        "## 门禁结果", "",
    ]
    for name in stages:
        r = reports[name]
        summary.append(f"- {name}: {'PASS' if not (r.get('failures') or []) else 'FAIL'} {json.dumps(r.get('failures') or [], ensure_ascii=False)}")
    (out / "SUMMARY.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    files = {}
    for name in ("REVIEW-PACKET.html", "SUMMARY.md", "manifest.json"):
        p = out / name
        files[name] = {"sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size}
    manifest["files"] = files
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--out", default=None)
    ap.add_argument("--stages", default=",".join(ALL_STAGES))
    a = ap.parse_args(argv)
    stages = tuple(x.strip() for x in a.stages.split(",") if x.strip())
    manifest = generate_packet(Path(a.root), Path(a.out) if a.out else None, stages)
    print(json.dumps({"ok": not manifest["gate_failures"], "out": str(Path(a.out) if a.out else ROOT / "v2/evidence/unified-review-current"),
                      "commit": manifest["candidate_commit"], "failures": manifest["gate_failures"],
                      "uncovered": manifest["uncovered_clauses"]}, ensure_ascii=False))
    return 0 if not manifest["gate_failures"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
