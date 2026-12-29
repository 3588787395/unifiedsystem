"""R95：自由设计画布剩余设计差距回归（5%–400% 缩放/小地图/框选/空格平移/多选连线/右键三项/完整画布历史）。

设计依据：docs/deepseek_txt_20261122_72340c.txt §4.1、§4.6 与 docs/deepseek_txt_20261123_2962bd.txt H21。
测试先于本轮最终实现留档（Red→Green），由真实浏览器 probe + 隔离 Workbench API 验证。
"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "terminal/static"


_LAYERS = {'terminal.js': 'renderer', 'design-workbench.js': 'design_workbench', 'design-view.js': 'design_workbench', 'workbench.js': 'design_workbench', 'design-view.css': 'design_workbench', 'workbench.css': 'design_workbench', 'index.html': 'design_workbench', 'living-system.js': 'living_manual', 'living-system.css': 'living_manual'}


def _read(name: str) -> str:
    layer = _LAYERS.get(name)
    return (STATIC / layer / name if layer else STATIC / name).read_text(encoding="utf-8")


def test_r95_zoom_range_minimap_marquee_space_pan_tokens():
    html = _read("index.html")
    js = _read("design-workbench.js")
    css = _read("workbench.css")
    dv = _read("design-view.js")
    term = _read("terminal.js")
    # 5%–400% 缩放：设计工作台、协议设计视图、运行画布统一
    assert "ZOOM_MIN = 0.05" in js and "ZOOM_MAX = 4.0" in js
    assert "clamp(zoom * factor, ZOOM_MIN, ZOOM_MAX)" in js
    assert "0.05, Math.min(4.0" in dv and "cam.z = Math.max(0.05, Math.min(4.0" in term
    assert "0.22, 2.6" not in js and "0.2, Math.min(3.5" not in dv
    # 小地图真实画布 + 点击/拖拽定位
    assert 'id="dw-minimap"' in html and 'id="dw-minimap-canvas"' in html
    for token in ("function renderMinimap", "function centerViewOn", "function initMinimap", "centerViewOn(wx, wy)"):
        assert token in js, token
    assert "#dw-minimap" in css and "ctx.strokeRect(tx(vx0)" in js
    # 框选 marquee 与 Shift 追加；空白拖拽框选、空格/中键平移
    assert 'id="dw-marquee"' in html and "marquee = {" in js and "dw-marquee" in js
    assert "additive: !!(ev.shiftKey || ev.metaKey || ev.ctrlKey)" in js
    assert "ev.button === 1 || (ev.button === 0 && spaceHeld)" in js
    assert "ev.code === 'Space'" in js and "space-pan" in css
    # 多选连线入口：批量工具条 + Shift 拖端口
    assert 'id="dw-batch-wire"' in html and "function batchWire" in js and "batchWireTo" in js
    assert "multiSelected.has(w.from)" in js and "await batchWireTo(targetNode.dataset.nodeId, selectedNodes())" in js


def test_r95_node_context_menu_full_set_and_disabled_visuals():
    js = _read("design-workbench.js")
    html = _read("index.html")
    css = _read("workbench.css")
    # 右键卡片完整项：禁用/启用、查看问题、插入子体、快照、删除等
    for token in ("插入子体", "禁用 disable", "启用 enable", "查看问题", "查看生成物/快照"):
        assert token in js, token
    assert "act === 'disable'" in js and "act === 'problems'" in js and "act === 'insert-child'" in js
    assert "action: 'validateDefinition'" in js and "showProblemsPanel" in js
    assert "async function insertChildTo" in js and "body.ui.children = { field: 'children' }" in js
    assert "layout.resources.disabled" in js and ".dw-node.disabled" in css
    assert 'data-tab="issues"' in html and "bottom-content" in js


def test_r95_full_canvas_history_covers_drag_layout_resources_drafts():
    js = _read("design-workbench.js")
    for token in ("function canvasSnapshot", "function recordHistory", "function pushHistory",
                  "function restoreCanvasSnapshot", "async function persistCanvasState"):
        assert token in js, token
    # 历史不仅布局：起草稿、拖拽、便签拖拽、批量、资源增删、折叠、自动布局都入栈
    assert "pushHistory();\n    body = clone(body" in js          # createDraft
    assert "recordHistory(dragging.before)" in js                    # node drag
    assert "recordHistory(noteDrag.before)" in js                    # note drag
    assert "recordHistory(beforeLayer)" in js                        # add/delete layer
    assert "drafts: [...drafts.entries()]" in js and "collapsed: [...collapsed]" in js
    assert "await persistCanvasState()" in js
    assert "已撤销画布编辑" in js and "已重做画布编辑" in js


def test_r95_insert_child_and_problem_validation_real_api(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit")
    st = wb.state()
    leaf = next(b["raw"] for b in st["bodies"] if b["id"] == "materializer.record")
    parent = next(b["raw"] for b in st["bodies"] if b["id"] == "factor_calc")
    child = copy.deepcopy(leaf)
    child.update({"id": "child.r95.probe", "role": "内聚子体 · factor_calc", "pos": {"x": 0, "y": 0, "slot": 1}, "children": []})
    body = copy.deepcopy(parent)
    body["children"] = [child]
    body["ui"] = dict(body.get("ui") or {})
    body["ui"]["children"] = {"field": "children"}
    # 查看问题走真实 validateDefinition
    val = wb.definitions_api("validateDefinition", {"body": body})
    assert val["ok"] is True and not val.get("problems")
    # 插入子体走真实 Definition API（候选，不发布、不签名）
    res = wb.definitions_api("updateDefinition", {"body": body, "reason": "画布右键插入子体 child.r95.probe"})
    assert res["ok"] is True and res.get("pending_publish") is True
    # 坏配置可被查看问题真实定位
    bad = copy.deepcopy(body)
    bad["ui"].pop("children", None)
    bad_val = wb.definitions_api("validateDefinition", {"body": bad})
    assert bad_val["ok"] is False and bad_val.get("problems")