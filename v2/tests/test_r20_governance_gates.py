"""R20：A4 风险分级审批路由 + S6 手写逃生口默认关闭 + 阶段3 手写移除对照。"""
from __future__ import annotations
import json, shutil, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]


def test_a4_risk_tiered_approval_routing():
    from v2.tools import lock
    assert lock.classify_risk(["v2/core/protocol.py"])["tier"] == "high"
    assert lock.required_approvers(["v2/engine/engine.py"]) == 2
    assert lock.classify_risk(["v2/seal/formation.py"])["required_approvers"] == 2
    assert lock.classify_risk([".github/workflows/v2-seal.yml"])["required_approvers"] == 2
    med = lock.classify_risk(["v2/meta/meta_body.py"])
    assert med["tier"] == "medium" and med["required_approvers"] == 1
    assert lock.classify_risk(["v2/terminal/server.py"])["required_approvers"] == 1
    low = lock.classify_risk(["v2/config/bodies/tick_source/body.yaml", "v2/resources/operators.py"])
    assert low["tier"] == "low" and low["required_approvers"] == 0

    def dec(files, approvers, author="alice"):
        return {"id": "T", "title": "t", "author": author, "status": "approved", "changed_files": files, "sha256_before": {}, "sha256_after": {}, "evidence": "e", "document_basis": "d", "rollback": "r", "approvers": approvers}
    # 高风险：1 人拒绝，2 人互异非作者通过
    assert lock._decision_problems(dec(["v2/core/protocol.py"], ["bob"]))
    assert lock._decision_problems(dec(["v2/core/protocol.py"], ["bob", "carol"])) == []
    # R49 P1-8：中风险显式审批同样要求 2 名互异非作者（与 independence_check 统一），0/1 人拒绝，作者自批拒绝
    assert lock._decision_problems(dec(["v2/meta/meta_body.py"], ["bob"]))
    assert lock._decision_problems(dec(["v2/meta/meta_body.py"], []))
    assert lock._decision_problems(dec(["v2/meta/meta_body.py"], ["alice", "bob"]))
    assert lock._decision_problems(dec(["v2/meta/meta_body.py"], ["bob", "carol"])) == []
    # 低风险：approvers=[] 自动登记；显式审批的低风险同样须 2 人互异非作者
    assert lock._decision_problems(dec(["v2/config/bodies/a/body.yaml"], ["bob"]))
    assert lock._decision_problems(dec(["v2/config/bodies/a/body.yaml"], ["bob", "carol"])) == []
    assert lock._decision_problems(dec(["v2/config/bodies/a/body.yaml", "v2/resources/x.py"], [])) == []


def test_s6_handwritten_escape_gate_default_off_and_audit_artifacts(tmp_path):
    from v2.seal import escape_gate as eg
    # 默认配置无 advanced=true：正常加载
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2/config")
    assert not any(b.get("advanced") for b in cfg["bodies"])
    # 普通体通过
    assert eg.enforce_bodies(tmp_path, [{"id": "normal"}]) == [{"id": "normal"}]
    # advanced:true 无审批 → 默认拒绝
    try:
        eg.enforce_bodies(tmp_path, [{"id": "hand.written", "advanced": True}])
        raise AssertionError("advanced:true 无审批应被拒绝")
    except ValueError as e:
        assert "手写逃生口默认关闭" in str(e)
    # 写入有效审批（2 名互异非作者）后放行；自批/1 人无效
    (tmp_path / "locks").mkdir(parents=True, exist_ok=True)
    ap = tmp_path / "locks" / "ESCAPE-APPROVALS.json"
    ap.write_text(json.dumps({"items": [{"kind": "body", "target": "hand.written", "status": "approved", "author": "alice", "approvers": ["bob", "carol"]}]}), encoding="utf-8")
    assert eg.enforce_bodies(tmp_path, [{"id": "hand.written", "advanced": True}])
    ap.write_text(json.dumps({"items": [{"kind": "body", "target": "hand.written", "status": "approved", "author": "alice", "approvers": ["alice", "bob"]}]}), encoding="utf-8")
    try:
        eg.enforce_bodies(tmp_path, [{"id": "hand.written", "advanced": True}]); raise AssertionError("自批应拒绝")
    except ValueError: pass
    # 产物审计：真实 14 个生成物全过；混入手写产物被拒
    art = tmp_path / "artifacts"; art.mkdir()
    for p in (ROOT / "v2/artifacts").glob("*.generated.py"):
        shutil.copy2(p, art / p.name)
    res = eg.audit_artifacts(art, tmp_path)
    assert res["ok"] is True and res["checked"] == 15 and res["handwritten_rejected"] == []
    (art / "handmade.generated.py").write_text("# HANDWRITTEN\ndef build(params=None):\n    pass\n", encoding="utf-8")
    bad = eg.audit_artifacts(art, tmp_path)
    assert bad["ok"] is False and "handmade.generated.py" in bad["handwritten_rejected"]
    p = ROOT / "v2/evidence/s6/escape-gate.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"schema": "s6.escape.gate.v1", "default": "off", "advanced_requires": "advanced:true + 2 distinct non-author approvers", "default_config_advanced_bodies": 0, "generated_artifacts_checked": res["checked"], "valid_generated_ok": res["ok"], "handwritten_without_approval_rejected": bad["handwritten_rejected"], "all_ok": res["ok"] and not bad["ok"]}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_stage3_legacy_factory_blocked_zero_calls():
    d = json.loads((ROOT / "v2/evidence/stage3/live-deploy/live-deploy-evidence.json").read_text(encoding="utf-8"))
    s = d["summary"]
    assert s["legacy_factory_blocked"] is True and s["legacy_factory_calls"] == 0
    assert s["templates_total"] == 100 and s["templates_live_effect_observed"] == 100 and s["all_done"] is True
