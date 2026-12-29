"""R87：TXT-106 AI 提案必须给出 patch 预览、画布高亮坐标与测试结果，再进入采纳/拒绝；预览零配置改动。"""
from __future__ import annotations
import json, shutil
from pathlib import Path
from v2.workbench import Workbench
from v2.pipeline import config_digest
from v2.meta.config_loader import load_config

ROOT = Path(__file__).resolve().parents[1]


def _wb(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art, audit_dir=tmp_path / "audit"), cfg, art


def test_ai_propose_has_patch_preview_canvas_highlight_and_test_result(tmp_path):
    wb, cfg, art = _wb(tmp_path)
    before = config_digest(load_config(cfg))
    arts_before = sorted(p.name for p in art.glob("*"))
    res = wb.ai_propose("快速均线 sma")
    assert config_digest(load_config(cfg)) == before and sorted(p.name for p in art.glob("*")) == arts_before
    assert res["ok"] and res["patch_preview"] and res["canvas_highlight"] and res["validation"] and res["test_result"]
    prop = res["proposal"]
    # patch 预览是真实可读 diff，而非空占位
    diff = "\n".join(res["patch_preview"])
    assert "+" in diff and "-" in diff and "ai." in diff
    assert prop["patch_preview"] == res["patch_preview"]
    # 画布高亮：新增卡片与流，坐标由提案直接给出
    ch = res["canvas_highlight"]
    assert ch["action"] == "add_card_and_edge" and ch["body_id"] == prop["body"]["id"]
    assert prop["stream"]["name"] in ch["streams"] and ch["highlight"] is True
    assert prop["canvas_highlight"] == ch
    # 预览阶段先过静态结界与生活环境测试，结果直接可见
    assert res["validation"]["ok"] is True and prop["validation"]["ok"] is True
    tr = res["test_result"]
    assert tr["ok"] is True and tr["same_engine"] is True and tr["outputs_count"] >= 1 and tr.get("runner_id")
    assert prop["test_result"]["ok"] is True and prop["test_result"]["outputs_count"] == tr["outputs_count"]
    assert any(x in json.dumps(res, ensure_ascii=False) for x in ("patch_preview", "canvas_highlight", "test_result"))


def test_ai_preview_ui_highlight_and_test_display_wired():
    html = (ROOT / "terminal/static/design_workbench/index.html").read_text(encoding="utf-8")
    js = (ROOT / "terminal/static/design_workbench/workbench.js").read_text(encoding="utf-8")
    dv = (ROOT / "terminal/static/design_workbench/design-view.js").read_text(encoding="utf-8")
    assert 'id="ai-canvas-highlight"' in html
    for marker in ("ai-canvas-highlight", "patch_preview", "test_result", "canvas_highlight", "highlightNode"):
        assert marker in js, marker
    assert "highlightNode" in dv and "window.ProtocolDesignView" in dv
