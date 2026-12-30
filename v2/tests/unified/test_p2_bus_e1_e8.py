"""P2：基线事件总线 E1–E8 行为（幂等/顺序/delta 基线/有界背压 pending/不可变）。"""
from __future__ import annotations

import pytest

from v2.engine.bus import Bus
from v2.engine.envelope import freeze


def _bus():
    b = Bus()
    b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot", "capacity": 1,
               "pendingCapacity": 2, "backpressure": "block"})
    return b


def test_e4_idempotency_drops_duplicate_before_execution():
    b = _bus()
    ev = {"id": "e1", "seq": 1, "payload": {"x": 1}, "meta": {"idempotencyKey": "k1"}}
    assert b.publish("s", ev) == "ok"
    assert b.publish("s", ev) == "duplicate"
    assert b.stats()["s"]["sent"] == 1 and b.stats()["s"]["queued"] == 1
    assert b.stats()["s"]["duplicates"] == 1
    b.next_batch()
    assert b.publish("s", ev) == "duplicate"


def test_e5_out_of_order_seq_rejected_and_stream_unchanged():
    b = _bus()
    assert b.publish("s", {"seq": 2, "payload": {"x": 1}}) == "ok"
    before = b.stats()["s"]
    with pytest.raises(ValueError, match="乱序"):
        b.publish("s", {"seq": 1, "payload": {"x": 2}})
    assert b.stats()["s"]["queued"] == before["queued"]
    assert b.stats()["s"]["order_rejections"] == 1


def test_e1_payload_semantics_cannot_switch_and_delta_requires_baseline():
    b = Bus()
    b.declare({"name": "s", "schema": "X", "payloadSemantics": "snapshot"})
    with pytest.raises(ValueError, match="不可运行期切换"):
        b.declare({"name": "s", "schema": "X", "payloadSemantics": "delta", "deltaBaseline": "snap"})
    with pytest.raises(ValueError, match="deltaBaseline"):
        b.declare({"name": "d", "schema": "X", "payloadSemantics": "delta"})


def test_e2_delta_baseline_mismatch_resync_and_generation_advances():
    b = Bus()
    b.declare({"name": "d", "schema": "X", "payloadSemantics": "delta", "deltaBaseline": "snapshot0"})
    assert b.publish("d", {"seq": 1, "payload": {"base_generation": 0, "changes": {"x": 1}}}) == "ok"
    assert b.publish("d", {"seq": 2, "payload": {"base_generation": 1, "changes": {"x": 2}}}) == "ok"
    assert b.publish("d", {"seq": 3, "payload": {"base_generation": 0, "changes": {"x": 9}}}) == "resync"
    assert b.publish("d", {"seq": 4, "payload": {"changes": {"x": 9}}}) == "resync"
    assert b.stats()["d"]["queued"] == 2 and b.stats()["d"]["resync_requests"] == 2


def test_e7_block_retains_bounded_pending_and_drains_without_loss():
    b = _bus()
    assert b.publish("s", {"seq": 1, "payload": {"i": 1}}) == "ok"
    assert b.publish("s", {"seq": 2, "payload": {"i": 2}}) == "block"
    assert b.publish("s", {"seq": 3, "payload": {"i": 3}}) == "block"
    # pending 满（2）再投递：有界丢弃并计数，不无限增长
    assert b.publish("s", {"seq": 4, "payload": {"i": 4}}) == "block"
    assert b.stats()["s"]["pending"] == 2 and b.stats()["s"]["dropped"] == 1
    batch1 = [e["payload"]["i"] for name, e in b.next_batch() if name == "s"]
    assert batch1 == [1]
    batch2 = [e["payload"]["i"] for name, e in b.next_batch() if name == "s"]
    assert batch2 == [2]
    batch3 = [e["payload"]["i"] for name, e in b.next_batch() if name == "s"]
    assert batch3 == [3]


def test_e6_fanout_shares_same_frozen_event_reference():
    b = _bus()
    b.subscribe("a", "s"); b.subscribe("b", "s")
    ev = {"seq": 1, "payload": {"nested": {"x": 1}}}
    assert b.publish("s", ev) == "ok"
    batch = b.next_batch()
    assert len(batch) == 1 and batch[0][0] == "s"
    frozen = batch[0][1]
    assert frozen["payload"] == {"nested": {"x": 1}}
    with pytest.raises(TypeError):
        frozen["payload"]["nested"]["x"] = 2
    assert isinstance(freeze(ev), dict)


def test_subscription_entry_stores_filter_backpressure_contract_and_engine_filters_delivery():
    b = _bus()
    b.subscribe("a", "s", backpressure="block", filter={"kind": "Keep"})
    entry = b.subscription_entry("s", "a")
    assert entry["filter"] == {"kind": "Keep"}
    assert entry["backpressure"] == "block"
    assert entry["contract"]["schema"] == "X" and entry["contract"]["payloadSemantics"] == "snapshot"
    with pytest.raises(ValueError, match="订阅背压与流契约冲突"):
        b.subscribe("bad", "s", backpressure="drop")
    assert "bad" not in b.subscribers("s")
    # 同引擎实测：filter 不匹配的事件不投递给该订阅者
    from v2.engine.engine import Engine
    from v2.engine.snapshot import SnapshotStore
    from v2.engine.timer import TimerHeap
    eb = Bus()
    eb.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot", "backpressure": "block"})
    eng = Engine(eb, TimerHeap(), SnapshotStore(), lambda: 0.0)
    seen = []
    class Probe:
        id = "probe"; version = "1.0.0"; state = {}
        def fn(self, state, events):
            seen.extend(e["kind"] for e in events)
            return state, []
    eng.add_body(Probe())
    eng.bus.subscribe("probe", "in", filter={"kind": "Keep"})
    eng.publish("in", eng._envelope("Event", "Drop", "t", {}, 0.0))
    eng.publish("in", eng._envelope("Event", "Keep", "t", {}, 0.0))
    assert eng.deliver() == 1
    assert seen == ["Keep"]
    assert eng.bus.subscription_entry("in", "probe")["filter"] == {"kind": "Keep"}
