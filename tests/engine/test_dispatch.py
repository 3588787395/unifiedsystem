# -*- coding: utf-8 -*-
"""M6 调度：单帧四阶段次序 / 五类同帧 / 背压分批 / Ctrl 图版本切换 / 单帧回放 + 编译期·批中原子·违约反例族。"""
import pytest

from conftest import CounterBody, std_streams

from engine.body import Body
from engine.bus import StreamSpec
from engine.core import ContractError, Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.bus import EventBus
from engine.trace import TraceRecorder
from engine.time_source import BacktestClock


def frames_without_fn_ms(frames):
    return [{k: v for k, v in f.items() if k != "fn_ms"} for f in frames]


def stripped_events(events):
    """事件记录签名（剔除 uuid id 字段——顶层与信封内嵌）——跨实例可比。"""
    out = []
    for item in events:
        record = {k: v for k, v in item.items() if k != "id"}
        envelope = dict(record.get("envelope") or {})
        envelope.pop("id", None)
        record["envelope"] = envelope
        out.append(record)
    return out


def test_m6_e1_single_frame_four_stages(make_bare):
    """【调度｜M6-E1｜正｜R-F02-087、R-F01-052】单帧四阶段次序：定时器 publish → 事件投递 → 快照记录，帧无切换。"""
    rig = make_bare([CounterBody(subscribe=("demo.in", "timer.ticks"))],
                    streams=std_streams(metrics=False, timer=True))
    engine, clock, trace = rig["engine"], rig["clock"], rig["trace"]
    engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
    clock.advance(1.0)
    frame = engine.iterate()
    publishes = [t for t in trace.timer_log() if t["action"] == "publish"]
    assert publishes, "定时器 publish 先行"
    tmr = [e for e in trace.events if e["cat"] == "Tmr"]
    assert tmr, "Tmr 事件同帧投递"
    assert frame["timer_fired"] == 1
    assert frame["deliveries"] >= 1, "Tmr 事件经投递路径调用统一体"
    assert frame["snapshot_bytes"] > 0, "快照在本帧记录"
    assert trace.snapshots.get("demo.echo", {}).get("iteration") == frame["iteration"]
    assert not list(trace.switches), "无图版本切换记录"


def test_m6_e2_five_categories_same_frame(make_bare):
    """【调度｜M6-E2｜正｜R-F01-058、R-F01-041】五类同帧投递：单条 calls 记录 inputs==5，五类走同一投递路径。"""
    body = CounterBody()
    rig = make_bare([body], streams=std_streams(metrics=False, demo_capacity=16))
    engine, trace = rig["engine"], rig["trace"]
    for cat in ("Cmd", "Evt", "St", "Tmr", "Ctrl"):
        engine.submit("demo.in", new_event(cat, "demo.in", "s", {"cat": cat}))
    engine.iterate()
    calls = trace.calls.get("demo.echo") or []
    assert len(calls) == 1, "同帧五事件单次批调用"
    assert calls[0]["inputs"] == 5 and calls[0]["input_count"] == 5 and calls[0]["received"] == 5
    assert body.state["n"] == 5
    processed = [e for e in trace.events if e["kind"] == "demo.in"
                 and e["status"] == "processed"]
    assert len(processed) == 5, "五类全走同一投递路径"


