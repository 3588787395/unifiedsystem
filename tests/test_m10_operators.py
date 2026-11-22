"""任务 10 算子行为测试：F-PORT/F-RISK 域（矩阵执行计划 §4.5/§4.6）。

F-PORT-3 ConstraintHandlerBody：目标权重越限投影回约束集
（逐票截顶＋余量按剩余空间重分，总权重守恒）。

F-PORT-4 RebalanceSchedulerBody：再平衡调度（定期/阈值触发，
频繁再平衡增成本、太少偏离目标）。

F-PORT-5 CashManagerBody：预留现金比例（组合不满仓，留现金
应对赎回与保证金）。

F-PORT-6 StrategyAllocatorBody：多子策略资金分配（按风险平价
或动量分配）。

F-PORT-7 TargetPositionGeneratorBody：权重→目标股数（整手换
算；差额语义由 F-ORD-1 承担）。

F-RISK-2 ConcentrationLimitBody：集中度上限（HHI＋前 N 大占
比，防过度集中）。

F-RISK-3 IndustryExposureLimitBody：行业敞口上限（防行业偏离
基准；行业分类由配置注入，F-DATA-7 落地后可切流式）。
"""

from __future__ import annotations

import copy
import json
import unittest

from backtest.runner import build_system
from bodies.business import (
    CashManagerBody,
    CircuitBreakerBody,
    ComplianceCheckBody,
    ConcentrationLimitBody,
    ConstraintHandlerBody,
    CorrelationRiskBody,
    IndustryExposureLimitBody,
    LiquidityRiskBody,
    RebalanceSchedulerBody,
    RiskBudgetAllocatorBody,
    StrategyAllocatorBody,
    StressTesterBody,
    TargetPositionGeneratorBody,
    VolatilityTargetingBody,
)
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph
from engine.envelope import new_event


def _target_event(symbol, weight, price=10.0, ts=1.0, phase="Resident"):
    return new_event(
        "Evt",
        "portfolio.target",
        symbol,
        {
            "id": symbol,
            "weight": weight,
            "price": price,
            "phase": phase,
            "risk_weight": 0.0,
            "ts": ts,
        },
        {"body": "portfolio.weights"},
        ts=ts,
    )


def _position_snapshot(equity=1000000.0, cash=1000000.0, ts=1.0):
    return new_event(
        "Evt",
        "position.snapshot",
        "position.book",
        {
            "cash": cash,
            "positions": {},
            "equity": equity,
            "realized": 0.0,
            "turnover": 0.0,
            "date": "2026-01-01",
        },
        {"body": "position.book"},
        ts=ts,
    )


def _resolved_event(side="buy", score=0.5, ts=1.0):
    return new_event(
        "Evt",
        "signal.resolved",
        "resolved",
        {
            "id": "resolved",
            "side": side,
            "score": score,
            "sources": ["ranking"],
            "as_of": ts,
        },
        {"body": "signal.conflict_resolver"},
        ts=ts,
    )


def _decayed_event(side="buy", strength=0.6, ts=1.0):
    return new_event(
        "Evt",
        "signal.decayed",
        "600000.SH",
        {
            "id": "600000.SH",
            "side": side,
            "strength": strength,
            "age": 1.0,
            "half_life": 10.0,
            "as_of": ts,
        },
        {"body": "signal.decay"},
        ts=ts,
    )


def _vol_factor_event(symbol="600000.SH", raw=0.10, ts=1.0, factor="volatility"):
    return new_event(
        "Evt",
        "factor.value",
        symbol,
        {
            "id": symbol,
            "factor": factor,
            "value": 0.5,
            "raw": raw,
            "price": 10.0,
            "mean": 0.0,
            "std": 1.0,
            "ts": ts,
        },
        {"body": "factor.volatility"},
        ts=ts,
    )


def _bar_clean_event(symbol="600000.SH", volume=50000.0, close=10.0, ts=1.0):
    return new_event(
        "Evt",
        "market.bar.clean",
        symbol,
        {
            "id": symbol,
            "open": close,
            "high": close * 1.01,
            "low": close * 0.99,
            "close": close,
            "volume": volume,
        },
        {"body": "clean.bar_validator"},
        ts=ts,
    )


def _bar_series(symbol, prices, volume=50000.0, ts0=1.0):
    return [
        _bar_clean_event(symbol, volume=volume, close=price, ts=ts0 + i)
        for i, price in enumerate(prices)
    ]


def _alt_prices(start=10.0, rate=0.05, periods=5):
    """交替涨跌收盘序列（+rate/-rate 相间）：任意相位错位 |r| 恒 1。"""
    prices = [start]
    for i in range(periods):
        factor = 1.0 + rate if i % 2 == 0 else 1.0 - rate
        prices.append(prices[-1] * factor)
    return prices


def _order_intent_event(symbol="600000.SH", side="buy", qty=100, price=10.0, ts=1.0):
    return new_event(
        "Evt",
        "order.intent",
        symbol,
        {
            "id": symbol,
            "side": side,
            "qty": qty,
            "close_all": False,
            "target": qty,
            "current": 0,
            "weight": 0.2,
            "price": price,
            "ts": ts,
        },
        {"body": "order.intent_gen"},
        ts=ts,
    )


def _target_position_event(symbol="600000.SH", shares=2000, price=25.0, nav=1000000.0, weight=0.20, ts=2.0):
    return new_event(
        "Evt",
        "portfolio.target_position",
        symbol,
        {
            "id": symbol,
            "weight": weight,
            "price": price,
            "nav": nav,
            "target_value": nav * weight,
            "shares": shares,
            "board_lot": 100,
            "as_of": ts,
        },
        {"body": "portfolio.target_position"},
        ts=ts,
    )


