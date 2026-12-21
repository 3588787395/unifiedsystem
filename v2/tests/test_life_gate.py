"""生活环境（第三层结界）同步闸门测试：T1–T7 对抗用例 + spawn 强制接入。"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from v2.meta.config_loader import load_config
from v2.runtime import life_gate as lg
from v2.runtime.spawn import BoundaryViolation, spawn


class Inst:
    def __init__(self, bid="probe.body", state=None, fn=None, definition=None):
        self.id = bid
        self.version = "1.0.0"
        self.state = {} if state is None else state
        self.fn = fn or self._ok
        self.definition = definition or {
            "id": bid, "version": "1.0.0", "state": {"schema": "probe.state", "version": "1.0.0"},
            "subscribe": {"streams": [{"stream": "in"}]}, "produce": {"streams": [{"stream": "out", "payload": "snapshot"}]},
            "timer": {"specs": []}, "contract": {"fnRef": "probe.fn", "effects": ["StateUpdate", "EventProduce"]},
            "children": [], "ui": {"title": True}, "selftest": {"suite": ["contract"]},
        }

    def _ok(self, body, event, engine):
        body.state.setdefault("seen", 0)
        body.state["seen"] += 1
        return body.state, []


def _contracts():
    return {"in": {"name": "in"}, "out": {"name": "out"}, "engine.to_bus": {"name": "engine.to_bus"}}


def _config(*bodies):
    return {"bodies": [{"id": b.id} for b in bodies], "streams": [], "external_producers": {"in": "Probe"}}


def _eval(*instances):
    return lg.evaluate(_config(*instances), list(instances), _contracts())


def test_default_spawn_reports_life_gate_all_checks_true():
    rt = spawn(clock=lambda: 1.0)
    report = rt["life_gate"]
    assert report["ok"] is True and report["layer"] == "生活环境"
    assert set(report["checks"]) == {f"T{i}" for i in range(1, 8)}
    assert all(c["ok"] for c in report["checks"].values()), report
    config_ids = {b["id"] for b in load_config(Path(__file__).resolve().parents[1] / "config")["bodies"]}
    assert set(report["bodies"]) == config_ids
    assert all(row["ok"] for row in report["bodies"].values())


def test_contract_exception_and_bad_shape_rejected():
    def boom(body, event, engine):
        raise RuntimeError("contract boom")

    bad = _eval(Inst("probe.boom", fn=boom))
    assert bad["ok"] is False and bad["checks"]["T1"]["ok"] is False
    assert any("probe.boom" in x for x in bad["checks"]["T1"]["problems"])
    with pytest.raises(lg.LifeGateViolation):
        lg.enforce(_config(Inst("probe.boom", fn=boom)), [Inst("probe.boom", fn=boom)], _contracts())

    wrong = Inst("probe.shape", fn=lambda b, e, eng: "not-a-tuple")
    res = _eval(wrong)
    assert res["ok"] is False and res["checks"]["T1"]["ok"] is False


def test_hidden_nondeterminism_rejected_by_snapshot_check():
    counter = {"n": 0}

    def rnd(body, event, engine):
        counter["n"] += 1
        body.state["n"] = counter["n"]
        return body.state, []

    res = _eval(Inst("probe.rnd", state={}, fn=rnd))
    assert res["ok"] is False and res["checks"]["T2"]["ok"] is False
    assert any("probe.rnd" in x for x in res["checks"]["T2"]["problems"])


def test_undeclared_output_stream_rejected():
    def ghost(body, event, engine):
        return body.state, [{"stream": "ghost.stream", "kind": "X", "payload": {}}]

    res = _eval(Inst("probe.ghost", state={}, fn=ghost))
    assert res["ok"] is False and res["checks"]["T3"]["ok"] is False
    assert any("ghost.stream" in x for x in res["checks"]["T3"]["problems"])


def test_non_json_state_and_schema_mismatch_rejected():
    bad_state = {"x": object()}
    res = _eval(Inst("probe.nonjson", state=bad_state))
    assert res["ok"] is False and res["checks"]["T2"]["ok"] is False

    definition = Inst("probe.fields").definition
    definition["state"] = {"schema": "probe.state", "version": "1.0.0", "fields": ["a", "b"]}
    def extra(body, event, engine):
        body.state.update({"a": 1, "b": 2, "extra": 3})
        return body.state, []
    res2 = _eval(Inst("probe.fields", state={"a": 1, "b": 2}, fn=extra, definition=definition))
    assert res2["ok"] is False and res2["checks"]["T3"]["ok"] is False
    assert any("extra" in x for x in res2["checks"]["T3"]["problems"])


def test_timer_sequence_invalid_or_nondeterministic_rejected():
    inst = Inst("probe.timer")
    inst.definition["timer"] = {"specs": [{"kind": "tick", "interval": 2, "end_time": "inf"}]}
    ok = _eval(inst)
    assert ok["checks"]["T7"]["ok"] is True

    bad = Inst("probe.timerbad")
    bad.definition["timer"] = {"specs": [{"kind": "tick", "interval": float("nan"), "end_time": "inf"}]}
    res = _eval(bad)
    assert res["ok"] is False and res["checks"]["T7"]["ok"] is False
    assert any("probe.timerbad" in x for x in res["checks"]["T7"]["problems"])


def test_probe_uses_clones_and_does_not_mutate_real_instance_state():
    inst = Inst("probe.clone", state={"sentinel": [1, 2, 3]})
    before = copy.deepcopy(inst.state)
    res = _eval(inst)
    assert res["ok"] is True
    assert inst.state == before


def test_spawn_enforces_life_gate_before_registering_bad_fn(monkeypatch):
    from v2.resources.loader import ResourceLoader

    original = ResourceLoader.lookup_body
    hits = {"n": 0}

    def broken(self, body):
        if body.get("id") == "factor_calc":
            hits["n"] += 1
            def boom(_body, _event, _engine):
                raise RuntimeError("living env failure")
            return boom
        return original(self, body)

    monkeypatch.setattr(ResourceLoader, "lookup_body", broken)
    with pytest.raises(BoundaryViolation) as exc:
        spawn(clock=lambda: 1.0)
    assert "生活环境" in str(exc.value)
    assert hits["n"] >= 1
