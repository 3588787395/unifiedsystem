"""REQ-06 / P2-9：S9 背压有界账目、快照回放字节一致、定时序列两次运行强断言。"""
from __future__ import annotations
import json
from pathlib import Path

from v2.core.hash import canonical
from v2.engine.timer import TimerHeap
from v2.runtime.backpressure import BackpressureBus as Bus
from v2.runtime.spawn import spawn

ROOT = Path(__file__).resolve().parents[1]
INF = float("inf")


def test_s9_pending_overflow_bounded_exact_accounting():
    bus = Bus()
    bus.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 2,
                 "backpressure": "block", "pendingCapacity": 3})
    results = [bus.publish("s", {"i": i}) for i in range(10)]
    assert results == ["ok", "ok"] + ["block"] * 8
    st = bus.stats()["s"]
    # 有界优先：buffer=2 + pending<=3；剩余 5 条计入 dropped/overflow
    assert st["queued"] == 2 and st["pending"] == 3
    assert st["blocked"] == 8 and st["overflow"] == 5 and st["dropped"] == 5
    assert st["sent"] == 2 and st["pushed"] == 10
    assert st["sent"] + st["pending"] + st["dropped"] == st["pushed"]
    assert st["pending"] <= st["pending_capacity"] and st["queued"] <= st["capacity"]
    # drain 后 pending 按容量提升且账目仍守恒
    b1 = bus.next_batch()
    assert [e["i"] for _s, e in b1] == [0, 1]
    st2 = bus.stats()["s"]
    assert st2["queued"] == 2 and st2["pending"] == 1 and st2["promoted"] == 2
    assert st2["sent"] + st2["pending"] + st2["dropped"] == st2["pushed"] == 10
    b2 = bus.next_batch()
    assert [e["i"] for _s, e in b2] == [2, 3]
    b3 = bus.next_batch()
    assert [e["i"] for _s, e in b3] == [4]


def test_timer_sequence_two_runs_exact_values_and_deterministic():
    def run():
        timer = TimerHeap()
        assert timer.register("a", "tick", 2.0, INF, now=0.0)
        assert timer.register("b", "tick", 3.0, 9.0, now=0.0)
        fired = []
        for now in range(1, 13):
            ev = timer.step(float(now))
            if ev: fired.append((now, ev["body_id"], ev["kind"], ev["scheduled"] if "scheduled" in ev else ev.get("due")))
        return fired, list(timer.sequence)
    r1, r2 = run(), run()
    assert r1 == r2, "两次独立运行定时序列必须完全一致"
    seq = r1[1]
    # 强断言：精确期望值（不是只比 run()==run()）
    assert seq == [("a", "tick", 2.0), ("b", "tick", 3.0), ("a", "tick", 4.0), ("b", "tick", 6.0),
                   ("a", "tick", 7.0), ("b", "tick", 9.0), ("a", "tick", 10.0), ("a", "tick", 12.0)], seq
    assert [x[0] for x in r1[0]] == [2, 3, 4, 6, 7, 9, 10, 12]


def _drive(cfg, art):
    now = [0.0]
    rt = spawn(clock=lambda: now[0], config_dir=cfg, artifacts_dir=art)
    eng = rt["engine"]
    eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", rt["config"], 0.0))
    for step in range(1, 6):
        now[0] = float(step)
        if step == 1:
            for i in range(6):
                eng.publish("market.bars", eng._envelope("Event", "BarEvent", "probe", {"symbol": "X", "seq": i, "price": 100 + i}, now[0]))
        eng.tick()
        for _ in range(6):
            eng.deliver()
    states = {bid: canonical(body.state).decode("utf-8") for bid, body in sorted(eng.bodies.items())}
    frame_ops = [canonical(f.get("ops", [])).decode("utf-8") for f in rt["sink"].frames]
    return {"deliveries": json.dumps(eng.deliveries, sort_keys=True, ensure_ascii=False),
            "states": states, "frames": frame_ops, "trace": json.dumps(eng.trace, sort_keys=True),
            "snapshot_tree": eng.snapshots.tree_digest() if hasattr(eng.snapshots, "tree_digest") else ""}


def test_replay_two_fresh_engines_bytes_and_frames_identical():
    a = _drive(ROOT / "config", ROOT / "artifacts")
    b = _drive(ROOT / "config", ROOT / "artifacts")
    # 强断言：两次从零回放的投递、每个体 state 字节、渲染帧 ops、trace 全部逐字节一致
    assert a["deliveries"] == b["deliveries"] and a["deliveries"]
    assert a["states"] == b["states"] and a["states"]
    assert a["frames"] == b["frames"] and a["frames"]
    assert a["trace"] == b["trace"]
    # 且快照输出可被另一引擎恢复出逐字节相同 state
    now = [5.0]
    r1 = spawn(clock=lambda: now[0], config_dir=ROOT / "config", artifacts_dir=ROOT / "artifacts")
    r2 = spawn(clock=lambda: now[0], config_dir=ROOT / "config", artifacts_dir=ROOT / "artifacts")
    r1["engine"].publish("market.bars", r1["engine"]._envelope("Event", "BarEvent", "probe", {"symbol": "X", "seq": 9, "price": 123.0}, 5.0))
    r1["engine"].deliver()
    r1["engine"].snapshot()
    r2["engine"].snapshots = r1["engine"].snapshots
    r2["engine"].restore()
    for bid, body in r1["engine"].bodies.items():
        assert canonical(body.state) == canonical(r2["engine"].bodies[bid].state), bid
