"""M5 业务链路测试：确定性行情、热点复合体、池链路、订单执行、持仓与绩效、快照恢复。"""

from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest.runner import (
    build_system,
    check_restore,
    restore_system,
    run_backtest,
    snapshot_system,
)
from bodies.business import (
    SYMBOLS,
    MarketSourceBody,
    MomentumFactorBody,
    VolatilityFactorBody,
    bar_payload,
    load_csv_bars,
)
from bodies.pool_demo import SignalThresholdBody
from config.business_graph import BUSINESS_DSL, build_business_dsl
from config.catalog import CARDS
from config.demo_graph import DEMO_DSL
from config.graph import compile_graph
from engine.envelope import new_event
from engine.time_source import BacktestClock
from run import System

CHAIN_KINDS = [
    "market.session",
    "market.bar",
    "market.bar.routed",
    "market.bar.clean",
    "field.update.delta",
    "field.update",
    "factor.value",
    "pool.command",
    "pool.delta",
    "portfolio.target",
    "order.risk_ok",
    "order.intent",
    "order.routed",
    "fill.report",
    "position.update",
    "position.snapshot",
    "metrics.update",
    "metrics.report",
]


def _session_event(index, ts=1.0):
    return new_event(
        "Evt",
        "market.session",
        "CN",
        {"open": True, "index": index, "ts": ts},
        {"body": "clock.calendar"},
        ts=ts,
    )


def _run_body(body, events):
    """按引擎逐批调用统一体函数。"""
    state = copy.deepcopy(body.state)
    out = []
    for event in events:
        state, produced = body.fn(state, [event])
        out.extend(produced)
    return state, out


def _bar_bytes(seed, count=8):
    body = MarketSourceBody(seed=seed)
    state = copy.deepcopy(body.state)
    produced = []
    for index in range(1, count + 1):
        state, out = body.fn(state, [_session_event(index, ts=float(index))])
        produced.extend(out)
    return json.dumps([event.payload for event in produced], sort_keys=True)


class BusinessBarsTests(unittest.TestCase):
    def test_g1_same_seed_bars_identical(self):
        self.assertEqual(_bar_bytes(7), _bar_bytes(7))

    def test_g1_different_seed_bars_differ(self):
        self.assertNotEqual(_bar_bytes(7), _bar_bytes(11))

    def test_bar_payload_valid_and_in_range(self):
        for index in range(1, 10):
            for symbol in SYMBOLS:
                bar = bar_payload(7, index, symbol)
                self.assertEqual(bar["id"], symbol)
                self.assertGreaterEqual(bar["high"], bar["low"])
                self.assertGreater(bar["low"], 0.0)
                self.assertTrue(10.0 <= bar["low"] <= 200.0, bar)
                self.assertGreaterEqual(bar["close"], 10.0)
                self.assertLessEqual(bar["close"], 200.0)
                self.assertGreater(bar["volume"], 0)


