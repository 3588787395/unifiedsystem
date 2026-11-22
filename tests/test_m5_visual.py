"""M5 可视化契约测试：图卡片容器标注、快照字节接口、前端资源关键能力、端口标记（§15.6）。"""

from __future__ import annotations

import hashlib
import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System, WorkbenchHandler


def _get(port, path):
    request = urllib.request.Request(
        "http://127.0.0.1:%d%s" % (port, path),
        headers={"Connection": "close"},
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


class TestVisualizationContract(unittest.TestCase):
    """后端为可视化提供的数据契约与前端资源关键能力。"""

    @classmethod
    def setUpClass(cls):
        cls.system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(40):
            cls.system.pump()

    def test_cards_expose_container_annotation(self):
        graph = self.system.graph()
        active = [card for card in graph["cards"] if card["active"]]
        self.assertEqual(91, len(active))
        for card in active:
            self.assertIn("container", card)
            self.assertIn("state_schema", card)
            self.assertIsInstance(card["state_schema"], list)
        annotated = [card for card in active if isinstance(card.get("container"), dict)]
        with_state = [card for card in active if card["state_schema"]]
        self.assertGreaterEqual(len(with_state), 20)
        self.assertTrue(annotated or with_state)
        hotspot = next(card for card in active if card["id"] == "clean.hotspot")
        self.assertIn("routed", hotspot["state_schema"])

    def test_graph_endpoint_includes_state_schema(self):
        graph = self.system.graph()
        for card in graph["cards"]:
            self.assertIn("state_schema", card)

    def test_business_stats_available_for_attention(self):
        graph = self.system.graph()
        with_stats = [card for card in graph["cards"] if card.get("stats")]
        self.assertGreaterEqual(len(with_stats), 15)
        book = next(card for card in graph["cards"] if card["id"] == "position.book")
        self.assertIn("equity", book["stats"])

    def test_time_aligner_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.time_aligner"
        )
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["batches"], 0)
        self.assertGreater(card["stats"]["aligned"], 0)

    def test_bar_adjuster_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.bar_adjuster"
        )
        self.assertTrue(card["active"])
        self.assertEqual("none", card["stats"]["mode"])
        self.assertGreater(card["stats"]["seen"], 0)

    def test_ic_tracker_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "factor.ic_tracker"
        )
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["observations"], 0)
        self.assertEqual({"1", "2", "3"}, set(card["stats"]["decay"]))

    def test_drawdown_ctrl_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "risk.drawdown_ctrl"
        )
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["updates"], 0)
        self.assertIn(card["stats"]["action"], ("watch", "reduce", "clear"))

    def test_market_source_card_channels_and_connection(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "data.market_source"
        )
        self.assertTrue(card["active"])
        self.assertEqual(["bar"], card["stats"]["channels"])
        self.assertEqual("connected", card["stats"]["connection"])
        self.assertGreater(card["stats"]["bars"], 0)

    def test_clock_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clock.source"
        )
        self.assertTrue(card["active"])
        self.assertEqual("backtest", card["stats"]["mode"])
        self.assertGreater(card["stats"]["ticks"], 0)
        self.assertGreater(card["stats"]["last_now"], 0.0)

    def test_factor_normalizer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "factor.normalizer"
        )
        self.assertTrue(card["active"])
        self.assertEqual("zscore", card["stats"]["method"])
        self.assertGreater(card["stats"]["values"], 0)
        self.assertGreater(card["stats"]["last_batch"]["count"], 0)

    def test_portfolio_optimizer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "portfolio.optimizer"
        )
        self.assertTrue(card["active"])
        self.assertEqual("risk_parity", card["stats"]["method"])
        self.assertGreater(card["stats"]["bars"], 0)
        self.assertGreater(card["stats"]["runs"], 0)
        self.assertIn(
            card["stats"]["last_status"],
            ("converged", "max_iter", "insufficient_history", "optimizer_error"),
        )

    def test_missing_value_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.missing_value"
        )
        self.assertTrue(card["active"])
        self.assertEqual("ffill", card["stats"]["strategy"])
        self.assertGreater(card["stats"]["passed"], 0)
        self.assertEqual(0, card["stats"]["filled"])
        self.assertEqual(0, card["stats"]["marked"])
        self.assertEqual(0, card["stats"]["pending"])

    def test_outlier_detector_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.outlier_detector"
        )
        self.assertTrue(card["active"])
        self.assertEqual("mark", card["stats"]["action"])
        self.assertEqual(20, card["stats"]["window"])
        self.assertGreater(card["stats"]["passed"], 0)
        self.assertEqual(0, card["stats"]["alerts"])

    def test_field_normalizer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.field_normalizer"
        )
        self.assertTrue(card["active"])
        self.assertEqual("suffix", card["stats"]["symbol_rule"])
        self.assertGreater(card["stats"]["passed"], 0)
        self.assertEqual(0, card["stats"]["symbols_mapped"])

    def test_deduplicator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.deduplicator"
        )
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["passed"], 0)
        self.assertEqual(0, card["stats"]["dropped"])
        self.assertGreater(card["stats"]["keys"], 0)

    def test_lookahead_checker_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.lookahead_checker"
        )
        self.assertTrue(card["active"])
        self.assertEqual("flag", card["stats"]["action"])
        self.assertGreater(card["stats"]["checked"], 0)
        self.assertEqual(0, card["stats"]["violations"])
        self.assertEqual(0, card["stats"]["alerts"])
        self.assertGreater(card["stats"]["now"], 0)

    def test_survivorship_adjuster_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "clean.survivorship_adjuster"
        )
        self.assertTrue(card["active"])
        self.assertEqual(0, card["stats"]["delisted"])
        self.assertEqual(4, card["stats"]["universe"])  # 合成链 4 标的成分
        self.assertGreater(card["stats"]["views"], 0)

    def test_fundamental_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "data.fundamental_source"
        )
        self.assertTrue(card["active"])
        self.assertEqual(4, card["stats"]["symbols"])
        self.assertEqual(4, card["stats"]["latest_period"])
        self.assertEqual(0, card["stats"]["missing"])  # 全标的已收到数据
        self.assertGreater(card["stats"]["passed"], 0)

    def test_alt_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "data.alt_source")
        self.assertTrue(card["active"])
        self.assertEqual(4, card["stats"]["symbols"])
        self.assertEqual("alt-v1", card["stats"]["version"])
        self.assertEqual(0.8, card["stats"]["confidence"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_macro_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "data.macro_source")
        self.assertTrue(card["active"])
        self.assertEqual(4, card["stats"]["indicators"])
        self.assertEqual(4, card["stats"]["latest"])  # 40 拍后四指标都发布过
        self.assertGreater(card["stats"]["events"], 0)

    def test_corporate_action_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "data.corporate_action_source"
        )
        self.assertTrue(card["active"])
        self.assertEqual(4, card["stats"]["symbols"])
        self.assertGreater(card["stats"]["processed"], 0)  # 40 拍内有生效的公告
        self.assertGreaterEqual(card["stats"]["events"], card["stats"]["processed"])

    def test_index_constituent_source_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(
            item for item in graph["cards"] if item["id"] == "data.index_constituent_source"
        )
        self.assertTrue(card["active"])
        self.assertEqual(4, card["stats"]["symbols"])
        self.assertEqual(16, card["stats"]["period"])
        self.assertGreater(card["stats"]["current"], 0)  # 40 拍后仍有当前成分
        self.assertEqual(4, card["stats"]["history"])  # 四标的进出全记录

    def test_snapshotter_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "data.snapshotter")
        self.assertTrue(card["active"])
        self.assertEqual(5, card["stats"]["sources"])  # 聚合五条数据流
        self.assertGreater(card["stats"]["version"], 0)  # 快照版本随批递增
        self.assertGreaterEqual(card["stats"]["events"], card["stats"]["version"])

    def test_turnover_factor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "factor.turnover")
        self.assertTrue(card["active"])
        self.assertEqual(5, card["stats"]["window"])  # 参数化窗口
        self.assertGreater(card["stats"]["members"], 0)  # 成分内
        self.assertEqual(4, card["stats"]["float_shares"])  # 四标的股本
        self.assertGreater(card["stats"]["events"], 0)

    def test_factor_combiner_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "factor.combiner")
        self.assertTrue(card["active"])
        self.assertEqual(2, card["stats"]["factors"])  # momentum+volatility 权重表
        self.assertGreaterEqual(card["stats"]["events"], 0)  # 攒齐才合成
        self.assertGreater(card["stats"]["passed"], 0)

    def test_liquidity_estimator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "factor.liquidity")
        self.assertTrue(card["active"])
        self.assertEqual(5, card["stats"]["window"])
        self.assertGreater(card["stats"]["symbols"], 0)  # 有前收盘记录的标的
        self.assertEqual(4, card["stats"]["float_shares"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_event_feature_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "feature.event")
        self.assertTrue(card["active"])
        self.assertEqual(12, card["stats"]["history_window"])
        self.assertGreater(card["stats"]["indicators"], 0)  # 宏观指标历史
        self.assertGreater(card["stats"]["events"], 0)

    def test_ml_inference_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "feature.ml_inference")
        self.assertTrue(card["active"])
        self.assertEqual("linear-v1", card["stats"]["version"])  # 版本独立管理
        self.assertEqual(3, card["stats"]["features"])  # composite/sentiment/surprise
        self.assertGreater(card["stats"]["events"], 0)

    def test_ranking_signal_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.ranking")
        self.assertTrue(card["active"])
        self.assertEqual(1, card["stats"]["top_n"])
        self.assertEqual(1, card["stats"]["bottom_n"])
        self.assertGreater(card["stats"]["ranked"], 0)  # 截面排名表
        self.assertGreater(card["stats"]["events"], 0)

    def test_timing_signal_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.timing")
        self.assertTrue(card["active"])
        self.assertEqual(5, card["stats"]["window"])
        self.assertIsNotNone(card["stats"]["latest_pmi"])  # PMI 已发布
        self.assertGreater(card["stats"]["events"], 0)

    def test_event_driven_signal_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.event_driven")
        self.assertTrue(card["active"])
        self.assertEqual(0.3, card["stats"]["sentiment_threshold"])
        self.assertEqual(1.0, card["stats"]["surprise_threshold"])
        self.assertEqual(3.0, card["stats"]["cooldown"])
        self.assertGreater(card["stats"]["tracked"], 0)  # 冷却追踪表
        self.assertGreater(card["stats"]["events"], 0)

    def test_mean_reversion_signal_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.mean_reversion")
        self.assertTrue(card["active"])
        self.assertEqual(10, card["stats"]["window"])
        self.assertEqual(1.5, card["stats"]["entry_z"])
        self.assertGreater(card["stats"]["symbols"], 0)
        self.assertGreater(card["stats"]["events"], 0)

    def test_signal_smoother_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.smoother")
        self.assertTrue(card["active"])
        self.assertEqual(3, card["stats"]["window"])
        self.assertGreater(card["stats"]["tracked"], 0)  # 平滑历史窗口
        self.assertGreater(card["stats"]["events"], 0)

    def test_signal_conflict_resolver_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.conflict_resolver")
        self.assertTrue(card["active"])
        self.assertEqual(2, card["stats"]["sources"])  # ranking+timing 双源
        self.assertGreater(card["stats"]["events"], 0)

    def test_signal_decay_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "signal.decay")
        self.assertTrue(card["active"])
        self.assertEqual(10.0, card["stats"]["half_life"])
        self.assertEqual(0.1, card["stats"]["min_strength"])
        self.assertGreater(card["stats"]["tracked"], 0)  # 信号年龄表
        self.assertGreater(card["stats"]["events"], 0)

    def test_portfolio_constraint_handler_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "portfolio.constraint_handler")
        self.assertTrue(card["active"])
        self.assertEqual(0.15, card["stats"]["max_weight"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_portfolio_rebalance_scheduler_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "portfolio.rebalance_scheduler")
        self.assertTrue(card["active"])
        self.assertEqual(20.0, card["stats"]["interval"])
        self.assertEqual(0.05, card["stats"]["drift_threshold"])
        self.assertGreater(card["stats"]["rebalances"], 0)

    def test_portfolio_cash_manager_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "portfolio.cash_manager")
        self.assertTrue(card["active"])
        self.assertEqual(0.05, card["stats"]["cash_ratio"])
        self.assertEqual(0.95, card["stats"]["invested_ratio"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_portfolio_strategy_allocator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "portfolio.strategy_allocator")
        self.assertTrue(card["active"])
        self.assertEqual("risk_parity", card["stats"]["method"])
        self.assertGreater(card["stats"]["events"], 0)
        self.assertAlmostEqual(1.0, sum(card["stats"]["allocations"].values()), places=5)

    def test_portfolio_target_position_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "portfolio.target_position")
        self.assertTrue(card["active"])
        self.assertEqual(100, card["stats"]["board_lot"])
        self.assertGreater(card["stats"]["nav"], 0.0)

    def test_risk_concentration_limit_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.concentration_limit")
        self.assertTrue(card["active"])
        self.assertEqual(0.30, card["stats"]["hhi_limit"])
        self.assertEqual(2, card["stats"]["top_n"])
        self.assertEqual(0.60, card["stats"]["top_limit"])
        self.assertGreater(card["stats"]["symbols"], 0)

    def test_risk_industry_limit_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.industry_limit")
        self.assertTrue(card["active"])
        self.assertEqual(0.60, card["stats"]["limit"])
        self.assertGreater(card["stats"]["symbols"], 0)
        self.assertGreater(card["stats"]["checks"], 0)

    def test_risk_volatility_targeting_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.volatility_targeting")
        self.assertTrue(card["active"])
        self.assertEqual(0.15, card["stats"]["target_vol"])
        self.assertGreater(card["stats"]["events"], 0)
        self.assertGreater(card["stats"]["scale"], 0.0)

    def test_risk_liquidity_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.liquidity")
        self.assertTrue(card["active"])
        self.assertEqual(0.10, card["stats"]["max_participation"])
        self.assertGreater(card["stats"]["symbols"], 0)

    def test_risk_correlation_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.correlation")
        self.assertTrue(card["active"])
        self.assertEqual(20, card["stats"]["window"])
        self.assertEqual(0.85, card["stats"]["threshold"])
        self.assertGreater(card["stats"]["symbols"], 0)

    def test_risk_compliance_check_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.compliance_check")
        self.assertTrue(card["active"])
        self.assertEqual(500, card["stats"]["max_qty"])
        self.assertEqual(300, card["stats"]["disclosure_qty"])
        self.assertEqual(["600519.SH"], card["stats"]["restricted_list"])

    def test_risk_circuit_breaker_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.circuit_breaker")
        self.assertTrue(card["active"])
        self.assertEqual(0.05, card["stats"]["vol_spike"])
        self.assertEqual(60.0, card["stats"]["cooldown"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_risk_stress_test_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.stress_test")
        self.assertTrue(card["active"])
        self.assertEqual(3, len(card["stats"]["scenarios"]))
        self.assertGreater(card["stats"]["nav"], 0.0)
        self.assertGreater(card["stats"]["evaluations"], 0)

    def test_risk_budget_allocator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "risk.budget_allocator")
        self.assertTrue(card["active"])
        self.assertEqual(0.10, card["stats"]["risk_budget"])
        self.assertGreater(card["stats"]["symbols"], 0)
        self.assertGreater(card["stats"]["allocations"], 0)

    def test_order_splitter_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.splitter")
        self.assertTrue(card["active"])
        self.assertEqual(200, card["stats"]["max_child_qty"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_order_state_tracker_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.state_tracker")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["orders"], 0)
        self.assertGreater(card["stats"]["filled"], 0)

    def test_order_retrier_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.retrier")
        self.assertTrue(card["active"])
        self.assertEqual(3, card["stats"]["max_retries"])
        self.assertEqual(1.0, card["stats"]["backoff_base"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_order_amender_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.amender")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_order_prioritizer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.prioritizer")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["ranked"], 0)
        self.assertGreater(card["stats"]["batches"], 0)

    def test_order_algo_selector_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.algo_selector")
        self.assertTrue(card["active"])
        self.assertEqual(100, card["stats"]["market_max_qty"])
        self.assertEqual(500, card["stats"]["vwap_min_qty"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_order_auditor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "order.auditor")
        self.assertTrue(card["active"])
        self.assertEqual(200, card["stats"]["audit_limit"])
        self.assertGreater(card["stats"]["logged"], 0)

    def test_vwap_executor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.vwap")
        self.assertTrue(card["active"])
        self.assertEqual(20, card["stats"]["profile_window"])
        self.assertGreater(card["stats"]["profiled"], 0)

    def test_twap_executor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.twap")
        self.assertTrue(card["active"])
        self.assertEqual(5, card["stats"]["time_slices"])
        self.assertGreater(card["stats"]["sliced"], 0)

    def test_pov_executor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.pov")
        self.assertTrue(card["active"])
        self.assertEqual(0.10, card["stats"]["participation"])
        self.assertGreater(card["stats"]["sliced"], 0)

    def test_iceberg_executor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.iceberg")
        self.assertTrue(card["active"])
        self.assertEqual(100, card["stats"]["display_qty"])
        self.assertGreater(card["stats"]["sliced"], 0)

    def test_smart_order_router_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.smart_router")
        self.assertTrue(card["active"])
        self.assertEqual(3, card["stats"]["venues"])
        self.assertGreater(card["stats"]["routed"], 0)

    def test_slippage_estimator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.slippage")
        self.assertTrue(card["active"])
        self.assertEqual(20, card["stats"]["window"])
        self.assertGreater(card["stats"]["updates"], 0)

    def test_execution_analyzer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.analyzer")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["analyzed"], 0)

    def test_transaction_cost_model_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "exec.cost_model")
        self.assertTrue(card["active"])
        self.assertEqual(0.0002, card["stats"]["commission_rate"])
        self.assertGreater(card["stats"]["costed"], 0)

    def test_margin_calculator_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "position.margin")
        self.assertTrue(card["active"])
        self.assertEqual(0.5, card["stats"]["margin_rate"])
        self.assertGreater(card["stats"]["snapshots"], 0)

    def test_account_reconciler_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "position.reconciler")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["reconciliations"], 0)

    def test_corporate_action_processor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "position.corporate_action")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["events"], 0)

    def test_multi_account_manager_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "position.multi_account")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["views"], 0)
        self.assertGreaterEqual(card["stats"]["accounts"], 1)

    def test_attribution_analyzer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "perf.attribution")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["runs"], 0)

    def test_tca_analyzer_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "perf.tca")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["trades"], 0)

    def test_realtime_monitor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "perf.monitor")
        self.assertTrue(card["active"])
        self.assertEqual(-0.05, card["stats"]["max_drawdown_threshold"])
        self.assertGreater(card["stats"]["reports"], 0)

    def test_strategy_health_monitor_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "perf.health")
        self.assertTrue(card["active"])
        self.assertGreater(card["stats"]["reports"], 0)
        self.assertIn(card["stats"]["level"], ("healthy", "warning", "critical"))

    def test_metrics_exporter_card_active_with_stats(self):
        graph = self.system.graph()
        card = next(item for item in graph["cards"] if item["id"] == "perf.exporter")
        self.assertTrue(card["active"])
        self.assertEqual(7, card["stats"]["registry"])
        self.assertGreater(card["stats"]["exports"], 0)

    def test_snapshot_endpoint_returns_state_bytes(self):
        body_id = "metrics.performance"
        expected = self.system.store.get(body_id)
        self.assertIsNotNone(expected)
        port = self._start_server()
        try:
            status, payload = _get(port, "/api/snapshot?id=" + body_id)
            self.assertEqual(200, status)
            self.assertEqual(body_id, payload["id"])
            self.assertEqual(len(expected), payload["bytes"])
            self.assertEqual(hashlib.sha256(expected).hexdigest(), payload["digest"])
            self.assertIsInstance(payload["text"], str)
            parsed = json.loads(payload["text"])
            self.assertIn("equity_curve", parsed)
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/snapshot?id=no.such.body")
            self.assertEqual(404, ctx.exception.code)
        finally:
            self._stop_server()

    def test_graph_endpoint_includes_container(self):
        port = self._start_server()
        try:
            status, graph = _get(port, "/api/graph")
            self.assertEqual(200, status)
            for card in graph["cards"]:
                self.assertIn("container", card)
        finally:
            self._stop_server()

    def test_replay_covers_whole_run_with_day_downsample(self):
        """回放按日下采样覆盖全程，并可切到指定交易日的日内细帧。"""
        port = self._start_server()
        try:
            status, payload = _get(port, "/api/replay")
            self.assertEqual(200, status)
            days = payload["days"]
            self.assertGreater(len(days), 0)
            self.assertEqual(len(days), payload["total_days"])
            self.assertEqual(len(days), len(payload["frames"]))
            self.assertEqual(1, days[0]["index"])
            self.assertEqual(days[-1]["index"], days[0]["index"] + len(days) - 1)
            self.assertTrue(all(item["frames"] >= 1 for item in days))
            status, telemetry = _get(port, "/api/telemetry")
            self.assertEqual(len(days), telemetry["replay"]["total_days"])
            target = days[0]
            status, fine = _get(port, "/api/replay?day=" + str(target["index"]))
            self.assertEqual(200, status)
            self.assertGreaterEqual(len(fine["frames"]), 1)
            self.assertIsInstance(payload["stream_names"], list)
            self.assertIsInstance(fine["frames"][0]["streams"], list)
            self.assertEqual(target["index"], fine["day"]["index"])
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                _get(port, "/api/replay?day=99999")
            self.assertEqual(404, ctx.exception.code)
        finally:
            self._stop_server()

    def test_ui_assets_cover_m5_visualization(self):
        app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        page = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        for marker in (
            "card-stats",
            "startParticles",
            "applyVisualFocus",
            "renderLegend",
            "/api/snapshot",
            "attentionFrac",
            "highlightStream",
            "最近路由",
            "recent_routes",
        ):
            self.assertIn(marker, app, marker)
        for marker in ("btn-legend", "btn-help", "btn-motion", 'id="tooltip"', 'id="legend"', 'id="help"'):
            self.assertIn(marker, page, marker)
        for marker in (".card-stats", ".particle", ".tooltip", ".overlay", ".snap-preview",
                       "body.no-motion"):
            self.assertIn(marker, css, marker)

    def test_single_interface_mode_state_machine(self):
        """单界面六模式：一份状态、单一渲染循环、组件配置化、前端收敛基线。"""
        ui = ROOT / "ui"
        page = (ui / "index.html").read_text(encoding="utf-8")
        ops = (ui / "ops.js").read_text(encoding="utf-8")
        app = (ui / "app.js").read_text(encoding="utf-8")
        for mode in ("run", "design", "debug", "replay", "simulate", "present"):
            self.assertIn('data-mode="%s"' % mode, page, mode)
        for marker in ("mode-bar", "replay-bar", "replay-range", "opt-mult"):
            self.assertIn(marker, page, marker)
        for marker in ("OPS.setMode", "paintMode", "captureReplay", "applyReplayIndex",
                       "rebuildReplayHist", "OPS_VIEWS", "CARD_VIZ",
                       "drawLatencyDistribution", "ensureSimulateSource"):
            self.assertIn(marker, ops, marker)
        self.assertIn("window.drawParticles", app)
        self.assertIn("window.drainGraphDirty", app)
        self.assertNotIn("requestAnimationFrame(frame)", app)
        self.assertEqual(2, ops.count("requestAnimationFrame(frame)"))

    def test_caliber_labels_and_click_design_editor(self):
        """回测口径必须显式标注；设计视图增删统一体/连线必须可点击完成。"""
        ui = ROOT / "ui"
        page = (ui / "index.html").read_text(encoding="utf-8")
        ops = (ui / "ops.js").read_text(encoding="utf-8")
        css = (ui / "style.css").read_text(encoding="utf-8")
        for marker in ("rs-caliber", "实时运行 · 未完成", "完整回测 · 已完成",
                       'events["fill.report"]'):
            self.assertIn(marker, ops, marker)
        self.assertIn(".rs-caliber", css)
        for marker in ("dz-id", "dz-in", "btn-dz-body", "dz-src", "dz-stream",
                       "dz-dst", "btn-dz-link", "design-tree"):
            self.assertIn(marker, page, marker)
        for marker in ("addDzBody", "addDzLink", "delDzBody", "renderDesign",
                       "syncDzStreams", "applyDesign"):
            self.assertIn(marker, ops, marker)
        self.assertIn(".dz-tree", css)

    def test_fill_semantics_guard(self):
        """成交笔数只来自撮合统一体；绩效统一体统计的是净值更新次数。"""
        from backtest.runner import run_backtest

        result = run_backtest(iterations=120, seed=7)
        self.assertGreater(result["fills"], 0)
        # 成交笔数必须与真实成交事件数严格一致
        self.assertEqual(result["events"]["fill.report"], result["fills"])

        system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        for _ in range(40):
            system.pump()
        perf = system.engine.body_table.get("metrics.performance")
        self.assertIsNotNone(perf)
        perf_stats = perf.stats()
        # 防回归：绩效统一体不得再暴露名为 fills 的字段
        self.assertNotIn("fills", perf_stats)
        self.assertIn("valuation_updates", perf_stats)
        self.assertGreater(perf_stats["valuation_updates"], 0)
        ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        self.assertNotIn("m.fills", ops)

    def test_frontend_file_and_line_baseline(self):
        """前端固定 4 文件、总行数 ≤11512（任务 19 场动态数值层上调 +363：
        state.field 场层记忆＋computeFieldLayer/applyFieldGlow/applyFieldMode 策略
        模式运行时切换＋粒子场梯度×流出速率调制（V-DYN-02/07）＋tooltip 场值行＋
        图例场动态段＋cardHTML 卡级 --fd-* 变量/field-fold 状态类（app.js +251）；
        field-drift 独立 translate 漂移关键帧＋热点光晕/引力辉光/折叠涌现压缩＋
        画布背景场光＋模式选择器样式（style.css +112）；任务 18 单元 2/4/5 合计上调
        +488：
        单元 2 B 槽绑定表展开＋预展开跳转表（slotBindingsHTML/最近 10 次路由）；
        单元 4 交叉验证/排名变化/形态 D 定时调用/四层十项加速面板＋右下角加速徽标
        （xvalidateHTML/rankChangeHTML/familyDHTML/accelHTML/renderAccelBadge）；
        单元 5 原语调用图标序列＋原语调用标签页＋槽变更高亮（primGlyph/primChipsHTML/
        primCallsHTML/state.slotBytes 槽闪）；任务 18 单元 1 上调 +104：槽变更追踪通道
        slotlog——/api/slotlog＋SixSlotViewer 点击展开＋变更记录行；任务 18 单元 3 上调
        +218：slots.py v1.1 键级 tail/top 预览——L 环形缓冲格子/V 横截面网格/权重饼图
        slotPieHTML（conic-gradient）；更早涨幅：任务 17 合并总览收口上调 +55：FormulaRegistry「全集总览（VU-22）」＋端口族 chip 行＋图例函数族 [A]-[D] 四行——app.js +21、style.css +34；缺口 4 卡片四区合并收口上调 +13；缺口 5 算段函数标签 [A]-[D]＋FunctionTracer 体归因上调 +100；缺口 6 五段流程区＋BodyInspector 五段逐段追踪上调 +286；缺口 3 FunctionTracer 面板＋formulas.* 采样器联动上调 +206；缺口 1 SixSlotViewer＋卡片六槽摘要区上调 +169；缺口 8b 函数族注册表面板 FormulaRegistry 上调 +141；缺口 15 引擎抽象框＋卡片顶部签名＋调用箭头闪烁上调 +120；缺口 10 六族细分标记＋图例细分行＋族注册表 A-I 分组上调 +144；缺口 14 原始边界开关上调 +116；缺口 13 生产调试视图开关上调 +34；缺口 9 匹配矩阵＋EngineLoop 端口匹配列上调 +129；缺口 8 端口族注册表上调 +140；缺口 7 图例五类标记上调 +26；缺口 2 PortInspector 上调 +228；S24 风控审计+I 类联动历史 +436）：新增视图应加配置而非加文件。"""
        files = sorted(path.name for path in (ROOT / "ui").iterdir() if path.is_file())
        self.assertEqual(["app.js", "index.html", "ops.js", "style.css"], files)
        total = sum(len(path.read_text(encoding="utf-8").splitlines())
                    for path in (ROOT / "ui").iterdir() if path.is_file())
        self.assertLessEqual(total, 11512, total)

    def test_port_markers_cover_15_6(self):
        """§15.6 端口可视化：顶入/底出标记、族形状、失败边红虚线 + 错误码、PortMap 面板。"""
        app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
        page = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        # 顶边输入 / 底边输出端口标记；TimerIn 环形、PoolWrite 收敛、PoolRead 发散；
        # 匹配失败边红色虚线 + S/K/M/V → E-PORT-01..04 错误码 tooltip；展开面板 PortMap
        for marker in ("portStrip", "card-ports-", "pm-ring", "pm-converge",
                       "pm-diverge", "link-invalid", "dimRule", "PortMap", "graph.ports"):
            self.assertIn(marker, app, marker)
        for marker in (".pmark", ".pm-ring", ".pm-converge", ".pm-diverge",
                       ".pm-cross", ".link-invalid", ".card-ports-in", ".card-ports-out"):
            self.assertIn(marker, css, marker)
        self.assertIn("端口标记", page)
        # 后端契约：/api/graph 的 ports 视图（158 端口族、逐体 in/out 端口、BUSINESS 零 E-PORT）
        graph = self.system.graph()
        ports = graph["ports"]
        self.assertEqual(158, ports["summary"]["families"])
        self.assertGreaterEqual(ports["summary"]["edges"], 20)
        self.assertEqual(0, ports["summary"]["issues"])
        heartbeat = ports["bodies"]["clock.heartbeat"]
        timer_in = next(p for p in heartbeat["in"] if p["stream"] == "timer.ticks")
        self.assertEqual("TimerIn", timer_in["role"])
        self.assertEqual("Timer", timer_in["family"])
        for body in ports["bodies"].values():
            self.assertIn("in", body)
            self.assertIn("out", body)

    def _start_server(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), WorkbenchHandler)
        self.server.system = self.system
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self.port

    def _stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
