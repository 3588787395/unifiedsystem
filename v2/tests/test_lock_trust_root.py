"""NC-03 CON-L9 最小自锁信任根测试：≤200 行、哈希篡改/缺失、审批复合度/自批/缺字段。"""
from __future__ import annotations

from pathlib import Path

from v2.tools import lock_trust_root as tr

ROOT = Path(__file__).resolve().parents[2]


def test_trust_root_line_budget():
    lines = len((ROOT / "v2/tools/lock_trust_root.py").read_text(encoding="utf-8").splitlines())
    assert lines <= 200, lines


def test_manifest_tamper_and_missing_detected(tmp_path):
    (tmp_path / "engine").mkdir()
    f = tmp_path / "engine/a.py"
    f.write_text("x=1\n", encoding="utf-8")
    manifest = {"engine": {"engine/a.py": tr.sha256_file(f)}}
    assert tr.verify_manifest(manifest, tmp_path) == []
    f.write_text("x=2\n", encoding="utf-8")
    assert tr.verify_manifest(manifest, tmp_path) == ["mismatch:engine/a.py"]
    f.unlink()
    assert tr.verify_manifest(manifest, tmp_path) == ["missing:engine/a.py"]


def test_decision_requires_two_distinct_non_author_approvers():
    base = {k: "v" for k in tr.REQUIRED_FIELDS}
    base.update({"status": "approved", "author": "alice", "approvers": ["bob", "carol"]})
    assert tr.decision_problems(base) == []
    dup = {**base, "approvers": ["bob", "bob"]}
    assert "approvers_not_distinct" in tr.decision_problems(dup)
    self_approve = {**base, "approvers": ["alice", "carol"]}
    assert "author_self_approval" in tr.decision_problems(self_approve)
    pending = {**base, "status": "pending"}
    assert "status_not_approved" in tr.decision_problems(pending)
    missing = {k: v for k, v in base.items() if k != "rollback"}
    assert any(x.startswith("missing_fields") for x in tr.decision_problems(missing))


def test_trust_check_readonly_reports_pending_without_writing():
    before = (ROOT / "v2/locks/seal.lock.json").read_bytes()
    result = tr.trust_check(ROOT / "v2")
    assert "ok" in result and isinstance(result["mismatches"], list) and isinstance(result["pending"], list)
    assert (ROOT / "v2/locks/seal.lock.json").read_bytes() == before
