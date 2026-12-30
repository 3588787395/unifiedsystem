"""P0：arch_gate 薄门禁真拒绝：缺文档/原文不符/核心越界/生成物篡改/待删业务路径。"""
from __future__ import annotations

import hashlib
import subprocess
import json
from pathlib import Path

import yaml

from v2.tools import arch_gate


def _root(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "v2" / "tests" / "unified").mkdir(parents=True)
    (tmp_path / "v2" / "seal").mkdir(parents=True)
    return tmp_path


def test_requirements_gate_rejects_missing_docs_and_fake_quote(tmp_path):
    root = _root(tmp_path)
    (root / "docs" / "a.txt").write_text("规则 A  第一条\n规则 B  第二条\n", encoding="utf-8")
    (root / "docs" / "b.txt").write_text("未登记文档\n", encoding="utf-8")
    (root / "v2" / "seal" / "rule_codes.json").write_text(json.dumps({"schema": "x", "layers": ["LOAD"], "codes": []}), encoding="utf-8")
    tfile = root / "v2" / "tests" / "unified" / "t.py"
    tfile.write_text("def test_x():\n    assert len('x') == 1\n", encoding="utf-8")
    req = {"schema": "unified-architecture-requirements/1", "requirements": [{
        "requirement_id": "R1", "doc": "docs/a.txt", "line_start": 1, "line_end": 1,
        "quote": "规则 A 第一条", "architecture_capability": "cap",
        "behavior_scenarios": ["ok"], "negative_scenarios": ["bad"],
        "expected_observable": "ok observable",
        "test_ids": ["v2/tests/unified/t.py::test_x"], "status": "implemented"}]}
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report = arch_gate.run_requirements(root)
    assert report["uncovered_clauses"] == ["b.txt"]
    assert any("未全覆盖" in f for f in report["failures"])
    digest1 = next(c["sha256"] for c in report["checks"] if c.get("name") == "requirements_digest")
    # quote 非原文 → 拒绝
    req["requirements"][0]["quote"] = "不存在的话"
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report2 = arch_gate.run_requirements(root)
    assert any("quote 非原文" in f for f in report2["failures"])
    # N7：修改需求行 quote/证据必须改变行摘要与整体 evidence_hash
    digest2 = next(c["sha256"] for c in report2["checks"] if c.get("name") == "requirements_digest")
    assert digest2 != digest1 and report2["evidence_hash"] != report["evidence_hash"]
    # 缺测试函数 → 拒绝
    req["requirements"][0]["quote"] = "规则 A 第一条"
    req["requirements"][0]["test_ids"] = ["v2/tests/unified/t.py::test_missing"]
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report3 = arch_gate.run_requirements(root)
    assert any("测试函数不存在" in f for f in report3["failures"])
    # 孤儿测试（存在但未被任何需求挂接）→ 拒绝
    req["requirements"][0]["test_ids"] = ["v2/tests/unified/t.py::test_x"]
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    (root / "v2" / "tests" / "unified" / "test_orphan.py").write_text("def test_orphan():\n    assert True\n", encoding="utf-8")
    report4 = arch_gate.run_requirements(root)
    assert any("孤儿测试" in f and "test_orphan" in f for f in report4["failures"])
    # skip/xfail 与无断言测试 → 拒绝（拒绝假满足）
    (root / "v2" / "tests" / "unified" / "test_orphan.py").unlink()
    bad = root / "v2" / "tests" / "unified" / "test_bad.py"
    bad.write_text("import pytest\n\n@pytest.mark.skip\ndef test_skip():\n    assert True\n\ndef test_noassert():\n    pass\n", encoding="utf-8")
    report5 = arch_gate.run_requirements(root)
    assert any("禁止 skip/xfail" in f for f in report5["failures"])
    assert any("测试无断言" in f for f in report5["failures"])
    # 空场景 / 未实现缺 gap_note / 测试不在 unified → 拒绝
    bad.unlink()
    req["requirements"][0]["behavior_scenarios"] = [""]
    req["requirements"][0]["test_ids"] = ["v2/tests/unified/t.py::test_x"]
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report6 = arch_gate.run_requirements(root)
    assert any("缺有效行为场景" in f for f in report6["failures"])
    req["requirements"][0]["behavior_scenarios"] = ["ok"]
    req["requirements"][0]["status"] = "not-implemented"
    (root / "v2" / "tests" / "unified" / "requirements.yaml").write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report7 = arch_gate.run_requirements(root)
    assert any("gap_note" in f for f in report7["failures"])


