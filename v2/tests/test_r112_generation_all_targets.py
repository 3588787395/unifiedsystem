"""R112 R111-GAP-2：7 类生成目标与逐项产物元数据（名称/大小/哈希/生成器版本）。"""
from __future__ import annotations

import json, py_compile, sys, tempfile
from pathlib import Path
from v2.meta.config_loader import load_config
from v2 import pipeline
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent
TARGETS = ["sdk-skeleton", "library", "headless-script", "ui-package", "execution-plan", "test-stub", "docs"]


def test_r112_pipeline_generates_all_seven_real_targets_with_generated_headers(tmp_path):
    cfg = load_config(ROOT / "config")
    defs = {b["id"]: b for b in cfg["bodies"]}
    r = pipeline.generate_targets(cfg, defs, tmp_path)
    assert r["ok"] is True and r["targets"] == TARGETS
    for t in TARGETS:
        files = [p for p in (tmp_path / t).rglob("*") if p.is_file()]
        assert files, f"target {t} must produce real files"
        for p in files:
            text = p.read_text(encoding="utf-8")
            assert any("GENERATED" in ln for ln in text.splitlines()[:3]), f"{p} missing GENERATED header"
    plan = json.loads((tmp_path / "execution-plan/execution-plan.generated.json").read_text(encoding="utf-8"))
    assert plan["generator_version"] == r["generator_version"] and plan["order"] and plan["bodies"]
    sdk = json.loads((tmp_path / "sdk-skeleton/sdk-index.generated.json").read_text(encoding="utf-8"))
    assert sdk["generator_version"] == r["generator_version"] and sdk["streams"]
    md = (tmp_path / "docs/docs.generated.md").read_text(encoding="utf-8")
    assert "factor_calc" in md and "## Streams" in md
    assert (tmp_path / "library/factor_calc.generated.py").exists()
    assert not (tmp_path / "library/dashboard_view.generated.py").exists()
    for p in list((tmp_path / "library").glob("*.py")) + list((tmp_path / "test-stub").glob("*.py")) + list((tmp_path / "sdk-skeleton").glob("*.py")):
        py_compile.compile(str(p), doraise=True)
    stub = (tmp_path / "test-stub/test_generated.generated.py").read_text(encoding="utf-8")
    assert "def test_generated_body_count_and_unique_ids" in stub and "factor_calc" in stub


def test_r112_compile_targets_returns_artifacts_name_size_hash_generator_version_for_all():
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    r = wb.compile_targets()
    assert r["ok"] is True and r["targets"] == TARGETS
    assert r["selectable"] == ["all"] + TARGETS
    assert r["generator_version"].startswith("meta.self v")
    for t in TARGETS:
        d = r[t]
        assert d["artifacts"], t
        for a in d["artifacts"]:
            assert set(["name", "size", "hash", "generator_version"]) <= set(a)
            assert a["name"] and a["size"] > 0 and len(a["hash"]) == 64
            assert a["generator_version"] == r["generator_version"]
        assert d["preview"] and d["preview"]["readonly"] is True and d["preview"]["hash_match"] is True
        assert "GENERATED" in d["preview"]["head"]
        assert d["hash_compare"]["total"] == len(d["artifacts"])
    assert "factor_calc" in r["ui-package"]["bodies"] and "factor_calc" in r["headless-script"]["bodies"]
    assert "dashboard_view" in r["ui-package"]["bodies"] and "dashboard_view" not in r["headless-script"]["bodies"]


def test_r112_ui_and_server_expose_all_seven_targets_and_artifacts():
    html = (ROOT / "terminal/static/design_workbench/index.html").read_text(encoding="utf-8")
    js = (ROOT / "terminal/static/design_workbench/workbench.js").read_text(encoding="utf-8")
    srv = (ROOT / "terminal/server.py").read_text(encoding="utf-8")
    for t in TARGETS:
        assert f'value="{t}"' in html
    assert "r.targets" in js and "r[k]?.artifacts" in js and "generator_version" in js or "artifacts" in js
    assert "/api/workbench/targets" in srv and "wb.compile_targets()" in srv
