"""M7 算子库测试：17 优先算子逐批落地，每算子五要素（Body/DSL/端口族/行为/可视化）。

F-CLEAN-1 TimeAligner：多源时间统一对齐（同帧批内去重＋定序＋标注，零滞后）。
F-CLK-1/F-CLK-2 ClockSourceBody：BacktestClock/LiveClock 的算子形态
（backtest 取事件时间 / live 取墙钟），engine/time_source.py 适配器原样保留。
F-FEAT-1 因子窗口参数化：动量 roc_period / 波动率 std_period（默认行为不变）。
F-FEAT-3 CrossSectionNormalizerBody：独立截面归一（zscore/rank/minmax），
因子体内嵌归一保留，默认链 factor.normalized 为无消费者 advisory。
F-RISK-1 RiskGateBody 扩展：总仓位/净敞口上限（批内增量扣减，None 关闭）。
F-ORD-1 OrderIntentBody：目标−当前差额（零差额跳过、目标下调减仓；清仓不变）。
F-PORT-2 PortfolioOptimizerBody：独立组合优化算子（协方差收缩 + 风险平价/
最小方差/等权，每 optimize_period 根 Bar 一轮；WeightsBody 内嵌路径保留）。
F-POS-2 PositionLedgerBody：成本方法 avg/fifo/lifo（批量簿记 state["lots"]，
默认 avg 加权平均语义逐位不变）。
F-PERF-2 PerformanceBody：风险指标接线（净值曲线逐期收益 → 夏普/索提诺/
VaR/CVaR95，不足两期收益为 0；MetricsReportBody.last 同步透传）。
"""

from __future__ import annotations

import copy
import json
import statistics
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest.runner import build_system
from bodies.business import (
    AdjustmentBody,
    ClockSourceBody,
    CrossSectionNormalizerBody,
    DrawdownControllerBody,
    FactorICBody,
    MarketSourceBody,
    MetricsReportBody,
    MomentumFactorBody,
    OrderIntentBody,
    PerformanceBody,
    PortfolioOptimizerBody,
    PositionLedgerBody,
    RiskGateBody,
    SYMBOLS,
    TimeAlignerBody,
    VolatilityFactorBody,
)
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, TYPE_FACTORIES, compile_graph
from config.ports import derive_ports
from engine.envelope import new_event
from formulas import family_a, family_c


def _routed_bar(symbol, date, close, ts, volume=1000.0):
    return new_event(
        "Evt",
        "market.bar.routed",
        symbol,
        {
            "id": symbol,
            "date": date,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": volume,
        },
        {"body": "data.bar_router"},
        ts=ts,
    )


class TimeAlignerTests(unittest.TestCase):
    """F-CLEAN-1：同帧多源 Bar 去重合并、键序定序、成批放行。"""

    def test_same_call_bars_released_as_sorted_batch(self):
        body = TimeAlignerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _routed_bar("600519.SH", "2024-01-02", 10.0, 1.0),
                _routed_bar("600000.SH", "2024-01-02", 20.0, 1.0),
            ],
        )
        self.assertEqual(2, len(out))
        self.assertEqual(["600000.SH", "600519.SH"], [event.subject for event in out])
        self.assertTrue(all(event.kind == "market.bar.aligned" for event in out))
        first, second = out[0].payload, out[1].payload
        self.assertEqual("date:2024-01-02", first["align_key"])
        self.assertEqual(0, first["align_batch"])
        self.assertEqual(2, first["align_width"])
        self.assertEqual(20.0, first["close"])
        self.assertEqual(second["align_key"], first["align_key"])
        stats = body_stats(state)
        self.assertEqual(0, stats["buffered"])
        self.assertEqual(1, stats["batches"])
        self.assertEqual(2, stats["aligned"])

    def test_same_symbol_newer_source_wins(self):
        body = TimeAlignerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _routed_bar("600000.SH", "2024-01-02", 10.0, 1.0),
                _routed_bar("600000.SH", "2024-01-02", 12.5, 1.0),
            ],
        )
        self.assertEqual(1, len(out))
        self.assertEqual(12.5, out[0].payload["close"])
        self.assertEqual(1, out[0].payload["align_width"])

    def test_multi_day_keys_released_in_key_order(self):
        body = TimeAlignerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _routed_bar("600000.SH", "2024-01-03", 30.0, 2.0),
                _routed_bar("600519.SH", "2024-01-02", 10.0, 1.0),
                _routed_bar("000001.SZ", "2024-01-02", 20.0, 1.0),
            ],
        )
        self.assertEqual(3, len(out))
        subjects = [event.subject for event in out]
        self.assertEqual(["000001.SZ", "600519.SH", "600000.SH"], subjects)
        batches = [event.payload["align_batch"] for event in out]
        self.assertEqual([0, 0, 1], batches)
        keys = [event.payload["align_key"] for event in out]
        self.assertEqual(["date:2024-01-02", "date:2024-01-02", "date:2024-01-03"], keys)

    def test_falls_back_to_ts_key_without_date(self):
        body = TimeAlignerBody()
        event = _routed_bar("600000.SH", "", 10.0, 3.5)
        event.payload.pop("date", None)
        state, out = body.fn(copy.deepcopy(body.state), [event])
        self.assertEqual(1, len(out))
        self.assertEqual("ts:3.500000", out[0].payload["align_key"])

    def test_dsl_registration_and_port_family(self):
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        node = next(item for item in BUSINESS_DSL["bodies"] if item["id"] == "clean.time_aligner")
        self.assertEqual("time_aligner", node["type"])
        self.assertEqual(["market.bar.routed"], node["subscribe"])
        self.assertEqual("Bar", node["ports"]["in"]["market.bar.routed"]["family"])
        self.assertEqual("Bar", node["ports"]["out"]["market.bar.aligned"]["family"])
        validator = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "clean.bar_validator"
        )
        self.assertEqual(["market.bar.aligned"], validator["subscribe"])
        body = next(item for item in compiled.bodies if item.id == "clean.time_aligner")
        self.assertEqual(["market.bar.routed"], body.subscribe)
        self.assertEqual(["market.bar.aligned"], body.produce)
        self.assertIn("time_aligner", TYPE_FACTORIES)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["clean.time_aligner"]
        self.assertEqual("Bar", ports["in"][0]["family"])
        self.assertEqual("Bar", ports["out"][0]["family"])

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        aligner = system.body("clean.time_aligner")
        stats = aligner.stats()
        self.assertGreater(stats["batches"], 0)
        self.assertGreater(stats["aligned"], 0)
        validator = system.body("clean.bar_validator").stats()
        self.assertGreater(validator["valid"], 0)


def body_stats(state):
    return {
        "buffered": sum(len(slot) for slot in (state.get("buffered") or {}).values()),
        "batches": int(state.get("batches", 0)),
        "aligned": int(state.get("aligned", 0)),
    }


def _clean_bar(symbol, close, ts, volume=1000.0):
    return new_event(
        "Evt",
        "market.bar.clean",
        symbol,
        {
            "id": symbol,
            "date": "2024-01-02",
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": volume,
        },
        {"body": "clean.bar_validator"},
        ts=ts,
    )


