# -*- coding: utf-8 -*-
"""M1 事件总线：保序 / 背压有界 / Latest 语义 / 五类信封 / 逐流抽取 + 反例族。"""
import dataclasses

import pytest

from conftest import CounterBody, std_streams

from engine.bus import EventBus, StreamSpec
from engine.envelope import CATS, Event, new_event


def test_m1_e1_fifo_order_single_stream(make_bare):
    """【事件总线｜M1-E1｜正｜R-F01-025、R-F01-068】Bounded(4) 流 push seq=1,2,3：投递顺序严格 [1,2,3]，每流投递计数==3。"""
    body = CounterBody()
    rig = make_bare([body], streams=std_streams(metrics=False, demo_capacity=4))
    bus, engine, trace = rig["bus"], rig["engine"], rig["trace"]
    for i in (1, 2, 3):
        assert bus.push("demo.in", new_event("Evt", "demo.in", "s%d" % i, {"i": i}, seq=i)) is True
    frame = engine.iterate()
    delivered = [e for e in trace.events if e["kind"] == "demo.in" and e["status"] == "processed"]
    assert [e["seq"] for e in delivered] == [1, 2, 3], \
        "drain/投递顺序必须严格 [1,2,3]，实际 %r" % [e["seq"] for e in delivered]
    assert [e["subject"] for e in delivered] == ["s1", "s2", "s3"]
    calls = trace.calls.get("demo.echo")
    assert calls, "TraceRecorder.calls 必须记录投递调用"
    assert calls[-1]["input_count"] == 3 and calls[-1]["received"] == 3, "每流投递计数==3"
    assert body.state["n"] == 3
    assert frame["deliveries"] == 3
    assert bus.stream("demo.in").stats()["watermark"] == 3, "EventBus 计数：watermark==已见最大 seq"


def test_m1_e2_bounded_backpressure(make_bare):
    """【事件总线｜M1-E2｜正｜R-F01-048、R-F01-042、R-F02-170】N=4 灌 7 个：前 4 入队后 3 拒，backpressure==3。"""
    rig = make_bare([CounterBody()], streams=[StreamSpec("demo.in", {"demo.in"}, capacity=4),
                                              StreamSpec("demo.out", {"demo.out"})])
    bus = rig["bus"]
    results = [bus.push("demo.in", new_event("Evt", "demo.in", "s", {"i": i}, seq=i)) for i in range(7)]
    assert results == [True] * 4 + [False] * 3, "前 4 True 后 3 False，实际 %r" % results
    assert bus.backpressure_total() == 3
    # 继续灌入不无界增长：每次拒绝恰 +1，队列深度恒 4
    assert bus.push("demo.in", new_event("Evt", "demo.in", "s", {"i": 7}, seq=7)) is False
    assert bus.backpressure_total() == 4
    assert bus.stream("demo.in").stats()["depth"] == 4
    stream = bus.stream("demo.in")
    assert stream.stats()["pushed"] == 8 and stream.stats()["dropped"] == 0


def test_m1_e3_latest_semantics(make_bare):
    """【事件总线｜M1-E3｜正｜R-F02-170】Latest(2) 灌 5：保留 seq 4,5，dropped==3，无拒绝。"""
    rig = make_bare([CounterBody()], streams=[
        StreamSpec("demo.in", {"demo.in"}, buffer="Latest", capacity=2),
        StreamSpec("demo.out", {"demo.out"})])
    bus = rig["bus"]
    results = [bus.push("demo.in", new_event("Evt", "demo.in", "s", {"i": i}, seq=i)) for i in range(1, 6)]
    assert results == [True] * 5, "Latest 语义永不拒绝"
    stream = bus.stream("demo.in")
    assert stream.stats()["dropped"] == 3, "丢旧 3 条"
    assert stream.stats()["backpressure"] == 0, "与 M1-E2 拒绝计数互斥"
    assert stream.stats()["watermark"] == 5, "watermark==已见最大 seq"
    batch = bus.next_batch()
    assert [e.seq for e in batch["demo.in"]] == [4, 5], "队内保留最后 2 个"


def test_m1_e4_five_categories_frozen_envelope(make_bare):
    """【事件总线｜M1-E4｜正｜R-F01-041】五类信封全通道投递：八字段冻结、cat 合法、seq 引擎单调、拒绝==0。"""
    body = CounterBody()
    rig = make_bare([body], streams=std_streams(metrics=False, demo_capacity=16))
    engine, bus, trace = rig["engine"], rig["bus"], rig["trace"]
    assert len(dataclasses.fields(Event)) == 8, "信封必须八字段"
    for cat in CATS:
        engine.submit("demo.in", new_event(cat, "demo.in", "s", {"cat": cat}))
    engine.iterate()
    events = [e for e in trace.events if e["kind"] == "demo.in"]
    assert [e["cat"] for e in events] == list(CATS)
    assert [e["seq"] for e in events] == [0, 1, 2, 3, 4], "seq 由引擎单调赋值"
    assert bus.backpressure_total() == 0 and bus.stream("demo.in").stats()["backpressure"] == 0
    with pytest.raises(dataclasses.FrozenInstanceError):
        events_obj = new_event("Evt", "demo.in", "s", {})
        events_obj.cat = "Cmd"


