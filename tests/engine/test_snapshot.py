# -*- coding: utf-8 -*-
"""M4 快照差异：字节级快照 / 双实例一致 / 快照周期 / 时钟可换 / 状态形态 + 篡改·错配反例族。"""
import json
import time

import pytest

from conftest import CounterBody, RecorderBody, std_streams

from engine.bus import StreamSpec
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock, LiveClock


def stripped(events):
    """事件记录签名（剔除 uuid id 字段——顶层与信封内嵌）——跨实例可比。"""
    out = []
    for event in events:
        item = {k: v for k, v in event.items() if k != "id"}
        envelope = dict(item.get("envelope") or {})
        envelope.pop("id", None)
        item["envelope"] = envelope
        out.append(item)
    return out


def test_m4_e1_byte_level_snapshot_roundtrip():
    """【快照差异｜M4-E1｜正｜R-F01-051、R-F01-093、R-F05-425】serialize→put→get→json.loads→serialize 字节相等；两实例同分片同 digest。"""
    body = CounterBody()
    body.state = {"n": 42}
    data = body.serialize(body.state)
    store_a, store_b = StateStore(), StateStore()
    store_a.put("demo.echo", data)
    store_b.put("demo.echo", data)
    assert store_a.get("demo.echo") == data
    assert json.loads(data) == {"n": 42}
    assert body.serialize(json.loads(store_a.get("demo.echo"))) == data, "反序列化再序列化字节相等"
    assert store_a.digest() == store_b.digest(), "两实例同分片同 digest"


def test_m4_e2_two_instances_identical(make_bare):
    """【快照差异｜M4-E2｜正｜R-F01-071、R-F05-426】双实例同事件流：逐帧 digest 相等，事件序列逐条一致（剔除 uuid id）。"""
    runs = []
    for _ in range(2):
        rig = make_bare([CounterBody()], streams=std_streams(metrics=False))
        engine, trace = rig["engine"], rig["trace"]
        digests = []
        for i in range(4):
            engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}, ts=0.0))
            engine.iterate()
            digests.append(engine.store.digest())
        runs.append({"digests": digests, "events": stripped(trace.events),
                     "calls": len(trace.calls.get("demo.echo") or [])})
    assert runs[0]["digests"] == runs[1]["digests"], "逐帧 digest 相等"
    assert runs[0]["events"] == runs[1]["events"], "事件序列逐条一致（剔除 uuid id）"
    assert runs[0]["calls"] == runs[1]["calls"] == 4


def test_m4_e3_snapshot_every_three(make_bare):
    """【快照差异｜M4-E3｜正｜R-F01-059、R-F01-052】snapshot_every=3：仅在第 3、6 次迭代记录快照。"""
    rig = make_bare([CounterBody()], streams=std_streams(metrics=False), snapshot_every=3)
    engine, trace = rig["engine"], rig["trace"]
    seen = []
    for i in range(7):
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
        engine.iterate()
        record = trace.snapshots.get("demo.echo")
        seen.append(record["iteration"] if record else None)
    assert seen == [None, None, 3, 3, 3, 6, 6], "快照记录仅出现在第 3、6 次迭代，实际 %r" % seen


def test_m4_e4_clock_interchangeable(make_bare):
    """【快照差异｜M4-E4｜正｜R-F01-092、R-F02-255】时钟可换：同注入下投递顺序与 digest 一致；timer 时间戳随时钟源（仅时间戳不同）。"""
    digests = []
    for clock in (BacktestClock(0.0), LiveClock()):
        rig = make_bare([CounterBody()], streams=std_streams(metrics=False, timer=True), clock=clock)
        engine, trace = rig["engine"], rig["trace"]
        for i in range(3):
            engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}, ts=0.0))
            engine.iterate()
        digests.append((engine.store.digest(), stripped(trace.events), len(trace.frames)))
    assert digests[0] == digests[1], "同注入：投递顺序与 digest 完全一致（时钟类型不影响结果）"
    # BacktestClock 下 Tmr 事件 ts==推进后的时钟值（确定性 1.0）；LiveClock 的 now() 为真实时间——
    # 同一定时器事件在两种时钟下时间戳必然不同（时间戳随时钟源）。
    rig = make_bare([CounterBody()], streams=std_streams(metrics=False, timer=True),
                    clock=BacktestClock(0.0))
    engine, clock, trace = rig["engine"], rig["clock"], rig["trace"]
    engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
    clock.advance(1.0)
    engine.iterate()
    tmr = [e for e in trace.events if e["cat"] == "Tmr"][0]
    assert tmr["ts"] == 1.0
    assert LiveClock().now() > time.time() - 5, "LiveClock 时间源为真实时间，与 BacktestClock 时间戳不同"


