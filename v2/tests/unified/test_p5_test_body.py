"""P5：测试统一体同引擎运行，L1–L5/12 类事件结果，失败产出 ProblemEvent，删除测试体目标仍运行。"""
from __future__ import annotations

from pathlib import Path

import pytest

from v2.core.compiler import compile_plan
from v2.core.program_runtime import install_plan
from v2.engine.bus import Bus
from v2.engine.engine import Engine, dispatch
from v2.engine.snapshot import SnapshotStore
from v2.engine.timer import TimerHeap
from v2.resources.program_loader import ProgramLibrary
from v2.runtime.test_body import TEST_CLASSES, TEST_CLASS_RESULT, TEST_LAYERS, TestBody

PROGRAM_DIR = Path(__file__).resolve().parents[2] / "resources" / "programs"
STREAMS = {
    "in": {"schema": "Sample", "payloadSemantics": "snapshot"},
    "out": {"schema": "SampleOut", "payloadSemantics": "snapshot"},
    "test.commands": {"schema": "TestCommand", "payloadSemantics": "command"},
    "test.results": {"schema": "TestResult", "payloadSemantics": "snapshot"},
    "engine.problems": {"schema": "ProblemEvent", "payloadSemantics": "command"},
}


def _runtime():
    lib = ProgramLibrary(PROGRAM_DIR)
    defn = {"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
            "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
            "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": True}}
    plan = compile_plan(defn, streams=STREAMS)
    clock = [0.0]
    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
    install_plan(eng, plan, lib, streams=STREAMS)
    for name in ("test.commands", "test.results"):
        if not eng.bus.declared(name):
            eng.bus.declare({"name": name, "schema": "X", "payloadSemantics":
                             "command" if name == "test.commands" else "snapshot"})
    return eng, clock


def _attach(eng, tb, *, subscribe_target=True):
    eng.add_body(tb)
    for stream in ("test.commands", "test.results", "state.snapshots"):
        if not eng.bus.declared(stream):
            eng.bus.declare({"name": stream, "schema": "X", "payloadSemantics": "snapshot"})
    eng.bus.subscribe(tb.id, "test.commands")
    if subscribe_target:
        eng.bus.subscribe(tb.id, tb.target_output_stream)


def test_l1_blackbox_and_l3_injection_and_whitebox_and_replay_and_deletion():
    eng, clock = _runtime()
    cases = [
        # L3 注入 -> L1 黑盒观察输出（payload 子集匹配）
        {"id": "c1", "test_class": "integration", "description": "注入 2 并观察 out",
         "inject_stream": "in", "inject_kind": "sample", "inject_payload": {"value": 2},
         "expect_event": {"kind": "sample", "payload": {"count": 2, "total": 2}}},
        # L4 白盒 state 检查
        {"id": "c2", "test_class": "snapshot", "description": "白盒检查 L 槽",
         "whitebox_expect": {"path": "L.count", "equals": 2}},
        # L5 时间旅行：快照字节往返
        {"id": "c3", "test_class": "replay", "description": "快照字节往返", "check": "replay_bytes"},
        # L1 删除检验：目标存在时 check target_absent 预期失败（用于验证负向）
        {"id": "c4", "test_class": "deletion", "description": "删除检验：目标存在应失败",
         "check": "target_absent"},
    ]
    tb = TestBody("guard", "integration", cases=cases, target_output_stream="out",
                  inject_stream="in", result_stream="test.results")
    _attach(eng, tb)
    collected = []
    class Collector:
        id = "collector"; version = "1.0.0"; state = {}
        def fn(self, state, events):
            collected.extend(events); return state, []
    eng.add_body(Collector())
    eng.bus.subscribe("collector", "test.results")
    eng.bus.subscribe("collector", "engine.problems")
    eng.publish("test.commands", eng._envelope("Command", "RunTests", "tester", {}, clock[0]))
    dispatch(eng, max_rounds=20, tick=False)
    results = {r["case_id"]: r for r in tb.state["results"]}
    assert results["c1"]["passed"] is True and results["c1"]["result_kind"] == "IntegrationResult"
    assert results["c2"]["passed"] is True and results["c2"]["layer"] == "L4"
    assert results["c3"]["passed"] is True and results["c3"]["result_kind"] == "ReplayResult"
    assert results["c4"]["passed"] is False and results["c4"]["result_kind"] == "DeletionResult"
    # 真实事件流：TestResultEvent + ReportEvent + ProblemEvent（由同引擎 Collector 真实订阅接收）
    res_events = [e for e in collected if (e.get("meta") or {}).get("stream") == "test.results"]
    kinds = [e["kind"] for e in res_events]
    assert kinds.count("TestResultEvent") == 4 and kinds.count("ReportEvent") == 1
    report = [e for e in res_events if e["kind"] == "ReportEvent"][0]["payload"]
    assert report["total"] == 4 and report["passed"] == 3 and report["failed"] == 1
    probs = [e for e in collected if e.get("kind") == "ProblemEvent"]
    assert any(p["payload"].get("code") == "TEST-FAIL-01" and p["payload"].get("case_id") == "c4" for p in probs)
    # 覆盖率覆盖层/类
    assert tb.state["coverage"]["layers"]["L3"] >= 1 and tb.state["coverage"]["layers"]["L5"] >= 1
    assert set(TEST_LAYERS) <= set(tb.state["coverage"]["layers"])


