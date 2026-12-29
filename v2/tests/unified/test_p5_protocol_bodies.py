"""v3.0 §9：设计器/校验器/编译器/渲染器/看板/日志/动态图/测试器是同一引擎上的 8 协议统一体。"""
from v2.meta.protocol_bodies import PROTOCOL_NAMES, spawn_protocol_engine


def _run(env, **kw):
    env["dispatch"](**kw)


def test_eight_protocol_bodies_share_one_engine_and_cascade_through_bus():
    env = spawn_protocol_engine()
    engine = env["engine"]
    assert set(PROTOCOL_NAMES) <= set(engine.bodies) and len(engine.bodies) == 8
    for bid in PROTOCOL_NAMES:
        b = env["bodies"][bid]
        assert callable(b.fn) and isinstance(b.state, dict)
        for field in ("id", "role", "version", "state", "subscribe", "produce", "timer", "ui"):
            assert field in b.definition
    # 用户事件 → designer(model_changed) → validator(problem)+renderer(snapshot)+log+dynamic_graph+dashboard
    engine.publish("design.user_input", {"id": "u1", "seq": 1, "category": "Event", "kind": "UserInputEvent", "subject": "user", "meta": {"stream": "design.user_input"},
        "payload": {"op": "create", "body": {"id": "b1", "role": "算子", "ui": {"title": "B1"}, "pos": {"x": 10, "y": 20}}}})
    _run(env, tick=False)
    assert engine.bodies["designer"].state["revision"] == 1
    assert engine.bodies["validator"].state["checks"] == 1
    assert engine.bodies["validator"].state["problems"] == []
    assert engine.bodies["log"].state["total"] >= 2
    _kinds = {r.get("kind") for r in engine.bodies["log"].state["buffer"]}
    assert "ModelChangedEvent" in _kinds and "ProblemEvent" in _kinds
    assert engine.bodies["dynamic_graph"].state["frames"] >= 1
    assert engine.bodies["dashboard"].state["metrics"].get("last_kind") == "RenderSnapshotEvent"
    assert engine.counters["designer"]["out"] >= 1 and engine.counters["validator"]["out"] == 1
    engine.publish("design.runtime_event", {"id": "r1", "seq": 9, "category": "Event", "kind": "RuntimeEvent", "subject": "run", "meta": {"stream": "design.runtime_event"}, "payload": {"outputs": 1}})
    _run(env, tick=False)
    assert engine.bodies["dynamic_graph"].state["frames"] >= 2
    assert engine.bodies["log"].state["total"] >= 3
    # 非法输入 → problem 事件真实上报（无 ui）
    engine.publish("design.user_input", {"id": "u2", "seq": 2, "category": "Event", "kind": "UserInputEvent", "subject": "user", "meta": {"stream": "design.user_input"},
        "payload": {"op": "create", "body": {"id": "b2", "role": "算子"}}})
    _run(env, tick=False)
    assert any(p["code"] == "VAL-UI-01" for p in engine.bodies["validator"].state["problems"])
    # 编译请求 → 执行计划事件（含哈希）→ renderer/dashboard/log 可见
    engine.publish("design.compile_request", {"id": "c1", "seq": 3, "category": "Event", "kind": "CompileRequest", "subject": "user", "meta": {"stream": "design.compile_request"},
        "payload": {"model": engine.bodies["designer"].state["model"], "revision": 2}})
    _run(env, tick=False)
    assert engine.bodies["compiler"].state["compiles"] == 1 and engine.bodies["compiler"].state["last_plan_hash"]
    assert engine.bodies["dashboard"].state["metrics"].get("units") == 2


def test_timer_autosave_uses_single_timer_heap_and_delete_test_body_does_not_affect_target():
    t = [0.0]
    env = spawn_protocol_engine(clock=lambda: t[0])
    engine = env["engine"]
    # 唯一定时器：设计器自动保存走同一 TimerHeap → TimerEvent
    t[0] = 5.0
    _run(env)
    assert engine.bodies["designer"].state["autosave_count"] == 1
    assert engine.timer.stats()["fired"] >= 1
    # 测试统一体：请求 → 结果；移除后 target 流程不受影响
    engine.publish("design.user_input", {"id": "u1", "seq": 1, "category": "Event", "kind": "UserInputEvent", "subject": "user", "meta": {"stream": "design.user_input"},
        "payload": {"op": "create", "body": {"id": "b1", "role": "算子", "ui": {"title": "B1"}, "pos": {"x": 5, "y": 5}}}})
    engine.publish("design.test_request", {"id": "t1", "seq": 2, "category": "Event", "kind": "TestRequest", "subject": "user", "meta": {"stream": "design.test_request"},
        "payload": {"model": {"bodies": [{"id": "b1", "role": "算子", "ui": {"title": "B1"}}], "links": []}, "revision": 1}})
    _run(env, tick=False)
    assert engine.bodies["test_runner"].state["passed"] >= 4 and engine.bodies["test_runner"].state["failed"] == 0
    assert env["remove"]("test_runner") is True
    assert "test_runner" not in engine.bodies
    # 剩余 7 体仍正常执行：再创建合法体仍由 validator 校验通过并产生渲染/日志
    engine.publish("design.user_input", {"id": "u2", "seq": 3, "category": "Event", "kind": "UserInputEvent", "subject": "user", "meta": {"stream": "design.user_input"},
        "payload": {"op": "create", "body": {"id": "b3", "role": "算子", "ui": {"title": "B3"}}}})
    _run(env, tick=False)
    assert engine.bodies["validator"].state["checks"] == 2 and engine.bodies["validator"].state["problems"] == []
    assert engine.bodies["designer"].state["revision"] == 2
    assert engine.bodies["renderer"].state["snapshots"] >= 2
