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


# ---------------------------------------------------------------- M6–M11 可观察零成本
def test_m6_migration_off_rejects_and_strips_migration():
    base = {"id": "mig.body", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
            "ui": {"title": "Mig"}}
    bad = {**base, "modules": {"migration": False}, "state": {"schema": "S", "version": "1.0.0",
           "migration": {"from": "0.9.0", "map": {}}}}
    with pytest.raises(CompileError) as ei:
        compile_plan([bad], streams=STREAMS)
    assert ei.value.code == "CMP-MOD-01"
    ok = compile_plan([{**base, "modules": {"migration": False},
                        "state": {"schema": "S", "version": "1.0.0"}}], streams=STREAMS)
    assert ok.units[0]["definition"]["modules"]["migration"] is False
    assert "migration" not in (ok.units[0]["definition"]["state"] or {})


def test_m7_observe_off_produces_no_counters_or_traces(tmp_path):
    from v2.meta.program_meta import ProgramMeta
    import yaml as _y
    def w(p, d):
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(_y.safe_dump(d, allow_unicode=True), encoding="utf-8")
    cfg = tmp_path / "cfg"
    w(cfg / "streams" / "in.yaml", {"name": "in", "schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0"})
    w(cfg / "streams" / "out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    w(cfg / "bodies" / "quiet" / "body.yaml", {
        "id": "quiet", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Quiet"},
        "modules": {"observe": False},
    })
    meta = ProgramMeta(cfg, programs_dir=PROGRAM_DIR)
    assert meta.validate()["ok"]
    lib = ProgramLibrary(PROGRAM_DIR)
    plan = meta.validate()["plan"]
    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
    install_plan(eng, plan, lib, streams=STREAMS)
    env = eng._envelope("Event", "sample", "tester", {"value": 2}, 0.0)
    eng.publish("in", env)
    from v2.engine.engine import dispatch
    dispatch(eng, tick=False)
    assert "quiet" not in eng.counters
    assert eng.op_trace == [] and eng.deliveries == []
    # 统一体仍被执行并产出事件（观测关闭不切断执行链）
    assert eng.bodies["quiet"].state["L"]["count"] >= 1
    assert eng.bus.delivered >= 1


def test_m8_m9_ui_and_view_off_not_compiled_into_workbench_views(tmp_path):
    from v2.tools.program_workbench_app import WorkbenchSession
    from v2.meta.program_meta import ProgramMeta
    import yaml as _y
    def w(p, d):
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(_y.safe_dump(d, allow_unicode=True), encoding="utf-8")
    cfg = tmp_path / "cfg"
    w(cfg / "streams" / "in.yaml", {"name": "in", "schema": "In", "payloadSemantics": "snapshot", "version": "1.0.0"})
    w(cfg / "streams" / "out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    body = {"id": "shown", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 5},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Shown"}}
    w(cfg / "bodies" / "shown" / "body.yaml", body)
    # ui 关闭但声明 ui → 编译拒绝
    with pytest.raises(CompileError) as ei:
        compile_plan([{**body, "modules": {"ui": False}}], streams=STREAMS)
    assert ei.value.code == "CMP-MOD-01"
    # 无 ui 时 ui 模块关闭：计划 ui=None，清单 unit.ui=None
    plan = compile_plan([{"id": "headless", "fn": "operator.window_guard", "version": "1.0.0",
                          "params": {"limit": 5}, "modules": {"ui": False}}], streams=STREAMS)
    assert plan.units[0]["definition"]["ui"] is None
    # ui/view 关闭的统一体不进入工作台画布/运行视图
    w(cfg / "bodies" / "hidden_ui" / "body.yaml", {
        "id": "hidden_ui", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "modules": {"ui": False, "view": False},
    })
    w(cfg / "bodies" / "hidden_view" / "body.yaml", {
        "id": "hidden_view", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 5},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "HiddenView"},
        "modules": {"view": False},
    })
    meta = ProgramMeta(cfg, programs_dir=PROGRAM_DIR)
    assert meta.validate()["ok"]
    manifest = meta.generate()["manifest"]
    assert manifest["views"] == ["shown"]
    assert {u["id"]: u["ui"] for u in manifest["units"]}["hidden_ui"] is None
    sess = WorkbenchSession(cfg, PROGRAM_DIR)
    st = sess.state()
    assert [b["id"] for b in st["canvas_bodies"]] == ["shown"]
    assert st["runtime_view_bodies"] == ["shown"]
    run = sess.run({"value": 3})
    assert run["ok"]
    assert "shown" in run["state"]["runtime"]["states"]
    for hidden_id in ("hidden_ui", "hidden_view"):
        assert hidden_id not in run["state"]["runtime"]["states"]
        assert hidden_id not in run["state"]["runtime"]["counters"]


def test_m10_m11_persist_off_skips_snapshots_and_control_off_ignores_control_event(tmp_path):
    from v2.resources.program_loader import load_program_resource
    import yaml as _y
    prog_dir = tmp_path / "programs"
    prog_dir.mkdir()
    probe = {
        "key": "operator.control_probe", "kind": "OperatorResource", "version": "1.0.0",
        "provides": ["out"], "requires": ["engine.to_bus"], "selfTest": [],
        "describe": "control event probe",
        "program": {"version": 1, "paramSchema": {}, "stateSchema": {"L": {"n": {"type": "int", "default": 0}}},
                    "handlers": [{"when": {"stream": "engine.to_bus", "kind": "ControlEvent"},
                                  "do": [{"op": "inc", "path": "L.n"},
                                         {"op": "emit", "stream": "out", "kind": "ack", "payload": {"dict": {}}}]}],
                    "timers": []},
    }
    (prog_dir / "control_probe.yaml").write_text(_y.safe_dump(probe, allow_unicode=True), encoding="utf-8")
    lib = ProgramLibrary(prog_dir)
    streams = {**STREAMS, "out": {"schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
               "engine.to_bus": {"schema": "Event", "payloadSemantics": "command", "version": "1.0.0", "backpressure": "block"}}
    # M10 persist off：不占快照树节点
    pbody = {"id": "mem.only", "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 3},
             "subscribe": [{"stream": "in", "backpressure": "block"}],
             "produce": [{"stream": "out", "payload": "snapshot"}],
             "ui": {"title": "Mem"}, "modules": {"persist": False}}
    pplan = compile_plan([pbody], streams=streams)
    peng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
    install_plan(peng, pplan, ProgramLibrary(PROGRAM_DIR), streams=streams)
    assert peng.snapshot() == [] and peng.snapshots.ids() == [] and peng.restore() == {}
    # M11 control off：ControlEvent 不改变状态、不产出
    for flag, expect_n in ((False, 0), (True, 1)):
        cbody = {"id": "ctl", "fn": "operator.control_probe", "version": "1.0.0",
                 "subscribe": [{"stream": "engine.to_bus", "backpressure": "block"}],
                 "produce": [{"stream": "out", "payload": "snapshot"}],
                 "ui": {"title": "Ctl"}, "modules": {"control": flag}}
        plan = compile_plan([cbody], streams=streams)
        eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
        install_plan(eng, plan, lib, streams=streams)
        env = eng._envelope("Control", "ControlEvent", "ctl", {"action": "enable"}, 0.0)
        eng.publish("engine.to_bus", env)
        from v2.engine.engine import dispatch
        dispatch(eng, tick=False)
        assert eng.bodies["ctl"].state["L"]["n"] == expect_n
        acks = [d for d in eng.deliveries if d.get("stream") == "out"]
        assert (len(acks) == 0) if flag is False else (len(acks) == 1)
