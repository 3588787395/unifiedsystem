"""P3：声明式入口 spawn_program 从配置目录启动真实引擎，不依赖旧生成 Python/业务算子。"""
from __future__ import annotations

from pathlib import Path

import yaml

from v2.runtime.program_spawn import run_until_idle, spawn_program


def _write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_spawn_program_from_config_dir_real_engine(tmp_path):
    _write(tmp_path / "project.yaml", {"name": "neutral"})
    _write(tmp_path / "streams" / "in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot"})
    _write(tmp_path / "streams" / "out.yaml", {"name": "out", "schema": "SampleOut", "payloadSemantics": "snapshot"})
    _write(tmp_path / "bodies" / "guard" / "body.yaml", {
        "id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Guard"}})
    clock = [0.0]
    rt = spawn_program(config_dir=tmp_path, clock=lambda: clock[0])
    eng = rt["engine"]
    assert rt["plan"].plan_hash and list(rt["bodies"]) == ["guard"]
    seen = []
    class Sink:
        id = "sink"; version = "1.0.0"; state = {}; handles_own_transitions = True
        def fn(self, body, event, engine):
            seen.append(event); return self.state, []
    eng.add_body(Sink()); eng.bus.subscribe("sink", "out")
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 4}, 0.0))
    rounds = run_until_idle(rt, tick=False)
    assert rounds >= 1 and eng.bodies["guard"].state["L"]["count"] == 4
    assert len(seen) == 1 and seen[0]["payload"] == {"count": 4, "total": 4}
