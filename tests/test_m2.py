"""M2 验收测试：实体原语、物化体、折叠复合体、树形快照、展开等价、配置校验。"""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import DEMO_DSL, build_demo_dsl
from config.graph import compile_graph
from engine.body import Body
from engine.bus import (
    SEM_DELTA,
    SEM_SNAPSHOT,
    EventBus,
    StreamSpec,
)
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from sdk.composite import CompositeBody
from sdk.container import ConfigError
from sdk.entity_store import (
    SCHEMA,
    apply_delta,
    digest,
    entity_count,
    migrate,
    new_state,
    patch,
    put,
    remove,
    snapshot,
    upsert,
)
from sdk.materializer import MaterializerBody


def counting(state, events):
    """纯计数统一体：只统计收到的事件数量。"""
    new_state_ = dict(state)
    new_state_["n"] = new_state_.get("n", 0) + len(events)
    return new_state_, []


def build_from_dsl(dsl=None, expand=False):
    """按 DSL 编译并装配引擎，返回 (compiled, bus, store, engine, trace)。"""
    compiled = compile_graph(DEMO_DSL if dsl is None else dsl, expand=expand)
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    store = StateStore()
    trace = TraceRecorder()
    engine = Engine(
        compiled.bodies,
        bus,
        store,
        trace_sink=trace,
        clock=BacktestClock(0.0),
    )
    return compiled, bus, store, engine, trace


def submit_input(engine, subject, n):
    """向 demo.in 注入一条确定性输入事件。"""
    engine.submit(
        "demo.in",
        new_event(
            "Evt",
            "demo.in",
            subject,
            {"n": int(n), "subject": subject},
            ts=float(n),
        ),
    )


def produced_rows(trace):
    """归一化全部业务产出事件（kind/subject/payload），忽略 id/ts/seq。"""
    rows = []
    for record in trace.snapshot()["events"]:
        if record["cat"] != "Evt":
            continue
        if record["kind"] == "demo.in":
            continue
        payload = record["envelope"]["payload"]
        rows.append(
            (
                record["cat"],
                record["kind"],
                record["subject"],
                json.dumps(payload, sort_keys=True, ensure_ascii=False),
            )
        )
    return rows


class EntityStoreTests(unittest.TestCase):
    """实体状态原语：纯函数、版本递增、未知操作与迁移报错。"""

    def test_new_state_shape(self):
        state = new_state()
        self.assertEqual(state["schema"], SCHEMA)
        self.assertEqual(state["version"], 0)
        self.assertEqual(state["entities"], {})

    def test_put_and_version_and_purity(self):
        state = new_state()
        result = put(state, "600000.SH", {"score": 1})
        self.assertEqual(result["version"], 1)
        self.assertEqual(result["entities"]["600000.SH"], {"score": 1})
        # 入参未被修改
        self.assertEqual(state["version"], 0)
        self.assertEqual(state["entities"], {})

    def test_upsert_merges_overwriting_same_keys(self):
        state = put(new_state(), "a", {"score": 1, "tag": "x"})
        result = upsert(state, "a", {"score": 5})
        self.assertEqual(result["entities"]["a"], {"score": 5, "tag": "x"})
        self.assertEqual(result["version"], 2)
        self.assertEqual(state["entities"]["a"], {"score": 1, "tag": "x"})

    def test_patch_requires_existing(self):
        state = put(new_state(), "a", {"score": 1})
        result = patch(state, "a", {"score": 2})
        self.assertEqual(result["entities"]["a"]["score"], 2)
        with self.assertRaises(ValueError):
            patch(new_state(), "missing", {"score": 1})

    def test_remove_requires_existing(self):
        state = put(new_state(), "a", {"score": 1})
        result = remove(state, "a")
        self.assertEqual(result["entities"], {})
        self.assertEqual(result["version"], 2)
        with self.assertRaises(ValueError):
            remove(new_state(), "missing")

    def test_apply_delta_all_ops(self):
        state = new_state()
        state = apply_delta(state, {"op": "put", "id": "a", "record": {"s": 1}})
        state = apply_delta(state, {"op": "upsert", "id": "a", "record": {"t": 2}})
        state = apply_delta(state, {"op": "patch", "id": "a", "fields": {"s": 3}})
        self.assertEqual(state["entities"]["a"], {"s": 3, "t": 2})
        state = apply_delta(state, {"op": "remove", "id": "a"})
        self.assertEqual(state["entities"], {})
        self.assertEqual(state["version"], 4)

    def test_apply_delta_unknown_op(self):
        with self.assertRaises(ValueError):
            apply_delta(new_state(), {"op": "noop", "id": "a"})
        with self.assertRaises(ValueError):
            apply_delta(new_state(), {"op": "put", "record": {}})

    def test_snapshot_copy_count_digest(self):
        state = put(new_state(), "a", {"score": 1})
        copied = snapshot(state)
        copied["entities"]["a"]["score"] = 9
        self.assertEqual(state["entities"]["a"]["score"], 1)
        self.assertEqual(entity_count(state), 1)
        self.assertEqual(digest(state), digest(put(new_state(), "a", {"score": 1})))
        self.assertNotEqual(digest(state), digest(new_state()))

    def test_migrate_unknown_schema(self):
        state = new_state()
        self.assertEqual(migrate(state, SCHEMA), state)
        with self.assertRaises(ValueError):
            migrate(state, "entity_store.v9")
        with self.assertRaises(ValueError):
            migrate({"schema": "unknown", "version": 0, "entities": {}}, SCHEMA)


