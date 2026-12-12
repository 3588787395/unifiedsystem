# -*- coding: utf-8 -*-
"""任务 5 逐流 verdict 测试：参数化 107 流（任务 11 重锚：＋1 新流，旧值 106；任务 10 曾＋5，旧值 100），每流三项 verdict。

【流｜verdict 项｜R-FXX-NNN】标注模式：逐流 R 溯源引用存于
_expected_streams.EXPECTED_STREAMS[<stream>]["headline_rs"]（r_candidates 头三条；
无候选的 5 条流以 GR-STREAM＋域池兜底，见 FALLBACK_STREAMS），并由任务 5
verdict 表（task5/stream-verdicts.md）逐流标注 R-FXX-NNN。

① 到达【流｜①到达｜headline_rs】：探针事件经真实总线注入 → 单帧推进 →
   断言期望宿按订阅表顺序全部收到（TraceRecorder: delivered→processed、
   bodies 顺序＝订阅顺序、宿调用 inputs≥1）。timer.ticks 走活定时路径
   （真实 TimerHeap._tick 供给，逐宿覆盖与过滤断言见 _assert_timer_ticks_arrival；
   机制级证据见 test_anomaly_adjudication.py）。
   无订阅者流（E1/E3）的到达判定为悬空观测：探针被流接受、被批次排空、
   但永不投递（trace 状态停在 queued、bodies 恒空）——断链/悬空检出。
② 载荷语义【流｜②载荷六元组｜headline_rs】：运行时 StreamSpec 六元组逐项
   断言（schema_kinds/key/order/buffer/semantics/capacity 与矩阵一致）
   ＋行为级验证：FIFO 压入序＝在队序；容量上界＝capacity，Bounded 满计背压、
   Latest 满计丢弃（深度恰为 capacity）。
③ R 溯源【流｜③R 溯源｜headline_rs】：r_general 池非空；r_candidates 计数
   与矩阵一致；无候选流恰好为 FALLBACK_STREAMS 五条（ctl/market.tick/
   order.book/factor.turnover/field.update.delta → GR-STREAM＋域池兜底）。
"""
from __future__ import annotations

import pytest

from _expected_streams import EXPECTED_STREAMS
from _probe_events import PROBE_EVENTS

#: r_candidates 为空的 5 条流（矩阵 streams_with_empty_r_candidates）：
#: 以 r_general 池（GR-STREAM＋域池）兜底完成 R 溯源。
FALLBACK_STREAMS = {
    "ctl",
    "market.tick",
    "order.book",
    "factor.turnover",
    "field.update.delta",
}

#: 活定时覆盖帧数：全部注册定时 interval ≤ 5.0s，6 帧 × 1.2s ＝ 7.2s 全覆盖。
LIVE_TIMER_FRAMES = 6


def _assert_probe_arrival(harness, stream_id, exp, recipe):
    """① 到达（有宿流）：单探针 → 一帧 → 全宿按序收到且真实处理。"""
    event, accepted = harness.submit_probe(stream_id, recipe, "arr")
    assert accepted, "【%s｜①到达】探针被背压拒绝（容量异常）" % stream_id
    harness.iterate()
    record = harness.event_record(event.id)
    assert record is not None, "【%s｜①到达】探针事件未被追踪" % stream_id
    assert record["status"] == "processed", (
        "【%s｜①到达】未处理完成（status=%r）" % (stream_id, record["status"])
    )
    assert record["bodies"] == exp["sink"], (
        "【%s｜①到达】宿列表/顺序与真实接线不符：got=%r want=%r"
        % (stream_id, record["bodies"], exp["sink"])
    )
    for sink in exp["sink"]:
        call = harness.last_call(sink)
        assert call is not None and call["inputs"] >= 1, (
            "【%s｜①到达】宿 %s 无调用记录" % (stream_id, sink)
        )