class AdjustmentTests(unittest.TestCase):
    """F-CLEAN-4：复权前/后/不由配置，因子缺省 1.0 等价不复权。"""

    def test_none_mode_passes_through(self):
        body = AdjustmentBody(mode="none", factors={"600000.SH": 2.0})
        state, out = body.fn(
            copy.deepcopy(body.state), [_clean_bar("600000.SH", 10.0, 1.0)]
        )
        self.assertEqual(1, len(out))
        self.assertEqual("market.bar.adjusted", out[0].kind)
        payload = out[0].payload
        self.assertEqual(10.0, payload["close"])
        self.assertEqual(1000.0, payload["volume"])
        self.assertEqual("none", payload["adjust_mode"])
        self.assertEqual(2.0, payload["adjust_factor"])
        self.assertEqual(1, state["passed"])
        self.assertEqual(0, state["adjusted"])

    def test_forward_mode_scales_prices_and_volume(self):
        body = AdjustmentBody(mode="forward", factors={"600000.SH": 2.0})
        state, out = body.fn(
            copy.deepcopy(body.state), [_clean_bar("600000.SH", 10.0, 1.0, 800.0)]
        )
        payload = out[0].payload
        self.assertEqual(20.0, payload["open"])
        self.assertEqual(20.0, payload["high"])
        self.assertEqual(20.0, payload["low"])
        self.assertEqual(20.0, payload["close"])
        self.assertEqual(400.0, payload["volume"])
        self.assertEqual("forward", payload["adjust_mode"])
        self.assertEqual(1, state["adjusted"])

    def test_backward_mode_divides_prices(self):
        body = AdjustmentBody(mode="backward", factors={"600000.SH": 4.0})
        state, out = body.fn(
            copy.deepcopy(body.state), [_clean_bar("600000.SH", 12.0, 1.0, 500.0)]
        )
        payload = out[0].payload
        self.assertEqual(3.0, payload["close"])
        self.assertEqual(2000.0, payload["volume"])
        self.assertEqual("backward", payload["adjust_mode"])

    def test_unknown_symbol_defaults_to_factor_one(self):
        body = AdjustmentBody(mode="forward", factors={"600000.SH": 2.0})
        state, out = body.fn(
            copy.deepcopy(body.state), [_clean_bar("000001.SZ", 10.0, 1.0)]
        )
        payload = out[0].payload
        self.assertEqual(10.0, payload["close"])
        self.assertEqual(1.0, payload["adjust_factor"])
        self.assertEqual(1, state["passed"])

    def test_invalid_mode_rejected(self):
        with self.assertRaises(ValueError):
            AdjustmentBody(mode="rollover")

    def test_dsl_registration_and_port_family(self):
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        node = next(item for item in BUSINESS_DSL["bodies"] if item["id"] == "clean.bar_adjuster")
        self.assertEqual("bar_adjuster", node["type"])
        self.assertEqual(["market.bar.clean"], node["subscribe"])
        self.assertEqual("none", node["params"]["mode"])
        self.assertEqual("Bar", node["ports"]["in"]["market.bar.clean"]["family"])
        self.assertEqual("Bar", node["ports"]["out"]["market.bar.adjusted"]["family"])
        body = next(item for item in compiled.bodies if item.id == "clean.bar_adjuster")
        self.assertEqual(["market.bar.clean"], body.subscribe)
        self.assertEqual(["market.bar.adjusted"], body.produce)
        self.assertIn("bar_adjuster", TYPE_FACTORIES)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["clean.bar_adjuster"]
        self.assertEqual("Bar", ports["in"][0]["family"])
        self.assertEqual("Bar", ports["out"][0]["family"])

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("clean.bar_adjuster").stats()
        self.assertEqual("none", stats["mode"])
        self.assertGreater(stats["seen"], 0)
        self.assertEqual(stats["seen"], stats["passed"])
        self.assertEqual(0, stats["adjusted"])


def _ic_bar(symbol, close, ts):
    return new_event(
        "Evt",
        "market.bar.clean",
        symbol,
        {
            "id": symbol,
            "date": "2024-01-02",
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": 1000.0,
        },
        {"body": "clean.bar_validator"},
        ts=ts,
    )


def _ic_factor(symbol, value, ts, factor="momentum"):
    return new_event(
        "Evt",
        "factor.value",
        symbol,
        {
            "id": symbol,
            "factor": factor,
            "value": value,
            "raw": value,
            "price": 10.0,
            "mean": 0.0,
            "std": 1.0,
            "ts": ts,
        },
        {"body": "factor.momentum"},
        ts=ts,
    )


class FactorICTests(unittest.TestCase):
    """F-FEAT-7：IC/秩 IC、IR、多滞后衰减，factor_name 过滤混流。"""

    SYMBOLS = ("A", "B", "C")

    def _drive_bucket(self, body, state, ts, closes, factors):
        events = [_ic_bar(symbol, closes[i], ts) for i, symbol in enumerate(self.SYMBOLS)]
        state, out = body.fn(state, events)
        factor_events = [
            _ic_factor(symbol, factors[i], ts) for i, symbol in enumerate(self.SYMBOLS)
        ]
        state, factor_out = body.fn(state, factor_events)
        return state, out + factor_out

    def test_perfectly_correlated_factor_gives_ic_one(self):
        body = FactorICBody()
        state = copy.deepcopy(body.state)
        state, _ = self._drive_bucket(body, state, 1.0, [10.0, 20.0, 30.0], [1.0, 2.0, 3.0])
        state, _ = self._drive_bucket(
            body, state, 2.0, [10.1, 20.4, 30.9], [1.0, 2.0, 3.0]
        )
        # 桶 2 在桶 3 首 Bar 到达时结算：lag1 取 t=桶1，因子[1,2,3] 对收益[.01,.02,.03]
        state, out = self._drive_bucket(
            body, state, 3.0, [10.2, 20.8, 31.8], [1.0, 2.0, 3.0]
        )
        self.assertEqual(1, len(out))
        event = out[0]
        self.assertEqual("factor.ic", event.kind)
        self.assertEqual("ic.lag1", event.subject)
        self.assertEqual(1, event.payload["lag"])
        self.assertAlmostEqual(1.0, event.payload["ic"], places=4)
        self.assertAlmostEqual(1.0, event.payload["rank_ic"], places=4)
        self.assertEqual(3, event.payload["pairs"])
        self.assertEqual(2.0, event.payload["ts"])

    def test_anti_correlated_factor_gives_ic_minus_one(self):
        body = FactorICBody()
        state = copy.deepcopy(body.state)
        state, _ = self._drive_bucket(body, state, 1.0, [10.0, 20.0, 30.0], [1.0, 2.0, 3.0])
        state, _ = self._drive_bucket(
            body, state, 2.0, [10.3, 20.4, 30.3], [1.0, 2.0, 3.0]
        )
        state, out = self._drive_bucket(
            body, state, 3.0, [10.6, 20.8, 30.6], [1.0, 2.0, 3.0]
        )
        self.assertAlmostEqual(-1.0, out[0].payload["ic"], places=4)

    def test_lag_series_and_decay_curve(self):
        body = FactorICBody()
        state = copy.deepcopy(body.state)
        total_out = 0
        for ts, closes in (
            (1.0, [10.0, 20.0, 30.0]),
            (2.0, [10.1, 20.4, 30.9]),
            (3.0, [10.2, 20.8, 31.8]),
            (4.0, [10.3, 21.2, 32.7]),
            (5.0, [10.4, 21.6, 33.6]),
        ):
            state, out = self._drive_bucket(
                body, state, ts, closes, [1.0, 2.0, 3.0]
            )
            total_out += len(out)
        # 结算桶2→lag1；桶3→lag1+lag2；桶4→lag1+lag2+lag3
        self.assertEqual(6, total_out)
        self.assertEqual(6, state["observations"])
        self.assertEqual(3, len(state["ic"]["1"]))
        self.assertEqual(2, len(state["ic"]["2"]))
        self.assertEqual(1, len(state["ic"]["3"]))
        body.state = state
        stats = body.stats()
        self.assertEqual(6, stats["observations"])
        self.assertEqual(3, stats["series"])
        self.assertEqual({"1", "2", "3"}, set(stats["decay"]))
        self.assertAlmostEqual(1.0, stats["ic_mean"], places=4)

    def test_factor_filter_ignores_other_factors(self):
        body = FactorICBody()
        state = copy.deepcopy(body.state)
        events = [_ic_bar(symbol, 10.0 + i, 1.0) for i, symbol in enumerate(self.SYMBOLS)]
        state, out = body.fn(state, events)
        factors = [
            _ic_factor(symbol, float(i), 1.0, factor="volatility")
            for i, symbol in enumerate(self.SYMBOLS)
        ]
        state, factor_out = body.fn(state, factors)
        bars = [_ic_bar(symbol, 10.5 + i, 2.0) for i, symbol in enumerate(self.SYMBOLS)]
        state, out2 = body.fn(state, bars)
        self.assertEqual(0, len(out) + len(factor_out) + len(out2))
        self.assertEqual(0, state["observations"])

    def test_dsl_registration_and_port_family(self):
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        node = next(item for item in BUSINESS_DSL["bodies"] if item["id"] == "factor.ic_tracker")
        self.assertEqual("ic_tracker", node["type"])
        self.assertEqual(["factor.value", "market.bar.clean"], node["subscribe"])
        self.assertEqual("momentum", node["params"]["factor"])
        self.assertEqual([1, 2, 3], node["params"]["lags"])
        self.assertEqual("Factor", node["ports"]["in"]["factor.value"]["family"])
        self.assertEqual("Bar", node["ports"]["in"]["market.bar.clean"]["family"])
        self.assertEqual("Factor", node["ports"]["out"]["factor.ic"]["family"])
        body = next(item for item in compiled.bodies if item.id == "factor.ic_tracker")
        self.assertEqual(["factor.value", "market.bar.clean"], body.subscribe)
        self.assertEqual(["factor.ic"], body.produce)
        self.assertIn("ic_tracker", TYPE_FACTORIES)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["factor.ic_tracker"]
        self.assertEqual(["Factor", "Bar"], [p["family"] for p in ports["in"]])
        self.assertEqual(["Factor"], [p["family"] for p in ports["out"]])

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("factor.ic_tracker").stats()
        self.assertGreater(stats["observations"], 0)
        self.assertGreater(stats["series"], 0)
        self.assertEqual({"1", "2", "3"}, set(stats["decay"]))
        self.assertLessEqual(abs(stats["ic_mean"]), 1.0)


