"""v24：画布=元统一体 ui；渲染=元统一体 fn 增量渲染帧；显示终端=引擎输出端外部消费者。"""
from pathlib import Path
import hashlib
import tempfile
import yaml

from v2.meta.program_meta import ProgramMeta
from v2.meta.render_frame import META_UI, build_primitives, diff_primitives, meta_fn
from v2.meta.meta_runtime import MetaRuntime, TerminalConsumer
from v2.tools.program_workbench_app import serve

ROOT = Path(__file__).resolve().parents[3]
PROGRAMS = ROOT / "v2/resources/programs"
TERMINAL = ROOT / "v2/ui/render_terminal.html"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})


def test_meta_ui_is_infinite_canvas_and_meta_fn_builds_incremental_frames_pure():
    ui = ProgramMeta.meta_ui_template()
    assert ui["canvas"]["size"] == "infinite" and ui["canvas"]["coords"] == "world"
    assert set(ui["canvas"]["layers"]) == {"background", "links", "cards", "overlay"}
    assert set(ui["primitives"]) >= {"rect", "roundrect", "circle", "line", "bezier", "text", "progress", "color"}
    assert ui == META_UI
    cfg1 = {"streams": [{"name": "in", "schema": "S"}, {"name": "out", "schema": "O"}], "bodies": [
        {"id": "a", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}],
         "ui": {"title": "A"}, "pos": {"x": 100, "y": 100}},
        {"id": "a2", "fn": "operator.window_guard", "subscribe": [{"stream": "out"}], "produce": [{"stream": "out"}],
         "ui": {"title": "A2"}, "pos": {"x": 400, "y": 100}}]}
    cfg2 = {"streams": cfg1["streams"], "bodies": cfg1["bodies"] + [
        {"id": "b", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}],
         "ui": {"title": "B"}, "pos": {"x": 700, "y": 100}}]}
    st0, out0 = ProgramMeta.meta_fn(None, [{"kind": "ConfigChanged", "payload": {"config": cfg1, "change_id": "c1"}}])
    kinds = [e["kind"] for e in out0]
    assert kinds == ["RenderFrameEvent", "BodyGenerationEvent"]
    frame1 = out0[0]["payload"]
    assert frame1["incremental"] is True and frame1["ops"]
    ids1 = {p["id"] for p in frame1["ops"] if p["op"] == "add"}
    assert "card:a" in ids1 and any(i.startswith("link:") for i in ids1)
    # 同一输入纯函数确定输出
    st0b, out0b = ProgramMeta.meta_fn(None, [{"kind": "ConfigChanged", "payload": {"config": cfg1, "change_id": "c1"}}])
    assert st0 == st0b and out0 == out0b
    # 增量：加 b 只 add b 的图元 + b 的连线，不重发 a 的 add
    st1, out1 = ProgramMeta.meta_fn(st0, [{"kind": "ConfigChanged", "payload": {"config": cfg2, "change_id": "c2"}}])
    ops = out1[0]["payload"]["ops"]
    add_ids = {o["id"] for o in ops if o["op"] == "add"}
    assert "card:b" in add_ids and "card:a" not in add_ids
    assert not any(o["op"] == "remove" for o in ops)
    # 移动 a：保留 b 与 a2；卡片内部图元产生 move/update，a2 不重发 add
    cfg3 = {"streams": cfg1["streams"], "bodies": [{**cfg1["bodies"][0], "pos": {"x": 140, "y": 100}}, cfg1["bodies"][1]]}
    _, out2 = ProgramMeta.meta_fn(st1, [{"kind": "ConfigChanged", "payload": {"config": cfg3, "change_id": "c3"}}])
    ops2 = out2[0]["payload"]["ops"]
    assert any(o["op"] == "update" and o["id"] == "card:a" and o["primitive"]["x"] > 100 for o in ops2) or \
           any(o["op"] == "move" and o["id"].startswith("card:a") for o in ops2)
    assert any(o["op"] == "move" for o in ops2)
    assert not any(o["op"] == "add" and o["id"].startswith("card:a2") for o in ops2)
    # 运行时事件只更新计数图元，不重建配置
    st2, out_rt = ProgramMeta.meta_fn(st1, [{"kind": "RuntimeEvent", "payload": {
        "runtime": {"counters": {"a": {"in": 2, "out": 1}}, "states": {"a": {"L": {"count": 1}}}}}}])
    rt_ops = out_rt[0]["payload"]["ops"]
    assert any(o["op"] == "update" and o["id"] == "card:a:count_in" and o["primitive"]["text"].replace(" ", "") == "in:2" for o in rt_ops)
    assert all(o["op"] == "update" for o in rt_ops)


def test_render_events_delivered_via_real_engine_to_terminal_consumer():
    rt = MetaRuntime()
    consumer = TerminalConsumer()
    cfg = {"streams": [{"name": "in", "schema": "S"}], "bodies": [
        {"id": "a", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}],
         "ui": {"title": "A"}, "pos": {"x": 10, "y": 10}}]}
    res = rt.apply({"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": 1}})
    # 渲染帧事件经真实 Engine bus 的 render.frame 流投递并被外部终端消费
    assert res["delivered_frames"] == 1 and rt.frames
    assert res["frame"]["ops"]
    ops = consumer.consume(res["frame"])
    assert ops == len(res["frame"]["ops"]) and "card:a" in consumer.primitives
    # body.generation 同样经引擎投递
    gen = rt.engine.bus.streams["body.generation"].drain()
    assert gen and gen[-1]["kind"] == "BodyGenerationEvent"


def test_fixed_terminal_consumes_incremental_frames_and_code_is_constant(tmp_path):
    from playwright.sync_api import sync_playwright
    from v2.tests.unified.browser_env import chromium_path
    cfg = tmp_path / "cfg"; _cfg(cfg)
    _write(cfg / "bodies/a/body.yaml", {
        "id": "a", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "A"}, "pos": {"x": 100, "y": 100}})
    before_hash = hashlib.sha256(TERMINAL.read_bytes()).hexdigest()
    server, session, _thread = serve(cfg, port=0)
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=chromium_path(), args=["--no-sandbox"])
            page = browser.new_page(); errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(base + "/terminal")
            page.wait_for_function("window.__terminal && window.__terminal.frames >= 1")
            assert "card:a" in page.evaluate("window.__terminal.primitives")
            # 新增统一体：元统一体 fn 生成增量帧，经引擎投递，固定终端消费并重画
            f0 = page.evaluate("window.__terminal.frames")
            session.create_body({"id": "b", "pos": {"x": 480, "y": 100}})
            page.wait_for_function(f"window.__terminal.frames > {f0}")
            term = page.evaluate("window.__terminal")
            assert "card:b" in term["primitives"]
            add_ids = {o["id"] for o in term["lastOps"] if o["op"] == "add"}
            assert "card:b" in add_ids and "card:a" not in add_ids
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown(); server.server_close()
    assert hashlib.sha256(TERMINAL.read_bytes()).hexdigest() == before_hash  # 显示终端代码常数不变
