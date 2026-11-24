"""M3 测试：池角色生命周期、读写分离、定时推进、展开/折叠迁移与运行中切换。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import build_demo_dsl
from config.graph import compile_graph
from engine.bus import EventBus, StreamSpec
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from run import System
from sdk.composite import CompositeBody
from sdk.lifecycle import (
    PHASES,
    PHASE_ADMITTED,
    PHASE_CANDIDATE,
    PHASE_LEAVING,
    PHASE_RESIDENT,
    PHASE_TERMINATED,
    can_transition,
    cycle_transitions,
    default_transitions,
    is_terminal,
    transition,
    validate_lifecycle,
)
from sdk.pool import (
    OrderBookBody,
    PoolBody,
    PositionBookBody,
    new_pool_state,
)
from sdk.refactor import migrate_switch, write_record

# B15 引擎常数性基线：engine/*.py 的总行数。引擎结构变化时该基线随之更新，
# 本任务仅在 engine/core.py 增加 seed_states 与 apply_graph_version 两处通用能力；
# S23 另在 engine/bus.py 增加流/总线 peek（落盘在途事件的只读快照，8 行）。
# 2026-11-24 更新（任务 6 R1 单一数据通道）：engine/core.py 新增
# metrics_stream 参数（__init__）与 _publish_metrics/_flush_metrics
# （iterate 尾排），2 hunk 共 +66 行（spec 6.9④ 钉死），基线 1156 → 1222。
ENGINE_LINE_BASELINE = 1222

POOL_STREAMS = [
    StreamSpec("timer.ticks", ["timer.tick"], key="subject", semantics="Command", capacity=32),
    StreamSpec("pool.command", ["pool.command"], semantics="Command", capacity=32),
    StreamSpec("pool.snapshot", ["pool.snapshot"], semantics="Snapshot", capacity=32),
    StreamSpec("pool.delta", ["pool.delta"], semantics="Delta", capacity=64),
    StreamSpec("pool.sorted", ["pool.sorted"], semantics="Snapshot", capacity=32),
    StreamSpec("pool.alert", ["pool.alert"], semantics="Snapshot", capacity=32),
]


def command(op, entity_id, score=None, key=None, expected=None, ts=0, cat="Cmd", body="tester"):
    """构造一条池写命令信封。"""
    payload = {"op": op, "id": entity_id}
    if score is not None:
        payload["score"] = score
        payload["record"] = {"score": score}
    meta = {"body": body}
    if key is not None:
        meta["idempotency_key"] = key
    if expected is not None:
        meta["expected_version"] = expected
    return new_event(cat, "pool.command", entity_id, payload, meta, ts=ts)


def tick(pool_id, kind, ts):
    """构造一条发给池体的到时事件。"""
    return new_event("Tmr", "timer.tick", pool_id, {"kind": kind}, {"body": pool_id}, ts=ts)


def feed(pool, events):
    """直接调用统一体 fn 并把返回的新 state 写回实例。"""
    state, out = pool.fn(pool.state, events)
    pool.state = state
    return out


def make_engine(bodies, streams=None):
    """装配含指定统一体与流的引擎（回测时钟）。"""
    bus = EventBus()
    for spec in (POOL_STREAMS if streams is None else streams):
        bus.add_stream(spec)
    trace = TraceRecorder()
    engine = Engine(list(bodies), bus, StateStore(), trace_sink=trace, clock=BacktestClock(0.0))
    return engine, trace


def demo_streams():
    """DEMO_DSL 编译后的流规格。"""
    return compile_graph(build_demo_dsl()).streams


def pump_demo(system, frames):
    """用回测时钟注入 demo.in 并逐帧迭代（确定性时间戳）。"""
    for index in range(frames):
        subject = ["600000.SH", "000001.SZ", "300750.SZ"][index % 3]
        system.engine.submit(
            "demo.in",
            new_event(
                "Evt",
                "demo.in",
                subject,
                {"n": index, "subject": subject},
                {"source": "test"},
                ts=system.clock.now(),
            ),
        )
        system.clock.advance(1.2)
        system.engine.iterate()


def entry_keys(engine) -> set:
    """定时条目集合 ((body, kind))。"""
    return {(row["body"], row["kind"]) for row in engine.timer.entries()}


class LifecycleTests(unittest.TestCase):
    """生命周期状态机纯函数与规范表。"""

    def test_canonical_table_matches_spec(self):
        self.assertEqual(PHASES, (PHASE_CANDIDATE, PHASE_ADMITTED, PHASE_RESIDENT, PHASE_LEAVING, PHASE_TERMINATED))
        expected = {
            (PHASE_CANDIDATE, "admit"): PHASE_ADMITTED,
            (PHASE_CANDIDATE, "reject"): PHASE_TERMINATED,
            (PHASE_ADMITTED, "reside"): PHASE_RESIDENT,
            (PHASE_RESIDENT, "expire"): PHASE_LEAVING,
            (PHASE_LEAVING, "exit"): PHASE_TERMINATED,
            (PHASE_TERMINATED, "reset"): PHASE_CANDIDATE,
            (PHASE_RESIDENT, "alert"): PHASE_RESIDENT,
            (PHASE_RESIDENT, "sector_change"): PHASE_RESIDENT,
        }
        self.assertEqual(default_transitions(), expected)

    def test_terminal_phase_only_reset(self):
        self.assertTrue(is_terminal(PHASE_TERMINATED))
        self.assertFalse(is_terminal(PHASE_LEAVING))
        for trigger in ("admit", "reside", "expire", "exit", "reject", "alert", "sector_change"):
            self.assertFalse(can_transition(PHASE_TERMINATED, trigger))

    def test_transition_raises_on_unknown(self):
        with self.assertRaises(ValueError):
            transition(PHASE_CANDIDATE, "exit")
        with self.assertRaises(ValueError):
            transition("NoSuchPhase", "admit")

    def test_validate_passes_and_cycle_positions(self):
        self.assertTrue(validate_lifecycle(PHASES, default_transitions()))
        table = cycle_transitions(("Flat", "Opening", "Open", "Reducing", "Closed"))
        self.assertTrue(validate_lifecycle(("Flat", "Opening", "Open", "Reducing", "Closed"), table))
        self.assertEqual(table[("Flat", "admit")], "Opening")
        self.assertEqual(table[("Open", "expire")], "Reducing")
        self.assertEqual(table[("Closed", "reset")], "Flat")

    def test_validate_rejects_missing_out_edge(self):
        table = default_transitions()
        del table[(PHASE_LEAVING, "exit")]
        with self.assertRaises(ValueError):
            validate_lifecycle(PHASES, table)

    def test_validate_rejects_unreachable(self):
        phases = ("A", "B", "C", "D", "E")
        table = {
            ("A", "admit"): "A",
            ("B", "reside"): "B",
            ("C", "expire"): "C",
            ("D", "exit"): "D",
            ("E", "reset"): "A",
        }
        with self.assertRaises(ValueError):
            validate_lifecycle(phases, table)

    def test_cycle_transitions_rejects_wrong_length(self):
        with self.assertRaises(ValueError):
            cycle_transitions(("only", "four", "phases", "here"))


class PoolSchemaTests(unittest.TestCase):
    """池 state schema、读写接口与过滤。"""

    def test_state_schema_fields(self):
        state = new_pool_state(capacity=6, phases=PHASES, segments=("hot", "warm", "cold"), schema_name="pool.v1")
        for key in ("schema", "version", "capacity", "phases", "segments", "entities", "stage_counts", "throughput", "applied_keys", "last_ts"):
            self.assertIn(key, state)
        self.assertEqual(state["schema"], "pool.v1")
        self.assertEqual(state["stage_counts"], {phase: 0 for phase in PHASES})
        self.assertEqual(state["throughput"], {"submitted": 0, "admitted": 0, "rejected": 0, "expired": 0, "terminated": 0})

    def test_write_entry_and_read_interfaces(self):
        pool = PoolBody("pool.a")
        self.assertIn("pool.command", pool.subscribe)
        self.assertEqual(
            list(pool.produce),
            ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
        )
        self.assertEqual(
            list(pool.out_kinds),
            ["pool.snapshot", "pool.delta", "pool.sorted", "pool.alert"],
        )

    def test_filters_only_own_subject(self):
        pool = PoolBody("pool.a")
        self.assertEqual(pool.filters, {"timer.ticks": {"subject": ["pool.a"]}})
        engine, _trace = make_engine([pool])
        engine.submit("timer.ticks", tick("pool.other", "expire_tick", 5.0))
        engine.iterate()
        self.assertEqual(pool.state["last_ts"], 0.0)
        engine.submit("timer.ticks", tick("pool.a", "expire_tick", 5.0))
        engine.iterate()
        self.assertEqual(pool.state["last_ts"], 5.0)

    def test_command_requires_cmd_or_evt_cat(self):
        pool = PoolBody("pool.a")
        out = feed(pool, [command("submit", "A", score=3, cat="St")])
        self.assertEqual(out, [])
        self.assertEqual(pool.state["entities"], {})

    def test_submit_admit_reside_flow(self):
        pool = PoolBody("pool.a", capacity=4)
        feed(pool, [command("submit", "A", score=3)])
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_CANDIDATE)
        feed(pool, [command("admit", "A")])
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_ADMITTED)
        feed(pool, [command("reside", "A")])
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_RESIDENT)
        counts = pool.state["stage_counts"]
        self.assertEqual(counts[PHASE_RESIDENT], 1)
        self.assertEqual(counts[PHASE_CANDIDATE], 0)
        self.assertEqual(sum(counts.values()), 1)


class PoolWriteTests(unittest.TestCase):
    """写接口的幂等、版本、容量与非法转换。"""

    def test_idempotency_key_skips(self):
        pool = PoolBody("pool.a", capacity=4)
        feed(pool, [command("submit", "A", score=3, key="k1")])
        version = pool.state["version"]
        out = feed(pool, [command("submit", "A", score=5, key="k1")])
        self.assertEqual(out, [])
        self.assertEqual(pool.state["version"], version)
        self.assertEqual(pool.state["applied_keys"], ["k1"])

    def test_expected_version_mismatch_alerts(self):
        pool = PoolBody("pool.a", capacity=4)
        out = feed(pool, [command("submit", "A", score=3, expected=7)])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].kind, "pool.alert")
        self.assertEqual(out[0].payload["reason"], "stale_version")
        self.assertEqual(pool.state["entities"], {})
        self.assertEqual(pool.state["version"], 0)

    def test_capacity_rejects_and_alerts(self):
        pool = PoolBody("pool.a", capacity=1)
        feed(pool, [command("submit", "A", score=3)])
        out = feed(pool, [command("submit", "B", score=4)])
        self.assertEqual(pool.state["throughput"]["rejected"], 1)
        self.assertNotIn("B", pool.state["entities"])
        alerts = [event for event in out if event.kind == "pool.alert"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].payload["reason"], "capacity")
        self.assertEqual(alerts[0].subject, "pool.a")

    def test_invalid_transition_alerts_and_keeps_state(self):
        pool = PoolBody("pool.a", capacity=4)
        feed(pool, [command("submit", "A", score=3)])
        version = pool.state["version"]
        out = feed(pool, [command("reside", "A")])
        alerts = [event for event in out if event.kind == "pool.alert"]
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].payload["reason"], "invalid_transition")
        self.assertEqual(pool.state["version"], version)
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_CANDIDATE)

    def test_reset_returns_to_candidate(self):
        pool = PoolBody("pool.a", capacity=4)
        feed(pool, [command("submit", "A", score=2), command("reject", "A")])
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_TERMINATED)
        feed(pool, [command("reset", "A")])
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_CANDIDATE)

    def test_command_applies_only_after_iterate(self):
        pool = PoolBody("pool.a", capacity=4)
        engine, _trace = make_engine([pool])
        engine.submit("pool.command", command("submit", "A", score=3))
        self.assertEqual(pool.state["entities"], {})
        engine.iterate()
        self.assertIn("A", pool.state["entities"])


class PoolTimerTests(unittest.TestCase):
    """定时推进、告警、分段与排序。"""

    def test_business_silent_lifecycle_advances(self):
        pool = PoolBody(
            "pool.a",
            capacity=4,
            admit_grace=1.0,
            reside_grace=1.0,
            expire_seconds=2.0,
            leave_grace=1.0,
            expire_interval=1.0,
        )
        feed(pool, [command("submit", "A", score=3)])
        phases = []
        seen = [tick("pool.a", "expire_tick", 1.0)]
        for event in seen:
            self.assertEqual(event.cat, "Tmr")
        feed(pool, seen)
        phases.append(pool.state["entities"]["A"]["phase"])
        feed(pool, [tick("pool.a", "expire_tick", 2.0)])
        phases.append(pool.state["entities"]["A"]["phase"])
        feed(pool, [tick("pool.a", "expire_tick", 4.0)])
        phases.append(pool.state["entities"]["A"]["phase"])
        feed(pool, [tick("pool.a", "expire_tick", 5.0)])
        phases.append(pool.state["entities"]["A"]["phase"])
        self.assertEqual(
            phases,
            [PHASE_ADMITTED, PHASE_RESIDENT, PHASE_LEAVING, PHASE_TERMINATED],
        )
        self.assertEqual(pool.state["throughput"]["expired"], 1)
        self.assertEqual(pool.state["throughput"]["terminated"], 1)

    def test_three_timer_registrations(self):
        pool = PoolBody("pool.a", expire_interval=2.0, alert_interval=3.0, sector_interval=5.0)
        regs = pool.timer_registrations()
        self.assertEqual(
            [(row["kind"], row["interval"]) for row in regs],
            [("expire_tick", 2.0), ("alert_tick", 3.0), ("sector_check_tick", 5.0)],
        )
        self.assertTrue(all(row["body_id"] == "pool.a" for row in regs))
        self.assertTrue(all(row["end_time"] is None for row in regs))

    def test_all_timers_share_single_heap(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        keys = entry_keys(system.engine)
        pool_kinds = {"expire_tick", "alert_tick", "sector_check_tick"}
        for body_id in ("pool.candidate", "pool.resident"):
            for kind in pool_kinds:
                self.assertIn((body_id, kind), keys)
        self.assertIn(("clock.heartbeat", "clock.tick"), keys)
        self.assertIn(("clean.hotspot", "hotspot.score::score.tick"), keys)
        # 所有注册都落在引擎持有的唯一堆上（I6）
        self.assertIs(system.timer_client.timer, system.engine.timer)

    def test_expire_tick_emits_snapshot_and_sorted(self):
        pool = PoolBody("pool.a", capacity=5)
        feed(pool, [command("submit", "A", score=1), command("submit", "B", score=7)])
        out = feed(pool, [tick("pool.a", "expire_tick", 10.0)])
        kinds = [event.kind for event in out]
        self.assertIn("pool.snapshot", kinds)
        self.assertIn("pool.sorted", kinds)
        snapshot = [event for event in out if event.kind == "pool.snapshot"][0]
        self.assertEqual(snapshot.subject, "pool.a")
        self.assertEqual(snapshot.payload["count"], 2)
        self.assertEqual(snapshot.payload["fill"], 0.4)
        self.assertEqual([row["id"] for row in snapshot.payload["entities"]], ["A", "B"])

    def test_sorted_is_deterministic_desc(self):
        pool = PoolBody("pool.a", capacity=6)
        feed(pool, [command("submit", "A", score=1), command("submit", "B", score=7), command("submit", "C", score=7)])
        out = feed(pool, [tick("pool.a", "expire_tick", 10.0)])
        sorted_event = [event for event in out if event.kind == "pool.sorted"][0]
        self.assertEqual(sorted_event.payload["ids"], ["B", "C", "A"])
        self.assertEqual(sorted_event.payload["scores"], {"A": 1, "B": 7, "C": 7})
        self.assertEqual(sorted_event.payload["order"], "desc")

    def test_alert_tick_low_score_and_near_capacity(self):
        pool = PoolBody("pool.a", capacity=2, alert_threshold=2)
        feed(pool, [command("submit", "A", score=0), command("submit", "B", score=5)])
        for event in [command("admit", "A"), command("reside", "A"), command("admit", "B"), command("reside", "B")]:
            feed(pool, [event])
        out = feed(pool, [tick("pool.a", "alert_tick", 10.0)])
        reasons = [event.payload["reason"] for event in out if event.kind == "pool.alert"]
        self.assertIn("low_score", reasons)
        self.assertIn("near_capacity", reasons)
        self.assertEqual(reasons.count("near_capacity"), 1)

    def test_sector_check_recomputes_segment(self):
        pool = PoolBody("pool.a", capacity=4, alert_threshold=2)
        feed(pool, [command("submit", "A", score=1)])
        self.assertEqual(pool.state["entities"]["A"]["segment"], "cold")
        out = feed(pool, [tick("pool.a", "sector_check_tick", 5.0)])
        self.assertEqual(out, [])
        feed(pool, [command("update", "A", score=5)])
        out = feed(pool, [tick("pool.a", "sector_check_tick", 10.0)])
        self.assertEqual(pool.state["entities"]["A"]["segment"], "hot")
        self.assertTrue(any(event.kind == "pool.delta" for event in out))

    def test_recent_transitions_and_alerts_are_bounded(self):
        pool = PoolBody("pool.a", capacity=4)
        feed(pool, [command("submit", "A", score=1)])
        for _ in range(25):
            feed(pool, [command("update", "A", score=3)])
        self.assertEqual(len(pool.recent_transitions()), 20)
        self.assertTrue(pool.recent_transitions()[-1]["trigger"] in ("sector_change", "update"))


class ChainTests(unittest.TestCase):
    """候选池 → 停留池的 delta 链路与自激防护。"""

    def test_external_resident_delta_ingested(self):
        pool = PoolBody("pool.resident", capacity=4, chain_from_delta=True)
        self.assertIn("pool.delta", pool.subscribe)
        out = feed(
            pool,
            [
                new_event(
                    "Evt",
                    "pool.delta",
                    "A",
                    {"op": "put", "id": "A", "record": {"phase": "Resident", "score": 6}},
                    {"body": "pool.candidate"},
                )
            ],
        )
        self.assertEqual(pool.state["entities"]["A"]["phase"], PHASE_RESIDENT)
        self.assertEqual(pool.state["entities"]["A"]["score"], 6)
        # 链式入池立即产出一条 delta 供下游观察，但不产生自激回环
        self.assertEqual([event.kind for event in out], ["pool.delta"])
        self.assertEqual(out[0].payload["record"]["phase"], PHASE_RESIDENT)

    def test_self_delta_ignored_and_no_explosion(self):
        pool = PoolBody("pool.chain", capacity=4, chain_from_delta=True)
        engine, _trace = make_engine([pool])
        engine.submit("pool.command", command("submit", "A", score=3))
        for _ in range(3):
            engine.clock.advance(1.2)
            engine.iterate()
        version = pool.state["version"]
        for _ in range(20):
            engine.clock.advance(1.2)
            engine.iterate()
        # 自产 delta 被本池忽略：无自激、版本稳定、实体不重复
        self.assertEqual(pool.state["version"], version)
        self.assertEqual(len(pool.state["entities"]), 1)


class ContainerTests(unittest.TestCase):
    """F 类容器：持仓簿与订单簿。"""

    def test_position_book_phases_and_command(self):
        book = PositionBookBody()
        self.assertEqual(book.id, "position.book")
        self.assertEqual(book.phases, ("Flat", "Opening", "Open", "Reducing", "Closed"))
        self.assertEqual(book.state["schema"], "position_book.v1")
        feed(book, [command("submit", "P1", score=1)])
        self.assertEqual(book.state["entities"]["P1"]["phase"], "Flat")
        feed(book, [command("admit", "P1")])
        self.assertEqual(book.state["entities"]["P1"]["phase"], "Opening")

    def test_order_book_phases_and_command(self):
        book = OrderBookBody()
        self.assertEqual(book.id, "order.book")
        self.assertEqual(book.phases, ("Draft", "Submitted", "Partial", "Filled", "Cancelled"))
        self.assertEqual(book.state["schema"], "order_book.v1")
        feed(book, [command("submit", "O1", score=1)])
        feed(book, [command("admit", "O1")])
        feed(book, [command("reside", "O1")])
        feed(book, [command("expire", "O1")])
        feed(book, [command("exit", "O1")])
        self.assertEqual(book.state["entities"]["O1"]["phase"], "Cancelled")
        self.assertEqual(book.state["stage_counts"]["Cancelled"], 1)


class RuntimeSwitchTests(unittest.TestCase):
    """运行中展开/折叠：state、定时迁移与记录。"""

    def test_runtime_expand_migrates_child_state(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        pump_demo(system, 4)
        parent = system.engine.body_table["clean.hotspot"]
        scanned = parent.state["children"]["hotspot.scan"]["scanned"]
        self.assertGreater(scanned, 0)

        result = system.expand_config(True)
        self.assertTrue(result["applied"])
        self.assertNotIn("clean.hotspot", system.engine.body_table)
        self.assertIn("hotspot.scan", system.engine.body_table)
        self.assertIn("hotspot.score", system.engine.body_table)
        self.assertEqual(system.engine.body_table["hotspot.scan"].state["scanned"], scanned)

        system.expand_config(False)
        self.assertIn("clean.hotspot", system.engine.body_table)
        parent = system.engine.body_table["clean.hotspot"]
        self.assertEqual(parent.state["children"]["hotspot.scan"]["scanned"], scanned)

    def test_runtime_expand_timer_migration(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        pump_demo(system, 2)
        keys = entry_keys(system.engine)
        self.assertIn(("clean.hotspot", "hotspot.score::score.tick"), keys)

        system.expand_config(True)
        keys = entry_keys(system.engine)
        self.assertNotIn(("clean.hotspot", "hotspot.score::score.tick"), keys)
        self.assertIn(("hotspot.score", "score.tick"), keys)
        duplicates = [row for row in system.engine.timer.entries() if (row["body"], row["kind"]) == ("hotspot.score", "score.tick")]
        self.assertEqual(len(duplicates), 1)

        system.expand_config(False)
        keys = entry_keys(system.engine)
        self.assertIn(("clean.hotspot", "hotspot.score::score.tick"), keys)
        self.assertNotIn(("hotspot.score", "score.tick"), keys)

    def test_migrate_switch_record_and_write(self):
        folded_compiled, folded_engine = _compiled_engine(False)
        expanded_compiled, _expanded_engine = _compiled_engine(True)
        plan = migrate_switch(
            folded_engine.body_table,
            expanded_compiled.bodies,
            folded_engine.timer.entries(),
            "expand",
        )
        record = plan["record"]
        for key in ("action", "bodies", "state_migration", "subscription_migration", "timer_migration", "semantic_diff", "equivalence"):
            self.assertIn(key, record)
        self.assertEqual(record["bodies"]["removed"], ["clean.hotspot"])
        self.assertIn("hotspot.scan", record["bodies"]["added"])
        self.assertIn("hotspot.scan", record["state_migration"]["migrated"])
        self.assertIn("hotspot.score::score.tick", [row["kind"] for row in record["timer_migration"]["cancelled"]])
        self.assertEqual(len(record["semantic_diff"]), 3)
        self.assertIn("折叠/展开外部事件序列等价（I11）", record["equivalence"])

        with tempfile.TemporaryDirectory() as tmp:
            path = write_record(record, tmp)
            self.assertTrue(Path(path).exists())
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            self.assertEqual(data["action"], "expand")
            self.assertIn("state_migration", data)

    def test_folded_expanded_equivalence(self):
        from tools.coupling_check import run_checks
        from tools import coupling_check

        folded_trace = TraceRecorder()
        folded = coupling_check.build_engine(compile_graph(build_demo_dsl(), expand=False), folded_trace)
        expanded_trace = TraceRecorder()
        expanded = coupling_check.build_engine(compile_graph(build_demo_dsl(), expand=True), expanded_trace)
        coupling_check.run_frames(folded, coupling_check.INPUTS)
        coupling_check.run_frames(expanded, coupling_check.INPUTS)
        folded.iterate()
        expanded.iterate()
        self.assertEqual(
            coupling_check.produced_kinds(folded_trace),
            coupling_check.produced_kinds(expanded_trace),
        )
        self.assertTrue(callable(run_checks))

    def test_coupling_check_script(self):
        proc = subprocess.run(
            [sys.executable, "tools/coupling_check.py"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads((ROOT / "artifacts" / "coupling" / "coupling.json").read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])
        self.assertTrue(report["expanded_deletion"]["ok"])
        self.assertTrue(report["equivalence"]["ok"])

    def test_tree_snapshot_has_pool_parts(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        pump_demo(system, 3)
        ids = system.store.ids()
        self.assertIn("pool.candidate", ids)
        self.assertIn("pool.resident", ids)

    def test_graph_and_telemetry_views(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        pump_demo(system, 3)
        graph = system.graph()
        card = [item for item in graph["cards"] if item["id"] == "pool.candidate"][0]
        self.assertIsNotNone(card["pool"])
        for key in ("stage_counts", "entities", "fill", "capacity"):
            self.assertIn(key, card["pool"])
        self.assertFalse(graph["expand"])

        telemetry = system.telemetry()
        self.assertIn("pool.candidate", telemetry["pools"])
        self.assertIn("recent_transitions", telemetry["pools"]["pool.candidate"])
        self.assertIn("recent_alerts", telemetry["pools"]["pool.candidate"])

        before = len(system.refactors)
        result = system.expand_config(True)
        self.assertTrue(result["applied"])
        self.assertTrue(result["expand"])
        self.assertEqual(len(system.refactors), before + 1)
        self.assertEqual(system.telemetry()["expand"], True)


class LineBudgetTests(unittest.TestCase):
    """B15：engine/*.py 行数常数性。"""

    def test_engine_line_count_is_constant(self):
        total = 0
        for path in sorted((ROOT / "engine").glob("*.py")):
            total += len(path.read_text(encoding="utf-8").splitlines())
        self.assertEqual(total, ENGINE_LINE_BASELINE)

        from engine.body import Body

        class Probe(Body):
            def __init__(self):
                super().__init__(
                    id="probe.body",
                    subscribe=["probe.in"],
                    produce=["probe.out"],
                    state={"n": 0},
                    fn=self._run,
                )

            def _run(self, state, events):
                new_state = dict(state)
                new_state["n"] = new_state.get("n", 0) + len(events)
                return new_state, []

        bus = EventBus()
        bus.add_stream(StreamSpec("probe.in", ["probe.in"], semantics="Delta", capacity=8))
        bus.add_stream(StreamSpec("probe.out", ["probe.out"], semantics="Delta", capacity=8))
        engine = Engine([Probe()], bus, StateStore(), clock=BacktestClock(0.0))
        self.assertIsNotNone(engine)

        total = 0
        for path in sorted((ROOT / "engine").glob("*.py")):
            total += len(path.read_text(encoding="utf-8").splitlines())
        self.assertEqual(total, ENGINE_LINE_BASELINE)


class StreamPeekTests(unittest.TestCase):
    """S23：流/总线的 peek 只读快照（落盘在途事件用，不取出、不推进）。"""

    def test_bus_peek_is_readonly_snapshot(self):
        bus = EventBus()
        bus.add_stream(StreamSpec("probe.in", ["probe.in"], semantics="Delta", capacity=4))
        bus.push("probe.in", new_event("Evt", "probe.in", "600000.SH", {"n": 1}, {}, ts=0.0))
        bus.push("probe.in", new_event("Evt", "probe.in", "000001.SZ", {"n": 2}, {}, ts=1.2))
        # 按流名快照：顺序保持、可重复读、队列深度不变
        first = bus.peek("probe.in")
        second = bus.peek("probe.in")
        self.assertEqual([event.subject for event in first], ["600000.SH", "000001.SZ"])
        self.assertEqual([event.subject for event in second], ["600000.SH", "000001.SZ"])
        self.assertEqual(bus.stream("probe.in").stats()["depth"], 2)
        # 排空后快照为空；未注册流按总线约定抛 KeyError
        batch = bus.next_batch()
        self.assertEqual(len(batch["probe.in"]), 2)
        self.assertEqual(bus.peek("probe.in"), [])
        with self.assertRaises(KeyError):
            bus.peek("probe.in.missing")


class TimerReplayTests(unittest.TestCase):
    """C5：定时器堆不进入快照；重放 TimerEvent 与重建堆结果一致。"""

    def test_heap_is_not_part_of_snapshot(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2)
        pump_demo(system, 3)
        # 任务 6（R1 单一数据通道）：装配侧基础设施体 sys.monitor/replay 的
        # 快照部件为空（聚合态不落盘，随 sys.metrics 通道每帧重建），不产生
        # store 分片；树形快照按「非空部件体 + 折叠态子体」计数，定时器条目
        # 仍不出现在 store 中。
        tree_ids = set()
        for body in system.engine.body_table.values():
            if not body.snapshot_parts(body.state):
                continue
            tree_ids.add(body.id)
            tree_ids.update(getattr(body, "child_ids", []) or [])
        self.assertEqual(set(system.store.ids()), tree_ids)
        self.assertGreaterEqual(len(system.timer.entries()), 3)
        # 定时器堆属于引擎旁路，不写进任何统一体快照字节
        for body_id in system.store.ids():
            raw = system.store.get(body_id).decode("utf-8")
            self.assertNotIn("expire_tick", raw)
            self.assertNotIn("alert_tick", raw)

    def test_replay_timer_events_rebuilds_same_state(self):
        from engine.timer import TimerHeap

        def run(heap):
            heap.register("probe.timer", "probe.tick", 2.0, None, now=0.0)
            seq = []
            for now in (2.0, 4.0, 6.0):
                due, _ = heap.pop_due(now)
                for entry in due:
                    seq.append((entry.body_id, entry.kind, entry.next_ts, entry.seq))
            return seq

        first = run(TimerHeap())
        # 用同一注册表重建堆并重放相同的时间推进，序列逐项一致
        second = run(TimerHeap())
        self.assertEqual(first, second)
        self.assertEqual([row[2] for row in first], [2.0, 4.0, 6.0])


def _compiled_engine(expand):
    """编译 DEMO_DSL 并装配含定时注册的引擎。"""
    compiled = compile_graph(build_demo_dsl(), expand=expand)
    bus = EventBus()
    for spec in compiled.streams:
        bus.add_stream(spec)
    engine = Engine(compiled.bodies, bus, StateStore(), trace_sink=TraceRecorder(), clock=BacktestClock(0.0))
    for body in engine.body_table.values():
        regs = list(body.timer_registrations()) if hasattr(body, "timer_registrations") else []
        if not regs:
            for spec in getattr(body, "timer_specs", []) or []:
                regs.append({"body_id": body.id, "kind": spec["kind"], "interval": spec.get("interval", 1.0), "end_time": spec.get("end_time")})
        for reg in regs:
            engine.timer.register(reg["body_id"], reg["kind"], reg["interval"], reg.get("end_time"))
    return compiled, engine


if __name__ == "__main__":
    unittest.main()
