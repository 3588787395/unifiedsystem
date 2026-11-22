"""M1 验收测试：唯一定时器、时间源、树形快照、图版本、常数性。"""

from __future__ import annotations

import inspect
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bodies.demo import DemoClock, DemoMapper, DemoSink
from engine.body import Body
from engine.bus import EventBus, StreamSpec
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock, LiveClock
from engine.timer import TimerHeap
from engine.trace import TraceRecorder


def build_bus(*names, capacity=64):
    """按流名注册最小流，schema 宽松匹配。"""
    bus = EventBus()
    for name in names:
        bus.add_stream(StreamSpec(name, {name}, capacity=capacity))
    return bus


def noop(state, events):
    return dict(state), []


def counting(state, events):
    new_state = dict(state)
    new_state["n"] = new_state.get("n", 0) + len(events)
    return new_state, []


class FixedStampClock:
    """固定时间戳假时钟：now() 按预设序列返回，用于回测/实盘序列对比。"""

    def __init__(self, stamps):
        self.stamps = [float(s) for s in stamps]
        self._index = -1

    def now(self):
        return self.stamps[self._index] if self._index >= 0 else 0.0

    def advance(self, dt=None):
        if self._index + 1 < len(self.stamps):
            self._index += 1
        return self.now()

    def set_time(self, t):
        return self.now()


class TreeBody(Body):
    """覆盖 snapshot_parts：一次快照写出父 part 与子 part。"""

    def __init__(self):
        super().__init__(
            id="tree.parent",
            subscribe=["in.tree"],
            produce=[],
            state={"n": 0},
            fn=counting,
            label="树形快照体",
        )

    def snapshot_parts(self, state):
        return {
            "tree.parent": self.serialize(state),
            "tree.child": b'{"child":1}',
        }


class GlobalTimerTests(unittest.TestCase):
    """I6：引擎只持有一个定时器堆，生产代码只有一个实例化入口。"""

    PRODUCTION = ("engine", "sdk", "bodies", "config")

    def test_engine_holds_exactly_one_heap(self):
        bus = build_bus("in.x", "timer.ticks")
        engine = Engine([Body("b", [], [], {}, noop)], bus, StateStore())
        self.assertIsInstance(engine.timer, TimerHeap)
        self.assertIs(engine.timer.clock, engine.clock)
        self.assertIsInstance(engine.clock, BacktestClock)

    def test_single_instantiation_entry(self):
        targets = []
        for folder in self.PRODUCTION:
            targets.extend(sorted((ROOT / folder).glob("*.py")))
        targets.append(ROOT / "run.py")
        hits = [p.name for p in targets if "TimerHeap(" in p.read_text(encoding="utf-8")]
        self.assertEqual(hits, ["core.py"])


class TimerOrderTests(unittest.TestCase):
    """触发顺序按 (next, seq) 字典序。"""

    def test_same_next_orders_by_seq_and_different_next_by_time(self):
        timer = TimerHeap(clock=BacktestClock())
        first = timer.register("body.a", "k.a", 5.0, now=0.0)
        second = timer.register("body.b", "k.b", 5.0, now=0.0)
        third = timer.register("body.c", "k.c", 3.0, now=0.0)
        self.assertLess(first.seq, second.seq)
        self.assertLess(second.seq, third.seq)
        due, _ = timer.pop_due(5.0)
        self.assertEqual([e.body_id for e in due], ["body.c", "body.a", "body.b"])

    def test_entries_sorted_by_next_then_seq(self):
        timer = TimerHeap(clock=BacktestClock())
        timer.register("late", "k", 10.0, now=0.0)
        timer.register("early", "k", 2.0, now=0.0)
        rows = timer.entries()
        self.assertEqual([row["body"] for row in rows], ["early", "late"])
        self.assertEqual(rows[0]["next"], 2.0)
        self.assertEqual(rows[0]["interval"], 2.0)


class RenewBeforePublishTests(unittest.TestCase):
    """I7：同一 (body, kind) 的续订日志严格早于发布日志。"""

    def test_renew_log_precedes_publish_log(self):
        trace = TraceRecorder()
        timer = TimerHeap(clock=BacktestClock(), trace_sink=trace)
        timer.register("body.a", "k.a", 2.0, end_time=10.0, now=0.0)
        due, renewed = timer.pop_due(2.0)
        self.assertEqual(len(due), 1)
        self.assertEqual(renewed, 1)
        log = timer.snapshot_now()["log"]
        self.assertEqual(log[0]["action"], "register")
        renew = next(i for i, item in enumerate(log) if item["action"] == "renew")
        publish = next(i for i, item in enumerate(log) if item["action"] == "publish")
        self.assertLess(renew, publish)
        self.assertEqual(log[renew]["next_ts"], 4.0)
        self.assertEqual(log[publish]["next_ts"], 2.0)
        self.assertEqual(log[renew]["body_id"], log[publish]["body_id"])


