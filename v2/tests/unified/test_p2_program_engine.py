"""P2：ExecutionPlan + ProgramLibrary 装到真实引擎后的执行/背压/定时/快照闭环。"""
from __future__ import annotations

from pathlib import Path

import pytest

from v2.core.compiler import compile_plan
from v2.core.program_runtime import ProgramRuntimeError, build_program_bodies, install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.resources.program_loader import ProgramLibrary

PROGRAM_DIR = Path(__file__).resolve().parents[2] / "resources" / "programs"
STREAMS = {
    "in": {"schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
    "out": {"schema": "SampleOut", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
    "tick": {"schema": "Tick", "payloadSemantics": "snapshot", "version": "1.0.0", "backpressure": "block"},
}


def _engine(now=0.0):
    clock = [float(now)]
    e = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
    return e, clock


def _def(extra=None):
    d = {"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
         "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
         "produce": [{"stream": "out", "payload": "snapshot"}],
         "ui": {"title": "Guard"}}
    if extra:
        d.update(extra)
    return d


def test_install_and_run_real_event_loop_updates_state_and_publishes_out():
    lib = ProgramLibrary(PROGRAM_DIR)
    plan = compile_plan(_def(), streams=STREAMS)
    eng, clock = _engine()
    bodies = install_plan(eng, plan, lib, streams=STREAMS)
    assert list(bodies) == ["guard"] and "guard" in eng.bodies
    assert eng.bus.declared("in") and eng.bus.declared("out")
    assert eng.bus.subscribers("in") == ["guard"]
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 1}, clock[0]))
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 2}, clock[0]))
    eng.deliver()
    assert bodies["guard"].state["L"]["count"] == 3
    assert bodies["guard"].state["L"]["window"] == [1, 2]
    assert bodies["guard"].state["S"]["emitted"] == 2
    # out 流里产生两条事件，kind/payload 正确
    out_events = eng.bus.streams["out"].drain()
    assert len(out_events) == 2
    assert out_events[1]["payload"] == {"count": 3, "total": 3}
    assert out_events[1]["kind"] == "sample"


def test_guard_rejection_keeps_state_and_emits_problem_event():
    lib = ProgramLibrary(PROGRAM_DIR)
    eng, clock = _engine()
    install_plan(eng, compile_plan(_def(), streams=STREAMS), lib, streams=STREAMS)
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 10}, clock[0]))
    eng.deliver()
    body = eng.bodies["guard"]
    assert body.state["L"]["count"] == 0
    assert body.state["L"]["window"] == []
    assert eng.bus.declared("engine.problems"), "问题事件应走声明流，不能静默丢弃"
    problems = eng.bus.streams["engine.problems"].drain()
    assert len(problems) == 1 and problems[0]["kind"] == "ProblemEvent"
    assert problems[0]["payload"]["code"] == "DYN-GUARD-01"
    # out 无输出
    assert len(eng.bus.streams["out"].buffer) == 0


def test_snapshot_and_restore_roundtrip_uses_bytes_and_preserves_version():
    lib = ProgramLibrary(PROGRAM_DIR)
    eng, clock = _engine()
    install_plan(eng, compile_plan(_def(), streams=STREAMS), lib, streams=STREAMS)
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 4}, clock[0]))
    eng.deliver()
    before = eng.bodies["guard"].state
    snap = eng.snapshot()
    assert snap[0]["body_id"] == "guard" and snap[0]["version"] == "1.0.0"
    eng.bodies["guard"].state = type(before)()
    restored = eng.restore()
    assert restored["guard"]["L"]["window"] == [4]
    assert eng.bodies["guard"].state["L"] == {"count": 4, "window": [4], "_machines": {}} or eng.bodies["guard"].state["L"]["count"] == 4


def test_install_is_all_or_nothing_on_bad_stream_contract_or_duplicate():
    lib = ProgramLibrary(PROGRAM_DIR)
    plan = compile_plan(_def(), streams=STREAMS)
    eng, _ = _engine()
    with pytest.raises(ProgramRuntimeError, match="未提供流契约"):
        install_plan(eng, plan, lib, streams={"in": STREAMS["in"]})  # out 缺契约
    assert eng.bodies == {} and not eng.bus.declared("in")
    eng2, _ = _engine()
    eng2.add_body(type("B", (), {"id": "guard", "state": {}})())
    with pytest.raises(ProgramRuntimeError, match="已存在统一体"):
        install_plan(eng2, compile_plan(_def(), streams=STREAMS), lib, streams=STREAMS)


