"""R50 独立审核必须修复项回归：P0-1/P0-2/P1-4/P1-5/P1-6/P1-7/P2-8。"""
from __future__ import annotations

import ast
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "v2"
PY = sys.executable


def test_p0_1_meta_and_codegen_no_business_or_event_literals():
    meta_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((V2 / "meta").glob("*.py")))
    assert set(re.findall(r"\b[A-Z][A-Za-z0-9_]*Event\b", meta_src)) <= {"ControlEvent"}, "元统一体仅允许协议级 ControlEvent，不得含业务事件名"
    tpl = (V2 / "resources" / "codegen_templates.py").read_text(encoding="utf-8")
    names = ["rolling_indicator", "tick_source", "factor_sink", "delta_source", "recorder", "signal_source", "delay_feedback", "materializer", "dashboard_view", "signal_pool", "exec_order", "factor_perf"]
    assert [n for n in names if n in tpl] == []
    for literal in ("SH000001", "factor.ma20", "src.signal", "exec.order", "factor_calc", "ma20"):
        assert literal not in tpl
    cat = json.loads((V2 / "resources" / "behavior_catalog.json").read_text(encoding="utf-8"))
    assert set(names) <= set(cat["handlers"]) and len(set(cat["handlers"].values())) == len(cat["handlers"]) and len(cat["handlers"]) >= 14
    assert {"workbench_designer", "workbench_registry"} <= set(cat["handlers"])
    assert cat["defaults"]["tick_source"]["symbol"] == "SH000001"


def test_p1_4_operators_budget_and_artifact_counting():
    src = (V2 / "resources" / "operators.py").read_text(encoding="utf-8")
    assert len(src.splitlines()) <= 1277
    from v2.resources import operators

    # R100-09/ARCH-03：三服务体的同名旧兼容条目（workbench.designer/registry、test.runner）
    # 已从手写 factory/RESOURCE_SCHEMAS 删除；剩余 14 项为历史业务算子基线元数据，运行期业务体全部走生成产物。
    assert len(operators.RESOURCE_SCHEMAS) == 14
    for removed in ("sdk.workbench.designer", "sdk.workbench.registry", "sdk.test.runner"):
        assert removed not in operators.RESOURCE_SCHEMAS, removed
    assert list(operators.AUX_SCHEMAS) == ["sdk.dashboard.ledger"]
    arts = sorted(p.name for p in (V2 / "artifacts").glob("*.generated.py"))
    assert len(arts) == 17
    assert {"meta.self.generated.py", "term.display.generated.py", "test.runner.generated.py"}.issubset(arts)
    # 12 业务 + 2 工作台统一体 + 1 test.runner 探针 + 2 常驻内核 = 17
    business = [n for n in arts if n not in ("meta.self.generated.py", "term.display.generated.py", "test.runner.generated.py")]
    assert len(business) == 14


