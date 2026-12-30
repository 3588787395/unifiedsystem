"""P5：新版可视化审核包只读绑定当前提交/门禁，明确保留独立审核与人工审批 pending 不代签。"""
from pathlib import Path
import json

from v2.tools import review_packet

ROOT = Path(__file__).resolve().parents[3]


def test_review_packet_is_unsigned_and_binds_current_commit_and_real_gates(tmp_path):
    out = tmp_path / "packet"
    stages = ("requirements", "core-boundary", "artifact-hash", "delete-check", "zero-core-diff", "self-lock")
    m = review_packet.generate_packet(ROOT, out, stages=stages)
    assert m["candidate_commit"] and len(m["candidate_commit"]) >= 7
    assert m["unsigned"] is True and m["independent_audit"]["status"] == "pending"
    assert m["human_approval"]["status"] == "pending"
    assert m["human_approval"]["approvals"] == [] and m["human_approval"]["signed_by"] == []
    assert m["gate_failures"] == {}
    # 可视审核包与摘要/清单都真实生成，且 HTML 包含空签名栏和 pending 标记
    html = (out / "REVIEW-PACKET.html").read_text(encoding="utf-8")
    assert "架构重构独立审核包" in html and "人类审批（待发生，不代签）" in html
    assert "独立审核（待发生）" in html and "approvals 数量：0" in html
    sm = (out / "SUMMARY.md").read_text(encoding="utf-8")
    assert m["candidate_commit"] in sm and "pending" in sm
    manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["files"]["REVIEW-PACKET.html"]["sha256"]
    assert "manifest.json" not in manifest["files"]
    import hashlib
    assert manifest["files"]["REVIEW-PACKET.html"]["sha256"] == hashlib.sha256((out / "REVIEW-PACKET.html").read_bytes()).hexdigest()
    assert manifest["requirements"]["count"] >= 52
    assert any("RQ-DOC-TXT-20261211-E6F37A" in str(x) for x in manifest["uncovered_clauses"])