class MaterializerTests(unittest.TestCase):
    """物化统一体：Delta 输入经原语更新，产出 Snapshot 事件。"""

    def _engine(self):
        bus = EventBus()
        bus.add_stream(
            StreamSpec("in.delta", {"demo.delta"}, semantics=SEM_DELTA, capacity=16)
        )
        bus.add_stream(
            StreamSpec(
                "out.snap", {"demo.snapshot"}, semantics=SEM_SNAPSHOT, capacity=16
            )
        )
        body = MaterializerBody("mat.body", "in.delta", "out.snap", "demo.snapshot")
        engine = Engine([body], bus, StateStore())
        return body, engine, bus

    def test_delta_to_snapshot(self):
        body, engine, bus = self._engine()
        engine.submit(
            "in.delta",
            new_event(
                "Evt",
                "demo.delta",
                "600000.SH",
                {"op": "put", "id": "600000.SH", "record": {"score": 1}},
            ),
        )
        engine.iterate()
        events = bus.stream("out.snap").drain()
        self.assertEqual(len(events), 1)
        event = events[0]
        self.assertEqual(event.kind, "demo.snapshot")
        self.assertEqual(event.subject, "600000.SH")
        self.assertEqual(event.payload["version"], 1)
        self.assertEqual(event.payload["schema"], SCHEMA)
        self.assertEqual(
            event.payload["entities"]["600000.SH"]["score"], 1
        )
        self.assertEqual(body.entity_summary()["count"], 1)

        engine.submit(
            "in.delta",
            new_event(
                "Evt",
                "demo.delta",
                "600000.SH",
                {"op": "patch", "id": "600000.SH", "fields": {"score": 2}},
            ),
        )
        engine.iterate()
        events = bus.stream("out.snap").drain()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].payload["version"], 2)
        self.assertEqual(events[0].payload["entities"]["600000.SH"]["score"], 2)

    def test_materializer_only_uses_primitives(self):
        source = (ROOT / "sdk" / "materializer.py").read_text(encoding="utf-8")
        self.assertIn("apply_delta", source)
        self.assertNotIn('["entities"]', source)
        self.assertNotIn("store[\"entities\"]", source)


class FoldedCompositeTests(unittest.TestCase):
    """折叠态：父体被引擎调用，子体不独立订阅，dispatch 与未匹配计数。"""

    def test_parent_routes_and_children_are_hidden(self):
        compiled, bus, store, engine, trace = build_from_dsl()
        submit_input(engine, "600000.SH", 1)
        engine.iterate()

        parent = engine.body_table["clean.hotspot"]
        self.assertIsInstance(parent, CompositeBody)
        self.assertEqual(parent.state["children"]["hotspot.scan"]["scanned"], 1)
        self.assertEqual(parent.state["routed"], 1)
        self.assertNotIn("hotspot.scan", engine.body_table)
        self.assertNotIn("hotspot.score", engine.body_table)
        for ids in engine.subscription_table.values():
            self.assertNotIn("hotspot.scan", ids)
            self.assertNotIn("hotspot.score", ids)
        self.assertIn("clean.hotspot", engine.subscription_table["demo.in"])

        # demo.delta 在下一帧投递，父体路由到 hotspot.score
        engine.iterate()
        self.assertEqual(parent.state["children"]["hotspot.score"]["scored"], 1)

        routes = {(row["child"], row["kind"]): row["count"] for row in parent.routes()}
        self.assertEqual(routes[("hotspot.scan", "demo.in")], 1)
        self.assertEqual(routes[("hotspot.score", "demo.delta")], 1)

    def test_unmatched_counted(self):
        compiled, bus, store, engine, trace = build_from_dsl()
        parent = engine.body_table["clean.hotspot"]
        state, out = parent.fn(
            parent.state,
            [new_event("Evt", "demo.out", "600000.SH", {"n": 1})],
        )
        self.assertEqual(out, [])
        self.assertEqual(state["unmatched"], 1)
        self.assertEqual(state["routed"], 0)