def _assert_dangling_arrival(harness, stream_id, exp, recipe):
    """① 到达（无宿流 E1/E3）：悬空观测——接受、排空、永不投递。"""
    queue = harness.queue(stream_id)
    depth_before = queue.stats()["depth"]
    event, accepted = harness.submit_probe(stream_id, recipe, "arr")
    assert accepted, "【%s｜①到达】探针被背压拒绝" % stream_id
    assert queue.stats()["depth"] == depth_before + 1
    harness.iterate()
    record = harness.event_record(event.id)
    assert record is not None, "【%s｜①到达】探针事件未被追踪" % stream_id
    assert record["status"] == "queued", (
        "【%s｜①到达】无订阅者流出现投递（status=%r）——接线与矩阵不符"
        % (stream_id, record["status"])
    )
    assert record["bodies"] == [], (
        "【%s｜①到达】无订阅者流竟有宿收到（bodies=%r）" % (stream_id, record["bodies"])
    )
    assert queue.stats()["depth"] == 0, "【%s｜①到达】批次未排空" % stream_id
    # 接线事实复核：生产者/订阅者与真实编译一致（E3 有源；E1 无源）
    assert harness.producers_of(stream_id) == exp["source"], (
        "【%s｜①到达】生产者接线与事实不符：got=%r want=%r"
        % (stream_id, harness.producers_of(stream_id), exp["source"])
    )
    assert harness.subscribers_of(stream_id) == [], (
        "【%s｜①到达】订阅者非空（%r）" % (stream_id, harness.subscribers_of(stream_id))
    )


def _assert_timer_ticks_arrival(harness, exp):
    """① 到达（timer.ticks）：活定时真实供给——TimerHeap._tick → 真实 Tmr 事件
    → 全宿按过滤规则收到。机制级 E2 证据见 test_anomaly_adjudication.py。"""
    registered = harness.register_real_timers()
    assert registered >= 1, "活定时注册数异常"
    harness.advance_and_iterate(1.2, frames=LIVE_TIMER_FRAMES)
    tmr = harness.records_where(
        lambda r: r.get("stream") == "timer.ticks" and r["cat"] == "Tmr"
    )
    assert tmr, "【timer.ticks｜①到达】活定时未供给任何 timer.tick 事件"
    for record in tmr:
        assert record["kind"] == "timer.tick", (
            "【timer.ticks｜①到达】kind 异常：%r" % record["kind"]
        )
        assert record["status"] == "processed", (
            "【timer.ticks｜①到达】事件未处理完成（%r）" % record["status"]
        )
        # 过滤宿只收自身 subject 的定时事件（view.dynamic_graph 无过滤全收）
        for body_id in record["bodies"]:
            if body_id != "view.dynamic_graph":
                assert record["subject"] == body_id, (
                    "【timer.ticks｜①到达】过滤宿收到他人 subject：%r -> %r"
                    % (record["subject"], body_id)
                )
    received = {sink: 0 for sink in exp["sink"]}
    for record in tmr:
        for body_id in record["bodies"]:
            if body_id in received:
                received[body_id] += 1
    missing = [sink for sink, count in received.items() if count == 0]
    assert not missing, "【timer.ticks｜①到达】宿未收到定时事件：%r" % missing
    assert received["view.dynamic_graph"] >= 1, (
        "【timer.ticks｜①到达】view.dynamic_graph（无过滤）未全收"
    )


