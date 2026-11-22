"""任务 8 算子库第二批行为测试：F-CLEAN 域清洗算子（矩阵执行计划 §4.2）。

F-CLEAN-2 MissingValueHandlerBody：缺失值填充或显式标记四策略
（ffill 前值 / mean 窗口均值 / interp 前后中点 / mark 显式标记），
有效值才进历史；strict_date=True 时 date 缺失同样显式标记
（默认由 TimeAligner 对齐键兜底）。

F-CLEAN-3 OutlierDetectorBody：滚动 z-score（均值/标准差/中位数）
检测异常，mark 带标记转发、drop 仅告警不转发，两种动作都产出
clean.outlier.alert 告警，不悄悄改数据。

F-CLEAN-5 FieldNormalizerBody：映射表（配置）统一代码格式、
货币与单位；symbol_rule="suffix" 自动补裸 6 位代码交易所后缀，
替换原值记入 symbol_raw/currency_raw/unit_raw。

F-CLEAN-6 DeduplicatorBody：幂等键集合（带 TTL）按重连/重放
去重；显式 dedup_key 优先，否则 (id,date,close,volume) 生成；
键集合有界，超限先清过期再 LRU 淘汰。

F-CLEAN-7 LookaheadCheckerBody：事件时间戳晚于当前处理时间
（clock.time 的 now）即告警；flag 标记转发（advisory 默认）、
block 拦截；两趟处理防同拍时钟/行情混排误报。

F-CLEAN-8 SurvivorshipAdjusterBody：退市股票列表（配置）＋
历史成分（逐标的 last_seen）；退市股票照常进入
data.survivorship.view 历史视图并带 delisted 标记。

F-DATA-2 FundamentalSourceBody：财报/股本变动合成源
（market.session 节拍），point-in-time as_of＝事件时间，报告期
随 index 前进，缺失标记收齐即清；数值由标的哈希确定性合成。

F-DATA-3 AltDataSourceBody：另类数据合成源，分数（-1..1）＋
标签（±0.15 阈值）＋版本＋置信度；批次低频（index//24）更新。

F-DATA-4 MacroSourceBody：宏观指标（利率/通胀/PMI/汇率）按
index%len 轮换发布；state 维护各指标最新值与下次发布拍。

F-DATA-5 CorporateActionSourceBody：分红/拆股/退市公告两阶段
（announced→pending，effective_index 到→processed）；同标的
未生效不重叠公告。

F-DATA-7 IndexConstituentSourceBody：首个节拍初始成分全进
（add，index 不必从 0 起），此后 period 拍一轮两轮一组同标
的移除→加回交替；当前成分＋逐标的进出历史双账。

F-DATA-8 DataSnapshotterBody：订阅五条数据流（基本面/另类/
宏观/公司行为/指数成分），每批聚合成一条带版本号的
DataSnapshotEvent；state 保存最新全量快照（权威版本）。

F-FEAT-1 尾项 TurnoverFactorBody：换手率＝成交量/流通股本
（data.fundamental 的 float_shares），成分内（data.index_
membership）窗口滚动均值为因子值；窗口参数化（默认 5），
股本未到 missing 跳过。
"""

from __future__ import annotations

import copy
import json
import unittest

from backtest.runner import build_system
from bodies.business import (
    AltDataSourceBody,
    CorporateActionSourceBody,
    DataSnapshotterBody,
    DeduplicatorBody,
    FieldNormalizerBody,
    FundamentalSourceBody,
    IndexConstituentSourceBody,
    LookaheadCheckerBody,
    MacroSourceBody,
    MissingValueHandlerBody,
    OutlierDetectorBody,
    SurvivorshipAdjusterBody,
    TurnoverFactorBody,
)
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError, compile_graph
from engine.envelope import new_event


def _bar(symbol, close, ts=1.0, date="2024-01-02", volume=100.0, missing=None):
    payload = {
        "id": symbol,
        "date": date,
        "open": close,
        "high": close,
        "low": close,
        "close": close,
        "volume": volume,
    }
    for field in missing or []:
        payload[field] = None
    return new_event(
        "Evt",
        "market.bar.aligned",
        symbol,
        payload,
        {"body": "clean.time_aligner"},
        ts=ts,
    )


