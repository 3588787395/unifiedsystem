"""P0-B G2 身份分离：策略/参照作者台账存在，机器检查可发现参照作者与审批人重叠。"""
from __future__ import annotations
import json
from pathlib import Path
from v2.tools import independence_check as ic

ROOT = Path(__file__).resolve().parents[2]


def test_independence_policy_files_and_current_decisions_ok():
    assert (ROOT / "v2/specs/independence-policy.md").exists()
    refs = ic.load_refs()
    assert any(r["id"] == "second-oracle" and "mentor-agent:o_000bLRTX9Lw" in r["authors"] for r in refs["references"])
    assert refs["stable_human_approvers_required"] == 2
    rep = ic.check_all()
    assert rep["ok"] is True and rep["issues"] == []
    assert rep["decisions_checked"] >= 15 and rep["approved_checked"] == 11


def test_reference_author_approver_overlap_detected():
    refs = ic.load_refs()
    doc = {"id": "TEST-ref-scope", "status": "approved", "author": "lead",
           "changed_files": ["v2/evidence/p2-e/second-oracle/report.json"],
           "approvers": ["mentor-agent:o_000bLRTX9Lw", "independent-auditor:o_000bBfP5VeO"]}
    issues = ic.check_decision(doc, refs)
    assert any(i["rule"] == "reference_author_not_approver" and i["reference"] == "second-oracle" for i in issues), issues
    clean = dict(doc, approvers=["referee-proxy:other-1", "independent-auditor:o_000bBfP5VeO"])
    assert ic.check_decision(clean, refs) == []
    self_approve = {"id": "TEST-self", "status": "approved", "author": "lead",
                    "changed_files": ["v2/x.py"], "approvers": ["lead", "independent-auditor:o_000bBfP5VeO"]}
    assert any(i["rule"] == "author_not_approver" for i in ic.check_decision(self_approve, refs))
