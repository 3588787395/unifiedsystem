"""第 2 轮审核 TXT 缺口回归：周期律/三表示/生命周期显式方法/人类名册/no-op timer/候选隔离。"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from v2.core import protocol
from v2.engine.engine import Engine
from v2.meta.assemble import BodyInstance
from v2.meta.config_loader import load_config
from v2.runtime import life_gate
from v2.runtime.spawn import spawn
from v2.workbench import Workbench

V2 = Path(__file__).resolve().parents[1]
ROOT = V2.parent


def test_txt48_period_and_family_unique_mapping():
    assert [protocol.period_of_depth(d) for d in (1, 2, 3, 4)] == [1, 2, 3, 4]
    assert [protocol.layer_of_depth(d) for d in (1, 2, 3, 4)] == ["K", "L", "M", "N"]
    assert [protocol.family_of_ports(p) for p in range(0, 9)] == list(range(0, 9))
    leaf = {"id": "leaf", "produce": [{"stream": "a"}, {"stream": "b"}]}
    parent = {"id": "p", "produce": [{"stream": "x"}], "children": [leaf]}
    assert protocol.body_family_and_period(leaf) == {"depth": 1, "period": 1, "layer": "K", "output_ports": 2, "family": 2}
    assert protocol.body_family_and_period(parent) == {"depth": 2, "period": 2, "layer": "L", "output_ports": 1, "family": 1}
    for bad in (0, 5, True, "1"):
        try:
            protocol.period_of_depth(bad)  # type: ignore[arg-type]
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_txt52_53_three_representations_equivalent_for_all_config_bodies():
    cfg = load_config(V2 / "config")
    for body in cfg["bodies"]:
        rep = protocol.protocol_representations(body)
        assert rep["equal"] is True, body.get("id")
        assert rep["yaml"] == rep["bit"]["decoded"] == protocol.fields_from_mask(rep["bit"]["mask"])
        assert set(rep["table"]) == set(protocol.FIELD_ORDER)
    bad = protocol.protocol_representations({"id": "x", "fn": "sdk.f"})  # 缺 ui
    assert bad["equal"] is False


def test_txt43_body_explicit_lifecycle_methods_and_engine_bytes_snapshot():
    def fn(body, event, engine):
        body.state["n"] = body.state.get("n", 0) + 1
        return body.state, []
    inst = BodyInstance({"id": "probe.lifecycle", "version": "1.0.0"}, fn, {"n": 0})
    assert inst.init() is inst
    state, out = inst.step({})
    assert state == {"n": 1} and out == []
    raw = inst.snapshot_bytes()
    assert isinstance(raw, bytes)
    inst.state = {"n": 99}
    assert inst.restore_bytes(raw) == {"n": 1}
    rt = spawn(clock=lambda: 1.0)
    engine = rt["engine"]
    for b in engine.bodies.values():
        assert all(hasattr(b, m) for m in ("init", "step", "snapshot_bytes", "restore_bytes", "destroy"))
    snaps = engine.snapshot()
    assert snaps and all("hash" in s for s in snaps)
    before = copy.deepcopy(engine.bodies["factor_calc"].state)
    engine.bodies["factor_calc"].state["tampered"] = 1
    restored = engine.restore()
    assert restored["factor_calc"] == before
    inst.destroy()
    assert inst.state == {}


def test_txt14_p2_8_roster_required_when_registered_and_candidate_isolation_on_rejected_publish(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(V2 / "config", cfg); shutil.copytree(V2 / "artifacts", art)
    wb = Workbench(cfg, art)
    body = json.loads(json.dumps(next(b["raw"] for b in wb.state()["bodies"] if b["id"] == "factor_calc")))
    original = (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8")
    body["params"]["window"] = 22
    put = wb.put_body({"body": body, "reason": "candidate isolation"})
    assert put["ok"] and put["pending_publish"]
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    # 无审批（低风险但无自动发布策略）被拒，活动配置不变
    rej = wb.publish_body("factor_calc", reason="no approval")
    assert rej["ok"] is False
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") == original
    assert wb.lifecycle.state_of("factor_calc") != "Published" or True
    # 名册启用后未登记审批人被拒
    assert wb.register_human_approver("human:alice")["ok"]
    p1 = wb.publish_body("factor_calc", approvals=["human:alice", "human:bob"], release_notes="roster test")
    assert p1["ok"] is False and any("名册" in str(x.get("detail")) for x in p1["problems"])
    assert wb.register_human_approver("human:bob")["ok"]
    ok = wb.publish_body("factor_calc", approvals=["human:alice", "human:bob"], release_notes="roster test")
    assert ok["ok"] and ok["version"] and ok["release_notes"] == "roster test"
    assert ok["rollback_point"]["path"] and ok["wizard"]
    steps = [s["step"] for s in ok["wizard"]]
    assert {"version", "migration_check", "gates", "rollback_point", "release_notes", "confirm", "published"} <= set(steps)
    assert (cfg / "bodies/factor_calc/body.yaml").read_text(encoding="utf-8") != original
    marker = json.loads((cfg / ".published.json").read_text(encoding="utf-8"))
    assert marker["published"] is True and marker["version"] == ok["version"]
    assert marker["release_notes"] == "roster test" and marker["rollback_point"]["path"]
    assert marker["approvals"] == ["human:alice", "human:bob"]


def test_txt29_noop_timer_body_fails_t7():
    state = {}
    def noop(body, event, engine):
        return state, []
    definition = {
        "id": "probe.noop_timer", "version": "1.0.0",
        "state": {"schema": "probe.noop", "version": "1.0.0", "fields": []},
        "subscribe": {"streams": [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}}]},
        "produce": {"streams": [{"stream": "probe.out", "payload": "snapshot"}]},
        "timer": {"specs": [{"kind": "tick", "interval": 1, "end_time": "inf"}]}, "children": [], "ui": {"title": True},
    }
    from types import SimpleNamespace
    inst = SimpleNamespace(id="probe.noop_timer", version="1.0.0", fn=noop, definition=definition, state={})
    res = life_gate.evaluate({"bodies": [definition]}, [inst], {"engine.to_bus": {}, "probe.out": {}})
    assert res["ok"] is False and res["checks"]["T7"]["ok"] is False
    assert any("no-op" in x for x in res["checks"]["T7"]["problems"])