class TimerDoesNotCallFnTests(unittest.TestCase):
    """I8：定时触发路径不调用统一体，只把 TimerEvent 放入流。"""

    def test_tick_only_publishes_event(self):
        bus = build_bus("timer.ticks")
        trace = TraceRecorder()
        body = Body("body.a", ["timer.ticks"], [], {"n": 0}, counting)
        engine = Engine([body], bus, StateStore(), trace_sink=trace)
        engine.timer.register("body.a", "k.a", 1.0, now=0.0)
        engine.clock.advance(1.0)
        fired = engine._tick()

        self.assertEqual(fired, 1)
        self.assertEqual(body.state["n"], 0)
        self.assertEqual(trace.snapshot()["calls"], {})
        queue = bus.stream("timer.ticks")
        self.assertEqual(queue.stats()["depth"], 1)
        event = queue.drain()[0]
        self.assertEqual(event.cat, "Tmr")
        self.assertEqual(event.kind, "timer.tick")
        self.assertEqual(event.subject, "body.a")
        self.assertEqual(
            set(event.payload),
            {"body_id", "kind", "next_ts", "interval", "end_time"},
        )
        self.assertIn("timer_seq", event.meta)


class EndTimeBoundaryTests(unittest.TestCase):
    """边界：next' <= end_time 才续订，超过后不再产生事件。"""

    def test_renew_only_within_end_time(self):
        timer = TimerHeap(clock=BacktestClock())
        entry = timer.register("body.a", "k.a", 2.0, end_time=6.0, now=0.0)
        self.assertEqual(entry.next_ts, 2.0)

        due, _ = timer.pop_due(2.0)
        self.assertEqual(len(due), 1)
        self.assertEqual(timer.peek().next_ts, 4.0)

        due, _ = timer.pop_due(4.0)
        self.assertEqual(len(due), 1)
        self.assertEqual(timer.peek().next_ts, 6.0)

        due, _ = timer.pop_due(6.0)
        self.assertEqual(len(due), 1)
        self.assertIsNone(timer.peek())
        self.assertEqual(timer.size, 0)

        due, _ = timer.pop_due(10.0)
        self.assertEqual(due, [])


class UpdateCancelTests(unittest.TestCase):
    """改周期与取消只操作唯一堆，且立即生效。"""

    def test_update_period_and_cancel(self):
        clock = BacktestClock()
        timer = TimerHeap(clock=clock)
        timer.register("body.a", "k.a", 2.0, end_time=20.0, now=0.0)

        clock.advance(2.0)
        due, _ = timer.pop_due(clock.now())
        self.assertEqual(len(due), 1)
        self.assertEqual(timer.peek().next_ts, 4.0)

        self.assertTrue(timer.update("body.a", "k.a", interval=3.0))
        self.assertEqual(timer.peek().next_ts, 5.0)

        due, _ = timer.pop_due(4.0)
        self.assertEqual(due, [])
        due, _ = timer.pop_due(5.0)
        self.assertEqual(len(due), 1)

        self.assertTrue(timer.cancel("body.a", "k.a"))
        clock.advance(10.0)
        due, _ = timer.pop_due(clock.now())
        self.assertEqual(due, [])
        self.assertEqual(timer.size, 0)
        self.assertFalse(timer.update("body.a", "k.a", interval=1.0))
        self.assertFalse(timer.cancel("body.a", "k.a"))

        actions = [item["action"] for item in timer.snapshot_now()["log"]]
        self.assertIn("cancel", actions)
        self.assertIn("cancel_drop", actions)


class ClockEquivalenceTests(unittest.TestCase):
    """C5/I7：回测时钟推进与固定时间戳假时钟产生相同触发序列。"""

    def _collect(self, clock, advance):
        bus = build_bus("timer.ticks")
        engine = Engine([], bus, StateStore(), clock=clock)
        engine.timer.register("body.a", "k.a", 1.2, end_time=120.0, now=0.0)
        rows = []
        for _ in range(5):
            advance(clock)
            engine._tick()
            for event in bus.stream("timer.ticks").drain():
                rows.append((event.subject, event.payload["next_ts"]))
        return rows

    def test_backtest_and_fixed_stamps_agree(self):
        backtest = self._collect(BacktestClock(), lambda clock: clock.advance(1.2))
        stamps = FixedStampClock([1.2, 2.4, 3.6, 4.8, 6.0])
        fixed = self._collect(stamps, lambda clock: clock.advance(1.2))
        self.assertEqual(backtest, fixed)
        self.assertEqual([round(row[1], 6) for row in backtest], [1.2, 2.4, 3.6, 4.8, 6.0])

    def test_live_clock_interface_matches(self):
        self.assertIsInstance(LiveClock().now(), float)


