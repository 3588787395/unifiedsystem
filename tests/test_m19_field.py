# -*- coding: utf-8 -*-
"""任务 19：场动态数值层（F-DYN-04/06/07/08/09/10、V-DYN-01/02/06/07、V-OP-07、
验收 #8——设计规范 docs/deepseek_text_20261107_8121c1.txt L885-891/L1010/L1040/
1041/1045/1046/L1357，§4.3-4.7 L682-726）。

- config/field.py：全部动态参数可配置（F-DYN-09）＋策略模式 FIELD_MODES
  （F-DYN-10）＋列级惯性 LAYER_INERTIA（§4.6 建议值 bar 0.35/factor 0.55/
  signal 0.72/order 0.85/fill 0.92——L716-721）。
- run.py graph()["field"]：config/field.py field_view() 单源接线（纯配置，
  确定性）；卡片 pool.throughput（admitted/submitted，sdk/pool.py pool_summary）
  为通过率/折叠压力（F-DYN-08）与流出减速（V-DYN-07）提供既有数据通道，
  零新增通道、零引擎改动（回测确定性不受影响——验收 #18）。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from config.accel import accel_summary  # noqa: E402  任务 18 先例（对照）
from config.business_graph import BUSINESS_DSL  # noqa: E402
from config.catalog import COLUMNS  # noqa: E402
from config.field import (  # noqa: E402
    ACTIVE_MODE,
    FIELD_MODES,
    LAYER_INERTIA,
    field_params,
    field_view,
)
from engine.time_source import BacktestClock  # noqa: E402

RUNPY = (ROOT / "run.py").read_text(encoding="utf-8")


def make_system():
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class FieldConfigTests(unittest.TestCase):
    """F-DYN-09/10＋§4.6：参数可调、模式可切换、惯性锚点对齐建议值。"""

    def test_layer_inertia_covers_columns_and_anchors(self):
        self.assertEqual(
            sorted(LAYER_INERTIA), sorted(col["key"] for col in COLUMNS),
            "惯性表必须覆盖全部 11 列（config/catalog.py COLUMNS）",
        )
        # §4.6 惯性参数建议值（L719-720）逐锚点对齐
        self.assertEqual(LAYER_INERTIA["data"], 0.35)    # bar 数据接入外层
        self.assertEqual(LAYER_INERTIA["clean"], 0.35)   # bar 数据接入外层
        self.assertEqual(LAYER_INERTIA["factor"], 0.55)
        self.assertEqual(LAYER_INERTIA["signal"], 0.72)
        self.assertEqual(LAYER_INERTIA["order"], 0.85)
        self.assertEqual(LAYER_INERTIA["exec"], 0.92)    # fill 执行层
        self.assertEqual(LAYER_INERTIA["position"], 0.92)
        self.assertEqual(LAYER_INERTIA["metrics"], 0.92)  # 监控＝内层（L718）
        for inertia in LAYER_INERTIA.values():
            self.assertGreaterEqual(inertia, 0.0)
            self.assertLessEqual(inertia, 1.0)

    def test_params_complete_and_positive(self):
        params = field_params("backtest")
        for key in (
            "layer_inertia", "drift_amp", "drift_period_ms", "drift_vertical_ratio",
            "gravity_gain", "hot_gain", "attn_gain", "hot_norm", "halo_gain",
            "halo_max_alpha", "gradient_gain", "outflow_min", "collapse_threshold",
            "collapse_pass_weight", "collapse_capacity_weight", "fold_transition_ms",
        ):
            self.assertIn(key, params, "动态参数 %s 必须可配置（F-DYN-09）" % key)
            self.assertIsInstance(params[key], (int, float))
            self.assertGreaterEqual(params[key], 0.0)
        self.assertEqual(params["drift_amp"], 6.0)
        self.assertEqual(params["collapse_threshold"], 0.55)

    def test_modes_shipped_and_live_overrides(self):
        self.assertEqual(sorted(FIELD_MODES), ["backtest", "live"])
        self.assertEqual(ACTIVE_MODE, "backtest")
        backtest = field_params("backtest")
        live = field_params("live")
        # F-DYN-10：live 模式收敛动态幅度（漂移/光晕/梯度增益），周期放慢
        self.assertEqual(live["drift_amp"], 3.0)
        self.assertLess(live["drift_amp"], backtest["drift_amp"])
        self.assertEqual(live["halo_max_alpha"], 0.18)
        self.assertLess(live["halo_max_alpha"], backtest["halo_max_alpha"])
        self.assertEqual(live["gradient_gain"], 0.3)
        self.assertEqual(live["drift_period_ms"], 5200)

    def test_validation_errors(self):
        with self.assertRaises(KeyError):
            field_params("unknown-mode")
        with patch.dict("config.field.FIELD_MODES", {"bad": {"drift_amp": -1.0}}):
            with self.assertRaises(ValueError):
                field_params("bad")
        with patch.dict("config.field.LAYER_INERTIA", {"data": 1.5}):
            with self.assertRaises(ValueError):
                field_params("backtest")

    def test_field_view_shape_deterministic_and_pure(self):
        first = field_view()
        second = field_view()
        self.assertEqual(first, second, "纯配置视图必须确定（回测确定性红线）")
        self.assertEqual(first["version"], 1)
        self.assertEqual(first["mode"], ACTIVE_MODE)
        self.assertEqual(first["modes"], ["backtest", "live"])
        self.assertEqual(first["params"], field_params("backtest"))
        self.assertEqual(first["mode_params"]["live"], field_params("live"))
        self.assertEqual(first["layer_inertia"], LAYER_INERTIA)
        first["params"]["drift_amp"] = 999.0  # 返回副本——不得泄漏到模块态
        self.assertNotEqual(field_view()["params"]["drift_amp"], 999.0)


class GraphFieldBridgeTests(unittest.TestCase):
    """run.py 接线：graph()["field"] 单源；数据通道（pool.throughput）既有可用。"""

    def test_runpy_wiring_markers(self):
        self.assertIn("from config.field import field_view", RUNPY)
        self.assertIn('"field": field_view()', RUNPY)
        self.assertIn("任务 19", RUNPY)

    def test_graph_field_key_matches_view(self):
        system = make_system()
        for _ in range(5):
            system.pump()
        graph = system.graph()
        self.assertIn("field", graph, "graph() 必须携带 field 配置视图")
        self.assertEqual(graph["field"], field_view())
        # 接线与任务 18 accel 同位（graph 响应既有多键结构保持）

    def test_graph_field_bridge_deterministic(self):
        """field 接线为纯配置注入：跨运行/跨实例恒等（cards 含墙钟计时字段，
        逐卡字节比较由 tests/test_bench.py 的回测确定性锚点覆盖，此处只锁配置面）。"""
        first = make_system()
        for _ in range(5):
            first.pump()
        second = make_system()
        for _ in range(5):
            second.pump()
        graph_a = first.graph()
        graph_b = second.graph()
        self.assertEqual(graph_a["field"], graph_b["field"])
        self.assertEqual(graph_a["field"], field_view(), "graph 携带视图必须等于单源 field_view()")
        for graph in (graph_a, graph_b):
            self.assertIn("accel", graph)
            self.assertIn("primcalls", graph)
            self.assertIn("linter", graph)

    def test_pool_throughput_channel_present(self):
        """F-DYN-08/V-DYN-07 数据通道：pool.throughput（admitted/submitted）既有。"""
        system = make_system()
        for _ in range(5):
            system.pump()
        graph = system.graph()
        pools = {card["id"]: card["pool"] for card in graph["cards"] if card.get("pool")}
        self.assertIn("pool.candidate", pools, "业务图候选池必须在卡面呈现")
        throughput = pools["pool.candidate"]["throughput"]
        for key in ("submitted", "admitted", "rejected", "expired", "terminated"):
            self.assertIn(key, throughput, "pool_summary 必须含 %s（sdk/pool.py）" % key)


if __name__ == "__main__":
    unittest.main()