def _write_csv(path, sessions=8):
    """写一份四标的行情 CSV：index 列显式标交易日。"""
    lines = ["index,symbol,open,high,low,close,volume"]
    for session in range(1, int(sessions) + 1):
        for offset, symbol in enumerate(SYMBOLS):
            close = 20.0 + offset * 3.0 + session * (0.4 + offset * 0.1)
            lines.append(
                "%d,%s,%.2f,%.2f,%.2f,%.2f,%d"
                % (
                    session,
                    symbol,
                    close - 0.2,
                    close + 0.3,
                    close - 0.3,
                    close,
                    1000 + session * 10,
                )
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


class CsvReplayTests(unittest.TestCase):
    """CSV 回放：按交易日分组、循环回放、非法列报错、回测与 CLI 确定性。"""

    def test_csv_rows_grouped_and_looped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            _write_csv(path, sessions=3)
            body = MarketSourceBody(csv_path=str(path))
            self.assertEqual("csv", body.stats()["source"])
            self.assertEqual(3, len(body.csv_groups))
            state = copy.deepcopy(body.state)
            produced = []
            for index in range(1, 8):
                state, batch = body.fn(state, [_session_event(index, ts=float(index))])
                produced.extend(batch)
            self.assertEqual(4 * 7, len(produced))
            first = produced[0].payload
            fourth = produced[12].payload
            self.assertEqual(first["id"], fourth["id"])
            self.assertEqual(first["close"], fourth["close"])
            self.assertEqual(4, fourth["index"])
            self.assertGreaterEqual(fourth["high"], fourth["low"])

    def test_exhausted_index_stays_within_days(self):
        """非循环行情源到末端后：index 停在 days，不得随会话继续增长。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            _write_csv(path, sessions=3)
            body = MarketSourceBody(csv_path=str(path), loop_groups=False)
            self.assertEqual(3, len(body.csv_groups))
            state = copy.deepcopy(body.state)
            for index in range(1, 9):
                state, batch = body.fn(state, [_session_event(index, ts=float(index))])
                self.assertLessEqual(int(state["index"]), len(body.csv_groups))
                if index > 3:
                    self.assertTrue(state["exhausted"])
                    self.assertEqual([], batch)
            body.state = state
            stats = body.stats()
            self.assertTrue(stats["exhausted"])
            self.assertEqual(stats["days"], stats["index"])
            self.assertEqual(3, stats["index"])

    def test_csv_requires_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.csv"
            path.write_text("symbol,open,close\n600000.SH,1,2\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_csv_bars(str(path))

    def test_backtest_with_csv_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            _write_csv(path, sessions=8)
            first = run_backtest(iterations=40, seed=7, csv_path=str(path))
            second = run_backtest(iterations=40, seed=7, csv_path=str(path))
            self.assertEqual(first["digest"], second["digest"])
            self.assertGreater(first["events"].get("fill.report", 0), 0)

    def test_csv_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            _write_csv(path, sessions=6)
            proc = subprocess.run(
                [sys.executable, "-m", "backtest.runner", "--csv", str(path),
                 "--iterations", "40"],
                cwd=str(ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONUTF8": "1"},
                timeout=180,
            )
            self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
            self.assertIn("digest=", proc.stdout)


def _bar_batch(session, closes):
    """构造一批 market.bar.clean（同批次覆盖多个标的）。"""
    batch = []
    for symbol, close in closes:
        batch.append(
            new_event(
                "Evt",
                "market.bar.clean",
                symbol,
                {
                    "id": symbol,
                    "open": close,
                    "high": close + 1.0,
                    "low": close - 1.0,
                    "close": close,
                    "volume": 1000,
                },
                {"body": "clean.bar_validator"},
                ts=float(session),
            )
        )
    return batch


def _run_sessions(body, sessions):
    """逐批次调用统一体，返回每批产出（最后写回 state 供 stats 读取）。"""
    state = copy.deepcopy(body.state)
    outputs = []
    for session, closes in enumerate(sessions, start=1):
        state, out = body.fn(state, _bar_batch(session, closes))
        outputs.append(out)
    body.state = state
    return outputs


def _zscore_stats(values):
    mean = sum(values) / len(values)
    std = math.sqrt(sum((item - mean) ** 2 for item in values) / len(values))
    return mean, std


class CrossSectionTests(unittest.TestCase):
    """因子横截面标准化：批次均值==0、标准差==1，零方差时全 0。"""

    def test_momentum_batch_zscore(self):
        sessions = []
        for session in range(1, 7):
            sessions.append(
                [
                    (symbol, 20.0 + offset * 3.0 + session * (0.5 + offset * 0.2))
                    for offset, symbol in enumerate(SYMBOLS)
                ]
            )
        body = MomentumFactorBody()
        outputs = _run_sessions(body, sessions)
        for out in outputs[:5]:
            self.assertEqual([], out)
        final = outputs[5]
        self.assertEqual(len(SYMBOLS), len(final))
        values = [event.payload["value"] for event in final]
        mean, std = _zscore_stats(values)
        self.assertLess(abs(mean), 1e-6)
        self.assertLess(abs(std - 1.0), 1e-6)
        for event in final:
            self.assertEqual("momentum", event.payload["factor"])
            self.assertIn("raw", event.payload)
            self.assertIn("price", event.payload)
        self.assertEqual(len(SYMBOLS), body.stats()["last_batch"]["count"])

    def test_zero_variance_all_zero(self):
        sessions = [[(symbol, 25.0) for symbol in SYMBOLS] for _ in range(6)]
        body = MomentumFactorBody()
        outputs = _run_sessions(body, sessions)
        final = outputs[5]
        self.assertEqual(len(SYMBOLS), len(final))
        self.assertEqual(
            [0.0] * len(SYMBOLS), [event.payload["value"] for event in final]
        )
        self.assertEqual(0.0, body.stats()["last_batch"]["std"])

    def test_volatility_batch_zscore(self):
        sessions = []
        for session in range(1, 7):
            sessions.append(
                [
                    (symbol, 20.0 + offset * 2.0 + session * (offset + 1.0))
                    for offset, symbol in enumerate(SYMBOLS)
                ]
            )
        body = VolatilityFactorBody()
        outputs = _run_sessions(body, sessions)
        final = outputs[5]
        self.assertEqual(len(SYMBOLS), len(final))
        values = [event.payload["value"] for event in final]
        mean, std = _zscore_stats(values)
        self.assertLess(abs(mean), 1e-6)
        self.assertLess(abs(std - 1.0), 1e-6)
        for event in final:
            self.assertEqual("volatility", event.payload["factor"])


class BusinessGraphTests(unittest.TestCase):
    def test_required_streams_and_capacities(self):
        names = {spec["name"] for spec in BUSINESS_DSL["streams"]}
        required = {
            "timer.ticks",
            "ctl",
            "clock.time",
            "market.session",
            "market.bar",
            "market.tick",
            "order.book",
            "market.bar.routed",
            "market.bar.dedup",
            "market.bar.aligned",
            "market.bar.filled",
            "market.bar.scored",
            "market.bar.checked",
            "data.survivorship.view",
            "data.fundamental",
            "data.alt",
            "data.macro",
            "data.corporate_action",
            "data.index_membership",
            "data.snapshot",
            "factor.turnover",
            "factor.composite",
            "factor.liquidity",
            "feature.event",
            "feature.prediction",
            "signal.ranking",
            "signal.timing",
            "signal.event_driven",
            "signal.mean_reversion",
            "signal.smoothed",
            "signal.resolved",
            "signal.decayed",
            "portfolio.constrained",
            "portfolio.rebalance",
            "portfolio.cash_adjusted",
            "portfolio.strategy_alloc",
            "portfolio.target_position",
            "risk.concentration_check",
            "risk.industry_check",
            "risk.vol_target",
            "risk.liquidity_check",
            "risk.correlation_check",
            "risk.compliance",
            "risk.circuit_breaker",
            "risk.stress_report",
            "risk.risk_budget",
            "clean.lookahead.alert",
            "clean.outlier.alert",
            "data.field.normalized",
            "market.bar.clean",
            "market.bar.adjusted",
            "field.update.delta",
            "field.update",
            "factor.value",
            "factor.ic",
            "factor.normalized",
            "pool.command",
            "pool.snapshot",
            "pool.delta",
            "pool.sorted",
            "pool.alert",
            "portfolio.target",
            "portfolio.optimized",
            "order.risk_ok",
            "risk.rule_hit",
            "risk.block",
            "risk.drawdown_ctrl",
            "risk.alert",
            "order.intent",
            "order.routed",
            "order.child",
            "order.state",
            "order.retry",
            "order.amend",
            "order.prioritized",
            "order.algo",
            "order.audit",
            "exec.vwap_slice",
            "exec.twap_slice",
            "exec.pov_slice",
            "exec.iceberg_slice",
            "exec.route_decision",
            "exec.slippage",
            "exec.analysis",
            "exec.cost",
            "position.margin",
            "position.reconcile",
            "position.adjustment",
            "position.account_view",
            "perf.attribution",
            "perf.tca",
            "perf.alert",
            "perf.health_report",
            "perf.export",
            "fill.report",
            "position.update",
            "position.snapshot",
            "metrics.update",
            "metrics.report",
            "view.render",
        }
        self.assertEqual(required, names)
        for spec in BUSINESS_DSL["streams"]:
            self.assertTrue(32 <= int(spec["capacity"]) <= 128, spec["name"])

    def test_business_dsl_covers_all_catalog_ids(self):
        ids = {node["id"] for node in BUSINESS_DSL["bodies"]}
        catalog_ids = {card["id"] for card in CARDS}
        self.assertEqual(catalog_ids, ids - {"market.hotspot_scan", "market.hotspot_score"})
        # 任务 8（P8-H24）：三视图体（view.dashboard/log/dynamic_graph）入册 91→94
        self.assertEqual(94, len(catalog_ids))

    def test_clean_hotspot_business_composite(self):
        node = next(item for item in BUSINESS_DSL["bodies"] if item["id"] == "clean.hotspot")
        self.assertEqual("composite", node["type"])
        self.assertTrue(node["folded"])
        child_ids = {child["id"] for child in node["children"]}
        self.assertEqual({"market.hotspot_scan", "market.hotspot_score"}, child_ids)
        self.assertEqual("business_hotspot_scan", node["children"][0]["type"])
        self.assertEqual("field.update.delta", node["children"][0]["produce"][0])
        self.assertEqual([{"child": "market.hotspot_score", "kind": "score.tick", "interval": 3.6}], node["timers"])
        # DEMO_DSL 保持原样，测试依赖旧的子体类型
        demo = next(item for item in DEMO_DSL["bodies"] if item["id"] == "clean.hotspot")
        self.assertEqual({"hotspot_scan", "hotspot_score"},
                         {child["type"] for child in demo["children"]})

    def test_pool_and_signal_params(self):
        bodies = {node["id"]: node for node in BUSINESS_DSL["bodies"]}
        candidate = bodies["pool.candidate"]["params"]
        resident = bodies["pool.resident"]["params"]
        self.assertEqual(5, candidate["capacity"])
        self.assertEqual(6.0, candidate["expire_seconds"])
        self.assertEqual(1, candidate["alert_threshold"])
        self.assertEqual(3, resident["capacity"])
        self.assertEqual(12.0, resident["expire_seconds"])
        self.assertTrue(resident["chain_from_delta"])
        signal = bodies["signal.threshold"]["params"]
        self.assertEqual(1, signal["threshold"])
        self.assertEqual(["factor.value"], signal["extra_streams"])
        self.assertEqual("pool.command", signal["out_stream"])

    def test_build_business_dsl_is_deep_copy(self):
        data = build_business_dsl()
        data["bodies"][0]["label"] = "改动"
        self.assertNotEqual("改动", BUSINESS_DSL["bodies"][0]["label"])


class BusinessChainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = run_backtest(iterations=120, seed=7)

    def test_g2_kind_coverage_and_order(self):
        events = self.result["events"]
        kinds = set(events)
        missing = [kind for kind in CHAIN_KINDS if kind not in kinds]
        self.assertEqual([], missing)
        # 链路首现顺序：利用 120 帧 trace 记录
        system = build_system()
        for _ in range(120):
            system.iterate(1.2)
        order = {}
        for record in system.trace.snapshot()["events"]:
            order.setdefault(record["kind"], int(record["seq"]))
        positions = [order[kind] for kind in CHAIN_KINDS]
        self.assertEqual(sorted(positions), positions, positions)

    def test_g2_orders_fills_positions_nonzero(self):
        events = self.result["events"]
        self.assertGreater(events.get("order.intent", 0), 0)
        self.assertGreater(events.get("fill.report", 0), 0)
        self.assertGreater(events.get("position.update", 0), 0)
        self.assertGreater(self.result["fills"], 0)
        self.assertGreater(self.result["positions"]["count"], 0)
        self.assertGreater(self.result["bars"], 0)

    def test_g3_pool_phases_observed(self):
        system = build_system()
        for _ in range(120):
            system.iterate(1.2)
        phases = set()
        for record in system.trace.snapshot()["events"]:
            if record["kind"] != "pool.delta":
                continue
            payload = (record.get("envelope") or {}).get("payload") or {}
            record_data = payload.get("record") or {}
            if record_data.get("phase"):
                phases.add(record_data["phase"])
        self.assertEqual(
            {"Candidate", "Admitted", "Resident", "Leaving", "Terminated"}, phases
        )

    def test_g3_resident_pool_populated_and_expires(self):
        system = build_system()
        max_count = 0
        for _ in range(120):
            system.iterate(1.2)
            max_count = max(max_count, system.body("pool.resident").pool_summary()["count"])
        summary = system.body("pool.resident").pool_summary()
        self.assertGreater(max_count, 0)
        self.assertGreater(summary["throughput"]["terminated"], 0)
        transitions = system.body("pool.resident").recent_transitions()
        self.assertTrue(any(item["to"] == "Terminated" for item in transitions))

    def test_g4_metrics_shape_and_repeat_digest(self):
        metrics = self.result["metrics"]
        for key in ("equity", "net_return", "max_drawdown", "turnover"):
            self.assertIn(key, metrics)
            self.assertIsInstance(metrics[key], float)
        self.assertGreater(metrics["points"], 0)
        again = run_backtest(iterations=120, seed=7)
        self.assertEqual(self.result["digest"], again["digest"])
        self.assertEqual(self.result["events"], again["events"])

    def test_g5_snapshot_restore_matches_continuous(self):
        report = check_restore(iterations=60, seed=7)
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["resumed_digest"], report["straight_digest"])

    def test_snapshot_payload_shape(self):
        system = build_system()
        for _ in range(30):
            system.iterate(1.2)
        snapshot = snapshot_system(system)
        for key in ("version", "store", "timers", "queues", "now", "seq", "digest"):
            self.assertIn(key, snapshot)
        self.assertIsInstance(snapshot["store"], dict)
        restored = restore_system(snapshot)
        self.assertEqual(snapshot["digest"], restored.store.digest())

    def test_pool_writes_only_via_pool_command(self):
        compiled = compile_graph(build_business_dsl(), expand=False, eliminate_pure=False)
        writers = [body.id for body in compiled.bodies if "pool.command" in (body.produce or [])]
        self.assertEqual(["signal.threshold"], writers)

    def test_signal_threshold_submits_from_factor_value(self):
        body = SignalThresholdBody(threshold=1, extra_streams=["factor.value"])
        event = new_event(
            "Evt",
            "factor.value",
            "600000.SH",
            {"id": "600000.SH", "factor": "momentum", "value": 0.003,
             "price": 25.0, "ts": 2.0},
            {"body": "factor.momentum"},
            ts=2.0,
        )
        state, out = body.fn(copy.deepcopy(body.state), [event])
        self.assertEqual(0, state["signals"])
        self.assertEqual(0, len(out))
        self.assertEqual(1.0, body.stats()["threshold"])
        self.assertIn("factor.value", body.subscribe)

        body2 = SignalThresholdBody(threshold=1, extra_streams=["factor.value"])
        event.payload["value"] = 0.05
        _, out2 = body2.fn(copy.deepcopy(body2.state), [event])
        self.assertEqual(1, len(out2))
        command = out2[0]
        self.assertEqual("pool.command", command.kind)
        self.assertEqual("submit", command.payload["op"])
        self.assertEqual(25.0, command.payload["price"])
        self.assertEqual(5, command.payload["score"])
        self.assertIn("idempotency_key", command.meta)

    def test_demo_delta_signal_still_works(self):
        body = SignalThresholdBody(threshold=2)
        high = new_event(
            "Evt", "demo.delta", "e1",
            {"id": "e1", "score": 9, "record": {"score": 9, "price": 12.0}},
            {"body": "demo.mapper"}, ts=1.0,
        )
        _, out = body.fn(copy.deepcopy(body.state), [high])
        self.assertEqual(1, len(out))
        self.assertEqual(12.0, out[0].payload["price"])

    def test_business_stats_json_safe(self):
        system = build_system()
        for _ in range(60):
            system.iterate(1.2)
        payload = {}
        for body in system.engine.body_table.values():
            if hasattr(body, "stats"):
                payload[body.id] = body.stats()
        text = json.dumps(payload, sort_keys=True, ensure_ascii=False)
        self.assertIn("metrics.performance", payload)
        self.assertIn("equity", payload["position.book"])
        self.assertGreater(len(text), 0)

    def test_telemetry_exposes_backtest(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(60):
            system.pump()
        telemetry = system.telemetry()
        backtest = telemetry["backtest"]
        self.assertIn("metrics", backtest)
        self.assertIn("events", backtest)
        self.assertIn("equity", backtest["metrics"])
        self.assertGreater(sum(backtest["events"].values()), 0)

    def test_all_catalog_cards_active(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(40):
            system.pump()
        graph = system.graph()
        ids = {card["id"] for card in graph["cards"]}
        self.assertEqual({card["id"] for card in CARDS}, ids)
        self.assertTrue(all(card["active"] for card in graph["cards"]))
        self.assertEqual(0, graph["linter"]["errors"])
        hotspot = next(card for card in graph["cards"] if card["id"] == "clean.hotspot")
        self.assertIsNotNone(hotspot["stats"])

    def test_expanded_business_graph_runs_children(self):
        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(30):
            system.pump()
        result = system.expand_config(True)
        self.assertTrue(result["ok"])
        for _ in range(40):
            system.pump()
        scan = system.engine.body_table["market.hotspot_scan"]
        score = system.engine.body_table["market.hotspot_score"]
        self.assertGreater(int(scan.state.get("scanned", 0)), 0)
        self.assertGreater(int(score.state.get("scored", 0)), 0)
        folded = system.expand_config(False)
        self.assertTrue(folded["ok"])
        self.assertIn("clean.hotspot", system.engine.body_table)
        system.pump()


class FixedClock:
    """手写时钟：只实现 now/advance，验证引擎不依赖时间源实现。"""

    def __init__(self):
        self._now = 0.0

    def now(self) -> float:
        return self._now

    def advance(self, seconds: float) -> float:
        self._now += float(seconds)
        return self._now


def _frame_kinds(system, frames):
    result = []
    seen = 0
    for _ in range(frames):
        system.iterate(1.2)
        records = system.trace.snapshot()["events"]
        result.append([str(record["kind"]) for record in records[seen:]])
        seen = len(records)
    return result


class ClockIndependenceTests(unittest.TestCase):
    def test_g6_same_kind_sequence_across_clock_impls(self):
        system_a = build_system(clock=BacktestClock(0.0))
        system_b = build_system(clock=FixedClock())
        seq_a = _frame_kinds(system_a, 40)
        seq_b = _frame_kinds(system_b, 40)
        self.assertEqual(seq_a, seq_b)
        self.assertEqual(sorted({kind for frame in seq_a for kind in frame}),
                         sorted({kind for frame in seq_b for kind in frame}))

    def test_chain_does_not_self_excite(self):
        system = build_system()
        for _ in range(120):
            system.iterate(1.2)
        resident_deltas = 0
        for record in system.trace.snapshot()["events"]:
            if record["kind"] != "pool.delta":
                continue
            meta = (record.get("envelope") or {}).get("meta") or {}
            if meta.get("body") == "pool.resident":
                resident_deltas += 1
        self.assertLess(resident_deltas, 400)


class CliAndBudgetTests(unittest.TestCase):
    def test_restore_check_cli_returns_zero(self):
        proc = subprocess.run(
            [sys.executable, "-m", "backtest.runner", "--restore-check",
             "--iterations", "60"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            timeout=180,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("ok=True", proc.stdout)

    def test_demo_once_cli_still_works(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "run.py"), "--dsl", "demo", "--once"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            timeout=120,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)
        self.assertIn("digest=", proc.stdout)

    def test_engine_line_budget_unchanged(self):
        total = sum(
            len(path.read_text(encoding="utf-8").splitlines())
            for path in sorted((ROOT / "engine").glob("*.py"))
        )
        # 任务 6（R1 单一数据通道，2026-11-24）：engine/core.py 新增
        # metrics_stream 参数与 _publish_metrics/_flush_metrics 尾排
        # （2 hunk +66 行，spec 6.9④），基线 1156 → 1222。
        self.assertEqual(1222, total)


if __name__ == "__main__":
    unittest.main()
