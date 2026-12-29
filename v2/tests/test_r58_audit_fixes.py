"""R85：TXT-77 审查四操作（批准/拒绝/要求修改/指派）入审计并驱动发布门禁；
TXT-106 AI 提案携带理由/影响范围/风险标记、详情可查看、拒绝写审计且零配置改动。"""
from __future__ import annotations
import json
import shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _wb(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art, audit_dir=tmp_path / "audit")


def _prepare_candidate(wb):
    t = wb.templates()["rolling_indicator"]
    payload = {"body": json.loads(json.dumps(t["body"])), "streams": [json.loads(json.dumps(t["stream"]))], "reason": "r58"}
    out = wb.put_body(payload)
    assert out["ok"] and out.get("pending_publish"), out
    return payload["body"]["id"]


def test_review_actions_audit_and_publish_gate(tmp_path):
    wb = _wb(tmp_path)
    bid = _prepare_candidate(wb)
    st0 = wb.review_state(bid)
    assert st0["ok"] and st0["status"] == "unreviewed" and st0["gate_ready"] is True and st0["history"] == []
    # 要求修改/拒绝必须给理由，且阻断发布；指派进入待审并阻断；批准解除阻断
    assert wb.review_action(bid, "request_changes", actor="reviewer-a", reason="")["ok"] is False
    assert wb.review_action("no.such.body", "approve", actor="reviewer-a")["ok"] is False
    assert wb.review_action(bid, "bogus", actor="reviewer-a", reason="x")["ok"] is False
    rc = wb.review_action(bid, "request_changes", actor="reviewer-a", reason="补充迁移说明")
    assert rc["ok"] and rc["gate_ready"] is False and rc["status"] == "request_changes"
    pub = wb.publish_body(bid, reason="publish blocked", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="blocked")
    assert pub["ok"] is False and pub.get("stage") == "review" and any(p.get("rule") == "WB-RV" for p in pub.get("problems") or [])
    asg = wb.review_action(bid, "assign", actor="owner", assignee="reviewer-b", reason="请复核")
    assert asg["ok"] and asg["gate_ready"] is False and asg["assignee"] == "reviewer-b" and asg["status"] == "assigned"
    pub2 = wb.publish_body(bid, reason="publish blocked assign", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="blocked")
    assert pub2["ok"] is False and pub2.get("stage") == "review"
    ok = wb.review_action(bid, "approve", actor="reviewer-b", reason="通过")
    assert ok["ok"] and ok["gate_ready"] is True and ok["status"] == "approved"
    pub3 = wb.publish_body(bid, reason="publish after approve", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="approved")
    assert pub3["ok"] is True, pub3
    # 拒绝同样阻断发布并写入审计时间线
    bid2 = _prepare_candidate(wb)
    rj = wb.review_action(bid2, "reject", actor="reviewer-a", reason="风险过高")
    assert rj["ok"] and rj["gate_ready"] is False and rj["status"] == "rejected"
    st = wb.review_state(bid2)
    assert st["history"][-1]["action"] == "reject" and st["latest"]["reason"] == "风险过高" and st["status"] == "rejected"
    assert wb.publish_body(bid2, approvals=["human:reviewer-a", "human:reviewer-b"])["ok"] is False
    timeline = wb.audit_state()["timeline"]
    assert any(e["kind"] == "review" and e["data"].get("action") == "approve" and e["data"].get("body_id") == bid for e in timeline)
    assert wb.audit_state()["chain"]["ok"]


def test_review_actions_enter_designer_event_stream(tmp_path):
    wb = _wb(tmp_path)
    bid = _prepare_candidate(wb)
    rt = wb._unified_runtime(); d0 = rt["designer"].state.get("commands", 0)
    assert wb.designer_dispatch("review", {"id": bid, "action": "approve", "actor": "reviewer-a", "reason": "event approve"}).get("ok") is True
    st = wb.designer_dispatch("review_state", {"id": bid})
    assert st.get("ok") is True and st.get("status") == "approved"
    assert rt["designer"].state.get("commands", 0) == d0 + 2


def test_ai_proposal_has_rationale_impact_risk_and_audited_reject(tmp_path):
    wb = _wb(tmp_path)
    before = json.dumps(wb.audit_state()["timeline"], ensure_ascii=False)
    res = wb.ai_propose("快速均线 sma")
    assert res["ok"] and res["whitelist"] and "generatePreview" in res["whitelist"]
    prop = res["proposal"]
    assert prop["rationale"]["prompt"] == "快速均线 sma" and prop["rationale"]["template"] == "rolling_indicator"
    assert prop["impact"]["new_body"] == prop["body"]["id"] and prop["impact"]["new_stream"] == prop["stream"]["name"]
    assert prop["impact"]["mutates_artifact"] is False and prop["impact"]["requires_review"] is True
    assert prop["risk"]["level"] in ("low", "medium", "high") and len(prop["risk"]["items"]) >= 2
    rej = wb.ai_decide("reject", proposal=prop, actor="user", reason="暂不需要")
    assert rej["ok"] and rej["decision"] == "rejected" and rej["mutates_config"] is False and rej["config_unchanged"] is True
    evs = [e for e in wb.audit_state()["timeline"] if e["kind"] == "ai_decision"]
    assert evs and evs[-1]["data"].get("body_id") == prop["body"]["id"] and evs[-1]["data"].get("reason") == "暂不需要"
    assert before != json.dumps(wb.audit_state()["timeline"], ensure_ascii=False)


def test_review_and_ai_controls_are_wired_backend_and_frontend():
    html = (ROOT / "terminal/static/design_workbench/index.html").read_text(encoding="utf-8")
    js = (ROOT / "terminal/static/design_workbench/workbench.js").read_text(encoding="utf-8")
    srv = (ROOT / "terminal/server.py").read_text(encoding="utf-8")
    ops = (ROOT / "resources/workbench_ops.py").read_text(encoding="utf-8")
    for marker in ('id="review-action"', 'id="wb-review-action"', 'id="wb-review-state"', 'id="ai-detail"', 'id="ai-meta"'):
        assert marker in html, marker
    for marker in ("wb-review-action", "wb-review-state", "ai-detail", "/api/workbench/ai_decision", "review_action"):
        assert marker in js, marker
    assert '"/api/workbench/review"' in srv and '"/api/workbench/review_action"' in srv
    assert 'designer_dispatch("review"' in srv and 'designer_dispatch("review_state"' in srv
    assert 'action == "review"' in ops and 'action == "review_state"' in ops