def test_test_body_removal_does_not_affect_target_execution():
    eng, clock = _runtime()
    tb = TestBody("guard", "contract", cases=[{"id": "c1", "whitebox_expect": {"path": "L.count", "equals": 0}}])
    _attach(eng, tb)
    eng.publish("test.commands", eng._envelope("Command", "RunTests", "tester", {}, clock[0]))
    dispatch(eng, max_rounds=10, tick=False)
    assert tb.state["results"][0]["passed"] is True
    from v2.engine.engine import remove_body
    assert remove_body(eng, tb.id) is True
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 3}, clock[0]))
    dispatch(eng, max_rounds=10, tick=False)
    assert eng.bodies["guard"].state["L"]["count"] == 3


def test_snapshot_restore_test_body_state_and_meta_test_observes_test_results():
    eng, clock = _runtime()
    cases = [{"id": "c1", "inject_stream": "in", "inject_kind": "sample", "inject_payload": {"value": 1},
              "expect_event": {"kind": "sample", "payload": {"count": 1}}}]
    tb = TestBody("guard", "contract", cases=cases, target_output_stream="out", inject_stream="in")
    _attach(eng, tb)
    # 元测试统一体：订阅 test.results，观察被测测试统一体的 TestResultEvent 产出
    meta_tb = TestBody(tb.id, "mutation", target_output_stream="test.results", result_stream="meta.test.results",
                        cases=[{"id": "m1", "test_class": "mutation", "description": "观察 TestResultEvent",
                                "expect_event": {"kind": "TestResultEvent", "payload": {"passed": True}}}])
    eng.add_body(meta_tb)
    eng.bus.declare({"name": "meta.test.results", "schema": "X", "payloadSemantics": "snapshot"})
    eng.bus.subscribe(meta_tb.id, "test.commands")
    eng.bus.subscribe(meta_tb.id, "test.results")
    eng.publish("test.commands", eng._envelope("Command", "RunTests", "tester", {}, clock[0]))
    dispatch(eng, max_rounds=20, tick=False)
    assert tb.state["results"][0]["passed"] is True
    assert meta_tb.state["results"] and meta_tb.state["results"][0]["passed"] is True
    # TestBody 快照字节 round-trip
    raw = tb.snapshot_bytes()
    assert set(tb.preview_restore_bytes(raw)) == {"cases", "results", "history", "coverage"}
    tb.destroy()
    assert tb.restore_bytes(raw)["results"][0]["passed"] is True


def test_all_twelve_test_classes_have_declared_result_kinds():
    assert len(TEST_CLASSES) == 12 and set(TEST_CLASS_RESULT) == set(TEST_CLASSES)
    with pytest.raises(ValueError):
        TestBody("guard", "unknown-class", cases=[])


