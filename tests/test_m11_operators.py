"""任务 11 算子行为测试：F-ORD 域段 1＋F-EXEC 域段 2（矩阵执行计划 §4.7/§4.8）。

F-ORD-2 OrderSplitterBody：大单按数量上限拆片（余数摊前）。

F-ORD-4 OrderStateTrackerBody：订单状态机 open→partial→filled
（严格不跳级不回退；同 id 重路由视为新生命周期）。

F-ORD-5 OrderRetrierBody：拒单指数退避重试（attempt 递增、
backoff_base×2^(n-1)、超 max_retries 放弃防风暴）。

F-ORD-6 OrderAmenderBody：在途订单上新意图出改单/撤单请求。

F-ORD-7 OrderPrioritizerBody：批内先平仓后开仓同级按量降序。

F-ORD-8 ExecutionAlgoSelectorBody：按量级选 market/twap/vwap。

F-ORD-10 OrderAuditorBody：订单全生命周期事件审计环留痕。

F-EXEC-1 VWAPExecutorBody：按成交量分布拆单（量权窗口、末片
补差守恒）。

F-EXEC-2 TWAPExecutorBody：按时间均匀拆单（余数摊前、等间
隔 ts_offset）。

F-EXEC-3 POVExecutorBody：按市场成交量固定比例参与（bar 驱
动、剩余量封顶）。

F-EXEC-4 IcebergExecutorBody：冰山显示量拆片（隐藏量递减）。

F-EXEC-5 SmartOrderRouterBody：费率+冲击评分选最优交易所。

F-EXEC-6 SlippageEstimatorBody：执行价 vs 决策价方向化滑点滚
动估计。

F-EXEC-7 ExecutionAnalyzerBody：成交率/加权均价/执行落差质量
指标。

F-EXEC-10 TransactionCostModelBody：佣金/价差/冲击/费用显式
分解。

F-POS-5 MarginCalculatorBody：持仓敞口按保证金率折占用与可用。

F-POS-6 AccountReconcilerBody：系统持仓 vs 券商对账单逐标的比
对差异报告。

F-POS-7 CorporateActionProcessorBody：分红/拆股/退市公告调整
持仓与成本。

F-POS-9 MultiAccountManagerBody：多账户汇总视图+分账户敞口视
图。

F-PERF-3 AttributionAnalyzerBody：Brinson 配置/选股/交互三效
应归因。

F-PERF-4 TCAAnalyzerBody：决策价对成交的累计成本 bp 报告。

F-PERF-5 RealtimeMonitorBody：回撤/VaR 阈值越限告警事件。

F-PERF-6 StrategyHealthMonitorBody：回撤/收益折算健康评分与分
级预警。

F-PERF-8 MetricsExporterBody：绩效指标转 Prometheus 外部监控
格式。
"""

from __future__ import annotations

import copy
import json
import math
import unittest

from backtest.runner import build_system
from bodies.business import (
    AccountReconcilerBody,
    AttributionAnalyzerBody,
    CorporateActionProcessorBody,
    ExecutionAlgoSelectorBody,
    ExecutionAnalyzerBody,
    IcebergExecutorBody,
    MarginCalculatorBody,
    MetricsExporterBody,
    MultiAccountManagerBody,
    OrderAmenderBody,
    OrderAuditorBody,
    OrderPrioritizerBody,
    OrderRetrierBody,
    OrderSplitterBody,
    OrderStateTrackerBody,
    POVExecutorBody,
    RealtimeMonitorBody,
    SlippageEstimatorBody,
    SmartOrderRouterBody,
    StrategyHealthMonitorBody,
    TCAAnalyzerBody,
    TransactionCostModelBody,
    TWAPExecutorBody,
    VWAPExecutorBody,
)
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph
from engine.envelope import new_event


def _intent_event(symbol="600000.SH", side="buy", qty=100, close_all=False,
                  price=10.0, weight=0.2, ts=1.0):
    return new_event(
        "Evt",
        "order.intent",
        symbol,
        {
            "id": symbol,
            "side": side,
            "qty": qty,
            "close_all": close_all,
            "target": qty,
            "current": 0,
            "weight": weight,
            "price": price,
            "ts": ts,
        },
        {"body": "order.intent_gen"},
        ts=ts,
    )


def _routed_event(symbol="600000.SH", side="buy", qty=100, price=10.0, ts=1.0):
    return new_event(
        "Evt",
        "order.routed",
        symbol,
        {
            "id": symbol,
            "side": side,
            "qty": qty,
            "close_all": False,
            "price": price,
            "route": "SIM",
            "ts": ts,
        },
        {"body": "order.router"},
        ts=ts,
    )


def _fill_event(symbol="600000.SH", side="buy", qty=100, price=10.0, fee=0.3, ts=2.0):
    return new_event(
        "Evt",
        "fill.report",
        symbol,
        {
            "id": symbol,
            "side": side,
            "qty": qty,
            "close_all": False,
            "price": price,
            "fee": fee,
            "ts": ts,
        },
        {"body": "exec.matcher"},
        ts=ts,
    )


def _state_event(symbol="600000.SH", status="open", filled_qty=0, order_qty=100, ts=1.0):
    return new_event(
        "Evt",
        "order.state",
        symbol,
        {
            "id": symbol,
            "status": status,
            "filled_qty": filled_qty,
            "order_qty": order_qty,
            "as_of": ts,
        },
        {"body": "order.state_tracker"},
        ts=ts,
    )


def _child_event(symbol="600000.SH", side="buy", qty=50, slice_no=1, slices=2, ts=1.0):
    return new_event(
        "Evt",
        "order.child",
        symbol,
        {
            "id": symbol,
            "side": side,
            "qty": qty,
            "parent_id": symbol,
            "slice": slice_no,
            "slices": slices,
            "as_of": ts,
        },
        {"body": "order.splitter"},
        ts=ts,
    )


def _bar_clean_event(symbol="600000.SH", volume=500.0, close=10.0, ts=1.0):
    return new_event(
        "Evt",
        "market.bar.clean",
        symbol,
        {
            "id": symbol,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": volume,
            "ts": ts,
        },
        {"body": "data.bar"},
        ts=ts,
    )


def _position_snapshot_event(subject="position.book", positions=None, cash=1000000.0,
                             equity=1000000.0, realized=0.0, turnover=0.0, ts=1.0):
    return new_event(
        "Evt",
        "position.snapshot",
        subject,
        {
            "cash": cash,
            "positions": dict(positions or {}),
            "equity": equity,
            "realized": realized,
            "turnover": turnover,
            "date": "",
        },
        {"body": "position.book"},
        ts=ts,
    )


def _corporate_action_event(symbol="600000.SH", action="dividend", cash=0.05,
                            ratio=1.0, status="announced", ts=1.0):
    return new_event(
        "Evt",
        "data.corporate_action",
        symbol,
        {
            "id": symbol,
            "action": action,
            "cash": cash,
            "ratio": ratio,
            "status": status,
            "effective_index": 2,
            "as_of": ts,
        },
        {"body": "data.corporate_action_source"},
        ts=ts,
    )


def _metrics_report_event(subject="metrics.performance", equity=1000000.0,
                          net_return=0.0, max_drawdown=0.0, sharpe=0.0,
                          sortino=0.0, var_95=0.0, cvar_95=0.0, turnover=0.0,
                          points=1, ts=1.0):
    return new_event(
        "Evt",
        "metrics.report",
        subject,
        {
            "equity": equity,
            "net_return": net_return,
            "max_drawdown": max_drawdown,
            "sharpe": sharpe,
            "sortino": sortino,
            "var_95": var_95,
            "cvar_95": cvar_95,
            "turnover": turnover,
            "points": points,
        },
        {"body": "metrics.performance"},
        ts=ts,
    )


