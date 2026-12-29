"""R97: ControlEvent hot_update truly rebuilds active instance fn and retimes the real timer heap (H7/H14)."""
from __future__ import annotations

import shutil
from pathlib import Path

from v2.meta.assemble import BodyInstance
from v2.runtime.control import ControlPlane
from v2.runtime.spawn import build_engine, spawn
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _contract(name: str, capacity: int = 64) -> dict:
    return {"name": name, "schema": "json", "payloadSemantics": "snapshot", "backpressure": "block", "capacity": capacity}


def _runtime(tmp_path: Path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    rt = spawn(clock=lambda: 100.0, config_dir=cfg, artifacts_dir=art)
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit", meta=rt["meta"], runtime=rt)
    return rt, wb


def _bar(engine, price: float) -> None:
    env = engine._envelope("Event", "BarEvent", "pytest", {"price": price, "symbol": "X", "seq": price}, engine.clock())
    engine.publish("market.bars", env)
    engine.deliver()


def test_hot_update_rebuilds_running_factor_fn_and_changes_real_output(tmp_path):
    rt, wb = _runtime(tmp_path)
    engine = rt["engine"]
    body = engine.bodies["factor_calc"]
    for p in (10, 20, 30):
        _bar(engine, p)
    assert body.state["last"] is None, "window=20 must not emit with only 3 bars"

    h = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": 2}, "reason": "r97 real hot"})
    assert h["ok"] and h["applied"] is True and h["timer_applied"] is False
    assert h["params"]["window"] == 2
    assert body.body_config()["params"]["window"] == 2
    assert body.definition["params"]["window"] == 2
    assert body.definition["control_overrides"]["window"] == 2
    ev = h["event"]["event"]
    assert ev["category"] == "Control" and ev["kind"] == "ControlEvent" and ev["payload"]["action"] == "hot_update"
    assert ev["payload"]["applied"] is True and ev["payload"]["merged_params"]["window"] == 2
    assert h["hot_updates"][-1]["applied"] is True

    _bar(engine, 40)
    assert body.state["window"] == [30.0, 40.0]
    assert body.state["last"] == 35.0
    last = list(engine.bus.streams["factor.ma20"].buffer)[-1]["payload"]
    assert last["ma20"] == 35.0 and last["fill"] == 2, "hot-updated window closure must govern real output"


def test_hot_update_while_disabled_is_used_by_enable_replay(tmp_path):
    rt, wb = _runtime(tmp_path)
    engine = rt["engine"]
    body = engine.bodies["factor_calc"]
    for p in (10, 20, 30):
        _bar(engine, p)
    d = wb.control({"action": "disable", "id": "factor_calc", "reason": "r97 queue"})
    assert d["ok"] and d["enabled"] is False
    # two bars queue while disabled (fn gate; no state change yet)
    for p in (40, 50):
        _bar(engine, p)
    assert body.state["window"] == [10.0, 20.0, 30.0], "disabled fn must not mutate state"
    h = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": 2}})
    assert h["ok"] and h["applied"] is True and h["enabled"] is False
    out_before = len(engine.bus.streams["factor.ma20"].buffer)
    e = wb.control({"action": "enable", "id": "factor_calc", "reason": "r97 replay"})
    assert e["ok"] and e["enabled"] is True and e["replayed"] == 2 and e["outputs"] == 2 and e["errors"] == []
    assert body.state["window"] == [40.0, 50.0] and body.state["last"] == 45.0
    assert len(engine.bus.streams["factor.ma20"].buffer) == out_before + 2
    outs = list(engine.bus.streams["factor.ma20"].buffer)[-2:]
    assert [x["payload"]["ma20"] for x in outs] == [35.0, 45.0], "replay applies window=2 per event: [30,40]->35 then [40,50]->45"
    assert [x["payload"]["fill"] for x in outs] == [2, 2]
    assert engine.counters["factor_calc"]["in"] == 5 and engine.counters["factor_calc"]["out"] >= 2


def test_hot_update_invalid_params_rejected_atomically(tmp_path):
    rt, wb = _runtime(tmp_path)
    engine = rt["engine"]
    body = engine.bodies["factor_calc"]
    fn_before = body.fn
    n_events = len(wb.control({"action": "status"})["control_events"])
    bad = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": "not-an-int"}})
    assert bad["ok"] is False and bad["applied"] is False
    assert bad["problems"][0]["rule"] == "WB-CTRL-PARAM"
    assert body.fn is fn_before and body.body_config()["params"]["window"] == 20
    assert len(wb.control({"action": "status"})["control_events"]) == n_events, "failed hot update emits no ControlEvent"
    # valid next update still works
    ok = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": 3}})
    assert ok["ok"] and ok["applied"] is True and body.body_config()["params"]["window"] == 3


def test_hot_update_retimes_real_timer_heap_and_rejects_bad_interval(tmp_path):
    rt, wb = _runtime(tmp_path)
    engine = rt["engine"]
    body = engine.bodies["tick_source"]
    timer = engine.timer
    assert timer.earliest() == 101.0, "initial tick_source interval=1 from clock 100"
    before_heap = sorted(timer._heap)
    bad = wb.control({"action": "hot_update", "id": "tick_source", "timer": {"pull_bars": -2}})
    assert bad["ok"] is False and bad["timer_applied"] is False and bad["problems"][0]["rule"] == "WB-CTRL-TIMER"
    assert sorted(timer._heap) == before_heap, "invalid timer update must not deregister existing schedule"
    bad2 = wb.control({"action": "hot_update", "id": "tick_source", "timer": {"no_such_kind": 2}})
    assert bad2["ok"] is False and bad2["problems"][0]["rule"] == "WB-CTRL-TIMER"

    h = wb.control({"action": "hot_update", "id": "tick_source", "timer": {"pull_bars": 5}, "reason": "H7 dynamic period"})
    assert h["ok"] and h["timer_applied"] is True
    ev = h["event"]["event"]
    assert ev["category"] == "Control" and ev["kind"] == "ControlEvent"
    assert ev["payload"]["timer"] == {"pull_bars": 5} and ev["payload"]["timer_applied"] is True
    entries = [x for x in timer._heap if x[2] == "tick_source"]
    assert len(entries) == 1 and entries[0][4] == 5.0 and entries[0][0] == 105.0, "rescheduled next trigger = now + new interval"
    assert body.definition["timer"]["specs"][0]["interval"] == 5
    assert body.body_config()["timer"][0]["interval"] == 5
    assert timer.earliest() == 101.0, "other bodies' earlier 101 schedules remain in the single heap"
    # advancing clock to 105 must fire tick_source once with interval=5
    engine.clock = lambda: 105.0
    fired = engine.tick()
    assert fired >= 1
    assert ("tick_source", "pull_bars", 105.0) in timer.sequence
    reentries = [x for x in timer._heap if x[2] == "tick_source"]
    assert len(reentries) == 1 and reentries[0][4] == 5.0 and reentries[0][0] == 110.0, "renewed at now+interval=5"


def test_hot_update_timer_rejected_when_timer_module_off(tmp_path):
    rt, wb = _runtime(tmp_path)
    body = rt["engine"].bodies["tick_source"]
    body._body_config.setdefault("modules", {})["timer"] = False
    r = wb.control({"action": "hot_update", "id": "tick_source", "timer": {"pull_bars": 3}})
    assert r["ok"] is False and r["problems"][0]["rule"] == "WB-CTRL-TERM"


def test_controlplane_without_rebuild_callback_never_claims_applied():
    engine = build_engine([_contract("in"), _contract("out")], clock=lambda: 100.0)
    seen = []

    def fn(body, event, engine):
        seen.append((event.get("payload") or {}).get("n"))
        return {}, []

    class B(BodyInstance):
        @property
        def modules(self):
            return {"control": True}

    body = B({"id": "b", "version": "1.0.0"}, fn, {})
    engine.add_body(body)
    engine.bus.subscribe("b", "in")
    plane = ControlPlane(engine)
    orig = body.fn
    r = plane.hot_update("b", {"window": 2})
    assert r["ok"] is True and r["applied"] is False and r["event"]["event"]["payload"]["applied"] is False
    assert body.fn is orig, "without a real rebuild callback the active fn must not be silently switched"
    env = engine._envelope("Event", "Evt", "src", {"n": 1}, engine.clock())
    engine.publish("in", env); engine.deliver()
    assert seen == [1]


def test_r97_static_contracts_ui_hot_update_and_real_control_plane():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    ctrl = (ROOT / "runtime" / "control.py").read_text(encoding="utf-8")
    wb = (ROOT / "workbench.py").read_text(encoding="utf-8")
    assert "def _rebuild_hot_fn(body, merged_params)" in wb
    assert "rebuild_fn=" in wb and "loader.lookup_body(cfg)" in wb
    assert "self.rebuild_fn" in ctrl and "WB-CTRL-PARAM" in ctrl and "WB-CTRL-TIMER" in ctrl
    assert "heap.unregister(bid)" in ctrl and "heap.register(bid" in ctrl
    assert "act: 'hot-update'" in js and "热更新参数/周期 hot_update" in js
    assert "action: 'hot_update'" in js and "payload.timer = obj.timer" in js
    assert "hotN > 0 ? `热更 ${hotN}`" in js and "if (j.enabled === false) scheduleRuntimeRefresh(id, 900);" in js
    assert "hot_updates: Array.isArray(r.hot_updates)" in js


def test_designer_next_trigger_reports_live_timer_heap_and_follows_hot_retime(tmp_path):
    rt, wb = _runtime(tmp_path)
    rows = wb.designer_state()["next_triggers"]
    ts = [x for x in rows if x["body"] == "tick_source" and x["kind"] == "pull_bars"]
    assert len(ts) == 1 and ts[0]["readonly"] is True
    assert ts[0]["next_trigger"] == 101.0 and ts[0]["next_trigger_source"] == "timer_heap" and ts[0]["runtime_scheduled"] is True
    assert ts[0]["interval"] == 1
    h = wb.control({"action": "hot_update", "id": "tick_source", "timer": {"pull_bars": 5}})
    assert h["ok"] and h["timer_applied"] is True
    ts2 = [x for x in wb.designer_state()["next_triggers"] if x["body"] == "tick_source"]
    assert ts2[0]["interval"] == 5 and ts2[0]["next_trigger"] == 105.0
    assert ts2[0]["next_trigger_source"] == "timer_heap" and ts2[0]["readonly"] is True


def test_designer_next_trigger_without_runtime_uses_injected_clock_not_fake_future():
    from v2.workbench import Workbench
    wb = Workbench(ROOT / "config", ROOT / "artifacts", audit_dir=None)
    rows = wb.designer_state()["next_triggers"]
    assert rows and all(x["readonly"] is True and x["next_trigger_source"] == "static_fallback" for x in rows)
