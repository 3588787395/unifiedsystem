"""任务 6.9⑤：图内无体订阅 sys.metrics 的回归（拆 A/B）。

前提写「图内无体订阅该流」（注册恒定——compile_graph 尾部恒补 sys.metrics，
不写"图不含该流"）。装配按「挂载体有无订阅 sys.metrics」计算 metrics_stream：
(A) 无 MonitorBody 的装配 → 传 None → 跑 1 帧：退出码 0、无 KeyError、
    /api/telemetry 200、watermarks 与 backtest.events 均无 sys.metrics；
(B) 裸 Engine(...) 不传 metrics_stream（缺省 None）→ 同上（无发布、无
    KeyError）。引擎内唯一抑制点 if not self.metrics_stream: return。
"""

from __future__ import annotations

import copy
import json
import unittest

from config.demo_graph import DEMO_DSL
from config.graph import METRICS_STREAM, compile_graph
from engine.bus import EventBus
from engine.core import Engine
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from run import System
from sdk.timer_client import TimerClient, TimerControlBody


class MetricsStreamAbsentTests(unittest.TestCase):
    """metrics_stream 未设（无订阅者/缺省）时引擎照常运转、零发布。"""

    def _compiled(self):
        compiled = compile_graph(DEMO_DSL)
        # 注册恒定：任何编译图都含 sys.metrics（恒定注册，非"图不含该流"）。
        stream_names = {spec.name for spec in compiled.streams}
        self.assertIn(METRICS_STREAM, stream_names)
        # 前提：图内无体订阅该流。
        self.assertFalse(
            any(METRICS_STREAM in body.subscribe for body in compiled.bodies)
        )
        return compiled

    def _assert_no_publish(self, engine, trace):
        """唯一抑制点生效：sys.metrics 零推送、trace 无 Mtr 事件。"""
        queue = engine.bus.stream(METRICS_STREAM)
        stats = queue.stats()
        self.assertEqual(stats["pushed"], 0, "metrics_stream 未设仍发生推送")
        kinds = {record["kind"] for record in trace.snapshot()["events"]}
        self.assertNotIn("Mtr", kinds, "trace 不应出现指标事件")

    def test_absent_subscriber_assembly_passes_none(self):
        # ---- A：装配公式（无 MonitorBody）→ None ----
        compiled = self._compiled()
        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        control = TimerControlBody(TimerClient())
        mounted = list(compiled.bodies) + [control]
        metrics_stream = (
            METRICS_STREAM
            if any(METRICS_STREAM in body.subscribe for body in mounted)
            else None
        )
        self.assertIsNone(
            metrics_stream, "无 MonitorBody 的装配应计算得 None"
        )
        trace = TraceRecorder()
        engine = Engine(
            mounted,
            bus,
            StateStore(),
            trace_sink=trace,
            clock=BacktestClock(0.0),
            metrics_stream=metrics_stream,
        )
        frame = engine.iterate()  # 跑 1 帧：退出码 0、无 KeyError
        self.assertEqual(frame["iteration"], 1)
        self._assert_no_publish(engine, trace)
        # ---- /api/telemetry 200：System 层（基础设施体恒订阅，注册恒定）----
        system = System(
            clock=BacktestClock(0.0),
            advance_step=1.2,
            dsl=copy.deepcopy(DEMO_DSL),
        )
        system.pump()
        telemetry = system.telemetry()
        self.assertIsInstance(telemetry, dict)
        self.assertFalse(
            any(row["stream"] == METRICS_STREAM for row in telemetry["watermarks"]),
            "sys.metrics 出现在 watermarks",
        )
        self.assertNotIn(
            METRICS_STREAM, telemetry["backtest"]["events"],
            "sys.metrics 出现在 backtest.events",
        )
        self.assertNotIn(
            METRICS_STREAM, json.dumps(telemetry),
            "整条 sys.metrics 不应出现在 telemetry 输出",
        )

    def test_bare_engine_default_metrics_stream_none(self):
        # ---- B：裸 Engine(...) 不传 metrics_stream → 缺省 None ----
        compiled = self._compiled()
        bus = EventBus()
        for spec in compiled.streams:
            bus.add_stream(spec)
        trace = TraceRecorder()
        engine = Engine(
            compiled.bodies,
            bus,
            StateStore(),
            trace_sink=trace,
            clock=BacktestClock(0.0),
        )
        self.assertIsNone(engine.metrics_stream)
        frame = engine.iterate()  # 同上：无发布、无 KeyError
        self.assertEqual(frame["iteration"], 1)
        self._assert_no_publish(engine, trace)


if __name__ == "__main__":
    unittest.main()
