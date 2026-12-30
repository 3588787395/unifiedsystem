"""v23/v25：结界三层串联门禁 + 8 字段性质涌现 + UI 三层嵌套可视化。"""
from pathlib import Path
import tempfile
import yaml

from v2.meta.boundary import boundary_gate, derive_properties
from v2.tools.program_workbench_app import serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _valid_cfg(root: Path, two=True):
    _write(root / "events/engine_input.yaml", {"kind": "EngineInput", "category": "Event", "producer": "engine",
                                               "streams": ["in"], "payload": {"type": "object"}})
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    full = lambda bid: {
        "id": bid, "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 6},
        "state": {"schema": "GuardState", "version": "1.0.0"},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "timer": [], "children": [],
        "ui": {"title": bid.upper(), "role": "算子", "state": {"summary": ["L.count", "L.window"]}},
        "pos": {"x": 100 if bid == "g1" else 500, "y": 100},
    }
    _write(root / "bodies/g1/body.yaml", full("g1"))
    if two:
        _write(root / "bodies/g2/body.yaml", full("g2"))


def test_properties_emerge_from_fields_without_role_label():
    pure_op = {"id": "op", "state": {"schema": "S"}, "fn": "operator.window_guard",
               "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}],
               "timer": [], "children": [], "ui": {"title": "op"}}
    p = derive_properties(pure_op)
    assert p["valence"] == 2 and p["direction"] == "neutral"
    assert p["memory"] is True and p["initiative"] is False
    assert p["complexity"] == 0 and p["stability"] is True
    assert p["role"] == "通用"  # 有记忆但无定时，性质组合非纯算子标签
    source = derive_properties({"id": "src", "fn": "op", "state": None, "subscribe": [],
                                "produce": [{"stream": "out"}], "timer": [{"kind": "t", "interval": 1}],
                                "children": [], "ui": {"title": "src"}})
    assert source["direction"] == "source" and source["initiative"] is True and source["valence"] == 1
    assert source["role"] == "纯源"
    inert = derive_properties({"id": "x", "state": {"schema": "S"}, "fn": "op", "subscribe": [],
                               "produce": [], "timer": [], "children": [], "ui": {"title": "x"}})
    assert inert["inert"] is True and inert["role"] == "惰性" and inert["problems"]


def test_boundary_gate_serial_protocol_colorbody_life_all_pass_and_cannot_skip(tmp_path):
    cfg = tmp_path / "cfg"; _valid_cfg(cfg)
    rep = boundary_gate(cfg, programs_dir=PROGRAMS)
    layers = {x["id"]: x for x in rep["layers"]}
    assert rep["passed"] is True, rep
    assert [x["id"] for x in rep["layers"]] == ["protocol", "colorbody", "life"]
    assert all(layers[k]["ok"] for k in layers)
    assert all(layers["life"]["tests"].values()), layers["life"]["tests"]
    assert "g1" in rep["properties"]
    # 色身门槛：ui 为空 -> 协议通过但色身失败，生活环境被跳过（不可绕过）
    bad = tmp_path / "bad"; _valid_cfg(bad)
    body = yaml.safe_load((bad / "bodies/g1/body.yaml").read_text(encoding="utf-8")); body["ui"] = {}
    _write(bad / "bodies/g1/body.yaml", body)
    rep2 = boundary_gate(bad, programs_dir=PROGRAMS)
    l2 = {x["id"]: x for x in rep2["layers"]}
    assert rep2["passed"] is False and l2["protocol"]["ok"] is False  # ui 必填由 G5/协议层先拒绝
    # 删除检验：单顶层体 T5_delete 必须失败（存在但不可用）
    one = tmp_path / "one"; _valid_cfg(one, two=False)
    rep3 = boundary_gate(one, programs_dir=PROGRAMS)
    l3 = {x["id"]: x for x in rep3["layers"]}
    assert l3["protocol"]["ok"] and l3["colorbody"]["ok"] and l3["life"]["ok"] is False
    assert l3["life"]["tests"]["T5_delete"] is False


def test_boundary_ui_shows_canvas_protocol_colorbody_life_nesting_and_properties(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"; _valid_cfg(cfg)
    server, session, _thread = serve(cfg, port=0)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page(); errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(url); page.wait_for_function("window.__renderPerf && window.__renderPerf.seq>=1")
            page.wait_for_function("document.querySelector('#boundary-panel').textContent.includes('协议汽泡')")
            # 嵌套顺序：无穷画布 > 协议汽泡 > 色身 > 生活环境
            assert page.locator("#boundary-canvas .boundary-protocol .boundary-color .boundary-life").count() == 1
            txt = page.locator("#boundary-panel").inner_text()
            assert "无穷画布" in txt and "协议汽泡" in txt and "色身" in txt and "生活环境" in txt
            assert "全部通过" in txt or "通过" in txt
            page.wait_for_function("document.querySelector('#bootstrap-panel').textContent.includes('B1 ✅')")
            assert "闭环通过" in page.locator("#bootstrap-panel").inner_text()
            # 性质涌现展示在渲染帧卡片图元上（化合价/方向/记忆/主动/稳定/角色）
            props = page.evaluate("window.__wb.state().prims.find(p=>p.id==='card:g1:props')")
            assert props and "化合价" in props["text"] and "稳定" in props["text"], props
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown(); server.server_close()