class TreeSnapshotTests(unittest.TestCase):
    """I5：折叠父体与子体快照按 body_id 独立存取，互不覆盖。"""

    def test_parent_and_children_parts(self):
        compiled, bus, store, engine, trace = build_from_dsl()
        submit_input(engine, "600000.SH", 1)
        engine.iterate()
        engine.iterate()

        ids = store.ids()
        for body_id in ("clean.hotspot", "hotspot.scan", "hotspot.score"):
            self.assertIn(body_id, ids)
        self.assertNotEqual(store.get("clean.hotspot"), store.get("hotspot.scan"))
        self.assertNotEqual(store.get("clean.hotspot"), store.get("hotspot.score"))
        self.assertNotEqual(store.get("hotspot.scan"), store.get("hotspot.score"))
        total = sum(len(store.get(body_id)) for body_id in ids)
        self.assertEqual(store.total_bytes(), total)


class ExpandedCompileTests(unittest.TestCase):
    """展开编译：父体消失，子体成为顶层并拥有独立订阅。"""

    def test_expand_promotes_children(self):
        compiled = compile_graph(DEMO_DSL, expand=True)
        ids = [body.id for body in compiled.bodies]
        self.assertNotIn("clean.hotspot", ids)
        self.assertIn("hotspot.scan", ids)
        self.assertIn("hotspot.score", ids)
        self.assertIn("已展开复合统一体", "；".join(compiled.issues))
        self.assertNotIn("clean.hotspot", compiled.source_subscriptions)

        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        engine = Engine(compiled.bodies, bus, StateStore(), clock=BacktestClock(0.0))
        self.assertNotIn("clean.hotspot", engine.body_table)
        self.assertIn("hotspot.scan", engine.subscription_table["demo.in"])
        self.assertIn("hotspot.score", engine.subscription_table["demo.delta"])

        submit_input(engine, "600000.SH", 1)
        engine.iterate()
        self.assertEqual(engine.body_table["hotspot.scan"].state["scanned"], 1)


class EquivalenceTests(unittest.TestCase):
    """I10/I11：折叠态与展开态外部行为等价。"""

    INPUTS = [("600000.SH", 1), ("000001.SZ", 2), ("600000.SH", 3), ("300750.SZ", 4)]

    def _run(self, expand):
        compiled, bus, store, engine, trace = build_from_dsl(expand=expand)
        for subject, n in self.INPUTS:
            submit_input(engine, subject, n)
            engine.iterate()
        engine.iterate()
        return produced_rows(trace), engine

    def test_folded_and_expanded_event_sequences_match(self):
        folded_rows, folded_engine = self._run(False)
        expanded_rows, expanded_engine = self._run(True)
        self.assertTrue(folded_rows)
        self.assertEqual(folded_rows, expanded_rows)

    def test_child_outputs_match(self):
        folded_rows, _ = self._run(False)
        expanded_rows, _ = self._run(True)
        folded_delta = [row for row in folded_rows if row[1] == "demo.delta"]
        expanded_delta = [row for row in expanded_rows if row[1] == "demo.delta"]
        self.assertEqual(folded_delta, expanded_delta)
        self.assertEqual(len(folded_delta), len(self.INPUTS))