def test_core_boundary_artifact_hash_and_delete_check_really_reject(tmp_path):
    root = _root(tmp_path)
    (root / "v2" / "core").mkdir()
    (root / "v2" / "engine").mkdir()
    (root / "v2" / "meta").mkdir()
    (root / "v2" / "resources").mkdir()
    (root / "v2" / "artifacts").mkdir()
    (root / "v2" / "core" / "program_schema.py").write_text("# ok\n", encoding="utf-8")
    (root / "v2" / "engine" / "engine.py").write_text("def f():\n    apply_transition()\n", encoding="utf-8")
    (root / "v2" / "meta" / "meta_body.py").write_text("from ..seal import x\n", encoding="utf-8")
    (root / "v2" / "resources" / "codegen_templates.py").write_text("def render_code():\n    pass\n", encoding="utf-8")
    (root / "v2" / "artifacts" / "bad.generated.py").write_text("print(1)\n", encoding="utf-8")
    boundary = arch_gate.run_core_boundary(root)
    assert any("engine.py 仍含禁止职责" in f for f in boundary["failures"])
    assert any("meta_body.py 越界依赖" in f for f in boundary["failures"])
    art = arch_gate.run_artifact_hash(root)
    assert any("生成物缺哈希头" in f for f in art["failures"])
    # 正确哈希头通过（但业务生成器仍存在 → 仍失败）
    body = "print(2)\n"
    good = body + "# hash: sha256:" + hashlib.sha256(body.encode()).hexdigest()
    (root / "v2" / "artifacts" / "bad.generated.py").write_text(good, encoding="utf-8")
    art2 = arch_gate.run_artifact_hash(root)
    assert not any("哈希不符" in f for f in art2["failures"])
    run_delete = arch_gate.run_delete_check(root)
    assert any("codegen_templates.py" in f for f in run_delete["failures"])
    assert any("旧业务 .generated.py" in f for f in run_delete["failures"])
    (root / "v2" / "resources" / "__pycache__").mkdir(parents=True, exist_ok=True)
    (root / "v2" / "resources" / "__pycache__" / "dead_module.cpython-312.pyc").write_bytes(b"x")
    run_delete2 = arch_gate.run_delete_check(root)
    assert any("旧字节码残留" in f and "dead_module" in f for f in run_delete2["failures"])


def test_zero_core_diff_rejects_committed_and_worktree_core_changes(tmp_path):
    root = tmp_path / "repo"
    (root / "v2" / "core").mkdir(parents=True)
    (root / "v2" / "engine").mkdir(parents=True)
    (root / "v2" / "core" / "a.py").write_text("x = 1\n", encoding="utf-8")
    for args in (["init", "-q"], ["config", "user.email", "t@example.com"], ["config", "user.name", "t"],
                 ["add", "v2/core/a.py"], ["commit", "-q", "-m", "base"]):
        subprocess.run(["git", "-C", str(root), *args], check=True)
    base = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    assert arch_gate.run_zero_core_diff(root, base_ref=base)["failures"] == []
    (root / "v2" / "core" / "a.py").write_text("x = 2\n", encoding="utf-8")
    r1 = arch_gate.run_zero_core_diff(root, base_ref=base)
    assert any("未提交" in f for f in r1["failures"])
    subprocess.run(["git", "-C", str(root), "add", "v2/core/a.py"], check=True)
    subprocess.run(["git", "-C", str(root), "commit", "-q", "-m", "core change"], check=True)
    r2 = arch_gate.run_zero_core_diff(root, base_ref=base)
    assert any("已提交核心改动" in f for f in r2["failures"])