def test_m6_e3_backpressure_batching(make_bare):
    """【调度｜M6-E3｜正｜R-F02-170、R-F01-048】容量 2 流持续灌 6 事件：每帧首批恰抽 capacity=2 条，连续批 2,2,2 分帧消化无丢失，watermark 逐帧推进。

    判定注记：设计「单流积压 3×capacity」与 Bounded 满拒（M1-E2/R-F01-048）互斥——容量 2 的
    Bounded 流最多积压 2 条，第 3 条起在 submit 期被拒、无法留存待后续批。按设计观测点
    「逐批 calls.input_count」「连续批内消化完毕（无丢失）」的可实现读法，逐帧补灌 2 条：每帧批恰 2。
    """
    rig = make_bare([CounterBody()], streams=[
        StreamSpec("demo.in", {"demo.in"}, capacity=2),
        StreamSpec("demo.out", {"demo.out"}, capacity=8)])
    engine, bus, trace = rig["engine"], rig["bus"], rig["trace"]
    delivered = []
    for round_i in range(3):
        for j in range(2):
            engine.submit("demo.in", new_event("Evt", "demo.in", "s",
                                               {"i": round_i * 2 + j}, seq=round_i * 2 + j))
        frame = engine.iterate()
        delivered.append(frame["deliveries"])
        assert bus.stream("demo.in").stats()["backpressure"] == 0, "逐帧补灌不触发满拒"
    assert delivered == [2, 2, 2], "连续批恰 2 条分帧消化"
    calls = trace.calls.get("demo.echo") or []
    assert [c["input_count"] for c in calls] == [2, 2, 2]
    body = engine.body_table["demo.echo"]
    assert body.state["n"] == 6, "无丢失全量投递"
    assert bus.stream("demo.in").stats()["watermark"] == 5, "watermark 逐帧推进至 5"


def test_m6_e4_ctrl_graph_switch_at_batch_boundary(make_bare):
    """【调度｜M6-E4｜正｜R-F01-095、R-F01-099、R-F01-102】Ctrl 事件携带 graph_version：旧图消化当前批，帧尾原子切换，新图自下批生效。"""
    old_body = CounterBody(body_id="v1.body")
    rig = make_bare([old_body], streams=std_streams(metrics=False))
    engine, trace = rig["engine"], rig["trace"]
    engine.submit("demo.in", new_event("Evt", "demo.in", "a", {}))
    frame1 = engine.iterate()
    assert frame1["graph_version"] == "v1" and old_body.fn_calls == 1
    new_body = CounterBody(body_id="v2.body", state={"n": 100})
    engine.stage_graph([new_body], "v2")
    engine.submit("demo.in", new_event("Evt", "demo.in", "b", {}))
    engine.submit("demo.in", new_event("Ctrl", "demo.in", "ctl", {"graph_version": "v2"}))
    frame2 = engine.iterate()
    assert old_body.fn_calls == 2, "切换批仍由旧图消化"
    assert new_body.fn_calls == 0, "新图不在切换批生效"
    assert frame2["graph_version"] == "v2", "帧尾记录新版本号"
    switches = list(trace.switches)
    assert switches and switches[-1]["version"] == "v2", "切换留痕"
    assert set(engine.body_table) == {"v2.body"}, "装配表已切换"
    engine.submit("demo.in", new_event("Evt", "demo.in", "c", {}))
    frame3 = engine.iterate()
    assert new_body.fn_calls == 1 and old_body.fn_calls == 2, "新图自下批生效"
    assert frame3["graph_version"] == "v2"


def test_m6_e5_single_frame_replayable(make_bare):
    """【调度｜M6-E5｜正｜R-F01-035、R-F01-059】单帧颗粒度可回放：两次同构运行帧序列一致（除 fn_ms），digest 与事件流一致。"""
    runs = []
    for _ in range(2):
        rig = make_bare([CounterBody()], streams=std_streams(metrics=False, timer=True))
        engine, trace = rig["engine"], rig["trace"]
        engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
        frames = []
        for i in range(3):
            engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
            rig["clock"].advance(1.0)
            frames.append(engine.iterate())
        runs.append({
            "frames": frames_without_fn_ms(frames),
            "digest": engine.store.digest(),
            "events": stripped_events(trace.events),
        })
    assert runs[0]["frames"] == runs[1]["frames"], "帧序列一致（除 fn_ms）"
    assert runs[0]["digest"] == runs[1]["digest"]
    assert runs[0]["events"] == runs[1]["events"]