class DeletionTests(unittest.TestCase):
    """I9/删除检验：删掉复合体后其余统一体仍可运行且无残留订阅。"""

    def test_removed_composite_has_no_children_subscriptions(self):
        dsl = build_demo_dsl()
        dsl["bodies"] = [
            node for node in dsl["bodies"] if node["id"] != "clean.hotspot"
        ]
        compiled = compile_graph(dsl)
        ids = [body.id for body in compiled.bodies]
        for body_id in ("clean.hotspot", "hotspot.scan", "hotspot.score"):
            self.assertNotIn(body_id, ids)

        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        engine = Engine(compiled.bodies, bus, StateStore(), clock=BacktestClock(0.0))
        for stream_ids in engine.subscription_table.values():
            self.assertNotIn("hotspot.scan", stream_ids)
            self.assertNotIn("hotspot.score", stream_ids)

        submit_input(engine, "600000.SH", 1)
        engine.iterate()
        self.assertEqual(engine.body_table["demo.mapper"].state["processed"], 1)


class ConfigValidationTests(unittest.TestCase):
    """配置期校验：重复 id、未知流、kind 不匹配、dispatch 悬空、无 children。"""

    def test_duplicate_id(self):
        dsl = build_demo_dsl()
        dsl["bodies"].append(copy.deepcopy(dsl["bodies"][1]))
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_unknown_stream(self):
        dsl = build_demo_dsl()
        dsl["bodies"][1]["subscribe"] = ["nope.stream"]
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_kind_not_in_schema(self):
        dsl = build_demo_dsl()
        dsl["bodies"][1]["produce"] = ["demo.delta"]
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dispatch_unknown_child(self):
        dsl = build_demo_dsl()
        dsl["bodies"][3]["dispatch"][0]["child"] = "nope.child"
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_composite_without_children(self):
        dsl = build_demo_dsl()
        dsl["bodies"][3]["children"] = []
        with self.assertRaises(ConfigError):
            compile_graph(dsl)


class ContainerAnnotationTests(unittest.TestCase):
    """容器标注：纯组织容器违规报错，有功能容器可正常编译。"""

    def test_pure_organizer_with_state_and_produce_rejected(self):
        dsl = build_demo_dsl()
        dsl["bodies"][1]["container"] = {
            "category": "A",
            "name": "分组容器",
            "pure": True,
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_functional_container_compiles(self):
        dsl = build_demo_dsl()
        dsl["bodies"][1]["container"] = {
            "category": "B",
            "name": "顺序路由",
            "pure": False,
            "local_state_schema": "demo.mapper.v1",
        }
        compiled = compile_graph(dsl)
        mapper = compiled.bodies[1]
        self.assertEqual(mapper.container.name, "顺序路由")
        self.assertFalse(mapper.container.pure_organizer)


class TimerProxyTests(unittest.TestCase):
    """折叠态定时代理：唯一堆注册 <child>::<kind>，父体路由到子体。"""

    def test_proxy_registration_and_routing(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("timer.ticks", {"timer.tick"}, capacity=16))
        child = Body(
            "child.tick",
            ["timer.ticks"],
            [],
            {"ticks": 0},
            counting,
            label="子定时体",
        )
        parent = CompositeBody(
            "parent.body",
            [child],
            [],
            folded=True,
            label="定时代理父体",
            timers=[
                {"child": "child.tick", "kind": "slow", "interval": 1.0, "end_time": 5.0}
            ],
        )
        engine = Engine([parent], bus, StateStore(), clock=BacktestClock(0.0))
        registrations = parent.timer_registrations()
        self.assertEqual(len(registrations), 1)
        self.assertEqual(registrations[0]["body_id"], "parent.body")
        self.assertEqual(registrations[0]["kind"], "child.tick::slow")
        self.assertIn("child.tick::slow", parent.timer_proxy)

        engine.timer.register(
            registrations[0]["body_id"],
            registrations[0]["kind"],
            registrations[0]["interval"],
            registrations[0]["end_time"],
        )
        self.assertEqual(engine.timer.size, 1)

        engine.clock.advance(1.0)
        engine.iterate()
        self.assertEqual(
            engine.body_table["parent.body"].state["children"]["child.tick"]["n"], 1
        )
        self.assertEqual(engine.body_table["parent.body"].state["routed"], 1)
        # 仍然只有一个定时器注册项（唯一堆），以子体代理 kind 注册
        entries = engine.timer.entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["kind"], "child.tick::slow")
        self.assertEqual(entries[0]["body"], "parent.body")

        engine.clock.advance(1.0)
        engine.iterate()
        self.assertEqual(
            engine.body_table["parent.body"].state["children"]["child.tick"]["n"], 2
        )


if __name__ == "__main__":
    unittest.main()