def test_real_artifact_hash_checks_plan_and_tamper():
    report = arch_gate.run_artifact_hash(arch_gate.ROOT)
    assert report["failures"] == []
    real = next(c for c in report["checks"] if c.get("name") == "real_plan_artifact")
    assert real["regenerated_equal"] is True and real["reload_verify_ok"] is True
    assert real["tamper_disk_rejected"] is True and real["tamper_errors"]


def test_test_evidence_uses_real_pytest_and_rejects_static_only(tmp_path):
    # 用隔离的最小真实仓库验证 test-evidence 真实执行 pytest，避免嵌套跑全量套件造成浏览器/端口抖动
    root = _root(tmp_path)
    (root / "docs" / "a.txt").write_text("规则 A  第一条\n规则 B  第二条\n", encoding="utf-8")
    (root / "v2" / "seal" / "rule_codes.json").write_text(
        json.dumps({"schema": "x", "layers": ["LOAD"], "codes": []}), encoding="utf-8")
    tfile = root / "v2" / "tests" / "unified" / "test_x.py"
    tfile.write_text("def test_x():\n    assert len('x') == 1\n    assert sorted([2, 1]) == [1, 2]\n", encoding="utf-8")
    req = {"schema": "unified-architecture-requirements/1", "requirements": [{
        "requirement_id": "R1", "doc": "docs/a.txt", "line_start": 1, "line_end": 2,
        "quote": "规则 A 第一条 ... 规则 B 第二条", "architecture_capability": "cap",
        "behavior_scenarios": ["ok"], "negative_scenarios": ["bad"],
        "expected_observable": "ok observable",
        "test_ids": ["v2/tests/unified/test_x.py::test_x"], "status": "implemented",
        "assertion_evidence": [
            {"test_id": "v2/tests/unified/test_x.py::test_x", "assertion": "len('x') == 1"},
            {"test_id": "v2/tests/unified/test_x.py::test_x", "assertion": "sorted([2, 1]) == [1, 2]"},
        ]}]}
    req_path = root / "v2" / "tests" / "unified" / "requirements.yaml"
    req_path.write_text(yaml.safe_dump(req, allow_unicode=True), encoding="utf-8")
    report = arch_gate.run_test_evidence(root, run=True)
    assert report["failures"] == [], report["failures"]
    assert report["checks"][0]["returncode"] == 0
    assert report["checks"][0]["pytest_files"] == ["v2/tests/unified/test_x.py"]
    binding = next(c for c in report["checks"] if c.get("name") == "behavior_binding")
    assert binding["missing_or_failed"] == [] and binding["observed_behavior_digest"]
    assert binding["requirements_digest"] and binding["requirements_behavior_binding_digest"]
    # 静态 --no-run 只登记待执行，不伪造 pytest 运行结果
    static = arch_gate.run_test_evidence(root, run=False)
    assert static["failures"] == [] and static["checks"][0]["run"] is False
    assert static["checks"][-1]["behavior_binding"].startswith("static-no-run")
    # 无可运行行为测试时必须拒绝，不能以静态清单冒充执行证据
    req_path.unlink()
    empty = arch_gate.run_test_evidence(root, run=True)
    assert any("无可运行" in f or "requirements.yaml" in f for f in empty["failures"]) or empty["failures"]

def test_behavior_gate_requires_real_test_files_and_supports_no_run(tmp_path):
    root = _root(tmp_path)
    report = arch_gate.run_behavior(root, run=False)
    assert report["stage"] == "behavior"
    assert any("缺少测试文件" in f for f in report["failures"])
    # 放齐测试文件后 --no-run 通过（真实执行由 arch_gate behavior 命令完成）
    for paths in arch_gate.BEHAVIOR_CATEGORIES.values():
        for rel in paths:
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("def test_placeholder(): pass\n", encoding="utf-8")
    ok = arch_gate.run_behavior(root, run=False)
    assert ok["failures"] == []
    assert ok["checks"][-1]["run"] is False
