"""R89：可视化人类审核包必须绑定当前提交与证据哈希、展示三方意见和红色阻断，并保持未签署。"""
from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path

from v2.tools.human_review_packet import generate

REPO = Path(__file__).resolve().parents[2]
PKT = REPO / "v2/evidence/stable-review-current"


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_human_review_packet_is_visual_bound_and_unsigned(tmp_path):
    manifest = generate(out_dir=tmp_path, root=REPO, pytest_passed=814, pytest_source="unit-test")
    html = (tmp_path / "HUMAN-REVIEW-PACKET.html").read_text(encoding="utf-8")
    summary = (tmp_path / "SUMMARY.md").read_text(encoding="utf-8")

    # 绑定当前提交，且绝不宣称稳定版已放行
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True).stdout.strip()
    assert manifest["generated_for_commit"] == head
    assert manifest["status"] == "DRAFT_UNSIGNED"
    assert manifest["stable_release_blocked"] is True
    assert manifest["release_label"].startswith("RC")
    assert "稳定版放行结论：阻塞" in html
    assert "3 / 3 意见均不同意现在直接标为稳定版" in html
    assert "DRAFT / 未签署" in html and "DRAFT / UNSIGNED" in summary
    assert "已批准稳定版" not in html

    # 视觉看板关键区块与三方意见卡片齐全
    for marker in (
        'data-testid="verdict-banner"',
        'data-testid="kpi-grid"',
        'data-testid="effect-review"',
        'data-testid="gate-lock"',
        'data-testid="gate-human"',
        'data-testid="blocker-lock"',
        'data-testid="blocker-human"',
        'data-testid="blocker-claims"',
        'data-testid="blocker-checklist"',
        'data-testid="open-claims"',
        'data-testid="checklist-recon"',
        'data-testid="signoff-form"',
    ):
        assert marker in html, marker
    assert html.count('data-testid="opinion-card"') == 3
    for role in ("导师决策代理", "固定独立审核代理", "主代理 / 实现总控"):
        assert role in html
    assert manifest["opinion_count"] == 3

    # 当前事实与证据必须真实反映，不预填、不代签
    facts = manifest["facts"]
    assert facts["commit_short"] == head[:7]
    assert isinstance(facts["worktree_clean"], bool)
    assert facts["pytest"]["passed"] == 814
    assert facts["gate"]["ok"] is True and facts["gate"]["violations"] == 0
    assert "0 violations" in html and f"{facts['gate']['checked']} pairs / 0 violations" in html
    assert facts["lock"]["status"] in html
    effect = facts.get("effect") or {}
    if effect.get("present"):
        assert effect["all_ok"] is True
        assert effect["steps_passed"] == effect["steps_total"] >= 8
        assert effect["screenshots_total"] >= 6
        assert effect["instance_id"] in html
    inter = facts.get("interaction") or {}
    if inter.get("present"):
        assert 'data-testid="interaction-audit"' in html
        assert inter["all_ok"] is True
        assert inter["buttons"]["dead"] == 0 and inter["buttons"]["total"] >= 50
        assert inter["protocol"]["dead"] == 0
        assert inter["interaction"]["steps_passed"] == inter["interaction"]["steps_total"] >= 20
        assert "按钮交互审计（实机）" in summary
        assert "interaction-audit/" + inter["source"].split("/")[-1] in manifest["files"]
        assert "data:image/png;base64," in html
    assert len(facts["claims"]["open_items"]) == facts["claims"]["open"]
    assert f"{facts['checklist']['rows']} 行" in html
    assert '<input name="human_reviewer" value=""' in html
    assert '<textarea name="comments" rows="4" placeholder="请人类填写签署意见"></textarea>' in html
    assert "人类终审签署区（必须由人类填写；当前空置，禁止 AI 代签）" in html
    assert "本包不构成人类审批，不代签任何字段" in html

    # 清单对账 CSV 覆盖全部 TXT 行
    with (tmp_path / "CHECKLIST-RECONCILIATION.csv").open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == facts["checklist"]["rows"]
    assert sum(1 for r in rows if r["classification"] == "pending_independent_round") == facts["checklist"]["stale_pending_round"]
    assert all(r["txt_id"].startswith("TXT-") for r in rows)

    # MANIFEST 对每个产物文件给出匹配磁盘的 sha256 / bytes
    manifest = json.loads((tmp_path / "MANIFEST.json").read_text(encoding="utf-8"))
    for name in ("HUMAN-REVIEW-PACKET.html", "SUMMARY.md", "CHECKLIST-RECONCILIATION.csv", "OPINIONS.json"):
        p = tmp_path / name
        assert p.exists(), name
        assert manifest["files"][name]["sha256"] == _sha(p)
        assert manifest["files"][name]["bytes"] == p.stat().st_size
    # 不改写既有旧审核包与锁目录（本工具只读收集，不伪造签名/锁）
    assert not (REPO / "v2/locks/PENDING-APPROVALS.json").read_text(encoding="utf-8").count("APPROVED")


def test_opinions_source_has_three_non_approving_views():
    doc = json.loads((PKT / "OPINIONS.json").read_text(encoding="utf-8"))
    ops = doc["opinions"]
    assert len(ops) == 3
    assert [o["role"] for o in ops] == ["导师决策代理", "固定独立审核代理", "主代理 / 实现总控"]
    assert all(o["verdict"] != "APPROVE" for o in ops)
    assert any("CONDITIONAL" in o["verdict"] for o in ops)
    for op in ops:
        assert op["blockers"] and op["conditions"] and op["reasons"]