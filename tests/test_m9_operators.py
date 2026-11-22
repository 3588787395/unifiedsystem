"""任务 9 算子行为测试：F-FEAT/F-SIG 域（矩阵执行计划 §4.3/§4.4）。

F-FEAT-6 FactorCombinerBody：多因子按权重合成综合打分
（composite＝Σ w_f×v_f / Σ w_f，权重和归一）；权重表即参与
因子清单，按 (标的, 因子) 攒齐才合成；权重可由外部改写 state
注入（IC 加权/模型输出）。

F-FEAT-10 LiquidityEstimatorBody：Amihud（|ret|/成交额）、换
手率（量/流通股本）、价差代理（(high-low)/close 振幅）三指标
滚动窗口均值。

F-FEAT-11 EventFeatureBody：公告/另类/宏观事件→事件特征（超
预期程度 surprise、情绪分数 sentiment、事件类型标签 label）。

F-FEAT-12 MLInferenceBody：线性打分模型（显式权重＋偏置，
stdlib 实现），特征向量→预测值；模型版本独立管理，推理确定
可回放。

F-SIG-2 RankingSignalBody：横截面因子值排序，前 N 名买入后
N 名卖出（family_c.cross_rank 接线）；state 保存当前排名。

F-SIG-3 TimingSignalBody：宏观＋市场状态→加仓/减仓/空仓三
态择时；与选股信号正交。
"""

from __future__ import annotations

import copy
import json
import unittest

from backtest.runner import build_system
from bodies.business import (
    EventDrivenSignalBody,
    EventFeatureBody,
    FactorCombinerBody,
    LiquidityEstimatorBody,
    MeanReversionSignalBody,
    MLInferenceBody,
    RankingSignalBody,
    SignalConflictResolverBody,
    SignalDecayBody,
    SignalSmootherBody,
    TimingSignalBody,
)
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph
from engine.envelope import new_event


def _factor(symbol, factor, value, ts=1.0):
    return new_event(
        "Evt",
        "factor.value",
        symbol,
        {"id": symbol, "factor": factor, "value": value, "ts": ts},
        {"body": "factor.%s" % factor},
        ts=ts,
    )


