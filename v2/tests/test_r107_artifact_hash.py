"""R107 H11：生成产物预览返回只读 + 真实内容哈希比对（hash_match），篡改可检测。"""
from __future__ import annotations

import shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def test_r107_artifact_preview_readonly_hash_compare_and_tamper_detection(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    ok = wb.artifact_code("factor_calc")
    assert ok["ok"] is True and ok["readonly"] is True
    assert len(ok["hash"]) == 64 and ok["hash"] == ok["computed_hash"] and ok["hash_match"] is True
    p = art / "factor_calc.generated.py"
    p.write_text(p.read_text(encoding="utf-8").replace("sdk.factor.ma20", "sdk.factor.tampered", 1), encoding="utf-8")
    bad = wb.artifact_code("factor_calc")
    assert bad["ok"] is True and bad["readonly"] is True
    assert bad["hash_match"] is False and bad["hash"] != bad["computed_hash"]


def test_r107_artifact_ui_surfaces_hash_match_and_readonly():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    assert "computed_hash: data.computed_hash" in js and "hash_match: data.hash_match" in js and "readonly: data.readonly" in js