def test_missing_six_test_classes_execute_real_behavior_cases():
    """P1-3：六类测试走各自语义断言（不变量/定时序列/性能阈值/一致性/镜像/模糊），并验证负向失败。"""
    cases_by_cls = {
        "property": {
            "id": "c1", "test_class": "property", "inject_stream": "in", "inject_kind": "sample",
            "inject_values": [1, 2, 3],
            "property": {"min_samples": 3, "monotonic": "count", "all_satisfy": {"field": "count", "op": "gte", "value": 1},
                         "final": {"count": 6, "total": 6}},
        },
        "timer_sequence": {
            "id": "c1", "test_class": "timer_sequence", "watch_stream": "engine.to_bus",
            "expect_sequence": [
                {"kind": "TimerEvent", "payload": {"body_id": "guard", "kind": "autosave", "ts": 1.0}},
                {"kind": "TimerEvent", "payload": {"body_id": "guard", "kind": "autosave", "ts": 2.0}},
            ],
        },
        "performance": {
            "id": "c1", "test_class": "performance", "inject_stream": "in", "inject_kind": "sample",
            "inject_payload": {"value": 2}, "performance": {"max_elapsed_ms": 2000.0, "min_events": 1},
        },
        "consistency": {
            "id": "c1", "test_class": "consistency", "inject_stream": "in", "inject_kind": "sample",
            "inject_payload": {"value": 2}, "consistency": {"payload_path": "count", "state_path": "L.count"},
        },
        "shadow": {
            "id": "c1", "test_class": "shadow", "inject_stream": "in", "inject_kind": "sample",
            "inject_payload": {"value": 2}, "shadow_expect": {"count": 2, "total": 2},
        },
        "fuzz": {
            "id": "c1", "test_class": "fuzz", "inject_stream": "in", "inject_kind": "sample",
            "fuzz": {"inputs": [1, 0, -1, 2], "expected_emitted": 4, "forbid_kinds": ["ProblemEvent"]},
        },
    }
    assertion_kinds = {
        "property": "property_invariants", "timer_sequence": "timer_sequence_order",
        "performance": "performance_threshold", "consistency": "event_state_consistency",
        "shadow": "shadow_full_equality", "fuzz": "fuzz_corpus",
    }

    def _run(cls, case):
        eng, clock = _runtime()
        tb = TestBody("guard", cls, cases=[case], target_output_stream="out", inject_stream="in",
                      result_stream="test.results")
        _attach(eng, tb)
        if cls == "timer_sequence":
            eng.bus.subscribe(tb.id, "engine.to_bus")
            assert eng.timer.register("guard", "autosave", 1.0, 10.0, 0.0) is True
        eng.publish("test.commands", eng._envelope("Command", "RunTests", "tester", {}, clock[0]))
        dispatch(eng, max_rounds=30, tick=False)
        if cls == "timer_sequence":
            for ts in (1.0, 2.0):
                clock[0] = ts
                assert eng.tick() == 1
                dispatch(eng, max_rounds=20, tick=False)
        return eng, tb

    for cls, case in cases_by_cls.items():
        _eng, tb = _run(cls, case)
        assert tb.state["results"], cls
        result = tb.state["results"][-1]
        assert result["passed"] is True and result["result_kind"] == TEST_CLASS_RESULT[cls], (cls, result)
        assert result["actual"]["assertion_kind"] == assertion_kinds[cls], (cls, result)
        if cls == "performance":
            assert result["actual"]["received_events"] >= 1 and result["actual"]["min_events"] == 1
        assert tb.state["coverage"]["classes"][cls] >= 1

    # 负向：每类语义断言被破坏时必须如实失败（非统一 expect_event 路径）
    negative = {
        "property": {**cases_by_cls["property"], "property": {**cases_by_cls["property"]["property"], "final": {"count": 99}}},
        "timer_sequence": {**cases_by_cls["timer_sequence"], "expect_sequence": [
            {"kind": "TimerEvent", "payload": {"body_id": "guard", "kind": "autosave", "ts": 1.0}},
            {"kind": "TimerEvent", "payload": {"body_id": "guard", "kind": "autosave", "ts": 9.9}},
        ]},
        "performance": {**cases_by_cls["performance"], "performance": {"max_elapsed_ms": 2000.0, "min_events": 2}},
        "consistency": {**cases_by_cls["consistency"], "consistency": {"payload_path": "count", "state_path": "L.missing"}},
        "shadow": {**cases_by_cls["shadow"], "shadow_expect": {"count": 99, "total": 2}},
        "fuzz": {**cases_by_cls["fuzz"], "fuzz": {**cases_by_cls["fuzz"]["fuzz"], "expected_emitted": 99}},
    }
    for cls, case in negative.items():
        _eng, tb = _run(cls, case)
        assert tb.state["results"], cls
        result = tb.state["results"][-1]
        assert result["passed"] is False and result["result_kind"] == TEST_CLASS_RESULT[cls], (cls, result)
        assert result["actual"]["assertion_kind"] == assertion_kinds[cls]


