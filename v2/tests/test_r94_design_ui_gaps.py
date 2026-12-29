"""R94：自由设计画布真实布局/多选/对话框缺口回归。

设计依据（docs/deepseek_txt_20261122_72340c.txt §4.3/4.6/5.6/7.1）：
- 自动布局含树/环形/力导向，必须重排坐标而不改拓扑/语义，且可撤销；
- 支持多选并批量改参数/订阅/折叠/对齐/分组；
- 右键/空白/对话框等交互真实可达，取消/ESC/点遮罩关闭。
本测试先于实现写入（Red），再由 R94 实现转 Green。
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "terminal/static"


_LAYERS = {'terminal.js': 'renderer', 'design-workbench.js': 'design_workbench', 'design-view.js': 'design_workbench', 'workbench.js': 'design_workbench', 'design-view.css': 'design_workbench', 'workbench.css': 'design_workbench', 'index.html': 'design_workbench', 'living-system.js': 'living_manual', 'living-system.css': 'living_manual'}


def _read(name: str) -> str:
    layer = _LAYERS.get(name)
    return (STATIC / layer / name if layer else STATIC / name).read_text(encoding="utf-8")


def test_r94_layout_selector_undo_redo_exposed_and_persisted():
    html = _read("index.html")
    js = _read("design-workbench.js")
    # 初始化顺序：LAYOUT_KINDS 必须在首次 normLayout({}) 之前声明（防 TDZ 启动崩溃）
    assert js.index("const LAYOUT_KINDS") < js.index("let layout = normLayout({})")
    # 可见布局切换与撤销/重做入口（不仅键盘）
    assert 'id="dw-layout-kind"' in html
    assert 'id="dw-layout-undo"' in html and 'id="dw-layout-redo"' in html
    for kind in ("free", "grid", "tree", "ring", "force"):
        assert f'value="{kind}"' in html
    # 自动布局必须保存 {layout, positions}，不再被服务端旧 layout 覆盖
    assert "layoutPast" in js and "layoutFuture" in js and "undoLayout" in js and "redoLayout" in js
    assert "queueLayout({ layout:" in js and "positions: positionsSnapshot()" in js
    # 树布局不得对有环图反复迭代导致 x 爆炸
    assert "visited" in js and "cycle" in js.lower()


def test_r94_canvas_multi_select_batch_tools_and_dialog_dismiss():
    html = _read("index.html")
    js = _read("design-workbench.js")
    css = _read("workbench.css")
    assert 'id="dw-batch-tools"' in html and 'id="dw-batch-patch"' in html
    for token in ("dw-batch-fold", "dw-batch-expand", "dw-batch-align", "dw-batch-group", "dw-batch-clear"):
        assert f'id="{token}"' in html, token
    assert "multiSelected" in js and "toggleMultiSelect" in js and "applyBatchPatch" in js
    assert "shiftKey" in js and "dw-batch-patch" in js
    assert ".dw-node.multi-selected" in css
    # 对话框 ESC 在任意焦点、点击遮罩都能取消
    assert "ev.target === dlg" in js and "classList.contains('open')" in js
    assert 'id="dw-dialog" aria-hidden="true" role="dialog" aria-modal="true"' in html


def test_r94_backend_save_layout_roundtrips_kind_and_positions(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit")
    pos = {"factor_calc": {"x": 70, "y": 80}, "dashboard_view": {"x": 380, "y": 80}}
    saved = wb.save_layout({"layout": "tree", "positions": pos})
    assert saved["ok"] is True and saved["layout"] == "tree" and saved["positions"] == pos
    state = wb.layout_state()
    assert state["layout"] == "tree" and state["positions"] == pos
    bad = wb.save_layout({"layout": "not-a-layout"})
    assert bad["ok"] is False and bad.get("problems")
    assert wb.layout_state()["layout"] == "tree"

def test_r94_trace_compaction_keeps_slot_shape_and_reuses_summary():
    """性能回归：大状态逐槽截断且 state_diff 复用同一次投递的 state_before/after 摘要。

    观测账本仍保留 L/E/C/B/S/V 槽结构与 _truncated 摘要；小状态差异保持原值。
    """
    from v2.runtime import backpressure as bp

    big = "x" * 5000
    before = {"L": {"blob": big}, "E": {}, "C": {}, "B": {}, "S": {}, "V": {}}
    after = {"L": {"blob": big + "y"}, "E": {}, "C": {}, "B": {}, "S": {}, "V": {}}
    bp._TRACE_SUMMARY_CACHE.clear()
    sb = bp._compact_slot_state(before)
    sa = bp._compact_slot_state(after)
    assert set(sb) == {"L", "E", "C", "B", "S", "V"}
    assert sb["L"]["_truncated"] is True and sa["L"]["_truncated"] is True
    diff = bp._compact_state_diff({"L": {"before": before["L"], "after": after["L"]}})
    assert diff["L"]["before"] is sb["L"] and diff["L"]["after"] is sa["L"]
    small = {"L": {"n": 0}, "E": {}, "C": {}, "B": {}, "S": {}, "V": {}}
    assert bp._compact_slot_state(small) == small
    assert bp._compact_state_diff({"L": {"before": {"n": 0}, "after": {"n": 1}}})["L"]["after"] == {"n": 1}
    bp._TRACE_SUMMARY_CACHE.clear()