class FactorCombinerTests(unittest.TestCase):
    """F-FEAT-6：因子合成，多因子加权 composite。"""

    def test_composes_when_all_factors_arrive(self):
        body = FactorCombinerBody(weights={"momentum": 0.5, "volatility": 0.5})
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_factor("600000.SH", "momentum", 1.0), _factor("600000.SH", "volatility", -1.0)],
        )
        body.state = state
        self.assertEqual(1, len(out))  # 两个因子齐 → 一条合成事件
        self.assertEqual("factor.composite", out[0].kind)
        self.assertEqual(0.0, out[0].payload["composite"])  # (0.5×1 + 0.5×-1)/1

    def test_partial_factor_waits(self):
        body = FactorCombinerBody(weights={"momentum": 0.5, "volatility": 0.5})
        state, out = body.fn(
            copy.deepcopy(body.state), [_factor("600000.SH", "momentum", 1.0)]
        )
        self.assertEqual(0, len(out))  # 只到 momentum，等待 volatility
        state, out = body.fn(
            copy.deepcopy(state), [_factor("600000.SH", "volatility", 0.5)]
        )
        body.state = state
        self.assertEqual(1, len(out))  # 补齐后合成
        self.assertEqual(0.75, out[0].payload["composite"])  # (0.5×1 + 0.5×0.5)/1

    def test_weights_normalized_not_required_sum_one(self):
        body = FactorCombinerBody(weights={"momentum": 2.0, "volatility": 2.0})
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_factor("600000.SH", "momentum", 1.0), _factor("600000.SH", "volatility", 0.0)],
        )
        body.state = state
        self.assertEqual(0.5, out[0].payload["composite"])  # 权重和 4 归一

    def test_unknown_factor_ignored(self):
        body = FactorCombinerBody(weights={"momentum": 1.0})
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_factor("600000.SH", "ic", 9.0), _factor("600000.SH", "momentum", 0.4)],
        )
        body.state = state
        self.assertEqual(1, len(out))  # ic 不在权重表被忽略
        self.assertEqual(0.4, out[0].payload["composite"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            FactorCombinerBody(weights={})  # 空权重表
        with self.assertRaises(ValueError):
            FactorCombinerBody(weights={"momentum": 0.0})  # 权重和非正
        dsl = {
            "streams": [
                {"name": "factor.value", "schema": ["factor.value"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "factor.composite", "schema": ["factor.composite"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "factor.combiner",
                    "type": "factor_combiner",
                    "subscribe": ["factor.value"],
                    "produce": ["factor.composite"],
                    "params": {"weights": {}},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "factor.combiner")
        self.assertEqual({"momentum": 0.5, "volatility": 0.5}, node["params"]["weights"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "factor.combiner")
        self.assertEqual(["factor.composite"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["factor.combiner"].stats()
        self.assertEqual(2, stats["factors"])
        self.assertGreater(stats["events"], 0)  # 预热后多拍合成
        self.assertGreater(stats["passed"], 0)
        json.dumps(stats)


def _liq_bar(symbol, close, high, low, volume, ts=1.0):
    return new_event(
        "Evt",
        "market.bar.aligned",
        symbol,
        {"symbol": symbol, "close": close, "high": high, "low": low, "volume": volume},
        {"body": "clean.time_aligner"},
        ts=ts,
    )


def _fund_shares(symbol, shares, ts=1.0):
    return new_event(
        "Evt",
        "data.fundamental",
        symbol,
        {"id": symbol, "float_shares": shares},
        {"body": "data.fundamental_source"},
        ts=ts,
    )


class LiquidityEstimatorTests(unittest.TestCase):
    """F-FEAT-10：流动性估计，Amihud/换手率/价差代理。"""

    def test_first_bar_amihud_none(self):
        body = LiquidityEstimatorBody()
        state, out = body.fn(copy.deepcopy(body.state), [_liq_bar("600000.SH", 10.0, 11.0, 9.0, 100.0)])
        body.state = state
        self.assertEqual(1, len(out))
        self.assertIsNone(out[0].payload["amihud"])  # 无前收盘
        self.assertIsNone(out[0].payload["turnover"])  # 股本未到
        self.assertEqual(0.2, out[0].payload["spread"])  # (11-9)/10

    def test_amihud_computed_with_prev_close(self):
        body = LiquidityEstimatorBody()
        state, _ = body.fn(copy.deepcopy(body.state), [_liq_bar("600000.SH", 10.0, 10.0, 10.0, 100.0, ts=1.0)])
        state, out = body.fn(copy.deepcopy(state), [_liq_bar("600000.SH", 11.0, 11.0, 11.0, 100.0, ts=2.0)])
        body.state = state
        amihud = out[0].payload["amihud"]
        self.assertAlmostEqual(0.1 / 1100.0, amihud, places=6)  # |0.1|/(100×11)

    def test_turnover_requires_float_shares(self):
        body = LiquidityEstimatorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_fund_shares("600000.SH", 1000.0), _liq_bar("600000.SH", 10.0, 10.0, 10.0, 250.0)],
        )
        body.state = state
        self.assertEqual(0.25, out[0].payload["turnover"])  # 250/1000

    def test_window_rolling_mean(self):
        body = LiquidityEstimatorBody(window=2)
        state, out = body.fn(copy.deepcopy(body.state), [_liq_bar("600000.SH", 10.0, 10.0, 9.0, 100.0, ts=1.0)])
        self.assertEqual(0.1, out[0].payload["spread"])  # 1/10
        state, out = body.fn(copy.deepcopy(state), [_liq_bar("600000.SH", 10.0, 10.0, 10.0, 100.0, ts=2.0)])
        self.assertEqual(0.05, out[0].payload["spread"])  # (0.1+0)/2 窗口 2

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            LiquidityEstimatorBody(window=0)
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "data.fundamental", "schema": ["data.fundamental"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "factor.liquidity", "schema": ["factor.liquidity"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "factor.liquidity",
                    "type": "liquidity_estimator",
                    "subscribe": ["market.bar.aligned", "data.fundamental"],
                    "produce": ["factor.liquidity"],
                    "params": {"window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "factor.liquidity")
        self.assertEqual(5, node["params"]["window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "factor.liquidity")
        self.assertEqual(["factor.liquidity"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["factor.liquidity"].stats()
        self.assertEqual(5, stats["window"])
        self.assertGreater(stats["symbols"], 0)
        self.assertEqual(4, stats["float_shares"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


def _ca_event(symbol, action, ts=1.0):
    return new_event(
        "Evt",
        "data.corporate_action",
        symbol,
        {"id": symbol, "action": action, "status": "announced", "as_of": ts},
        {"body": "data.corporate_action_source"},
        ts=ts,
    )


def _alt_event(symbol, score, ts=1.0):
    label = "positive" if score > 0.15 else ("negative" if score < -0.15 else "neutral")
    return new_event(
        "Evt",
        "data.alt",
        symbol,
        {"id": symbol, "score": score, "label": label, "version": "alt-v1", "confidence": 0.8},
        {"body": "data.alt_source"},
        ts=ts,
    )


def _macro_event(indicator, value, ts=1.0):
    return new_event(
        "Evt",
        "data.macro",
        indicator,
        {"indicator": indicator, "value": value, "unit": "index", "as_of": ts, "release_index": 1},
        {"body": "data.macro_source"},
        ts=ts,
    )


class EventFeatureTests(unittest.TestCase):
    """F-FEAT-11：事件特征，超预期/情绪/类型标签。"""

    def test_corporate_action_sentiment_by_action(self):
        body = EventFeatureBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ca_event("600000.SH", "dividend"), _ca_event("000001.SZ", "delisting")],
        )
        body.state = state
        self.assertEqual(2, len(out))
        by_subject = {item.subject: item for item in out}
        self.assertEqual(0.5, by_subject["600000.SH"].payload["sentiment"])
        self.assertEqual("dividend", by_subject["600000.SH"].payload["label"])
        self.assertEqual(-1.0, by_subject["000001.SZ"].payload["sentiment"])
        self.assertEqual("delisting", by_subject["000001.SZ"].payload["label"])

    def test_alt_data_sentiment_from_score(self):
        body = EventFeatureBody()
        state, out = body.fn(copy.deepcopy(body.state), [_alt_event("600000.SH", 0.6)])
        body.state = state
        self.assertEqual(0.6, out[0].payload["sentiment"])
        self.assertEqual("positive", out[0].payload["label"])
        self.assertEqual(0.0, out[0].payload["surprise"])  # 另类无数值序列

    def test_macro_surprise_zero_first_then_zscore(self):
        body = EventFeatureBody()
        state, out = body.fn(copy.deepcopy(body.state), [_macro_event("pmi", 50.0, ts=1.0)])
        self.assertEqual(0.0, out[0].payload["surprise"])  # 首见无历史
        state, out = body.fn(copy.deepcopy(state), [_macro_event("pmi", 50.0, ts=2.0)])
        self.assertEqual(0.0, out[0].payload["surprise"])  # 全等值 std=0
        state, out = body.fn(copy.deepcopy(state), [_macro_event("pmi", 49.0, ts=3.0)])
        state, out = body.fn(copy.deepcopy(state), [_macro_event("pmi", 51.0, ts=4.0)])
        body.state = state
        self.assertAlmostEqual(2.828427, out[0].payload["surprise"], places=5)  # (4/3)/(√2/3)=2√2

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            EventFeatureBody(history_window=0)
        dsl = {
            "streams": [
                {"name": "data.macro", "schema": ["data.macro"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "feature.event", "schema": ["feature.event"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 256},
            ],
            "bodies": [
                {
                    "id": "feature.event",
                    "type": "event_feature",
                    "subscribe": ["data.macro"],
                    "produce": ["feature.event"],
                    "params": {"history_window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "feature.event")
        self.assertEqual(12, node["params"]["history_window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "feature.event")
        self.assertEqual(["feature.event"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["feature.event"].stats()
        self.assertEqual(12, stats["history_window"])
        self.assertGreater(stats["indicators"], 0)  # 宏观指标历史
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


def _composite_event(symbol, composite, ts=1.0):
    return new_event(
        "Evt",
        "factor.composite",
        symbol,
        {"id": symbol, "composite": composite, "as_of": ts},
        {"body": "factor.combiner"},
        ts=ts,
    )


class MLInferenceTests(unittest.TestCase):
    """F-FEAT-12：模型推理，线性打分/显式权重/确定可回放。"""

    def test_linear_scoring_composite(self):
        body = MLInferenceBody()
        state, out = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 1.0)])
        body.state = state
        self.assertEqual(0.6, out[0].payload["prediction"])  # 0.6×1＋0＋0

    def test_linear_scoring_event_features(self):
        body = MLInferenceBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [new_event("Evt", "feature.event", "600000.SH",
                       {"id": "600000.SH", "sentiment": 0.5, "surprise": 1.5},
                       {"body": "feature.event"}, ts=1.0)],
        )
        body.state = state
        self.assertEqual(0.4, out[0].payload["prediction"])  # 0.2×0.5＋0.2×1.5

    def test_missing_feature_defaults_zero(self):
        body = MLInferenceBody(weights={"composite": 1.0, "unknown": 5.0})
        state, out = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 0.8)])
        body.state = state
        # unknown 键不在 payload → 取 0；预测只含 composite
        self.assertEqual(0.8, out[0].payload["prediction"])
        self.assertEqual({"composite": 0.8}, out[0].payload["features"])

    def test_deterministic_replay(self):
        body = MLInferenceBody()
        first = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 1.2)])
        second = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 1.2)])
        self.assertEqual(
            first[1][0].payload["prediction"],
            second[1][0].payload["prediction"],  # 同参数同输入同输出
        )

    def test_bias_and_version_carried(self):
        body = MLInferenceBody(bias=0.1, version="linear-v2")
        state, out = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 0.5)])
        body.state = state
        self.assertEqual(0.4, out[0].payload["prediction"])  # 0.6×0.5＋0.1
        self.assertEqual("linear-v2", out[0].payload["version"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            MLInferenceBody(weights={})  # 空权重表
        with self.assertRaises(ValueError):
            MLInferenceBody(version="")  # 空版本
        dsl = {
            "streams": [
                {"name": "factor.composite", "schema": ["factor.composite"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "feature.prediction", "schema": ["feature.prediction"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 128},
            ],
            "bodies": [
                {
                    "id": "feature.ml_inference",
                    "type": "ml_inference",
                    "subscribe": ["factor.composite"],
                    "produce": ["feature.prediction"],
                    "params": {"weights": {}},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "feature.ml_inference")
        self.assertEqual({"composite": 0.6, "sentiment": 0.2, "surprise": 0.2}, node["params"]["weights"])
        self.assertEqual("linear-v1", node["params"]["version"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "feature.ml_inference")
        self.assertEqual(["feature.prediction"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["feature.ml_inference"].stats()
        self.assertEqual("linear-v1", stats["version"])
        self.assertEqual(3, stats["features"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class RankingSignalTests(unittest.TestCase):
    """F-SIG-2：排序信号，截面前 N 买入后 N 卖出（cross_rank 接线）。"""

    def test_top_and_bottom_selected(self):
        body = RankingSignalBody()
        events = [
            _composite_event("600000.SH", 0.9, ts=1.0),
            _composite_event("000001.SZ", -0.3, ts=1.0),
            _composite_event("300750.SZ", 0.1, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        sides = {item.subject: item.payload["side"] for item in out}
        self.assertEqual({"buy": ["600000.SH"], "sell": ["000001.SZ"]}.keys().__len__(), 2)
        self.assertEqual("buy", sides["600000.SH"])  # 最高分买入
        self.assertEqual("sell", sides["000001.SZ"])  # 最低分卖出
        self.assertNotIn("300750.SZ", sides)  # 中间名次不产事件

    def test_rank_and_score_in_payload(self):
        body = RankingSignalBody()
        events = [
            _composite_event("600000.SH", 0.5, ts=1.0),
            _composite_event("000001.SZ", 0.1, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        by_side = {item.payload["side"]: item for item in out}
        self.assertEqual(1.0, by_side["buy"].payload["rank"])  # cross_rank 升序 0 基
        self.assertEqual(0.0, by_side["sell"].payload["rank"])
        self.assertEqual(0.5, by_side["buy"].payload["score"])
        self.assertEqual(0.1, by_side["sell"].payload["score"])

    def test_state_ranks_saved(self):
        body = RankingSignalBody()
        events = [
            _composite_event("600000.SH", 0.5, ts=1.0),
            _composite_event("000001.SZ", 0.1, ts=1.0),
        ]
        state, _ = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(2, body.stats()["ranked"])  # state 当前排名表点名
        self.assertGreater(body.stats()["events"], 0)

    def test_insufficient_cross_section_skipped(self):
        body = RankingSignalBody()
        state, out = body.fn(copy.deepcopy(body.state), [_composite_event("600000.SH", 0.5)])
        body.state = state
        self.assertEqual(0, len(out))  # 截面 < top_n+bottom_n 不出信号

    def test_tie_average_rank(self):
        body = RankingSignalBody()
        events = [
            _composite_event("600000.SH", 0.5, ts=1.0),
            _composite_event("000001.SZ", 0.5, ts=1.0),
            _composite_event("300750.SZ", 0.9, ts=1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        # 并列 0.5 平均名次 0.5：buy=300750(rank 2)，sell=并列中字典序小者
        buy = next(item for item in out if item.payload["side"] == "buy")
        self.assertEqual("300750.SZ", buy.subject)
        self.assertEqual(2.0, buy.payload["rank"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            RankingSignalBody(top_n=0)
        dsl = {
            "streams": [
                {"name": "factor.composite", "schema": ["factor.composite"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "signal.ranking", "schema": ["signal.ranking"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.ranking",
                    "type": "ranking_signal",
                    "subscribe": ["factor.composite"],
                    "produce": ["signal.ranking"],
                    "params": {"top_n": 0, "bottom_n": 1},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.ranking")
        self.assertEqual({"top_n": 1, "bottom_n": 1}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.ranking")
        self.assertEqual(["signal.ranking"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.ranking"].stats()
        self.assertEqual(1, stats["top_n"])
        self.assertEqual(1, stats["bottom_n"])
        self.assertGreater(stats["ranked"], 0)
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


def _timing_bar(symbol, close, ts=1.0):
    return new_event(
        "Evt",
        "market.bar.aligned",
        symbol,
        {"symbol": symbol, "close": close},
        {"body": "clean.time_aligner"},
        ts=ts,
    )


class TimingSignalTests(unittest.TestCase):
    """F-SIG-3：择时信号，宏观＋市场状态三态。"""

    @staticmethod
    def _pmi(value, ts=1.0):
        return new_event(
            "Evt",
            "data.macro",
            "pmi",
            {"indicator": "pmi", "value": value, "unit": "index", "as_of": ts},
            {"body": "data.macro_source"},
            ts=ts,
        )

    def test_flat_before_sma_warmup(self):
        body = TimingSignalBody(window=3)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [self._pmi(50.0), _timing_bar("600000.SH", 10.0), _timing_bar("000001.SZ", 20.0)],
        )
        body.state = state
        self.assertEqual("flat", out[0].payload["action"])  # PMI 中性＋SMA 未满窗
        self.assertEqual(0, out[0].payload["macro_bias"])
        self.assertEqual(0, out[0].payload["market_bias"])

    def test_reduce_when_both_negative(self):
        body = TimingSignalBody(window=2)
        state, _ = body.fn(copy.deepcopy(body.state), [_timing_bar("600000.SH", 10.0, ts=1.0)])
        state, _ = body.fn(copy.deepcopy(state), [_timing_bar("600000.SH", 10.0, ts=2.0)])
        state, out = body.fn(
            copy.deepcopy(state),
            [self._pmi(49.0), _timing_bar("600000.SH", 8.0, ts=3.0)],
        )
        body.state = state
        self.assertEqual("reduce", out[0].payload["action"])  # PMI<50＋下行
        self.assertEqual(-1, out[0].payload["macro_bias"])
        self.assertEqual(-1, out[0].payload["market_bias"])

    def test_add_when_uptrend_and_pmi_positive(self):
        body = TimingSignalBody(window=2)
        state, _ = body.fn(copy.deepcopy(body.state), [self._pmi(51.0), _timing_bar("600000.SH", 10.0, ts=1.0)])
        state, _ = body.fn(copy.deepcopy(state), [_timing_bar("600000.SH", 12.0, ts=2.0)])
        state, out = body.fn(copy.deepcopy(state), [_timing_bar("600000.SH", 14.0, ts=3.0)])
        body.state = state
        self.assertEqual("add", out[0].payload["action"])  # PMI>50＋上行
        self.assertEqual(1, out[0].payload["market_bias"])

    def test_flat_when_conflict(self):
        body = TimingSignalBody(window=2)
        state, _ = body.fn(copy.deepcopy(body.state), [self._pmi(49.0), _timing_bar("600000.SH", 10.0, ts=1.0)])
        state, _ = body.fn(copy.deepcopy(state), [_timing_bar("600000.SH", 12.0, ts=2.0)])
        state, out = body.fn(copy.deepcopy(state), [_timing_bar("600000.SH", 14.0, ts=3.0)])
        body.state = state
        self.assertEqual("flat", out[0].payload["action"])  # PMI<50 与上行相抵

    def test_no_bar_no_signal(self):
        body = TimingSignalBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._pmi(51.0)])
        body.state = state
        self.assertEqual(0, len(out))  # 本批无 bar 不产择时信号

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            TimingSignalBody(window=0)
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "signal.timing", "schema": ["signal.timing"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.timing",
                    "type": "timing_signal",
                    "subscribe": ["market.bar.aligned"],
                    "produce": ["signal.timing"],
                    "params": {"window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.timing")
        self.assertEqual(5, node["params"]["window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.timing")
        self.assertEqual(["signal.timing"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.timing"].stats()
        self.assertEqual(5, stats["window"])
        self.assertIsNotNone(stats["latest_pmi"])  # 链上 PMI 已发布
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


def _feature_event(symbol, sentiment=0.0, surprise=0.0, ts=1.0):
    return new_event(
        "Evt",
        "feature.event",
        symbol,
        {"id": symbol, "sentiment": sentiment, "surprise": surprise, "as_of": ts},
        {"body": "feature.event"},
        ts=ts,
    )


class EventDrivenSignalTests(unittest.TestCase):
    """F-SIG-4：事件驱动信号，双阈值触发＋冷却期。"""

    def test_sentiment_triggers_buy(self):
        body = EventDrivenSignalBody()
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", sentiment=0.5)])
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual("sentiment", out[0].payload["trigger"])

    def test_negative_sentiment_sells(self):
        body = EventDrivenSignalBody()
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", sentiment=-0.5)])
        body.state = state
        self.assertEqual("sell", out[0].payload["side"])

    def test_surprise_triggers_when_sentiment_calm(self):
        body = EventDrivenSignalBody()
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", surprise=1.5)])
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual("surprise", out[0].payload["trigger"])
        state, out = body.fn(copy.deepcopy(state), [_feature_event("000001.SZ", surprise=-1.5)])
        body.state = state
        self.assertEqual("sell", out[0].payload["side"])

    def test_below_threshold_ignored(self):
        body = EventDrivenSignalBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_feature_event("600000.SH", sentiment=0.1, surprise=0.5)],
        )
        body.state = state
        self.assertEqual(0, len(out))  # 双阈值均未破

    def test_cooldown_blocks_repeat(self):
        body = EventDrivenSignalBody(cooldown=3.0)
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", sentiment=0.5, ts=1.0)])
        self.assertEqual(1, len(out))
        state, out = body.fn(copy.deepcopy(state), [_feature_event("600000.SH", sentiment=0.6, ts=2.5)])
        body.state = state
        self.assertEqual(0, len(out))  # 1.5 < cooldown=3，重复触发被拦
        self.assertEqual(1, body.stats()["events"])

    def test_cooldown_expires(self):
        body = EventDrivenSignalBody(cooldown=3.0)
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", sentiment=0.5, ts=1.0)])
        self.assertEqual(1, len(out))
        state, out = body.fn(copy.deepcopy(state), [_feature_event("600000.SH", sentiment=0.5, ts=4.5)])
        body.state = state
        self.assertEqual(1, len(out))  # 3.5 >= cooldown，冷却过期放行
        self.assertEqual(2, body.stats()["events"])

    def test_cooldown_is_per_symbol(self):
        body = EventDrivenSignalBody(cooldown=3.0)
        state, out = body.fn(copy.deepcopy(body.state), [_feature_event("600000.SH", sentiment=0.5, ts=1.0)])
        state, out = body.fn(copy.deepcopy(state), [_feature_event("000001.SZ", sentiment=0.5, ts=1.5)])
        body.state = state
        self.assertEqual(1, len(out))  # 另一标的不受 600000 冷却约束

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            EventDrivenSignalBody(sentiment_threshold=0.0)  # 阈值必须为正
        with self.assertRaises(ValueError):
            EventDrivenSignalBody(cooldown=-1.0)  # 冷却期非负
        dsl = {
            "streams": [
                {"name": "feature.event", "schema": ["feature.event"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 128},
                {"name": "signal.event_driven", "schema": ["signal.event_driven"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.event_driven",
                    "type": "event_driven_signal",
                    "subscribe": ["feature.event"],
                    "produce": ["signal.event_driven"],
                    "params": {"sentiment_threshold": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.event_driven")
        self.assertEqual(0.3, node["params"]["sentiment_threshold"])
        self.assertEqual(3.0, node["params"]["cooldown"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.event_driven")
        self.assertEqual(["signal.event_driven"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.event_driven"].stats()
        self.assertEqual(0.3, stats["sentiment_threshold"])
        self.assertEqual(3.0, stats["cooldown"])
        self.assertGreater(stats["tracked"], 0)
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class MeanReversionSignalTests(unittest.TestCase):
    """F-SIG-5：均值回归信号，滚动 z 偏离反向交易。"""

    @staticmethod
    def _bars(closes, ts=1.0):
        return [
            new_event(
                "Evt",
                "market.bar.aligned",
                "600000.SH",
                {"symbol": "600000.SH", "close": close},
                {"body": "clean.time_aligner"},
                ts=ts + index,
            )
            for index, close in enumerate(closes)
        ]

    def test_high_deviation_sells(self):
        body = MeanReversionSignalBody(window=5, entry_z=1.0)
        closes = [10.0, 10.1, 9.9, 10.0, 12.0]  # 末值大幅上偏
        state, out = body.fn(copy.deepcopy(body.state), self._bars(closes))
        body.state = state
        self.assertEqual("sell", out[0].payload["side"])
        self.assertGreater(out[0].payload["z"], 1.0)

    def test_low_deviation_buys(self):
        body = MeanReversionSignalBody(window=5, entry_z=1.0)
        closes = [10.0, 9.9, 10.1, 10.0, 8.0]  # 末值大幅下偏
        state, out = body.fn(copy.deepcopy(body.state), self._bars(closes))
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertLess(out[0].payload["z"], -1.0)

    def test_within_band_ignored(self):
        body = MeanReversionSignalBody(window=5, entry_z=5.0)  # 极宽带
        closes = [10.0, 10.1, 9.9, 10.0, 10.05]
        state, out = body.fn(copy.deepcopy(body.state), self._bars(closes))
        body.state = state
        self.assertEqual(0, len(out))  # |z|<entry_z 带内不动

    def test_warmup_no_signal(self):
        body = MeanReversionSignalBody(window=5, entry_z=0.1)
        state, out = body.fn(copy.deepcopy(body.state), self._bars([10.0, 10.5, 20.0]))
        body.state = state
        self.assertEqual(0, len(out))  # 未满窗无均值可依

    def test_flat_price_no_signal(self):
        body = MeanReversionSignalBody(window=5, entry_z=0.1)
        state, out = body.fn(copy.deepcopy(body.state), self._bars([10.0] * 5))
        body.state = state
        self.assertEqual(0, len(out))  # std≈0 偏离度未定义

    def test_window_rolls_per_symbol(self):
        body = MeanReversionSignalBody(window=3, entry_z=10.0)
        state, _ = body.fn(copy.deepcopy(body.state), self._bars([10.0, 10.0, 10.0]))
        # 窗口满 3 后第 4 个值入窗挤掉最旧
        state, out = body.fn(copy.deepcopy(state), self._bars([10.0], ts=4.0))
        body.state = state
        self.assertEqual(0, len(out))
        self.assertEqual(3, len(body.state["closes"]["600000.SH"]))

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            MeanReversionSignalBody(window=0)
        with self.assertRaises(ValueError):
            MeanReversionSignalBody(entry_z=0.0)
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "signal.mean_reversion", "schema": ["signal.mean_reversion"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.mean_reversion",
                    "type": "mean_reversion_signal",
                    "subscribe": ["market.bar.aligned"],
                    "produce": ["signal.mean_reversion"],
                    "params": {"window": 0, "entry_z": 1.5},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.mean_reversion")
        self.assertEqual(10, node["params"]["window"])
        self.assertEqual(1.5, node["params"]["entry_z"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.mean_reversion")
        self.assertEqual(["signal.mean_reversion"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.mean_reversion"].stats()
        self.assertEqual(10, stats["window"])
        self.assertEqual(1.5, stats["entry_z"])
        self.assertGreater(stats["symbols"], 0)
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


def _ranking_event(symbol, side, score=0.5, ts=1.0):
    return new_event(
        "Evt",
        "signal.ranking",
        symbol,
        {"id": symbol, "side": side, "score": score, "as_of": ts},
        {"body": "signal.ranking"},
        ts=ts,
    )


class SignalSmootherTests(unittest.TestCase):
    """F-SIG-7：信号平滑，历史窗口多数表决。"""

    def test_majority_buy_forwarded(self):
        body = SignalSmootherBody(window=3)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("600000.SH", "buy", ts=2.0),
             _ranking_event("600000.SH", "sell", ts=3.0)],
        )
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual({"buy": 2, "sell": 1}, out[0].payload["votes"])

    def test_majority_sell_forwarded(self):
        body = SignalSmootherBody(window=3)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "sell", ts=1.0), _ranking_event("600000.SH", "buy", ts=2.0),
             _ranking_event("600000.SH", "sell", ts=3.0)],
        )
        body.state = state
        self.assertEqual("sell", out[0].payload["side"])

    def test_no_majority_suppressed(self):
        body = SignalSmootherBody(window=2)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("600000.SH", "sell", ts=2.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))  # 1:1 无多数，抑制抖动

    def test_warmup_no_forward(self):
        body = SignalSmootherBody(window=3)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("600000.SH", "buy", ts=2.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))  # 未满窗不平滑

    def test_window_rolls(self):
        body = SignalSmootherBody(window=3)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("600000.SH", "buy", ts=2.0),
             _ranking_event("600000.SH", "buy", ts=3.0)],
        )
        self.assertEqual(1, len(out))
        # 第 4 条 sell 入窗挤掉最旧 buy：剩 buy,buy,sell → 仍多数 buy
        state, out = body.fn(copy.deepcopy(state), [_ranking_event("600000.SH", "sell", ts=4.0)])
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual(3, len(body.state["history"]["600000.SH"]))

    def test_symbols_tracked_independently(self):
        body = SignalSmootherBody(window=2)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("000001.SZ", "sell", ts=1.0),
             _ranking_event("600000.SH", "buy", ts=2.0), _ranking_event("000001.SZ", "sell", ts=2.0)],
        )
        body.state = state
        sides = {item.subject: item.payload["side"] for item in out}
        self.assertEqual("buy", sides["600000.SH"])
        self.assertEqual("sell", sides["000001.SZ"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            SignalSmootherBody(window=0)
        dsl = {
            "streams": [
                {"name": "signal.ranking", "schema": ["signal.ranking"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "signal.smoothed", "schema": ["signal.smoothed"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.smoother",
                    "type": "signal_smoother",
                    "subscribe": ["signal.ranking"],
                    "produce": ["signal.smoothed"],
                    "params": {"window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.smoother")
        self.assertEqual(3, node["params"]["window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.smoother")
        self.assertEqual(["signal.smoothed"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.smoother"].stats()
        self.assertEqual(3, stats["window"])
        self.assertGreater(stats["tracked"], 0)
        self.assertGreater(stats["events"], 0)  # 旁路上旁路真实产出
        json.dumps(stats)


def _timing_signal_event(action, ts=1.0):
    return new_event(
        "Evt",
        "signal.timing",
        "timing",
        {"id": "timing", "action": action, "as_of": ts},
        {"body": "signal.timing"},
        ts=ts,
    )


class SignalConflictResolverTests(unittest.TestCase):
    """F-SIG-8：信号冲突消解，双源加权投票。"""

    def test_timing_weight_overrides_conflict(self):
        body = SignalConflictResolverBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _timing_signal_event("reduce", ts=1.0)],
        )
        body.state = state
        # buy(+1×1) vs reduce(-1×2) → -1：择时权重高，矛盾消解为 sell
        self.assertEqual("sell", out[0].payload["side"])
        self.assertEqual(-1.0, out[0].payload["score"])

    def test_aligned_sources_accumulate(self):
        body = SignalConflictResolverBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _timing_signal_event("add", ts=1.0)],
        )
        body.state = state
        # buy(+1×1)＋add(+1×2) → +3 同向叠加
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual(3.0, out[0].payload["score"])

    def test_flat_when_cancelled(self):
        body = SignalConflictResolverBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _ranking_event("000001.SZ", "sell", ts=1.0),
             _timing_signal_event("flat", ts=1.0)],
        )
        body.state = state
        # ranking 自身相抵＋timing 中性 → 0 恰抵消出 flat
        self.assertEqual("flat", out[0].payload["side"])
        self.assertEqual(0.0, out[0].payload["score"])

    def test_no_signal_no_output(self):
        body = SignalConflictResolverBody()
        state, out = body.fn(copy.deepcopy(body.state), [])
        body.state = state
        self.assertEqual(0, len(out))  # 空批不消解

    def test_unknown_side_ignored(self):
        body = SignalConflictResolverBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [new_event("Evt", "signal.ranking", "600000.SH",
                       {"id": "600000.SH", "side": "unknown"}, {"body": "signal.ranking"}, ts=1.0)],
        )
        body.state = state
        self.assertEqual(0, len(out))  # 未知方向不投票

    def test_custom_weights(self):
        body = SignalConflictResolverBody(weights={"signal.ranking": 3.0, "signal.timing": 1.0})
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_ranking_event("600000.SH", "buy", ts=1.0), _timing_signal_event("reduce", ts=1.0)],
        )
        body.state = state
        # 自定义权重后选股赢：+3-1=+2
        self.assertEqual("buy", out[0].payload["side"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            SignalConflictResolverBody(weights={})
        dsl = {
            "streams": [
                {"name": "signal.ranking", "schema": ["signal.ranking"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "signal.timing", "schema": ["signal.timing"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "signal.resolved", "schema": ["signal.resolved"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.conflict_resolver",
                    "type": "signal_conflict_resolver",
                    "subscribe": ["signal.ranking", "signal.timing"],
                    "produce": ["signal.resolved"],
                    "params": {"weights": {}},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.conflict_resolver")
        self.assertEqual({"signal.ranking": 1.0, "signal.timing": 2.0}, node["params"]["weights"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.conflict_resolver")
        self.assertEqual(["signal.resolved"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.conflict_resolver"].stats()
        self.assertEqual(2, stats["sources"])
        self.assertGreater(stats["events"], 0)  # 双源真实产出
        json.dumps(stats)


def _smoothed_event(symbol, side, ts=1.0):
    return new_event(
        "Evt",
        "signal.smoothed",
        symbol,
        {"id": symbol, "side": side, "as_of": ts},
        {"body": "signal.smoother"},
        ts=ts,
    )


class SignalDecayTests(unittest.TestCase):
    """F-SIG-9：信号衰减，按龄指数衰减＋过期强制退出。"""

    def test_new_signal_full_strength(self):
        body = SignalDecayBody()
        state, out = body.fn(copy.deepcopy(body.state), [_smoothed_event("600000.SH", "buy", ts=1.0)])
        body.state = state
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual(1.0, out[0].payload["strength"])
        self.assertEqual(0.0, out[0].payload["age"])

    def test_decay_with_age(self):
        body = SignalDecayBody(half_life=10.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_smoothed_event("600000.SH", "buy", ts=1.0)])
        state, out = body.fn(copy.deepcopy(state), [_smoothed_event("600000.SH", "buy", ts=11.0)])
        body.state = state
        # 持有一个半衰期 → 强度减半
        self.assertEqual("buy", out[0].payload["side"])
        self.assertEqual(10.0, out[0].payload["age"])
        self.assertAlmostEqual(0.5, out[0].payload["strength"], places=6)

    def test_exit_when_expired(self):
        body = SignalDecayBody(half_life=5.0, min_strength=0.1)
        state, _ = body.fn(copy.deepcopy(body.state), [_smoothed_event("600000.SH", "buy", ts=1.0)])
        # 5 个半衰期 → strength=1/32 < 0.1 → 强制退出
        state, out = body.fn(copy.deepcopy(state), [_smoothed_event("600000.SH", "buy", ts=26.0)])
        body.state = state
        self.assertEqual("exit", out[0].payload["side"])
        self.assertLess(out[0].payload["strength"], 0.1)

    def test_side_change_resets_age(self):
        body = SignalDecayBody(half_life=5.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_smoothed_event("600000.SH", "buy", ts=1.0)])
        state, out = body.fn(copy.deepcopy(state), [_smoothed_event("600000.SH", "sell", ts=30.0)])
        body.state = state
        # 方向翻转重置年龄，满强度转发新方向
        self.assertEqual("sell", out[0].payload["side"])
        self.assertEqual(0.0, out[0].payload["age"])
        self.assertEqual(1.0, out[0].payload["strength"])

    def test_stale_side_keeps_decaying(self):
        body = SignalDecayBody(half_life=10.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_smoothed_event("600000.SH", "buy", ts=1.0)])
        state, _ = body.fn(copy.deepcopy(state), [_smoothed_event("600000.SH", "buy", ts=6.0)])
        state, out = body.fn(copy.deepcopy(state), [_smoothed_event("600000.SH", "buy", ts=11.0)])
        body.state = state
        # 年龄自首发起算：10 拍 → 恰一个半衰期
        self.assertEqual(10.0, out[0].payload["age"])
        self.assertAlmostEqual(0.5, out[0].payload["strength"], places=6)

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            SignalDecayBody(half_life=0.0)  # 半衰期必须为正
        with self.assertRaises(ValueError):
            SignalDecayBody(min_strength=0.0)  # 失效阈值开区间
        dsl = {
            "streams": [
                {"name": "signal.smoothed", "schema": ["signal.smoothed"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "signal.decayed", "schema": ["signal.decayed"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "signal.decay",
                    "type": "signal_decay",
                    "subscribe": ["signal.smoothed"],
                    "produce": ["signal.decayed"],
                    "params": {"half_life": 0.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "signal.decay")
        self.assertEqual(10.0, node["params"]["half_life"])
        self.assertEqual(0.1, node["params"]["min_strength"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "signal.decay")
        self.assertEqual(["signal.decayed"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["signal.decay"].stats()
        self.assertEqual(10.0, stats["half_life"])
        self.assertEqual(0.1, stats["min_strength"])
        self.assertGreater(stats["tracked"], 0)  # 信号年龄表
        self.assertGreater(stats["events"], 0)  # 旁路上旁路真实产出
        json.dumps(stats)


if __name__ == "__main__":
    unittest.main()