def _assert_fifo_and_capacity(harness, stream_id, exp, recipe):
    """② 行为级：FIFO 压入序＝在队序；容量上界＝capacity（背压/丢弃精确计数）。"""
    queue = harness.queue(stream_id)
    # FIFO：3 枚探针压入序＝在队序（含既有在队事件时按自身子序列断言）
    fifo_events = []
    for _ in range(3):
        event, accepted = harness.submit_probe(stream_id, recipe, "fifo")
        assert accepted, "【%s｜②载荷六元组】FIFO 探针被拒绝" % stream_id
        fifo_events.append(event)
    order = [e.id for e in queue.peek()]
    mine = [e.id for e in fifo_events]
    assert [i for i in order if i in set(mine)] == mine, (
        "【%s｜②载荷六元组】FIFO 压入序≠在队序" % stream_id
    )
    harness.iterate()
    # 容量：压入 capacity+2，Bounded 拒满计背压 / Latest 覆盖最旧计丢弃
    depth0 = len(queue.peek())
    pushed0, bp0, dr0 = queue.pushed, queue.backpressure, queue.dropped
    for _ in range(queue.spec.capacity + 2):
        harness.submit_probe(stream_id, recipe, "cap")
    assert queue.pushed == pushed0 + queue.spec.capacity + 2, (
        "【%s｜②载荷六元组】压入计数不符" % stream_id
    )
    if exp["buffer"] == "Bounded":
        assert queue.backpressure == bp0 + depth0 + 2, (
            "【%s｜②载荷六元组】Bounded 背压计数不符：got=%d want=%d"
            % (stream_id, queue.backpressure, bp0 + depth0 + 2)
        )
        assert queue.dropped == dr0
    else:
        assert queue.dropped == dr0 + depth0 + 2, (
            "【%s｜②载荷六元组】Latest 丢弃计数不符：got=%d want=%d"
            % (stream_id, queue.dropped, dr0 + depth0 + 2)
        )
        assert queue.backpressure == bp0
    assert len(queue.peek()) == queue.spec.capacity, (
        "【%s｜②载荷六元组】深度≠capacity" % stream_id
    )
    harness.iterate()


@pytest.mark.parametrize("stream_id", sorted(EXPECTED_STREAMS))
def test_stream_verdict(stream_id, harness):
    """【流｜verdict 三项｜headline_rs】单流 verdict：①到达 ②载荷六元组 ③R 溯源。"""
    exp = EXPECTED_STREAMS[stream_id]
    recipe = PROBE_EVENTS[stream_id]

    # ① 到达
    if stream_id == "timer.ticks":
        _assert_timer_ticks_arrival(harness, exp)
    elif exp["sink"]:
        _assert_probe_arrival(harness, stream_id, exp, recipe)
    else:
        _assert_dangling_arrival(harness, stream_id, exp, recipe)

    # ② 载荷语义六元组（运行时 spec 与矩阵逐项一致）
    spec = harness.spec(stream_id)
    assert sorted(spec.schema) == exp["schema_kinds"], (
        "【%s｜②载荷六元组】schema_kinds 不符：got=%r want=%r"
        % (stream_id, sorted(spec.schema), exp["schema_kinds"])
    )
    assert spec.key == exp["key"], "【%s｜②载荷六元组】key 不符" % stream_id
    assert spec.order == exp["order"], "【%s｜②载荷六元组】order 不符" % stream_id
    assert spec.buffer == exp["buffer"], "【%s｜②载荷六元组】buffer 不符" % stream_id
    assert spec.semantics == exp["semantics"], (
        "【%s｜②载荷六元组】semantics 不符" % stream_id
    )
    assert spec.capacity == exp["capacity"], (
        "【%s｜②载荷六元组】capacity 不符：got=%r want=%r"
        % (stream_id, spec.capacity, exp["capacity"])
    )
    _assert_fifo_and_capacity(harness, stream_id, exp, recipe)

    # ③ R 溯源（矩阵只读依据的内嵌冻结事实；无候选流以 GR-STREAM＋域池兜底）
    assert exp["r_general"], "【%s｜③R 溯源】r_general 池为空" % stream_id
    if stream_id in FALLBACK_STREAMS:
        assert exp["r_candidates_count"] == 0, (
            "【%s｜③R 溯源】兜底流 r_candidates 非空" % stream_id
        )
        assert "GR-STREAM" in exp["r_general"], (
            "【%s｜③R 溯源】兜底流缺 GR-STREAM 池" % stream_id
        )
    else:
        assert exp["r_candidates_count"] > 0 and exp["headline_rs"], (
            "【%s｜③R 溯源】r_candidates 缺失且不在兜底名单" % stream_id
        )


def test_fallback_streams_exactly_match_empty_candidates():
    """【流｜③R 溯源】兜底名单恰为 r_candidates 为空的流集（矩阵一致性守卫）。"""
    empty = {
        stream_id
        for stream_id, exp in EXPECTED_STREAMS.items()
        if exp["r_candidates_count"] == 0
    }
    assert empty == FALLBACK_STREAMS, "无候选流集与兜底名单不一致：%r" % (empty ^ FALLBACK_STREAMS)
