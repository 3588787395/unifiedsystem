"""R108 H11/TXT-21：生成目标选择真实暴露 ui-package / headless-script 双目标且同一配置/定义。"""
from __future__ import annotations

from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def test_r108_h11_generation_targets_real_dual_compile_and_same_definition():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    r = wb.compile_targets()
    assert r["ok"] is True
    assert r["targets"] == ["sdk-skeleton", "library", "headless-script", "ui-package", "execution-plan", "test-stub", "docs"]
    assert r["same_definition"] is True and r["difference"] == ["view", "ui"]
    assert r["selectable"] == ["all", "sdk-skeleton", "library", "headless-script", "ui-package", "execution-plan", "test-stub", "docs"]
    assert "factor_calc" in r["ui-package"]["bodies"] and "factor_calc" in r["headless-script"]["bodies"]


def test_r108_h11_ui_target_selector_and_server_route_contract():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    html = (ROOT / "terminal" / "static" / "design_workbench" / "index.html").read_text(encoding="utf-8")
    srv = (ROOT / "terminal" / "server.py").read_text(encoding="utf-8")
    assert "/api/workbench/targets" in srv and "wb.compile_targets()" in srv
    assert 'id="gen-target"' in html and "value=\"headless-script\"" in html and "value=\"ui-package\"" in html
    assert "genTarget.onchange" in js and "/api/workbench/targets" in js and "target_selection" in js
