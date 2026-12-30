"""H24/361760：工作台配置操作真实投递进同一引擎的 8 协议统一体并级联更新。"""
from pathlib import Path
import yaml

from v2.tools.program_workbench_app import WorkbenchSession, serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    for bid, pos in (("g1", {"x": 100, "y": 100}), ("g2", {"x": 500, "y": 180})):
        _write(root / f"bodies/{bid}/body.yaml", {
            "id": bid, "role": "算子", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": "out", "payload": "snapshot"}],
            "ui": {"title": bid.upper()}, "pos": pos,
        })


def test_workbench_operations_cascade_through_eight_protocol_bodies_in_same_engine(tmp_path):
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=PROGRAMS)
    p0 = s.protocols()
    assert p0["ok"] is True
    assert set(p0["bodies"]) == {"designer", "validator", "compiler", "renderer", "dashboard", "log", "dynamic_graph", "test_runner"}
    assert p0["designer_revision"] >= 1 and p0["validator_checks"] >= 1
    assert len(p0["bodies"]["designer"]["model"]["bodies"]) == 2
    assert p0["dynamic_graph_frames"] >= 1 and p0["dynamic_graph" if False else "bodies"]["dynamic_graph"]["layout"]["g1"]["x"] == 100
    # 工作台真实操作 → UserInputEvent → designer ModelChanged → validator/renderer/dashboard/log/graph 同一引擎级联
    before = s.protocols()
    assert s.update_body("g1", {"params": {"limit": 9}, "pos": {"x": 222, "y": 333}})["ok"]
    after = s.protocols()
    assert after["designer_revision"] > before["designer_revision"]
    assert after["validator_checks"] > before["validator_checks"]
    assert after["renderer_snapshots"] > before["renderer_snapshots"]
    assert after["dashboard_frames"] > before["dashboard_frames"]
    assert after["log_total"] > before["log_total"]
    assert after["dynamic_graph_frames"] > before["dynamic_graph_frames"]
    assert after["compiler_compiles"] > before["compiler_compiles"]
    assert after["test_requests"] > before["test_requests"]
    # designer state 是真实画布模型；位置与参数来自最新配置，不是前端本地状态
    model = after["bodies"]["designer"]["model"]
    g1 = next(b for b in model["bodies"] if b["id"] == "g1")
    assert g1["pos"] == {"x": 222, "y": 333} and g1["params"]["limit"] == 9
    # 删除测试统一体后，工作台其余协议统一体与配置操作仍正常（删除检验）
    eng = s._protocol_rt["engine"]
    from v2.engine.engine import remove_body
    assert remove_body(eng, "test_runner") is True
    assert s.update_body("g2", {"params": {"limit": 7}})["ok"]
    assert s.protocols()["ok"] is True and s.protocols()["validator_checks"] > after["validator_checks"]


def test_real_browser_shows_live_protocol_unified_body_panel_synced_with_edits(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"; _cfg(cfg)
    server, session, _thread = serve(cfg, port=0, programs_dir=PROGRAMS)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url)
            page.wait_for_function("window.__renderPerf && window.__renderPerf.seq>=1")
            page.wait_for_function("document.querySelector('#protocol-panel').textContent.includes('8 体')")
            txt0 = page.locator("#protocol-panel").inner_text()
            assert "✅" in txt0 and "designer rev=" in txt0 and "scroll" not in txt0
            rev0 = session.protocols()["designer_revision"]
            # 真实 UI 修改参数 → SSE → 协议统一体随后台操作在同一引擎内更新并显示
            session.update_body("g1", {"params": {"limit": 13}})
            page.wait_for_function(f"document.querySelector('#protocol-panel').textContent.includes('designer rev={rev0 + 1}')")
            assert "validator checks=" in page.locator("#protocol-panel").inner_text()
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown(); server.server_close()
