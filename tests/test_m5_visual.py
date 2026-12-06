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
        # 任务 8（P8-H24）：三视图体入册（91→94）
        self.assertEqual(94, len(active))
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
        """前端固定 4 文件、总行数 ≤24796（任务 20 P2-21 删除检验（doc C
        §5.1:201/§7.4:320）上调 +27：测试面板一键跑同场第 8 行「删除检验」——
        POST /api/definitions/{id}/deletion-check（真删 X→其余仍生成/测试→
        恢复——零回归门；检验完成即 200 报告承 passed，镜像 /test 状态约定；
        失败行 error 或「回归 M/N 项」如实呈现）；八层表删除检验层 runnable
        翻 true（「可跑」徽标自动翻转；union_task=20 交付出处保留机器可读）；
        dsTestRenderResults 扩 deletion 参——套件行后第 8 行沿 ✓/✗ 渲染口径；
        ops.js +27；style.css +0、app.js +0、index.html +0（H25 骨架零改动，
        DOM 全运行时注入）；
        任务 19 P2-20 面板布局（doc D H22:311）上调 +481：
        面板布局控制器（审核项 20——H22 所有面板可折叠/拖拽/停靠；布局按用户
        保存；与既有 5 条「布局：…」图布局命令严格区分命名——「面板」前缀）：
        DOM 运行时注入（骨架 index.html 零改动）——三根「面板分隔条」
        #ds-panel-split-lib/insp/bottom（role=separator＋aria-orientation＋
        aria-label「面板分隔条：左/右/底栏」；pointer 拖拽＋setPointerCapture
        ＋↑↓←→ 键盘微调 16px；拖动中 body.ds-panel-dragging 禁文本选择）＋
        资源库/检查器面板头 .ds-pane-head 运行时包裹 .ds-pane-title（折叠钮
        #ds-panel-fold-lib/insp——H22 折叠口径收窄 24px 竖轨常驻不卸载、用户宽
        保留状态；停靠钮 #ds-panel-dock-lib/insp——data-dock 属性驱动）＋底栏
        .ds-tabs 尾折叠钮 #ds-panel-fold-bottom 与「重置面板布局」钮
        #ds-panel-reset（恢复缺省并立即双写持久化）＋激活标记
        #designer.ds-panel-on；尺寸写 CSS 变量 --ds-lib-w/--ds-insp-w/
        --ds-bottom-h（#designer 上）＋停靠重排 .ds-main 内联网格（列序
        ai｜左停靠面板 splitL canvas splitR｜右停靠面板——按 libDock/inspDock
        四组合重排，data-dock 边框跟随；.ds-main.ds-ai-folded 经 --ds-ai-col
        变量沿用既有 24px 折叠列）＋布局状态八键（三尺寸＋三折叠＋两停靠；
        缺省＝既有 CSS 真值 280/320/240 全展开左/右停靠——全新状态零视觉变化）
        ＋载入链 GET /api/layout → localStorage（键 ds.panelLayout，损坏回落
        缺省）→ 缺省＋变更防抖 400ms 双写（localStorage＋POST /api/layout——
        服务端 artifacts/layout.json 原子持久化，run.py 侧）＋服务端路由
        GET/POST /api/layout（数值夹紧 180-520/200-560/100-520、dock 枚举
        校验非法 400 整单不落盘、未知键宽松跳过 T16 口径、布尔严格；读侧
        损坏 {"layout": null} 客户端回落）——ops.js +355；面板分隔条/面板头/
        折叠竖轨（内容隐藏标题纵排钮竖叠停靠钮隐藏/竖轨内边距收窄覆盖）/
        停靠边框/底栏高变量/splitB 行样式——style.css +126；app.js +0、
        index.html +0（H25 骨架零改动，DOM 全运行时注入）；
        任务 18 P2-19 画布性能·自定工程指标，D-47 更正 上调 +143：
        视口裁剪/虚拟化——画布只渲染可视区卡片＋边：视口外卡片不挂载（列内纵向
        裁剪；剔除段等高占位块 .card-cull 保列高/滚动条稳定；缓冲 CULL_BUFFER
        260 防滚动闪现；估高——已实测卡用实测高（state.cardH 缓存）、未实测卡
        用本列已实测卡均值（同质列即精确——深滚估位零漂移）＋未实测卡在
        [视口, 视口底+3 屏前瞻] 区域内首见先挂载实测（区域实测——DOM 恒有界）；
        卡片语法不变——cardHTML 原样复用；drawLinks elements 表仅含挂载卡→
        只画可视卡之间的边）＋rAF 合帧批量重绘——滚动/resize/数据同步/场模式
        切换多触发源经 requestCanvasRender 合为每帧一次重绘（脏位＋单飞 rAF；
        排空计数 window.__DS_RAF_BATCHED 可断言）＋scrollToCard 剔除卡路径
        （按列内估算纵位 state.cardPos 直滚目标区——审计/定时器/事件链路跳转
        不再对剔除卡静默失跳）——app.js +136；style.css +7（.card-cull 占位块
        规则）；index.html +0、ops.js +0；本帽为自定工程指标（不作为文档达标
        判据，D-47 更正），5000 体压测 FPS 记录见 tools/canvas_stress.py；
        任务 17 P2-18 快照树上调 +114：
        快照差异页签体级 diff 升级按父子路径子树对比（路径表
        dsBottomBodyPathMap——「/」连接父子路径、顶层即 id；差异行带
        data-ds-path 承载全路径，子行嵌套父行 .ds-diff-kids 容器——DOM 结构
        可断言非扁平；新增/移除/变更三段语义与 ds-diff-* 三色行保留）＋运行
        快照树区块（GET /api/snapshot/tree——System.snapshot_tree 装配体表
        ＋body.children 递归建树、内置体如实入树全景；节点行 .ds-tree-row 带
        父子路径 data-ds-path＋分片 sha256 前 8 位——后端值，前端零自算——
        ＋字节数，子节点嵌套 .ds-tree-kids 容器；dsBottomSnapTreeLoad 独立
        拉取、失败红字不阻断体级/六槽对比、过期令牌同 snapSeq）——
        ops.js +69（树拉取/渲染三函数＋diff 分组渲染器＋路径表/diff 重写）；
        style.css +45（.ds-diff-kids 嵌套容器 grid 跨全宽＋.ds-tree-* 行/
        路径/哈希/字节/子容器家族）；index.html +0、app.js +0；
        更早涨幅：任务 15 P2-16 MF-22 表面入口上调 +55：
        生成产物对话框「比对」钮（data-ds-gen-act=verify——POST
        /api/designer/verify-artifact，config.generate.verify_artifact 同一语义
        零重复；篡改产物末字节→比对不一致消息行 ds-msg-bad 标红）＋面板哈希口径
        只取 /api/designer/generate 响应 // hash: 行值（dsGenHashLine 纯行解析、
        前端禁自算——生成/下载消息行由 sha256 字段切 16 改 hash 行值切 16）＋
        红态随新产物重置、开面板持续提示（DS_GEN.bad）——index.html +3（比对钮
        ＋注释改写）；ops.js +45（dsGenVerify/dsGenHashLine/红态管理/点击分发
        接线）；style.css +7（.ds-dialog-msg.ds-msg-bad 红态——取值同
        .lint-pill.err）；更早涨幅：任务 12 P1-12 AI 面板 H17:306 上调 +687：
        左栏常驻可折叠 AI 面板 aside.ds-ai（doc D §3.14:213-223——诚实口径：本系统
        无 LLM，无自由文本自然语言输入框；面板为确定性结构化工具面）——index.html
        +29 净（AI 栏：头行/白名单计数 #ds-ai-count/折叠钮 #ds-ai-fold/确定性注记
        /工具 chips 容器 #ds-ai-tools/工具下拉 #ds-ai-tool/参数 JSON #ds-ai-payload/
        运行行 #ds-ai-run＋#ds-ai-msg/报告区 #ds-ai-report；画布建议卡片浮层
        #ds-ai-suggest——H17:306 一键采纳/拒绝/查看详情）；DS_AI 状态块＋
        DS_AI_TEMPLATES 十一工具参数模板（键名与 doc C §7.1:267-278 签名逐字
        一致）＋dsAiLoad（GET /api/ai/tools 白名单枚举＋调用计数；chips/下拉/
        计数同源）＋dsAiSyncTemplate（切换预填）＋dsAiRun（POST
        /api/ai/tools/{name} raw fetch——404/409/400 错误体如实呈现：白名单外
        名字 404＝五禁①无第 12 工具）＋dsAiRenderResult/dsAiReportHtml（修改
        报告四项 doc C §7.2:293：定义 diff/生成 diff/测试结果/风险标记＋schema
        预检行）＋dsAiSuggestShow/Hide（建议卡片：理由/影响范围/风险）＋
        dsAiAdopt（采纳＝人经 PATCH /api/definitions/{id} adopt.body——
        expectedVersion=baseRev 乐观锁 §7.3③；operator=ai_gateway 审计留痕
        §7.3⑨；成功审查视图联动 dsReviewOpen＋定义库索引刷新）＋dsAiReject
        （拒绝＝弃案清卡零写）＋dsAiDetail（查看详情＝审查视图）＋dsAiFold
        （.ds-main.ds-ai-folded 24px 竖轨；面板常驻不卸载仅收窄）＋dsAiBind
        幂等绑定＋bindButtons 尾 dsAiBind/dsAiLoad 接线——ops.js +353 净；
        .ds-main 三栏→四栏（AI 面板 236px 常驻左栏/资源库 280px/画布 1fr/
        检查器 320px；.ds-main.ds-ai-folded 折叠态 24px 竖轨——标题竖排/
        body 隐藏）＋.ds-ai 家族（头行/计数/折叠钮/确定性注记/chips 圆角/
        标签/表单/运行行/消息/报告区/空态/风险行）＋.ds-ai-suggest 画布浮层
        家族（卡片/头/元行/行/风险/采纳拒绝详情三钮）——style.css +305 净；
        更早涨幅：任务 11 P1-11 审查＋diff＋审计＋协作 H19:308 上调 +985：
        底部面板十→十五页签（+测试/定义diff/生成产物/审计/协作——doc D H19:308
        八类齐全：问题/测试/定义diff/生成产物/定时器堆/快照差异/审计/协作，
        标签逐字）——index.html +39 净（页签五钮＋审查视图对话框 #ds-review-dialog）；
        五新页签实现（测试=GET /api/test/panel 八层表＋定义下拉含 testResults
        回显＋一键跑 POST /api/definitions/{id}/test；定义diff=GET
        /api/definitions/{id}/diff 三块——字段级 ds-diff-badge 新增/删除/变更
        三色＋产物哈希行＋风险标记行（首修订对空基线全字段 added／无风险诚实空
        注记）；生成产物=记录 artifacts.targets sha256 前 16 位＋字节数；
        审计=GET /api/audit?limit=100（count=audit.jsonl 行数、records=最近
        信封 id/kind/operator/ts——AuditBody 唯一写者）；协作=记录 review/
        reviews 留痕史）＋dsBottomDefselHtml 定义下拉共构（库空「（定义库为
        空：先在库面板新建定义）」）＋每页 Run 拉取令牌（testsSeq/defdiffSeq/
        artifactsSeq/auditSeq/collabSeq 过期丢弃旧响应）＋页签激活分支与
        [data-ds-bottom-defsel] change 委托（tests→回读测试结果；defdiff/
        artifacts/collab→直发对应 Run）＋dsBottomSetTab/Render 分发扩展——
        ops.js +681 净；.ds-review-* 家族（三栏栅格/滚动列/风险底色/badge 三
        色/测试汇总/操作行输入/留痕史）＋底部 .ds-bottom-defsel 下拉/
        .ds-diff-row 四栅格/.ds-diff-badge 新增删除变更三色/.ds-diff-old|new/
        .ds-diff-risk/.ds-audit-row 审计时间线行——style.css +265 净；
        审查视图对话框 #ds-review-dialog（H12:301 审查同屏三栏：定义 diff
        字段级＋可评论、生成 diff 产物哈希只读、风险标记高亮——§3.10:179-181；
        测试结果 #ds-review-tests 同屏（H12:301）＋审查留痕史 #ds-review-
        history；操作行四决策 data-ds-review-act=approve/reject/request_
        changes/assign＋指派对象 #ds-review-assignee＋批注 #ds-review-
        comment＋消息行 #ds-review-msg＋定义下拉 #ds-review-defs——
        §3.10:185 批准/拒绝/要求修改/指派；批准≠发布——六态不动，发布仍走
        阶段条·发布）＋DS_REVIEW 状态块（open/busy/defId/diff/record）＋
        dsReviewOpen/Close/Load/LoadDef/Render/Run（POST /api/definitions/
        {id}/review {decision,comment,assignee,operator:reviewer}；成功
        「已落记录（rev N，留痕 rev+1…）」＋定义库刷新）＋阶段条「审查」点击
        dsReviewOpen＋Esc 链独立关闭分支（先于测试面板 Esc 分支）＋关闭钮/
        四动作/下拉 change 容器绑定——index.html 审查对话框计入上述 +39、
        ops.js 计入上述 +681；审计出口 GET /api/audit（run.py audit_view：
        count=行数、limit 夹取 1..500、非法回落 50——不计 ui 行数）；
        更早涨幅：任务 10 P1-10 测试面板 H10 上调 +350：
        测试面板对话框 #ds-test-dialog（ds-dialog-wide、aria-label 测试面板：
        八层表 #ds-test-layers（doc C §5.1 八层——契约/快照/属性/模块/集成/
        回放/生成一致性/删除检验；删除检验行 runnable=false＋任务 20 并集
        union_task=20 机器可读注记）、定义下拉 #ds-test-defs＋一键跑
        data-ds-test-run＋消息行 #ds-test-msg＋结果区 #ds-test-results）＋
        阶段条「测试」点击开面板——index.html +18；DS_TEST 状态块（open/
        busy/panel/defs/defId）＋dsTestLoad/RenderLayers/RenderDefs/Run/
        RenderResults（面板 GET /api/test/panel、定义库缓存复用；一键跑
        POST /api/definitions/{id}/test {operator:tester} 两段式 run_tests：
        tester 只读跑→registry 写回 results.json；结果汇总 ✓/✗＋套件行
        ok/bad＋失败详情四项 输入/期望/实际/diff 逐格渲染——doc D H10:299；
        Esc 链前独立关闭分支＋对话框容器 Esc）——ops.js +200（净）；.ds-test-*
        家族（层表滚动区/待跑层置灰/层徽章/空态提示/结果滚动区/摘要行/套件
        ok-bad 双色/套件错误斜体/失败行序号＋四列网格）——style.css +132；
        任务 9 P1-9 迁移向导三栏+回放测试上调 +484：
        迁移向导对话框 #ds-mig-dialog（ds-dialog-wide：版本行 from 只读/to 输入；
        三栏 旧 schema 只读 #ds-mig-old → 迁移脚本 #ds-mig-steps → 新 schema 起编
        #ds-mig-new；快照样本行 #ds-mig-snap；错误行 data-ds-mig-err；回放测试/
        应用迁移钮与结果区 #ds-mig-result）——index.html +48；DS_MIG 状态块
        （dsMigOpen 绑检查器现行记录预填：旧 schema=state.schema 只读、新 schema
        =旧起编、to=升主版本建议、快照=state.sample；实时校验标红 .ds-mig-bad
        （doc D :133 非法 schema 立即标红）；回放测试=POST /api/designer/
        migration-trial {steps,snapshot} 快照重放验证迁移幂等（回放通过·幂等 ✓/
        ⚠ 幂等失败＋前后对照回显）；应用=迁移脚本先经生命周期管线落库 POST
        /api/definitions/{id}/migrations（kind=write_migration）→记录推进 PATCH
        （两步申报次序）→重开记录重同步＋定义库刷新；记录横幅「迁移向导」入口＋
        检查器委托 mig-open＋Esc 链开合＋三 JSON 框实时校验/容器 Esc）——
        ops.js +295；向导宽对话框/三栏栅格/版本行/快照行/错误行空态隐藏/实时
        标红红边/结果区样式——style.css +141；
        任务 8 P1-8 检查器+3 页上调 +781：
        检查器七页签（+modules 模块开关 M1-M11；data-ds-insp 计数 6→7）＋
        资源库第十区定义库（data-lib-sec 9→10：定义记录索引行（点开=检查器
        切定义记录模式，H2 定义记录表单入口）＋「新建定义」最小骨架 Draft
        def.N 去重）——index.html +12；检查器双绑定管线——fn 节（fn.ref 下拉
        取 GET /api/designer/fixtures 缓存、fn.expr 语法即时校验 POST
        /api/designer/fn-expr 防抖 400ms 徽标三态＋试跑按钮＋试跑样本 state
        会话记忆；画布 body.fn=set_model 管线/记录 definition.fn=PATCH）＋
        模块开关页（M1-M11 勾选网格＋复合体 M1/M2 拒关提示；记录=全量
        modules PATCH/画布=body.modules → set_model）＋定义记录模式（横幅
        id·状态·rev·✕ 关闭；身份页 id 只读/role/version/schemaVersion/
        contract.signature 端口列表 JSON/contract.lifecycle（空=不改防误清）；
        PATCH /api/definitions/{id} 传输别名≡kind=patch_definition 同
        expectedVersion 乐观锁，409 冲突内联红字＋重同步不静默覆盖；画布
        点选/框选/点空白三路径退出记录模式）＋画布身份页 version/
        schemaVersion 输入与提交（清空回落编译期缺省）＋change/input/click
        委托扩展（fn/rec/mod 三组控件、rec-close/fn-try 两动作）——
        ops.js +618；定义库行/新建钮虚线钮、记录横幅＋✕、fn.ref 下拉、
        校验徽标 busy/ok/bad 三态、模块两列勾选网格——style.css +151；
        任务 7 P1-7 顶栏/状态栏上调 +45：
        顶栏模式条七段（doc D :58 逐字——设计 校验 测试 生成 审查 发布
        观测；compile 段撤除，编译产物主按钮保留 data-ds-act="compile"）＋
        状态栏绑定四项 #ds-status-validation/tests/genhash/publish（doc D
        H20:309 校验/测试/生成哈希/发布状态；初始占位「—」，dsStatusRefresh
        取 GET /api/status 回填 text）——index.html +12；dsStatusRefresh 异步
        取数（事件驱动：进设计层/dsPullRender 每次提交后/dsGenRun 成功/阶段
        条「测试」点击）＋阶段条点击落工具（生成→dsGenOpen、发布→dsPubOpen、
        观测→dsObserveToggle R 键同源、测试→dsStatusRefresh）——ops.js +33；
        任务 5.5 UI 纯渲染化上调 +49：
        编辑动作（提交/撤销/重做/建删体/连线/模板/发布确认）全量改 POST
        /api/designer/event {kind,payload}（模型与撤销/重做栈唯一真相移后端
        designer.state，history/future 计数回显「已撤销（历史余 N）」）＋
        dsPullRender/dsRefreshAll 自 GET /api/designer/render 重建画布/检查器/
        问题面板（载入、每次事件后、撤销/重做后）＋dsCommitText 7 处清零
        （dsCommitModel 提交合并 busy 队列、失败 dsPullRender 重同步）＋
        localStorage 仅 ds.recent/ds.fav（不作模型真相）＋window.DS 纯视图键
        （view/sel/space…无 model/nodes/undo/redo）——ops.js +47（净增）；
        六体角色与任务注释——index.html +2；
        更早涨幅：v4.0–v6.0 生成面板上调 +140：
        顶栏「生成产物」钮（data-ds-act=generate）＋#ds-gen-dialog 生成对话框
        （目标二选一 #ds-gen-target：headless-script 无 UI 单文件脚本 /
        execution-plan 编译计划包；生成=POST /api/designer/generate {dsl,
        target} 消息行显示 sha256 前 16 位＋字节数、只读预览 #ds-gen-pre 超
        20k 截断、下载 Blob <name>-<target>.<json|py>）——index.html +15；
        DS_GEN 状态＋dsGenOpen/Close/Msg/Run/Save（dsSyncFromText 优先、
        busy 防重入、失败原样错误）＋dsBindDialogs 三对话框绑定（关闭/生成/
        下载＋容器 Esc）＋模块 Esc 链三开合一＋命令面板第 14 条「生成产物
        （无 UI 脚本/编译计划）」＋顶栏接线——ops.js +101；.ds-gen-pre 只读
        预览样式（等宽深底滚动）——style.css +20；
        界面统一体上调 +9：画板拖动落点同源入账——
        dsDragEnd 卡片分支 uiLedger 收集落点、forEach 后 fire-and-forget POST
        /api/event {stream: ui.command, kind: view.layout, payload.cards}——动态图/
        画板视图状态入引擎统一体（无该流/无界面体 400 静默）——ops.js +9；
        任务 12 观测覆盖层与状态栏与发布操作上调 +764：
        观测叠加三入口同源 dsObserveToggle（R 键/命令面板/观测页签）：开=立即首轮＋
        setInterval 1.5s 单点轮询 /api/telemetry＋/api/lag＋/api/graph 并发（过期
        令牌＋防重入），关=clearInterval＋清画布叠加；卡片徽章=graph cards[].calls
        逐条 received/outputs 求和、lag pool/timer _lag_stats count>0 才渲染、
        cards[].health 仅非 healthy 渲染「健康：状态 ×失败数」、无数据源的体不渲染
        徽章；连线流速=telemetry.backtest.events 每流推送计数差分÷真实间隔（graph
        无每流计数——如实替代）；离开设计层停表清叠加、回层开关仍开续表；卡片/
        连线重建后按缓存重绘徽章与流速——ops.js +504；顶栏 apply/publish/rollback/
        yaml 四钮启用接线（apply 同源 dsPaletteApply、余三钮开对话框）＋状态栏新增
        #ds-status-dirty（● 未保存/已保存，dsPushUndo 置位、保存/应用/发布成功清零）
        与 #ds-status-depth（复合体最大嵌套深度）两段＋#ds-yaml-dialog（to_yaml 导出
        回填/from_yaml confirm 覆盖草稿可撤销）与 #ds-pub-dialog（版本列表 digest 前
        8 位、发布 note/operator＋重构队列入账清空、回滚 confirm 载草稿不自动挂载）
        两对话框，对话框 Esc 链序先于命令面板 Esc——index.html +39；徽章 .ds-badges/
        .ds-cbadge-*、流速 .ds-link-rate、dirty/深度状态段、.ds-dialog 对话框族与
        版本行 .ds-pub-*——style.css +221；
        任务 11b 底部面板后六页签上调 +1038：
        事件字典页签（design.events 行内表格 kind/类别/schema 字段/版本/兼容
        性——新增 kind 查重登记、升版 v＋1 转「需兼容性检查」琥珀徽标、行内
        编辑 change 提交（类别字符串/schema 逗号切分保序去重）、删除 confirm；
        编辑链 dsPushUndo→写回→dsRefreshAll→dsValidate→designMsg）＋流契约
        页签（dsl.streams 每流折叠卡片 schema/key/order/buffer/semantics/
        capacity 行内编辑、capacity 正整数校验、新建流草稿查重（默认
        subject/FIFO/Bounded/Snapshot/64）、删除 confirm 带产出/订阅引用计数、
        DSL 无过滤/delta 基线字段如实注记、contractOpen 展开会话记忆）＋
        定时器堆页签（「只读：不可编辑堆」：DSL 注册对照 POST
        /api/designer/compile timer_registry＋运行堆摘要 GET /api/telemetry
        timers now/entries/log、timerSeq 过期令牌、零编辑控件）＋快照差异页签
        （草稿=designDsl↔运行=GET /api/design 体级 diff（新增/移除/变更
        type/subscribe/produce/params/timers/children）＋六槽 snapshot_slots
        两次编译逐槽摘要比对（编译失败红字注记不阻断体级对比）、snapSeq 过期
        令牌、「刷新对比」钮、一致态注记）＋重构日志页签（GET
        /api/designer/refactor ts 降序记录卡：kind 徽标/UTC 时间/说明/语义
        差异/from→to 摘要前 8 位/回放兼容标记（equivalence 存在才渲染）/
        体流增减计数、refactorSeq 过期令牌、刷新钮）＋观测页签（DS.observe
        关=「按 R 开启观测后显示」占位、开=遥测/滞后/图三接口并发单次拉取
        四格指标汇总＋定时日志尾行 ≤5 行、observeSeq 过期令牌、R 键与命令
        面板同源开关联动 dsBottomObserveRefresh）＋dsValidate 校验后
        events/contracts 页签重建钩＋#ds-bottom-body change 事件委托行内
        编辑提交＋DS_BOTTOM contractOpen/四 Seq 会话态——ops.js +775；
        底部容器注释改九页签由 ops.js 渲染——index.html ±0；事件字典列宽
        微调与行内输入 ds-dic-*、兼容性徽章 ds-badge-*、流契约栅格与日志行
        ds-ctr-*、快照差异三色行 ds-diff-*、重构记录卡 ds-rf-*、观测四格
        ds-obs-*——style.css +263；
        任务 11a 底部面板四页签上调 +665：
        十页签基座 dsBottomSetTab（同页签再点收起、on 类以 DS_BOTTOM.tab 为准）＋
        顶栏「编译产物」按钮启用开页签＋DSL 文本常驻容器 #ds-dsl-pane
        （#design-json 自检查器迁入＋编译并应用/载入运行系统/结果行；载入＝
        confirm 后 GET /api/design 仅回填文本不自动应用）＋底部内容容器
        #ds-bottom-body——index.html +6；DS_BOTTOM 会话态＋dsBottomRender
        分发（问题/表达式两页签实现、其余六页签任务 11b 占位）＋问题页签读
        DS.validate 原始缓存分级渲染（lint rule/level/body/stream/message/fix＋
        designer code/level/body_ids/message＋编译失败行、重新校验钮＋
        dsValidate 展开联动钩）＋行点击 dsFocusBody 画布定位（单选＋连线重绘＋
        视口居中＋.ds-flash 900ms 一次性闪烁）＋表达式控制台页签（表达式/样例
        双栏、试算 POST /api/designer/expression 纯安全求值、样例 JSON 解析
        失败拒发请求、历史 ≤12 条点击回填只刷历史区）＋编译产物页签（counts
        体/流/定时行＋六表折叠 body_table/subscription_table/timer_registry/
        stream_contracts/snapshot_slots/execution_plan、首次前两表默认展开、
        compileSeq 过期令牌、失败红色横幅＋重新编译）＋#ds-bottom-body 静态
        容器事件委托幂等绑定 dsBindBottom＋两处占位文案改写「完整控制台见
        底部·表达式页签」全文清零——ops.js +360；常驻面板/底容器互斥 hidden＋
        240px 面板高＋问题行三色徽章/表达式双栏/编译六表/卡片闪烁动画样式
        ——style.css +299；
        任务 10d 命令面板与多选批量编辑上调 +565：
        命令面板 #ds-palette（搜索框 #ds-palette-q＋列表 #ds-palette-list，初始
        hidden 收起、#designer 层内）＋顶栏 data-ds-act="palette" 按钮启用
        （disabled 移除、计数不变 10）——index.html +7；模块 keydown 增 Ctrl/Cmd+K
        开关分支（画布焦点路径）与「面板打开 Esc 优先关面板（不清选择）」链序（先于
        既有 Esc 清选/收菜单链）＋面板容器键处理（输入框聚焦路径：Ctrl/Cmd+K/Esc
        拦截＋↑↓ 移动高亮＋Enter 执行，stopPropagation 隔离画布键处理）＋DS_PALETTE
        注册表 13 命令（校验＝dsValidate；编译 POST /api/designer/compile 请求键
        dsl→counts.bodies/streams 轻摘要「编译通过 · 体 N · 流 M」；应用 confirm
        「将挂载运行当前设计」→POST /api/designer/apply→「已应用：custom · 体 N」；
        发布/回滚/YAML「完整操作由任务 12 接线」（措辞避占位计数）；布局×5 复用
        dsDispatchLayout 键 1–5；观测开关复用 R 键同文案；保存＝dsCommitText
        #design-json 权威文本刷新＋await dsValidate＋「已同步保存工作台」）＋搜索
        过滤命令名/分组（toLowerCase 不分大小写）＋Enter/点击执行后自动关闭＋幂等
        绑定 dsBindPalette（DS_PALETTE.bound）＋多选批量面板 dsInspBatchHtml
        （标题「已选 N 体」顶层计数＋「含 M 子体」嵌套另计；仅顶层作用嵌套子体跳过
        注记；批量参数键下拉＝各体（目录默认键 ∪ 体已有键）交集（空交集提示）＋值
        JSON 解析失败回落字符串＋只写已含该键的体（hasOwnProperty、应用计数反馈）；
        订阅/产出四钮（加＝跳过已含/缺数组补建、移除＝跳过未含、流名 datalist＝既有
        流）；批量折叠两钮 design.nodes[id].fold；对齐六钮（design.nodes 坐标极值、
        卡片 DOM 尺寸回落 170/120）；分布两钮（按 x/y 排序首尾不动等距线性插值、
        需 ≥3）；每动作恰一次 dsPushUndo→dsRefreshAll→dsValidate 整组一次快照；
        反馈行 DS_INSP.batchMsg（batchSig 换选择集清空））＋点击委托批量分发
        （DS.sel > 1 分支先于单选守卫）——ops.js +470；命令面板浮层/搜索框/列表/
        条目/分组徽章/高亮样式——style.css +88；
        更早涨幅：任务 10c 折叠快照与重构入账上调 +240：
        fold 页签单选填充——折叠展开（与画布双击/身份页同键 design.nodes[id].fold、
        同链 dsInspFoldToggle）＋提升复合体（顶层简单体包一层 composite：<体id>.grp
        命名 dsAllBodyIds 去重、label 继承原体、role=container、folded=true（与
        clean.hotspot 典范同构的折叠容器编译口径；画布展开走视图折叠键）、
        children=[原体原样 id 不变]、dispatch 由子体订阅流 schema kinds 自动派生
        [{child,kinds}]（未声明流回落流名）、timers 迁为 [{child,kind,interval,end_time?}] 迁毕清叶键、
        local_state={}、design.nodes 新复合体=原坐标偏移 -20/-40 原体保坐标）＋
        降合（composite 子体逐个升顶层：id/订阅/产出/params 原样、timers 迁回对应
        子体 timers +=（坏目标跳过）＋叶体仅注册表视图警示、dispatch/local_state
        随体移除、design.nodes 子体=复合体坐标＋级联偏移、复合体四键元数据清理、
        嵌套降合外层悬空 dispatch/timers 引用清理、DS.sel 切首个升顶层子体）＋双向强制重构记录 design.refactors.push({kind,
        from_dsl,to_dsl,note})（前后 JSON 深拷贝快照；ensureDesignMeta 增
        refactors=[] 缺省；发布入账走后端 publish_with_refactors——config/
        designer.py +39、run.py 发布路由换用 +3，不计本行数）＋版本只读行
        （发布/回滚操作由任务 12 前端接线）＋快照视图（composite=local_state
        键值只读清单＋编译产物快照视图见底部面板；简单体=只读提示）＋删除检验
        （身份页/折叠页共用 dsInspDeleteBody，删后自动 dsValidate 一行摘要）＋
        点击分发 promote/demote 接线——ops.js +240；
        更早涨幅：任务 10b 检查器三页签上调 +858：
        State Schema 页：六槽摘要（composite local_state 键按 L/E/C/B/S/V
        分组、键归类镜像 slots.py 两阶段（精确→子串）、每键默认值摘要、简单
        体提示状态由类型定义）＋state_schema/container.local_state_schema
        只读＋composite local_state 键值编辑（增键/删键/改默认值，值按 JSON
        解析、失败回落字符串并提示）＋展示字段 design.display_fields[id]
        复选（卡片 State 行 dsStateSummary 优先读取，空列表回落既有摘要）
        ＋快照 slot 只读（DSL 体节点无快照槽键——六槽为编译产物，视图见底部
        面板）；订阅/产出页：流引用两列（行删✕＋datalist 加行允许新名）
        ＋订阅过滤只读注（DSL subscribe 纯字符串列表——过滤由路由体
        dispatch kinds/subjects 在图内实现）＋复合体并集派生注＋背压参数
        （buffer/capacity 写 dsl.streams，契约影响全部引用方；semantics/
        key/order 只读）＋缺契约一键草稿（subject/FIFO/Bounded/Snapshot/64，
        补齐后按钮组消失）；定时注册页：timers 条目编辑（kind 下拉源＝目录
        timer_kinds、interval 引擎时间单位秒、end_time 空＝无限期、child＝
        children 选项；DSL 仅 composite 编译消费，叶子只读）＋子体拆分预览
        （折叠态＝父体名下代理 <child>::<kind>、展开态＝拆 child timer_specs；
        目标不在 children 标警示）＋next_trigger 只读（/api/telemetry 拉取
        timers.entries/log，无匹配/失败提示应用后于底部定时器堆页签查看）
        ＋过期令牌（DS_INSP.trigSeq 翻页/换体丢弃旧响应）＋渲染后 timer 页
        触发拉取＋提交链统一 dsPushUndo→dsRefreshAll→dsValidate（新增行
        输入不随 change 提交）——ops.js +668；行容器/行钮✕/＋/两列布局/
        六槽分组块/背压契约行/定时条目块（红边警示）/迷你字段标签/警示
        文案样式——style.css +190；
        更早涨幅：任务 10a 检查器与撤销栈上调 +942：
        检查器六页签条 data-ds-insp（身份/角色、State Schema、订阅/产出、
        函数/参数/表达式、定时注册、折叠/版本/快照）＋内容容器 #ds-insp-body
        ＋顶栏撤销/重做按钮启用（data-ds-act 计数不变 10）——index.html +11；
        通用撤销/重做快照栈（DS.undo/DS.redo 栈上限 100、dsSnapshot=
        JSON.stringify({dsl,sel,view}) 深拷贝串、dsPushUndo 变更前压栈＋
        与栈顶去重、dsApplySnapshot 恢复 DSL/选择集/视图并同步开关组、
        dsUndoLast/dsRedo 双栈互移、Ctrl+Z/Y/Shift+Z 快捷键与顶栏按钮）
        ＋28 处 dsPushUndo 接线（dz 表单三键/建体/插子体/连线双分支/删连线/
        环插延迟/布局重排与自由恢复/拖动写回/双击折叠/便签/分组三键/事件/
        流/设计换装）＋检查器框架（dsRenderInspector 事件驱动渲染＋输入
        聚焦跳过、项目级设置：图名版本/视图镜像开关/体流定时统计；身份页：
        id 重命名全图引用同步（bodies/children/dispatch[].child/design 四键
        /DS.sel）＋重名空白红字拒绝、label、类型角色描述只读、容器/纯组织
        徽章、父统一体、折叠开关、颜色 design.colors、备注 design.remarks、
        删除统一体（草稿流无引用级联清契约）；fn 页：TYPE_META params 形状
        逐键表单（布尔/数字/JSON/表达式键文本域＋试算 POST
        /api/designer/expression）、固定签名行 fn(state,events)->
        (state,events)、公式四族只读引用；state/io/timer/fold 页占位；
        多选批量与连线选中提示——ops.js +641；检查器页签条/内容区/字段行/
        参数堆叠/只读槽/徽章/按钮组/危险钮/统计行/提示/小标题/签名行/公式
        族行/红字错误槽/试算按钮与回显样式——style.css +290；
        更早涨幅：任务 9 左侧资源库上调 +1384：
        资源库九区结构（搜索 #ds-lib-search＋失败横幅 #ds-lib-err/重试
        ＋#ds-lib-body：设计树/最近收藏/我的统一体/事件字典/流契约/函数/
        定时 kind/模板库/分组层泳道）＋画布右键类型选择弹层 #ds-lib-menu
        ——index.html +61；目录缓存 dsFetchCatalog（loadDesign 后重拉，
        events/timer_kinds 随当前图）＋最近/收藏 localStorage（ds.recent
        ≤8/ds.fav ≤20、★ 切换）＋12 域类型分组（域头计数、默认收起、
        搜索过滤类型/标签/描述/角色）＋拖拽建体（5px 阈值 ghost、画布
        松开吸附 8 建 <type>.<n> 去重体、订阅产出预填=提示∩当前流、
        params 深拷贝）＋双击插入（选中复合体=子体 父id.类型.n，否则
        视口中心）＋右键菜单全接线（统一体=弹层/事件 design.events 登记
        /流草稿契约 subject·FIFO·Bounded·Snapshot·64/函数只读展开）＋
        模板库（demo/business/real/csv 确认后深拷贝换装 dsAdoptDesign：
        dsRefreshAll＋dsValidate）＋新建空白设计＋分组行改名/删除/新建
        ——ops.js +827；资源库搜索/横幅/九区/域分组/条目/★/只读行/模板
        行/分组行/拖拽 ghost/类型弹层样式＋左栏 260→280px——style.css
        +496；更早涨幅：任务 8 连线系统与布局上调 +985：
        反馈环横幅 #ds-fix-cycle＋连线右键菜单 #ds-edge-menu＋状态栏节点/边
        计数文案——index.html +6；派生连线模型 dsDerivedLinks（produce×
        subscribe 逐对成边、自环、无 producer 订阅不成边）＋连线渲染三层
        （命中层/可见路径/流名标签、同对多边错开、贝塞尔 C 曲线）＋端口契约
        tooltip＋环分类高亮 dsApplyCycleState（非延迟环红虚线＋成员卡描边/
        延迟环琥珀/lint error 加粗）＋拖线建流（out 既有流复用、＋新流端口
        草稿流 ds.draft 前缀、契约 key=subject/FIFO/Bounded/Snapshot/64、
        自动 dsValidate）＋连线点击选中/右键删除（草稿无订阅连带清契约产出）
        ＋一键插延迟统一体 dsFixCycle（delay 体型订阅原流→产出 .delay 草稿
        流、重接环内订阅、非环订阅者不动）＋布局算法 1–5（自由恢复快照/
        层按泳道带/树按父子递归缩进 280/力导向 60 轮斥力弹簧/环形分组簇）
        ＋dsUndoLast 单级撤销（Ctrl+Z）＋快捷键 1–5/R 观测占位/Esc 清选——
        ops.js +853；连线三层与环高亮样式＋环横幅＋边菜单＋.ds-nodes
        pointer-events 事件穿透＋「＋」新流端口——style.css +126；
        更早涨幅：任务 7 无限画布引擎上调 +1137：
        ds-canvas 画布工具组（网格/吸附开关）＋小地图 #ds-minimap＋右键菜单
        #ds-menu＋交互提示文案——index.html +17；DS 状态对象＋design.view 视口
        恢复/写回＋dsBindCanvas 集中幂等绑定＋dsRenderCards 卡片全量重建（标题条/
        端口行/子体折叠 ds-kids/State 摘要/问题角标 ds-issue）＋空白框选 ds-box＋
        空格·中键平移＋滚轮指针锚缩放（0.05–4）＋拖卡 8px 吸附写回 design.nodes＋
        小地图点位/视口矩形/点击跳转＋分组/层/便签最小实现＋状态栏 zoom/pos/sel/
        count 实时——ops.js +770；画布网格背景＋空格 grab/拖动 grabbing 光标＋
        卡片/端口/子体/State 样式＋分组/层/便签/框选/工具组/小地图/菜单样式——
        style.css +350；更早涨幅：任务 6 v2.0 自由设计工作台骨架上调 +356：
        #designer 单页工作台层（ds-top 阶段条/图名版本/主操作、ds-main 三栏、
        ds-bottom 十页签条、ds-status 五段）吸收 dz-* 表单/design-tree/design-json
        ——index.html +57；setMode ds-on 开层＋loadDesign design 键合并列式缺省＋
        validate 最小接线——ops.js +78；body.ds-on 网格布局与层样式——style.css
        +221；更早涨幅：任务 19 场动态数值层上调 +363：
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
        self.assertLessEqual(total, 26124, total)  # 任务 14（P14/H34/D-53 极简性收敛）帽：26035→26124（index.html +43＝五流程对话框转 nav.ds-bottom 内嵌面板——#designer 浮动区五容器（发布/发布向导/设计生成/测试面板/审查）整体迁入 nav.ds-bottom（#ds-bottom-body 之前），class ds-dialog*→ds-pane（id 全保留＝选择器/绑定零破；role dialog→region；hidden 切换语义保留不销毁），五新页签按钮 data-ds-tab（testpanel/review/gen/publish/pubwiz——语义相邻插入），任务 14 内联 <style> 块（.ds-pane 形制对齐 #ds-dsl-pane 先例 240px 内滚、.ds-pane.hidden、.ds-pane textarea 仿 .ds-dialog textarea 继承、.ds-tabs flex-wrap——二十页签窄窗换行全可见 doc D:238，修复不换行时二十按钮 min-content 撑宽 grid 底区把检查器挤出 1280 视口致任务 9 无头 click 超时的回归），「十五→二十页签内容容器」计数注释更新，浮动区 tombstone 注释；.ds-dialog 计数域 7→2（余 #ds-yaml-dialog＋#ds-mig-dialog，spec.md:43 裁定保留）；ops.js +46＝DS_PANES 五键页签→容器映射＋dsBottomApplyTab（DS_BOTTOM.tab 权威派生——五常驻面板/#ds-dsl-pane/#ds-bottom-body 互斥显隐）＋dsBottomShowTab/dsBottomHideTab（直开/条件收起）＋dsBottomSetTab 增五激活分支（首次开走完整入口取数、再切回保留态）＋五 open/close 函数改页签机制（原 box.classList 增删 hidden 收敛于 applyTab；Esc 链/dsBindDialogs/相位与命令面板入口零改）；style.css/app.js +0（spec.md:43 冻结裁定——形制走 index.html 内联））；任务 12（P12/H30/D-12 状态栏前三指示）帽：26015→26035（index.html +7＝footer 状态栏增三徽标 span（ds-status-engine/-timer/-channel——引擎不变/定时器唯一/无第二通道，doc D:74 状态栏七段前三指示，序居任务 7 四项之前；GET /api/status 三顶键 engine_integrity/timer_heap_count/telemetry_single_channel 真算源——引擎基线活算 A:297/活定时器堆数 A:306/遥测自检 A:300；四行注释＋三 span；style.css/app.js +0）；ops.js +13＝dsStatusRefresh 增三标量映射绑定（engine_integrity→「引擎一致/引擎改动！」、timer_heap_count→「定时器 ×N」、telemetry_single_channel→「单通道/通道异常！」；既有四对 .text 绑定数组逐字保留；五行注释）；任务 10（P10/H26/A-18 字面 RenderSnapshot）帽：25998→26015（ops.js +17＝观测页签三接口化——dsBottomObserveRun 第三接口 getJSON("/api/status") 拉 status.render 渲染快照外露面（八键，spec §4-2 终局裁定并入既有聚合无新通道）、dsBottomObserveSummaryHtml(lag, graph, status) 签名扩展＋ds-obs-grid 第 4 格「渲染快照」全字段显示（RenderSnapshot v/rev/体/流/选区/问题/编译/计划流）、dsObserveTick 轮询同加第三源（观测页签展开时复用本轮数据零重拉传三参）；拉取中文案/两→三接口注释同步；index.html/style.css/app.js +0）；任务 9（P9/H25 设计面四视图体）帽：25931→25998（ops.js +67＝底栏四页签数据源改体的视图事件输出通道——定时器堆段 1 改 GET /api/designer/view/timer_view 读 timer_view 体输出 registrations（即时编译对照 postJSON compile 退役、运行堆段 /api/telemetry 保留）；快照差异新增草稿快照差异区块 dsBottomSnapDiffLoad/dsBottomSnapDiffSectionHtml 读 snapshot_diff_view 体输出（既有草稿↔运行对比/快照树/六槽三段保留）；重构日志新增草稿待入账区块 dsBottomRefactorPendingHtml 读 refactor_log_view 体输出（已入账 GET /api/designer/refactor 保留）；表达式控制台历史区改 dsBottomExprViewRun 读 console_view 体输出（前端 DS_BOTTOM.exprHistory 会话史退役、12 条上限后端化 CONSOLE_HISTORY_LIMIT）；:5 头注释/页签注释同步；index.html/style.css/app.js +0）；任务 8（P8-H24 三视图体观测面改线）帽：25896→25931（ops.js +35＝观测面三面板数据源改体的视图事件输出通道——dsObserveTick 丢 telemetry 拼装改 lag＋graph 两接口、流速＝graph.streams[].pushed 每流推送计数差分；dsBottomObserveRun 两接口；dsBottomObserveSummaryHtml(lag, graph) 签名丢 tel——视图事件格（三视图体 M8 逐体 produce 含 view.render 检测＋事件产出计数）替代遥测/定时器格、删定时日志尾行；新增 dsObserveViewBodies 三视图体检测；:5 头注释/块注释/页签注释同步；index.html/style.css/app.js +0）——自定工程指标（不作为文档达标判据，D-47 更正）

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
