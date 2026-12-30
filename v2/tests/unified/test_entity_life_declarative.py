"""旧 v2 delta.gen/materializer/materializer.record 的新架构声明式替代行为测试。

覆盖：EntityDelta(delta 语义, base_generation)→EntitySnapshot(snapshot)→记录汇，
六件事与三层结界，以及 delta 基线在总线契约中的真实传播。
"""
from __future__ import annotations

from pathlib import Path

from v2.engine.engine import dispatch
from v2.meta.boundary import boundary_gate
from v2.meta.completion import six_checks
from v2.meta.program_meta import ProgramMeta
from v2.runtime.program_spawn import spawn_program

ROOT = Path(__file__).resolve().parents[3]
CFG = ROOT / "v2" / "configs" / "entity-life"
PROGRAMS = ROOT / "v2" / "resources" / "programs"


def test_entity_life_delta_to_snapshot_recorder_pipeline_runs_cycle():
    rep = ProgramMeta(CFG, programs_dir=PROGRAMS, artifact_dir="/tmp/entity-life-test-art").validate()
    assert rep["ok"] is True
    now = [1.0]
    rt = spawn_program(clock=lambda: now[0], config_dir=CFG, programs_dir=PROGRAMS)
    eng = rt["engine"]
    for step in range(3):
        now[0] = float(step + 2)
        dispatch(eng, tick=True, max_rounds=64)
    outputs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
    streams = [o.get("stream") for o in outputs]
    assert streams.count("entity.deltas") == 3 and streams.count("entity.snapshots") == 3
    mat = eng.bodies["materializer"].state.raw_slot("L")
    assert mat["seq"] == 3 and mat["applied"] == 3 and mat["emitted"] == 3
    assert mat["entities"] == [{"key": "B", "balance": 0, "qty": 0, "last_tag": "t1"}, {"key": "A", "balance": 18, "qty": 7, "last_tag": "t3"}]
    snaps = [o for o in outputs if o.get("stream") == "entity.snapshots"]
    assert snaps[-1]["payload"]["count"] == 2 and snaps[-1]["payload"]["total_balance"] == 18 and snaps[-1]["payload"]["total_qty"] == 7 and snaps[-1]["payload"]["handover"] == 126
    rec = eng.bodies["snapshot_recorder"].state.raw_slot("L")
    assert rec["written"] == 3 and rec["last_seq"] == 3 and len(rec["frames"]) == 3


def test_entity_life_completion_boundary_and_delta_baseline_contract():
    comp = six_checks(CFG, programs_dir=PROGRAMS)
    assert comp["ok"] is True
    assert all(c["ok"] for c in comp["checks"])
    bd = boundary_gate(CFG, programs_dir=PROGRAMS)
    assert bd["passed"] is True
    rt = spawn_program(clock=lambda: 1.0, config_dir=CFG, programs_dir=PROGRAMS)
    assert rt["contracts"]["entity.deltas"]["deltaBaseline"] == {"kind": "EntitySnapshot", "ref": "entity.store"}
    eng = rt["engine"]
    bad = eng._envelope("Event", "EntityDelta", "test", {"seq": 1, "entity": "A", "delta": {"balance": 1}}, 1.0)
    assert eng.publish("entity.deltas", bad) == "resync"
    assert eng.bus.stats()["entity.deltas"]["resync_requests"] == 1
    assert eng.bodies["materializer"].state.raw_slot("L")["applied"] == 0


def test_entity_life_snapshot_restore_preserves_materializer_and_recorder():
    now = [1.0]
    rt = spawn_program(clock=lambda: now[0], config_dir=CFG, programs_dir=PROGRAMS)
    eng = rt["engine"]
    for step in range(2):
        now[0] = float(step + 2)
        dispatch(eng, tick=True, max_rounds=64)
    before_mat = dict(eng.bodies["materializer"].state.raw_slot("L"))
    before_rec = dict(eng.bodies["snapshot_recorder"].state.raw_slot("L"))
    snap = eng.snapshot()
    for bid, body in eng.bodies.items():
        body.state = type(body.state)(owner=bid)
    assert eng.restore()
    assert eng.bodies["materializer"].state.raw_slot("L") == before_mat
    assert eng.bodies["snapshot_recorder"].state.raw_slot("L") == before_rec
    assert snap and len(before_rec["frames"]) == 2
