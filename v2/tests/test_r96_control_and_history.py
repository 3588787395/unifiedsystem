"""R96: ControlEvent runtime disable/enable + backlog recovery + reversible definition-level transactions."""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from v2.meta.assemble import BodyInstance
from v2.runtime.control import ControlPlane
from v2.runtime.spawn import build_engine, spawn
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _contract(name: str, capacity: int = 16) -> dict:
    return {"name": name, "schema": "json", "payloadSemantics": "snapshot", "backpressure": "block", "capacity": capacity}


def _consumer(seen: list, modules_control: bool = True):
    class Consumer(BodyInstance):
        @property
        def modules(self):
            return {"control": modules_control}

    def fn(body, event, engine):
        n = (event.get("payload") or {}).get("n")
        seen.append(n)
        return {"seen": list(seen)}, [{"stream": "out", "kind": "Evt", "payload": {"n": n}}]

    return Consumer({"id": "consumer", "version": "1.0.0"}, fn, {"seen": []})


def _publish_n(engine, i: int, stream: str = "in") -> None:
    env = engine._envelope("Event", "Evt", "src", {"n": i}, engine.clock())
    engine.publish(stream, env)


def test_controlplane_disable_queues_backlog_and_enable_replays_real_events():
    engine = build_engine([_contract("in"), _contract("out")], clock=lambda: 100.0)
    seen: list = []
    body = _consumer(seen, True)
    engine.add_body(body)
    engine.bus.subscribe(body.id, "in")
    plane = ControlPlane(engine, capacity=3)
    engine._control_plane = plane

    dis = plane.disable("consumer", reason="R96 test", actor="pytest")
    assert dis["ok"] and dis["runtime"] is True and dis["enabled"] is False and dis["backlog_depth"] == 0
    assert plane.disable("consumer")["already_disabled"] is True

    # 5 events enter while disabled: bounded backlog keeps newest 3, drops oldest 2 (backpressure/drop policy)
    for i in range(5):
        _publish_n(engine, i)
        engine.deliver()
    assert seen == [], "disabled body fn must not execute"
    st = plane.status("consumer")
    assert st["enabled"] is False and st["backlog_depth"] == 3 and st["dropped"] == 2 and st["queued_total"] == 5
    assert engine.counters["consumer"].get("in", 0) == 0, "queued events are not counted as processed in"

    en = plane.enable("consumer", reason="recover", actor="pytest")
    assert en["ok"] and en["enabled"] is True and en["replayed"] == 3 and en["outputs"] == 3 and en["errors"] == []
    assert seen == [2, 3, 4], "backlog replays in order after drop-oldest overflow"
    assert list(engine.bus.streams["out"].buffer) and len(engine.bus.streams["out"].buffer) == 3
    assert engine.counters["consumer"]["in"] == 3 and engine.counters["consumer"]["out"] == 3

    # control events really published as category=Control kind=ControlEvent
    assert [e["action"] for e in plane.events] == ["disable", "enable"]
    for e in plane.events:
        assert e["event"]["category"] == "Control" and e["event"]["kind"] == "ControlEvent" and e["event"]["subject"] == "consumer"
        assert e["signal"] == "ok"

    # after enable the real fn is restored and normal delivery resumes
    _publish_n(engine, 99)
    engine.deliver()
    assert seen == [2, 3, 4, 99]


def test_control_module_off_rejects_control_events_M11():
    engine = build_engine([_contract("in"), _contract("out")], clock=lambda: 100.0)
    seen: list = []
    body = _consumer(seen, False)
    engine.add_body(body)
    engine.bus.subscribe(body.id, "in")
    plane = ControlPlane(engine, capacity=2)
    r = plane.disable("consumer")
    assert r["ok"] is False and r["problems"][0]["rule"] == "WB-CTRL-TERM"
    r2 = plane.hot_update("consumer", {"window": 5})
    assert r2["ok"] is False and r2["problems"][0]["rule"] == "WB-CTRL-TERM"
    _publish_n(engine, 1); engine.deliver()
    assert seen == [1], "M11-off body remains uncontrolled and keeps executing"


