"""R51 审核修复回归：文档/归档漂移机械检查（doc_drift_audit）。"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
sys.path.insert(0, str(V2 / "tools"))


def test_doc_drift_audit_real_repo_ok():
    import doc_drift_audit as dda

    rep = dda.check_repo(ROOT)
    assert rep["ok"], rep["issues"]
    assert rep["checks"]["candidate_tag"].startswith("stable-candidate-r")
    assert rep["checks"]["seal_lock_sha256"]


def test_checklist_text_rejects_stale_or_wrong_seal_hash():
    import doc_drift_audit as dda

    real_hash = "90edc26fc994b21a0a0ca936252baf1fc1db414fd1a412c6399f9d9ab6bc6de4"
    good = (
        "> 当前锁事实（由 doc_drift_audit.py 校验）：带可信基线实测 `LOCK_MISMATCH / exit_code=1 / reason_class=disk_changed_lock_not_resealed / diff_files=106 项`；"
        f"当前 `v2/locks/seal.lock.json` sha256 = `{real_hash}`。\n"
    )
    assert dda.check_checklist_text(good, real_hash) == []
    wrong = good.replace(real_hash, "0" * 64)
    issues = dda.check_checklist_text(wrong, real_hash)
    assert issues and any("sha256" in x for x in issues), issues
    stale = good + "\n当前实测 `python v2/tools/lock.py status` = **exit 1 / 8 MISMATCH**\n"
    issues2 = dda.check_checklist_text(stale, real_hash)
    assert issues2 and any("历史" in x or "过期" in x for x in issues2), issues2


def test_tasks_text_rejects_old_naming_gap_and_missing_current_tag():
    import doc_drift_audit as dda

    tag = "stable-candidate-r51"
    issues = dda.check_tasks_text("当前候选 `stable-candidate-r50`；**无 `tick_source`/`factor_calc`**", tag)
    assert len(issues) >= 2, issues
    ok = f"当前候选基线为 `{tag}`；LOCK_MISMATCH / exit_code=1 / diff_files=106 项；原 2/6 命名缺口已关闭（tick_source/factor_calc 已存在）。"
    assert dda.check_tasks_text(ok, tag) == []


def test_progress_archive_coverage_requires_four_files_or_exception(tmp_path):
    import doc_drift_audit as dda

    arch = tmp_path / "progress-archives"
    r33 = arch / "r33"
    r33.mkdir(parents=True)
    for name in ("unifiedsystem-r33-progress.tar.gz", "SEAL-MANIFEST.json", "ARCHIVE.sha256", "RESTORE.md"):
        (r33 / name).write_text("x", encoding="utf-8")
    (r33 / "SEAL-MANIFEST.json").write_text(json.dumps({"seal_lock_unchanged": True, "mutated_approvals_or_seal": False}), encoding="utf-8")
    (arch / "ARCHIVE-EXCEPTION-R51.md").write_text("例外范围：r34\n", encoding="utf-8")
    issues = dda.check_archive_coverage(arch, 33, 34)
    assert issues == [], issues
    # 缺 r35 且无例外 → 报错
    issues2 = dda.check_archive_coverage(arch, 33, 35)
    assert any("r35" in x for x in issues2), issues2


def test_verdict_manifest_hash_checked(tmp_path):
    import doc_drift_audit as dda

    d = tmp_path / "VERDICT-75"
    d.mkdir()
    (d / "report.md").write_text("report", encoding="utf-8")
    sha = hashlib.sha256(b"report").hexdigest()
    (d / "MANIFEST.json").write_text(json.dumps({"files": [{"file": "report.md", "sha256": sha}]}), encoding="utf-8")
    assert dda.check_verdict_dir(d) == []
    (d / "report.md").write_text("tampered", encoding="utf-8")
    issues = dda.check_verdict_dir(d)
    assert issues and any("hash" in x or "哈希" in x for x in issues), issues


def test_main_doc_drift_check_function_inventory_and_historical_report(tmp_path):
    import doc_drift_audit as dda

    ops = len((V2 / "resources" / "operators.py").read_text(encoding="utf-8").splitlines())
    lock_lines = len((V2 / "tools" / "lock.py").read_text(encoding="utf-8").splitlines())
    inv = tmp_path / "统一体系统v2-功能函数与问题清单.md"
    inv.write_text(
        f"### `v2/resources/operators.py`（{ops} 行，2 类 / 60 函数）\n"
        f"### `v2/tools/lock.py`（{lock_lines} 行，0 类 / 31 函数）\n"
        "v2/tools/claims_audit.py v2/tools/progress_archive.py v2/tools/report_consistency.py v2/tools/doc_drift_audit.py\n",
        encoding="utf-8",
    )
    rep = tmp_path / "统一体系统v2-完备性验证报告.md"
    rep.write_text("# 报告\n> **历史快照声明** ... `stable-candidate-r51` ...\n", encoding="utf-8")
    issues = dda.check_main_dir(tmp_path, ROOT, candidate_tag="stable-candidate-r51")
    assert issues == [], issues
    inv.write_text(inv.read_text(encoding="utf-8").replace(f"{ops} 行", f"{ops - 1} 行"), encoding="utf-8")
    issues2 = dda.check_main_dir(tmp_path, ROOT, candidate_tag="stable-candidate-r51")
    assert any("operators" in x for x in issues2), issues2