"""R52–R56：金句清单入仓、claims #1–#404、audit README 与 VERDICT 动态审计回归。"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
LISTS = V2 / "evidence" / "audit" / "claims" / "lists"
NAMES = [
    "统一体系统v2-设计金句名言决定观点完整清单.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R50增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R51增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R52增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R53增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R54增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R55增补.md",
    "统一体系统v2-设计金句名言决定观点完整清单-R56增补.md",
]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _parse(p: Path) -> list[dict]:
    text = p.read_text(encoding="utf-8")
    ms = list(re.finditer(r"^### (\d+)\. 金句/观点\s*$", text, re.M))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        blk = text[m.end():end]
        q = re.search(r"```text\n(.*?)\n```", blk, re.S)
        src = re.search(r"\*\*出处\*\*：`([^`]+)`", blk)
        out.append({"id": int(m.group(1)), "quote": q.group(1) if q else "", "src": src.group(1) if src else ""})
    return out


def test_quote_lists_archived_and_all_404_quotes_match_sources_exact():
    man = json.loads((LISTS / "MANIFEST.json").read_text(encoding="utf-8"))
    assert man["total_claims"] == 404
    assert len(man["files"]) == 8
    for row in man["files"]:
        p = ROOT / row["file"]
        assert p.is_file()
        assert p.stat().st_size == row["bytes"]
        assert _sha(p) == row["sha256"]
    all_items = []
    expected_ranges = [(1, 44), (45, 88), (89, 144), (145, 200), (201, 256), (257, 312), (313, 368), (369, 404)]
    for name, (lo, hi) in zip(NAMES, expected_ranges):
        items = _parse(LISTS / name)
        assert [x["id"] for x in items] == list(range(lo, hi + 1)), name
        all_items.extend(items)
    assert [x["id"] for x in all_items] == list(range(1, 405))
    assert len({x["quote"] for x in all_items}) == 404
    for x in all_items:
        if not x["src"].startswith("unifiedsystem/"):
            continue  # 主项目目录《设计纲要重写稿》等非仓库内源不参与仓库行比对；所有仓内源 (#45 起及 #82/#83) 全量核验
        m = re.match(r"unifiedsystem/(.+?):L(\d+)(?:-L(\d+))?$", x["src"])
        assert m, (x["id"], x["src"])
        rel, a, b = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
        fp = ROOT / rel
        assert fp.is_file(), (x["id"], rel)
        lines = fp.read_text(encoding="utf-8").splitlines()
        assert "\n".join(lines[a - 1:b]) == x["quote"], f"#{x['id']} quote/line mismatch at {x['src']}"


def test_r52_p2_acceptance_references_corrected_and_honest():
    text = (LISTS / NAMES[3]).read_text(encoding="utf-8")
    assert "全部已入仓 VERDICT 目录" in text
    assert "原手稿中的 `config/graph.py` 历史路径在当前仓库不存在" in text
    assert "历史手稿中的 `SixSlotViewer`/`put/apply_delta/remove/upsert` 在当前仓库 grep 为 0" in text
    assert "保留为开放残差，不得冒充通过" in text


def test_claims_map_expanded_to_404_with_lists_and_evidence_hashes():
    sys.path.insert(0, str(V2 / "tools"))
    import claims_audit

    mp = V2 / "evidence" / "audit" / "claims" / "CLAIMS-MAP.json"
    data = json.loads(mp.read_text(encoding="utf-8"))
    assert data["expected_total"] == 404 and len(data["claims"]) == 404
    by_id = {c["id"]: c for c in data["claims"]}
    assert sorted(by_id) == list(range(1, 405))
    for cid in range(89, 405):
        row = by_id[cid]
        assert row["verdict"] == "PASS"
        assert row["command"].strip()
        assert row.get("source_quote_list") in {
            "v2/evidence/audit/claims/lists/" + NAMES[2],
            "v2/evidence/audit/claims/lists/" + NAMES[3],
            "v2/evidence/audit/claims/lists/" + NAMES[4],
            "v2/evidence/audit/claims/lists/" + NAMES[5],
            "v2/evidence/audit/claims/lists/" + NAMES[6],
            "v2/evidence/audit/claims/lists/" + NAMES[7],
        }
        assert any(e["path"] == row["source_quote_list"] for e in row["evidence"])
    rep = claims_audit.audit_map(mp)
    assert rep["ok"], rep["issues"]
    assert rep["claims_total"] == 404 and rep["pass"] == 400 and rep["fail"] == 0 and rep["open"] == 4
    # 少一条/多一条均结构性拒绝
    for mutate in ("drop", "extra"):
        bad = json.loads(json.dumps(data))
        if mutate == "drop":
            bad["claims"] = bad["claims"][:-1]
        else:
            extra = json.loads(json.dumps(bad["claims"][-1]))
            extra["id"] = 405
            bad["claims"].append(extra)
        bp = ROOT / "v2" / "tests" / f"_tmp_claims_{mutate}.json"
        try:
            bp.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            rr = claims_audit.audit_map(bp)
            assert not rr["ok"], (mutate, rr["issues"])
        finally:
            bp.unlink(missing_ok=True)


def test_doc_drift_readme_checks_reject_missing_verdict_and_stale_facts():
    sys.path.insert(0, str(V2 / "tools"))
    import doc_drift_audit as dda

    codes = ["VERDICT-75", "VERDICT-76", "VERDICT-77", "VERDICT-78"]
    good = (
        "- **当前候选**：`stable-candidate-r52`（abc1234）\n"
        "- **测试**：clean-clone 归一化基线 **708 passed**。\n"
        "| VERDICT-77 | 复核 | 有效 |\n| VERDICT-78 | 审核 | 有效 |\n"
        "VERDICT-75 VERDICT-76\n"
    )
    assert dda.check_readme_text(good, "stable-candidate-r52", 708, codes) == []
    assert any("VERDICT-77" in x for x in dda.check_readme_text(good.replace("VERDICT-77", "X"), "stable-candidate-r52", 708, codes))
    assert any("VERDICT-78" in x for x in dda.check_readme_text(good.replace("VERDICT-78", "X"), "stable-candidate-r52", 708, codes))
    assert any("当前候选过期" in x for x in dda.check_readme_text(good, "stable-candidate-r51", 708, codes))
    assert any("未写当前测试计数" in x for x in dda.check_readme_text(good.replace("708 passed", "701 passed"), "stable-candidate-r52", 708, codes))
    assert any("695 passed" in x for x in dda.check_readme_text(good + "\nR50 695 passed\n", "stable-candidate-r52", 708, codes))


def test_doc_drift_verdict_dirs_dynamic_and_tamper_detected(tmp_path):
    sys.path.insert(0, str(V2 / "tools"))
    import doc_drift_audit as dda

    root = tmp_path / "repo"
    d = root / "v2" / "evidence" / "audit" / "VERDICT-79-r52-post-fix"
    d.mkdir(parents=True)
    report = d / "report.md"
    report.write_text("ok", encoding="utf-8")
    man = {"files": [{"file": "v2/evidence/audit/VERDICT-79-r52-post-fix/report.md", "sha256": _sha(report)}]}
    (d / "MANIFEST.json").write_text(json.dumps(man), encoding="utf-8")
    assert dda.check_verdict_dir(d, root) == []
    report.write_text("tampered", encoding="utf-8")
    assert any("hash" in x for x in dda.check_verdict_dir(d, root))
    # 真实仓库动态扫描必须覆盖 75/76/77/78/82
    rep = dda.check_repo(ROOT)
    assert rep["ok"], rep["issues"]
    assert {"VERDICT-75", "VERDICT-76", "VERDICT-77", "VERDICT-78", "VERDICT-82", "VERDICT-86"} <= set(rep["checks"]["verdict_codes"])
    assert all(x in rep["checks"]["verdict_dirs_checked"] for x in (
        "VERDICT-75-r50-post-fix", "VERDICT-76-r51", "VERDICT-77-r51-post-fix", "VERDICT-78-r52", "VERDICT-82-r53"))