"""M0 验收测试（unittest，无第三方依赖）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bodies.demo import DemoMapper, DemoSink
from engine.body import Body
from engine.bus import (
    BUFFER_BOUNDED,
    BUFFER_LATEST,
    EventBus,
    StreamQueue,
    StreamSpec,
)
from engine.core import ContractError, Engine
from engine.envelope import CATS, FIELDS, event_dumps, event_from_dict, event_loads, event_to_dict, new_event
from engine.store import StateStore
from engine.trace import TraceRecorder


def build_demo_engine():
    """装配 demo.in / demo.out 两个流与示例统一体。"""
    bus = EventBus()
    bus.add_stream(StreamSpec("demo.in", {"demo.in"}, capacity=64))
    bus.add_stream(StreamSpec("demo.out", {"demo.mapped"}, capacity=64))
    store = StateStore()
    trace = TraceRecorder()
    engine = Engine([DemoMapper(), DemoSink()], bus, store, trace_sink=trace)
    return engine, bus, store, trace


def run_five_frames():
    """固定输入跑五帧，返回 digest。"""
    engine, bus, store, trace = build_demo_engine()
    for index in range(5):
        event = new_event(
            "Evt",
            "demo.in",
            "600000.SH",
            {"n": index, "subject": "600000.SH"},
            ts=float(index),
        )
        engine.submit("demo.in", event)
        engine.iterate()
    return store.digest()


class EnvelopeTests(unittest.TestCase):
    """信封八字段固定、roundtrip 与确定性序列化。"""

    def test_eight_fields_and_cats(self):
        event = new_event(
            "Evt", "demo.mapped", "600000.SH", {"n": 1, "z": [1, 2]}, {"a": 1}, ts=1.5, seq=3
        )
        data = event_to_dict(event)
        self.assertEqual(set(data), set(FIELDS))
        self.assertEqual(len(data), 8)
        self.assertEqual(len(CATS), 5)
        self.assertEqual(CATS, ("Cmd", "Evt", "St", "Tmr", "Ctrl"))

    def test_roundtrip(self):
        event = new_event("Cmd", "demo.in", "000001.SZ", {"n": 7}, {"k": "v"}, ts=2.25, seq=11)
        self.assertEqual(event_loads(event_dumps(event)), event)
        self.assertEqual(
            event_from_dict(event_to_dict(event)),
            event_from_dict(event_to_dict(event)),
        )

    def test_deterministic_serialization(self):
        event = new_event("Evt", "demo.mapped", "300750.SZ", {"b": 2, "a": 1}, {}, ts=0.5)
        first = event_dumps(event)
        second = event_dumps(event_from_dict(event_to_dict(event)))
        self.assertEqual(first, second)
        self.assertTrue(first.startswith('{"cat":"Evt","id":"' + event.id + '",'))
        self.assertIn('"payload":{"a":1,"b":2}', first)

    def test_payload_is_detached(self):
        payload = {"n": 1, "nested": [1, 2]}
        event = new_event("Evt", "demo.in", "600000.SH", payload)
        payload["n"] = 99
        payload["nested"].append(3)
        self.assertEqual(event.payload["n"], 1)
        self.assertEqual(event.payload["nested"], [1, 2])

    def test_invalid_cat(self):
        with self.assertRaises(ValueError):
            new_event("Bad", "demo.in", "600000.SH")


class ReplayTests(unittest.TestCase):
    """重放逐字节一致。"""

    def test_two_runs_same_digest(self):
        self.assertEqual(run_five_frames(), run_five_frames())

    def test_store_contains_both_bodies(self):
        engine, bus, store, trace = build_demo_engine()
        engine.submit(
            "demo.in",
            new_event("Evt", "demo.in", "600000.SH", {"n": 1, "subject": "600000.SH"}),
        )
        engine.iterate()
        self.assertEqual(store.ids(), ["demo.mapper", "demo.sink"])
        self.assertGreater(store.total_bytes(), 0)


class BackpressureTests(unittest.TestCase):
    """有界队列与背压/丢弃计数。"""

    def test_bounded_rejects_and_counts(self):
        queue = StreamQueue(
            StreamSpec("bounded", {"k"}, buffer=BUFFER_BOUNDED, capacity=2)
        )
        for index in range(5):
            queue.push(new_event("Evt", "k", "s", {"i": index}, seq=index))
        stats = queue.stats()
        self.assertEqual(stats["depth"], 2)
        self.assertGreaterEqual(queue.backpressure, 3)
        self.assertEqual(queue.dropped, 0)

    def test_latest_overwrites_oldest(self):
        queue = StreamQueue(
            StreamSpec("latest", {"k"}, buffer=BUFFER_LATEST, capacity=2)
        )
        for index in range(3):
            queue.push(new_event("Evt", "k", "s", {"i": index}, seq=index))
        self.assertEqual(queue.stats()["depth"], 2)
        self.assertEqual(queue.dropped, 1)
        self.assertEqual([event.seq for event in queue.drain()], [1, 2])

    def test_bus_rejects_unknown_stream(self):
        bus = EventBus()
        with self.assertRaises(KeyError):
            bus.push("nope", new_event("Evt", "k", "s"))


class ContractTests(unittest.TestCase):
    """运行时校验统一体返回值结构。"""

    def _engine_with(self, fn):
        bus = EventBus()
        bus.add_stream(StreamSpec("in1", {"x"}, capacity=16))
        body = Body(
            id="bad.body",
            subscribe=["in1"],
            produce=[],
            state={"n": 0},
            fn=fn,
            label="违约体",
        )
        store = StateStore()
        return Engine([body], bus, store), bus

    def test_non_tuple_return(self):
        def bad_fn(state, events):
            return {"state": state}

        engine, bus = self._engine_with(bad_fn)
        engine.submit("in1", new_event("Evt", "x", "s"))
        with self.assertRaises(ContractError):
            engine.iterate()

    def test_event_list_required(self):
        def bad_fn(state, events):
            return dict(state), "not-a-list"

        engine, bus = self._engine_with(bad_fn)
        engine.submit("in1", new_event("Evt", "x", "s"))
        with self.assertRaises(ContractError):
            engine.iterate()


class RoutingTests(unittest.TestCase):
    """订阅路由：未声明订阅的统一体收不到事件。"""

    def test_unsubscribed_body_is_silent(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("in1", {"x"}, capacity=16))
        bus.add_stream(StreamSpec("in2", {"y"}, capacity=16))

        def count(state, events):
            new_state = dict(state)
            new_state["n"] = new_state.get("n", 0) + len(events)
            return new_state, []

        body_a = Body("body.a", ["in1"], [], {"n": 0}, count)
        body_b = Body("body.b", ["in2"], [], {"n": 0}, count)
        trace = TraceRecorder()
        engine = Engine([body_a, body_b], bus, StateStore(), trace_sink=trace)
        engine.submit("in1", new_event("Evt", "x", "s"))
        engine.iterate()

        self.assertEqual(engine.body_table["body.a"].state["n"], 1)
        self.assertEqual(engine.body_table["body.b"].state["n"], 0)
        self.assertIn("body.a", trace.snapshot()["calls"])
        self.assertNotIn("body.b", trace.snapshot()["calls"])

    def test_subscription_table_order(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("in1", {"x"}, capacity=16))

        def noop(state, events):
            return dict(state), []

        bodies = [
            Body("b1", ["in1"], [], {}, noop),
            Body("b2", ["in1"], [], {}, noop),
        ]
        engine = Engine(bodies, bus, StateStore())
        self.assertEqual(engine.subscription_table["in1"], ["b1", "b2"])


class SnapshotTests(unittest.TestCase):
    """按 body_id 独立快照，互不覆盖。"""

    def test_independent_snapshots(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("s1", {"x"}, capacity=16))
        bus.add_stream(StreamSpec("s2", {"y"}, capacity=16))

        def first(state, events):
            new_state = dict(state)
            new_state["v"] = new_state.get("v", 0) + 3
            return new_state, []

        def second(state, events):
            new_state = dict(state)
            new_state["v"] = new_state.get("v", 0) + 10
            return new_state, []

        body_1 = Body("s1.body", ["s1"], [], {"v": 0}, first)
        body_2 = Body("s2.body", ["s2"], [], {"v": 0}, second)
        store = StateStore()
        engine = Engine([body_1, body_2], bus, store)
        engine.submit("s1", new_event("Evt", "x", "a"))
        engine.submit("s2", new_event("Evt", "y", "b"))
        engine.iterate()

        data_1 = store.get("s1.body")
        data_2 = store.get("s2.body")
        self.assertIsNotNone(data_1)
        self.assertIsNotNone(data_2)
        self.assertNotEqual(data_1, data_2)
        self.assertEqual(store.ids(), ["s1.body", "s2.body"])
        self.assertEqual(data_1, engine.body_table["s1.body"].state_bytes())
        self.assertEqual(data_2, engine.body_table["s2.body"].state_bytes())
        self.assertEqual(store.total_bytes(), len(data_1) + len(data_2))


class StaticAuditTests(unittest.TestCase):
    """静态审计：引擎不含业务 kind 字面量、core.py 不含 role、全仓一个引擎类。"""

    BANNED = ("market.bar", "factor.value", "order.intent", "fill.report")

    def test_no_business_kinds_in_engine(self):
        for path in sorted((ROOT / "engine").glob("*.py")):
            text = path.read_text(encoding="utf-8")
            for literal in self.BANNED:
                self.assertNotIn(literal, text, "%s 含业务 kind %s" % (path.name, literal))

    def test_core_has_no_role(self):
        text = (ROOT / "engine" / "core.py").read_text(encoding="utf-8")
        self.assertNotIn("role", text)

    def test_engine_does_not_parse_state(self):
        """引擎只按字节存取 state：不反序列化，也不按键读取 state 内容。"""
        for name in ("core.py", "store.py"):
            text = (ROOT / "engine" / name).read_text(encoding="utf-8")
            self.assertNotIn("json.loads", text, "%s 反序列化了 state 字节" % name)
            self.assertNotIn("state[", text, "%s 按键读取了 state 内容" % name)

    def test_single_engine_class(self):
        needle = "class " + "Engine"
        total = 0
        for path in sorted(ROOT.rglob("*.py")):
            if ".trae" in path.parts:
                continue
            total += path.read_text(encoding="utf-8").count(needle)
        self.assertEqual(total, 1)


class BusBatchTests(unittest.TestCase):
    """批次按注册顺序，单流不超过容量。"""

    def test_next_batch_order_and_limit(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("first", {"a"}, capacity=2))
        bus.add_stream(StreamSpec("second", {"b"}, capacity=8))
        for index in range(5):
            bus.push("first", new_event("Evt", "a", "s", seq=index))
        bus.push("second", new_event("Evt", "b", "s", seq=9))
        batch = bus.next_batch()
        self.assertEqual(list(batch.keys()), ["first", "second"])
        self.assertEqual(len(batch["first"]), 2)
        self.assertEqual(len(batch["second"]), 1)
        self.assertGreaterEqual(bus.stream("first").backpressure, 3)
        stats = bus.watermarks()
        self.assertEqual([item["stream"] for item in stats], ["first", "second"])


if __name__ == "__main__":
    unittest.main()
