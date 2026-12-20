"""显示终端契约：只画像素，不计算（v24.0 §3.3/§7.2 V8/V9/V11）。"""
from __future__ import annotations

import inspect

from v2.terminal import server as terminal_server


def test_terminal_source_has_no_config_access():
    source = inspect.getsource(terminal_server)
    for forbidden in ("import yaml", "load_config", "from ..meta", "from v2.meta"):
        assert forbidden not in source, f"显示终端不得读取配置: {forbidden}"


def test_terminal_sink_only_records_frames():
    sink = terminal_server.ExportSink()
    frame = {"ops": [{"op": "add", "primitive": {"id": "a", "layer": "卡片", "shape": "文字", "x": 0, "y": 0, "text": "x"}}], "digest": "abc"}
    sink.on_frame(frame)
    assert sink.frames == [frame]
    assert sink.offline is True  # 没有传输层时只登记，不加工


def test_terminal_collate_does_not_compute():
    sink = terminal_server.ExportSink()
    out = sink.collate({"counters": {"a": {"in": 1}}})
    assert out["kind"] == "RenderFrame"
    assert out["frames_seen"] == 0


def test_terminal_body_subscribes_but_never_produces():
    sink = terminal_server.ExportSink()
    body = terminal_server.TerminalBody(sink)
    _, out = body.fn(None, {"kind": "RenderFrame", "payload": {"ops": [], "digest": "d"}}, None)
    assert out == []
    assert body.state["frames"] == 1


def test_terminal_body_consumes_test_results_as_observation():
    """T1 / R41：test.results 在默认运行期有真实消费者；终端只登记结果，不计算、不产出。"""
    sink = terminal_server.ExportSink()
    body = terminal_server.TerminalBody(sink)
    payload = {"test_id": "T-r41", "all_ok": True, "total": 1, "passed": 1, "failed": 0,
               "results": [{"name": "contract", "ok": True}], "body_id": "test.runner"}
    _, out = body.fn(None, {"kind": "TestResultEvent", "payload": payload}, None)
    assert out == []
    assert body.state["tests"] == [payload]
