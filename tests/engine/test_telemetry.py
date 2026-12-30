# -*- coding: utf-8 -*-
"""M3 遥测单通道：单通道汇聚 / 核心指标 / 延迟 / 队列四指标 / 堆四指标 / 统一体树 / 曲线 / observe 关闭 + 反例族。"""
import json

import pytest

from conftest import CounterBody, RecorderBody, std_streams

from engine.body import Body
from engine.bus import StreamSpec
from engine.envelope import new_event
from engine.core import ContractError

MTR_KEYS = {
    "source", "iteration", "graph_version", "now", "backpressure", "watermarks",
    "store_bytes", "digest", "timer_entries", "stream_pushed", "events_in",
    "deliveries", "fn_ms", "snapshot_bytes", "timer_fired",
}


def last_mtr(observer):
    events = observer.state["events"]
    assert events, "观测体必须已收到 Mtr 事件"
    return events[-1]


def test_m3_e1_single_channel(make_bare):
    """【遥测单通道｜M3-E1｜正｜R-F10-023、R-F06-263】全部遥测事件走 sys.metrics：全 kind==Mtr，无第二条遥测流，计数==帧数。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    rig = make_bare([CounterBody(), observer], streams=std_streams(metrics=True), metrics=True)
    engine, bus, trace = rig["engine"], rig["bus"], rig["trace"]
    for i in range(4):
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
        engine.iterate()
    mtr_events = observer.state["events"]
    assert len(mtr_events) == 4, "事件计数与 TraceRecorder 帧数一致"
    assert all(e["kind"] == "Mtr" for e in mtr_events), "遥测流上全部 kind==Mtr"
    assert len(trace.frames) == 4
    telemetry_streams = [name for name in bus.streams()
                         if "Mtr" in bus.stream(name).spec.schema]
    assert telemetry_streams == ["sys.metrics"], "不存在第二条遥测流"


def test_m3_e2_six_core_metrics_present(make_bare):
    """【遥测单通道｜M3-E2｜正｜R-F02-266】F-OBS-01 核心指标在场：引擎可承载五项全数出现在 Mtr，拦截率为业务面 F-RISK-9（判定注记）。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    rig = make_bare([CounterBody(), observer], streams=std_streams(metrics=True), metrics=True)
    engine = rig["engine"]
    engine.submit("demo.in", new_event("Evt", "demo.in", "s", {}))
    engine.iterate()
    payload = last_mtr(observer)["payload"]
    assert set(payload.keys()) == MTR_KEYS, "Mtr 引擎负载字段集精确 15 键，实际 %r" % sorted(payload)
    # F-OBS-01 五项引擎承载：队列四指标 / 事件计数 / 延迟 / 背压 / 丢弃（流级）
    assert "watermarks" in payload and payload["watermarks"], "队列四指标"
    assert payload["events_in"] == 1 and payload["deliveries"] == 1, "事件计数"
    assert "fn_ms" in payload, "延迟指标"
    assert payload["backpressure"] == 0, "背压计数"
    for stats in payload["watermarks"]:
        assert {"depth", "pushed", "backpressure", "dropped"} <= set(stats), "流级丢弃/入队/拒绝/深度"
    # 拦截率（第六项）为业务面 F-RISK-9 口径，不出现在引擎 Mtr——记录为判定注记，不作静默降级


def test_m3_e3_three_latency_metrics(make_bare):
    """【遥测单通道｜M3-E3｜正｜R-F02-271】延迟指标数值 ≥0 且样本数随步数增长：引擎层承载 fn_ms（单样本/帧；F-OBS-06 另两类为业务面，判定注记）。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    rig = make_bare([CounterBody(), observer], streams=std_streams(metrics=True), metrics=True)
    engine = rig["engine"]
    for i in range(3):
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
        engine.iterate()
        payload = last_mtr(observer)["payload"]
        assert payload["fn_ms"] >= 0, "fn_ms 数值 ≥0"
        frame = rig["trace"].frames[-1]
        assert frame["fn_ms"] >= 0
    assert len(observer.state["events"]) == 3, "样本数随步数增长（每帧一样本）"


def test_m3_e4_queue_four_metrics_deep_equal(make_bare):
    """【遥测单通道｜M3-E4｜正｜R-F02-170、R-F01-026】流级 深度/入队/拒绝/丢弃 四计数与总线计数完全相等（deep equal）。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    streams = [
        StreamSpec("demo.in", {"demo.in"}, capacity=2),
        StreamSpec("demo.latest", {"demo.latest"}, buffer="Latest", capacity=2),
        StreamSpec("demo.out", {"demo.out"}),
        StreamSpec("sys.metrics", {"Mtr"}, buffer="Bounded", capacity=2),
    ]
    rig = make_bare([CounterBody(subscribe=("demo.in", "demo.latest")), observer], streams=streams, metrics=True)
    engine, bus = rig["engine"], rig["bus"]
    for i in range(3):
        engine.submit("demo.in", new_event("Evt", "demo.in", "a", {"i": i}, seq=i))
        bus.push("demo.latest", new_event("Evt", "demo.latest", "b", {"i": i}, seq=i))
    engine.iterate()
    payload = last_mtr(observer)["payload"]
    expected = {name: bus.stream(name).stats() for name in ("demo.in", "demo.latest", "demo.out")}
    actual = {stats["stream"]: stats for stats in payload["watermarks"]}
    assert set(actual) == set(expected), "watermarks 覆盖除遥测流外全部流"
    for name, stats in expected.items():
        assert actual[name] == stats, "流 %s 四计数与总线计数完全相等" % name
    assert actual["demo.in"]["backpressure"] == 1 and actual["demo.latest"]["dropped"] == 1