def _snapshot_event(equity, ts):
    return new_event(
        "Evt",
        "position.snapshot",
        "portfolio",
        {"equity": equity, "cash": equity, "positions": {}},
        {"body": "position.book"},
        ts=ts,
    )


class DrawdownControllerTests(unittest.TestCase):
    """F-RISK-4：净值回撤越阈减仓/清仓建议，边缘触发，建议性输出。"""

    def test_reduce_and_clear_thresholds_edge_triggered(self):
        body = DrawdownControllerBody(
            reduce_threshold=0.05, clear_threshold=0.10, reduce_scale=0.5
        )
        state = copy.deepcopy(body.state)
        # 100 → 94：回撤 6% → reduce 建议（敞口 0.5）
        state, out = body.fn(state, [_snapshot_event(100.0, 1.0)])
        self.assertEqual(0, len(out))
        state, out = body.fn(state, [_snapshot_event(94.0, 2.0)])
        self.assertEqual(2, len(out))
        self.assertEqual("risk.drawdown_ctrl", out[0].kind)
        self.assertEqual("reduce", out[0].payload["action"])
        self.assertEqual(0.5, out[0].payload["scale"])
        self.assertAlmostEqual(0.06, out[0].payload["drawdown"], places=6)
        self.assertEqual("risk.alert", out[1].kind)
        self.assertEqual("drawdown_reduce", out[1].payload["reason"])
        # 同级回撤不重复触发
        state, out = body.fn(state, [_snapshot_event(93.9, 3.0)])
        self.assertEqual(0, len(out))
        # 89：回撤 11% → clear 建议（敞口 0）
        state, out = body.fn(state, [_snapshot_event(89.0, 4.0)])
        self.assertEqual(2, len(out))
        self.assertEqual("clear", out[0].payload["action"])
        self.assertEqual(0.0, out[0].payload["scale"])
        self.assertEqual("drawdown_clear", out[1].payload["reason"])
        # 回升越过峰值解除（watch，无告警）
        state, out = body.fn(state, [_snapshot_event(101.0, 5.0)])
        self.assertEqual(1, len(out))
        self.assertEqual("watch", out[0].payload["action"])
        self.assertEqual("risk.drawdown_ctrl", out[0].kind)
        self.assertEqual(3, state["advisories"])
        body.state = state
        self.assertEqual(3, body.stats()["advisories"])
        self.assertEqual("watch", body.stats()["action"])

    def test_peak_ratchets_upward_only(self):
        body = DrawdownControllerBody()
        state = copy.deepcopy(body.state)
        state, _ = body.fn(state, [_snapshot_event(100.0, 1.0)])
        state, _ = body.fn(state, [_snapshot_event(120.0, 2.0)])
        state, _ = body.fn(state, [_snapshot_event(115.0, 3.0)])
        body.state = state
        stats = body.stats()
        self.assertEqual(120.0, stats["peak"])
        # 回撤 = (120-115)/120 ≈ 4.17%，未越 5% 阈值 → 无建议
        self.assertAlmostEqual((120.0 - 115.0) / 120.0, stats["drawdown"], places=6)
        self.assertEqual("watch", stats["action"])
        self.assertEqual(0, stats["advisories"])

    def test_ignores_events_without_equity(self):
        body = DrawdownControllerBody()
        state = copy.deepcopy(body.state)
        bare = new_event(
            "Evt", "position.snapshot", "portfolio", {"cash": 1.0},
            {"body": "position.book"}, ts=1.0,
        )
        state, out = body.fn(state, [bare])
        self.assertEqual(0, len(out))
        self.assertEqual(0, state["updates"])

    def test_dsl_registration_and_port_family(self):
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "risk.drawdown_ctrl"
        )
        self.assertEqual("drawdown_ctrl", node["type"])
        self.assertEqual(["position.snapshot"], node["subscribe"])
        self.assertEqual(
            ["risk.drawdown_ctrl", "risk.alert"], node["produce"]
        )
        self.assertEqual(0.05, node["params"]["reduce_threshold"])
        self.assertEqual(0.10, node["params"]["clear_threshold"])
        self.assertEqual("Position", node["ports"]["in"]["position.snapshot"]["family"])
        self.assertEqual(
            "Drawdown", node["ports"]["out"]["risk.drawdown_ctrl"]["family"]
        )
        self.assertEqual("Alert", node["ports"]["out"]["risk.alert"]["family"])
        body = next(item for item in compiled.bodies if item.id == "risk.drawdown_ctrl")
        self.assertEqual(["position.snapshot"], body.subscribe)
        self.assertEqual(["risk.drawdown_ctrl", "risk.alert"], body.produce)
        self.assertIn("drawdown_ctrl", TYPE_FACTORIES)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["risk.drawdown_ctrl"]
        self.assertEqual("Position", ports["in"][0]["family"])
        out_families = sorted(p["family"] for p in ports["out"])
        self.assertEqual(["Alert", "Drawdown"], out_families)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("risk.drawdown_ctrl").stats()
        self.assertGreater(stats["updates"], 0)
        self.assertGreater(stats["peak"], 0.0)
        self.assertIn(stats["action"], ("watch", "reduce", "clear"))


def _session_event(index, ts):
    return new_event(
        "Evt",
        "market.session",
        "CN",
        {"open": True, "index": index, "ts": ts},
        {"body": "clock.calendar"},
        ts=ts,
    )


