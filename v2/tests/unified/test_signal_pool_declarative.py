"""旧 v2 signal_pool / pool.* 的新架构声明式替代行为测试。

覆盖：候选→入池→停留→到期→离开五阶段、capacity/stay 参数、PoolCommand 仅定时边界生效、
evict 经生命周期离开、六件事与三层结界。
"""
from __future__ import annotations

import shutil
from pathlib import Path

import yaml

from v2.engine.engine import dispatch
from v2.meta.boundary import boundary_gate
from v2.meta.completion import six_checks
from v2.runtime.program_spawn import spawn_program

ROOT = Path(__file__).resolve().parents[3]
CFG = ROOT / "v2" / "configs" / "signal-pool-life"
PROGRAMS = ROOT / "v2" / "resources" / "programs"


def _rt(cfg=CFG):
    return spawn_program(clock=lambda: 0.0, config_dir=cfg, programs_dir=PROGRAMS)


def _bar(eng, symbol, price):
    env = eng._envelope("Event", "BarEvent", "test", {"symbol": symbol, "price": price}, 1.0)
    assert eng.publish("market.bars", env) == "ok"
    dispatch(eng, tick=False, max_rounds=64)


def _cmd(eng, payload):
    env = eng._envelope("Command", "PoolCommand", "test", payload, 1.0)
    assert eng.publish("pool.signals.commands", env) == "ok"
    dispatch(eng, tick=False, max_rounds=64)


def _own_tick(eng):
    env = eng._envelope("Timer", "TimerEvent", "signal_pool", {"body_id": "signal_pool", "kind": "expire_scan"}, 2.0)
    assert eng.publish("engine.to_bus", env) == "ok"
    dispatch(eng, tick=False, max_rounds=64)


def _pool_events(eng):
    outs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
    return [o for o in outs if o.get("stream") == "pool.signals"]


def test_signal_pool_lifecycle_candidate_enter_stay_expire_leave():
    rt = _rt(); eng = rt["engine"]
    _bar(eng, "AAA", 2.5)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["candidates"][0]["key"] == "AAA" and st["candidates"][0]["score"] == 250
    assert st["enter_count"] == 0
    for _ in range(4):
        _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    stages = [(e["payload"].get("op"), e["payload"].get("stage")) for e in _pool_events(eng)]
    assert ("candidate", "候选") in stages
    order = [op for op, _ in stages if op in ("enter", "stay", "expire", "leave")]
    assert order[:4] == ["enter", "stay", "expire", "leave"]
    assert st["candidate_count"] == 1 and st["enter_count"] == 1 and st["stay_count"] == 1
    assert st["expire_count"] == 1 and st["leave_count"] == 1
    assert st["head"] == 1 and st["head"] == st["stay_upto"]
    # 他人 TimerEvent 只登记 skipped，不推进池生命周期
    env = eng._envelope("Timer", "TimerEvent", "test", {"body_id": "other", "kind": "expire_scan"}, 3.0)
    assert eng.publish("engine.to_bus", env) == "ok"
    dispatch(eng, tick=False, max_rounds=64)
    st_after = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st_after["skipped"] == 1 and st_after["tick"] == 4 and st_after["leave_count"] == 1


def test_signal_pool_capacity_and_stay_parameters_are_enforced(tmp_path):
    cfg = tmp_path / "pool"
    shutil.copytree(CFG, cfg)
    bp = cfg / "bodies" / "signal_pool" / "body.yaml"
    body = yaml.safe_load(bp.read_text(encoding="utf-8"))
    body["params"]["capacity"] = 2
    body["params"]["stay"] = 2
    bp.write_text(yaml.safe_dump(body, allow_unicode=True, sort_keys=False), encoding="utf-8")
    rt = _rt(cfg); eng = rt["engine"]
    for sym in ("AAA", "BBB", "CCC"):
        _bar(eng, sym, 1.0)
    _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["enter_count"] == 2
    assert len(st["items"]) - st["head"] > 0 and len(st["items"]) - st["head"] <= 2
    assert len(st["candidates"]) - st["cand_cursor"] == 1
    _own_tick(eng); _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["head"] <= 2 and st["stay_count"] == 2 and st["expire_count"] == 2
    _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["enter_count"] == 3 and len(st["items"]) - st["head"] == 1


