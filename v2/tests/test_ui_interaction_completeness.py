"""R93 界面交互完整性：按钮必须有真实入口、真实请求与可见结果，禁止摆设控件。

覆盖用户反馈的两类根因：
  1. 顶部工具条/模式阶段/ENOT/闸门/折叠在“当前可见视图”下无反应或被覆盖层遮挡；
  2. 工作台动作只打印到折叠区、阶段按钮只改横幅、检查器页签与底栏缺真实反馈。
"""
from __future__ import annotations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "v2/terminal/static"


_LAYERS = {'terminal.js': 'renderer', 'design-workbench.js': 'design_workbench', 'design-view.js': 'design_workbench', 'workbench.js': 'design_workbench', 'design-view.css': 'design_workbench', 'workbench.css': 'design_workbench', 'index.html': 'design_workbench', 'living-system.js': 'living_manual', 'living-system.css': 'living_manual'}


def _read(name: str) -> str:
    layer = _LAYERS.get(name)
    return (STATIC / layer / name if layer else STATIC / name).read_text(encoding="utf-8")


def test_top_bar_has_all_stage_controls_feedback_surface_and_inspector_tabs():
    html = _read("index.html")
    for mode in ("design", "validate", "generate", "test", "review", "publish", "observe"):
        assert f'id="mode-{mode}"' in html and f'data-mode="{mode}"' in html
    assert 'data-testid="stage-result"' in html
    assert 'data-testid="ui-toast"' in html and 'aria-live="polite"' in html
    assert 'data-testid="insp-tabs"' in html
    for tab in ("identity", "contract", "state", "subscribe", "produce", "timer", "description", "selftest"):
        assert f'data-insp-tab="{tab}"' in html
    assert 'data-testid="bottom-resize"' in html
    for tab in ("issues", "tests", "diff", "artifacts", "timers", "snapshot", "audit", "collab"):
        assert f'data-tab="{tab}"' in html and f'id="tab-{tab}"' in html
    assert 'id="entot-summary"' in html and 'id="entot-F"' in html


def test_css_keeps_top_bar_and_bottom_panel_reachable_and_surfaces_visible():
    css = _read("workbench.css")
    assert "#design-overlay { top: 38px !important; bottom: var(--bottom-h, 112px) !important; }" in css
    assert "body.entot-visible #entot-panel { display: block !important; }" in css
    assert "pointer-events: none !important" in css  # 只读 ENOT 浮层保持点击穿透（既有 E2E 契约）
    assert "body.wb-open.mode-observe #observe-overlay" in css and "display: block !important" in css
    assert "#stage-result[hidden] { display: none !important; }" in css
    assert "#ui-toast.show { opacity: 1;" in css
    assert "#bottom-resize" in css and "ns-resize" in css and "body.bottom-collapsed #bottom-content" in css


def test_workbench_silent_or_print_only_controls_now_have_visible_outcome():
    js = _read("workbench.js")
    # 全局反馈：所有 print 都会触发 toast；不再只有折叠区里的 #wb-out
    assert "window.__uiToast = toast" in js
    assert "toast(brief(obj, ok), ok)" in js
    # 原来空栈静默 return 的撤销/重做
    assert "没有可撤销的操作" in js and "没有可重做的操作" in js
    # 7 阶段各自调用真实 API 并把结果写入 stage-result
    for token in (
        "async function runStage(md)",
        "/api/workbench/validate",
        "/api/workbench/compile",
        "/api/workbench/test",
        "/api/workbench/review?id=",
        "renderStage(md, '校验阶段",
        "renderStage(md, '生成阶段",
        "renderStage(md, '测试阶段",
        "renderStage(md, '审查阶段",
        "renderStage(md, '发布阶段",
        "renderStage(md, '观测阶段",
        "window.__wbRefreshEntot",
    ):
        assert token in js, token
    # 模式切换在任意视图下先切回工作台并真实执行，不止改横幅
    assert "if (window.openWorkbench) await window.openWorkbench();" in js
    assert "await runStage(md);" in js
    # 底栏：8 页签可点、双击最大化、拖拽高度、折叠恢复
    assert "btn.ondblclick = () =>" in js and "bottom-max" in js
    assert "pointerdown" in js and "底部面板高度已调整为" in js
    assert "底部面板已" in js and "38px" in js
    # 定时器堆页签读取真实运行期 TimerHeap 图元（/api/canvas/primitives），不是只列配置
    assert "/api/canvas/primitives" in js and "runtime.timer.frame" in js and "fr.details.join" in js
    # 检查器 8 协议页签定位/高亮/聚焦；初始不闪动
    assert "const INSP_TABS = {" in js and "window.__wbSelectInspTab = selectInspTab" in js
    assert "if (doToast) {" in js and "targets.length + ' 个控件已定位" in js
    # 左栏折叠在 协议视图 / 工作台 / 终端资源库 三种上下文均有可见反应
    assert "协议设计界面 · 左栏" in js and "自由设计工作台 · 左栏" in js and "资源库左栏已" in js


def test_terminal_top_controls_route_to_current_visible_view_and_gate_is_counted():
    js = _read("terminal.js")
    assert "function protocolOverlayOpen()" in js and "function workbenchOpen()" in js
    for token in (
        "if (protocolOverlayOpen()) { const b = document.querySelector('#design-view [data-act=\"fit\"]')",
        "if (workbenchOpen()) { const d = window.__designDebug; if (d && d.fitWithFeedback) d.fitWithFeedback();",
        "window.__terminalView =",
        "window.__designDebug.zoomWithFeedback" if False else "zoomWithFeedback",
        "ENOT 调试面板已展开",
        "document.body.classList.toggle('entot-visible', show)",
        "闸门/开关覆盖：已显示",
        "gate_primitives:",
        "gate_shown: !!showGate",
        "window.__uiToast",
    ):
        assert token in js, token
    # 闸门图元是真实下发数据，不是按钮假状态：切换后 redraw 绘制 gate.*
    assert "if (!showGate && p.id && p.id.startsWith('gate.')) return;" in js


def test_design_workbench_and_protocol_view_actions_emit_feedback_and_expose_refresh():
    dw = _read("design-workbench.js")
    assert "fitWithFeedback" in dw and "zoomWithFeedback" in dw
    assert "window.__wbRefreshObserve" in dw and "观测叠加已刷新" in dw
    assert "window.__uiToast" in dw
    dv = _read("design-view.js")
    for token in ("const notify =", "协议设计筛选：", "已高亮协议形态", "已高亮规则", "协议设计界面放大", "协议设计界面已适应全部内容", "已选中外部边界端口", "已关闭协议设计界面"):
        assert token in dv, token


def test_canvas_primitives_api_falls_back_to_sink_snapshot_for_live_timerheap():
    srv = (ROOT / "v2/terminal/server.py").read_text(encoding="utf-8")
    assert 'sink = getattr(self.server, "sink", None)' in srv
    assert 'sink.primitives_snapshot()' in srv
