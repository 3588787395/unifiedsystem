from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import pytest

from v2.core.six_slot import (
    BodyStateToken, PrimitiveContext, PrimitiveViolation, SLOTS, SixSlotState, StateOwnershipError,
    apply_delta, call_child, emit, put, remove, stat_add, stat_gauge, stat_histogram_count, stat_inc,
    stat_observe, transition, upsert,
)
from v2.seal.v14_linter import lint_v14_callable, lint_v14_config, lint_v14_source


def test_r114_six_slots_exact_keys_and_json_canonical():
    s = SixSlotState()
    assert set(s.keys()) == set(SLOTS) == {"L", "E", "C", "B", "S", "V"}
    assert bool(s) is False and s == {}
    s["window"] = [1.0, 2.0]
    s["items"] = [{"id": "x"}]
    s["children"] = {"c": {}}
    s["bindings"] = {"route": "a"}
    s["emitted"] = 2
    s["view"] = {"ok": True}
    raw = json.loads(json.dumps(s, sort_keys=True))
    assert set(raw) == {"L", "E", "C", "B", "S", "V"}
    assert raw["L"]["window"] == [1.0, 2.0]
    assert raw["E"]["items"] == [{"id": "x"}]
    assert raw["C"]["children"] == {"c": {}}
    assert raw["B"]["bindings"] == {"route": "a"}
    assert raw["S"]["emitted"] == 2
    assert raw["V"]["view"] == {"ok": True}
    assert s.axis("window") == "L" and s.axis("items") == "E" and s.axis("emitted") == "S"


def test_r114_fixed_primitives_put_apply_remove_upsert_transition():
    s = SixSlotState(owner="b1")
    tok = BodyStateToken("b1")
    put(s, "L", "x", 1, actor=tok)
    apply_delta(s, "L", {"x": {"delta": 2}, "y": 5}, actor=tok)
    assert s["L"] == {"x": 3, "y": 5}
    assert upsert(s, "E", "items", {"id": "a", "v": 1}, actor=tok) == "inserted"
    assert upsert(s, "E", "items", {"id": "a", "v": 2}, actor=tok) == "updated"
    assert s["E"]["items"] == [{"id": "a", "v": 2}]
    put(s, "L", "phase", "draft", actor=tok)
    trs = [{"from": "draft", "event": "Start", "to": "run"}]
    assert transition(s, "phase", "Start", trs, actor=tok) == "run"
    with pytest.raises(PrimitiveViolation):
        transition(s, "phase", "Illegal", trs, actor=tok)
    assert remove(s, "L", "y", actor=tok) is True
    assert "y" not in s["L"]
    with pytest.raises(PrimitiveViolation):
        put(s, "X", "bad", 1, actor=tok)


def test_r114_state_ownership_cross_body_isolation():
    a = SixSlotState(owner="body.a")
    b = SixSlotState(owner="body.b")
    with pytest.raises(StateOwnershipError):
        put(a, "L", "x", 1, actor="body.b")
    with pytest.raises(StateOwnershipError):
        apply_delta(b, "E", {"x": 1}, actor="body.a")
    with pytest.raises(StateOwnershipError):
        stat_inc(a, "n", 1, actor=BodyStateToken("body.b"))
    with pytest.raises(StateOwnershipError):
        PrimitiveContext("body.b", a)  # 绑定别人的 state 被拒
    ctx = PrimitiveContext("body.a", a, declared_outputs=["out"])
    ctx.put("L", "x", 7)
    assert a["x"] == 7


def test_r114_statistics_o1_fixed_histogram_and_gauge():
    s = SixSlotState(owner="stats")
    tok = BodyStateToken("stats")
    assert stat_inc(s, "events", 1, actor=tok) == 1
    assert stat_inc(s, "events", 2, actor=tok) == 3
    assert stat_add(s, "sum", 1.5, actor=tok) == 1.5
    g = stat_gauge(s, "load", 0.75, actor=tok)
    assert g["kind"] == "gauge" and g["value"] == 0.75
    bounds = [1.0, 2.0, 5.0]
    for v in (-1.0, 0.5, 1.5, 3.0, 10.0, 10.0):
        h = stat_observe(s, "latency", v, bounds, actor=tok)
    assert h["count"] == 6 and h["bins"] == [2, 1, 1, 2]
    assert sum(h["bins"]) == h["count"]
    assert h["min"] == -1.0 and h["max"] == 10.0
    assert stat_histogram_count(h, -10, 1.0) == 2
    with pytest.raises(PrimitiveViolation):
        stat_observe(s, "latency", 1.0, [0.1, 9.9], actor=tok)
    t0 = time.perf_counter()
    for i in range(5000):
        stat_observe(s, "latency", i % 12, bounds, actor=tok)
    elapsed = time.perf_counter() - t0
    assert elapsed < 2.0, "直方图每样本更新必须是 O(1) 固定桶"
    assert len(s["latency"]["bins"]) == len(bounds) + 1
    assert s["latency"]["count"] == 6 + 5000


