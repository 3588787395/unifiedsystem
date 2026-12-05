"""任务 6.4：telemetry golden 对比（P12'/R4-B4 + P13'/R5-B5）。

只对 Task 0.3 的 evidence/golden/telemetry-baseline.json（只读），三条断言：
(i) 键集合 set(基线.keys()) ⊆ set(新.keys()) + 事前登记的新增键清单；
(ii) 基线每键 type(新[k]) is type(基线[k])（数值键只比类型不比值）；
(iii) 列表仅两处逐元素（稳定键比较）——watermarks 逐元素：①十键键集与
基线元素一致（十键=StreamQueue.stats()，bus.py:84-97，P2'）②稳定键
（stream/capacity/buffer/order/semantics）值相等③易变键（depth/pushed/
backpressure/dropped/watermark）只比类型；backtest.events——非内部流键集合
相等（流名单一致），值只比类型（int，全流 pushed 单调计数）；frames/
timer_log/audit.records/routes/recent_routes 只断言「长度 > 0 且首元素键集
与基线一致」。sys.metrics 不出现在 watermarks 与 backtest.events（watermarks
排除由引擎侧 _publish_metrics 自行完成，6.9③/MF-R4-6）；source=="engine"
条目存在且字段齐全、整条 sys.metrics 不进 telemetry 输出。
"""

from __future__ import annotations

import json
import os
import unittest

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System

GOLDEN_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "evidence",
    "golden",
    "telemetry-baseline.json",
)

# 基线采集条件：BUSINESS_DSL + BacktestClock(0.0) + advance_step=1.2 × 33 泵。
PUMP_COUNT = 33

# 事前登记的新增键（P12'）：基线之后新增的 telemetry 顶层键。
# 任务 8（P8/H24）基线再生（91→94 体，watermarks 99→100 行、backtest.events 增
# view.render）：control_events 随再生吸收进基线快照，登记清单归零——下次基线
# 之后再新增键须先登记再更新基线。
REGISTERED_NEW_KEYS = frozenset()

# 十键 = StreamQueue.stats()（engine/bus.py:84-97）。
WATERMARK_TEN_KEYS = frozenset(
    {
        "stream",
        "depth",
        "capacity",
        "buffer",
        "order",
        "semantics",
        "pushed",
        "backpressure",
        "dropped",
        "watermark",
    }
)
STABLE_KEYS = frozenset({"stream", "capacity", "buffer", "order", "semantics"})
VOLATILE_KEYS = frozenset({"depth", "pushed", "backpressure", "dropped", "watermark"})

# 逐元素/形状断言的五个列表 + 两处逐元素列表。
SHAPE_LISTS = ("frames", "timer_log", "audit.records", "routes", "recent_routes")

# MetricEvent 字段表（spec §1.2）：source=="engine" 条目字段齐全的下限。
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


def _dig(data, dotted):
    node = data
    for part in dotted.split("."):
        node = node[part]
    return node


class TelemetryGoldenTests(unittest.TestCase):
    """新 telemetry 对 Task 0.3 golden 基线的三条断言。"""

    @classmethod
    def setUpClass(cls):
        cls.system = System(
            clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL
        )
        for _ in range(PUMP_COUNT):
            cls.system.pump()
        cls.live = cls.system.telemetry()
        with open(GOLDEN_PATH, encoding="utf-8") as fh:
            cls.baseline = json.load(fh)

    # ---- (i) 键集合 ----

    def test_keyset_superset_with_registered_new_keys(self):
        self.assertTrue(
            set(self.baseline) <= set(self.live),
            "基线键缺失：%s" % sorted(set(self.baseline) - set(self.live)),
        )
        self.assertEqual(
            set(self.live) - set(self.baseline),
            set(REGISTERED_NEW_KEYS),
            "新增键与事前登记清单不一致（登记=%s）" % sorted(REGISTERED_NEW_KEYS),
        )

    # ---- (ii) 类型语义 ----

    def test_baseline_keys_type_semantics(self):
        for key, base_value in self.baseline.items():
            live_value = self.live[key]
            self.assertIs(
                type(live_value),
                type(base_value),
                "键 %r 类型漂移：基线 %s，新 %s"
                % (key, type(base_value).__name__, type(live_value).__name__),
            )

    # ---- (iii) watermarks 逐元素（稳定键比较）----

    def test_watermarks_elementwise_stable_keys(self):
        base_rows = self.baseline["watermarks"]
        live_rows = self.live["watermarks"]
        self.assertEqual(len(base_rows), len(live_rows), "watermarks 行数漂移")
        base_by_stream = {row["stream"]: row for row in base_rows}
        live_by_stream = {row["stream"]: row for row in live_rows}
        self.assertEqual(
            set(base_by_stream), set(live_by_stream), "watermarks 流名单漂移"
        )
        for stream, base_row in sorted(base_by_stream.items()):
            live_row = live_by_stream[stream]
            self.assertEqual(
                set(live_row), set(WATERMARK_TEN_KEYS),
                "流 %r 水位行键集 != 十键（bus.py:84-97）" % stream,
            )
            for key in sorted(STABLE_KEYS):
                self.assertEqual(
                    live_row[key], base_row[key],
                    "流 %r 稳定键 %r 值漂移" % (stream, key),
                )
            for key in sorted(VOLATILE_KEYS):
                self.assertIs(
                    type(live_row[key]), type(base_row[key]),
                    "流 %r 易变键 %r 类型漂移" % (stream, key),
                )

    # ---- (iii) backtest.events：非内部流键集合相等，值只比类型（int）----

    def test_backtest_events_stream_names_int_values(self):
        base_events = self.baseline["backtest"]["events"]
        live_events = self.live["backtest"]["events"]
        self.assertEqual(
            set(live_events), set(base_events), "backtest.events 流名单漂移"
        )
        for stream in live_events:
            self.assertIsInstance(
                live_events[stream], int, "流 %r pushed 计数非 int" % stream
            )

    # ---- (iii) 五列表：长度 > 0 且首元素键集与基线一致 ----

    def test_shape_lists_length_and_first_element_keysets(self):
        for dotted in SHAPE_LISTS:
            base_list = _dig(self.baseline, dotted)
            live_list = _dig(self.live, dotted)
            self.assertIsInstance(live_list, list, "%s 应为列表" % dotted)
            self.assertGreater(
                len(live_list), 0, "%s 长度应 > 0" % dotted
            )
            if base_list:
                self.assertEqual(
                    set(live_list[0]), set(base_list[0]),
                    "%s 首元素键集与基线不一致" % dotted,
                )

    # ---- sys.metrics 不进 telemetry；engine 条目字段齐全 ----

    def test_sys_metrics_absent_and_engine_entry_complete(self):
        live_rows = self.live["watermarks"]
        self.assertFalse(
            any(row["stream"] == "sys.metrics" for row in live_rows),
            "sys.metrics 出现在 watermarks",
        )
        self.assertNotIn(
            "sys.metrics", self.live["backtest"]["events"],
            "sys.metrics 出现在 backtest.events",
        )
        self.assertNotIn(
            "sys.metrics", json.dumps(self.live),
            "整条 sys.metrics 不应出现在 telemetry 输出",
        )
        payload = self.system.monitor_body.state["engine"]
        self.assertIsNotNone(payload, "MonitorBody 未收到引擎级指标")
        self.assertEqual(payload.get("source"), "engine")
        self.assertTrue(
            ENGINE_METRIC_FIELDS <= set(payload),
            "engine 条目字段不齐全：缺 %s"
            % sorted(ENGINE_METRIC_FIELDS - set(payload)),
        )


if __name__ == "__main__":
    unittest.main()
