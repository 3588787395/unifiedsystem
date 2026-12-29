"""P1：声明式 Program 解释器行为测试（真实执行，不做静态计数）。

覆盖：守卫拒绝回滚、窗口状态、emit 载荷、状态机非法转移拒绝、唯一定时器事件、
折叠子体 call_child 与 C 槽隔离、for_each 有界延迟队列释放。
"""
from __future__ import annotations

from v2.core.interpreter import PROBLEM_STREAM, compile_program, execute


def _guard_program():
    return {
        "version": 1,
        "paramSchema": {"limit": {"type": "int", "required": True, "min": 1}},
        "stateSchema": {
            "L": {"count": {"type": "int", "default": 0}, "window": {"type": "list", "default": []}},
            "S": {"emitted": {"type": "int", "default": 0}},
        },
        "handlers": [
            {
                "when": {"stream": "in", "kind": "sample"},
                "do": [
                    {"op": "guard", "expr": {"op": "lt", "args": [{"event": "payload.value"}, {"param": "limit"}]}},
                    {"op": "inc", "path": "L.count", "expr": {"event": "payload.value"}},
                    {"op": "append", "path": "L.window", "expr": {"event": "payload.value"}, "max": 3},
                    {"op": "stat_inc", "name": "emitted", "delta": 1},
                    {
                        "op": "emit",
                        "stream": "out",
                        "kind": "sample",
                        "payload": {
                            "dict": {
                                "count": {"state": "L.count"},
                                "total": {"op": "sum", "args": [{"state": "L.window"}]},
                            }
                        },
                    },
                ],
            }
        ],
        "timers": [],
    }


def _ev(value: int, stream: str = "in", kind: str = "sample"):
    return {"kind": kind, "payload": {"value": value}, "meta": {"stream": stream}}


def test_guard_reject_preserves_state():
    prog = compile_program(_guard_program(), params={"limit": 10}, body_id="neutral.guard",
                           declared_outputs=["out"])
    state, out = execute(prog, None, [_ev(5), _ev(7)])
    assert state.raw_slot("L")["count"] == 12
    assert state.raw_slot("L")["window"] == [5, 7]
    assert [e["payload"]["count"] for e in out] == [5, 12]
    assert out[-1]["payload"]["total"] == 12

    state2, out2 = execute(prog, state, [_ev(15)])
    assert state2.raw_slot("L")["count"] == 12, "守卫失败后状态必须保持原样"
    assert state2.raw_slot("L")["window"] == [5, 7]
    assert len(out2) == 1
    assert out2[0]["stream"] == PROBLEM_STREAM
    assert out2[0]["kind"] == "ProblemEvent"
    assert out2[0]["payload"]["code"] == "DYN-GUARD-01"
    assert out2[0]["payload"]["where"] == "neutral.guard"


def test_window_max_keeps_latest_three_and_emit_reads_state():
    prog = compile_program(_guard_program(), params={"limit": 100}, body_id="neutral.window",
                           declared_outputs=["out"])
    state, out = execute(prog, None, [_ev(1), _ev(2), _ev(3), _ev(4)])
    assert state.raw_slot("L")["window"] == [2, 3, 4]
    assert out[-1]["payload"] == {"count": 10, "total": 9}
    assert state.raw_slot("S")["emitted"] == 4


def _machine_program():
    return {
        "version": 1,
        "paramSchema": {},
        "stateSchema": {"L": {"placements": {"type": "int", "default": 0}}},
        "machines": {
            "order": {
                "states": ["idle", "open"],
                "initial": "idle",
                "edges": [{"event": "place", "from": "idle", "to": "open"}],
            }
        },
        "handlers": [
            {
                "when": {"stream": "in", "kind": "place"},
                "do": [
                    {"op": "transition", "machine": "order", "event": "place"},
                    {"op": "inc", "path": "L.placements", "expr": 1},
                    {"op": "emit", "stream": "out", "kind": "placed", "payload": {"dict": {"ok": True}}},
                ],
            }
        ],
        "timers": [],
    }


def test_illegal_transition_rejects_and_leaves_state_unchanged():
    prog = compile_program(_machine_program(), body_id="neutral.machine", declared_outputs=["out"])
    state, out = execute(prog, None, [_ev(0, kind="place")])
    assert state.raw_slot("L")["_machines"]["order"] == "open"
    assert state.raw_slot("L")["placements"] == 1
    assert len(out) == 1 and out[0]["kind"] == "placed"

    state2, out2 = execute(prog, state, [_ev(0, kind="place")])
    assert state2.raw_slot("L")["_machines"]["order"] == "open", "非法转移后状态机状态不变"
    assert state2.raw_slot("L")["placements"] == 1, "非法转移后同一 handler 中后续语句不得执行"
    assert len(out2) == 1
    assert out2[0]["kind"] == "StateRejectEvent"
    assert out2[0]["payload"]["code"] == "DYN-STATE-01"
    assert out2[0]["payload"]["rule"] == "D2"