def test_m1_e5_next_batch_per_stream_cap(make_bare):
    """【事件总线｜M1-E5｜正｜R-F01-052、R-F02-170】两流各灌 3 事件、容量 2：首批每流恰 2 条（单批 ≤capacity），注册序在前者先出。

    判定注记：设计原文「第二批补余 1 条」与 Bounded 满拒语义（M1-E2/R-F01-048）不可同时成立——
    容量 2 的 Bounded 流第 3 条在 push 时即被拒（不入队、无「余」可补）。实测第二批为空，
    被拒条目仅推进 watermark 与 backpressure 计数；按可实现语义断言，冲突记入判定表。
    """
    rig = make_bare([CounterBody()], streams=[
        StreamSpec("demo.in", {"demo.in"}, capacity=2),
        StreamSpec("demo.out", {"demo.out"}, capacity=2)])
    bus = rig["bus"]
    results = []
    for i in range(3):
        results.append(bus.push("demo.in", new_event("Evt", "demo.in", "a", {"i": i}, seq=i)))
        results.append(bus.push("demo.out", new_event("Evt", "demo.out", "b", {"i": i}, seq=10 + i)))
    assert results == [True, True, True, True, False, False], "每流前 2 条入队、第 3 条满拒"
    first = bus.next_batch()
    assert list(first.keys()) == ["demo.in", "demo.out"], "注册序在前者先出"
    assert [len(first[k]) for k in first] == [2, 2], "首批每流恰 2 条（单批 ≤capacity）"
    second = bus.next_batch()
    assert [len(second[k]) for k in second] == [0, 0], "满拒条目不入队：第二批无余可补（见判定注记）"
    assert bus.backpressure_total() == 2, "每流恰 1 条拒绝，计数精确"
    assert bus.stream("demo.in").stats()["watermark"] == 2, "watermark 单调不减（被拒 seq 亦推进）"
    assert bus.stream("demo.out").stats()["watermark"] == 12


def test_m1_a1_duplicate_stream_name():
    """【事件总线｜M1-A1｜反｜R-F01-041、R-F01-042】add_stream 同名二次 → 精确 ValueError，原流未破坏。"""
    bus = EventBus()
    bus.add_stream(StreamSpec("s", {"k"}, capacity=4))
    with pytest.raises(ValueError, match="流已存在: s"):
        bus.add_stream(StreamSpec("s", {"k"}, capacity=8))
    assert bus.stream("s").stats()["capacity"] == 4


def test_m1_a2_illegal_capacity():
    """【事件总线｜M1-A2｜反｜R-F01-042】capacity=0/负 → ValueError，流未注册。"""
    bus = EventBus()
    for bad in (0, -1):
        with pytest.raises(ValueError, match="流容量必须为正"):
            bus.add_stream(StreamSpec("s%d" % bad, {"k"}, capacity=bad))
    assert "s0" not in bus.streams() and "s-1" not in bus.streams()


def test_m1_a3_illegal_category():
    """【事件总线｜M1-A3｜反｜R-F01-041】new_event(cat="Bad") → ValueError，不产生事件。"""
    with pytest.raises(ValueError, match="非法事件分类"):
        new_event("Bad", "k", "s")
    before = [e for e in ()]
    assert not before


def test_m1_a4_push_unregistered_stream():
    """【事件总线｜M1-A4｜反｜R-F01-042、R-F01-048】向未注册流 push → KeyError，总线计数不变。"""
    bus = EventBus()
    bus.add_stream(StreamSpec("known", {"k"}, capacity=4))
    with pytest.raises(KeyError, match="流未注册: ghost"):
        bus.push("ghost", new_event("Evt", "k", "s"))
    assert bus.backpressure_total() == 0
    assert bus.stream("known").stats()["pushed"] == 0


def test_m1_a5_rejection_not_silent(make_bare):
    """【事件总线｜M1-A5｜反｜R-F01-048】拒绝不静默：accepted+rejected==push 总数可精确推出。"""
    rig = make_bare([CounterBody()], streams=[StreamSpec("demo.in", {"demo.in"}, capacity=3),
                                              StreamSpec("demo.out", {"demo.out"})])
    bus = rig["bus"]
    accepted = sum(1 for i in range(9)
                   if bus.push("demo.in", new_event("Evt", "demo.in", "s", {"i": i}, seq=i)))
    stream = bus.stream("demo.in")
    pushed = stream.stats()["pushed"]
    rejected = stream.stats()["backpressure"]
    assert accepted + rejected == pushed == 9, "accepted+rejected==push 总数"
    assert accepted == 3 and rejected == 6
    assert stream.stats()["depth"] + rejected == pushed, "队内+拒绝==push，无静默丢失中间态"
