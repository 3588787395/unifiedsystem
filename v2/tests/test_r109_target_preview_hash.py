"""R109 H11/TXT-21：生成目标选择必须同时提供只读产物预览、真实哈希比对与双目标完整性。"""
from __future__ import annotations

from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def test_r109_h11_compile_targets_returns_real_readonly_preview_and_hash_match_for_both_targets():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    r = wb.compile_targets()
    assert r["ok"] is True
    for target in ("ui-package", "headless-script"):
        row = r[target]
        assert row["all_hash_match"] is True
        assert row["files"] and any(x.endswith(".generated.py") for x in row["files"])
        pv = row["preview"]
        assert pv["id"] == "factor_calc" and pv["readonly"] is True
        assert pv["hash"] == pv["computed_hash"] and pv["hash_match"] is True
        assert pv["code_len"] > 1000
    assert "dashboard_view" in r["ui-package"]["bodies"]
    assert "dashboard_view" not in r["headless-script"]["bodies"]


def test_r109_h11_ui_selected_target_exposes_preview_hash_and_readonly_contract():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    assert "preview_hash_match" in js and "sel.preview?.hash_match" in js and "readonly: true" in js