class MissingValueTests(unittest.TestCase):
    """F-CLEAN-2：缺失值要么填充要么显式标记，不静默忽略。"""

    def test_ffill_fills_missing_close(self):
        body = MissingValueHandlerBody(strategy="ffill")
        state, _ = body.fn(copy.deepcopy(body.state), [_bar("AAA.SH", 10.0)])
        state, out = body.fn(
            state, [_bar("AAA.SH", 10.0, ts=2.0, date="2024-01-03", missing=["close"])]
        )
        self.assertEqual(10.0, out[-1].payload["close"])
        self.assertEqual(["close"], out[-1].payload["filled"])

    def test_mean_uses_window_average(self):
        body = MissingValueHandlerBody(strategy="mean")
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_bar("AAA.SH", 10.0), _bar("AAA.SH", 20.0, ts=2.0, date="2024-01-03")],
        )
        state, out = body.fn(
            state, [_bar("AAA.SH", 10.0, ts=3.0, date="2024-01-04", missing=["close"])]
        )
        self.assertAlmostEqual(15.0, out[-1].payload["close"], places=6)
        self.assertEqual(["close"], out[-1].payload["filled"])

    def test_interp_midpoint_settles_on_next_bar(self):
        body = MissingValueHandlerBody(strategy="interp")
        state, _ = body.fn(copy.deepcopy(body.state), [_bar("AAA.SH", 10.0)])
        state, out = body.fn(
            state,
            [_bar("AAA.SH", 10.0, ts=2.0, date="2024-01-03", missing=["close"])],
        )
        self.assertEqual(0, len(out))  # 缺失事件缓冲，不立即放行
        body.state = state
        self.assertEqual(1, body.stats()["pending"])
        state, out = body.fn(state, [_bar("AAA.SH", 20.0, ts=3.0, date="2024-01-04")])
        self.assertEqual(2, len(out))  # 插值事件先放行，触发事件随后
        self.assertAlmostEqual(15.0, out[0].payload["close"], places=6)
        self.assertEqual(["close"], out[0].payload["filled"])
        self.assertEqual(20.0, out[1].payload["close"])
        body.state = state
        self.assertEqual(0, body.stats()["pending"])

    def test_mark_flags_without_fill(self):
        body = MissingValueHandlerBody(strategy="mark")
        state, _ = body.fn(copy.deepcopy(body.state), [_bar("AAA.SH", 10.0)])
        state, out = body.fn(
            state,
            [_bar("AAA.SH", 10.0, ts=2.0, date="2024-01-03", missing=["close"])],
        )
        body.state = state
        self.assertIn("close", out[-1].payload["missing"])
        self.assertNotIn("filled", out[-1].payload)
        self.assertEqual(1, body.stats()["marked"])

    def test_no_history_marks(self):
        body = MissingValueHandlerBody(strategy="ffill")
        state, out = body.fn(
            copy.deepcopy(body.state), [_bar("AAA.SH", 10.0, missing=["close"])]
        )
        body.state = state
        self.assertIn("close", out[-1].payload["missing"])
        self.assertEqual(1, body.stats()["marked"])

    def test_strict_date_marks_missing_date(self):
        body = MissingValueHandlerBody(strategy="ffill", strict_date=True)
        state, _ = body.fn(copy.deepcopy(body.state), [_bar("AAA.SH", 10.0)])
        state, out = body.fn(state, [_bar("AAA.SH", 11.0, ts=2.0, date="")])
        body.state = state
        self.assertIn("date", out[-1].payload["missing"])

    def test_default_ignores_missing_date(self):
        body = MissingValueHandlerBody(strategy="ffill")
        state, _ = body.fn(copy.deepcopy(body.state), [_bar("AAA.SH", 10.0)])
        state, out = body.fn(state, [_bar("AAA.SH", 11.0, ts=2.0, date="")])
        body.state = state
        self.assertNotIn("missing", out[-1].payload)
        self.assertEqual(0, body.stats()["marked"])

    def test_interp_overflow_degrades_to_mark(self):
        body = MissingValueHandlerBody(strategy="interp", max_pending=2)
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _bar("AAA.SH", 10.0, ts=2.0, date="2024-01-03", missing=["close"]),
                _bar("AAA.SH", 10.0, ts=3.0, date="2024-01-04", missing=["close"]),
                _bar("AAA.SH", 10.0, ts=4.0, date="2024-01-05", missing=["close"]),
            ],
        )
        body.state = state
        self.assertEqual(1, len(out))  # 超上限的最老一条降级标记放行
        self.assertIn("close", out[0].payload["missing"])
        self.assertEqual(2, body.stats()["pending"])

    def test_invalid_strategy_raises(self):
        with self.assertRaises(ValueError):
            MissingValueHandlerBody(strategy="zero")
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "market.bar.filled", "schema": ["market.bar.filled"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "clean.missing_value",
                    "type": "missing_value",
                    "subscribe": ["market.bar.aligned"],
                    "produce": ["market.bar.filled"],
                    "params": {"strategy": "zero"},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.missing_value")
        self.assertEqual("ffill", node["params"]["strategy"])
        self.assertEqual(["open", "high", "low", "close", "volume"], node["params"]["fields"])
        self.assertFalse(node["params"]["strict_date"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.missing_value")
        self.assertEqual("ffill", body.strategy)
        self.assertEqual(20, body.window)
        self.assertEqual(["market.bar.filled"], body.out_kinds)

    def test_chain_integration_clean_data_passthrough(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.missing_value"].stats()
        self.assertGreater(stats["passed"], 0)
        self.assertEqual(0, stats["filled"])
        self.assertEqual(0, stats["marked"])
        json.dumps(stats)


class OutlierDetectorTests(unittest.TestCase):
    """F-CLEAN-3：滚动 z-score 标记或剔除异常值，并产出告警。"""

    @staticmethod
    def _feed(body, state, closes, symbol="AAA.SH", start_ts=1.0):
        out_all = []
        for idx, close in enumerate(closes):
            state, out = body.fn(state, [_bar(symbol, close, ts=start_ts + idx)])
            out_all.extend(out)
        return state, out_all

    def test_mark_action_flags_and_alerts(self):
        body = OutlierDetectorBody(k=1.5, min_points=5, action="mark")
        state, out = self._feed(
            body,
            copy.deepcopy(body.state),
            [10.0, 10.1, 10.2, 10.1, 10.2, 20.0],
        )
        scored = [event for event in out if event.kind == "market.bar.scored"]
        alerts = [event for event in out if event.kind == "clean.outlier.alert"]
        self.assertEqual(6, len(scored))  # mark 不剔除，事件全转发
        self.assertEqual(1, len(alerts))
        self.assertIn("close", scored[-1].payload["outlier"])
        self.assertGreater(alerts[0].payload["zscores"]["close"], 1.5)
        self.assertIn("mean", alerts[0].payload["rolling"]["close"])
        self.assertIn("std", alerts[0].payload["rolling"]["close"])
        self.assertIn("median", alerts[0].payload["rolling"]["close"])

    def test_drop_action_suppresses_event(self):
        body = OutlierDetectorBody(k=1.5, min_points=5, action="drop")
        state, out = self._feed(
            body,
            copy.deepcopy(body.state),
            [10.0, 10.1, 10.2, 10.1, 10.2, 20.0],
        )
        scored = [event for event in out if event.kind == "market.bar.scored"]
        alerts = [event for event in out if event.kind == "clean.outlier.alert"]
        self.assertEqual(5, len(scored))  # 异常事件不转发
        self.assertEqual(1, len(alerts))
        body.state = state
        self.assertEqual(1, body.stats()["dropped"])

    def test_stable_series_no_alerts(self):
        body = OutlierDetectorBody(k=3.0, min_points=5)
        state, out = self._feed(
            body, copy.deepcopy(body.state), [10.0, 10.1, 10.2, 10.1, 10.0, 10.2]
        )
        alerts = [event for event in out if event.kind == "clean.outlier.alert"]
        self.assertEqual(0, len(alerts))
        scored = [event for event in out if event.kind == "market.bar.scored"]
        self.assertEqual(6, len(scored))

    def test_below_min_points_no_detection(self):
        body = OutlierDetectorBody(k=1.0, min_points=5)
        state, out = self._feed(
            body, copy.deepcopy(body.state), [10.0, 10.1, 100.0]
        )
        alerts = [event for event in out if event.kind == "clean.outlier.alert"]
        self.assertEqual(0, len(alerts))  # 样本不足不判定

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            OutlierDetectorBody(k=0.0)
        with self.assertRaises(ValueError):
            OutlierDetectorBody(action="zero")
        with self.assertRaises(ValueError):
            OutlierDetectorBody(min_points=25, window=20)
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "market.bar.scored", "schema": ["market.bar.scored"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "clean.outlier.alert", "schema": ["clean.outlier.alert"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "clean.outlier_detector",
                    "type": "outlier_detector",
                    "subscribe": ["market.bar.aligned"],
                    "produce": ["market.bar.scored", "clean.outlier.alert"],
                    "params": {"action": "zero"},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.outlier_detector")
        self.assertEqual(["close"], node["params"]["fields"])
        self.assertEqual("mark", node["params"]["action"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.outlier_detector")
        self.assertEqual(3.0, body.k)
        self.assertEqual(20, body.window)
        self.assertEqual(["market.bar.scored", "clean.outlier.alert"], body.out_kinds)

    def test_chain_integration_synthetic_no_alerts(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.outlier_detector"].stats()
        self.assertGreater(stats["passed"], 0)
        self.assertEqual(0, stats["alerts"])
        json.dumps(stats)


def _raw_bar(symbol, ts=1.0, **extra):
    payload = {
        "id": symbol,
        "open": 10.0,
        "high": 10.5,
        "low": 9.5,
        "close": 10.0,
        "volume": 300,
    }
    payload.update(extra)
    return new_event(
        "Evt",
        "market.bar",
        symbol,
        payload,
        {"body": "data.market_source"},
        ts=ts,
    )


def _routed_bar(symbol, ts=1.0, **extra):
    payload = {
        "id": symbol,
        "date": "2024-01-02",
        "open": 10.0,
        "high": 10.5,
        "low": 9.5,
        "close": 10.0,
        "volume": 300,
    }
    payload.update(extra)
    return new_event(
        "Evt",
        "market.bar.routed",
        symbol,
        payload,
        {"body": "data.bar_router"},
        ts=ts,
    )


class DeduplicatorTests(unittest.TestCase):
    """F-CLEAN-6：幂等键集合（带 TTL）按重连/重放去重。"""

    def test_first_event_passes_duplicate_dropped(self):
        body = DeduplicatorBody()
        state, out = body.fn(copy.deepcopy(body.state), [_routed_bar("AAA.SH")])
        self.assertEqual(1, len(out))
        state, out = body.fn(state, [_routed_bar("AAA.SH", ts=2.0)])
        body.state = state
        self.assertEqual(0, len(out))  # 同键在 TTL 内重复，丢弃
        self.assertEqual(1, body.stats()["passed"])
        self.assertEqual(1, body.stats()["dropped"])

    def test_ttl_expiry_allows_repass(self):
        body = DeduplicatorBody(ttl=10.0)
        state, _ = body.fn(copy.deepcopy(body.state), [_routed_bar("AAA.SH", ts=1.0)])
        state, out = body.fn(state, [_routed_bar("AAA.SH", ts=20.0)])
        body.state = state
        self.assertEqual(1, len(out))  # 超过 TTL，键过期可再次通过
        self.assertEqual(0, body.stats()["dropped"])

    def test_distinct_events_all_pass(self):
        body = DeduplicatorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _routed_bar("AAA.SH"),
                _routed_bar("BBB.SH", ts=2.0),
                _routed_bar("AAA.SH", ts=3.0, close=11.0),
            ],
        )
        self.assertEqual(3, len(out))  # (id,date,close,volume) 不同即不同键

    def test_explicit_dedup_key_wins(self):
        body = DeduplicatorBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [
                _routed_bar("AAA.SH", dedup_key="K1"),
                _routed_bar("BBB.SH", ts=2.0, dedup_key="K1"),
            ],
        )
        body.state = state
        self.assertEqual(1, len(out))  # 显式 dedup_key 相同即重复，与内容无关
        self.assertEqual(1, body.stats()["dropped"])

    def test_max_keys_evicts_oldest(self):
        body = DeduplicatorBody(max_keys=2)
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [_routed_bar("AAA.SH", ts=1.0), _routed_bar("BBB.SH", ts=2.0)],
        )
        state, out = body.fn(state, [_routed_bar("CCC.SH", ts=3.0)])
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual(2, body.stats()["keys"])  # 有界：最旧键被淘汰
        state, out = body.fn(state, [_routed_bar("AAA.SH", ts=4.0)])
        body.state = state
        self.assertEqual(1, len(out))  # AAA 键已被淘汰，可再次通过

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            DeduplicatorBody(ttl=0.0)
        with self.assertRaises(ValueError):
            DeduplicatorBody(max_keys=0)
        dsl = {
            "streams": [
                {"name": "market.bar.routed", "schema": ["market.bar.routed"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "market.bar.dedup", "schema": ["market.bar.dedup"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "clean.deduplicator",
                    "type": "deduplicator",
                    "subscribe": ["market.bar.routed"],
                    "produce": ["market.bar.dedup"],
                    "params": {"ttl": -1.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.deduplicator")
        self.assertEqual(300.0, node["params"]["ttl"])
        self.assertEqual(4096, node["params"]["max_keys"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.deduplicator")
        self.assertEqual(300.0, body.ttl)
        self.assertEqual(["market.bar.dedup"], body.out_kinds)

    def test_chain_integration_synthetic_unique(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.deduplicator"].stats()
        self.assertGreater(stats["passed"], 0)
        self.assertEqual(0, stats["dropped"])
        json.dumps(stats)


class LookaheadCheckerTests(unittest.TestCase):
    """F-CLEAN-7：事件时间戳晚于当前处理时间即告警，flag 标记/block 拦截。"""

    @staticmethod
    def _clock(now, ts=None):
        return new_event(
            "Evt",
            "clock.time",
            "clock.source",
            {"mode": "backtest", "now": now, "tick": 1, "ts": float(now)},
            {"body": "clock.source"},
            ts=float(now if ts is None else ts),
        )

    @staticmethod
    def _aligned(symbol, ts):
        return new_event(
            "Evt",
            "market.bar.aligned",
            symbol,
            {"id": symbol, "date": "2024-01-02", "close": 10.0, "volume": 100},
            {"body": "clean.time_aligner"},
            ts=float(ts),
        )

    def test_future_event_flagged_and_forwarded(self):
        body = LookaheadCheckerBody(action="flag")
        state, out = body.fn(
            copy.deepcopy(body.state), [self._clock(100.0), self._aligned("AAA.SH", 120.0)]
        )
        checked = [e for e in out if e.kind == "market.bar.checked"]
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        self.assertEqual(1, len(alerts))  # ts > now：违规告警
        self.assertEqual(20.0, alerts[0].payload["excess"])
        self.assertEqual(1, len(checked))  # flag：advisory 转发
        self.assertTrue(checked[0].payload["lookahead"])
        body.state = state
        self.assertEqual(1, body.stats()["violations"])

    def test_block_action_suppresses_event(self):
        body = LookaheadCheckerBody(action="block")
        state, out = body.fn(
            copy.deepcopy(body.state), [self._clock(100.0), self._aligned("AAA.SH", 120.0)]
        )
        checked = [e for e in out if e.kind == "market.bar.checked"]
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        self.assertEqual(1, len(alerts))  # 告警照常产出
        self.assertEqual(0, len(checked))  # block：违规拦截不转发
        body.state = state
        self.assertEqual(1, body.stats()["blocked"])

    def test_current_and_past_events_pass(self):
        body = LookaheadCheckerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [self._clock(100.0), self._aligned("AAA.SH", 100.0), self._aligned("BBB.SH", 80.0)],
        )
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        checked = [e for e in out if e.kind == "market.bar.checked"]
        self.assertEqual(2, len(checked))  # ts <= now：通过
        self.assertEqual(0, len(alerts))
        for event in checked:
            self.assertNotIn("lookahead", event.payload)

    def test_tolerance_allows_small_excess(self):
        body = LookaheadCheckerBody(tolerance=30.0)
        state, out = body.fn(
            copy.deepcopy(body.state), [self._clock(100.0), self._aligned("AAA.SH", 120.0)]
        )
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        self.assertEqual(0, len(alerts))  # 容差内放行

    def test_mixed_order_updates_now_first(self):
        body = LookaheadCheckerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [self._aligned("AAA.SH", 120.0), self._clock(120.0)],
        )
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        self.assertEqual(0, len(alerts))  # 两趟处理：同拍混排先更新 now 再检查

    def test_no_clock_yet_passes(self):
        body = LookaheadCheckerBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._aligned("AAA.SH", 120.0)])
        checked = [e for e in out if e.kind == "market.bar.checked"]
        alerts = [e for e in out if e.kind == "clean.lookahead.alert"]
        self.assertEqual(1, len(checked))  # 尚无当前处理时间：放行不告警
        self.assertEqual(0, len(alerts))
        body.state = state
        self.assertIsNone(body.stats()["now"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            LookaheadCheckerBody(tolerance=-1.0)
        with self.assertRaises(ValueError):
            LookaheadCheckerBody(action="zero")
        dsl = {
            "streams": [
                {"name": "clock.time", "schema": ["clock.time"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "market.bar.checked", "schema": ["market.bar.checked"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "clean.lookahead.alert", "schema": ["clean.lookahead.alert"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "clean.lookahead_checker",
                    "type": "lookahead_checker",
                    "subscribe": ["clock.time", "market.bar.aligned"],
                    "produce": ["market.bar.checked", "clean.lookahead.alert"],
                    "params": {"action": "zero"},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.lookahead_checker")
        self.assertEqual(0.0, node["params"]["tolerance"])
        self.assertEqual("flag", node["params"]["action"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.lookahead_checker")
        self.assertEqual("flag", body.action)
        self.assertEqual(["market.bar.checked", "clean.lookahead.alert"], body.out_kinds)

    def test_chain_integration_clock_matches_bars(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.lookahead_checker"].stats()
        self.assertGreater(stats["checked"], 0)
        self.assertEqual(0, stats["violations"])  # 合成链时钟与行情同拍同刻
        json.dumps(stats)


class SurvivorshipAdjusterTests(unittest.TestCase):
    """F-CLEAN-8：历史成分与退市列表，历史视图包含已退市股票。"""

    @staticmethod
    def _aligned(symbol, ts):
        return new_event(
            "Evt",
            "market.bar.aligned",
            symbol,
            {"id": symbol, "date": "2024-01-02", "close": 10.0, "volume": 100},
            {"body": "clean.time_aligner"},
            ts=float(ts),
        )

    def test_tracks_universe_last_seen(self):
        body = SurvivorshipAdjusterBody()
        state, _ = body.fn(
            copy.deepcopy(body.state),
            [self._aligned("AAA.SH", 1.0), self._aligned("BBB.SH", 2.0)],
        )
        body.state = state
        self.assertEqual(2, body.stats()["universe"])

    def test_delisted_forwarded_with_mark(self):
        body = SurvivorshipAdjusterBody(delisted=["AAA.SH"])
        state, out = body.fn(copy.deepcopy(body.state), [self._aligned("AAA.SH", 1.0)])
        self.assertEqual(1, len(out))  # 退市股票照常进入历史视图
        self.assertTrue(out[0].payload["delisted"])
        self.assertEqual("data.survivorship.view", out[0].kind)

    def test_active_symbols_unmarked(self):
        body = SurvivorshipAdjusterBody(delisted=["BBB.SH"])
        state, out = body.fn(copy.deepcopy(body.state), [self._aligned("AAA.SH", 1.0)])
        self.assertNotIn("delisted", out[0].payload)

    def test_invalid_params_raise(self):
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "data.survivorship.view", "schema": ["data.survivorship.view"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "clean.survivorship_adjuster",
                    "type": "survivorship_adjuster",
                    "subscribe": ["market.bar.aligned"],
                    "produce": ["data.survivorship.view"],
                    "params": {"delisted": "AAA.SH"},  # 非数组
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.survivorship_adjuster")
        self.assertEqual([], node["params"]["delisted"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.survivorship_adjuster")
        self.assertEqual(frozenset(), body.delisted)
        self.assertEqual(["data.survivorship.view"], body.out_kinds)

    def test_chain_integration_universe_four_symbols(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.survivorship_adjuster"].stats()
        self.assertEqual(4, stats["universe"])  # 合成链 SYMBOLS 四标的
        self.assertGreater(stats["views"], 0)
        json.dumps(stats)


class FundamentalSourceTests(unittest.TestCase):
    """F-DATA-2：基本面合成源，point-in-time as_of 时间戳防前视。"""

    @staticmethod
    def _session(ts=1.0, index=0):
        return new_event(
            "Evt",
            "market.session",
            "CN",
            {"open": True, "index": index, "ts": float(ts)},
            {"body": "clock.calendar"},
            ts=float(ts),
        )

    def test_session_produces_fundamental_events(self):
        body = FundamentalSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(1.0)])
        self.assertEqual(4, len(out))  # 每标的一条
        for event in out:
            self.assertEqual("data.fundamental", event.kind)
            payload = event.payload
            self.assertGreater(payload["float_shares"], 0.0)
            self.assertGreater(payload["eps"], 0.0)
            self.assertGreater(payload["pe"], 0.0)

    def test_point_in_time_timestamp(self):
        body = FundamentalSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(ts=99.5, index=2)])
        for event in out:
            self.assertEqual(99.5, event.payload["as_of"])  # as_of＝事件时间，当时可见
            self.assertEqual(99.5, event.ts)

    def test_latest_period_and_missing_cleared(self):
        body = FundamentalSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(ts=1.0, index=13)])
        body.state = state
        self.assertEqual("2024Q2", body.stats()["latest_period"] and state["latest_period"]["600000.SH"])
        self.assertEqual(0, body.stats()["missing"])  # 收到后缺失标记清除

    def test_initial_missing_marks_all_symbols(self):
        body = FundamentalSourceBody()
        self.assertEqual(4, body.stats()["missing"])  # 初始全标的缺失
        self.assertEqual(0, body.stats()["latest_period"])

    def test_deterministic_values_reproducible(self):
        body = FundamentalSourceBody()
        state_a, out_a = body.fn(copy.deepcopy(body.state), [self._session(1.0)])
        state_b, out_b = body.fn(copy.deepcopy(body.state), [self._session(1.0)])
        self.assertEqual(
            [e.payload["float_shares"] for e in out_a],
            [e.payload["float_shares"] for e in out_b],  # 标的哈希确定性合成
        )

    def test_invalid_params_raise(self):
        dsl = {
            "streams": [
                {"name": "market.session", "schema": ["market.session"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.fundamental", "schema": ["data.fundamental"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "data.fundamental_source",
                    "type": "fundamental_source",
                    "subscribe": ["market.session"],
                    "produce": ["data.fundamental"],
                    "params": {"symbols": "600000.SH"},  # 非数组
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.fundamental_source")
        self.assertEqual([], node["params"].get("symbols", []))
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "data.fundamental_source")
        self.assertEqual(("600000.SH", "000001.SZ", "600519.SH", "000858.SZ"), body.symbols)
        self.assertEqual(["data.fundamental"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.fundamental_source"].stats()
        self.assertEqual(4, stats["symbols"])
        self.assertEqual(0, stats["missing"])
        self.assertGreater(stats["passed"], 0)
        json.dumps(stats)


class AltDataSourceTests(unittest.TestCase):
    """F-DATA-3：另类数据源，分数＋标签＋版本＋置信度。"""

    def test_session_produces_alt_events(self):
        body = AltDataSourceBody()
        event = new_event(
            "Evt", "market.session", "CN",
            {"open": True, "index": 3, "ts": 1.0},
            {"body": "clock.calendar"}, ts=1.0,
        )
        state, out = body.fn(copy.deepcopy(body.state), [event])
        self.assertEqual(4, len(out))
        for item in out:
            self.assertEqual("data.alt", item.kind)
            payload = item.payload
            self.assertTrue(-1.0 <= payload["score"] <= 1.0)
            self.assertIn(payload["label"], ("positive", "negative", "neutral"))

    def test_label_matches_score_threshold(self):
        for score, label in ((0.5, "positive"), (-0.5, "negative"), (0.1, "neutral")):
            self.assertEqual(label, AltDataSourceBody._label_of(score))  # 阈值 ±0.15

    def test_version_and_confidence_carried(self):
        body = AltDataSourceBody(version="alt-v2", confidence=0.55)
        event = new_event(
            "Evt", "market.session", "CN",
            {"open": True, "index": 0, "ts": 1.0},
            {"body": "clock.calendar"}, ts=1.0,
        )
        state, out = body.fn(copy.deepcopy(body.state), [event])
        self.assertEqual("alt-v2", out[0].payload["version"])
        self.assertEqual(0.55, out[0].payload["confidence"])

    def test_deterministic_scores_reproducible(self):
        self.assertEqual(
            AltDataSourceBody._score("600000.SH", 0),
            AltDataSourceBody._score("600000.SH", 0),  # 同标的同批次同值
        )

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            AltDataSourceBody(confidence=1.5)  # 置信度越界
        dsl = {
            "streams": [
                {"name": "market.session", "schema": ["market.session"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.alt", "schema": ["data.alt"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "data.alt_source",
                    "type": "alt_source",
                    "subscribe": ["market.session"],
                    "produce": ["data.alt"],
                    "params": {"confidence": 2.0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.alt_source")
        self.assertEqual("alt-v1", node["params"]["version"])
        self.assertEqual(0.8, node["params"]["confidence"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "data.alt_source")
        self.assertEqual(["data.alt"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.alt_source"].stats()
        self.assertEqual(4, stats["symbols"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class MacroSourceTests(unittest.TestCase):
    """F-DATA-4：宏观数据源，指标轮换发布＋最新值＋发布日历。"""

    @staticmethod
    def _session(index, ts=None):
        return new_event(
            "Evt", "market.session", "CN",
            {"open": True, "index": index, "ts": float(ts if ts is not None else index)},
            {"body": "clock.calendar"}, ts=float(ts if ts is not None else index),
        )

    def test_session_rotates_indicators(self):
        body = MacroSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(0)])
        self.assertEqual("rate", out[0].payload["indicator"])  # index 0 → rate
        state, out = body.fn(copy.deepcopy(state), [self._session(1)])
        self.assertEqual("inflation", out[0].payload["indicator"])

    def test_latest_values_tracked(self):
        body = MacroSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(3)])
        body.state = state
        self.assertIn("fx", state["latest"])
        self.assertGreater(state["latest"]["fx"], 0.0)
        self.assertEqual(1, body.stats()["latest"])

    def test_release_calendar_advances(self):
        body = MacroSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(0)])
        self.assertEqual(4, state["calendar"]["rate"])  # rate 下次发布拍

    def test_deterministic_values_reproducible(self):
        body = MacroSourceBody()
        state_a, out_a = body.fn(copy.deepcopy(body.state), [self._session(0)])
        state_b, out_b = body.fn(copy.deepcopy(body.state), [self._session(0)])
        self.assertEqual(out_a[0].payload["value"], out_b[0].payload["value"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            MacroSourceBody(indicators=[])  # 空指标
        with self.assertRaises(ValueError):
            MacroSourceBody(indicators=[("rate", 0.05, 0.02, "ratio")])  # 上限<下限
        dsl = {
            "streams": [
                {"name": "market.session", "schema": ["market.session"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.macro", "schema": ["data.macro"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
            ],
            "bodies": [
                {
                    "id": "data.macro_source",
                    "type": "macro_source",
                    "subscribe": ["market.session"],
                    "produce": ["data.macro"],
                    "params": {"indicators": "rate"},  # 非数组
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.macro_source")
        self.assertEqual({}, node["params"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "data.macro_source")
        self.assertEqual(4, len(body.indicators))
        self.assertEqual(["data.macro"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.macro_source"].stats()
        self.assertEqual(4, stats["indicators"])
        self.assertEqual(4, stats["latest"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class CorporateActionSourceTests(unittest.TestCase):
    """F-DATA-5：公司行为源，公告（待生效）→ 生效（已处理）。"""

    @staticmethod
    def _session(index, ts=None):
        return new_event(
            "Evt", "market.session", "CN",
            {"open": True, "index": index, "ts": float(ts if ts is not None else index)},
            {"body": "clock.calendar"}, ts=float(ts if ts is not None else index),
        )

    def test_announcement_goes_pending(self):
        body = CorporateActionSourceBody(period=1, horizon=5)  # 每拍公告，5 拍后生效
        state, out = body.fn(copy.deepcopy(body.state), [self._session(0)])
        body.state = state
        self.assertEqual(4, body.stats()["pending"])  # 四标的公告进待生效
        self.assertEqual("announced", out[0].payload["status"])
        self.assertEqual(0, body.stats()["processed"])

    def test_effective_moves_to_processed(self):
        body = CorporateActionSourceBody(period=1, horizon=3)  # 每拍可公告，3 拍后生效
        state, out = body.fn(copy.deepcopy(body.state), [self._session(0)])
        body.state = state
        self.assertEqual(4, body.stats()["pending"])
        # 拍 1：未到生效拍，同标的未生效不重叠公告
        state, out = body.fn(copy.deepcopy(body.state), [self._session(1)])
        body.state = state
        self.assertEqual(4, body.stats()["pending"])
        self.assertEqual(0, body.stats()["processed"])
        # 拍 3：horizon=3 到，4 条生效事件转入已处理
        state, out = body.fn(copy.deepcopy(body.state), [self._session(3)])
        body.state = state
        self.assertEqual(4, body.stats()["processed"])
        effective = [e for e in out if e.payload["status"] == "effective"]
        self.assertEqual(4, len(effective))

    def test_action_types_rotate(self):
        body = CorporateActionSourceBody(period=1, horizon=99)
        state, out = body.fn(copy.deepcopy(body.state), [self._session(0)])
        self.assertEqual("dividend", out[0].payload["action"])  # 周期 0：分红
        state, out = body.fn(copy.deepcopy(body.state), [self._session(1)])
        actions = {e.payload["action"] for e in out}
        self.assertEqual({"split"}, actions)  # 周期 1：拆股

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            CorporateActionSourceBody(period=0)  # 周期非正
        with self.assertRaises(ValueError):
            CorporateActionSourceBody(horizon=0)  # 延迟非正
        dsl = {
            "streams": [
                {"name": "market.session", "schema": ["market.session"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.corporate_action", "schema": ["data.corporate_action"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "data.corporate_action_source",
                    "type": "corporate_action_source",
                    "subscribe": ["market.session"],
                    "produce": ["data.corporate_action"],
                    "params": {"horizon": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(
            n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.corporate_action_source"
        )
        self.assertEqual(8, node["params"]["period"])
        self.assertEqual(2, node["params"]["horizon"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(
            item for item in compiled.bodies if item.id == "data.corporate_action_source"
        )
        self.assertEqual(["data.corporate_action"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.corporate_action_source"].stats()
        self.assertEqual(4, stats["symbols"])
        self.assertGreater(stats["processed"], 0)  # 40 拍内有公告走完两阶段
        json.dumps(stats)


class IndexConstituentSourceTests(unittest.TestCase):
    """F-DATA-7：指数成分源，初始成分＋周期调整进出。"""

    @staticmethod
    def _session(index, ts=None):
        return new_event(
            "Evt", "market.session", "CN",
            {"open": True, "index": index, "ts": float(ts if ts is not None else index)},
            {"body": "clock.calendar"}, ts=float(ts if ts is not None else index),
        )

    def test_initial_members_added_on_first_tick(self):
        body = IndexConstituentSourceBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._session(1)])  # 链上 index 从 1 起
        body.state = state
        self.assertEqual(4, len(out))  # 首个节拍初始成分全进
        self.assertEqual(4, body.stats()["current"])
        self.assertTrue(all(e.payload["action"] == "add" for e in out))

    def test_rebalance_rotates_remove_add(self):
        body = IndexConstituentSourceBody(period=16)
        state, out = body.fn(copy.deepcopy(body.state), [self._session(1)])
        state, out = body.fn(copy.deepcopy(state), [self._session(16)])
        body.state = state
        self.assertEqual("remove", out[0].payload["action"])  # 第 16 拍移除轮
        self.assertEqual(3, body.stats()["current"])
        state, out = body.fn(copy.deepcopy(body.state), [self._session(32)])
        body.state = state
        self.assertEqual("add", out[0].payload["action"])  # 第 32 拍加回轮
        self.assertEqual(4, body.stats()["current"])

    def test_history_records_all_transitions(self):
        body = IndexConstituentSourceBody(period=16)
        state, _ = body.fn(copy.deepcopy(body.state), [self._session(1)])
        state, _ = body.fn(copy.deepcopy(state), [self._session(16)])
        state, _ = body.fn(copy.deepcopy(state), [self._session(32)])
        body.state = state
        self.assertEqual(4, body.stats()["history"])
        removed = next(
            s for s, entries in state["history"].items()
            if len(entries) == 3  # add→remove→add
        )
        self.assertTrue(removed)

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            IndexConstituentSourceBody(period=0)  # 周期非正
        with self.assertRaises(ValueError):
            IndexConstituentSourceBody(symbols=[])  # 候选为空
        dsl = {
            "streams": [
                {"name": "market.session", "schema": ["market.session"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.index_membership", "schema": ["data.index_membership"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "data.index_constituent_source",
                    "type": "index_constituent_source",
                    "subscribe": ["market.session"],
                    "produce": ["data.index_membership"],
                    "params": {"period": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(
            n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.index_constituent_source"
        )
        self.assertEqual(16, node["params"]["period"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(
            item for item in compiled.bodies if item.id == "data.index_constituent_source"
        )
        self.assertEqual(["data.index_membership"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.index_constituent_source"].stats()
        self.assertEqual(4, stats["symbols"])
        self.assertGreater(stats["current"], 0)  # 40 拍（拍 32 加回）后成分 4 个
        self.assertEqual(4, stats["history"])
        json.dumps(stats)


class DataSnapshotterTests(unittest.TestCase):
    """F-DATA-8：数据快照器，五流聚合为带版本号的权威快照。"""

    @staticmethod
    def _evt(kind, subject, ts):
        return new_event("Evt", kind, subject, {"ts": ts}, {"body": "x"}, ts=ts)

    def test_batch_produces_one_snapshot(self):
        body = DataSnapshotterBody()
        events = [
            self._evt("data.fundamental", "600000.SH", 1.0),
            self._evt("data.fundamental", "000001.SZ", 1.0),
            self._evt("data.alt", "600000.SH", 1.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(1, len(out))  # 一批聚合成一条
        self.assertEqual("data.snapshot", out[0].kind)
        self.assertEqual(1, out[0].payload["version"])

    def test_source_counts_accumulate(self):
        body = DataSnapshotterBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._evt("data.macro", "rate", 1.0)])
        state, out = body.fn(copy.deepcopy(state), [self._evt("data.macro", "inflation", 2.0)])
        body.state = state
        snapshot = state["snapshot"]
        self.assertEqual(2, snapshot["sources"]["data.macro"]["count"])
        self.assertEqual("inflation", snapshot["sources"]["data.macro"]["last_subject"])
        self.assertEqual(0, snapshot["sources"]["data.fundamental"]["count"])  # 未触流计数不变

    def test_version_increments_and_state_keeps_latest(self):
        body = DataSnapshotterBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._evt("data.alt", "600000.SH", 1.0)])
        self.assertEqual(1, state["version"])
        state, out = body.fn(copy.deepcopy(state), [self._evt("data.alt", "000001.SZ", 2.0)])
        self.assertEqual(2, state["version"])
        self.assertEqual(2, state["snapshot"]["version"])  # state 保存最新权威快照
        self.assertEqual(2, out[0].payload["version"])

    def test_empty_batch_no_snapshot(self):
        body = DataSnapshotterBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._evt("market.session", "CN", 1.0)])
        body.state = state
        self.assertEqual(0, len(out))  # 非订阅流事件不触发快照
        self.assertEqual(0, body.stats()["version"])

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "data.snapshotter")
        self.assertEqual(5, len(node["subscribe"]))
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "data.snapshotter")
        self.assertEqual(["data.snapshot"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["data.snapshotter"].stats()
        self.assertEqual(5, stats["sources"])
        self.assertGreater(stats["version"], 0)
        self.assertGreaterEqual(stats["events"], stats["version"])
        json.dumps(stats)


class TurnoverFactorTests(unittest.TestCase):
    """F-FEAT-1 尾项：换手率因子，成交量/流通股本＋参数化窗口。"""

    @staticmethod
    def _bar(symbol, volume, ts=1.0):
        return new_event(
            "Evt", "market.bar.aligned", symbol,
            {"symbol": symbol, "volume": volume, "close": 10.0},
            {"body": "data.bar_router"}, ts=ts,
        )

    @staticmethod
    def _fund(symbol, shares, ts=1.0):
        return new_event(
            "Evt", "data.fundamental", symbol,
            {"id": symbol, "float_shares": shares},
            {"body": "data.fundamental_source"}, ts=ts,
        )

    @staticmethod
    def _member(symbol, action, ts=1.0):
        return new_event(
            "Evt", "data.index_membership", symbol,
            {"symbol": symbol, "action": action},
            {"body": "data.index_constituent_source"}, ts=ts,
        )

    def test_bar_with_shares_produces_turnover(self):
        body = TurnoverFactorBody()
        events = [
            self._member("600000.SH", "add"),
            self._fund("600000.SH", 1000.0),
            self._bar("600000.SH", 250.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(1, len(out))
        self.assertEqual("factor.turnover", out[0].kind)
        self.assertEqual(0.25, out[0].payload["turnover"])  # 250/1000
        self.assertEqual(0.25, out[0].payload["value"])

    def test_missing_shares_skipped_and_counted(self):
        body = TurnoverFactorBody()
        state, out = body.fn(copy.deepcopy(body.state), [self._bar("600000.SH", 100.0)])
        body.state = state
        self.assertEqual(0, len(out))  # 股本未到不发因子
        self.assertEqual(1, body.stats()["missing"])

    def test_non_member_skipped_after_removal(self):
        body = TurnoverFactorBody()
        events = [
            self._member("600000.SH", "add"),
            self._member("600000.SH", "remove"),
            self._fund("600000.SH", 1000.0),
            self._bar("600000.SH", 250.0),
        ]
        state, out = body.fn(copy.deepcopy(body.state), events)
        body.state = state
        self.assertEqual(0, len(out))  # 移除后非成分不发因子
        self.assertEqual(0, body.stats()["missing"])  # 成分先跳过，不计 missing

    def test_window_rolling_mean_parametrized(self):
        body = TurnoverFactorBody(window=2)
        base = [self._member("600000.SH", "add"), self._fund("600000.SH", 1000.0)]
        state, out = body.fn(copy.deepcopy(body.state), base + [self._bar("600000.SH", 100.0)])
        self.assertEqual(0.1, out[0].payload["value"])
        state, out = body.fn(copy.deepcopy(state), base + [self._bar("600000.SH", 300.0)])
        self.assertEqual(0.2, out[0].payload["value"])  # (0.1+0.3)/2 窗口 2 均值
        self.assertEqual(2, out[0].payload["window"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            TurnoverFactorBody(window=0)  # 窗口非正
        dsl = {
            "streams": [
                {"name": "market.bar.aligned", "schema": ["market.bar.aligned"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 32},
                {"name": "data.fundamental", "schema": ["data.fundamental"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "data.index_membership", "schema": ["data.index_membership"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "factor.turnover", "schema": ["factor.turnover"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "factor.turnover",
                    "type": "turnover_factor",
                    "subscribe": ["market.bar.aligned", "data.fundamental", "data.index_membership"],
                    "produce": ["factor.turnover"],
                    "params": {"window": 0},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "factor.turnover")
        self.assertEqual(5, node["params"]["window"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "factor.turnover")
        self.assertEqual(["factor.turnover"], body.out_kinds)

    def test_chain_integration(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["factor.turnover"].stats()
        self.assertEqual(5, stats["window"])
        self.assertGreater(stats["members"], 0)  # 成分内
        self.assertEqual(4, stats["float_shares"])
        self.assertGreater(stats["events"], 0)
        json.dumps(stats)


class FieldNormalizerTests(unittest.TestCase):
    """F-CLEAN-5：映射表统一代码格式、货币与单位。"""

    def test_suffix_rule_completes_bare_code(self):
        body = FieldNormalizerBody()
        state, out = body.fn(copy.deepcopy(body.state), [_raw_bar("600000")])
        self.assertEqual("600000.SH", out[0].payload["id"])
        self.assertEqual("600000", out[0].payload["symbol_raw"])
        body.state = state
        self.assertEqual(1, body.stats()["symbols_mapped"])

    def test_suffix_rule_sz_codes(self):
        body = FieldNormalizerBody()
        state, out = body.fn(
            copy.deepcopy(body.state),
            [_raw_bar("000001"), _raw_bar("300750", ts=2.0)],
        )
        self.assertEqual("000001.SZ", out[0].payload["id"])
        self.assertEqual("300750.SZ", out[1].payload["id"])

    def test_explicit_symbol_map_wins(self):
        body = FieldNormalizerBody(symbol_map={"600000": "600000.XSHG"})
        state, out = body.fn(copy.deepcopy(body.state), [_raw_bar("600000")])
        self.assertEqual("600000.XSHG", out[0].payload["id"])

    def test_symbol_rule_none_keeps_bare_code(self):
        body = FieldNormalizerBody(symbol_rule="none")
        state, out = body.fn(copy.deepcopy(body.state), [_raw_bar("600000")])
        body.state = state
        self.assertEqual("600000", out[0].payload["id"])
        self.assertNotIn("symbol_raw", out[0].payload)
        self.assertEqual(0, body.stats()["symbols_mapped"])

    def test_currency_map(self):
        body = FieldNormalizerBody(currency_map={"USD": "CNY"})
        state, out = body.fn(
            copy.deepcopy(body.state), [_raw_bar("600000.SH", currency="USD")]
        )
        self.assertEqual("CNY", out[0].payload["currency"])
        self.assertEqual("USD", out[0].payload["currency_raw"])

    def test_unit_map_scales_volume(self):
        body = FieldNormalizerBody(unit_map={"手": {"scale": 100, "target": "股"}})
        state, out = body.fn(
            copy.deepcopy(body.state), [_raw_bar("600000.SH", unit="手")]
        )
        self.assertEqual(30000, out[0].payload["volume"])
        self.assertEqual("股", out[0].payload["unit"])
        self.assertEqual("手", out[0].payload["unit_raw"])

    def test_invalid_params_raise(self):
        with self.assertRaises(ValueError):
            FieldNormalizerBody(symbol_rule="zero")
        dsl = {
            "streams": [
                {"name": "market.bar", "schema": ["market.bar"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
                {"name": "data.field.normalized", "schema": ["data.field.normalized"], "key": "subject", "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot", "capacity": 64},
            ],
            "bodies": [
                {
                    "id": "clean.field_normalizer",
                    "type": "field_normalizer",
                    "subscribe": ["market.bar"],
                    "produce": ["data.field.normalized"],
                    "params": {"symbol_rule": "zero"},
                }
            ],
        }
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_dsl_params_registered(self):
        node = next(n for n in BUSINESS_DSL["bodies"] if n["id"] == "clean.field_normalizer")
        self.assertEqual("suffix", node["params"]["symbol_rule"])
        self.assertEqual({}, node["params"]["symbol_map"])
        compiled = compile_graph(BUSINESS_DSL)
        body = next(item for item in compiled.bodies if item.id == "clean.field_normalizer")
        self.assertEqual("suffix", body.symbol_rule)
        self.assertEqual(["data.field.normalized"], body.out_kinds)

    def test_chain_integration_suffixed_symbols_passthrough(self):
        system = build_system()
        for _ in range(40):
            system.iterate(1.2)
        stats = system.engine.body_table["clean.field_normalizer"].stats()
        self.assertGreater(stats["passed"], 0)
        self.assertEqual(0, stats["symbols_mapped"])
        json.dumps(stats)


if __name__ == "__main__":
    unittest.main()