def test_m3_e5_timer_heap_four_metrics(make_bare):
    """【遥测单通道｜M3-E5｜正｜R-F02-273】注册数/到点数/取消数/在堆数与 timer_logs 一致。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    rig = make_bare([CounterBody(), observer], streams=std_streams(metrics=True, timer=True), metrics=True)
    engine, clock, trace = rig["engine"], rig["clock"], rig["trace"]
    engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
    engine.timer.register("demo.echo", "aux", 2.0, now=0.0)
    fired = 0
    for now in (1.0, 2.0):
        clock.advance(now - clock.now())
        frame = engine.iterate()
        fired += frame["timer_fired"]
        assert last_mtr(observer)["payload"]["timer_entries"] == len(engine.timer.entries()), "在堆数==堆列表长度"
    engine.timer.cancel("demo.echo", "aux")
    log = trace.timer_log()
    registers = sum(1 for t in log if t["action"] == "register")
    publishes = sum(1 for t in log if t["action"] == "publish")
    cancels = sum(1 for t in log if t["action"] in ("cancel", "cancel_drop"))
    assert registers == 2, "注册数==2"
    assert publishes == 3 and fired == 3, "到点数==publish 计数==Σ timer_fired（tick 于 1.0/2.0 两到点 + aux 于 2.0 一到点）"
    assert cancels >= 1, "取消数入日志"


def test_m3_e6_body_tree_three_metrics(make_workbench):
    """【遥测单通道｜M3-E6｜正｜R-F02-274】F-OBS-09 统一体树三指标：递归深度/快照树/快照字节数（观测点 System.telemetry()["monitor"]）。"""
    system = make_workbench()
    for _ in range(3):
        system.pump()
    monitor = system.telemetry()["monitor"]
    assert {"recursion_depth", "snapshot_tree", "snapshot_bytes", "timer_heap", "queue_level"} <= set(monitor)
    assert monitor["recursion_depth"] == 2, "组合体 clean.hotspot 子体深度为 2"
    assert monitor["snapshot_tree"] == len(system.store.ids()), "快照树与 store.ids() 逐项相等"
    store_bytes = sum(len(system.store.get(pid) or b"") for pid in system.store.ids())
    assert monitor["snapshot_bytes"] == store_bytes, "快照字节数==store 分片字节总和"


def test_m3_e7_monitor_curves_continuous(make_bare):
    """【遥测单通道｜M3-E7｜正｜R-F01-254、R-F01-257】监控曲线数据源字段在 Mtr 中连续无跳变：iteration 严格 +1，堆大小/队列指标每帧在场。"""
    observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
    rig = make_bare([CounterBody(), observer], streams=std_streams(metrics=True, timer=True), metrics=True)
    engine, clock = rig["engine"], rig["clock"]
    engine.timer.register("demo.echo", "tick", 1.0, now=0.0)
    samples = []
    for i in range(5):
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
        clock.advance(1.0)
        engine.iterate()
        samples.append(last_mtr(observer)["payload"])
    assert [s["iteration"] for s in samples] == [1, 2, 3, 4, 5], "iteration 连续无跳变"
    for s in samples:
        assert "timer_entries" in s and "watermarks" in s and s["fn_ms"] >= 0, "三条曲线数据源字段每帧在场"


def test_m3_e8_observe_off_digest_equal(make_bare):
    """【遥测单通道｜M3-E8｜正｜R-F08-044】observe 关闭：0 条 Mtr 事件、观测流零占用，digest 序列与开启时逐帧一致。"""
    streams_on = std_streams(metrics=True)
    streams_off = std_streams(metrics=False)
    streams_off.append(StreamSpec("sys.metrics", {"Mtr"}, buffer="Bounded", capacity=2))
    digests = []
    for enabled, streams in ((True, streams_on), (False, streams_off)):
        rig = make_bare([CounterBody()], streams=streams, metrics=enabled)
        engine, bus = rig["engine"], rig["bus"]
        run_digests = []
        for i in range(4):
            engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"i": i}))
            engine.iterate()
            run_digests.append(engine.store.digest())
        digests.append(run_digests)
        if not enabled:
            stream = bus.stream("sys.metrics")
            assert stream.stats()["pushed"] == 0 and stream.stats()["depth"] == 0, "观测流零占用"
            assert stream.stats()["watermark"] == -1
    assert digests[0] == digests[1], "digest 序列与开启时一致"
    assert all(d for d in digests[1]), "digest 非空"


class MtrProducer(Body):
    """业务体：经声明产出流在投递期向遥测流发一条合法 Mtr（构成满载条件）。"""

    def __init__(self):
        super().__init__("mtr.producer", ["demo.in"], ["sys.metrics"], {"n": 0}, self._run,
                         label="遥测生产体")

    def _run(self, state, events):
        new_state = dict(state)
        new_state["n"] += len(events)
        return new_state, [new_event("Evt", "Mtr", "mtr.producer", {"n": new_state["n"]})]


def test_m3_a1_telemetry_self_block(make_bare):
    """【遥测单通道｜M3-A1｜反｜R-F01-048、R-F02-170】sys.metrics 满载 Bounded：引擎遥测被拒计入自身指标，主循环不受影响，业务 digest 序列不变。

    判定注记：满载条件不能以「帧前预灌」构造——next_batch 在帧首即排空 sys.metrics，
    预灌事件当帧被抽走，无法跨帧存活。改由业务体在投递期经声明产出流发 1 条 Mtr 占满
    容量 1，引擎遥测在发布期被拒；被拒条目计入 backpressure（自身指标可见可推出）。
    """
    runs = {}
    for cap in (1, 64):
        # 每轮全新观测体：观测体记录状态不得跨轮累积
        observer = RecorderBody(body_id="mtr.observer", subscribe=("sys.metrics",))
        rig = make_bare([MtrProducer(), observer],
                        streams=std_streams(metrics=True, metrics_capacity=cap), metrics=True)
        engine, bus = rig["engine"], rig["bus"]
        engine.submit("demo.in", new_event("Evt", "demo.in", "s", {"cap": cap}))
        frame = engine.iterate()
        runs[cap] = {
            "frame": frame,
            "stats": bus.stream("sys.metrics").stats(),
            "producer_part": engine.store.get("mtr.producer"),
            "observed": len(observer.state["events"]),
        }
    blocked, control = runs[1], runs[64]
    assert blocked["stats"]["pushed"] == 2 and blocked["stats"]["backpressure"] == 1, \
        "满载 Bounded：业务 1 条占满，引擎遥测第 2 条被拒计入自身指标"
    assert blocked["stats"]["depth"] == 0, "帧尾已排空"
    assert blocked["observed"] == 1, "阻塞帧仅业务侧 Mtr 送达观测体"
    assert control["stats"]["pushed"] == 2 and control["stats"]["backpressure"] == 0, "对照：两条 Mtr 均入队"
    assert control["observed"] == 2, "对照：两条 Mtr 均送达"
    assert blocked["frame"]["events_in"] == control["frame"]["events_in"] == 1, "主循环步进不受影响"
    assert blocked["frame"]["iteration"] == control["frame"]["iteration"] == 1
    assert blocked["producer_part"] == control["producer_part"], "业务 digest 不受遥测自阻塞影响"
    assert json.loads(blocked["producer_part"])["n"] == 1, "业务体状态正常推进"


def test_m3_a2_foreign_kind_rejected(make_bare):
    """【遥测单通道｜M3-A2｜反｜R-F06-263、R-F01-041】越权 kind：非 Mtr 事件被结构断言拦截，不得借道遥测流。"""
    class RogueBody(Body):
        def __init__(self, out_kind):
            super().__init__("rogue.body", ["demo.in"], ["sys.metrics"], {}, self._run, label="越权体")
            self.out_kind = out_kind

        def _run(self, state, events):
            return {}, [new_event("Evt", self.out_kind, "rogue", {})]

    rig = make_bare([RogueBody("Leak")], streams=std_streams(metrics=True), metrics=True)
    engine = rig["engine"]
    engine.submit("demo.in", new_event("Evt", "demo.in", "s", {}))
    with pytest.raises(ContractError, match="不匹配任何产出流 schema"):
        engine.iterate()
    # 对照：合法 Mtr kind 正常路由
    rig2 = make_bare([RogueBody("Mtr")], streams=std_streams(metrics=True), metrics=True)
    engine2, bus2 = rig2["engine"], rig2["bus"]
    engine2.submit("demo.in", new_event("Evt", "demo.in", "s", {}))
    engine2.iterate()
    pushed = bus2.stream("sys.metrics").stats()["pushed"]
    assert pushed >= 2, "合法 Mtr 事件正常进入遥测流（业务 1 条 + 引擎遥测）"
