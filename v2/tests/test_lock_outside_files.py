"""治理工具补丁验收：七组外文件哈希 + changed_files 规范化 + 多审批单重封。

背景：lock.py 的 verify() 原先只用 scan()（七组 23 文件）取磁盘哈希，
审批单 changed_files 里的七组外文件（cli.py / body.yaml / tests / evidence）即使完好、
哈希完全吻合，也被判成「已被批准过的文件不在磁盘上（被删除）」。C 单还有
「带中文说明的路径 / glob」两种写法永远取不到文件。本文件逐条钉住修复。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from v2.tools import lock

V2 = Path(__file__).resolve().parents[1]


@pytest.fixture()
def sandbox(tmp_path, monkeypatch, lock_tree):
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING-APPROVALS.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    baseline = lock.scan()
    lock.LOCK.write_text(json.dumps(baseline, indent=2), encoding="utf-8")
    monkeypatch.setattr(lock, "baseline_lock", lambda: (json.loads(json.dumps(baseline)), "sandbox 基线"))
    return tmp_path


def _write(decision_id: str, changed_files: list[str], sha_after: dict, **extra) -> dict:
    decision = {f: None for f in lock.REQUIRED_DECISION_FIELDS}
    decision.update(
        {
            "id": decision_id,
            "title": "测试单",
            "author": "lead",
            "status": "approved",
            "changed_files": changed_files,
            "sha256_before": {},
            "sha256_after": sha_after,
            "evidence": "test",
            "document_basis": "test",
            "rollback": "test",
            "approvers": ["alice", "bob"],
        }
    )
    decision.update(extra)
    (lock.DECISIONS / f"DECISION-{decision_id}.json").write_text(json.dumps(decision, ensure_ascii=False), encoding="utf-8")
    return decision


def _sha(rel: str) -> str:
    return hashlib.sha256((V2 / rel).read_bytes()).hexdigest()


def test_decision_files_strips_comment_and_normalises_prefix():
    d = {"changed_files": ["v2/cli.py (说明)", "v2\\runtime\\spawn.py", "v2/core/hash.py"]}
    assert lock.decision_files(d) == {"cli.py", "runtime/spawn.py", "core/hash.py"}


def test_decision_files_expands_glob_and_keeps_unmatched():
    d = {"changed_files": ["v2/config/bodies/*/body.yaml (14 份)", "v2/no/such/*.xyz"]}
    files = lock.decision_files(d)
    assert "config/bodies/factor_calc/body.yaml" in files
    assert "config/bodies/dashboard_view/body.yaml" in files
    assert len([f for f in files if f.startswith("config/bodies/")]) == 17
    assert "no/such/*.xyz" in files


def test_verify_accepts_approved_out_of_group_file(sandbox):
    """七组外文件（cli.py）完好且哈希吻合：不得再判「被删除」。"""
    _write("OUT", ["v2/cli.py"], {"v2/cli.py": _sha("cli.py")})
    code, problems = lock.verify()
    assert (code, problems) == (0, [])


def test_verify_rejects_out_of_group_hash_mismatch(sandbox):
    _write("OUT", ["v2/cli.py"], {"v2/cli.py": "0" * 64})
    code, problems = lock.verify()
    assert code == 1
    assert any("cli.py" in p and "未被任何一张已批准的审批单批准" in p for p in problems), problems


def test_verify_rejects_out_of_group_missing_file_undeclared(sandbox):
    _write("OUT", ["v2/cli.py", "v2/ghost_missing.py"], {"v2/cli.py": _sha("cli.py"), "v2/ghost_missing.py": "a" * 64})
    code, problems = lock.verify()
    assert code == 1
    assert any("ghost_missing.py" in p and "不在磁盘上" in p for p in problems), problems


def test_verify_glob_expansion_requires_hash_per_matched_file(sandbox):
    """glob 展开后逐个文件验哈希；未声明哈希的文件必须如实报「未声明有效目标哈希」。"""
    files = lock.decision_files({"changed_files": ["v2/config/bodies/*/body.yaml (14 份)"]})
    declared = {f"v2/{f}": _sha(f) for f in files}
    declared.pop("v2/config/bodies/factor_calc/body.yaml")
    _write("GLOB", ["v2/config/bodies/*/body.yaml (14 份)"], declared)
    code, problems = lock.verify()
    assert code == 1
    assert any("factor_calc/body.yaml" in p and "未被任何一张已批准的审批单批准" in p for p in problems), problems
    # 补齐后再验：全绿
    declared["v2/config/bodies/factor_calc/body.yaml"] = _sha("config/bodies/factor_calc/body.yaml")
    _write("GLOB", ["v2/config/bodies/*/body.yaml (14 份)"], declared)
    assert lock.verify() == (0, [])


def test_seal_accepts_multiple_decisions_union(sandbox, monkeypatch):
    """8 个 MISMATCH 分属 B/C 两张单：seal 多 --decision 按并集覆盖重封。"""
    real = lock.scan()
    tampered = json.loads(json.dumps(real))
    tampered["engine"]["engine/timer.py"] = "1" * 64
    tampered["terminal"]["terminal/server.py"] = "2" * 64
    monkeypatch.setattr(lock, "scan", lambda: tampered)
    _write("B", ["v2/engine/timer.py"], {"v2/engine/timer.py": "1" * 64})
    _write("C", ["v2/terminal/server.py"], {"v2/terminal/server.py": "2" * 64})
    assert lock.seal(None, ["B", "C"]) == 0
    sealed = json.loads(lock.LOCK.read_text(encoding="utf-8"))
    assert sealed["engine"]["engine/timer.py"] == "1" * 64
    assert sealed["terminal"]["terminal/server.py"] == "2" * 64


def test_seal_multi_decision_still_rejects_uncovered_file(sandbox, monkeypatch):
    tampered = json.loads(json.dumps(lock.scan()))
    tampered["engine"]["engine/timer.py"] = "1" * 64
    tampered["meta"]["meta/canvas.py"] = "3" * 64
    monkeypatch.setattr(lock, "scan", lambda: tampered)
    _write("B", ["v2/engine/timer.py"], {"v2/engine/timer.py": "1" * 64})
    assert lock.seal(None, ["B"]) == 1

def test_status_report_degrades_single_unreadable_file(tmp_path, monkeypatch, lock_tree):
    """VERDICT-99 P2-1：单文件不可读时仍输出完整可解析报告，不被拖垮成空输出。"""
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    lock.LOCK.write_text(json.dumps(lock.scan(), indent=2), encoding="utf-8")
    orig = lock._read_bytes

    def boom(path):
        if path.name == "hash.py":
            raise OSError("simulated stale handle")
        return orig(path)

    monkeypatch.setattr(lock, "_read_bytes", boom)
    code, problems = lock.verify()
    assert code == 1 and any("不可读文件" in p and "core/hash.py" in p for p in problems), problems
    rep = lock.status_report()
    json.dumps(rep)
    assert rep["exit_code"] == 1 and rep["status"] == "LOCK_MISMATCH"
    assert rep["reason_class"] == "unreadable_files" and "不可读" in rep["reason_zh"]
    assert any("core/hash.py" in f for f in rep["diff_files"])
    assert rep["unreadable_files"] and rep["unreadable_files"][0]["file"] == "core/hash.py"
    assert rep["problems"], "不可读时不得输出空 JSON/空问题清单"

