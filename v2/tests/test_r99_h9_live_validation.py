"""R99 H9：检查器编辑即校验（真实 validate API）、字段级即时标红与卡片角标即时问题。"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

import yaml

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _static_assets():
    return (
        (ROOT / "terminal" / "static" / "design_workbench" / "index.html").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "design_workbench" / "workbench.css").read_text(encoding="utf-8"),
    )


def test_r99_h9_inspector_has_live_validate_feedback_targets():
    html, wb, dw, css = _static_assets()
    assert 'id="wb-live-status"' in html and 'data-testid="live-validate"' in html
    assert "liveForm.addEventListener('input', onLiveEdit)" in wb
    assert "liveForm.addEventListener('change', onLiveEdit)" in wb
    assert "runLiveValidation" in wb and "renderLiveValidation" in wb
    assert "api('/api/workbench/validate', p)" in wb
    assert "wb:live-validate" in wb and "wb-live-invalid" in wb
    assert "liveValidation" in dw and "dw-live-badge" in dw and "has-live-issue" in dw
    assert "#wb-live-status" in css and ".wb-live-invalid" in css and ".dw-live-badge" in css
    # R99 H9 剩余：问题面板结构化、修复建议、双击定位到字段/画布卡片、安全一键修复
    assert "renderIssueRows" in wb and "suggestionForProblem" in wb and "problemFieldKey" in wb
    assert "wb:locate-issue" in wb and "window.__wbFocusIssue" in wb
    assert "wb:locate-issue" in dw and "showProblemsPanel" in dw and "ondblclick" in dw
    assert ".issue-row" in css and ".issue-suggest" in css and ".wb-loc-focus" in css
    assert "api('/api/workbench/autofix', p)" in wb and "candidate_only: true" in wb and "requires_publish_gate: true" in wb
    assert "renderLiveValidation(r)" in wb


def test_r99_h9_real_validate_payload_reports_field_problem_for_missing_ui(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    body = yaml.safe_load((cfg / "bodies" / "factor_calc" / "body.yaml").read_text(encoding="utf-8"))
    good = copy.deepcopy(body)
    ok = wb.validate_payload({"body": good, "streams": []})
    assert ok.get("ok") is True, ok.get("problems")
    bad = copy.deepcopy(body)
    bad.pop("ui", None)
    res = wb.validate_payload({"body": bad, "streams": []})
    assert res.get("ok") is False
    probs = res.get("problems") or []
    assert probs
    assert any(p.get("rule") == "R7" and "ui" in str(p.get("detail") or "").lower() for p in probs), probs


def test_r99_h9_safe_autofix_returns_candidate_only_without_mutating_files(tmp_path):
    import hashlib
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    before = {str(p.relative_to(tmp_path)): hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.rglob("*") if p.is_file()}
    body = yaml.safe_load((cfg / "bodies" / "factor_calc" / "body.yaml").read_text(encoding="utf-8"))
    candidate = copy.deepcopy(body)
    candidate["produce"] = [{"stream": "r99.missing.out", "payload": "snapshot"}]
    candidate["behavior"]["output_stream"] = "r99.missing.out"
    res = wb.autofix({"body": candidate, "streams": []})
    assert "r99.missing.out" in (res.get("fixed_streams") or [])
    assert any(st.get("name") == "r99.missing.out" for st in (res.get("streams") or []))
    assert res.get("body") and res["body"].get("id") == body.get("id")
    after = {str(p.relative_to(tmp_path)): hashlib.sha256(p.read_bytes()).hexdigest() for p in tmp_path.rglob("*") if p.is_file()}
    assert before == after, "autofix 只能返回校验后的候选，不得直接改配置/产物或绕过发布门禁"