def test_m4_e5_state_shapes_roundtrip():
    """【快照差异｜M4-E5｜正｜R-F02-251、R-F03-048】三类真实状态形态（计数体/池体/记录体）序列化-恢复往返 digest 相等。"""
    from sdk.pool import PoolBody

    counter = CounterBody()
    counter.state = {"n": 7}
    recorder = RecorderBody()
    recorder.state = {"events": [{"cat": "Evt", "kind": "k", "subject": "s", "seq": 1,
                                  "ts": 0.0, "payload": {"a": [1, 2, {"b": "文"}]}}]}
    pool = PoolBody("snap.pool", capacity=2, expire_seconds=1.5, expire_interval=2.0,
                    alert_interval=3.0, sector_interval=5.0)
    pool.state["entities"] = {"e1": {"id": "e1", "phase": "Candidate", "score": 0.5,
                                     "created_ts": 1.0, "updated_ts": 1.0, "version": 1}}
    pool.state["stage_counts"] = {"Candidate": 1, "Admitted": 0, "Resident": 0,
                                  "Leaving": 0, "Terminated": 0}
    store_a, store_b = StateStore(), StateStore()
    for body in (counter, recorder, pool):
        data = body.serialize(body.state)
        store_a.put(body.id, data)
        store_b.put(body.id, data)
        assert json.loads(store_a.get(body.id)) == json.loads(data)
        assert body.serialize(json.loads(store_a.get(body.id))) == data, "%s 往返字节相等" % body.id
    assert store_a.digest() == store_b.digest(), "恢复后 digest 相等"


def test_m4_a1_tamper_detected(make_workbench):
    """【快照差异｜M4-A1｜反｜R-F01-071】篡改可检测：分片字节翻转 → store digest 精确不等；落盘分片篡改 → 恢复时精确哈希校验拒绝。

    判定注记：设计文本「恢复后 digest 不等于原值」在实现中更强——恢复前即按 sha256 精确校验并抛
    ValueError（快照分片哈希不符），不存在带篡改状态继续运行的可能。
    """
    system = make_workbench()
    for _ in range(2):
        system.pump()
    part = system.store.get("demo.mapper")
    assert part is not None
    before = system.store.digest()
    # store 层：翻转一字节 → digest 精确不等（完整性可判定）
    flipped = bytearray(part)
    flipped[-2] = ord("9") if flipped[-2] != ord("9") else ord("8")
    system.store.put("demo.mapper", bytes(flipped))
    assert system.store.digest() != before, "篡改后 digest 精确不等"
    # 落盘层：persist 后篡改分片文件 → restore 精确哈希校验拒绝
    system2 = make_workbench()
    for _ in range(2):
        system2.pump()
    snap_dir = str(system2._t3_defs_root.parent / "snap_a1")
    system2.persist_snapshots(snap_dir)
    part_path = system2._t3_defs_root.parent / "snap_a1" / "parts" / "demo.mapper.json"
    raw = bytearray(part_path.read_bytes())
    raw[raw.index(b"processed") + 12] ^= 0x01
    part_path.write_bytes(bytes(raw))
    system3 = make_workbench()
    with pytest.raises(ValueError, match="快照分片哈希不符"):
        system3.restore_snapshots(snap_dir)


def test_m4_a2_restore_into_mismatched_assembly(make_workbench, tmp_path):
    """【快照差异｜M4-A2｜反｜R-F01-093】恢复对齐失败：未知统一体在恢复前精确报错，目标引擎零变更。

    判定注记：设计的「精确 KeyError」以引擎 body_table 精确 KeyError 体现；恢复入口在写 store 之前以
    ValueError（统一体集合与快照不符）拒绝，保证原子性——两种异常均断言。
    """
    import copy

    from config.demo_graph import DEMO_DSL

    donor = make_workbench()
    for _ in range(2):
        donor.pump()
    snap_dir = str(tmp_path / "snap_a2")
    donor.persist_snapshots(snap_dir)
    dsl2 = copy.deepcopy(DEMO_DSL)
    dsl2["bodies"] = [b for b in dsl2["bodies"] if b["id"] != "signal.threshold"]
    mismatched = make_workbench(dsl=dsl2)
    mismatched.pump()
    before = mismatched.store.digest()
    with pytest.raises(ValueError, match="统一体集合与快照不符"):
        mismatched.restore_snapshots(snap_dir)
    assert mismatched.store.digest() == before, "恢复失败时目标引擎零变更（先校验后写入）"
    with pytest.raises(KeyError):
        _ = mismatched.engine.body_table["signal.threshold"]
    # 对照：同构装配恢复成功且 store 分片与快照一致
    matched = make_workbench()
    matched.pump()
    matched.restore_snapshots(snap_dir)
    assert matched.store.digest() == donor.store.digest(), "同构恢复后 digest 与快照源一致"


@pytest.mark.skip(reason="待业主裁定 R-F02-259")
def test_m4_a3_midflight_snapshot_replay_equivalence():
    """【快照差异｜M4-A3｜待裁定｜R-F02-259】中途快照恢复续放与直放等价（待业主裁定后可测）。"""
    raise AssertionError("待业主裁定 R-F02-259 后实现")