def test_delete_top_level_producer_and_expanded_child_keep_remaining_running():
    """N3/R8-R9：删除顶层统一体、产出者、展开态子体后，其余体事件链路仍可推进且无悬空挂载。"""
    from v2.engine.engine import remove_body

    def _body(bid, subscribe):
        return {"id": bid, "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 10},
                "subscribe": [{"stream": subscribe, "backpressure": "block"}],
                "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": bid}}

    def _mk_plan(streams, bodies):
        st = {k: {"schema": "Sample", "payloadSemantics": "snapshot"} for k in streams}
        plan = compile_plan(bodies, streams=st)
        clock = [0.0]
        eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: clock[0])
        inst = install_plan(eng, plan, ProgramLibrary(PROGRAM_DIR), streams=st)
        return eng, inst, clock

    # 1) 删除顶层统一体：另一顶层体仍可消费并快照，被删体的订阅无悬空。
    eng, _inst, clock = _mk_plan(["in", "out"],
                                 [_body("top.a", "in"), _body("top.b", "in")])
    assert remove_body(eng, "top.a") is True
    assert "top.a" not in eng.bus.subscribers("in") and "top.a" not in eng.bodies
    assert [s["body_id"] for s in eng.snapshot()] == ["top.b"]
    assert eng.timer.size() == 0
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 2}, clock[0]))
    dispatch(eng, max_rounds=20, tick=False)
    assert eng.bodies["top.b"].state["L"]["count"] == 2
    assert [s["body_id"] for s in eng.snapshot()] == ["top.b"]

    # 2) 删除产出者：下游 sink 仍可由流上事件推进，producer 的订阅/快照/定时被清理。
    class Pipe:
        version = "1.0.0"
        handles_own_transitions = True

        def __init__(self, bid, out_stream):
            self.id = bid
            self.out_stream = out_stream
            self.state = {"n": 0}

        def fn(self, state, events):
            st = {"n": int((state or {}).get("n", 0))}
            out = []
            for _ev in events:
                st["n"] += 1
                out.append({"stream": self.out_stream, "kind": "relay", "payload": {"n": st["n"]}})
            return st, out

    eng = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
    for name in ("in", "mid", "out"):
        eng.bus.declare({"name": name, "schema": "Sample", "payloadSemantics": "snapshot"})
    producer = Pipe("producer", "mid"); sink = Pipe("sink", "out")
    eng.add_body(producer); eng.add_body(sink)
    eng.bus.subscribe("producer", "in"); eng.bus.subscribe("sink", "mid")
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 1}, 0.0))
    dispatch(eng, max_rounds=20, tick=False)
    assert sink.state["n"] == 1
    assert remove_body(eng, "producer") is True
    assert eng.bus.subscribers("in") == [] and "producer" not in eng.bodies
    assert [s["body_id"] for s in eng.snapshot()] == ["sink"]
    assert eng.timer.size() == 0
    eng.publish("mid", eng._envelope("Event", "sample", "external", {"value": 2}, 0.0))
    dispatch(eng, max_rounds=20, tick=False)
    assert sink.state["n"] == 2
    assert [s["body_id"] for s in eng.snapshot()] == ["sink"]

    # 3) 删除展开态子体：父体与其余单元仍运行；子体订阅/快照/定时无残留。
    parent = _body("parent.root", "in")
    parent["children"] = [_body("child.expanded", "in")]
    eng, inst, clock = _mk_plan(["in", "out"], [parent])
    assert sorted(inst) == ["child.expanded", "parent.root"]
    assert remove_body(eng, "child.expanded") is True
    assert "child.expanded" not in eng.bodies and "child.expanded" not in eng.bus.subscribers("in")
    assert [s["body_id"] for s in eng.snapshot()] == ["parent.root"]
    assert eng.timer.size() == 0
    eng.publish("in", eng._envelope("Event", "sample", "tester", {"value": 4}, clock[0]))
    dispatch(eng, max_rounds=20, tick=False)
    assert eng.bodies["parent.root"].state["L"]["count"] == 4
    assert [s["body_id"] for s in eng.snapshot()] == ["parent.root"]