def _timer_program():
    return {
        "version": 1,
        "paramSchema": {},
        "stateSchema": {"L": {"ticks": {"type": "int", "default": 0}, "queue": {"type": "list", "default": []}}},
        "handlers": [
            {
                "when": {"stream": "in", "kind": "enqueue"},
                "do": [{"op": "append", "path": "L.queue", "expr": {"event": "payload.value"}}],
            }
        ],
        "timers": [
            {
                "kind": "tick",
                "do": [
                    {"op": "inc", "path": "L.ticks", "expr": 1},
                    {
                        "op": "for_each",
                        "list": {"state": "L.queue"},
                        "item": "pending",
                        "index": "idx",
                        "max_iterations": 8,
                        "do": [
                            {
                                "op": "emit",
                                "stream": "out",
                                "kind": "released",
                                "payload": {"dict": {"value": {"var": "pending"}, "idx": {"var": "idx"}}},
                            }
                        ],
                    },
                    {"op": "set", "path": "L.queue", "expr": {"list": []}},
                ],
            }
        ],
    }


def test_timer_event_drains_explicit_queue_not_input_event():
    prog = compile_program(_timer_program(), body_id="neutral.delay", declared_outputs=["out"])
    state, out = execute(prog, None, [_ev(10, kind="enqueue"), _ev(20, kind="enqueue")])
    assert out == [], "输入事件不得直接释放延迟队列"
    assert state.raw_slot("L")["queue"] == [10, 20]
    assert state.raw_slot("L")["ticks"] == 0

    state2, out2 = execute(prog, state, [{"kind": "TimerEvent", "payload": {"kind": "tick", "body_id": "neutral.delay"}}])
    assert state2.raw_slot("L")["ticks"] == 1
    assert state2.raw_slot("L")["queue"] == []
    assert [(e["kind"], e["payload"]) for e in out2] == [
        ("released", {"value": 10, "idx": 0}),
        ("released", {"value": 20, "idx": 1}),
    ]


def _child_program():
    return {
        "version": 1,
        "paramSchema": {},
        "stateSchema": {"L": {"count": {"type": "int", "default": 0}}},
        "handlers": [
            {
                "when": {"kind": "inner"},
                "do": [
                    {"op": "inc", "path": "L.count", "expr": {"event": "payload.value"}},
                    {"op": "emit", "stream": "child.out", "kind": "counted",
                     "payload": {"dict": {"count": {"state": "L.count"}}}},
                ],
            }
        ],
        "timers": [],
    }


def _parent_program():
    return {
        "version": 1,
        "paramSchema": {},
        "stateSchema": {"L": {"trigger": {"type": "int", "default": 0}}},
        "handlers": [
            {
                "when": {"stream": "in", "kind": "go"},
                "do": [
                    {"op": "set", "path": "L.trigger", "expr": {"event": "payload.value"}},
                    {
                        "op": "call_child",
                        "child": "child.counter",
                        "event": {
                            "dict": {
                                "kind": "inner",
                                "payload": {"dict": {"value": {"event": "payload.value"}}},
                            }
                        },
                    },
                ],
            }
        ],
        "timers": [],
    }


def test_folded_call_child_uses_c_slot_and_persists_child_state():
    child = compile_program(_child_program(), body_id="child.counter", declared_outputs=["child.out"])
    parent = compile_program(_parent_program(), body_id="parent.composite", declared_outputs=[],
                             folded_children=["child.counter"])
    children = {"child.counter": child}

    state, out = execute(parent, None, [_ev(7, kind="go")], children=children)
    assert state.raw_slot("L")["trigger"] == 7
    assert state.raw_slot("C")["child.counter"]["L"]["count"] == 7
    assert out == [{"stream": "child.out", "kind": "counted", "payload": {"count": 7}, "subject": "child.counter"}]

    state2, out2 = execute(parent, state, [_ev(5, kind="go")], children=children)
    assert state2.raw_slot("C")["child.counter"]["L"]["count"] == 12
    assert out2[0]["payload"] == {"count": 12}
    assert state.raw_slot("C")["child.counter"]["L"]["count"] == 7, "execute 不得回写调用方旧 state"