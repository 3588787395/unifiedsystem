"""Round 90: effect-based review regressions.

- Runtime config change with a newly declared stream must be accepted by meta.self
  (the live engine already declared it in bus; meta must not reject stale streams).
- BackpressureEngine.deliver must record op/event traces for the read-only overlay.
- TerminalServer /api/debug/entot must read the real term.display state, not its own empty object.
"""
from __future__ import annotations

import json
import shutil
import socket
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "v2" / "config"


def _free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _new_body(instance_id: str = "effect.review.test") -> tuple[dict, dict]:
    body = {
        "id": instance_id, "role": "效果审核测试实例", "version": "1.0.0", "category": "operator",
        "fn": f"sdk.factor.{instance_id.replace('.', '_')}", "effects": ["StateUpdate", "EventProduce"],
        "params": {"window": 4},
        "state": {"schema": f"factor.{instance_id.replace('.', '_')}", "version": "1.0.0", "fields": ["window", "last", "count"]},
        "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
        "produce": [{"stream": f"factor.{instance_id.replace('.', '_')}", "payload": "snapshot"}],
        "behavior": {"kind": "rolling_indicator", "indicator": "sma", "window": 4,
                     "trigger_kind": "BarEvent", "input_field": "price",
                     "output_stream": f"factor.{instance_id.replace('.', '_')}", "output_kind": "FactorEvent",
                     "output_field": "value"},
        "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
               "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}},
    }
    stream = {"name": f"factor.{instance_id.replace('.', '_')}", "schema": "Factor", "payloadSemantics": "snapshot",
              "partitionKey": "symbol", "backpressure": "block", "capacity": 4096}
    return body, stream


def test_meta_config_change_accepts_newly_declared_stream(tmp_path):
    from v2.runtime.spawn import spawn
    from v2.workbench import Workbench, hot_sync

    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg); shutil.copytree(CONFIG.parent / "artifacts", art)
    rt = spawn(clock=time.time, config_dir=cfg, artifacts_dir=art)
    engine, meta = rt["engine"], rt["meta"]
    wb = Workbench(cfg, art, meta=meta, runtime=rt)
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", rt["config"], time.time()))
    engine.tick(); engine.deliver()
    assert meta.state["被拦配置"] == []

    body, stream = _new_body()
    assert wb.put_body({"body": body, "streams": [stream], "apply": True}).get("ok") is True
    assert wb.publish_body(body["id"], approvals=["human:test"]).get("ok") is True
    assert hot_sync(rt).get("ok") is True
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", rt["config"], time.time()))
    for _ in range(3):
        engine.tick(); engine.deliver()

    assert meta.state["被拦配置"] == [], f"new stream must not be rejected: {meta.state['被拦配置']}"
    assert any(b.get("id") == body["id"] for b in (meta.state["配置库"].get("bodies") or []))
    boundary = meta.boundary_state()
    assert body["id"] in (boundary.get("body") or {}).get("visible", [])
    assert (boundary.get("body") or {}).get("blocked") == []
    assert (boundary.get("canvas") or {}).get("bodies") == 18


def test_backpressure_deliver_records_op_and_event_traces(tmp_path):
    from v2.runtime.spawn import spawn

    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg); shutil.copytree(CONFIG.parent / "artifacts", art)
    rt = spawn(clock=time.time, config_dir=cfg, artifacts_dir=art)
    engine = rt["engine"]
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", rt["config"], time.time()))
    deadline = time.time() + 2.0
    while time.time() < deadline and not engine.op_trace:
        engine.tick(); engine.deliver(); time.sleep(0.01)
    assert engine.op_trace, "BackpressureEngine.deliver must record operator trace"
    assert engine.event_trace, "BackpressureEngine.deliver must record event trace"
    first = engine.op_trace[0]
    assert {"body", "kind", "elapsed_ms", "state_before", "state_after"} <= set(first)


def test_terminal_server_entot_reads_real_display_state(tmp_path):
    from v2.terminal.server import ExportSink, TerminalServer

    class FakeTerminal:
        state = {"frames": 3, "last_digest": "abc123", "runtime": {"counters": {"x": {"in": 1, "out": 0}},
                                                                   "op_trace": [], "event_trace": [], "states": {}},
                 "generated": [], "problems": [], "tests": []}

    port = _free_port()
    srv = TerminalServer(ExportSink(), port=port, terminal=FakeTerminal()).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/debug/entot", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
        assert data["ok"] is True
        assert data["E"]["frames"] == 3
        assert data["E"]["last_digest"] == "abc123"
        assert data["N"]["engine"] == {"x": {"in": 1, "out": 0}}
    finally:
        srv.stop()