def test_p1_5_lock_status_json_report_and_reason_classes(monkeypatch, tmp_path):
    sys.path.insert(0, str(V2 / "tools"))
    import lock

    # 磁盘已改而锁未重封（须有可信基线对照）
    monkeypatch.setattr(lock, "baseline_lock", lambda: ({}, "test 基线"))
    monkeypatch.setattr(lock, "verify", lambda: (1, ["core/core/protocol.py"]))
    monkeypatch.setattr(lock, "diff_against_lock", lambda *a, **k: {"core": ["core/protocol.py"]})
    rep = lock.status_report()
    assert rep["exit_code"] == 1 and rep["reason_class"] == "disk_changed_lock_not_resealed"
    assert rep["reason_zh"] == "磁盘已改而锁未重封" and "v2/core/protocol.py" in rep["diff_files"]
    assert rep["reason_detail"]["baseline_status"] == "present"
    # 无基线时 fail-closed 优先归 baseline_missing，同时并列磁盘差量（不得误称锁通过）
    monkeypatch.setattr(lock, "baseline_lock", lambda: (None, "缺少可信基线，无法校验锁差量（fail-closed）"))
    rep_missing = lock.status_report()
    assert rep_missing["exit_code"] == 1 and rep_missing["status"] == "LOCK_MISMATCH"
    assert rep_missing["reason_class"] == "baseline_missing"
    assert "无法比对" in rep_missing["reason_zh"] and "磁盘已改而锁未重封" in rep_missing["reason_zh"]
    assert rep_missing["reason_detail"]["disk_change_reason_class"] == "disk_changed_lock_not_resealed"
    assert "v2/core/protocol.py" in rep_missing["diff_files"]
    assert rep_missing["approval_coverage"][0]["file"] == "core/protocol.py"
    monkeypatch.setattr(lock, "baseline_lock", lambda: ({}, "test 基线"))
    # 锁已重封但改动无审批单
    monkeypatch.setattr(lock, "verify", lambda: (1, ["tracked/config/bodies/x/body.yaml: 锁的变化未经批准"]))
    monkeypatch.setattr(lock, "diff_against_lock", lambda *a, **k: {})
    monkeypatch.setattr(lock, "_baseline_delta_rows", lambda: [{"group": "tracked", "file": "config/bodies/x/body.yaml", "status": "modified", "before_sha256": "a", "after_sha256": "b"}])
    rep2 = lock.status_report()
    assert rep2["reason_class"] == "lock_resealed_without_approval" and "锁已重封但改动无审批单" == rep2["reason_zh"]
    assert "v2/config/bodies/x/body.yaml" in rep2["diff_files"]
    # 缺少基线 fail-closed
    monkeypatch.setattr(lock, "verify", lambda: (1, ["锁差量检查无法进行：缺少可信基线"]))
    rep3 = lock.status_report()
    assert rep3["reason_class"] == "baseline_missing"
    # 待审批流程态与一致态
    monkeypatch.setattr(lock, "verify", lambda: (2, ["待审批: X"]))
    assert lock.status_report()["reason_class"] == "pending_approval"
    monkeypatch.setattr(lock, "verify", lambda: (0, []))
    ok = lock.status_report()
    assert ok["exit_code"] == 0 and ok["reason_class"] == "ok" and ok["diff_files"] == []
    # CLI --json 输出可解析且字段齐全
    proc = subprocess.run([PY, str(V2 / "tools" / "lock.py"), "status", "--json"], capture_output=True, text=True)
    data = json.loads(proc.stdout)
    assert {"exit_code", "diff_files", "reason_class", "reason_zh", "recommended_action", "status"}.issubset(data)
    assert proc.returncode == data["exit_code"]


def test_p1_5_lock_cli_no_baseline_reports_baseline_missing_not_disk_ok():
    """R61 P2-NOTE-2：无 V2_BASELINE_LOCK 时 CLI 仍 fail-closed exit=1，reason_class=baseline_missing；
    若磁盘同时存在差量，并列保留 disk_change_reason_class=disk_changed_lock_not_resealed，不得误称锁通过。"""
    import os
    env = dict(os.environ)
    env.pop("V2_BASELINE_LOCK", None)
    proc = subprocess.run([PY, str(V2 / "tools" / "lock.py"), "status", "--json"],
                          capture_output=True, text=True, env=env)
    data = json.loads(proc.stdout)
    assert proc.returncode == 1 and data["exit_code"] == 1 and data["status"] == "LOCK_MISMATCH"
    assert data["reason_class"] == "baseline_missing" and "无法比对" in data["reason_zh"]
    detail = data["reason_detail"]
    assert detail["baseline_status"] == "missing"
    if data["diff_files"]:
        assert detail["disk_change_reason_class"] == "disk_changed_lock_not_resealed"
        assert "磁盘已改而锁未重封" in data["reason_zh"]
        assert detail["disk_diff_files"] == data["diff_files"]


