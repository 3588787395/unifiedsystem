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
        (ROOT / "terminal" / "static" / "index.html").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "workbench.js").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "design-workbench.js").read_text(encoding="utf-8"),
        (ROOT / "terminal" / "static" / "workbench.css").read_text(encoding="utf-8"),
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