def test_signal_pool_commands_defer_to_timer_boundary_and_evict_via_lifecycle():
    rt = _rt(); eng = rt["engine"]
    _cmd(eng, {"op": "insert_item", "key": "ZZZ", "score": 7})
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert len(st["pending"]) == 1 and st["candidate_count"] == 0 and len(st["candidates"]) == 0
    assert _pool_events(eng) == []
    _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["pending"] == [] and st["candidates"][0]["key"] == "ZZZ" and st["enter_count"] == 0
    assert any(e["payload"].get("op") == "candidate" and e["payload"].get("key") == "ZZZ" for e in _pool_events(eng))
    _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["enter_count"] == 1
    _cmd(eng, {"op": "evict_item", "key": "ZZZ"})
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["leave_count"] == 0
    _own_tick(eng)
    st = eng.bodies["signal_pool"].state.raw_slot("L")
    assert st["evict_key"] == "" and st["leave_count"] == 1 and st["head"] == 1
    assert any(e["payload"].get("op") == "evict_request" for e in _pool_events(eng))


def test_signal_pool_completion_and_boundary_are_green():
    comp = six_checks(CFG, programs_dir=PROGRAMS)
    assert comp["ok"] is True and all(c["ok"] for c in comp["checks"])
    bd = boundary_gate(CFG, programs_dir=PROGRAMS)
    assert bd["passed"] is True
    assert [l["id"] for l in bd["layers"]] == ["protocol", "colorbody", "life"]


def test_pool_drain_body_really_consumes_pool_events_and_emits_expanded_snapshots():
    rt = _rt(); eng = rt["engine"]
    assert "pool_drain" in eng.bodies
    _bar(eng, "AAA", 1.0)
    _own_tick(eng)
    _own_tick(eng)
    st = eng.bodies["pool_drain"].state.raw_slot("L")
    assert st["snapshots"] >= 3 and st["last_tick"] == 2
    outs = [o for rec in eng.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
    drains = [o for o in outs if o.get("stream") == "pool.signals.drain"]
    assert len(drains) == st["snapshots"]
    assert all(o.get("payload", {}).get("op") == "snapshot" for o in drains)
    assert all(o.get("kind") == "PoolSnapshot" for o in drains)
    last_drain = drains[-1]["payload"]
    assert last_drain["size"] == 1 and last_drain["capacity"] == 4 and last_drain["snapshots"] == st["snapshots"] and last_drain["tick"] == 2
    assert eng.bodies["signal_pool"].resource.provides == ("pool.signals",)
    # 展开态汇真实维护在池条目：停留更新阶段，离开回收条目与键
    assert st["keys"] == ["AAA"] and st["items"] == [{"key": "AAA", "stage": "停留"}]
    assert drains[-1]["payload"]["size"] == 1 and drains[-1]["payload"]["keys"] == ["AAA"]
    _own_tick(eng); _own_tick(eng)
    st2 = eng.bodies["pool_drain"].state.raw_slot("L")
    outs2 = [o for rec in eng.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
    drains2 = [o for o in outs2 if o.get("stream") == "pool.signals.drain"]
    assert st2["items"] == [] and st2["keys"] == []
    assert drains2[-1]["payload"]["size"] == 0 and drains2[-1]["payload"]["keys"] == []
    last_drain2 = drains2[-1]["payload"]
    assert last_drain2["capacity"] == 4 and last_drain2["snapshots"] == st2["snapshots"] and last_drain2["tick"] == 4 and drains2[-1]["kind"] == "PoolSnapshot"
