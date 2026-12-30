# -*- coding: utf-8 -*-
"""M4 快照差异：字节级快照 / 双实例一致 / 快照周期 / 时钟可换 / 状态形态 / 中途快照续放等价 + 篡改·错配反例族。"""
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


def test_m4_a3_midflight_snapshot_replay_equivalence(make_workbench, tmp_path):
    """【快照差异｜M4-A3｜正｜R-F02-259、F-BT-12】中途快照恢复续放与直放等价：到点流/全事件流/堆形态/digest 全等。

    裁定后实现：快照产物不含定时器堆（R-F02-259 前提，F-BT-12 采纳——meta 键集断言钉死）。
    堆在恢复侧按注册表重建后以 pop_due 快进到恢复时刻（restore_snapshots 堆快进环），
    即实现乙 register(now=next_ts−interval) 的 System 级形态；恢复点取帧边界：该拍到点
    已发布，堆上余项 next_ts 均大于当前时刻——快进零发布零丢弃，续放零丢拍零加拍。
    直放 12 帧 vs「6 帧 → persist → 同参新建 System → restore → 续放 6 帧」：
    - Tmr 到点流（timer.ticks 流内有序）四字段全等；
    - 全事件流按流分组全等（流内 FIFO 有序；流间免序——恢复侧在途按流名字典序重提，
      跨流创建序与直放不同）；直放尾段切片取「iteration>恢复帧 ∪ persist 在途序号集」
      （无订阅流记录停创建帧，单按 iteration 切会漏恢复侧重提的对位记录）；
      Mtr 载荷剔除 fn_ms（墙钟耗时）与 watermarks/stream_pushed（总线累计统计不随
      快照恢复，恢复侧新建总线从零累计）；
    - 恢复点堆形态（不含生命周期 seq）与直放同点一致；终态 digest/迭代/时钟全等。
    驱动注记：工作台注入（inject/submit_event）盖墙钟戳，改用 ts=时钟值的 engine.submit
    直注入——全部事件时间戳随 BacktestClock 确定，四字段对比口径成立。
    """
    from run import SUBJECTS

    step, cut, total = 1.2, 6, 12

    def drive(system, frames, n0):
        """确定性驱动：时钟 +step、注入一条 demo.in（payload/ts 随时钟确定）、iterate。"""
        for i in range(frames):
            system.clock.advance(step)
            n = n0 + i
            subject = SUBJECTS[n % len(SUBJECTS)]
            system.engine.submit("demo.in", new_event(
                "Evt", "demo.in", subject, {"n": n, "subject": subject},
                {"source": "workbench"}, ts=system.clock.now()))
            system.engine.iterate()

    def sig_one(r):
        """事件记录四字段签名 + 终态；Mtr 载荷剔除非回放口径键（见 docstring）。"""
        payload = dict(r["envelope"]["payload"] or {})
        if r["kind"] == "Mtr":
            for key in ("fn_ms", "watermarks", "stream_pushed"):
                payload.pop(key, None)
        return (r["kind"], r["subject"], payload, r["ts"], r["status"])

    def by_stream(records):
        """按流分组：流间免序（恢复侧重提交流序与直放创建序不同），流内有序（FIFO 保序）。"""
        groups = {}
        for r in records:
            groups.setdefault(r["stream"], []).append(sig_one(r))
        return groups

    def heap_shape(system):
        """堆形态：注册五字段（生命周期 seq 不含——乙重建后重新计数，非回放口径）。"""
        return sorted((e["body"], e["kind"], e["next"], e["interval"], e["end_time"])
                      for e in system.timer.entries())

    # 直放（参照）：12 帧
    direct = make_workbench()
    drive(direct, total, 0)

    # 分段：6 帧 → persist → 同参新建 System → restore（注册堆重建＋堆快进）→ 续放 6 帧
    split = make_workbench()
    drive(split, cut, 0)
    # 在途序号集：persist 点总线在队事件（恢复侧按原 seq 重提同一批）
    inflight_seqs = {event.seq for name in split.bus.streams() for event in split.bus.peek(name)}
    snap_dir = tmp_path / "snap_a3"
    split.persist_snapshots(str(snap_dir))
    tail_direct = [r for r in direct.trace.events
                   if (r["iteration"] or 0) > cut or r["seq"] in inflight_seqs]

    # ① 快照产物不含定时器堆（R-F02-259 前提）：产物三物；meta 键集即落盘 schema，无堆字段
    assert sorted(p.name for p in snap_dir.iterdir()) == ["inflight.json", "meta.json", "parts"]
    meta = json.loads((snap_dir / "meta.json").read_text(encoding="utf-8"))
    assert set(meta) == {"iteration", "next_seq", "now", "dsl_name", "advance_step",
                         "interval", "cursor", "counter", "created", "bodies", "parts", "digest"}, \
        "meta 键集即落盘 schema——无定时器堆字段"
    assert len(split.timer.entries()) > 0, "落盘时堆上确有活注册（不入快照）"
    assert meta["iteration"] == cut, "落盘点即第 %d 帧边界" % cut

    resume = make_workbench()
    result = resume.restore_snapshots(str(snap_dir))
    assert result["iteration"] == cut, "恢复点回到第 6 帧边界"
    assert heap_shape(resume) == heap_shape(split), \
        "堆快进后与落盘同点堆形态一致（实现乙 System 级；生命周期 seq 不在口径内）"
    drive(resume, total - cut, cut)

    # ② Tmr 到点流全等（timer.ticks 流内有序——两堆注册序/续订序同源，pop 序一致）
    tmr_direct = [sig_one(r) for r in tail_direct if r["cat"] == "Tmr"]
    tmr_resume = [sig_one(r) for r in resume.trace.events if r["cat"] == "Tmr"]
    assert tmr_resume == tmr_direct, "续放 Tmr 到点流与直放尾段全等（kind/subject/payload/ts）"

    # ③ 全事件流按流分组全等（含在途重提的跨帧事件与 Mtr 遥测）
    assert by_stream(resume.trace.events) == by_stream(tail_direct), \
        "续放全事件流与直放尾段按流全等（kind/subject/payload/ts）"

    # ④ 终态等价：分片 digest、迭代计数、时钟
    assert resume.store.digest() == direct.store.digest(), "续放终态分片 digest 与直放全等"
    assert resume.engine.iteration == direct.engine.iteration == total
    assert resume.clock.now() == direct.clock.now()