def test_r114_emit_only_declared_output_and_folded_call_child():
    ctx = PrimitiveContext("p", SixSlotState(owner="p"), declared_outputs=["out.a"], folded_children=["child.folded"])
    ev = ctx.emit("out.a", "Out", {"n": 1})
    assert ev["stream"] == "out.a" and ev["payload"] == {"n": 1}
    with pytest.raises(PrimitiveViolation):
        ctx.emit("out.undeclared", "Out", {})
    seen = []
    def child(state, event):
        seen.append(event.get("kind")); return {"ok": True, "state": state}
    assert ctx.call_child("child.folded", child, {"x": 1}, {"kind": "In"})["ok"] is True
    assert seen == ["In"]
    with pytest.raises(PrimitiveViolation):
        ctx.call_child("child.unfolded", child, {}, {})
    with pytest.raises(PrimitiveViolation):
        emit(["out.a"], "out.b", "Out", {})


def test_r114_timer_primitives_route_to_unique_timer_heap():
    regs = []
    class T:
        def register(self, bid, kind, interval, end, now): regs.append((bid, kind, interval, end))
        def cancel(self, bid): regs.append(("cancel", bid))
    ctx = PrimitiveContext("timer.body", SixSlotState(owner="timer.body"), timer=T())
    rec = ctx.register_timer("beat", 0.5, end_time=10.0, payload={"x": 1})
    assert rec["interval"] == 0.5 and ctx.timers()["beat"]["payload"] == {"x": 1}
    updated = ctx.update_timer("beat", interval=1.0, payload={"x": 2})
    assert updated["interval"] == 1.0 and updated["payload"] == {"x": 2}
    assert ctx.cancel_timer("beat") is True and ctx.cancel_timer("beat") is False
    assert any(r[0] == "timer.body:beat" for r in regs) and ("cancel", "timer.body:beat") in regs
    with pytest.raises(PrimitiveViolation):
        ctx.update_timer("missing", interval=2.0)
    with pytest.raises(PrimitiveViolation):
        ctx.register_timer("bad", 0.0)


