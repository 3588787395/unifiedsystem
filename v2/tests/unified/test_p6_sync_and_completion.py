"""v18：配置变更→画布 SSE 事件驱动 <100ms 同步；完成看六件事真实门禁与界面展示。"""
from pathlib import Path
import tempfile
import time
import yaml

from v2.meta.completion import six_checks
from v2.tools.program_workbench_app import serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _two_body_cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    for bid, out in (("g1", "out"), ("g2", "out")):
        _write(root / f"bodies/{bid}/body.yaml", {
            "id": bid, "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": out, "payload": "snapshot"}],
            "ui": {"title": bid.upper()}, "pos": {"x": 100, "y": 100},
        })


def test_completion_six_checks_all_green_and_single_body_c6_red(tmp_path):
    cfg = tmp_path / "cfg"
    _two_body_cfg(cfg)
    rep = six_checks(cfg, programs_dir=PROGRAMS)
    by = {c["id"]: c for c in rep["checks"]}
    assert rep["ok"] is True and rep["all_green"] is True
    for cid in ("C1", "C2", "C3", "C4", "C5", "C6"):
        assert by[cid]["ok"] is True, by[cid]
    single = tmp_path / "single"
    _write(single / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(single / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(single / "bodies/g1/body.yaml", {
        "id": "g1", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "G1"}})
    rep2 = six_checks(single, programs_dir=PROGRAMS)
    by2 = {c["id"]: c for c in rep2["checks"]}
    assert rep2["ok"] is False and by2["C6"]["ok"] is False
    assert by2["C1"]["ok"] and by2["C2"]["ok"] and by2["C3"]["ok"] and by2["C4"]["ok"] and by2["C5"]["ok"]


def test_real_browser_sse_sync_under_100ms_and_completion_panel(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"
    _two_body_cfg(cfg)
    server, session, _thread = serve(cfg, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.wait_for_function("window.__renderPerf && window.__renderPerf.seq >= 1")
            # 完成六件事面板显示真实结果（2 顶层体 -> 全绿；新页面自动触发一次 completion 并随 RenderFrame 下发）
            page.wait_for_function("document.querySelector('#completion-panel').textContent.includes('C6 ✅')", timeout=15000)
            panel = page.locator("#completion-panel").inner_text()
            assert "全绿" in panel and all(c in panel for c in ("C1 ✅", "C2 ✅", "C3 ✅", "C4 ✅", "C5 ✅", "C6 ✅"))
            # 配置变更事件 → RenderFrame SSE → Canvas/检查器；测量帧消费渲染耗时 <100ms
            seq0 = page.evaluate("window.__renderPerf.seq")
            session.update_body("g1", {"params": {"limit": 7}})
            page.wait_for_function(f"window.__renderPerf && window.__renderPerf.seq > {seq0}")
            page.wait_for_function("window.__wb.state().ui.inspector.body.params.limit===7")
            perf = page.evaluate("window.__renderPerf")
            assert perf["latency_ms"] < 100, perf
            assert perf["render_ms"] < 100, perf
            # 变更已进 candidates 且再次触发 completion 刷新仍全绿
            page.wait_for_function("document.querySelector('#completion-panel').textContent.includes('全绿')", timeout=15000)
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown(); server.server_close()
