"""R98: MetaBody truly subscribes to and consumes ControlEvent from engine.to_bus (v7.0 L79 / cat=Ctrl)."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from v2.runtime.spawn import spawn
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parent.parent


def _fresh(tmp_path: Path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    rt = spawn(clock=lambda: 100.0, config_dir=cfg, artifacts_dir=art)
    return cfg, art, rt


def test_meta_self_subscribes_and_consumes_real_control_events(tmp_path):
    cfg, art, rt = _fresh(tmp_path)
    engine, meta = rt["engine"], rt["meta"]
    assert "meta.self" in engine.bus.subscribers("engine.to_bus"), "meta.self must subscribe engine.to_bus for ControlEvent"
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit", meta=rt["meta"], runtime=rt)
    before = dict(engine.counters.get("meta.self") or {})

    d = wb.control({"action": "disable", "id": "factor_calc", "reason": "r98 meta subscribe"})
    assert d["ok"] and d["enabled"] is False
    engine.deliver()
    ctl = meta.state["运行"]["control"]["factor_calc"]
    assert ctl["enabled"] is False and ctl["last_action"] == "disable"
    assert ctl["last_reason"] == "r98 meta subscribe"
    assert any(h["action"] == "disable" for h in ctl["history"])
    ring = meta.state["最近事件"]["factor_calc"]
    assert any(e["kind"] == "ControlEvent" and e["action"] == "disable" and e["category"] == "Control" for e in ring)

    # RuntimeSample arrives afterwards and replaces state["运行"]; control projection must be preserved.
    engine.publish("engine.runtime", engine._envelope("Event", "RuntimeSample", "runtime",
                                                     {"counters": {}, "states": {}, "timer": {}}, engine.clock()))
    engine.deliver()
    assert meta.state["运行"]["control"]["factor_calc"]["enabled"] is False

    h = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": 3}, "reason": "r98 meta hot"})
    assert h["ok"] and h["applied"] is True
    engine.deliver()
    ctl = meta.state["运行"]["control"]["factor_calc"]
    assert ctl["last_action"] == "hot_update" and ctl["params"]["window"] == 3
    assert ctl["applied"] is True and ctl["timer_applied"] is False
    assert any(e["action"] == "hot_update" for e in ctl["history"])

    e = wb.control({"action": "enable", "id": "factor_calc", "reason": "r98 meta enable"})
    assert e["ok"] and e["enabled"] is True
    engine.deliver()
    ctl = meta.state["运行"]["control"]["factor_calc"]
    assert ctl["enabled"] is True and ctl["last_action"] == "enable"
    after = dict(engine.counters.get("meta.self") or {})
    assert int(after.get("in", 0)) >= int(before.get("in", 0)) + 4, "meta.self must really receive ControlEvent/RuntimeSample events"


def test_r98_meta_control_contract_in_seed_and_config():
    seed = (ROOT / "seeds" / "meta.json").read_text(encoding="utf-8")
    cfg = (ROOT / "config" / "bodies" / "meta.self" / "body.yaml").read_text(encoding="utf-8")
    body = (ROOT / "meta" / "meta_body.py").read_text(encoding="utf-8")
    vis = (ROOT / "ui" / "runtime_visual.py").read_text(encoding="utf-8")
    assert '"stream": "engine.to_bus"' in seed
    assert "stream: engine.to_bus" in cfg
    assert 'elif kind == "ControlEvent":' in body
    assert "runtime_viz.consume_control_event(self.state, event)" in body
    assert 'def consume_control_event(state: dict, event: dict) -> None:' in vis
    assert 'controls.setdefault(target, {"enabled": True, "history": []})' in vis
    assert 'if str(pay.get("body_id") or event.get("subject") or "") == "meta.self"' in vis
    assert "def merge_runtime_sample" in vis