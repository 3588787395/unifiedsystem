"""P0-C 稳定版人类终审包：DRAFT、六段齐全、签署区空白、哈希清单一致；P0-A/B 文件边界。"""
from __future__ import annotations
import hashlib, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "v2/evidence/stable-review"


def test_stable_review_packet_is_draft_and_unsigned():
    text = (PKG / "STABLE-HUMAN-REVIEW-PACKET.md").read_text(encoding="utf-8")
    assert "DRAFT" in text and "未签署" in text
    for mark in ("## ①", "## ②", "## ③", "## ④", "## ⑤", "## ⑥"):
        assert mark in text, mark
    assert "REQ-01" in text and "STAGE-4" in text and "NC-01" in text
    assert "禁止任何 AI/子代理填写、预签或代签" in text
    # 签署表格必须为空：不得预填人类姓名/结论
    assert "|  |  |  |  |  |  |" in text
    assert "**人类终审结论（须人类填写）**：____________________________________" in text
    assert (PKG / "HUMAN-SIGN-OFF-TEMPLATE.md").exists()
    assert "签名：____________________" in (PKG / "HUMAN-SIGN-OFF-TEMPLATE.md").read_text(encoding="utf-8")
    assert (PKG / "KNOWN-RESIDUALS.md").exists() and (PKG / "REPRODUCE.md").exists()
    assert (PKG / "reproduce.sh").exists() and (PKG / "reproduce-expected.json").exists()
    exp = json.loads((PKG / "reproduce-expected.json").read_text(encoding="utf-8"))
    ptr0 = json.loads((PKG / "CANDIDATE-POINTER.json").read_text(encoding="utf-8"))
    assert exp["status"] == "captured"
    cur_line = next((ln for ln in text.splitlines() if "当前候选" in ln and "passed" in ln), "")
    assert cur_line and f"{exp['expected_invariants']['pytest_passed']} passed" in cur_line, cur_line
    assert exp["captured_from_commit"] == ptr0["candidate_tag"]
    import hashlib as _h
    nb = (PKG / "reproduce-baseline-normalized.txt").read_bytes()
    assert len(nb) == exp["expected_normalized_bytes"] and _h.sha256(nb).hexdigest() == exp["expected_normalized_sha256"]
    for f in ("RISK-REGISTER.md", "EXTERNAL-INPUT-SOP.md", "RECEIPT-TEMPLATE.md",
              "RELEASE-AND-ROLLBACK.md", "EVIDENCE-ARCHIVE.md", "ENVIRONMENT.md"):
        assert (PKG / f).exists(), f
    tpl = (PKG / "HUMAN-SIGN-OFF-TEMPLATE.md").read_text(encoding="utf-8")
    for kw in ("身份独立声明", "利益冲突披露", "附条件放行", "签署后封存步骤"):
        assert kw in tpl, kw
    risk = (PKG / "RISK-REGISTER.md").read_text(encoding="utf-8")
    assert "AI/测试版代理审批 ≠ 人类稳定版批准" in risk and "WAITING_EXTERNAL_INPUT" in risk or "waiting-external" in risk


def test_stable_review_manifest_hashes_and_unsigned_flag():
    man = json.loads((PKG / "MANIFEST.json").read_text(encoding="utf-8"))
    assert man["status"] == "DRAFT" and man["signed"] is False
    for group in ("files", "key_evidence"):
        assert man[group]
        for row in man[group]:
            b = (ROOT / row["file"]).read_bytes()
            assert len(b) == row["bytes"] and hashlib.sha256(b).hexdigest() == row["sha256"], row["file"]


def test_external_ref_and_independence_specs_exist():
    assert (ROOT / "v2/specs/numeric-behavior-spec.md").exists()
    assert (ROOT / "v2/specs/independence-policy.md").exists()
    assert (ROOT / "v2/specs/reference-authors.json").exists()
    assert "WAITING_EXTERNAL_INPUT" in (ROOT / "v2/specs/reference-authors.json").read_text(encoding="utf-8")


def test_candidate_pointer_resolves_current_and_matches_manifest_and_reproduce():
    import hashlib
    ptr = json.loads((PKG / "CANDIDATE-POINTER.json").read_text(encoding="utf-8"))
    tag = ptr["candidate_tag"]
    assert tag.startswith("stable-candidate-r")
    assert tag in ptr["resolve_commit"] and "r36" not in ptr["resolve_commit"]
    assert ptr["manifest_sha256"] == hashlib.sha256((PKG / "MANIFEST.json").read_bytes()).hexdigest()
    assert ptr["reproduce_expected_sha256"] == hashlib.sha256((PKG / "reproduce-expected.json").read_bytes()).hexdigest()
    assert ptr["seal_lock_sha256"] == hashlib.sha256((ROOT / "v2/locks/seal.lock.json").read_bytes()).hexdigest()
    assert ptr["hosted_archive"] is None and tag.replace("stable-candidate-", "") in ptr["hosted_archive_note"]