def test_r114_v14_linter_blocks_negative_list_and_allows_fixed_primitives():
    good = '''def fn(body, event, engine):
    ctx = body.ctx
    ctx.put("L", "x", 1)
    ctx.apply_delta("L", {"x": {"delta": 1}})
    ctx.upsert("E", "items", {"id": 1})
    ctx.transition("phase", "Go", [{"from": "new", "event": "Go", "to": "run"}])
    ctx.stat_inc("n", 1)
    ctx.stat_observe("lat", 1.0, [0.5, 2.0])
    ctx.emit("out", "Out", {"x": 1})
    ctx.call_child("child.folded", child_fn)
    ctx.register_timer("t", 1.0)
    return body.state, []
'''
    res = lint_v14_source(good, declared_outputs=["out"], folded_children=["child.folded"])
    assert res["ok"] is True, res
    bad = '''CACHE = {}
def fn(body, event, engine):
    global G
    ctx = body.ctx
    state["x"] = 1
    state.update({"y": 2})
    state["B"]["route"] = "evil"
    next_trigger = 1.0
    other.state["z"] = 3
    if event.get("kind") == "A":
        pass
    elif event.get("kind") == "B":
        pass
    import threading
    threading.Thread(target=lambda: None)
    engine.timer.register("b", "TimerEvent", 1.0, 2.0, 0.0)
    engine.bodies["other"].state
    engine.publish("s", {})
    if fn_name == "foo.bar":
        pass
    getattr(x, name)
    outputs.append({"stream": "evil", "kind": "Out", "payload": {}})
    ctx.emit("undeclared", "Out", {})
    ctx.call_child("child.open", other.fn)
    return {"next_trigger": 1}, []
'''
    codes = set(lint_v14_source(bad, declared_outputs=["out"], folded_children=["child.folded"])["codes"])
    expected = {
        "V14-NO-IMPLICIT-CACHE", "V14-NO-GLOBAL", "V14-STATE-DIRECT-WRITE", "V14-NO-SELF-MERGE",
        "V14-B-RUNTIME-MUTATION", "V14-NO-NEXT-TRIGGER", "V14-NO-CROSS-BODY", "V14-NO-ENGINE-DISPATCH",
        "V14-NO-SECOND-SCHEDULER", "V14-NO-SECOND-TIMER", "V14-NO-STRING-FN-DISPATCH",
        "V14-EMIT-BYPASS", "V14-EMIT-UNDECLARED", "V14-CALL-CHILD-NOT-FOLDED", "V14-CALL-CHILD-DIRECT",
    }
    assert expected <= codes, sorted(expected - codes)
    # 直接调用子体 fn 的展开态也被拒
    def expanded(body, event, engine):
        child.fn(body, event, engine)
        return body.state, []
    assert "V14-CALL-CHILD-DIRECT" in lint_v14_callable(expanded)["codes"]
    # 正常显式 v1.4 配置通过；带违规源码的配置被拒；旧兼容体跳过
    cfg = {"bodies": [{"id": "ok", "fn": "f", "produce": [{"stream": "out"}], "advanced": {"contract": "v1.4", "source": good, "folded_children": ["child.folded"]}}]}
    assert lint_v14_config(cfg)["checked"] == 1 and lint_v14_config(cfg)["ok"] is True
    cfg_bad = {"bodies": [{"id": "bad", "fn": "f", "produce": [{"stream": "out"}], "advanced": {"contract": "v1.4", "source": bad}}]}
    assert lint_v14_config(cfg_bad)["ok"] is False
    cfg_legacy = {"bodies": [{"id": "legacy", "fn": "old", "advanced": {}}]}
    assert lint_v14_config(cfg_legacy) == {"ok": True, "checked": 0, "codes": [], "problems": []}


def test_r114_real_engine_business_states_are_six_slot_and_traces_canonical(tmp_path):
    from v2.runtime.spawn import BusinessInstance, spawn
    import shutil
    _art = tmp_path / "artifacts"; _art.mkdir()
    # R100-09：临时装配带基座三服务生成产物；历史业务体仍走 legacy 回落，保留六槽契约验证语义。
    for _svc in ("test.runner", "workbench.designer", "workbench.registry"):
        shutil.copy2(Path(__file__).resolve().parents[2] / "v2" / "artifacts" / f"{_svc}.generated.py", _art / f"{_svc}.generated.py")
    rt = spawn(clock=lambda: 1.0, artifacts_dir=_art)
    eng = rt["engine"]
    business = [b for b in eng.bodies.values() if isinstance(b, BusinessInstance)]
    assert business and len(business) >= 15
    for b in business:
        assert isinstance(b.state, SixSlotState), b.id
        assert set(b.state.keys()) == {"L", "E", "C", "B", "S", "V"}, b.id
        raw = json.loads(b.snapshot())
        assert set(raw) == {"L", "E", "C", "B", "S", "V"}, b.id
        clone = BusinessInstance(b.definition, b.body_config())
        clone.restore(b.snapshot())
        assert isinstance(clone.state, SixSlotState) and clone.state == b.state
    # 真实处理一条事件后 op_trace 六槽、状态更新落到对应槽（window=L，emitted=S）
    from v2.engine import engine as engmod
    ev = eng._envelope("Event", "BarEvent", "test", {"symbol": "AAA", "close": 10.0, "volume": 100, "seq": 1}, 1.0)
    eng.publish("market.bars", ev)
    eng.step()
    b = eng.bodies["factor_calc"]
    assert isinstance(b.state, SixSlotState)
    # 真实事件已进入算子并产生 trace；所有 trace state 六槽
    if eng.op_trace:
        last = eng.op_trace[-1]
        assert set(last["state_before"]) == {"L", "E", "C", "B", "S", "V"}
        assert set(last["state_after"]) == {"L", "E", "C", "B", "S", "V"}
    # 快照恢复六个槽，不丢槽数据
    import copy
    before = copy.deepcopy(b.state.raw_slots())
    raw = b.snapshot()
    b.state["L"]["window"] = ["tampered"]
    b.restore(raw)
    assert isinstance(b.state, SixSlotState) and b.state.raw_slots() == before