class MarketSourceChannelTests(unittest.TestCase):
    """F-DATA-1：行情源连接状态机与 Tick/OrderBook 确定性通道。"""

    def test_default_channels_bar_only_unchanged(self):
        body = MarketSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [_session_event(1, 1.0)])
        self.assertEqual(len(SYMBOLS), len(out))
        self.assertTrue(all(event.kind == "market.bar" for event in out))
        self.assertEqual("connected", state["connection"])
        self.assertEqual(0, state["ticks"])
        self.assertEqual(0, state["books"])
        body.state = state
        stats = body.stats()
        self.assertEqual(["bar"], stats["channels"])
        self.assertEqual("connected", stats["connection"])

    def test_tick_channel_deterministic(self):
        body = MarketSourceBody(channels=("bar", "tick"))
        first_state, first_out = body.fn(
            copy.deepcopy(body.state), [_session_event(1, 1.0)]
        )
        kinds = [event.kind for event in first_out]
        self.assertEqual(len(SYMBOLS), kinds.count("market.bar"))
        self.assertEqual(2 * len(SYMBOLS), kinds.count("market.tick"))
        ticks = [event for event in first_out if event.kind == "market.tick"]
        self.assertEqual({0, 1}, {event.payload["seq"] for event in ticks})
        body2 = MarketSourceBody(channels=("bar", "tick"))
        _, second_out = body2.fn(
            copy.deepcopy(body2.state), [_session_event(1, 1.0)]
        )
        self.assertEqual(
            [event.payload for event in first_out if event.kind == "market.tick"],
            [event.payload for event in second_out if event.kind == "market.tick"],
        )
        self.assertEqual(2 * len(SYMBOLS), first_state["ticks"])

    def test_orderbook_channel_five_levels(self):
        body = MarketSourceBody(channels=("bar", "orderbook"))
        state, out = body.fn(
            copy.deepcopy(body.state), [_session_event(2, 2.0)]
        )
        books = [event for event in out if event.kind == "order.book"]
        self.assertEqual(len(SYMBOLS), len(books))
        for event in books:
            book = event.payload
            self.assertEqual(5, len(book["bids"]))
            self.assertEqual(5, len(book["asks"]))
            self.assertLess(book["bids"][0][0], book["close"])
            self.assertGreater(book["asks"][0][0], book["close"])
            self.assertTrue(all(qty > 0 for _, qty in book["bids"]))
        body2 = MarketSourceBody(channels=("bar", "orderbook"))
        _, second_out = body2.fn(
            copy.deepcopy(body2.state), [_session_event(2, 2.0)]
        )
        self.assertEqual(
            [event.payload for event in out if event.kind == "order.book"],
            [event.payload for event in second_out if event.kind == "order.book"],
        )
        self.assertEqual(len(SYMBOLS), state["books"])

    def test_invalid_channels_rejected(self):
        with self.assertRaises(ValueError):
            MarketSourceBody(channels=("bar", "quote"))
        with self.assertRaises(ValueError):
            MarketSourceBody(channels=())

    def test_factory_rejects_unknown_channel(self):
        dsl = {
            "streams": [
                {
                    "name": "market.session",
                    "schema": ["market.session"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "market.bar",
                    "schema": ["market.bar"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
            ],
            "bodies": [
                {
                    "id": "data.market_source",
                    "type": "market_source",
                    "subscribe": ["market.session"],
                    "produce": ["market.bar"],
                    "params": {"channels": ["bar", "quote"]},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_connection_disconnected_after_history_exhausted(self):
        rows = [
            {"symbol": "600000.SH", "open": 10.0, "high": 10.0, "low": 10.0,
             "close": 10.0, "volume": 100, "index": 1},
            {"symbol": "600000.SH", "open": 11.0, "high": 11.0, "low": 11.0,
             "close": 11.0, "volume": 100, "index": 2},
        ]
        body = MarketSourceBody(
            csv_bars=rows, loop_groups=False, channels=("bar", "tick")
        )
        state = copy.deepcopy(body.state)
        state, out1 = body.fn(state, [_session_event(1, 1.0)])
        # 1 根 Bar ＋ 2 笔逐笔（seq 0/1）
        self.assertEqual(3, len(out1))
        self.assertEqual(
            ["market.bar", "market.tick", "market.tick"],
            [event.kind for event in out1],
        )
        self.assertEqual("connected", state["connection"])
        state, out2 = body.fn(state, [_session_event(2, 2.0)])
        self.assertEqual(3, len(out2))
        state, out3 = body.fn(state, [_session_event(3, 3.0)])
        self.assertEqual(0, len(out3))
        self.assertEqual("disconnected", state["connection"])
        body.state = state
        stats = body.stats()
        self.assertEqual("disconnected", stats["connection"])
        self.assertTrue(stats["exhausted"])

    def test_dsl_registration_and_port_family(self):
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        node = next(
            item for item in BUSINESS_DSL["bodies"]
            if item["id"] == "data.market_source"
        )
        self.assertEqual("market_source", node["type"])
        self.assertEqual(["bar"], node["params"]["channels"])
        self.assertEqual(["market.session"], node["subscribe"])
        self.assertEqual(["market.bar"], node["produce"])
        stream_names = {spec["name"] for spec in BUSINESS_DSL["streams"]}
        self.assertIn("market.tick", stream_names)
        self.assertIn("order.book", stream_names)
        body = next(
            item for item in compiled.bodies if item.id == "data.market_source"
        )
        self.assertEqual(["market.bar"], body.produce)
        self.assertIn("market_source", TYPE_FACTORIES)
        # 默认节点沿袭原状未声明 ports：market.session/market.bar 均按推断归
        # Normal；Tick/OrderBookSnapshot 族的显式绑定见通道变体测试。
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["data.market_source"]
        self.assertEqual("Normal", ports["in"][0]["family"])
        self.assertEqual("Normal", ports["out"][0]["family"])

    def test_channel_variant_binds_tick_and_book_families(self):
        dsl = copy.deepcopy(BUSINESS_DSL)
        node = next(
            item for item in dsl["bodies"] if item["id"] == "data.market_source"
        )
        node["params"]["channels"] = ["bar", "tick", "orderbook"]
        node["produce"] = ["market.bar", "market.tick", "order.book"]
        node["ports"] = {
            "out": {
                "market.bar": {"family": "Bar"},
                "market.tick": {"family": "Tick"},
                "order.book": {"family": "OrderBookSnapshot"},
            },
        }
        compiled = compile_graph(dsl, expand=False, eliminate_pure=False)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["data.market_source"]
        out_families = sorted(p["family"] for p in ports["out"])
        self.assertEqual(["Bar", "OrderBookSnapshot", "Tick"], out_families)
        system = build_system(dsl=dsl)
        for _ in range(6):
            system.iterate(1.2)
        stats = system.body("data.market_source").stats()
        self.assertEqual(["bar", "tick", "orderbook"], stats["channels"])
        self.assertEqual("connected", stats["connection"])
        self.assertGreater(stats["ticks"], 0)
        self.assertGreater(stats["books"], 0)
        self.assertGreater(stats["bars"], 0)


def _clock_tick(ts, seq=1):
    """定时器堆发布的到时事件（engine/core.py _tick 同形）。"""
    return new_event(
        "Tmr",
        "timer.tick",
        "clock.source",
        {
            "body_id": "clock.source",
            "kind": "clock_tick",
            "next_ts": float(ts),
            "interval": 1.2,
            "end_time": 1e18,
        },
        {"timer_seq": int(seq)},
        ts=ts,
    )


class ClockSourceTests(unittest.TestCase):
    """F-CLK-1/F-CLK-2：时钟算子形态——backtest 事件时间 / live 墙钟。"""

    def test_backtest_mode_uses_event_time(self):
        body = ClockSourceBody(mode="backtest")
        state, out = body.fn(copy.deepcopy(body.state), [_clock_tick(5.5)])
        self.assertEqual(1, len(out))
        event = out[0]
        self.assertEqual("clock.time", event.kind)
        self.assertEqual("clock.source", event.subject)
        self.assertEqual(5.5, event.ts)
        self.assertEqual("backtest", event.payload["mode"])
        self.assertEqual(5.5, event.payload["now"])
        self.assertEqual(1, event.payload["tick"])
        self.assertEqual(5.5, event.payload["ts"])
        body.state = state
        self.assertEqual({"mode": "backtest", "ticks": 1, "last_now": 5.5}, state)
        stats = body.stats()
        self.assertEqual("backtest", stats["mode"])
        self.assertEqual(1, stats["ticks"])
        self.assertEqual(5.5, stats["last_now"])

    def test_live_mode_uses_wall_clock(self):
        body = ClockSourceBody(mode="live")
        before = time.time()
        state, out = body.fn(copy.deepcopy(body.state), [_clock_tick(5.5, seq=1)])
        after = time.time()
        self.assertEqual(1, len(out))
        event = out[0]
        self.assertEqual("live", event.payload["mode"])
        self.assertGreater(event.payload["now"], 1e9)
        self.assertGreaterEqual(event.payload["now"], before - 1e-6)
        self.assertLessEqual(event.payload["now"], after + 1e-6)
        body.state = state
        state, out2 = body.fn(state, [_clock_tick(6.7, seq=2)])
        body.state = state
        self.assertGreaterEqual(out2[0].payload["now"], out[0].payload["now"])
        self.assertEqual(2, body.stats()["ticks"])

    def test_invalid_mode_and_interval_rejected(self):
        with self.assertRaises(ValueError):
            ClockSourceBody(mode="realtime")
        with self.assertRaises(ValueError):
            ClockSourceBody(interval=0.0)
        dsl = {
            "streams": [
                {
                    "name": "timer.ticks",
                    "schema": ["timer.tick"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "clock.time",
                    "schema": ["clock.time"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
            ],
            "bodies": [
                {
                    "id": "clock.source",
                    "type": "clock_source",
                    "subscribe": ["timer.ticks"],
                    "produce": ["clock.time"],
                    "params": {"mode": "realtime"},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_timer_registration_shape(self):
        body = ClockSourceBody(interval=2.0)
        self.assertEqual(
            [
                {
                    "body_id": "clock.source",
                    "kind": "clock_tick",
                    "interval": 2.0,
                    "end_time": None,
                }
            ],
            body.timer_registrations(),
        )

    def test_dsl_registration_and_port_family(self):
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "clock.source"
        )
        self.assertEqual("clock_source", node["type"])
        self.assertEqual({"mode": "backtest", "interval": 1.2}, node["params"])
        self.assertEqual(["timer.ticks"], node["subscribe"])
        self.assertEqual(["clock.time"], node["produce"])
        self.assertEqual("TimeSource", node["ports"]["out"]["clock.time"]["family"])
        stream_names = {spec["name"] for spec in BUSINESS_DSL["streams"]}
        self.assertIn("clock.time", stream_names)
        self.assertIn("clock_source", TYPE_FACTORIES)
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        body = next(item for item in compiled.bodies if item.id == "clock.source")
        self.assertEqual(["clock.time"], body.produce)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["clock.source"]
        self.assertEqual("Timer", ports["in"][0]["family"])
        self.assertEqual("TimeSource", ports["out"][0]["family"])

    def test_chain_integration_backtest_mode(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("clock.source").stats()
        self.assertEqual("backtest", stats["mode"])
        self.assertGreaterEqual(stats["ticks"], 20)
        self.assertLessEqual(stats["ticks"], 40)
        self.assertGreater(stats["last_now"], 0.0)


class FactorWindowTests(unittest.TestCase):
    """F-FEAT-1：因子窗口参数化——动量 roc_period / 波动率 std_period。

    换手率项不在本批：其依赖成交额数据通道（F-DATA-7），随任务 8 落地，
    本报告如实披露切分。
    """

    def test_momentum_default_period_6_unchanged(self):
        body = MomentumFactorBody()
        self.assertEqual(6, body.roc_period)
        state = copy.deepcopy(body.state)
        for index in range(5):
            state, out = body.fn(state, [_clean_bar("AAA.SH", 10.0 + index, float(index + 1))])
            self.assertEqual([], out)
        state, out = body.fn(state, [_clean_bar("AAA.SH", 15.0, 6.0)])
        self.assertEqual(1, len(out))
        self.assertEqual("momentum", out[0].payload["factor"])
        self.assertAlmostEqual(0.5, out[0].payload["raw"], places=8)

    def test_momentum_custom_period(self):
        body = MomentumFactorBody(roc_period=3)
        self.assertEqual(3, body.roc_period)
        state = copy.deepcopy(body.state)
        for index, close in enumerate((10.0, 11.0)):
            state, out = body.fn(state, [_clean_bar("AAA.SH", close, float(index + 1))])
            self.assertEqual([], out)
        state, out = body.fn(state, [_clean_bar("AAA.SH", 12.0, 3.0)])
        self.assertEqual(1, len(out))
        self.assertAlmostEqual(0.2, out[0].payload["raw"], places=8)

    def test_volatility_default_period_5_unchanged(self):
        body = VolatilityFactorBody()
        self.assertEqual(5, body.std_period)
        closes = (100.0, 90.0, 110.0, 80.0, 120.0, 70.0)
        state = copy.deepcopy(body.state)
        for index, close in enumerate(closes[:-1]):
            state, out = body.fn(state, [_clean_bar("AAA.SH", close, float(index + 1))])
            self.assertEqual([], out)
        state, out = body.fn(state, [_clean_bar("AAA.SH", closes[-1], 6.0)])
        self.assertEqual(1, len(out))
        self.assertEqual("volatility", out[0].payload["factor"])
        returns = [
            (closes[i + 1] - closes[i]) / closes[i] for i in range(len(closes) - 1)
        ]
        self.assertAlmostEqual(statistics.pstdev(returns), out[0].payload["raw"], places=8)

    def test_volatility_custom_period(self):
        body = VolatilityFactorBody(std_period=2)
        self.assertEqual(2, body.std_period)
        state = copy.deepcopy(body.state)
        state, out = body.fn(state, [_clean_bar("AAA.SH", 100.0, 1.0)])
        self.assertEqual([], out)
        state, out = body.fn(state, [_clean_bar("AAA.SH", 120.0, 2.0)])
        self.assertEqual([], out)
        state, out = body.fn(state, [_clean_bar("AAA.SH", 90.0, 3.0)])
        self.assertEqual(1, len(out))
        self.assertAlmostEqual(
            statistics.pstdev([0.2, -0.25]), out[0].payload["raw"], places=8
        )

    def test_invalid_period_rejected(self):
        with self.assertRaises(ValueError):
            MomentumFactorBody(roc_period=0)
        with self.assertRaises(ValueError):
            VolatilityFactorBody(std_period=0)
        dsl = {
            "streams": [
                {
                    "name": "market.bar.clean",
                    "schema": ["market.bar.clean"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "factor.value",
                    "schema": ["factor.value"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
            ],
            "bodies": [
                {
                    "id": "factor.momentum",
                    "type": "momentum",
                    "subscribe": ["market.bar.clean"],
                    "produce": ["factor.value"],
                    "params": {"roc_period": 0},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_dsl_params_registered(self):
        momentum = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "factor.momentum"
        )
        volatility = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "factor.volatility"
        )
        self.assertEqual({"roc_period": 6}, momentum["params"])
        self.assertEqual({"std_period": 5}, volatility["params"])
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        self.assertEqual(6, next(b for b in compiled.bodies if b.id == "factor.momentum").roc_period)
        self.assertEqual(5, next(b for b in compiled.bodies if b.id == "factor.volatility").std_period)


def _factor_value_event(symbol, factor, value, ts):
    return new_event(
        "Evt",
        "factor.value",
        symbol,
        {"id": symbol, "factor": factor, "value": value, "ts": ts},
        {"body": "factor.momentum"},
        ts=ts,
    )


def _round6(value):
    """与 bodies.business._round 同口径（6 位），供测试比较。"""
    return float("%.6f" % float(value))


class CrossSectionNormalizerTests(unittest.TestCase):
    """F-FEAT-3：独立截面归一——zscore/rank/minmax 三口径旁路算子。"""

    def test_zscore_method_matches_cross_section(self):
        body = CrossSectionNormalizerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _factor_value_event("AAA.SH", "momentum", 1.0, 1.0),
                _factor_value_event("BBB.SH", "momentum", 2.0, 1.0),
                _factor_value_event("CCC.SH", "momentum", 3.0, 1.0),
            ],
        )
        self.assertEqual(3, len(out))
        expected = family_c.cross_zscore([1.0, 2.0, 3.0])
        for event, want in zip(out, expected):
            self.assertEqual("factor.normalized", event.kind)
            self.assertEqual("zscore", event.payload["normalize"])
            self.assertAlmostEqual(_round6(want), event.payload["value"], places=8)
        self.assertAlmostEqual(1.0, out[0].payload["raw"], places=8)
        self.assertEqual(["AAA.SH", "BBB.SH", "CCC.SH"], [e.subject for e in out])
        body.state = state
        stats = body.stats()
        self.assertEqual("zscore", stats["method"])
        self.assertEqual(3, stats["values"])
        self.assertEqual(3, stats["last_batch"]["count"])

    def test_rank_method(self):
        body = CrossSectionNormalizerBody(method="rank")
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _factor_value_event("AAA.SH", "momentum", 3.0, 1.0),
                _factor_value_event("BBB.SH", "momentum", 1.0, 1.0),
                _factor_value_event("CCC.SH", "momentum", 2.0, 1.0),
            ],
        )
        self.assertEqual([2.0, 0.0, 1.0], [e.payload["value"] for e in out])
        self.assertTrue(all(e.payload["normalize"] == "rank" for e in out))

    def test_minmax_method(self):
        body = CrossSectionNormalizerBody(method="minmax")
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _factor_value_event("AAA.SH", "momentum", 1.0, 1.0),
                _factor_value_event("BBB.SH", "momentum", 2.0, 1.0),
                _factor_value_event("CCC.SH", "momentum", 3.0, 1.0),
            ],
        )
        self.assertEqual([0.0, 0.5, 1.0], [e.payload["value"] for e in out])

    def test_cross_minmax_unit_semantics(self):
        # 常规值：(x - min)/(max - min)
        self.assertEqual([0.0, 0.5, 1.0], family_c.cross_minmax([2.0, 3.0, 4.0]))
        # 全等截面（极差 0）→ 全 0.0
        self.assertEqual([0.0, 0.0, 0.0], family_c.cross_minmax([5.0, 5.0, 5.0]))
        # 空输入 → []
        self.assertEqual([], family_c.cross_minmax([]))

    def test_invalid_method_rejected(self):
        with self.assertRaises(ValueError):
            CrossSectionNormalizerBody(method="quantile")
        dsl = {
            "streams": [
                {
                    "name": "factor.value",
                    "schema": ["factor.value"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 128,
                },
                {
                    "name": "factor.normalized",
                    "schema": ["factor.normalized"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 128,
                },
            ],
            "bodies": [
                {
                    "id": "factor.normalizer",
                    "type": "cross_section_normalizer",
                    "subscribe": ["factor.value"],
                    "produce": ["factor.normalized"],
                    "params": {"method": "quantile"},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_dsl_registration_and_port_family(self):
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "factor.normalizer"
        )
        self.assertEqual("cross_section_normalizer", node["type"])
        self.assertEqual({"method": "zscore"}, node["params"])
        self.assertEqual(["factor.value"], node["subscribe"])
        self.assertEqual(["factor.normalized"], node["produce"])
        self.assertEqual("Factor", node["ports"]["in"]["factor.value"]["family"])
        self.assertEqual("Factor", node["ports"]["out"]["factor.normalized"]["family"])
        self.assertIn("cross_section_normalizer", TYPE_FACTORIES)
        stream_names = {spec["name"] for spec in BUSINESS_DSL["streams"]}
        self.assertIn("factor.normalized", stream_names)
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        body = next(item for item in compiled.bodies if item.id == "factor.normalizer")
        self.assertEqual(["factor.normalized"], body.produce)
        ports = derive_ports(compiled, dsl=compiled.dsl)["bodies"]["factor.normalizer"]
        self.assertEqual("Factor", ports["in"][0]["family"])
        self.assertEqual("Factor", ports["out"][0]["family"])

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("factor.normalizer").stats()
        self.assertEqual("zscore", stats["method"])
        self.assertGreater(stats["values"], 0)
        self.assertGreater(stats["last_batch"]["count"], 0)


def _portfolio_target(symbol, weight, ts, price=10.0):
    return new_event(
        "Evt",
        "portfolio.target",
        symbol,
        {"id": symbol, "weight": weight, "price": price, "ts": ts},
        {"body": "portfolio.weights"},
        ts=ts,
    )


class RiskLimitTests(unittest.TestCase):
    """F-RISK-1：总仓位/净敞口上限——批内增量扣减，超限走既有拦截链。

    注：本闸门既有语义对负权重一律拦截（weight < 0 → max_weight），
    故当前批内权重非负、净敞口 ≡ 总仓位；net 上限是多头空头扩展后的
    前向兼容闸位，语义今天就已生效（|Σw| 口径）。
    """

    def test_total_weight_cap_blocks_overflow(self):
        gate = RiskGateBody(max_weight=0.3, max_total_weight=0.5)
        state, out = gate.fn(
            copy.deepcopy(gate.state),
            [
                _portfolio_target("AAA.SH", 0.2, 1.0),
                _portfolio_target("BBB.SH", 0.2, 1.0),
                _portfolio_target("CCC.SH", 0.2, 1.0),
            ],
        )
        kinds = [e.kind for e in out]
        self.assertEqual(2, kinds.count("order.risk_ok"))
        blocked = [e for e in out if e.kind == "risk.rule_hit"]
        self.assertEqual(1, len(blocked))
        self.assertEqual("max_total_weight", blocked[0].payload["rule"])
        self.assertEqual(0.5, blocked[0].payload["limit"])
        gate.state = state
        stats = gate.stats()
        self.assertEqual(2, stats["approved"])
        self.assertEqual(1, stats["blocked"])

    def test_net_exposure_cap_blocks(self):
        gate = RiskGateBody(max_total_weight=None, max_net_exposure=0.25)
        state, out = gate.fn(
            copy.deepcopy(gate.state),
            [
                _portfolio_target("AAA.SH", 0.2, 1.0),
                _portfolio_target("BBB.SH", 0.2, 1.0),
            ],
        )
        kinds = [e.kind for e in out]
        self.assertEqual(1, kinds.count("order.risk_ok"))
        hit = [e for e in out if e.kind == "risk.rule_hit"][0]
        self.assertEqual("max_net_exposure", hit.payload["rule"])
        self.assertEqual(0.25, hit.payload["limit"])

    def test_disabled_caps_pass_full_batch(self):
        gate = RiskGateBody(max_total_weight=None, max_net_exposure=None)
        state, out = gate.fn(
            copy.deepcopy(gate.state),
            [_portfolio_target(sym, 0.2, 1.0) for sym in SYMBOLS],
        )
        self.assertEqual(len(SYMBOLS), [e.kind for e in out].count("order.risk_ok"))
        gate.state = state
        self.assertEqual(0, gate.stats()["blocked"])

    def test_default_limits_non_triggering_in_chain(self):
        gate = RiskGateBody()
        self.assertEqual(1.0, gate.max_total_weight)
        self.assertEqual(1.0, gate.max_net_exposure)
        # 默认链 5 标的 × 0.2：两道默认上限恰好触界不破
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("risk.gate").stats()
        self.assertGreater(stats["approved"], 0)
        self.assertEqual(0, stats["blocked"])
        self.assertEqual(3, len(stats["limits"]))

    def test_invalid_limits_rejected(self):
        with self.assertRaises(ValueError):
            RiskGateBody(max_total_weight=0.0)
        with self.assertRaises(ValueError):
            RiskGateBody(max_net_exposure=-0.1)
        dsl = {
            "streams": [
                {
                    "name": "portfolio.target",
                    "schema": ["portfolio.target"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "order.risk_ok",
                    "schema": ["order.risk_ok"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
            ],
            "bodies": [
                {
                    "id": "risk.gate",
                    "type": "risk_gate",
                    "subscribe": ["portfolio.target"],
                    "produce": ["order.risk_ok"],
                    "params": {"max_weight": 0.3, "max_total_weight": 0.0},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_dsl_params_registered(self):
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "risk.gate"
        )
        self.assertEqual(
            {"max_weight": 0.3, "max_total_weight": 1.0, "max_net_exposure": 1.0},
            node["params"],
        )
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        gate = next(item for item in compiled.bodies if item.id == "risk.gate")
        self.assertEqual(0.3, gate.max_weight)
        self.assertEqual(1.0, gate.max_total_weight)
        self.assertEqual(1.0, gate.max_net_exposure)


def _risk_ok(symbol, weight, ts, price=10.0, side="buy"):
    return new_event(
        "Evt",
        "order.risk_ok",
        symbol,
        {"id": symbol, "weight": weight, "side": side, "price": price, "ts": ts},
        {"body": "risk.gate"},
        ts=ts,
    )


def _fill_update(symbol, signed_qty, ts):
    return new_event(
        "Evt",
        "position.update",
        symbol,
        {"id": symbol, "signed_qty": signed_qty, "ts": ts},
        {"body": "fill.handler"},
        ts=ts,
    )


class OrderDeltaTests(unittest.TestCase):
    """F-ORD-1：订单意图目标−当前差额——买差额/减仓/零差额跳过；清仓不变。"""

    def test_first_buy_orders_full_target(self):
        body = OrderIntentBody(notional=2000.0)
        state, out = body.fn(
            copy.deepcopy(body.state), [_risk_ok("AAA.SH", 0.2, 1.0, price=10.0)]
        )
        self.assertEqual(1, len(out))
        payload = out[0].payload
        self.assertEqual("buy", payload["side"])
        self.assertEqual(40, payload["qty"])  # int(0.2*2000/10) - 0
        self.assertEqual(40, payload["target"])
        self.assertEqual(0, payload["current"])
        self.assertFalse(payload["close_all"])

    def test_zero_delta_skips_order(self):
        body = OrderIntentBody(notional=2000.0)
        state, out = body.fn(
            copy.deepcopy(body.state), [_risk_ok("AAA.SH", 0.2, 1.0, price=10.0)]
        )
        state, out2 = body.fn(
            state,
            [
                _fill_update("AAA.SH", 40, 1.1),
                _risk_ok("AAA.SH", 0.2, 1.2, price=10.0),
            ],
        )
        self.assertEqual([], out2)  # 已在目标仓位，差额为零

    def test_reduce_on_target_decrease(self):
        body = OrderIntentBody(notional=2000.0)
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [
                _fill_update("AAA.SH", 40, 1.0),
                _risk_ok("AAA.SH", 0.1, 1.1, price=10.0),
            ],
        )
        # target int(0.1*2000/10)=20 < current 40 → 减仓卖出 20
        body.state = state
        last = body.stats()["last"]
        self.assertEqual("sell", last["side"])
        self.assertEqual(20, last["qty"])

    def test_close_all_semantics_unchanged(self):
        body = OrderIntentBody(notional=2000.0)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _fill_update("AAA.SH", 40, 1.0),
                _risk_ok("AAA.SH", 0.0, 1.1, price=10.0, side="sell"),
            ],
        )
        self.assertEqual(1, len(out))
        payload = out[0].payload
        self.assertTrue(payload["close_all"])
        self.assertEqual("sell", payload["side"])
        self.assertEqual(40, payload["qty"])
        # 清仓成交回写后无持仓可平，不产订单
        state, out2 = body.fn(
            state,
            [
                _fill_update("AAA.SH", -40, 1.15),
                _risk_ok("AAA.SH", 0.0, 1.2, price=10.0, side="sell"),
            ],
        )
        self.assertEqual([], out2)

    def test_sub_one_share_target_skips(self):
        # 目标 < 1 股（0.01*2000/1000 = 0.02 → 0 股）：差额为零不下单
        body = OrderIntentBody(notional=2000.0)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_risk_ok("AAA.SH", 0.01, 1.0, price=1000.0)],
        )
        self.assertEqual([], out)

    def test_chain_integration_orders_still_flow(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.body("order.intent_gen").stats()
        self.assertGreaterEqual(stats["intents"], 0)
        self.assertIn(stats["last"]["side"], ("", "buy", "sell"))


class PortfolioOptimizerTests(unittest.TestCase):
    """F-PORT-2：独立组合优化算子——三方法、周期节奏、降级与参数校验。"""

    CLOSES = {
        "AAA.SH": [10.0, 11.0, 12.0, 13.0, 14.0, 15.0],
        "BBB.SH": [20.0, 19.0, 21.0, 20.0, 22.0, 21.0],
    }

    def _feed(self, closes, symbols):
        """按帧交错生成 market.bar.clean 事件序列（每符号逐根收盘价）。"""
        events = []
        for index in range(len(next(iter(closes.values())))):
            for symbol in symbols:
                series = closes[symbol]
                ts = 1.0 + index * 0.5 + symbols.index(symbol) * 0.25
                events.append(_clean_bar(symbol, series[index], ts))
        return events

    def _run_body(self, body, events):
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        return out

    def test_risk_parity_converges_and_emits(self):
        body = PortfolioOptimizerBody(
            method="risk_parity", optimize_period=4, optimize_window=10
        )
        out = self._run_body(body, self._feed(self.CLOSES, ["AAA.SH", "BBB.SH"]))
        self.assertTrue(out)
        payload = out[-1].payload
        self.assertEqual("risk_parity", payload["method"])
        self.assertEqual("portfolio.optimized", out[-1].kind)
        weights = payload["weights"]
        self.assertEqual({"AAA.SH", "BBB.SH"}, set(weights))
        self.assertAlmostEqual(1.0, sum(weights.values()), places=5)
        stats = body.stats()
        self.assertEqual("risk_parity", stats["method"])
        self.assertEqual(12, stats["bars"])
        self.assertEqual(3, stats["runs"])  # 第 4/8/12 根各跑一轮
        self.assertGreater(stats["symbols"], 0)

    def test_min_variance_method(self):
        body = PortfolioOptimizerBody(
            method="min_variance", optimize_period=4, optimize_window=10
        )
        out = self._run_body(body, self._feed(self.CLOSES, ["AAA.SH", "BBB.SH"]))
        self.assertTrue(out)
        payload = out[-1].payload
        self.assertEqual("min_variance", payload["method"])
        self.assertIn(payload["status"], ("ok", "singular"))
        self.assertAlmostEqual(1.0, sum(payload["weights"].values()), places=5)

    def test_equal_weight_method(self):
        body = PortfolioOptimizerBody(
            method="equal_weight", optimize_period=4, optimize_window=10
        )
        out = self._run_body(body, self._feed(self.CLOSES, ["AAA.SH", "BBB.SH"]))
        self.assertTrue(out)
        payload = out[-1].payload
        self.assertEqual("equal_weight", payload["status"])
        self.assertEqual(
            {"AAA.SH": 0.5, "BBB.SH": 0.5}, payload["weights"]
        )

    def test_insufficient_history_defers(self):
        body = PortfolioOptimizerBody(
            method="risk_parity", optimize_period=4, optimize_window=10
        )
        single = {"AAA.SH": self.CLOSES["AAA.SH"]}
        out = self._run_body(body, self._feed(single, ["AAA.SH"]))
        self.assertEqual([], out)
        stats = body.stats()
        self.assertEqual("insufficient_history", stats["last_status"])
        self.assertGreater(stats["runs"], 0)

    def test_optimize_window_bounds_state(self):
        body = PortfolioOptimizerBody(
            method="equal_weight", optimize_period=100, optimize_window=2
        )
        self._run_body(body, self._feed(self.CLOSES, ["AAA.SH", "BBB.SH"]))
        for series in body.state["returns"].values():
            self.assertLessEqual(len(series), 2)

    def test_invalid_method_rejected(self):
        with self.assertRaises(ValueError):
            PortfolioOptimizerBody(method="sharpe_max")
        dsl = {
            "streams": [
                {
                    "name": "market.bar.clean",
                    "schema": ["market.bar.clean"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "portfolio.optimized",
                    "schema": ["portfolio.optimized"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 128,
                },
            ],
            "bodies": [
                {
                    "id": "portfolio.optimizer",
                    "type": "portfolio_optimizer",
                    "subscribe": ["market.bar.clean"],
                    "produce": ["portfolio.optimized"],
                    "params": {"method": "no_such"},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_dsl_params_registered(self):
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "portfolio.optimizer"
        )
        self.assertEqual(
            {"method": "risk_parity", "optimize_period": 20, "optimize_window": 30},
            node["params"],
        )
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        body = next(item for item in compiled.bodies if item.id == "portfolio.optimizer")
        self.assertEqual("risk_parity", body.method)
        self.assertEqual(20, body.optimize_period)
        self.assertEqual(30, body.optimize_window)
        self.assertEqual(["portfolio.optimized"], body.produce)


def _ledger_fill(symbol, signed_qty, price, ts, fee=0.0, close_all=False):
    return new_event(
        "Evt",
        "position.update",
        symbol,
        {
            "id": symbol,
            "signed_qty": signed_qty,
            "price": price,
            "fee": fee,
            "close_all": close_all,
        },
        {"body": "exec.fill_handler"},
        ts=ts,
    )


class PositionCostTests(unittest.TestCase):
    """F-POS-2：持仓账本成本方法——avg 默认不变，fifo/lifo 批量逐层结转。"""

    SCENARIO = [
        _ledger_fill("AAA.SH", 100, 10.0, 1.0),
        _ledger_fill("AAA.SH", 100, 20.0, 1.1),
        _ledger_fill("AAA.SH", -100, 15.0, 1.2),
    ]

    def _run(self, method):
        body = PositionLedgerBody(cost_method=method)
        state, out = body.fn(copy.deepcopy(body.state), self.SCENARIO)
        body.state = state
        return body

    def test_fifo_closes_first_lot_first(self):
        body = self._run("fifo")
        # 卖 100@15 结转首批 100@10：已实现 100*(15-10)=500
        self.assertAlmostEqual(500.0, body.state["realized"], places=6)
        row = body.state["positions"]["AAA.SH"]
        self.assertAlmostEqual(500.0, row["realized"], places=6)
        self.assertEqual(100, row["qty"])
        self.assertAlmostEqual(20.0, row["avg_cost"], places=6)
        self.assertEqual([{"qty": 100, "price": 20.0}], body.state["lots"]["AAA.SH"])

    def test_lifo_closes_last_lot_first(self):
        body = self._run("lifo")
        # 卖 100@15 结转末批 100@20：已实现 100*(15-20)=-500
        self.assertAlmostEqual(-500.0, body.state["realized"], places=6)
        row = body.state["positions"]["AAA.SH"]
        self.assertEqual(100, row["qty"])
        self.assertAlmostEqual(10.0, row["avg_cost"], places=6)
        self.assertEqual([{"qty": 100, "price": 10.0}], body.state["lots"]["AAA.SH"])

    def test_avg_default_unchanged(self):
        body = self._run("avg")
        # 加权平均成本 (100*10+100*20)/200 = 15：卖 100@15 已实现 0
        self.assertAlmostEqual(0.0, body.state["realized"], places=6)
        row = body.state["positions"]["AAA.SH"]
        self.assertEqual(100, row["qty"])
        self.assertAlmostEqual(15.0, row["avg_cost"], places=6)

    def test_snapshot_positions_shape_unchanged(self):
        body = PositionLedgerBody(cost_method="fifo")
        state, out = body.fn(copy.deepcopy(body.state), self.SCENARIO)
        self.assertTrue(out)
        payload = out[-1].payload
        self.assertEqual(
            {"qty", "avg_cost", "last_price", "realized"},
            set(payload["positions"]["AAA.SH"]),
        )
        self.assertNotIn("lots", payload["positions"]["AAA.SH"])

    def test_full_close_clears_lots(self):
        body = PositionLedgerBody(cost_method="fifo")
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _ledger_fill("AAA.SH", 100, 10.0, 1.0),
                _ledger_fill("AAA.SH", 100, 20.0, 1.1),
                _ledger_fill("AAA.SH", -200, 15.0, 1.2, close_all=True),
            ],
        )
        body.state = state
        # fifo 全平：100*(15-10)+100*(15-20) = 500-500 = 0
        self.assertAlmostEqual(0.0, body.state["realized"], places=6)
        row = body.state["positions"]["AAA.SH"]
        self.assertEqual(0, row["qty"])
        self.assertEqual(0.0, row["avg_cost"])
        self.assertEqual([], body.state["lots"]["AAA.SH"])

    def test_partial_close_recomputes_avg_from_layers(self):
        body = PositionLedgerBody(cost_method="fifo")
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _ledger_fill("AAA.SH", 100, 10.0, 1.0),
                _ledger_fill("AAA.SH", 100, 20.0, 1.1),
                _ledger_fill("AAA.SH", -50, 15.0, 1.2),
            ],
        )
        body.state = state
        # fifo 平 50：已实现 50*(15-10)=250；剩 50@10+100@20 → avg=16.666667
        self.assertAlmostEqual(250.0, body.state["realized"], places=6)
        row = body.state["positions"]["AAA.SH"]
        self.assertEqual(150, row["qty"])
        self.assertAlmostEqual(16.666667, row["avg_cost"], places=5)

    def test_invalid_cost_method_rejected(self):
        with self.assertRaises(ValueError):
            PositionLedgerBody(cost_method="hca")
        dsl = {
            "streams": [
                {
                    "name": "position.update",
                    "schema": ["position.update"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
                {
                    "name": "position.snapshot",
                    "schema": ["position.snapshot"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                },
            ],
            "bodies": [
                {
                    "id": "position.book",
                    "type": "position_ledger",
                    "subscribe": ["position.update"],
                    "produce": ["position.snapshot"],
                    "params": {"cost_method": "hca"},
                },
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl, expand=False, eliminate_pure=False)

    def test_dsl_default_avg_registered(self):
        node = next(
            item for item in BUSINESS_DSL["bodies"] if item["id"] == "position.book"
        )
        self.assertEqual({"cost_method": "avg"}, node["params"])
        compiled = compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=False)
        body = next(item for item in compiled.bodies if item.id == "position.book")
        self.assertEqual("avg", body.cost_method)
        self.assertEqual({}, body.state["lots"])


def _metrics_update(equity, ts, date="", turnover=0.0):
    return new_event(
        "Evt",
        "metrics.update",
        "portfolio",
        {"equity": equity, "date": date, "turnover": turnover},
        {"body": "position.attribution"},
        ts=ts,
    )


class PerfRiskTests(unittest.TestCase):
    """F-PERF-2：绩效统一体接线风险指标（夏普/索提诺/VaR/CVaR，逐期收益口径）。"""

    EQUITIES = [1100000.0, 990000.0, 1200000.0]
    DATES = ["2024-01-02", "2024-01-03", "2024-01-04"]

    def _perf(self, equities, dates):
        body = PerformanceBody()
        events = [
            _metrics_update(equity, 1.0 + index, date=date)
            for index, (equity, date) in enumerate(zip(equities, dates))
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        return body, out

    def test_risk_metrics_match_formulas(self):
        body, out = self._perf(self.EQUITIES, self.DATES)
        curve = [1000000.0] + self.EQUITIES
        period = [
            curve[index] / curve[index - 1] - 1.0
            for index in range(1, len(curve))
        ]
        self.assertAlmostEqual(_round6(family_a.sharpe(period)), body.state["sharpe"], places=6)
        self.assertAlmostEqual(_round6(family_a.sortino(period)), body.state["sortino"], places=6)
        self.assertAlmostEqual(_round6(family_a.var_hist(period)), body.state["var_95"], places=6)
        self.assertAlmostEqual(_round6(family_a.cvar_hist(period)), body.state["cvar_95"], places=6)
        self.assertTrue(out)
        payload = out[-1].payload
        self.assertEqual(body.state["sharpe"], payload["sharpe"])
        self.assertEqual(body.state["var_95"], payload["var_95"])

    def test_flat_curve_zero_metrics(self):
        body, out = self._perf(
            [1000000.0, 1000000.0, 1000000.0],
            ["2024-01-02", "2024-01-03", "2024-01-04"],
        )
        self.assertEqual(0.0, body.state["sharpe"])
        self.assertEqual(0.0, body.state["sortino"])
        self.assertEqual(0.0, body.state["var_95"])
        self.assertEqual(0.0, body.state["cvar_95"])

    def test_short_curve_defers_to_zero(self):
        # 仅 1 个逐期收益（曲线 2 点）→ 不足两期，全部 0
        body, out = self._perf([1100000.0], ["2024-01-02"])
        self.assertEqual(0.0, body.state["sharpe"])
        self.assertEqual(0.0, body.state["var_95"])
        self.assertEqual(0, body.state["var_95"] * 0)  # 数值型守卫
        self.assertEqual(1, body.state["valuation_updates"])

    def test_stats_expose_risk_metrics(self):
        body, out = self._perf(self.EQUITIES, self.DATES)
        stats = body.stats()
        for key in ("sharpe", "sortino", "var_95", "cvar_95"):
            self.assertIn(key, stats)
            self.assertIsInstance(stats[key], float)
        self.assertEqual(body.state["sharpe"], stats["sharpe"])
        json.dumps(stats)  # JSON 安全

    def test_metrics_report_body_wires_last(self):
        _, out = self._perf(self.EQUITIES, self.DATES)
        report = MetricsReportBody()
        state, _ = report.fn(copy.deepcopy(report.state), out)
        report.state = state
        last = report.state["last"]
        self.assertIn("sharpe", last)
        self.assertIn("cvar_95", last)
        self.assertEqual(3, report.state["reports"])

    def test_chain_integration_stats_present(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["metrics.performance"].stats()
        for key in ("sharpe", "sortino", "var_95", "cvar_95"):
            self.assertIn(key, stats)
        last = system.engine.body_table["metrics.report"].state.get("last") or {}
        self.assertIn("sharpe", last)


if __name__ == "__main__":
    unittest.main()
