"""P2/P3：11 模块开关零成本关闭（配置拒绝矛盾、计划不生成条目、快照槽不生成）。"""
from __future__ import annotations

import pytest

from v2.core.compiler import CompileError, MODULE_KEYS, compile_plan
from v2.core.program_runtime import install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.resources.program_loader import ProgramLibrary
from pathlib import Path

PROGRAM_DIR = Path(__file__).resolve().parents[2] / "resources" / "programs"
STREAMS = {
    "in": {"schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
    "out": {"schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
}


def _def(**modules):
    base = {"id": "m.body", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 3},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "M"}}
    if modules:
        base["modules"] = modules
    return base


def test_default_modules_all_on_and_disabled_omit_plan_entries():
    plan = compile_plan([_def()], streams=STREAMS)
    mods = plan.units[0]["definition"]["modules"]
    assert list(mods) == list(MODULE_KEYS) and all(mods.values())
    assert [s["body_id"] for s in plan.subscriptions] == ["m.body"]
    off = compile_plan([{"id": "m.off", "fn": "operator.window_guard", "version": "1.0.0",
                         "params": {"limit": 3}, "ui": {"title": "Off"},
                         "modules": {"subscribe": False, "produce": False, "timer": False,
                                     "children": False}}], streams=STREAMS)
    assert off.units[0]["definition"]["modules"]["subscribe"] is False
    assert list(off.subscriptions) == [] and list(off.timers) == []
    assert off.units[0]["effective_produce"] == []


def test_disabled_module_with_declared_content_rejected():
    body = _def(subscribe=False)
    with pytest.raises(CompileError) as ei:
        compile_plan([body], streams=STREAMS)
    assert ei.value.code == "CMP-MOD-01"
    with pytest.raises(CompileError) as ei2:
        compile_plan([{**_def(), "modules": {"children": False}, "children": [{"id": "c", "fn": "operator.window_guard", "ui": {"title": "c"}}]}], streams=STREAMS)
    assert ei2.value.code == "CMP-MOD-01"
    with pytest.raises(CompileError) as ei3:
        compile_plan([{**_def(), "modules": {"no_such": True}}], streams=STREAMS)
    assert ei3.value.code == "CMP-MOD-01"
    with pytest.raises(CompileError) as ei4:
        compile_plan([{**_def(), "modules": {"subscribe": "no"}}], streams=STREAMS)
    assert ei4.value.code == "CMP-MOD-01"


def test_snapshot_module_off_has_zero_snapshot_slots_and_restore_skips():
    lib = ProgramLibrary(PROGRAM_DIR)
    body_off = {"id": "no.snap", "fn": "operator.window_guard", "version": "1.0.0",
                "params": {"limit": 3}, "subscribe": [{"stream": "in", "backpressure": "block"}],
                "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "NoSnap"},
                "modules": {"snapshot": False}}
    plan = compile_plan([body_off], streams=STREAMS)
    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
    install_plan(eng, plan, lib, streams=STREAMS)
    assert eng.snapshot() == []
    assert eng.snapshots.ids() == []
    assert eng.restore() == {}