def test_p1_6_progress_archive_four_files(tmp_path):
    out_root = tmp_path / "archives"
    proc = subprocess.run([PY, str(V2 / "tools" / "progress_archive.py"), "--round", "r-test", "--worktree", "--out-root", str(out_root)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    d = out_root / "r-test"
    names = sorted(p.name for p in d.iterdir())
    assert names == ["ARCHIVE.sha256", "RESTORE.md", "SEAL-MANIFEST.json", "unifiedsystem-r-test-progress.tar.gz"]
    chk = subprocess.run(["sha256sum", "-c", "ARCHIVE.sha256"], cwd=str(d), capture_output=True, text=True)
    assert chk.returncode == 0, chk.stdout + chk.stderr
    man = json.loads((d / "SEAL-MANIFEST.json").read_text(encoding="utf-8"))
    assert man["seal_lock_unchanged"] is True and man["mutated_approvals_or_seal"] is False
    assert man["files"] > 0


def test_p1_7_claims_audit_accepts_complete_map_and_rejects_screenshot_only(tmp_path):
    sys.path.insert(0, str(V2 / "tools"))
    import claims_audit

    img = V2 / "evidence" / "ui-e2e-r18" / "01-canvas.png"
    doc = V2 / "tools" / "claims_audit.py"
    rows = []
    for i in range(1, 405):
        rows.append({
            "id": i, "verdict": "PASS", "command": "python3 -m pytest -q v2/tests/test_r50_audit_fixes.py",
            "evidence": [{"path": "v2/tools/claims_audit.py", "sha256": hashlib.sha256(doc.read_bytes()).hexdigest()}],
        })
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"claims": rows}, ensure_ascii=False), encoding="utf-8")
    rep = claims_audit.audit_map(good)
    assert rep["ok"] and rep["claims_total"] == 404, rep["issues"]
    bad_rows = json.loads(json.dumps(rows))
    bad_rows[0]["evidence"] = [{"path": "v2/evidence/ui-e2e-r18/01-canvas.png", "sha256": hashlib.sha256(img.read_bytes()).hexdigest()}]
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"claims": bad_rows}, ensure_ascii=False), encoding="utf-8")
    rep_bad = claims_audit.audit_map(bad)
    assert not rep_bad["ok"] and any("仅以截图" in x for x in rep_bad["issues"])
    missing = tmp_path / "missing.json"
    missing.write_text(json.dumps({"claims": rows[:87]}, ensure_ascii=False), encoding="utf-8")
    assert not claims_audit.audit_map(missing)["ok"]
    # 真实台账必须 88 条全绿（仅允许人类/外部 OPEN 项）
    real = claims_audit.audit_map()
    assert real["ok"], real["issues"]
    assert real["claims_total"] == 404 and real["open"] == 4 and real["pass"] == 400 and real["fail"] == 0


def test_p2_8_report_consistency_accepts_current_and_rejects_missing_section(tmp_path):
    sys.path.insert(0, str(V2 / "tools"))
    import report_consistency

    current = report_consistency.check_packet()
    assert current["ok"], current["issues"]
    text = (V2 / "evidence" / "stable-review" / "STABLE-HUMAN-REVIEW-PACKET.md").read_text(encoding="utf-8")
    broken = tmp_path / "broken.md"
    broken.write_text(text.replace("## ④", "## 四", 1), encoding="utf-8")
    rep = report_consistency.check_packet(broken)
    assert not rep["ok"] and any("缺章节 ④" in x for x in rep["issues"])
    vague = tmp_path / "vague.md"
    vague.write_text(text + "\n全部通过\n", encoding="utf-8")
    rep2 = report_consistency.check_packet(vague)
    assert not rep2["ok"] and any("模糊" in x or "越权" in x for x in rep2["issues"])


def test_p0_2_manifest_hashes_match_disk_and_current_pointer():
    sys.path.insert(0, str(V2 / "tools"))
    import lock

    man = json.loads((V2 / "evidence" / "stable-review" / "MANIFEST.json").read_text(encoding="utf-8"))
    # 结构兼容：files/key_evidence 两个列表均登记 path/sha256
    entries = (man.get("files") or []) + (man.get("key_evidence") or [])
    assert entries
    for row in entries:
        rel = row.get("path") or row.get("file")
        p = ROOT / rel
        assert p.is_file(), f"MANIFEST 文件不存在: {rel}"
        assert hashlib.sha256(p.read_bytes()).hexdigest() == row["sha256"], f"MANIFEST 哈希过期: {rel}"
    ptr = json.loads((V2 / "evidence" / "stable-review" / "CANDIDATE-POINTER.json").read_text(encoding="utf-8"))
    for key, rel in (("seal_lock_sha256", "v2/locks/seal.lock.json"), ("manifest_sha256", "v2/evidence/stable-review/MANIFEST.json"), ("reproduce_expected_sha256", "v2/evidence/stable-review/reproduce-expected.json")):
        assert ptr[key] == hashlib.sha256((ROOT / rel).read_bytes()).hexdigest(), key
    known = (V2 / "evidence" / "stable-review" / "KNOWN-RESIDUALS.md").read_text(encoding="utf-8")
    for ln in known.splitlines():
        if "stable-candidate-r41" in ln:
            assert any(k in ln for k in ("历史", "旧", "此前")), ln
    exp = json.loads((V2 / "evidence" / "stable-review" / "reproduce-expected.json").read_text(encoding="utf-8"))
    assert exp["captured_from_commit"] == ptr["candidate_tag"]
    assert "尚未重录" not in " ".join(exp.get("notes") or [])