def test_m6_a1_mid_batch_switch_atomic(make_bare):
    """【调度｜M6-A1｜反｜R-F01-102】批中切换原子：切换批整批由旧图消化，不存在半批旧半批新。"""
    old_body = CounterBody(body_id="old.body")
    rig = make_bare([old_body], streams=std_streams(metrics=False))
    engine, trace = rig["engine"], rig["trace"]
    new_body = CounterBody(body_id="new.body")
    engine.stage_graph([new_body], "v9")
    engine.submit("demo.in", new_event("Evt", "demo.in", "e1", {}))
    engine.submit("demo.in", new_event("Evt", "demo.in", "e2", {}))
    engine.submit("demo.in", new_event("Ctrl", "demo.in", "ctl", {"graph_version": "v9"}))
    frame = engine.iterate()
    calls = trace.calls.get("old.body") or []
    assert len(calls) == 1 and calls[0]["input_count"] == 3, "整批 3 条（e1+e2+Ctrl）均由旧图单次调用消化"
    assert new_body.fn_calls == 0, "新图零调用——批中不生效"
    assert frame["graph_version"] == "v9"
    engine.submit("demo.in", new_event("Evt", "demo.in", "e3", {}))
    engine.iterate()
    assert new_body.fn_calls == 1, "下一批才由新图处理"


def test_m6_a2_compile_time_duplicates():
    """【调度｜M6-A2｜反｜R-F01-052、R-F01-042】编译期重复 id / 未注册流 → 精确 ValueError，引擎不构造。"""
    body_a = CounterBody(body_id="dup.body")
    body_b = CounterBody(body_id="dup.body")
    bus = EventBus()
    bus.add_stream(StreamSpec("demo.in", {"demo.in"}))
    bus.add_stream(StreamSpec("demo.out", {"demo.out"}))
    with pytest.raises(ValueError, match="统一体 id 重复: dup.body"):
        Engine([body_a, body_b], bus, StateStore(),
               trace_sink=TraceRecorder(), clock=BacktestClock(0.0))
    ghost_sub = Body("ghost.sub", ["ghost.stream"], ["demo.out"], {}, lambda s, e: (s, []),
                     label="幽灵订阅")
    with pytest.raises(ValueError, match="了未注册的流 ghost.stream"):
        Engine([ghost_sub], bus, StateStore(),
               trace_sink=TraceRecorder(), clock=BacktestClock(0.0))
    ghost_prod = Body("ghost.prod", ["demo.in"], ["ghost.out"], {}, lambda s, e: (s, []),
                      label="幽灵产出")
    with pytest.raises(ValueError, match="了未注册的流 ghost.out"):
        Engine([ghost_prod], bus, StateStore(),
               trace_sink=TraceRecorder(), clock=BacktestClock(0.0))


def test_m6_a3_four_contract_errors():
    """【调度｜M6-A3｜反｜R-F01-052、R-F01-261】四种运行时契约违约精确 ContractError 文案。"""
    def build(result_fn):
        bus = EventBus()
        bus.add_stream(StreamSpec("demo.in", {"demo.in"}))
        bus.add_stream(StreamSpec("demo.out", {"demo.out"}))
        body = Body("bad.body", ["demo.in"], ["demo.out"], {}, result_fn, label="违约体")
        engine = Engine([body], bus, StateStore(),
                        trace_sink=TraceRecorder(), clock=BacktestClock(0.0))
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {}))
        return engine

    with pytest.raises(ContractError, match="统一体 bad.body 返回值必须是 \\(state, \\[events\\]\\) 二元组"):
        build(lambda state, events: {"not": "tuple"}).iterate()
    with pytest.raises(ContractError, match="统一体 bad.body 返回的 state 必须是 dict"):
        build(lambda state, events: ([], [])).iterate()
    with pytest.raises(ContractError, match="统一体 bad.body 返回的事件必须是 list"):
        build(lambda state, events: (state, "notalist")).iterate()
    with pytest.raises(ContractError, match="统一体 bad.body 返回了非事件对象"):
        build(lambda state, events: (state, [object()])).iterate()