def test_timer_spec_installed_and_tick_routes_timer_event_to_program():
    lib = ProgramLibrary(PROGRAM_DIR)
    streams = dict(STREAMS)
    streams["engine.to_bus"] = {"schema": "Event", "payloadSemantics": "command", "version": "1.0.0",
                                "backpressure": "block"}
    d = _def({"subscribe": [{"stream": "in"},
                            {"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}}],
              "timer": [{"kind": "sample", "interval": 5, "end_time": "inf"}]})
    eng, clock = _engine(now=100.0)
    install_plan(eng, compile_plan(d, streams=streams), lib, streams=streams)
    assert eng.timer.size() == 1 and eng.timer.earliest() == 105.0
    assert "guard" in eng.bus.subscribers("engine.to_bus")
    clock[0] = 105.0
    eng.tick()
    assert eng.timer.fired == 1 and eng.timer.earliest() == 110.0
    assert len(eng.bus.streams["engine.to_bus"].buffer) == 1
    eng.deliver()
    assert len(eng.bus.streams["engine.to_bus"].buffer) == 0
    assert eng.counters["guard"]["in"] == 1
    # 没有匹配的 program timers 声明时（window_guard timers=[]），不产生状态/输出变化
    assert eng.bodies["guard"].state["L"]["count"] == 0


def test_apply_plan_switches_atomically_and_rolls_back_on_failure():
    from v2.core.program_runtime import apply_plan
    lib = ProgramLibrary(PROGRAM_DIR)
    streams = dict(STREAMS)
    eng, clock = _engine()
    p1 = compile_plan(_def(), streams=streams)
    install_plan(eng, p1, lib, streams=streams)
    hash1, version1 = eng.installed_plan_hash, eng.graph_version
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 4}, clock[0]))
    eng.deliver()
    # 新计划只改 params：同 id/同资源版本/同状态 schema → 保留旧六槽状态，graph_version 原子 +1
    old_before = eng.bodies["guard"]
    p2 = compile_plan(_def({"params": {"limit": 5}}), streams=streams, graph_version=2)
    bodies2 = apply_plan(eng, p2, lib, streams=streams, reason="change-limit")
    assert eng.graph_version == version1 + 1
    assert eng.installed_plan_hash == p2.plan_hash != hash1
    assert bodies2["guard"].definition["params"] == {"limit": 5}
    # 同 id/同资源版本/同状态 schema：保留旧六槽状态并记录在切换审计元数据
    assert bodies2["guard"].state["L"]["count"] == old_before.state["L"]["count"]
    assert eng.last_plan_switch["carried_state"] == ["guard"]
    assert eng.bus.subscribers("in") == ["guard"]
    # 失败切换：新计划引用未声明且无契约的新流 → 原 bodies/plan/hash/version/订阅 完全保留
    old_body = eng.bodies["guard"]
    extra = dict(streams); extra["new_in"] = {"schema": "N", "payloadSemantics": "snapshot"}
    bad_plan = compile_plan(_def({"id": "guard2", "subscribe": [{"stream": "new_in"}]}), streams=extra)
    with pytest.raises(ProgramRuntimeError, match="未提供流契约"):
        apply_plan(eng, bad_plan, lib, streams={})
    assert eng.bodies == {"guard": old_body}
    assert eng.installed_plan_hash == p2.plan_hash and eng.graph_version == version1 + 1
    assert eng.bus.subscribers("in") == ["guard"] and "guard2" not in eng.bodies


def test_engine_source_has_no_business_dispatch_or_state_parse():
    """引擎只做五件事：源码不得出现按 kind 业务分派、state schema 解析、渲染或观测业务实现。"""
    from pathlib import Path
    src = Path("v2/engine/engine.py").read_text(encoding="utf-8")
    for forbidden in ("if kind", "event.get('kind')", "apply_transition", "check_transition", "state.schema",
                      "record_op", "record_publish", "RENDER_STREAM", "observer.transition", "body.fn(body",
                      "setattr(Engine", "render_" + "frames"):
        assert forbidden not in src, forbidden
    for rel in ("v2/core/observer.py", "v2/core/engine_ops.py"):
        core_src = Path(rel).read_text(encoding="utf-8")
        assert "apply_transition" not in core_src and "check_transition" not in core_src
        assert "state.schema" not in core_src and "def transition" not in core_src
    # 真实事件循环不依赖业务角色
    from v2.engine.bus import Bus
    from v2.engine.snapshot import SnapshotStore
    from v2.engine.timer import TimerHeap
    from v2.engine.engine import Engine
    bus = Bus()
    bus.declare({"name": "engine.to_bus", "schema": "X", "payloadSemantics": "snapshot", "capacity": 8, "backpressure": "block"})
    eng = Engine(bus, TimerHeap(), SnapshotStore(), lambda: 0.0)
    assert eng.publish("engine.to_bus", eng._envelope("Timer", "TimerEvent", "x", {}, 0.0)) == "ok"
    assert eng.deliver() == 0 and eng.loop_count == 0


def test_engine_rejects_legacy_three_arg_fn_and_does_not_enforce_state_machine():
    """P0 边界：fn 必须 (state, events)；引擎不解析/判定 state schema。"""
    from v2.engine.bus import Bus
    from v2.engine.snapshot import SnapshotStore
    from v2.engine.timer import TimerHeap
    from v2.engine.engine import Engine

    bus = Bus()
    bus.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot"})
    eng = Engine(bus, TimerHeap(), SnapshotStore(), lambda: 0.0)
    called = []

    class Legacy:
        id = "legacy"; version = "1.0.0"; state = {}
        def fn(self, body, event, engine):
            called.append(engine); return self.state, []

    eng.add_body(Legacy()); eng.bus.subscribe("legacy", "in")
    eng.publish("in", eng._envelope("Event", "tick", "t", {}, 0.0))
    with pytest.raises(TypeError, match=r"fn 签名必须为 fn\(state, events\)"):
        eng.deliver()
    assert called == []

    eng2 = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
    eng2.bus.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot"})

    class RawState:
        id = "raw"; version = "1.0.0"; state = {"n": 0}
        definition = {"state": {"schema": {"states": ["a", "b"],
                                            "transitions": [{"from": "a", "event": "tick", "to": "b"}]}}}
        def fn(self, state, events):
            state["n"] = 99  # 任意变更：必须由统一体自己负责，引擎不调用状态机拒绝
            return state, []

    eng2.add_body(RawState()); eng2.bus.subscribe("raw", "in")
    eng2.publish("in", eng2._envelope("Event", "tick", "t", {}, 0.0))
    assert eng2.deliver() == 1
    assert eng2.bodies["raw"].state["n"] == 99