class OrderSplitterTests(unittest.TestCase):
    """F-ORD-2：订单拆分。"""

    def test_small_order_single_slice(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        # 不超限：单片直出
        self.assertEqual(1, len(out))
        self.assertEqual(100, out[0].payload["qty"])
        self.assertEqual(1, out[0].payload["slice"])
        self.assertEqual(1, out[0].payload["slices"])
        self.assertEqual(0, body.stats()["splits"])

    def test_large_order_split_even(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=450, ts=1.0)])
        body.state = state
        # ceil(450/200)=3 片：150×3
        self.assertEqual(3, len(out))
        self.assertEqual([150, 150, 150], [e.payload["qty"] for e in out])
        self.assertEqual([1, 2, 3], [e.payload["slice"] for e in out])
        self.assertEqual(1, body.stats()["splits"])

    def test_remainder_front_loaded(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=500, ts=1.0)])
        body.state = state
        # ceil(500/200)=3 片：500=166×3+2 → 167/167/166
        self.assertEqual([167, 167, 166], [e.payload["qty"] for e in out])
        self.assertEqual(500, sum(e.payload["qty"] for e in out))

    def test_parent_and_metadata(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(symbol="600519.SH", qty=450, price=20.0, ts=1.0)])
        body.state = state
        for event in out:
            self.assertEqual("600519.SH", event.payload["parent_id"])
            self.assertEqual("buy", event.payload["side"])
            self.assertEqual(20.0, event.payload["price"])

    def test_children_counted(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=450, ts=1.0)])
        body.state = state
        self.assertEqual(3, body.stats()["children"])
        self.assertEqual(1, body.stats()["events"])

    def test_zero_qty_skipped(self):
        body = OrderSplitterBody(max_child_qty=200)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            OrderSplitterBody(max_child_qty=0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "order.child", "schema": ["order.child"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "order.splitter",
                    "type": "order_splitter",
                    "subscribe": ["order.intent"],
                    "produce": ["order.child"],
                    "params": {"max_child_qty": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "order.splitter")
        self.assertEqual(200, node["params"]["max_child_qty"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.splitter")
        self.assertEqual(["order.child"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.splitter"].stats()
        self.assertEqual(200, stats["max_child_qty"])
        self.assertGreater(stats["events"], 0)  # 真实意图单驱动
        json.dumps(stats)


class OrderStateTrackerTests(unittest.TestCase):
    """F-ORD-4：订单状态机。"""

    def test_routed_opens_order(self):
        body = OrderStateTrackerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_routed_event(qty=100, ts=1.0)])
        body.state = state
        self.assertEqual("open", out[0].payload["status"])
        self.assertEqual(0, out[0].payload["filled_qty"])
        self.assertEqual(100, out[0].payload["order_qty"])
        self.assertEqual(1, body.stats()["orders"])

    def test_partial_fill(self):
        body = OrderStateTrackerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_routed_event(qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=60, ts=2.0)])
        body.state = state
        # 60/100：部分成交
        self.assertEqual("partial", out[0].payload["status"])
        self.assertEqual(60, out[0].payload["filled_qty"])

    def test_full_fill_terminal(self):
        body = OrderStateTrackerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_routed_event(qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, ts=2.0)])
        body.state = state
        self.assertEqual("filled", out[0].payload["status"])
        self.assertEqual(1, body.stats()["filled"])

    def test_terminal_ignores_late_fills(self):
        body = OrderStateTrackerBody()
        events = [_routed_event(qty=100, ts=1.0), _fill_event(qty=100, ts=2.0)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 终态后再到回报：不再驱动状态
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=50, ts=3.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(100, body.state["orders"]["600000.SH"]["filled"])
        self.assertEqual("filled", body.state["orders"]["600000.SH"]["status"])

    def test_fill_without_order_ignored(self):
        body = OrderStateTrackerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=50, ts=1.0)])
        body.state = state
        # 无主订单：回报不建状态
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["orders"])

    def test_re_routed_starts_new_lifecycle(self):
        body = OrderStateTrackerBody()
        events = [_routed_event(qty=100, ts=1.0), _fill_event(qty=100, ts=2.0)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 同 id 重新路由：新一轮 open
        state, out = body.fn(copy.deepcopy(body.state), [_routed_event(qty=80, ts=3.0)])
        body.state = state
        self.assertEqual("open", out[0].payload["status"])
        self.assertEqual(80, out[0].payload["order_qty"])

    def test_multi_symbol_independent(self):
        body = OrderStateTrackerBody()
        events = [_routed_event(symbol="600000.SH", qty=100, ts=1.0), _routed_event(symbol="000001.SZ", qty=200, ts=1.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(2, len(out))
        self.assertEqual(2, body.stats()["orders"])

    def test_dsl_params_registered(self):
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.state_tracker")
        self.assertEqual(["order.state"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.state_tracker"].stats()
        self.assertGreater(stats["updates"], 0)  # 真实路由+成交驱动
        self.assertGreater(stats["filled"], 0)
        json.dumps(stats)


class OrderRetrierTests(unittest.TestCase):
    """F-ORD-5：拒单指数退避重试。"""

    def test_first_retry_base_backoff(self):
        body = OrderRetrierBody(max_retries=3, backoff_base=1.0)
        state, out = body.fn(copy.deepcopy(body.state), [_state_event(status="rejected", ts=1.0)])
        body.state = state
        self.assertEqual("retry", out[0].payload["action"])
        self.assertEqual(1, out[0].payload["attempt"])
        self.assertEqual(1.0, out[0].payload["backoff"])
        self.assertEqual(1, body.stats()["retried"])

    def test_backoff_doubles(self):
        body = OrderRetrierBody(max_retries=3, backoff_base=1.0)
        attempts = []
        for i in range(3):
            state, out = body.fn(copy.deepcopy(body.state), [_state_event(status="rejected", ts=float(i + 1))])
            body.state = state
            attempts.append(out[0].payload["backoff"])
        # 指数退避：1→2→4
        self.assertEqual([1.0, 2.0, 4.0], attempts)

    def test_gives_up_after_max(self):
        body = OrderRetrierBody(max_retries=3, backoff_base=1.0)
        for i in range(3):
            state, _ = body.fn(copy.deepcopy(body.state), [_state_event(status="rejected", ts=float(i + 1))])
            body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_state_event(status="rejected", ts=4.0)])
        body.state = state
        # 第 4 次超上限：放弃
        self.assertEqual("give_up", out[0].payload["action"])
        self.assertEqual(4, out[0].payload["attempt"])
        self.assertEqual(1, body.stats()["gave_up"])

    def test_non_rejected_only_counted(self):
        body = OrderRetrierBody(max_retries=3, backoff_base=1.0)
        events = [_state_event(status="open", ts=1.0), _state_event(status="filled", ts=2.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 非拒单状态：过目计数但不重试
        self.assertEqual(0, len(out))
        self.assertEqual(2, body.stats()["events"])
        self.assertEqual(0, body.stats()["retried"])

    def test_symbols_independent(self):
        body = OrderRetrierBody(max_retries=1, backoff_base=1.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_state_event(symbol="600000.SH", status="rejected", ts=1.0)])
        body.state = state
        # 另一标的首次拒单仍重试（计数独立）
        state, out = body.fn(copy.deepcopy(body.state), [_state_event(symbol="000001.SZ", status="rejected", ts=2.0)])
        body.state = state
        self.assertEqual("retry", out[0].payload["action"])
        self.assertEqual(1, out[0].payload["attempt"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            OrderRetrierBody(max_retries=0)
        with self.assertRaises(ValueError):
            OrderRetrierBody(backoff_base=0.0)
        dsl = {
            "streams": [
                {"name": "order.state", "schema": ["order.state"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "order.retry", "schema": ["order.retry"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "order.retrier",
                    "type": "order_retrier",
                    "subscribe": ["order.state"],
                    "produce": ["order.retry"],
                    "params": {"max_retries": 0, "backoff_base": 1.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "order.retrier")
        self.assertEqual(3, node["params"]["max_retries"])
        self.assertEqual(1.0, node["params"]["backoff_base"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.retrier")
        self.assertEqual(["order.retry"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.retrier"].stats()
        self.assertEqual(3, stats["max_retries"])
        self.assertEqual(1.0, stats["backoff_base"])
        self.assertGreater(stats["events"], 0)  # 状态流驱动；模拟链无拒单源
        json.dumps(stats)


class OrderAmenderTests(unittest.TestCase):
    """F-ORD-6：在途订单改单/撤单。"""

    def test_amend_updates_remaining(self):
        body = OrderAmenderBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_state_event(status="open", filled_qty=0, order_qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="buy", qty=150, ts=2.0)])
        body.state = state
        # 在途同向新意图：改单 100→150
        self.assertEqual("amend", out[0].payload["action"])
        self.assertEqual(100, out[0].payload["from_qty"])
        self.assertEqual(150, out[0].payload["to_qty"])
        self.assertEqual(1, body.stats()["amends"])

    def test_cancel_on_close_all(self):
        body = OrderAmenderBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_state_event(status="open", filled_qty=0, order_qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="sell", qty=0, close_all=True, ts=2.0)])
        body.state = state
        # 清仓意图：撤单
        self.assertEqual("cancel", out[0].payload["action"])
        self.assertEqual(1, body.stats()["cancels"])
        self.assertEqual(0, body.stats()["pending"])

    def test_cancel_on_side_flip(self):
        body = OrderAmenderBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_state_event(status="open", filled_qty=0, order_qty=100, ts=1.0)])
        body.state = state
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(side="buy", qty=120, ts=2.0)])
        body.state = state
        # 在途已记 buy：反向 sell 意图撤单
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="sell", qty=80, ts=3.0)])
        body.state = state
        self.assertEqual("cancel", out[0].payload["action"])

    def test_no_pending_no_action(self):
        body = OrderAmenderBody()
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="buy", qty=100, ts=1.0)])
        body.state = state
        # 无在途：意图非改单对象
        self.assertEqual(0, len(out))

    def test_filled_clears_pending(self):
        body = OrderAmenderBody()
        events = [_state_event(status="open", order_qty=100, ts=1.0), _state_event(status="filled", filled_qty=100, order_qty=100, ts=2.0)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 终态清除在途
        self.assertEqual(0, body.stats()["pending"])
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="buy", qty=50, ts=3.0)])
        body.state = state
        self.assertEqual(0, len(out))

    def test_partial_state_keeps_remaining(self):
        body = OrderAmenderBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_state_event(status="partial", filled_qty=40, order_qty=100, ts=1.0)])
        body.state = state
        # 部分成交：在途剩余 60
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(side="buy", qty=80, ts=2.0)])
        body.state = state
        self.assertEqual(60, out[0].payload["from_qty"])

    def test_dsl_params_registered(self):
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.amender")
        self.assertEqual(["order.amend"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.amender"].stats()
        self.assertGreater(stats["events"], 0)  # 状态+意图流驱动
        json.dumps(stats)


class OrderPrioritizerTests(unittest.TestCase):
    """F-ORD-7：订单优先级排序。"""

    def test_close_all_first(self):
        body = OrderPrioritizerBody()
        events = [
            _intent_event(symbol="600000.SH", side="buy", qty=100, ts=1.0),
            _intent_event(symbol="000001.SZ", side="sell", qty=0, close_all=True, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 平仓最优先
        self.assertEqual("000001.SZ", out[0].payload["id"])
        self.assertEqual(0, out[0].payload["priority"])
        self.assertEqual(1, out[0].payload["rank"])

    def test_sell_before_buy(self):
        body = OrderPrioritizerBody()
        events = [
            _intent_event(symbol="600000.SH", side="buy", qty=100, ts=1.0),
            _intent_event(symbol="000001.SZ", side="sell", qty=50, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 先平仓后开仓
        self.assertEqual("000001.SZ", out[0].payload["id"])
        self.assertEqual(1, out[0].payload["priority"])

    def test_same_priority_qty_desc(self):
        body = OrderPrioritizerBody()
        events = [
            _intent_event(symbol="600000.SH", side="buy", qty=80, ts=1.0),
            _intent_event(symbol="000001.SZ", side="buy", qty=200, ts=1.0),
            _intent_event(symbol="510300.SH", side="buy", qty=120, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 同级按量降序：200→120→80
        self.assertEqual(["000001.SZ", "510300.SH", "600000.SH"], [e.payload["id"] for e in out])

    def test_ranks_batch_local(self):
        body = OrderPrioritizerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        # 第二批重新从 rank 1 计
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(symbol="000001.SZ", qty=50, ts=2.0)])
        body.state = state
        self.assertEqual(1, out[0].payload["rank"])
        self.assertEqual(2, body.stats()["batches"])

    def test_empty_batch_no_output(self):
        body = OrderPrioritizerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=10, ts=1.0)])
        body.state = state
        # 非意图事件：整批空
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["batches"])

    def test_output_closes_round_trip(self):
        body = OrderPrioritizerBody()
        events = [_intent_event(side="sell", qty=50, ts=1.0), _intent_event(side="buy", qty=100, ts=1.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        for event in out:
            self.assertEqual("order.prioritized", event.kind)
            self.assertIn("rank", event.payload)

    def test_dsl_params_registered(self):
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.prioritizer")
        self.assertEqual(["order.prioritized"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.prioritizer"].stats()
        self.assertGreater(stats["ranked"], 0)
        self.assertGreater(stats["batches"], 0)
        json.dumps(stats)


class ExecutionAlgoSelectorTests(unittest.TestCase):
    """F-ORD-8：执行算法选择。"""

    def test_small_qty_market(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=80, ts=1.0)])
        body.state = state
        self.assertEqual("market", out[0].payload["algo"])

    def test_large_qty_vwap(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=800, ts=1.0)])
        body.state = state
        self.assertEqual("vwap", out[0].payload["algo"])

    def test_mid_qty_twap(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=300, ts=1.0)])
        body.state = state
        self.assertEqual("twap", out[0].payload["algo"])

    def test_boundaries(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        events = [_intent_event(symbol="600000.SH", qty=100, ts=1.0), _intent_event(symbol="000001.SZ", qty=500, ts=1.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 边界含等号：qty==100→market；qty==500→vwap
        self.assertEqual("market", out[0].payload["algo"])
        self.assertEqual("vwap", out[1].payload["algo"])

    def test_algo_counts_tracked(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        events = [
            _intent_event(symbol="600000.SH", qty=50, ts=1.0),
            _intent_event(symbol="000001.SZ", qty=300, ts=1.0),
            _intent_event(symbol="510300.SH", qty=600, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        counts = body.stats()["algo_counts"]
        self.assertEqual({"market": 1, "twap": 1, "vwap": 1}, counts)

    def test_zero_qty_skipped(self):
        body = ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=500)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            ExecutionAlgoSelectorBody(market_max_qty=0)
        with self.assertRaises(ValueError):
            ExecutionAlgoSelectorBody(market_max_qty=100, vwap_min_qty=100)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "order.algo", "schema": ["order.algo"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "order.algo_selector",
                    "type": "execution_algo_selector",
                    "subscribe": ["order.intent"],
                    "produce": ["order.algo"],
                    "params": {"market_max_qty": 500, "vwap_min_qty": 100},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "order.algo_selector")
        self.assertEqual(100, node["params"]["market_max_qty"])
        self.assertEqual(500, node["params"]["vwap_min_qty"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.algo_selector")
        self.assertEqual(["order.algo"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.algo_selector"].stats()
        self.assertEqual(100, stats["market_max_qty"])
        self.assertEqual(500, stats["vwap_min_qty"])
        self.assertGreater(stats["events"], 0)  # 真实意图单驱动
        json.dumps(stats)


class OrderAuditorTests(unittest.TestCase):
    """F-ORD-10：订单全生命周期审计。"""

    def test_logs_each_kind(self):
        body = OrderAuditorBody(audit_limit=200)
        events = [
            _intent_event(qty=100, ts=1.0),
            _child_event(qty=50, ts=1.5),
            _routed_event(qty=100, ts=2.0),
            _state_event(status="open", order_qty=100, ts=2.5),
            _fill_event(qty=100, ts=3.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 全链路五类各留一条
        self.assertEqual(5, len(out))
        kinds = [e.payload["kind"] for e in out]
        self.assertEqual(["order.intent", "order.child", "order.routed", "order.state", "fill.report"], kinds)

    def test_seq_monotonic(self):
        body = OrderAuditorBody(audit_limit=200)
        events = [_intent_event(qty=100, ts=1.0), _routed_event(qty=100, ts=2.0), _fill_event(qty=100, ts=3.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual([1, 2, 3], [e.payload["seq"] for e in out])

    def test_audit_ring_capped(self):
        body = OrderAuditorBody(audit_limit=5)
        events = [_intent_event(symbol="600000.SH", qty=100, ts=float(i)) for i in range(8)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 环只留最近 5 条，logged 仍全量
        self.assertEqual(8, len(out))
        self.assertEqual(8, body.stats()["logged"])
        self.assertEqual(5, len(body.stats()["audit"]))
        self.assertEqual(8, body.stats()["audit"][-1]["seq"])

    def test_by_kind_counts(self):
        body = OrderAuditorBody(audit_limit=200)
        events = [_intent_event(qty=100, ts=1.0), _intent_event(symbol="000001.SZ", qty=50, ts=2.0), _fill_event(qty=100, ts=3.0)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        counts = body.stats()["by_kind"]
        self.assertEqual(2, counts["order.intent"])
        self.assertEqual(1, counts["fill.report"])

    def test_unrelated_kinds_ignored(self):
        body = OrderAuditorBody(audit_limit=200)
        state, out = body.fn(copy.deepcopy(body.state), [_state_event(status="open", ts=1.0), _child_event(qty=50, ts=1.5)])
        body.state = state
        # 订阅流全部相关；此处仅验证两流都记录
        self.assertEqual(2, len(out))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            OrderAuditorBody(audit_limit=0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "order.audit", "schema": ["order.audit"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "order.auditor",
                    "type": "order_auditor",
                    "subscribe": ["order.intent"],
                    "produce": ["order.audit"],
                    "params": {"audit_limit": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "order.auditor")
        self.assertEqual(200, node["params"]["audit_limit"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "order.auditor")
        self.assertEqual(["order.audit"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["order.auditor"].stats()
        self.assertEqual(200, stats["audit_limit"])
        self.assertGreater(stats["logged"], 0)  # 真实全链路事件驱动
        json.dumps(stats)


class VWAPExecutorTests(unittest.TestCase):
    """F-EXEC-1：按成交量分布拆单。"""

    def test_even_slices_without_profile(self):
        body = VWAPExecutorBody(slices=4)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=600, ts=1.0)])
        body.state = state
        # 无量分布：均权 0.25×4，每片 150
        self.assertEqual(4, len(out))
        self.assertEqual([150, 150, 150, 150], [e.payload["qty"] for e in out])
        self.assertAlmostEqual(0.25, out[0].payload["weight"], places=6)
        self.assertEqual(600, sum(e.payload["qty"] for e in out))

    def test_volume_profile_weights(self):
        body = VWAPExecutorBody(slices=2)
        events = [_bar_clean_event(volume=100.0, ts=1.0), _bar_clean_event(volume=300.0, ts=1.5)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=800, ts=2.0)])
        body.state = state
        # 量权 100:300 = 0.25:0.75 → 200/600
        self.assertEqual(2, len(out))
        self.assertEqual([200, 600], [e.payload["qty"] for e in out])
        self.assertAlmostEqual(0.25, out[0].payload["weight"], places=6)

    def test_profile_window_capped(self):
        body = VWAPExecutorBody(profile_window=3, slices=2)
        events = [_bar_clean_event(volume=float(v), ts=float(i)) for i, v in enumerate([1.0, 2.0, 3.0, 4.0, 5.0])]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 窗口只留最近 3 根
        self.assertEqual([3.0, 4.0, 5.0], body.state["volume_profile"]["600000.SH"])

    def test_sum_conserved_with_remainder(self):
        body = VWAPExecutorBody(slices=4)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=610, ts=1.0)])
        body.state = state
        # 均权 int(610×0.25)=152×3，末片补差 610-456=154
        self.assertEqual([152, 152, 152, 154], [e.payload["qty"] for e in out])
        self.assertEqual(610, sum(e.payload["qty"] for e in out))

    def test_zero_qty_skipped(self):
        body = VWAPExecutorBody(slices=4)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["sliced"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            VWAPExecutorBody(slices=1)
        with self.assertRaises(ValueError):
            VWAPExecutorBody(profile_window=0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.vwap_slice", "schema": ["exec.vwap_slice"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.vwap",
                    "type": "vwap_executor",
                    "subscribe": ["order.intent"],
                    "produce": ["exec.vwap_slice"],
                    "params": {"slices": 1},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.vwap")
        self.assertEqual(20, node["params"]["profile_window"])
        self.assertEqual(6, node["params"]["slices"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.vwap")
        self.assertEqual(["exec.vwap_slice"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.vwap"].stats()
        self.assertEqual(20, stats["profile_window"])
        self.assertEqual(6, stats["slices"])
        self.assertGreater(stats["profiled"], 0)  # 真实 bar 量分布驱动
        self.assertGreater(stats["sliced"], 0)
        json.dumps(stats)


class TWAPExecutorTests(unittest.TestCase):
    """F-EXEC-2：按时间均匀拆单。"""

    def test_even_split(self):
        body = TWAPExecutorBody(time_slices=5, interval=1.2)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=600, ts=1.0)])
        body.state = state
        self.assertEqual(5, len(out))
        self.assertEqual([120] * 5, [e.payload["qty"] for e in out])
        self.assertEqual([1, 2, 3, 4, 5], [e.payload["slice"] for e in out])

    def test_remainder_front_loaded(self):
        body = TWAPExecutorBody(time_slices=5, interval=1.2)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=612, ts=1.0)])
        body.state = state
        # 612 = 123×2 + 122×3（余数摊前）
        self.assertEqual([123, 123, 122, 122, 122], [e.payload["qty"] for e in out])
        self.assertEqual(612, sum(e.payload["qty"] for e in out))

    def test_ts_offsets(self):
        body = TWAPExecutorBody(time_slices=5, interval=1.2)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=600, ts=1.0)])
        body.state = state
        self.assertEqual([0.0, 1.2, 2.4, 3.6, 4.8], [e.payload["ts_offset"] for e in out])

    def test_zero_qty_skipped(self):
        body = TWAPExecutorBody(time_slices=5, interval=1.2)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["sliced"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            TWAPExecutorBody(time_slices=1)
        with self.assertRaises(ValueError):
            TWAPExecutorBody(interval=0.0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.twap_slice", "schema": ["exec.twap_slice"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.twap",
                    "type": "twap_executor",
                    "subscribe": ["order.intent"],
                    "produce": ["exec.twap_slice"],
                    "params": {"time_slices": 1},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.twap")
        self.assertEqual(5, node["params"]["time_slices"])
        self.assertEqual(1.2, node["params"]["interval"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.twap")
        self.assertEqual(["exec.twap_slice"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.twap"].stats()
        self.assertEqual(5, stats["time_slices"])
        self.assertGreater(stats["sliced"], 0)
        json.dumps(stats)


class POVExecutorTests(unittest.TestCase):
    """F-EXEC-3：按市场成交量固定比例参与。"""

    def test_intent_activates_no_output(self):
        body = POVExecutorBody(participation=0.10)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        # 建在途参与单，等 bar 驱动
        self.assertEqual(0, len(out))
        self.assertEqual(1, body.stats()["active"])
        self.assertEqual(100, body.state["active"]["600000.SH"]["remaining"])

    def test_bar_drives_slice(self):
        body = POVExecutorBody(participation=0.10)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_bar_clean_event(volume=500.0, ts=2.0)])
        body.state = state
        # min(100, 500×0.1=50) = 50
        self.assertEqual(1, len(out))
        self.assertEqual(50, out[0].payload["qty"])
        self.assertEqual(0.1, out[0].payload["participation"])
        self.assertEqual(50, out[0].payload["remaining"])
        self.assertEqual(1, body.stats()["active"])

    def test_participation_caps_to_remaining(self):
        body = POVExecutorBody(participation=0.10)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=30, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_bar_clean_event(volume=500.0, ts=2.0)])
        body.state = state
        # min(30, 50) = 30 → 一次性完成
        self.assertEqual(1, len(out))
        self.assertEqual(30, out[0].payload["qty"])
        self.assertEqual(0, out[0].payload["remaining"])
        self.assertEqual(0, body.stats()["active"])

    def test_completes_when_exhausted(self):
        body = POVExecutorBody(participation=0.10)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        total = 0
        for step in range(2):
            state, out = body.fn(copy.deepcopy(body.state), [_bar_clean_event(volume=500.0, ts=2.0 + step)])
            body.state = state
            total += sum(e.payload["qty"] for e in out)
        # 两根 bar 各 50，恰好完成
        self.assertEqual(100, total)
        self.assertEqual(0, body.stats()["active"])
        self.assertEqual(2, body.stats()["sliced"])

    def test_no_active_ignores_bar(self):
        body = POVExecutorBody(participation=0.10)
        state, out = body.fn(copy.deepcopy(body.state), [_bar_clean_event(volume=500.0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["sliced"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            POVExecutorBody(participation=0.0)
        with self.assertRaises(ValueError):
            POVExecutorBody(participation=1.5)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.pov_slice", "schema": ["exec.pov_slice"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.pov",
                    "type": "pov_executor",
                    "subscribe": ["order.intent"],
                    "produce": ["exec.pov_slice"],
                    "params": {"participation": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.pov")
        self.assertEqual(0.10, node["params"]["participation"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.pov")
        self.assertEqual(["exec.pov_slice"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.pov"].stats()
        self.assertEqual(0.10, stats["participation"])
        self.assertGreater(stats["sliced"], 0)  # 真实 bar 驱动参与片
        json.dumps(stats)


class IcebergExecutorTests(unittest.TestCase):
    """F-EXEC-4：冰山显示量拆片。"""

    def test_display_qty_slices(self):
        body = IcebergExecutorBody(display_qty=100)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=300, ts=1.0)])
        body.state = state
        self.assertEqual(3, len(out))
        self.assertEqual([100, 100, 100], [e.payload["qty"] for e in out])
        self.assertEqual(3, out[-1].payload["slices"])

    def test_remainder_piece(self):
        body = IcebergExecutorBody(display_qty=100)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=250, ts=1.0)])
        body.state = state
        self.assertEqual([100, 100, 50], [e.payload["qty"] for e in out])
        self.assertEqual(50, out[-1].payload["qty"])
        self.assertEqual(0, out[-1].payload["hidden_qty"])

    def test_hidden_qty_declines(self):
        body = IcebergExecutorBody(display_qty=100)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=300, ts=1.0)])
        body.state = state
        # 每片后隐藏量递减到 0
        self.assertEqual([200, 100, 0], [e.payload["hidden_qty"] for e in out])
        self.assertEqual(300, body.stats()["displayed"])  # 累计显示 300

    def test_zero_qty_skipped(self):
        body = IcebergExecutorBody(display_qty=100)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["sliced"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            IcebergExecutorBody(display_qty=0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.iceberg_slice", "schema": ["exec.iceberg_slice"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.iceberg",
                    "type": "iceberg_executor",
                    "subscribe": ["order.intent"],
                    "produce": ["exec.iceberg_slice"],
                    "params": {"display_qty": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.iceberg")
        self.assertEqual(100, node["params"]["display_qty"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.iceberg")
        self.assertEqual(["exec.iceberg_slice"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.iceberg"].stats()
        self.assertEqual(100, stats["display_qty"])
        self.assertGreater(stats["sliced"], 0)
        json.dumps(stats)


class SmartOrderRouterTests(unittest.TestCase):
    """F-EXEC-5：费率+冲击评分选最优交易所。"""

    def test_picks_lowest_score(self):
        body = SmartOrderRouterBody()
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=1000, ts=1.0)])
        body.state = state
        # SIM: 0.0003+0.5×1000/5000=0.1003 最低（冲击主导）
        self.assertEqual(1, len(out))
        self.assertEqual("SIM", out[0].payload["venue"])
        self.assertAlmostEqual(0.1003, out[0].payload["score"], places=6)

    def test_small_order_low_fee_venue(self):
        body = SmartOrderRouterBody()
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=1, ts=1.0)])
        body.state = state
        # 小单冲击可忽略：XSHG 费率 0.0002 最低
        self.assertEqual("XSHG", out[0].payload["venue"])

    def test_custom_venue_table(self):
        venues = [
            {"id": "A", "fee": 0.0, "liquidity": 100},
            {"id": "B", "fee": 0.0, "liquidity": 1000},
        ]
        body = SmartOrderRouterBody(venues=venues, impact_coef=0.5)
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, ts=1.0)])
        body.state = state
        # A: 0+0.5；B: 0+0.05 → B 流动性深胜出
        self.assertEqual("B", out[0].payload["venue"])
        self.assertEqual(2, len(out[0].payload["alternatives"]))

    def test_alternatives_sorted(self):
        body = SmartOrderRouterBody()
        state, out = body.fn(copy.deepcopy(body.state), [_intent_event(qty=1000, ts=1.0)])
        body.state = state
        scores = [a["score"] for a in out[0].payload["alternatives"]]
        self.assertEqual(sorted(scores), scores)
        # 最优所即 alternatives 榜首
        self.assertEqual(out[0].payload["venue"], out[0].payload["alternatives"][0]["venue"])

    def test_by_venue_counted(self):
        body = SmartOrderRouterBody()
        events = [_intent_event(qty=1000, ts=1.0), _intent_event(symbol="000001.SZ", qty=1000, ts=2.0)]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        stats = body.stats()
        self.assertEqual(2, stats["routed"])
        self.assertEqual(2, stats["by_venue"]["SIM"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            SmartOrderRouterBody(venues=[])
        with self.assertRaises(ValueError):
            SmartOrderRouterBody(venues=[{"id": "A", "fee": -0.1, "liquidity": 100}])
        with self.assertRaises(ValueError):
            SmartOrderRouterBody(venues=[{"id": "A", "fee": 0.0, "liquidity": 0}])
        with self.assertRaises(ValueError):
            SmartOrderRouterBody(impact_coef=-0.5)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.route_decision", "schema": ["exec.route_decision"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.smart_router",
                    "type": "smart_order_router",
                    "subscribe": ["order.intent"],
                    "produce": ["exec.route_decision"],
                    "params": {"venues": []},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.smart_router")
        self.assertEqual(3, len(node["params"]["venues"]))
        self.assertEqual(0.5, node["params"]["impact_coef"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.smart_router")
        self.assertEqual(["exec.route_decision"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.smart_router"].stats()
        self.assertEqual(3, stats["venues"])
        self.assertGreater(stats["routed"], 0)
        self.assertGreater(sum(stats["by_venue"].values()), 0)
        json.dumps(stats)


class SlippageEstimatorTests(unittest.TestCase):
    """F-EXEC-6：执行价 vs 决策价滑点估计。"""

    def test_buy_slip_positive(self):
        body = SlippageEstimatorBody(window=20)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(price=10.002, qty=100, ts=2.0)])
        body.state = state
        # 买高 0.2%×…（10.002-10)/10×1e4 = 2.0bp
        self.assertEqual(1, len(out))
        self.assertAlmostEqual(2.0, out[0].payload["slip_bp"], places=4)
        self.assertEqual(10.0, out[0].payload["decision_price"])
        self.assertEqual(10.002, out[0].payload["exec_price"])

    def test_sell_slip_direction(self):
        body = SlippageEstimatorBody(window=20)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, side="sell", qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(price=9.998, side="sell", qty=100, ts=2.0)])
        body.state = state
        # 卖低 2bp 劣化：(10-9.998)/10×1e4
        self.assertAlmostEqual(2.0, out[0].payload["slip_bp"], places=4)

    def test_mean_rolling(self):
        body = SlippageEstimatorBody(window=20)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, qty=100, ts=1.0)])
        body.state = state
        state, out1 = body.fn(copy.deepcopy(body.state), [_fill_event(price=10.002, qty=100, ts=2.0)])
        body.state = state
        state, out2 = body.fn(copy.deepcopy(body.state), [_fill_event(price=10.004, qty=100, ts=3.0)])
        body.state = state
        # 窗口 [2.0, 4.0] → 均值 3.0
        self.assertAlmostEqual(3.0, out2[0].payload["mean_slip_bp"], places=4)
        self.assertEqual(2, body.stats()["updates"])

    def test_window_capped(self):
        body = SlippageEstimatorBody(window=2)
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, qty=100, ts=1.0)])
        body.state = state
        for price in (10.002, 10.004, 10.006):
            state, out = body.fn(copy.deepcopy(body.state), [_fill_event(price=price, qty=100, ts=2.0)])
            body.state = state
        # 窗口只留最近 2 个：[4.0, 6.0] → 均值 5.0
        self.assertAlmostEqual(5.0, out[0].payload["mean_slip_bp"], places=4)
        self.assertEqual(2, len(body.state["slips"]["600000.SH"]))

    def test_fill_without_decision_skipped(self):
        body = SlippageEstimatorBody(window=20)
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(price=10.002, qty=100, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["updates"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            SlippageEstimatorBody(window=0)
        dsl = {
            "streams": [
                {"name": "order.intent", "schema": ["order.intent"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "fill.report", "schema": ["fill.report"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.slippage", "schema": ["exec.slippage"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.slippage",
                    "type": "slippage_estimator",
                    "subscribe": ["order.intent", "fill.report"],
                    "produce": ["exec.slippage"],
                    "params": {"window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.slippage")
        self.assertEqual(20, node["params"]["window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.slippage")
        self.assertEqual(["exec.slippage"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.slippage"].stats()
        self.assertEqual(20, stats["window"])
        self.assertGreater(stats["updates"], 0)  # 真实成交回报驱动
        json.dumps(stats)


class ExecutionAnalyzerTests(unittest.TestCase):
    """F-EXEC-7：执行质量分析。"""

    def test_fill_rate_computed(self):
        body = ExecutionAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, price=10.0, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=60, price=10.0, ts=2.0)])
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual(100, out[0].payload["intended_qty"])
        self.assertEqual(60, out[0].payload["filled_qty"])
        self.assertAlmostEqual(0.6, out[0].payload["fill_rate"], places=6)

    def test_avg_fill_price(self):
        body = ExecutionAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, price=10.0, ts=1.0)])
        body.state = state
        state, _ = body.fn(copy.deepcopy(body.state), [_fill_event(qty=60, price=10.0, ts=2.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=40, price=11.0, ts=3.0)])
        body.state = state
        # (60×10 + 40×11)/100 = 10.4
        self.assertAlmostEqual(10.4, out[0].payload["avg_fill_price"], places=6)
        self.assertAlmostEqual(1.0, out[0].payload["fill_rate"], places=6)

    def test_shortfall_bp_buy(self):
        body = ExecutionAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, price=10.0, ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.002, ts=2.0)])
        body.state = state
        # 买高 2bp 执行落差
        self.assertAlmostEqual(2.0, out[0].payload["shortfall_bp"], places=4)

    def test_shortfall_bp_sell_negative_when_better(self):
        body = ExecutionAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(qty=100, price=10.0, side="sell", ts=1.0)])
        body.state = state
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.002, side="sell", ts=2.0)])
        body.state = state
        # 卖高 2bp 是改善：决策−均价 = 10−10.002 = −2bp
        self.assertAlmostEqual(-2.0, out[0].payload["shortfall_bp"], places=4)

    def test_no_intent_skipped(self):
        body = ExecutionAnalyzerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["analyzed"])

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.analyzer")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.analyzer")
        self.assertEqual(["exec.analysis"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.analyzer"].stats()
        self.assertGreater(stats["analyzed"], 0)  # 真实意图+成交驱动
        json.dumps(stats)


class TransactionCostModelTests(unittest.TestCase):
    """F-EXEC-10：显式成本分解模型。"""

    def test_components_sum(self):
        body = TransactionCostModelBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.0, fee=0.3, ts=1.0)])
        body.state = state
        self.assertEqual(1, len(out))
        payload = out[0].payload
        self.assertEqual(1000.0, payload["notional"])
        self.assertAlmostEqual(0.2, payload["commission"], places=6)  # 0.0002×1000
        self.assertAlmostEqual(0.2, payload["spread_cost"], places=6)  # 2bp×1000
        expected_impact = 0.0001 * math.sqrt(100 / 1000) * 1000
        self.assertAlmostEqual(expected_impact, payload["impact_cost"], places=4)
        self.assertAlmostEqual(0.3, payload["fee"], places=6)
        self.assertAlmostEqual(
            round(payload["commission"] + payload["spread_cost"] + payload["impact_cost"] + payload["fee"], 6),
            payload["total"], places=6,
        )

    def test_fee_from_payload(self):
        body = TransactionCostModelBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.0, fee=0.3, ts=1.0)])
        body.state = state
        self.assertAlmostEqual(0.3, out[0].payload["fee"], places=6)
        self.assertGreater(out[0].payload["total"], out[0].payload["fee"])

    def test_impact_scales_sqrt(self):
        body = TransactionCostModelBody()
        state, out1 = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.0, ts=1.0)])
        body.state = state
        state, out2 = body.fn(copy.deepcopy(body.state), [_fill_event(qty=400, price=10.0, ts=2.0)])
        body.state = state
        # qty×4 → notional×4 且 sqrt(4)=2 → 冲击 8 倍（_round 舍入容差）
        ratio = out2[0].payload["impact_cost"] / out1[0].payload["impact_cost"]
        self.assertAlmostEqual(8.0, ratio, places=3)

    def test_totals_accumulate(self):
        body = TransactionCostModelBody()
        state, out1 = body.fn(copy.deepcopy(body.state), [_fill_event(qty=100, price=10.0, fee=0.3, ts=1.0)])
        body.state = state
        state, out2 = body.fn(copy.deepcopy(body.state), [_fill_event(qty=50, price=20.0, fee=0.3, ts=2.0)])
        body.state = state
        stats = body.stats()
        self.assertEqual(2, stats["costed"])
        self.assertAlmostEqual(
            round(out1[0].payload["total"] + out2[0].payload["total"], 6),
            stats["total_cost"], places=6,
        )

    def test_zero_qty_skipped(self):
        body = TransactionCostModelBody()
        state, out = body.fn(copy.deepcopy(body.state), [_fill_event(qty=0, price=10.0, ts=1.0)])
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["costed"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            TransactionCostModelBody(commission_rate=-0.1)
        with self.assertRaises(ValueError):
            TransactionCostModelBody(impact_ref_qty=0.0)
        with self.assertRaises(ValueError):
            TransactionCostModelBody(spread_bp=-1.0)
        dsl = {
            "streams": [
                {"name": "fill.report", "schema": ["fill.report"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "exec.cost", "schema": ["exec.cost"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "exec.cost_model",
                    "type": "transaction_cost_model",
                    "subscribe": ["fill.report"],
                    "produce": ["exec.cost"],
                    "params": {"commission_rate": -0.1},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "exec.cost_model")
        self.assertEqual(0.0002, node["params"]["commission_rate"])
        self.assertEqual(2.0, node["params"]["spread_bp"])
        self.assertEqual(0.0001, node["params"]["impact_coef"])
        self.assertEqual(1000, node["params"]["impact_ref_qty"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "exec.cost_model")
        self.assertEqual(["exec.cost"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["exec.cost_model"].stats()
        self.assertEqual(0.0002, stats["commission_rate"])
        self.assertGreater(stats["costed"], 0)  # 真实成交驱动
        self.assertGreater(stats["total_cost"], 0.0)
        json.dumps(stats)


class MarginCalculatorTests(unittest.TestCase):
    """F-POS-5：保证金占用与可用。"""

    def test_margin_used_and_available(self):
        body = MarginCalculatorBody(margin_rate=0.5)
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, equity=1000000.0, ts=1.0)],
        )
        body.state = state
        # 敞口 1000，占用 50%，可用=权益−占用
        self.assertEqual(1, len(out))
        self.assertEqual(1000.0, out[0].payload["gross_exposure"])
        self.assertEqual(500.0, out[0].payload["margin_used"])
        self.assertEqual(999500.0, out[0].payload["available_margin"])

    def test_full_rate(self):
        body = MarginCalculatorBody(margin_rate=1.0)
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, equity=1000000.0, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1000.0, out[0].payload["margin_used"])
        self.assertEqual(999000.0, out[0].payload["available_margin"])

    def test_short_position_absolute(self):
        body = MarginCalculatorBody(margin_rate=0.5)
        positions = {"600000.SH": {"qty": -100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, equity=1000000.0, ts=1.0)],
        )
        body.state = state
        # 空头敞口按绝对值计
        self.assertEqual(1000.0, out[0].payload["gross_exposure"])

    def test_empty_positions_zero_margin(self):
        body = MarginCalculatorBody(margin_rate=0.5)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions={}, equity=1000000.0, ts=1.0)],
        )
        body.state = state
        self.assertEqual(0.0, out[0].payload["margin_used"])
        self.assertEqual(1000000.0, out[0].payload["available_margin"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            MarginCalculatorBody(margin_rate=0.0)
        with self.assertRaises(ValueError):
            MarginCalculatorBody(margin_rate=1.5)
        dsl = {
            "streams": [
                {"name": "position.snapshot", "schema": ["position.snapshot"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "position.margin", "schema": ["position.margin"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "position.margin",
                    "type": "margin_calculator",
                    "subscribe": ["position.snapshot"],
                    "produce": ["position.margin"],
                    "params": {"margin_rate": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "position.margin")
        self.assertEqual(0.5, node["params"]["margin_rate"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "position.margin")
        self.assertEqual(["position.margin"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["position.margin"].stats()
        self.assertEqual(0.5, stats["margin_rate"])
        self.assertGreater(stats["snapshots"], 0)  # 真实持仓快照驱动
        self.assertGreaterEqual(stats["available"], 0.0)
        json.dumps(stats)


class AccountReconcilerTests(unittest.TestCase):
    """F-POS-6：系统持仓 vs 券商对账单。"""

    def test_matched_when_identical(self):
        body = AccountReconcilerBody(broker_book={"600000.SH": 100})
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual(1, out[0].payload["matched"])
        self.assertEqual(0, out[0].payload["mismatched"])
        self.assertEqual([], out[0].payload["mismatches"])

    def test_qty_mismatch_reported(self):
        body = AccountReconcilerBody(broker_book={"600000.SH": 90})
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, out[0].payload["mismatched"])
        mismatch = out[0].payload["mismatches"][0]
        self.assertEqual("600000.SH", mismatch["symbol"])
        self.assertEqual(100, mismatch["system_qty"])
        self.assertEqual(90, mismatch["broker_qty"])
        self.assertEqual(10, mismatch["diff"])
        self.assertEqual(1, body.stats()["alerts"])

    def test_broker_extra_symbol_counted(self):
        body = AccountReconcilerBody(broker_book={"000001.SZ": 50})
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        # 券商多一股标的：两边都算差异
        self.assertEqual(2, out[0].payload["mismatched"])

    def test_empty_broker_book_flags_all(self):
        body = AccountReconcilerBody(broker_book={})
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, out[0].payload["mismatched"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            AccountReconcilerBody(broker_book={"600000.SH": -5})
        with self.assertRaises(ValueError):
            AccountReconcilerBody(broker_book={"600000.SH": 1.5})

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "position.reconciler")
        self.assertEqual({}, node["params"]["broker_book"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "position.reconciler")
        self.assertEqual(["position.reconcile"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["position.reconciler"].stats()
        self.assertGreater(stats["reconciliations"], 0)  # 真实快照驱动对账
        json.dumps(stats)


class CorporateActionProcessorTests(unittest.TestCase):
    """F-POS-7：分红/拆股/退市调整。"""

    def test_dividend_pays_cash(self):
        body = CorporateActionProcessorBody()
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_corporate_action_event(action="dividend", cash=0.05, ratio=1.0, ts=2.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual(5.0, out[0].payload["cash_delta"])  # 100×0.05
        self.assertEqual(100, out[0].payload["new_qty"])
        self.assertEqual(9.0, out[0].payload["new_cost"])
        self.assertEqual(5.0, body.stats()["dividends"])

    def test_split_doubles_qty_halves_cost(self):
        body = CorporateActionProcessorBody()
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_corporate_action_event(action="split", cash=0.0, ratio=2.0, ts=2.0)],
        )
        body.state = state
        self.assertEqual(200, out[0].payload["new_qty"])
        self.assertEqual(4.5, out[0].payload["new_cost"])
        self.assertEqual(0.0, out[0].payload["cash_delta"])

    def test_delisting_writes_off(self):
        body = CorporateActionProcessorBody()
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_corporate_action_event(action="delisting", cash=0.0, ratio=0.0, ts=2.0)],
        )
        body.state = state
        self.assertEqual(0, out[0].payload["new_qty"])
        self.assertEqual(0.0, out[0].payload["new_cost"])

    def test_no_position_skipped(self):
        body = CorporateActionProcessorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_corporate_action_event(symbol="000001.SZ", action="dividend", ts=1.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["processed"])

    def test_zero_qty_position_skipped(self):
        body = CorporateActionProcessorBody()
        positions = {"600000.SH": {"qty": 0, "avg_cost": 0.0, "last_price": 10.0, "realized": 0.0}}
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_corporate_action_event(action="split", ratio=2.0, ts=2.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["processed"])

    def test_dividends_accumulate(self):
        body = CorporateActionProcessorBody()
        positions = {
            "600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0},
            "000001.SZ": {"qty": 200, "avg_cost": 8.0, "last_price": 9.0, "realized": 0.0},
        }
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        events = [
            _corporate_action_event(symbol="600000.SH", action="dividend", cash=0.05, ts=2.0),
            _corporate_action_event(symbol="000001.SZ", action="dividend", cash=0.03, ts=2.5),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(2, len(out))
        self.assertEqual(11.0, body.stats()["dividends"])  # 5.0+6.0

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "position.corporate_action")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "position.corporate_action")
        self.assertEqual(["position.adjustment"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["position.corporate_action"].stats()
        self.assertGreater(stats["events"], 0)  # 真实公告/快照驱动
        json.dumps(stats)


class MultiAccountManagerTests(unittest.TestCase):
    """F-POS-9：多账户汇总与分账户视图。"""

    def test_per_account_split(self):
        body = MultiAccountManagerBody(
            account_map={"600000.SH": "main", "000001.SZ": "satellite"},
            default_account="main",
        )
        positions = {
            "600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0},
            "000001.SZ": {"qty": 100, "avg_cost": 8.0, "last_price": 5.0, "realized": 0.0},
        }
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        per = out[0].payload["per_account"]
        self.assertEqual(2, out[0].payload["accounts"])
        self.assertEqual(1, per["main"]["symbols"])
        self.assertEqual(1000.0, per["main"]["gross_exposure"])
        self.assertEqual(1, per["satellite"]["symbols"])
        self.assertEqual(500.0, per["satellite"]["gross_exposure"])
        self.assertEqual(1500.0, out[0].payload["total_exposure"])

    def test_default_account_bucket(self):
        body = MultiAccountManagerBody(default_account="main")
        positions = {"600000.SH": {"qty": 100, "avg_cost": 9.0, "last_price": 10.0, "realized": 0.0}}
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_position_snapshot_event(positions=positions, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, out[0].payload["accounts"])
        self.assertIn("main", out[0].payload["per_account"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            MultiAccountManagerBody(default_account="")

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "position.multi_account")
        self.assertEqual({}, node["params"]["account_map"])
        self.assertEqual("main", node["params"]["default_account"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "position.multi_account")
        self.assertEqual(["position.account_view"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["position.multi_account"].stats()
        self.assertGreater(stats["views"], 0)  # 真实快照驱动视图
        self.assertGreaterEqual(stats["accounts"], 1)
        json.dumps(stats)


class AttributionAnalyzerTests(unittest.TestCase):
    """F-PERF-3：Brinson 三效应归因。"""

    PORTFOLIO = {
        "tech": {"weight": 0.6, "return": 0.012},
        "finance": {"weight": 0.4, "return": 0.004},
    }
    BENCHMARK = {
        "tech": {"weight": 0.5, "return": 0.008},
        "finance": {"weight": 0.5, "return": 0.006},
    }

    def test_brinson_identity(self):
        body = AttributionAnalyzerBody(portfolio=self.PORTFOLIO, benchmark=self.BENCHMARK)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(ts=1.0)],
        )
        body.state = state
        payload = out[0].payload
        # allocation=(0.1)×0.008+(−0.1)×0.006=0.0002
        self.assertAlmostEqual(0.0002, payload["allocation"], places=6)
        # selection=0.5×0.004+0.5×(−0.002)=0.001
        self.assertAlmostEqual(0.001, payload["selection"], places=6)
        # interaction=0.1×0.004+(−0.1)×(−0.002)=0.0006
        self.assertAlmostEqual(0.0006, payload["interaction"], places=6)
        # Rp=0.0088, Rb=0.007，三效应之和=Rp−Rb=0.0018
        self.assertAlmostEqual(0.0088, payload["portfolio_return"], places=6)
        self.assertAlmostEqual(0.007, payload["benchmark_return"], places=6)
        self.assertAlmostEqual(0.0018, payload["total_effect"], places=6)
        self.assertAlmostEqual(
            payload["portfolio_return"] - payload["benchmark_return"],
            payload["total_effect"],
            places=6,
        )

    def test_by_sector_breakdown(self):
        body = AttributionAnalyzerBody(portfolio=self.PORTFOLIO, benchmark=self.BENCHMARK)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(ts=1.0)],
        )
        body.state = state
        tech = out[0].payload["by_sector"]["tech"]
        self.assertAlmostEqual(0.0008, tech["allocation"], places=6)
        self.assertEqual(0.6, tech["portfolio_weight"])
        self.assertEqual(0.5, tech["benchmark_weight"])

    def test_runs_accumulate(self):
        body = AttributionAnalyzerBody(portfolio=self.PORTFOLIO, benchmark=self.BENCHMARK)
        events = [_metrics_report_event(ts=1.0), _metrics_report_event(ts=2.0)]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(2, len(out))
        self.assertEqual(2, body.stats()["runs"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            AttributionAnalyzerBody(portfolio={}, benchmark=self.BENCHMARK)
        with self.assertRaises(ValueError):
            AttributionAnalyzerBody(portfolio=self.PORTFOLIO, benchmark={})
        bad = {"tech": {"weight": -0.1, "return": 0.01}}
        with self.assertRaises(ValueError):
            AttributionAnalyzerBody(portfolio=bad, benchmark=self.BENCHMARK)
        missing = {"tech": {"weight": 0.5}}
        with self.assertRaises(ValueError):
            AttributionAnalyzerBody(portfolio=missing, benchmark=self.BENCHMARK)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "perf.attribution")
        self.assertEqual(2, len(node["params"]["portfolio"]))
        self.assertEqual(2, len(node["params"]["benchmark"]))
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "perf.attribution")
        self.assertEqual(["perf.attribution"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["perf.attribution"].stats()
        self.assertGreater(stats["runs"], 0)  # 真实绩效报告驱动归因
        json.dumps(stats)


class TCAAnalyzerTests(unittest.TestCase):
    """F-PERF-4：累计交易成本 bp 报告。"""

    def test_single_trade_cost_bp(self):
        body = TCAAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, qty=100, ts=1.0)])
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_fill_event(price=10.002, qty=100, fee=0.3, ts=2.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        payload = out[0].payload
        # 滑点 0.002×100=0.2，名义 1000.2，成本 (0.2+0.3)/1000.2×1e4≈4.999bp
        self.assertAlmostEqual(0.2, payload["slip_cost"], places=6)
        self.assertAlmostEqual(1000.2, payload["notional"], places=6)
        self.assertAlmostEqual(4.999, payload["cost_bp"], places=3)
        self.assertEqual(1, payload["trades"])

    def test_sell_side_slip_direction(self):
        body = TCAAnalyzerBody()
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_intent_event(side="sell", price=10.0, qty=100, ts=1.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_fill_event(side="sell", price=9.998, qty=100, fee=0.3, ts=2.0)],
        )
        body.state = state
        # 卖低 0.002 也是劣化
        self.assertAlmostEqual(0.2, out[0].payload["slip_cost"], places=6)

    def test_cumulative_report(self):
        body = TCAAnalyzerBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_intent_event(price=10.0, qty=100, ts=1.0)])
        body.state = state
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_fill_event(price=10.002, qty=100, fee=0.3, ts=2.0)],
        )
        body.state = state
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_fill_event(price=10.004, qty=100, fee=0.3, ts=3.0)],
        )
        body.state = state
        payload = out[0].payload
        self.assertEqual(2, payload["trades"])
        self.assertAlmostEqual(0.6, payload["cumulative_slip"], places=6)  # 0.2+0.4
        self.assertAlmostEqual(0.6, payload["cumulative_fees"], places=6)
        self.assertAlmostEqual(2000.6, payload["cumulative_notional"], places=6)

    def test_fill_without_intent_skipped(self):
        body = TCAAnalyzerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_fill_event(price=10.002, qty=100, fee=0.3, ts=1.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["trades"])

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "perf.tca")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "perf.tca")
        self.assertEqual(["perf.tca"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["perf.tca"].stats()
        self.assertGreater(stats["trades"], 0)  # 真实意图+成交配对
        json.dumps(stats)


class RealtimeMonitorTests(unittest.TestCase):
    """F-PERF-5：业务指标阈值告警。"""

    def test_drawdown_breach_critical(self):
        body = RealtimeMonitorBody(max_drawdown_threshold=-0.05, var_threshold=-0.03)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.06, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual("max_drawdown", out[0].payload["rule"])
        self.assertEqual("critical", out[0].payload["level"])
        self.assertEqual(-0.06, out[0].payload["value"])
        self.assertEqual(-0.05, out[0].payload["threshold"])

    def test_within_threshold_no_alert(self):
        body = RealtimeMonitorBody(max_drawdown_threshold=-0.05, var_threshold=-0.03)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.03, ts=1.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(0, body.stats()["alerts"])

    def test_var_breach_warning(self):
        body = RealtimeMonitorBody(max_drawdown_threshold=-0.05, var_threshold=-0.03)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(var_95=-0.04, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual("var_breach", out[0].payload["rule"])
        self.assertEqual("warning", out[0].payload["level"])

    def test_double_breach_two_alerts(self):
        body = RealtimeMonitorBody(max_drawdown_threshold=-0.05, var_threshold=-0.03)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.06, var_95=-0.04, ts=1.0)],
        )
        body.state = state
        self.assertEqual(2, len(out))
        self.assertEqual(2, body.stats()["alerts"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            RealtimeMonitorBody(max_drawdown_threshold=0.0)
        with self.assertRaises(ValueError):
            RealtimeMonitorBody(var_threshold=0.1)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "perf.monitor")
        self.assertEqual(-0.05, node["params"]["max_drawdown_threshold"])
        self.assertEqual(-0.03, node["params"]["var_threshold"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "perf.monitor")
        self.assertEqual(["perf.alert"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["perf.monitor"].stats()
        self.assertGreater(stats["reports"], 0)  # 真实绩效报告驱动监控
        json.dumps(stats)


class StrategyHealthMonitorTests(unittest.TestCase):
    """F-PERF-6：策略健康评分与分级。"""

    def test_fresh_strategy_healthy(self):
        body = StrategyHealthMonitorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=0.0, net_return=0.0, ts=1.0)],
        )
        body.state = state
        self.assertAlmostEqual(100.0, out[0].payload["score"], places=2)
        self.assertEqual("healthy", out[0].payload["level"])

    def test_drawdown_penalty_warning(self):
        body = StrategyHealthMonitorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.1, net_return=0.0, ts=1.0)],
        )
        body.state = state
        # 罚分 min(60, 0.1×400)=40 → 60 分 warning
        self.assertAlmostEqual(60.0, out[0].payload["score"], places=2)
        self.assertEqual("warning", out[0].payload["level"])

    def test_healthy_boundary_at_seventy(self):
        body = StrategyHealthMonitorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.075, net_return=0.0, ts=1.0)],
        )
        body.state = state
        # 罚分 30 → 70 分整仍 healthy
        self.assertAlmostEqual(70.0, out[0].payload["score"], places=2)
        self.assertEqual("healthy", out[0].payload["level"])

    def test_return_bonus_capped(self):
        body = StrategyHealthMonitorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=0.0, net_return=0.5, ts=1.0)],
        )
        body.state = state
        # 加分 clamp(50, −20, +20)=+20 → 封顶 100
        self.assertAlmostEqual(100.0, out[0].payload["score"], places=2)

    def test_critical_with_deep_drawdown_and_loss(self):
        body = StrategyHealthMonitorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(max_drawdown=-0.5, net_return=-0.3, ts=1.0)],
        )
        body.state = state
        # 罚分封顶 60＋加分封底 −20 → 20 分 critical
        self.assertAlmostEqual(20.0, out[0].payload["score"], places=2)
        self.assertEqual("critical", out[0].payload["level"])

    def test_history_capped(self):
        body = StrategyHealthMonitorBody()
        events = [
            _metrics_report_event(max_drawdown=-0.01 * (i % 3), net_return=0.0, ts=float(i))
            for i in range(25)
        ]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(20, len(body.stats()["history"]))

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "perf.health")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "perf.health")
        self.assertEqual(["perf.health_report"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["perf.health"].stats()
        self.assertGreater(stats["reports"], 0)  # 真实绩效报告驱动评分
        self.assertIn(stats["level"], ("healthy", "warning", "critical"))
        json.dumps(stats)


class MetricsExporterTests(unittest.TestCase):
    """F-PERF-8：指标转 Prometheus 文本。"""

    def test_prometheus_text_format(self):
        body = MetricsExporterBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(equity=1000000.0, ts=1.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))
        payload = out[0].payload
        self.assertEqual("prometheus", payload["format"])
        self.assertEqual(7, payload["metrics"])
        self.assertIn("# HELP dsh_equity equity gauge", payload["text"])
        self.assertIn("# TYPE dsh_equity gauge", payload["text"])
        self.assertIn("dsh_equity 1000000.0", payload["text"])
        self.assertIn("dsh_max_drawdown 0.0", payload["text"])

    def test_line_count_per_metric(self):
        body = MetricsExporterBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_metrics_report_event(ts=1.0)],
        )
        body.state = state
        # 7 个指标 × HELP/TYPE/样本各一行
        self.assertEqual(21, len(out[0].payload["text"].split("\n")))

    def test_exports_accumulate(self):
        body = MetricsExporterBody()
        events = [
            _metrics_report_event(equity=1000000.0, ts=1.0),
            _metrics_report_event(equity=1001000.0, ts=2.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(2, len(out))
        self.assertIn("dsh_equity 1001000.0", out[1].payload["text"])
        self.assertEqual(2, body.stats()["exports"])

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "perf.exporter")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "perf.exporter")
        self.assertEqual(["perf.export"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["perf.exporter"].stats()
        self.assertEqual(7, stats["registry"])
        self.assertGreater(stats["exports"], 0)  # 真实指标流驱动导出
        json.dumps(stats)


if __name__ == "__main__":
    unittest.main()