def test_workbench_control_api_really_toggles_running_engine_and_layout():
    tmp = Path(__file__).resolve().parent  # unused-ish anchor
    import tempfile
    td = Path(tempfile.mkdtemp(prefix="r96-ctrl-"))
    try:
        cfg, art = td / "config", td / "artifacts"
        shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
        rt = spawn(clock=lambda: 100.0, config_dir=cfg, artifacts_dir=art)
        wb = Workbench(cfg, art, audit_dir=td / "audit", meta=rt["meta"], runtime=rt)
        engine = rt["engine"]
        assert "factor_calc" in engine.bodies
        orig_fn = engine.bodies["factor_calc"].fn
        r = wb.control({"action": "disable", "id": "factor_calc", "reason": "r96 runtime test"})
        assert r["ok"] and r["runtime"] is True and r["enabled"] is False
        assert engine.bodies["factor_calc"].fn is not orig_fn
        assert "factor_calc" in wb.control({"action": "status"})["layout_disabled"]
        assert wb.control({"action": "status", "id": "factor_calc"})["enabled"] is False
        # hot update emits ControlEvent and rebuilds the pending original fn while disabled
        h = wb.control({"action": "hot_update", "id": "factor_calc", "params": {"window": 7}, "reason": "r96 hot"})
        assert h["ok"] and h["applied"] is True and h["timer_applied"] is False
        assert h["event"]["event"]["category"] == "Control" and h["event"]["event"]["payload"]["action"] == "hot_update"
        assert h["event"]["event"]["payload"]["applied"] is True
        e = wb.control({"action": "enable", "id": "factor_calc", "reason": "r96 recover"})
        assert e["ok"] and e["runtime"] is True and e["enabled"] is True and e["replayed"] == 0
        assert engine.bodies["factor_calc"].fn is not orig_fn, "hot update must swap in rebuilt parameter closure"
        assert engine.bodies["factor_calc"].body_config()["params"]["window"] == 7
        assert "factor_calc" not in wb.control({"action": "status"})["layout_disabled"]
    finally:
        shutil.rmtree(td, ignore_errors=True)


def _wb(tmp_path: Path) -> Workbench:
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art, audit_dir=tmp_path / "audit")


def test_connect_is_reversible_transaction_and_undo_redo_restores_edge_layout(tmp_path):
    wb = _wb(tmp_path)
    before_edges = list(wb.layout_state().get("edges") or [])
    r = wb.connect("factor_calc", "dashboard_view")
    assert r["ok"] and r["history_recorded"] is True and r["history_op"] == "connect"
    after_edges = list(wb.layout_state().get("edges") or [])
    assert any(e.get("from") == "factor_calc" and e.get("to") == "dashboard_view" for e in after_edges)
    assert after_edges != before_edges
    u = wb.undo(actor="pytest")
    assert u["ok"] and u["stage"] == "undone" and u["op"] == "connect"
    assert list(wb.layout_state().get("edges") or []) == before_edges, "undo restores layout edges"
    # candidate created by connect is also reverted (no dangling pending candidate)
    assert not (tmp_path / "audit" / "candidates" / "dashboard_view" / "meta.json").exists()
    rd = wb.redo(actor="pytest")
    assert rd["ok"] and rd["op"] == "connect"
    assert any(e.get("from") == "factor_calc" and e.get("to") == "dashboard_view" for e in wb.layout_state().get("edges") or [])


def test_update_definition_batch_patch_entries_are_reversible(tmp_path):
    wb = _wb(tmp_path)
    raw = [x for x in wb.state()["bodies"] if x["id"] == "factor_calc"][0]["raw"]
    body = copy.deepcopy(raw)
    body["id"] = "r96.patch.one"
    r1 = wb.definitions_api("createDefinition", {"body": body, "reason": "r96 create"})
    assert r1["ok"] and r1.get("pending_publish") is True and r1.get("history_recorded") is True
    cdir = tmp_path / "audit" / "candidates" / "r96.patch.one"
    assert (cdir / "meta.json").exists()
    body2 = copy.deepcopy(body); body2["params"] = {**(body2.get("params") or {}), "window": 9}
    # simulate batch patch: two updateDefinition calls -> two undoable transactions
    r2 = wb.definitions_api("updateDefinition", {"body": body2, "reason": "r96 batch patch"})
    assert r2["ok"] and r2.get("pending_publish") is True and r2.get("history_recorded") is True
    cand = json.loads((cdir / "meta.json").read_text(encoding="utf-8"))
    assert cand.get("id") == "r96.patch.one"
    u = wb.undo(actor="pytest")
    assert u["ok"] and u["op"] == "definition:updateDefinition"
    assert (cdir / "meta.json").exists(), "undo of updateDefinition restores previous candidate state"
    u2 = wb.undo(actor="pytest")
    assert u2["ok"] and u2["op"] == "definition:createDefinition"
    assert not cdir.exists(), "undo of createDefinition removes candidate dir"
    rd = wb.redo(actor="pytest")
    assert rd["ok"] and cdir.exists()


def test_delete_definition_is_reversible_transaction(tmp_path):
    wb = _wb(tmp_path)
    assert (tmp_path / "config" / "bodies" / "sink.factor" / "body.yaml").exists()
    before_cand = (tmp_path / "audit" / "candidates" / "sink.factor" / "meta.json").exists()
    r = wb.definitions_api("deleteDefinition", {"id": "sink.factor", "reason": "r96 delete transaction"})
    assert r["ok"] and r.get("pending_publish") is True and r.get("history_recorded") is True
    cdir = tmp_path / "audit" / "candidates" / "sink.factor"
    assert (cdir / "meta.json").exists()
    cand = json.loads((cdir / "meta.json").read_text(encoding="utf-8"))
    assert cand.get("op") == "delete"
    u = wb.undo(actor="pytest")
    assert u["ok"] and u["op"] == "definition:deleteDefinition"
    assert (cdir / "meta.json").exists() == before_cand
    assert (tmp_path / "config" / "bodies" / "sink.factor" / "body.yaml").exists()
    rd = wb.redo(actor="pytest")
    assert rd["ok"] and rd["op"] == "definition:deleteDefinition" and (cdir / "meta.json").exists()