class TreeSnapshotTests(unittest.TestCase):
    """I5：按 part 的 body_id 独立存取，子体不被父体覆盖。"""

    def test_parts_written_independently(self):
        bus = build_bus("in.tree")
        store = StateStore()
        engine = Engine([TreeBody()], bus, store)
        engine.submit("in.tree", new_event("Evt", "in.tree", "s"))
        engine.iterate()

        self.assertEqual(store.ids(), ["tree.child", "tree.parent"])
        self.assertEqual(store.get("tree.child"), b'{"child":1}')
        self.assertEqual(
            store.get("tree.parent"), engine.body_table["tree.parent"].state_bytes()
        )
        self.assertNotEqual(store.get("tree.parent"), store.get("tree.child"))
        self.assertEqual(
            store.total_bytes(),
            len(store.get("tree.parent")) + len(store.get("tree.child")),
        )


class OrderedTrace(TraceRecorder):
    """记录可观测调用顺序，用于断言切换发生在批次投递之后。"""

    def __init__(self):
        super().__init__()
        self.order = []

    def record_event(self, event, status, body_ids=None, iteration=None, stream=None):
        super().record_event(
            event, status, body_ids=body_ids, iteration=iteration, stream=stream
        )
        if status == "processed":
            self.order.append(("processed", event.subject))

    def record_call(self, body_id, *args, **kwargs):
        super().record_call(body_id, *args, **kwargs)
        self.order.append(("call", body_id))

    def record_switch(self, version, iteration=None, staged=False):
        super().record_switch(version, iteration=iteration, staged=staged)
        self.order.append(("switch", version))


class GraphVersionTests(unittest.TestCase):
    """图版本只在批次边界切换，且复用同 id 统一体的 state。"""

    def test_switch_after_delivery(self):
        bus = build_bus("in.leaf", "ctl")
        trace = OrderedTrace()
        original = Body("leaf.a", ["in.leaf"], [], {"n": 0}, counting)
        engine = Engine([original], bus, StateStore(), trace_sink=trace)
        engine.stage_graph(
            [
                Body("leaf.a", ["in.leaf"], [], {"n": 0}, counting),
                Body("leaf.b", ["in.leaf"], [], {"n": 0}, counting),
            ],
            "v2",
        )
        self.assertEqual(engine.graph_version, "v1")
        self.assertEqual(set(engine.body_table), {"leaf.a"})

        engine.submit("in.leaf", new_event("Evt", "in.leaf", "s"))
        engine.submit(
            "ctl",
            new_event("Ctrl", "ctrl.graph.switch", "sys.graph", {"graph_version": "v2"}),
        )
        engine.iterate()

        self.assertEqual(engine.graph_version, "v2")
        self.assertEqual(set(engine.body_table), {"leaf.a", "leaf.b"})
        self.assertEqual(engine.body_table["leaf.a"].state["n"], 1)
        self.assertEqual(engine.subscription_table["in.leaf"], ["leaf.a", "leaf.b"])
        self.assertEqual(trace.order[-1], ("switch", "v2"))
        self.assertIn(("processed", "s"), trace.order)
        self.assertLess(trace.order.index(("processed", "s")), len(trace.order) - 1)
        switches = trace.snapshot()["switches"]
        self.assertEqual(switches[0]["version"], "v2")
        self.assertTrue(switches[0]["staged"])


class ConstancyTests(unittest.TestCase):
    """引擎常数性：循环源码与 body 数量无关，core.py 行数有基线。"""

    def _engine_with(self, count):
        bodies = [
            Body("body.%02d" % i, [], [], {"n": 0}, noop) for i in range(count)
        ]
        return Engine(bodies, EventBus(), StateStore())

    def test_iterate_source_identical(self):
        small = self._engine_with(2)
        large = self._engine_with(20)
        self.assertEqual(
            inspect.getsource(type(small).iterate), inspect.getsource(type(large).iterate)
        )
        self.assertEqual(small.iterate()["iteration"], 1)
        self.assertEqual(large.iterate()["iteration"], 1)

    def test_core_line_baseline(self):
        lines = len((ROOT / "engine" / "core.py").read_text(encoding="utf-8").splitlines())
        self.assertLessEqual(lines, 700)

    def test_demo_clock_filter_contract(self):
        clock_body = DemoClock()
        self.assertEqual(clock_body.filters, {"timer.ticks": {"subject": ["clock.heartbeat"]}})
        mapper = DemoMapper()
        sink = DemoSink()
        self.assertEqual(mapper.filters, {})
        self.assertEqual(sink.state, {"count": 0, "sum": 0})


if __name__ == "__main__":
    unittest.main()
