"""P2：配置目录 → load_config → compile_plan → ProgramLibrary → install_plan → 真实引擎执行。"""
from __future__ import annotations

from pathlib import Path

import yaml

from v2.core.compiler import compile_plan
from v2.core.program_runtime import install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.meta.config_loader import load_config, stream_contracts
from v2.resources.program_loader import ProgramLibrary

PROGRAM_DIR = Path(__file__).resolve().parents[2] / "resources" / "programs"


def _write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_config_tree_directory_end_to_end_runs_real_engine(tmp_path):
    _write(tmp_path / "project.yaml", {"name": "neutral-window-demo"})
    _write(tmp_path / "streams" / "in.yaml", {
        "name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(tmp_path / "streams" / "out.yaml", {
        "name": "out", "schema": "SampleOut", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(tmp_path / "bodies" / "guard.root" / "body.yaml", {
        "id": "guard.root", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 5}, "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Window Guard"},
    })
    _write(tmp_path / "bodies" / "guard.root" / "children" / "folded.leaf" / "body.yaml", {
        "id": "folded.leaf", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 9}, "produce": [{"stream": "out", "payload": "snapshot"}],
        "ui": {"title": "Folded Leaf"},
    })
    cfg = load_config(tmp_path)
    contracts = stream_contracts(cfg)
    plan = compile_plan(cfg["bodies"], streams=contracts)
    assert [u["id"] for u in plan.units] == ["guard.root"]
    assert "folded.leaf" in plan.units[0]["folded_children"]
    clock = [0.0]
    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
    lib = ProgramLibrary(PROGRAM_DIR)
    bodies = install_plan(eng, plan, lib, streams=contracts)
    root = bodies["guard.root"]
    assert "folded.leaf" in root.children
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 2}, clock[0]))
    eng.deliver()
    assert root.state["L"]["count"] == 2
    out = eng.bus.streams["out"].drain()
    assert len(out) == 1 and out[0]["payload"] == {"count": 2, "total": 2}
    snap = eng.snapshot()
    assert [s["body_id"] for s in snap] == ["guard.root"]
    # 折叠子体只在父 C 槽，不注册为独立快照/引擎单元
    assert "folded.leaf" not in eng.bodies
