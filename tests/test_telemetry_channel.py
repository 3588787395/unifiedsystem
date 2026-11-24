"""任务 6.6：指标通道端到端（MonitorBody 收指标 → state 有指标）。

引擎级 MetricEvent 每拍经 sys.metrics 送达 MonitorBody（source=="engine"），
行情源旁路装配每轮发 SourceSummaryEvent/SourceProgressEvent（source=data.*），
ReplayBody 订阅同一通道承接回放归档；端点只读 MonitorBody 聚合槽——telemetry
的引擎级字段与通道载荷逐一一致（golden 子集断言）。
"""

from __future__ import annotations

import unittest

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System

PUMP_COUNT = 12

ENGINE_METRIC_FIELDS = frozenset(
    {
        "source",
        "iteration",
        "graph_version",
        "now",
        "backpressure",
        "watermarks",
        "store_bytes",
        "digest",
        "timer_entries",
        "stream_pushed",
    }
)


class TelemetryChannelTests(unittest.TestCase):
    """sys.metrics 单一通道：发布 → 聚合 → 端点读取一致。"""

    @classmethod
    def setUpClass(cls):
        cls.system = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )
        for _ in range(PUMP_COUNT):
            cls.system.pump()
        cls.live = cls.system.telemetry()

    def test_monitor_state_receives_engine_payload(self):
        payload = self.system.monitor_body.state["engine"]
        self.assertIsNotNone(payload, "MonitorBody 未收到引擎级 MetricEvent")
        self.assertEqual(payload["source"], "engine")
        self.assertEqual(
            payload["iteration"],
            self.system.engine.iteration,
            "引擎级载荷 iteration 应为当拍新值（尾排投递）",
        )
        self.assertTrue(
            ENGINE_METRIC_FIELDS <= set(payload),
            "引擎级载荷字段不齐全：缺 %s"
            % sorted(ENGINE_METRIC_FIELDS - set(payload)),
        )
        rows = payload["watermarks"]
        self.assertTrue(rows, "watermarks 不应为空")
        for row in rows:
            self.assertEqual(
                set(row),
                {"stream", "depth", "capacity", "buffer", "order", "semantics",
                 "pushed", "backpressure", "dropped", "watermark"},
                "水位行应为十键（bus.py:84-97）",
            )
        self.assertFalse(
            any(row["stream"] == "sys.metrics" for row in rows),
            "引擎侧自排除失效：sys.metrics 出现在 watermarks",
        )

    def test_monitor_state_receives_source_metrics(self):
        state = self.system.monitor_body.state
        self.assertIsNotNone(state["data_source"], "行情源摘要未送达通道")
        self.assertIsNotNone(state["source_progress"], "行情源进度未送达通道")
        self.assertGreater(state["received"], 0, "通道接收计数应大于 0")
        self.assertIsInstance(state["control_events"], int)

    def test_telemetry_reads_channel_consistently(self):
        """golden 子集断言：telemetry 引擎级字段 == 通道最新载荷。"""
        payload = self.system.monitor_body.state["engine"]
        for key in ("digest", "now", "iteration", "graph_version", "watermarks"):
            self.assertEqual(
                self.live[key],
                payload[key],
                "telemetry.%s 与通道载荷不一致（端点未读 MonitorBody）" % key,
            )
        payload = self.system.monitor_body.state["data_source"]
        expected = {**(payload.get("stats") or {}), **(payload.get("meta") or {})}
        self.assertEqual(
            self.live["data_source"],
            expected,
            "telemetry.data_source 应为通道载荷 stats∪meta 平铺投影",
        )

    def test_replay_body_archives_same_channel(self):
        """ReplayBody 订阅同一通道：回放日归档与流名单持续累积。"""
        state = self.system.replay_body.state
        self.assertGreater(len(state["days"]), 0, "回放日归档为空")
        self.assertTrue(state["stream_names"], "归档流名单为空")


if __name__ == "__main__":
    unittest.main()