def test_r96_ui_control_contract_uses_real_runtime_api_and_visible_badge():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    css = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.css").read_text(encoding="utf-8")
    assert "/api/workbench/control" in js
    assert "rememberRuntimeControl" in js and "dw-ctrl-badge" in js
    assert "积压 " in js and "已恢复 回放" in js
    assert "const ctrlPromises = [];" in js
    assert "ctrlPromises.push(queueRuntimeControl('enable', id))" in js
    assert "ctrlPromises.push(queueRuntimeControl('disable', id))" in js
    assert "return Promise.all(ctrlPromises);" in js
    assert 'await restoreCanvasSnapshot(snap);' in js
    assert ".dw-ctrl-badge" in css
    srv = (ROOT / "terminal" / "server.py").read_text(encoding="utf-8")
    assert '"/api/workbench/control"' in srv


def test_control_and_layout_concurrent_writes_are_atomic_no_json_error(tmp_path):
    """R96 浏览器实测回归：undo 同步 control enable 与 persistCanvasState 并发时不得读到半写 layout。"""
    import threading, tempfile
    td = Path(tempfile.mkdtemp(prefix="r96-race-"))
    try:
        cfg, art = td / "config", td / "artifacts"
        shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
        rt = spawn(clock=lambda: 100.0, config_dir=cfg, artifacts_dir=art)
        wb = Workbench(cfg, art, audit_dir=td / "audit", meta=rt["meta"], runtime=rt)
        errors: list = []
        stop = threading.Event()

        def control_loop():
            try:
                for i in range(40):
                    d = wb.control({"action": "disable", "id": "factor_calc", "reason": "race"})
                    assert d["ok"], d
                    e = wb.control({"action": "enable", "id": "factor_calc", "reason": "race"})
                    assert e["ok"], e
            except Exception as exc:
                errors.append(f"control: {type(exc).__name__}: {exc}")
            finally:
                stop.set()

        def layout_loop():
            try:
                i = 0
                while not stop.is_set() or i < 60:
                    r = wb.save_layout({"positions": {"factor_calc": {"x": i, "y": i * 2}}})
                    assert r["ok"], r
                    assert isinstance(wb.layout_state().get("positions"), dict)
                    i += 1
                    if stop.is_set() and i >= 60:
                        break
            except Exception as exc:
                errors.append(f"layout: {type(exc).__name__}: {exc}")

        t1 = threading.Thread(target=control_loop); t2 = threading.Thread(target=layout_loop)
        t1.start(); t2.start(); t1.join(); t2.join()
        assert errors == [], errors
        st = wb.control({"action": "status", "id": "factor_calc"})
        assert st["ok"] and st["enabled"] is True
        assert isinstance(json.loads((td / "audit" / "layout.json").read_text(encoding="utf-8")), dict)
    finally:
        shutil.rmtree(td, ignore_errors=True)



def test_r98_stale_layout_resources_write_cannot_overwrite_runtime_control_disabled(tmp_path):
    """R98 真实根因：旧 /layout resources 写晚于 control 到达时，disabled 必须向运行态真源收敛。"""
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    rt = spawn(clock=lambda: 100.0, config_dir=cfg, artifacts_dir=art)
    wb = Workbench(cfg, art, audit_dir=tmp_path / "audit", meta=rt["meta"], runtime=rt)
    assert wb.control({"action": "disable", "id": "factor_calc", "reason": "r98 race"})["ok"]
    stale = {"events": [], "streams": [], "functions": [], "groups": [], "notes": [], "disabled": []}
    r = wb.save_layout({"resources": stale, "positions": {"factor_calc": {"x": 11, "y": 22}}})
    assert r["ok"] and "factor_calc" in r["resources"]["disabled"]
    assert "factor_calc" in wb.layout_state()["resources"]["disabled"]
    assert wb.layout_state()["positions"]["factor_calc"] == {"x": 11, "y": 22}
    assert wb.control({"action": "enable", "id": "factor_calc", "reason": "r98 race"})["ok"]
    stale["disabled"] = ["factor_calc"]
    r2 = wb.save_layout({"resources": stale})
    assert r2["ok"] and "factor_calc" not in r2["resources"]["disabled"]
    assert "factor_calc" not in wb.layout_state()["resources"]["disabled"]


def test_r98_canvas_control_refreshes_resources_after_await_and_ignores_stale_layout_responses():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    assert "const disArr = layout.resources.disabled" not in js, "禁止跨 await 复用旧数组引用"
    assert "const curRes = layout.resources || (layout.resources = {});" in js
    assert "recordHistory(beforeSnap);" in js
    assert "let layoutWriteSeq = 0;" in js
    assert "const writeSeq = ++layoutWriteSeq;" in js
    assert "if (r && r.ok && writeSeq === layoutWriteSeq)" in js, "旧 /layout 响应不得覆盖较新的本地布局"
    assert "layoutWriteSeq += 1; // 使在途旧 /layout 响应失效" in js
    assert "queueLayout({ positions: positionsSnapshot(), resources: clone(layout.resources) });" in js