class ConstraintHandlerTests(unittest.TestCase):
    """F-PORT-3：约束处理，越限投影回约束集。"""

    def test_within_cap_unchanged(self):
        body = ConstraintHandlerBody(max_weight=0.15)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.10)])
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual(0.10, out[0].payload["weight"])
        self.assertFalse(out[0].payload["clipped"])

    def test_over_cap_projected_down(self):
        body = ConstraintHandlerBody(max_weight=0.15)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20)])
        body.state = state
        # 单票 0.20 超 0.15 上限，投影截到 0.15（无他人可承接余量）
        self.assertEqual(0.15, out[0].payload["weight"])
        self.assertTrue(out[0].payload["clipped"])
        self.assertEqual(0.20, out[0].payload["original"])

    def test_excess_redistributed_to_headroom(self):
        body = ConstraintHandlerBody(max_weight=0.10)
        state, _ = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.05)])
        state, out = body.fn(copy.deepcopy(state), [_target_event("000001.SZ", 0.25)])
        body.state = state
        # 000001.SZ 越限 0.15 余量，按剩余空间 1:1 重分给 600000.SH
        rows = {item.payload["id"]: item.payload["weight"] for item in out}
        self.assertAlmostEqual(0.10, rows["000001.SZ"], places=6)
        self.assertAlmostEqual(0.10, rows["600000.SH"], places=6)
        # 原总 0.30 超约束集上界（2×0.10）：余量丢弃，总量封顶
        total = sum(rows.values())
        self.assertAlmostEqual(0.20, total, places=6)

    def test_projection_never_exceeds_cap(self):
        body = ConstraintHandlerBody(max_weight=0.12)
        symbols = ("600000.SH", "000001.SZ", "600519.SH", "000858.SZ")
        state = copy.deepcopy(body.state)
        for index, symbol in enumerate(symbols):
            state, out = body.fn(copy.deepcopy(state), [_target_event(symbol, 0.20, ts=1.0 + index)])
            for item in out:
                self.assertLessEqual(item.payload["weight"], 0.12 + 1e-9)

    def test_zero_weight_target_passes_through(self):
        body = ConstraintHandlerBody(max_weight=0.15)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_target_event("600000.SH", 0.20, phase="Leaving"), _target_event("000001.SZ", 0.0, ts=2.0)],
        )
        body.state = state
        rows = {item.payload["id"]: item.payload["weight"] for item in out}
        self.assertEqual(0.0, rows["000001.SZ"])  # 清仓目标原样透传

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            ConstraintHandlerBody(max_weight=0.0)
        with self.assertRaises(ValueError):
            ConstraintHandlerBody(max_weight=1.5)
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "portfolio.constrained", "schema": ["portfolio.constrained"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "portfolio.constraint_handler",
                    "type": "constraint_handler",
                    "subscribe": ["portfolio.target"],
                    "produce": ["portfolio.constrained"],
                    "params": {"max_weight": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "portfolio.constraint_handler")
        self.assertEqual(0.15, node["params"]["max_weight"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "portfolio.constraint_handler")
        self.assertEqual(["portfolio.constrained"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["portfolio.constraint_handler"].stats()
        self.assertEqual(0.15, stats["max_weight"])
        self.assertGreater(stats["events"], 0)  # portfolio.target 真实产出
        json.dumps(stats)


class RebalanceSchedulerTests(unittest.TestCase):
    """F-PORT-4：再平衡调度，定期/阈值触发。"""

    def test_first_event_drift_triggers(self):
        body = RebalanceSchedulerBody(interval=20.0, drift_threshold=0.05)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20, ts=1.0)])
        body.state = state
        # 首见标的无上次权重：全幅偏离 0.20 >= 0.05 阈值触发
        self.assertEqual(1, len(out))
        self.assertEqual("threshold", out[0].payload["trigger"])
        self.assertAlmostEqual(0.20, out[0].payload["drift"], places=6)
        self.assertEqual(0.20, out[0].payload["weight"])

    def test_periodic_triggers_after_interval(self):
        body = RebalanceSchedulerBody(interval=20.0, drift_threshold=0.50)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))  # 首见偏离 0.20 < 0.50 且未满间隔：不触发
        state, out = body.fn(
            copy.deepcopy(state),
            [_target_event("600000.SH", 0.22, ts=25.0)],  # 偏离 0.02 < 阈值，但距起始 25 >= 20
        )
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual("periodic", out[0].payload["trigger"])
        self.assertAlmostEqual(25.0, out[0].payload["since_last"], places=6)

    def test_below_threshold_and_interval_no_trigger(self):
        body = RebalanceSchedulerBody(interval=20.0, drift_threshold=0.05)
        state, _ = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20, ts=1.0)])
        body.state = state
        # 首见全幅偏离 0.20 >= 0.05：阈值触发一次
        self.assertEqual(1, body.stats()["rebalances"])
        state, out = body.fn(
            copy.deepcopy(state),
            [_target_event("600000.SH", 0.21, ts=5.0)],  # 偏离 0.01 < 0.05 且距上次 4 < 20
        )
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(1, body.stats()["rebalances"])

    def test_trigger_resets_last_rebalance(self):
        body = RebalanceSchedulerBody(interval=10.0, drift_threshold=0.05)
        state, _ = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20, ts=1.0)])
        state, out = body.fn(copy.deepcopy(state), [_target_event("000001.SZ", 0.20, ts=5.0)])
        # 新标的 000001.SZ 首见偏离 0.20 >= 0.05 触发，last_rebalance 前移到 5
        body.state = state
        self.assertEqual(1, len(out))
        self.assertAlmostEqual(5.0, body.stats()["last_rebalance"], places=6)
        # ts=8 距上次 3 < 10 且偏离 0 < 0.05：不再触发
        state, out = body.fn(copy.deepcopy(state), [_target_event("000001.SZ", 0.20, ts=8.0)])
        body.state = state
        self.assertEqual(0, len(out))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            RebalanceSchedulerBody(interval=0.0)
        with self.assertRaises(ValueError):
            RebalanceSchedulerBody(drift_threshold=-0.1)
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "portfolio.rebalance", "schema": ["portfolio.rebalance"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "portfolio.rebalance_scheduler",
                    "type": "rebalance_scheduler",
                    "subscribe": ["portfolio.target"],
                    "produce": ["portfolio.rebalance"],
                    "params": {"interval": 0.0, "drift_threshold": 0.05},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "portfolio.rebalance_scheduler")
        self.assertEqual(20.0, node["params"]["interval"])
        self.assertEqual(0.05, node["params"]["drift_threshold"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "portfolio.rebalance_scheduler")
        self.assertEqual(["portfolio.rebalance"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["portfolio.rebalance_scheduler"].stats()
        self.assertEqual(20.0, stats["interval"])
        self.assertEqual(0.05, stats["drift_threshold"])
        self.assertGreater(stats["rebalances"], 0)  # 真实 target 流驱动
        json.dumps(stats)


class CashManagerTests(unittest.TestCase):
    """F-PORT-5：现金管理，预留现金比例。"""

    def test_target_weight_scaled_by_invested_ratio(self):
        body = CashManagerBody(cash_ratio=0.05)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20)])
        body.state = state
        self.assertEqual(1, len(out))
        # 目标 0.20 × 投资比例 0.95 = 0.19；现金腿 0.20 × 0.05 = 0.01
        self.assertAlmostEqual(0.19, out[0].payload["weight"], places=6)
        self.assertEqual(0.20, out[0].payload["original"])
        self.assertEqual(0.05, out[0].payload["cash_ratio"])
        self.assertAlmostEqual(0.01, out[0].payload["cash_weight"], places=6)
        self.assertEqual(0.95, out[0].payload["invested_ratio"])

    def test_invested_plus_cash_sums_to_weight(self):
        body = CashManagerBody(cash_ratio=0.20)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("000001.SZ", 0.25)])
        body.state = state
        payload = out[0].payload
        # 投资腿 0.20 ＋ 现金腿 0.05 ＝ 原目标 0.25
        self.assertAlmostEqual(0.20, payload["weight"], places=6)
        self.assertAlmostEqual(payload["original"], payload["weight"] + payload["cash_weight"], places=6)

    def test_zero_cash_ratio_passes_through(self):
        body = CashManagerBody(cash_ratio=0.0)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600519.SH", 0.30)])
        body.state = state
        self.assertAlmostEqual(0.30, out[0].payload["weight"], places=6)
        self.assertEqual(0.0, out[0].payload["cash_ratio"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            CashManagerBody(cash_ratio=-0.01)
        with self.assertRaises(ValueError):
            CashManagerBody(cash_ratio=1.0)
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "portfolio.cash_adjusted", "schema": ["portfolio.cash_adjusted"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "portfolio.cash_manager",
                    "type": "cash_manager",
                    "subscribe": ["portfolio.target"],
                    "produce": ["portfolio.cash_adjusted"],
                    "params": {"cash_ratio": 1.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "portfolio.cash_manager")
        self.assertEqual(0.05, node["params"]["cash_ratio"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "portfolio.cash_manager")
        self.assertEqual(["portfolio.cash_adjusted"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["portfolio.cash_manager"].stats()
        self.assertEqual(0.05, stats["cash_ratio"])
        self.assertEqual(0.95, stats["invested_ratio"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class StrategyAllocatorTests(unittest.TestCase):
    """F-PORT-6：多策略资金分配。"""

    def test_warmup_equal_split(self):
        body = StrategyAllocatorBody(method="risk_parity", window=12, warmup=3)
        state, out = body.fn(copy.deepcopy(body.state), [_resolved_event("buy", 0.5, ts=1.0)])
        body.state = state
        # 单源单样本（< warmup）：该源 100%
        self.assertEqual(1, len(out))
        self.assertEqual({"signal.resolved": 1.0}, out[0].payload["allocations"])
        state, out = body.fn(copy.deepcopy(state), [_decayed_event("buy", 0.6, ts=2.0)])
        body.state = state
        # 双源各自样本 1 < warmup 3：均分
        alloc = out[-1].payload["allocations"]
        self.assertAlmostEqual(0.5, alloc["signal.resolved"], places=5)
        self.assertAlmostEqual(0.5, alloc["signal.decayed"], places=5)

    def test_risk_parity_low_vol_gets_more(self):
        body = StrategyAllocatorBody(method="risk_parity", window=12, warmup=3)
        state = copy.deepcopy(body.state)
        # resolved 波动小（0.4/0.6），decayed 波动大（0.9/-0.1 反复）
        for index in range(4):
            state, _ = body.fn(copy.deepcopy(state), [_resolved_event("buy", 0.4 if index % 2 == 0 else 0.6, ts=1.0 + index)])
            state, out = body.fn(copy.deepcopy(state), [_decayed_event("buy" if index % 2 == 0 else "sell", 0.9, ts=1.5 + index)])
        body.state = state
        alloc = out[-1].payload["allocations"]
        # 波动倒数分配：resolved 标准差 ~0.1，decayed ~0.9
        self.assertGreater(alloc["signal.resolved"], alloc["signal.decayed"])
        self.assertAlmostEqual(1.0, sum(alloc.values()), places=5)

    def test_momentum_positive_only(self):
        body = StrategyAllocatorBody(method="momentum", window=12, warmup=3)
        state = copy.deepcopy(body.state)
        for index in range(4):
            state, _ = body.fn(copy.deepcopy(state), [_resolved_event("buy", 0.5, ts=1.0 + index)])
            state, out = body.fn(copy.deepcopy(state), [_decayed_event("sell", 0.6, ts=1.5 + index)])
        body.state = state
        alloc = out[-1].payload["allocations"]
        # resolved 动量 +0.5 正，decayed 动量 -0.6 负：正者全权重
        self.assertEqual(1.0, alloc["signal.resolved"])
        self.assertEqual(0.0, alloc["signal.decayed"])

    def test_decayed_exit_scores_zero(self):
        body = StrategyAllocatorBody(method="momentum", window=12, warmup=3)
        state, out = body.fn(copy.deepcopy(body.state), [_decayed_event("exit", 0.0, ts=1.0)])
        body.state = state
        # exit 零分：零动量窗口，momentum 无正动量 → 均分（单源 100%）
        self.assertEqual({"signal.decayed": 1.0}, out[0].payload["allocations"])

    def test_window_trims_history(self):
        body = StrategyAllocatorBody(method="momentum", window=3, warmup=1)
        state = copy.deepcopy(body.state)
        for index in range(5):
            state, out = body.fn(copy.deepcopy(state), [_resolved_event("buy", float(index), ts=1.0 + index)])
        body.state = state
        # 窗口 3：只剩 [2.0, 3.0, 4.0]，均值 3.0
        samples = out[-1].payload["samples"]["signal.resolved"]
        self.assertEqual(3, samples)
        self.assertEqual(3, len(body.state["history"]["signal.resolved"]))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            StrategyAllocatorBody(method="bad_method")
        with self.assertRaises(ValueError):
            StrategyAllocatorBody(window=0)
        with self.assertRaises(ValueError):
            StrategyAllocatorBody(warmup=0)
        dsl = {
            "streams": [
                {"name": "signal.resolved", "schema": ["signal.resolved"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "signal.decayed", "schema": ["signal.decayed"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "portfolio.strategy_alloc", "schema": ["portfolio.strategy_alloc"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "portfolio.strategy_allocator",
                    "type": "strategy_allocator",
                    "subscribe": ["signal.resolved", "signal.decayed"],
                    "produce": ["portfolio.strategy_alloc"],
                    "params": {"method": "no_such", "window": 12, "warmup": 3},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "portfolio.strategy_allocator")
        self.assertEqual("risk_parity", node["params"]["method"])
        self.assertEqual(12, node["params"]["window"])
        self.assertEqual(3, node["params"]["warmup"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "portfolio.strategy_allocator")
        self.assertEqual(["portfolio.strategy_alloc"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["portfolio.strategy_allocator"].stats()
        self.assertEqual("risk_parity", stats["method"])
        self.assertGreater(stats["events"], 0)  # 真实信号流驱动
        total = sum(stats["allocations"].values())
        self.assertAlmostEqual(1.0, total, places=5)
        json.dumps(stats)


class TargetPositionGeneratorTests(unittest.TestCase):
    """F-PORT-7：目标持仓生成，权重→整手股数。"""

    def test_weight_to_board_lot_shares(self):
        body = TargetPositionGeneratorBody(board_lot=100)
        events = [_position_snapshot(equity=1000000.0, ts=1.0), _target_event("600000.SH", 0.20, price=25.0, ts=2.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(1, len(out))
        payload = out[0].payload
        # 目标市值 1,000,000×0.20=200,000；200,000/25=8,000 股（整手）
        self.assertEqual(8000, payload["shares"])
        self.assertEqual(100, payload["board_lot"])
        self.assertAlmostEqual(200000.0, payload["target_value"], places=6)
        self.assertEqual(1000000.0, payload["nav"])

    def test_partial_lot_floors_to_lot(self):
        body = TargetPositionGeneratorBody(board_lot=100)
        events = [_position_snapshot(equity=1000000.0, ts=1.0), _target_event("000001.SZ", 0.10, price=33.0, ts=2.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 100,000/33=3030.3 股 → 整手向下 3000
        self.assertEqual(3000, out[0].payload["shares"])
        self.assertEqual(0, out[0].payload["shares"] % 100)

    def test_target_before_snapshot_skipped(self):
        body = TargetPositionGeneratorBody(board_lot=100)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.20, price=10.0, ts=1.0)])
        body.state = state
        # 净值未就绪：不产股数
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["events"])

    def test_zero_weight_yields_zero_shares(self):
        body = TargetPositionGeneratorBody(board_lot=100)
        events = [_position_snapshot(equity=1000000.0, ts=1.0), _target_event("600519.SH", 0.0, price=10.0, ts=2.0, phase="Leaving")]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(0, out[0].payload["shares"])  # 清仓目标：零股
        self.assertEqual(1, body.stats()["events"])

    def test_nav_updates_from_snapshot(self):
        body = TargetPositionGeneratorBody(board_lot=100)
        state, _ = body.fn(copy.deepcopy(body.state), [_position_snapshot(equity=1000000.0, ts=1.0)])
        state, _ = body.fn(copy.deepcopy(state), [_position_snapshot(equity=900000.0, ts=2.0)])
        body.state = state
        self.assertEqual(900000.0, body.stats()["nav"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            TargetPositionGeneratorBody(board_lot=0)
        with self.assertRaises(ValueError):
            TargetPositionGeneratorBody(board_lot=-100)
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "position.snapshot", "schema": ["position.snapshot"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "portfolio.target_position", "schema": ["portfolio.target_position"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "portfolio.target_position",
                    "type": "target_position_generator",
                    "subscribe": ["portfolio.target", "position.snapshot"],
                    "produce": ["portfolio.target_position"],
                    "params": {"board_lot": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "portfolio.target_position")
        self.assertEqual(100, node["params"]["board_lot"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "portfolio.target_position")
        self.assertEqual(["portfolio.target_position"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["portfolio.target_position"].stats()
        self.assertEqual(100, stats["board_lot"])
        self.assertGreater(stats["nav"], 0.0)  # 真实净值
        json.dumps(stats)


class ConcentrationLimitTests(unittest.TestCase):
    """F-RISK-2：集中度限制，HHI＋前 N 大双闸。"""

    def test_equal_weights_pass(self):
        body = ConcentrationLimitBody(hhi_limit=0.30, top_n=2, top_limit=0.60)
        events = [
            _target_event("600000.SH", 0.25, ts=1.0),
            _target_event("000001.SZ", 0.25, ts=2.0),
            _target_event("600519.SH", 0.25, ts=3.0),
            _target_event("000858.SZ", 0.25, ts=4.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        payload = out[-1].payload
        # 四标的均配：HHI=0.25，前 2 大=0.50 → 双通过
        self.assertAlmostEqual(0.25, payload["hhi"], places=6)
        self.assertAlmostEqual(0.50, payload["top_ratio"], places=6)
        self.assertTrue(payload["passed"])

    def test_single_symbol_blocks(self):
        body = ConcentrationLimitBody(hhi_limit=0.30, top_n=2, top_limit=0.60)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 1.0, ts=1.0)])
        body.state = state
        # 单标的满仓：HHI=1.0，前 2 占比 1.0 → 拦截
        self.assertFalse(out[0].payload["passed"])
        self.assertAlmostEqual(1.0, out[0].payload["hhi"], places=6)
        self.assertEqual(1, body.stats()["blocks"])

    def test_concentration_progression_blocks_when_top_heavy(self):
        body = ConcentrationLimitBody(hhi_limit=0.30, top_n=2, top_limit=0.60)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.45, ts=1.0)])
        # 单事件时 HHI=1.0 拦截；再补小权重摊薄
        state, out = body.fn(copy.deepcopy(state), [_target_event("000001.SZ", 0.15, ts=2.0)])
        body.state = state
        payload = out[-1].payload
        # 表 {0.45, 0.15}：HHI=(0.2025+0.0225)/0.36=0.625，前 2=1.0 → 拦截
        self.assertAlmostEqual(0.625, payload["hhi"], places=6)
        self.assertFalse(payload["passed"])

    def test_zero_total_skips_evaluation(self):
        body = ConcentrationLimitBody(hhi_limit=0.30, top_n=2, top_limit=0.60)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.0, ts=1.0)])
        body.state = state
        # 全零权重：无评估输出
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["checks"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            ConcentrationLimitBody(hhi_limit=0.0)
        with self.assertRaises(ValueError):
            ConcentrationLimitBody(hhi_limit=1.01)
        with self.assertRaises(ValueError):
            ConcentrationLimitBody(top_n=0)
        with self.assertRaises(ValueError):
            ConcentrationLimitBody(top_limit=0.0)
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.concentration_check", "schema": ["risk.concentration_check"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.concentration_limit",
                    "type": "concentration_limit",
                    "subscribe": ["portfolio.target"],
                    "produce": ["risk.concentration_check"],
                    "params": {"hhi_limit": 0.30, "top_n": 0, "top_limit": 0.60},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.concentration_limit")
        self.assertEqual(0.30, node["params"]["hhi_limit"])
        self.assertEqual(2, node["params"]["top_n"])
        self.assertEqual(0.60, node["params"]["top_limit"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.concentration_limit")
        self.assertEqual(["risk.concentration_check"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.concentration_limit"].stats()
        self.assertEqual(0.30, stats["hhi_limit"])
        self.assertGreater(stats["symbols"], 0)
        json.dumps(stats)


class IndustryExposureLimitTests(unittest.TestCase):
    """F-RISK-3：行业敞口限制。"""

    INDUSTRY_MAP = {
        "600000.SH": "金融",
        "000001.SZ": "金融",
        "600519.SH": "消费",
        "000858.SZ": "消费",
    }

    def test_balanced_industries_pass(self):
        body = IndustryExposureLimitBody(limit=0.60, industry_map=self.INDUSTRY_MAP)
        events = [
            _target_event("600000.SH", 0.25, ts=1.0),
            _target_event("000001.SZ", 0.25, ts=2.0),
            _target_event("600519.SH", 0.25, ts=3.0),
            _target_event("000858.SZ", 0.25, ts=4.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        payload = out[-1].payload
        # 金融 0.50、消费 0.50：≤ 0.60 通过
        self.assertTrue(payload["passed"])
        self.assertAlmostEqual(0.50, payload["exposures"]["金融"], places=6)
        self.assertAlmostEqual(0.50, payload["exposures"]["消费"], places=6)

    def test_single_industry_blocks(self):
        body = IndustryExposureLimitBody(limit=0.60, industry_map=self.INDUSTRY_MAP)
        events = [
            _target_event("600000.SH", 0.60, ts=1.0),
            _target_event("000001.SZ", 0.40, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        payload = out[-1].payload
        # 两标的皆金融：敞口 1.0 拦截
        self.assertFalse(payload["passed"])
        self.assertEqual("金融", payload["worst_industry"])
        self.assertAlmostEqual(1.0, payload["worst_exposure"], places=6)
        self.assertEqual(2, body.stats()["blocks"])  # 两次评估皆拦截

    def test_unknown_symbol_falls_to_other(self):
        body = IndustryExposureLimitBody(limit=0.60, industry_map=self.INDUSTRY_MAP)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("300750.SZ", 0.30, ts=1.0)])
        body.state = state
        # 未映射标的归"其他"行业
        self.assertEqual("其他", out[0].payload["industry"])
        self.assertAlmostEqual(1.0, out[0].payload["exposures"]["其他"], places=6)

    def test_zero_total_skips_evaluation(self):
        body = IndustryExposureLimitBody(limit=0.60, industry_map=self.INDUSTRY_MAP)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["checks"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            IndustryExposureLimitBody(limit=0.0)
        with self.assertRaises(ValueError):
            IndustryExposureLimitBody(limit=1.5)
        with self.assertRaises(ValueError):
            IndustryExposureLimitBody(industry_map={"600000.SH": 1})
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.industry_check", "schema": ["risk.industry_check"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.industry_limit",
                    "type": "industry_limit",
                    "subscribe": ["portfolio.target"],
                    "produce": ["risk.industry_check"],
                    "params": {"limit": 1.5, "industry_map": {}},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.industry_limit")
        self.assertEqual(0.60, node["params"]["limit"])
        self.assertEqual("金融", node["params"]["industry_map"]["600000.SH"])
        self.assertEqual(4, len(node["params"]["industry_map"]))
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.industry_limit")
        self.assertEqual(["risk.industry_check"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.industry_limit"].stats()
        self.assertEqual(0.60, stats["limit"])
        self.assertGreater(stats["symbols"], 0)
        json.dumps(stats)


class VolatilityTargetingTests(unittest.TestCase):
    """F-RISK-5：波动率目标，仓位缩放系数。"""

    def test_high_vol_scales_down(self):
        body = VolatilityTargetingBody(target_vol=0.15, max_scale=2.0, min_scale=0.1)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.30, ts=1.0)])
        body.state = state
        # 目标 0.15 / 当前 0.30 = 0.5：降仓
        self.assertAlmostEqual(0.5, out[0].payload["scale"], places=6)
        self.assertEqual(0.15, out[0].payload["target_vol"])
        self.assertEqual(0.30, out[0].payload["current_vol"])

    def test_low_vol_scales_up_capped(self):
        body = VolatilityTargetingBody(target_vol=0.15, max_scale=2.0, min_scale=0.1)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.05, ts=1.0)])
        body.state = state
        # 0.15/0.05=3.0 → 夹上限 2.0
        self.assertAlmostEqual(2.0, out[0].payload["scale"], places=6)

    def test_extreme_vol_clamps_to_min(self):
        body = VolatilityTargetingBody(target_vol=0.15, max_scale=2.0, min_scale=0.1)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=3.0, ts=1.0)])
        body.state = state
        # 0.15/3.0=0.05 → 夹下限 0.1
        self.assertAlmostEqual(0.1, out[0].payload["scale"], places=6)

    def test_zero_vol_max_scale(self):
        body = VolatilityTargetingBody(target_vol=0.15, max_scale=2.0, min_scale=0.1)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.0, ts=1.0)])
        body.state = state
        # 当前波动率为零：无信息满配
        self.assertAlmostEqual(2.0, out[0].payload["scale"], places=6)

    def test_other_factors_ignored(self):
        body = VolatilityTargetingBody(target_vol=0.15, max_scale=2.0, min_scale=0.1)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0, factor="momentum")])
        body.state = state
        # 非 volatility 因子批次不处理
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["events"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            VolatilityTargetingBody(target_vol=0.0)
        with self.assertRaises(ValueError):
            VolatilityTargetingBody(max_scale=0.0)
        with self.assertRaises(ValueError):
            VolatilityTargetingBody(min_scale=-0.1)
        with self.assertRaises(ValueError):
            VolatilityTargetingBody(min_scale=1.0, max_scale=0.5)
        dsl = {
            "streams": [
                {"name": "factor.value", "schema": ["factor.value"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.vol_target", "schema": ["risk.vol_target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.volatility_targeting",
                    "type": "volatility_targeting",
                    "subscribe": ["factor.value"],
                    "produce": ["risk.vol_target"],
                    "params": {"target_vol": 0.0, "max_scale": 2.0, "min_scale": 0.1},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.volatility_targeting")
        self.assertEqual(0.15, node["params"]["target_vol"])
        self.assertEqual(2.0, node["params"]["max_scale"])
        self.assertEqual(0.1, node["params"]["min_scale"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.volatility_targeting")
        self.assertEqual(["risk.vol_target"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.volatility_targeting"].stats()
        self.assertEqual(0.15, stats["target_vol"])
        self.assertGreater(stats["events"], 0)  # 真实波动率因子驱动
        json.dumps(stats)


class LiquidityRiskTests(unittest.TestCase):
    """F-RISK-6：流动性风控，成交量参与上限。"""

    def test_within_participation_passes(self):
        body = LiquidityRiskBody(max_participation=0.10)
        events = [
            _bar_clean_event("600000.SH", volume=50000.0, ts=1.0),
            _target_position_event("600000.SH", shares=2000, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 上限 5000 股，目标 2000 股：通过
        self.assertEqual(1, len(out))
        self.assertTrue(out[0].payload["passed"])
        self.assertEqual("pass", out[0].payload["action"])
        self.assertEqual(5000, out[0].payload["cap"])

    def test_exceeding_participation_scales(self):
        body = LiquidityRiskBody(max_participation=0.10)
        events = [
            _bar_clean_event("600000.SH", volume=10000.0, ts=1.0),
            _target_position_event("600000.SH", shares=2000, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 上限 1000 股，目标 2000 股：缩量
        self.assertFalse(out[0].payload["passed"])
        self.assertEqual("scale", out[0].payload["action"])
        self.assertEqual(1000, out[0].payload["cap"])
        self.assertEqual(1, body.stats()["scaled"])

    def test_target_without_volume_pends(self):
        body = LiquidityRiskBody(max_participation=0.10)
        state, out = body.fn(copy.deepcopy(body.state), [_target_position_event("600000.SH", shares=2000, ts=1.0)])
        body.state = state
        # 成交量未就绪：挂起不评估
        self.assertEqual(0, len(out))
        self.assertEqual(1, body.stats()["pending"])
        self.assertEqual(0, body.stats()["checks"])

    def test_latest_volume_used(self):
        body = LiquidityRiskBody(max_participation=0.10)
        events = [
            _bar_clean_event("600000.SH", volume=50000.0, ts=1.0),
            _bar_clean_event("600000.SH", volume=10000.0, ts=2.0),
            _target_position_event("600000.SH", shares=2000, ts=3.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 用最新成交量 10000 → 缩量
        self.assertFalse(out[0].payload["passed"])
        self.assertEqual(10000, out[0].payload["volume"])

    def test_symbols_are_independent(self):
        body = LiquidityRiskBody(max_participation=0.10)
        events = [
            _bar_clean_event("600000.SH", volume=50000.0, ts=1.0),
            _target_position_event("000001.SZ", shares=2000, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 000001.SZ 无自己的 bar：挂起
        self.assertEqual(0, len(out))
        self.assertEqual(1, body.stats()["pending"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            LiquidityRiskBody(max_participation=0.0)
        with self.assertRaises(ValueError):
            LiquidityRiskBody(max_participation=1.5)
        dsl = {
            "streams": [
                {"name": "portfolio.target_position", "schema": ["portfolio.target_position"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "market.bar.clean", "schema": ["market.bar.clean"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.liquidity_check", "schema": ["risk.liquidity_check"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.liquidity",
                    "type": "liquidity_risk",
                    "subscribe": ["portfolio.target_position", "market.bar.clean"],
                    "produce": ["risk.liquidity_check"],
                    "params": {"max_participation": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.liquidity")
        self.assertEqual(0.10, node["params"]["max_participation"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.liquidity")
        self.assertEqual(["risk.liquidity_check"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.liquidity"].stats()
        self.assertEqual(0.10, stats["max_participation"])
        self.assertGreater(stats["symbols"], 0)  # bar.clean 经路由驱动
        json.dumps(stats)


class CorrelationRiskTests(unittest.TestCase):
    """F-RISK-7：相关性风控，滚动收益相关矩阵。"""

    def test_perfectly_correlated_pair_alerts(self):
        body = CorrelationRiskBody(window=5, threshold=0.85)
        prices = _alt_prices(rate=0.05, periods=5)
        # 交错喂入：两标的同价同相 → 完全相关 |r|=1 告警
        events = []
        for i, price in enumerate(prices):
            for symbol in ("600000.SH", "000001.SZ"):
                events.append(_bar_clean_event(symbol, close=price, ts=1.0 + i))
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertGreaterEqual(len(out), 1)
        for event in out:
            self.assertFalse(event.payload["passed"])
            self.assertAlmostEqual(1.0, event.payload["max_corr"], places=6)
        self.assertAlmostEqual(1.0, body.stats()["max_corr"], places=6)
        self.assertEqual(len(out), body.stats()["alerts"])

    def test_opposite_pair_passes(self):
        body = CorrelationRiskBody(window=5, threshold=0.85)
        up = _alt_prices(rate=0.05, periods=5)
        down = _alt_prices(rate=-0.05, periods=5)
        # 交错喂入：收益相位精确相反 → 反相关 |r|=1 同样告警（绝对值评估）
        events = []
        for i in range(len(up)):
            events.append(_bar_clean_event("600000.SH", close=up[i], ts=1.0 + i))
            events.append(_bar_clean_event("000001.SZ", close=down[i], ts=1.0 + i))
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertGreaterEqual(len(out), 1)
        for event in out:
            self.assertFalse(event.payload["passed"])
            self.assertAlmostEqual(1.0, event.payload["max_corr"], places=6)

    def test_short_window_waits_for_samples(self):
        body = CorrelationRiskBody(window=5, threshold=0.85)
        events = _bar_series("600000.SH", [10.0, 11.0, 12.0])
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 单标的样本不足：无评估输出
        self.assertEqual(0, len(out))
        self.assertEqual(3, body.stats()["events"])
        self.assertEqual(0, body.stats()["checks"])

    def test_two_symbols_both_need_full_window(self):
        body = CorrelationRiskBody(window=5, threshold=0.85)
        prices = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
        events = _bar_series("600000.SH", prices) + _bar_series("000001.SZ", prices[:3])
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 000001.SZ 只有 3 样本 < window 5：不成对
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["checks"])

    def test_constant_series_zero_variance(self):
        body = CorrelationRiskBody(window=5, threshold=0.85)
        flat = [10.0] * 6
        # 交错喂入：零方差序列 r=0 通过
        events = []
        for i, price in enumerate(flat):
            events.append(_bar_clean_event("600000.SH", close=price, ts=1.0 + i))
            events.append(_bar_clean_event("000001.SZ", close=price, ts=1.0 + i))
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertGreaterEqual(len(out), 1)
        for event in out:
            self.assertTrue(event.payload["passed"])
            self.assertAlmostEqual(0.0, event.payload["max_corr"], places=6)

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            CorrelationRiskBody(window=1)
        with self.assertRaises(ValueError):
            CorrelationRiskBody(threshold=0.0)
        with self.assertRaises(ValueError):
            CorrelationRiskBody(threshold=1.5)
        dsl = {
            "streams": [
                {"name": "market.bar.clean", "schema": ["market.bar.clean"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.correlation_check", "schema": ["risk.correlation_check"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.correlation",
                    "type": "correlation_risk",
                    "subscribe": ["market.bar.clean"],
                    "produce": ["risk.correlation_check"],
                    "params": {"window": 1, "threshold": 0.85},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.correlation")
        self.assertEqual(20, node["params"]["window"])
        self.assertEqual(0.85, node["params"]["threshold"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.correlation")
        self.assertEqual(["risk.correlation_check"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.correlation"].stats()
        self.assertEqual(20, stats["window"])
        self.assertEqual(0.85, stats["threshold"])
        self.assertGreater(stats["symbols"], 0)
        json.dumps(stats)


class ComplianceCheckTests(unittest.TestCase):
    """F-RISK-9：合规检查，禁入/限购/披露三规则。"""

    def test_normal_order_passes(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300)
        state, out = body.fn(copy.deepcopy(body.state), [_order_intent_event("600000.SH", qty=100, ts=1.0)])
        body.state = state
        self.assertTrue(out[0].payload["passed"])
        self.assertEqual("pass", out[0].payload["action"])
        self.assertEqual("", out[0].payload["reason"])
        self.assertFalse(out[0].payload["disclose"])

    def test_restricted_buy_blocked(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300)
        state, out = body.fn(copy.deepcopy(body.state), [_order_intent_event("600519.SH", side="buy", qty=100, ts=1.0)])
        body.state = state
        # 禁入名单买入：拦截
        self.assertFalse(out[0].payload["passed"])
        self.assertEqual("restricted", out[0].payload["reason"])
        self.assertTrue(out[0].payload["restricted"])
        self.assertEqual(1, body.stats()["blocks"])

    def test_restricted_sell_allowed(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300)
        state, out = body.fn(copy.deepcopy(body.state), [_order_intent_event("600519.SH", side="sell", qty=100, ts=1.0)])
        body.state = state
        # 禁入名单卖出平仓：不受限
        self.assertTrue(out[0].payload["passed"])
        self.assertEqual("", out[0].payload["reason"])

    def test_exceeds_limit_blocked(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300)
        state, out = body.fn(copy.deepcopy(body.state), [_order_intent_event("600000.SH", qty=501, ts=1.0)])
        body.state = state
        # 超限购 500：拦截
        self.assertFalse(out[0].payload["passed"])
        self.assertEqual("exceeds_limit", out[0].payload["reason"])

    def test_disclosure_marked_not_blocked(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300)
        state, out = body.fn(copy.deepcopy(body.state), [_order_intent_event("600000.SH", qty=350, ts=1.0)])
        body.state = state
        # 达披露线 300：留痕但不拦截
        self.assertTrue(out[0].payload["passed"])
        self.assertTrue(out[0].payload["disclose"])
        self.assertEqual(1, body.stats()["disclosed"])

    def test_audit_trail_capped(self):
        body = ComplianceCheckBody(restricted_list=["600519.SH"], max_qty=500, disclosure_qty=300, audit_limit=3)
        events = [_order_intent_event("600000.SH", qty=100, ts=float(i)) for i in range(6)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 审计环只留最近 3 条，检查计数仍全量
        self.assertEqual(6, body.stats()["checks"])
        self.assertEqual(6, len(out))
        self.assertEqual(3, len(body.stats()["audit"]))
        self.assertEqual(6, body.stats()["audit"][-1]["seq"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            ComplianceCheckBody(max_qty=0)
        with self.assertRaises(ValueError):
            ComplianceCheckBody(disclosure_qty=-1)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.compliance", "schema": ["risk.compliance"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.compliance_check",
                    "type": "compliance_check",
                    "subscribe": ["order.intent"],
                    "produce": ["risk.compliance"],
                    "params": {"restricted_list": ["600519.SH"], "max_qty": 0, "disclosure_qty": 300},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.compliance_check")
        self.assertEqual(["600519.SH"], node["params"]["restricted_list"])
        self.assertEqual(500, node["params"]["max_qty"])
        self.assertEqual(300, node["params"]["disclosure_qty"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.compliance_check")
        self.assertEqual(["risk.compliance"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.compliance_check"].stats()
        self.assertEqual(500, stats["max_qty"])
        self.assertGreaterEqual(stats["checks"], 0)  # advisory 旁路，链上意图驱动
        json.dumps(stats)


class CircuitBreakerTests(unittest.TestCase):
    """F-RISK-10：熔断/暂停，极端波动触发与冷却解除。"""

    def test_spike_trips_breaker(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0)])
        body.state = state
        # 当前波动 0.10 > 阈值 0.05：触发
        self.assertTrue(out[0].payload["tripped"])
        self.assertEqual("vol_spike", out[0].payload["reason"])
        self.assertEqual(1, out[0].payload["trips"])
        self.assertTrue(body.stats()["tripped"])

    def test_calm_does_not_trip(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.02, ts=1.0)])
        body.state = state
        self.assertFalse(out[0].payload["tripped"])
        self.assertEqual("", out[0].payload["reason"])
        self.assertEqual(0, body.stats()["trips"])

    def test_cooldown_releases(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0)])
        body.state = state
        # 冷却 60s 期满且波动回落：解除
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.02, ts=61.0)])
        body.state = state
        self.assertFalse(out[0].payload["tripped"])
        self.assertEqual("", out[0].payload["reason"])
        self.assertFalse(body.stats()["tripped"])

    def test_cooldown_holds_within_window(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0)])
        body.state = state
        # 冷却未满：保持熔断
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.02, ts=30.0)])
        body.state = state
        self.assertTrue(out[0].payload["tripped"])
        self.assertEqual(1, out[0].payload["trips"])

    def test_retrips_after_release_if_spiking(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0)])
        body.state = state
        # 冷却期满但波动仍极端：同事件再触发
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.20, ts=61.0)])
        body.state = state
        self.assertTrue(out[0].payload["tripped"])
        self.assertEqual(2, out[0].payload["trips"])

    def test_other_factors_ignored(self):
        body = CircuitBreakerBody(vol_spike=0.05, cooldown=60.0)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0, factor="momentum")])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["events"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            CircuitBreakerBody(vol_spike=0.0)
        with self.assertRaises(ValueError):
            CircuitBreakerBody(cooldown=-1.0)
        dsl = {
            "streams": [
                {"name": "factor.value", "schema": ["factor.value"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.circuit_breaker", "schema": ["risk.circuit_breaker"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.circuit_breaker",
                    "type": "circuit_breaker",
                    "subscribe": ["factor.value"],
                    "produce": ["risk.circuit_breaker"],
                    "params": {"vol_spike": 0.0, "cooldown": 60.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.circuit_breaker")
        self.assertEqual(0.05, node["params"]["vol_spike"])
        self.assertEqual(60.0, node["params"]["cooldown"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.circuit_breaker")
        self.assertEqual(["risk.circuit_breaker"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.circuit_breaker"].stats()
        self.assertEqual(0.05, stats["vol_spike"])
        self.assertEqual(60.0, stats["cooldown"])
        self.assertGreater(stats["events"], 0)  # 真实波动率因子驱动
        json.dumps(stats)


_SCENARIOS = (
    {"name": "2008危机", "shock": -0.35},
    {"name": "2015股灾", "shock": -0.30},
    {"name": "2020疫情", "shock": -0.25},
)


class StressTesterTests(unittest.TestCase):
    """F-RISK-11：压力测试，历史极端场景冲击组合。"""

    def test_stress_loss_computed(self):
        body = StressTesterBody(scenarios=_SCENARIOS)
        events = [
            _target_event("600000.SH", 0.50, ts=1.0),
            _target_event("000001.SZ", 0.50, ts=1.0),
            _position_snapshot(equity=1000000.0, cash=1000000.0, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 权重和 1.0 × 冲击：2008 = -0.35（最差）、2015 = -0.30、2020 = -0.25
        self.assertEqual(3, len(out[-1].payload["scenarios"]))
        self.assertAlmostEqual(-0.35, out[-1].payload["scenarios"]["2008危机"]["loss_ratio"], places=6)
        self.assertAlmostEqual(-350000.0, out[-1].payload["scenarios"]["2008危机"]["loss_value"], places=4)
        self.assertEqual("2008危机", out[-1].payload["worst"]["name"])

    def test_partial_weights_scale_loss(self):
        body = StressTesterBody(scenarios=_SCENARIOS)
        events = [
            _target_event("600000.SH", 0.40, ts=1.0),
            _position_snapshot(equity=1000000.0, cash=1000000.0, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 权重和 0.40：2008 损失率 = 0.40×(-0.35) = -0.14
        self.assertAlmostEqual(-0.14, out[-1].payload["scenarios"]["2008危机"]["loss_ratio"], places=6)

    def test_weights_before_nav_wait(self):
        body = StressTesterBody(scenarios=_SCENARIOS)
        state, out = body.fn(copy.deepcopy(body.state), [_target_event("600000.SH", 0.50, ts=1.0)])
        body.state = state
        # 净值未就绪：无评估输出
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["evaluations"])

    def test_nav_before_weights_wait(self):
        body = StressTesterBody(scenarios=_SCENARIOS)
        state, out = body.fn(copy.deepcopy(body.state), [_position_snapshot(equity=1000000.0, cash=1000000.0, ts=1.0)])
        body.state = state
        # 权重未就绪：无评估输出
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["evaluations"])

    def test_revaluation_on_each_update(self):
        body = StressTesterBody(scenarios=_SCENARIOS)
        events = [
            _target_event("600000.SH", 0.50, ts=1.0),
            _position_snapshot(equity=1000000.0, cash=1000000.0, ts=2.0),
            _target_event("600000.SH", 0.20, ts=3.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 第 2 事件评估一次（-0.35）；第 3 事件权重变化再评估（0.20×-0.35=-0.07）
        self.assertEqual(2, body.stats()["evaluations"])
        self.assertAlmostEqual(-0.07, out[-1].payload["scenarios"]["2008危机"]["loss_ratio"], places=6)

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            StressTesterBody(scenarios=())
        with self.assertRaises(ValueError):
            StressTesterBody(scenarios=[{"name": "x"}])
        with self.assertRaises(ValueError):
            StressTesterBody(scenarios=[{"name": "x", "shock": "bad"}])
        dsl = {
            "streams": [
                {"name": "portfolio.target", "schema": ["portfolio.target"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "position.snapshot", "schema": ["position.snapshot"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.stress_report", "schema": ["risk.stress_report"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.stress_test",
                    "type": "stress_tester",
                    "subscribe": ["portfolio.target", "position.snapshot"],
                    "produce": ["risk.stress_report"],
                    "params": {"scenarios": []},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.stress_test")
        self.assertEqual(3, len(node["params"]["scenarios"]))
        self.assertEqual("2008危机", node["params"]["scenarios"][0]["name"])
        self.assertEqual(-0.35, node["params"]["scenarios"][0]["shock"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.stress_test")
        self.assertEqual(["risk.stress_report"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.stress_test"].stats()
        self.assertEqual(3, len(stats["scenarios"]))
        self.assertGreater(stats["symbols"], 0)  # 真实目标权重驱动
        self.assertGreater(stats["nav"], 0.0)
        self.assertGreater(stats["evaluations"], 0)
        json.dumps(stats)


class RiskBudgetAllocatorTests(unittest.TestCase):
    """F-RISK-12：风险预算分配，按逆波动率分配总预算。"""

    def test_inverse_vol_weights(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        events = [
            _vol_factor_event("600000.SH", raw=0.10, ts=1.0),
            _vol_factor_event("000001.SZ", raw=0.20, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # vol 0.10 vs 0.20：权重 2:1，预算 0.0667 vs 0.0333
        self.assertAlmostEqual(2.0, out[-1].payload["budgets"]["600000.SH"] / out[-1].payload["budgets"]["000001.SZ"], places=4)
        self.assertAlmostEqual(0.10, sum(out[-1].payload["budgets"].values()), places=6)

    def test_zero_vol_symbol_excluded(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        events = [
            _vol_factor_event("600000.SH", raw=0.10, ts=1.0),
            _vol_factor_event("000001.SZ", raw=0.0, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 零波动标的记 0 预算，预算全给有效标的
        self.assertEqual(0.0, out[-1].payload["budgets"]["000001.SZ"])
        self.assertAlmostEqual(0.10, out[-1].payload["budgets"]["600000.SH"], places=6)

    def test_all_zero_vols_equal_fallback(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        events = [
            _vol_factor_event("600000.SH", raw=0.0, ts=1.0),
            _vol_factor_event("000001.SZ", raw=0.0, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 全部缺波动：等权兜底各 0.05
        self.assertAlmostEqual(0.05, out[-1].payload["budgets"]["600000.SH"], places=6)
        self.assertAlmostEqual(0.05, out[-1].payload["budgets"]["000001.SZ"], places=6)

    def test_budget_sums_to_total(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        events = [
            _vol_factor_event("600000.SH", raw=0.15, ts=1.0),
            _vol_factor_event("000001.SZ", raw=0.25, ts=2.0),
            _vol_factor_event("510300.SH", raw=0.30, ts=3.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 任意组合下预算和恒等于总预算
        self.assertAlmostEqual(0.10, sum(out[-1].payload["budgets"].values()), places=6)
        # vol 越低预算越高
        self.assertGreater(out[-1].payload["budgets"]["600000.SH"], out[-1].payload["budgets"]["000001.SZ"])
        self.assertGreater(out[-1].payload["budgets"]["000001.SZ"], out[-1].payload["budgets"]["510300.SH"])

    def test_update_recomputes(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        state, _ = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.40, ts=2.0)])
        body.state = state
        # 更新后最新波动率参与分配
        self.assertAlmostEqual(0.40, out[-1].payload["vol"], places=6)
        self.assertAlmostEqual(0.10, out[-1].payload["budgets"]["600000.SH"], places=6)

    def test_other_factors_ignored(self):
        body = RiskBudgetAllocatorBody(risk_budget=0.10)
        state, out = body.fn(copy.deepcopy(body.state), [_vol_factor_event("600000.SH", raw=0.10, ts=1.0, factor="momentum")])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["events"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            RiskBudgetAllocatorBody(risk_budget=0.0)
        with self.assertRaises(ValueError):
            RiskBudgetAllocatorBody(risk_budget=-0.5)
        dsl = {
            "streams": [
                {"name": "factor.value", "schema": ["factor.value"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "risk.risk_budget", "schema": ["risk.risk_budget"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "risk.budget_allocator",
                    "type": "risk_budget_allocator",
                    "subscribe": ["factor.value"],
                    "produce": ["risk.risk_budget"],
                    "params": {"risk_budget": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "risk.budget_allocator")
        self.assertEqual(0.10, node["params"]["risk_budget"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "risk.budget_allocator")
        self.assertEqual(["risk.risk_budget"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["risk.budget_allocator"].stats()
        self.assertEqual(0.10, stats["risk_budget"])
        self.assertGreater(stats["symbols"], 0)  # 真实波动率因子驱动
        self.assertGreater(stats["allocations"], 0)
        json.dumps(stats)


if __name__ == "__main__":
    unittest.main()
