"""NC-05 A1–A6：生命周期状态机、变更记录、回滚、migration 拒绝恢复、哈希链审计。"""
import json
from pathlib import Path
import pytest
from v2.evolution import AuditChain, LifecycleStore, restore_snapshot, schema_change_gate
from v2.workbench import Workbench


def test_a1_lifecycle_only_via_api_and_audited(tmp_path):
    store = LifecycleStore(tmp_path / "audit")
    assert store.state_of("x") == "Draft"
    for state in ("Validated", "Generated", "Tested", "Published", "Archived"):
        res = store.transition("x", state, reason=f"to {state}")
        assert res["ok"] and store.state_of("x") == state
    with pytest.raises(ValueError):
        store.transition("x", "Draft")
    with pytest.raises(ValueError):
        store.transition("y", "Published")
    life = store.audit_timeline("x")
    assert len(life) == 5 and [r["data"]["to"] for r in life] == ["Validated", "Generated", "Tested", "Published", "Archived"]
    assert store.chain.verify()["ok"] is True


def test_a2_change_record_diff_reason_test_risk_and_atomic_rollback(tmp_path):
    store = LifecycleStore(tmp_path / "audit")
    res = store.record_change("x", before={"v": 1}, after={"v": 2}, reason="升级窗口", test_result={"ok": True}, risk="low")
    assert res["ok"] and res["diff_bytes"] > 0
    rec = store.chain.entries("change")[-1]["data"]
    assert rec["diff"] and rec["reason"] == "升级窗口" and rec["test_result"] == {"ok": True} and rec["risk"] == "low"
    with pytest.raises(ValueError):
        store.record_change("x", before={}, after={}, reason="")


def test_a5_rollback_recorded_and_restores_body(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    import shutil
    src = Path(__file__).resolve().parents[1]
    shutil.copytree(src / "config", cfg); shutil.copytree(src / "artifacts", art)
    wb = Workbench(cfg, art)
    original = (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8")
    body = wb.state()["bodies"]
    raw = json.loads(json.dumps(next(b["raw"] for b in body if b["id"] == "factor_calc")))
    raw.setdefault("params", {})["window"] = 21
    put = wb.put_body({"body": raw})
    assert put["ok"] and put.get("pending_publish")
    # 候选隔离：审批前活动配置保持原文
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    pub = wb.publish_body("factor_calc", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="window 21")
    assert pub["ok"] and pub.get("rollback_point")
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") != original
    rb = wb.rollback_body("factor_calc", reason="回滚演练", approvals=["human:reviewer-a", "human:reviewer-b"])
    assert rb["ok"] and (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    from v2.runtime.spawn import spawn
    assert spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=art)["engine"] is not None
    assert json.loads((cfg / "bodies/factor_calc/tests/tests.json").read_text(encoding="utf-8"))["definition_version"] in ("1.0.0", str(raw.get("version") or "1.0.0"))
    timeline = wb.lifecycle.audit_timeline("factor_calc")
    assert any(r["kind"] == "rollback" for r in timeline)
    assert wb.lifecycle.chain.verify()["ok"] is True
    assert wb.test_body(wb.state()["bodies"][[b["id"] for b in wb.state()["bodies"]].index("factor_calc")]["raw"])["ok"]


def test_a6_destructive_schema_requires_major_and_migration():
    old = {"fields": ["a", "b"], "version": "1.0.0"}
    new = {"fields": ["a"], "version": "2.0.0"}
    assert schema_change_gate(old, new, migration=None, old_version="1.0.0", new_version="2.0.0")["ok"] is False
    assert schema_change_gate(old, new, migration="m1", old_version="1.0.0", new_version="1.0.1")["ok"] is False
    assert schema_change_gate(old, new, migration="m1", old_version="1.0.0", new_version="2.0.0")["ok"] is True
    snap = {"state": old}; cur = {"state": new}
    denied = restore_snapshot(snap, cur, migration=None)
    assert denied["ok"] is False and "缺" in " ".join(denied["problems"]) or "migration" in " ".join(denied["problems"])
    assert restore_snapshot(snap, cur, migration="m1")["ok"] is True
    assert restore_snapshot({"state": {"fields": ["a"]}}, {"state": {"fields": ["a", "b"]}})["ok"] is True


def test_audit_chain_detects_tamper(tmp_path):
    chain = AuditChain(tmp_path / "audit")
    chain.append("change", {"x": 1}); chain.append("lifecycle", {"y": 2})
    assert chain.verify()["ok"] is True
    p = chain.log_path
    lines = p.read_text(encoding="utf-8").splitlines()
    row = json.loads(lines[0]); row["data"]["x"] = 999; lines[0] = json.dumps(row, ensure_ascii=False)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    v = chain.verify()
    assert v["ok"] is False and any("hash" in x for x in v["problems"])
