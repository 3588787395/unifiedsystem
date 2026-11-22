"""任务 18 单元 3：槽值增强（①S14/S15、③U4/业务7——L 环形缓冲格子、V 横截面网格、
权重饼图）。

- 分类 v1.1（config/slots.py 加性扩展，既有两阶段约定不动）：
  L += closes/history/returns（滚动窗口族——TimingSignalBody closes、
  StrategyAllocatorBody/RealtimeMonitorBody history、WeightsBody returns）；
  V += ranks/weights（横截面族——RankingSignalBody ranks、WeightsBody
  risk_weights；「last_weights」精确阶段命中 L 不被 V「weights」子串抢走）。
- 键级加性预览：列表键带 ``tail``（末 ≤12 值，环形格子数据），dict 键带 ``top``
  （按值降序 ≤12 行，网格/饼图数据源）；既有 key/summary/bytes 字段不动。
- ui：slotRingHTML（L 槽 .ss-ring 方格，新值在右）/slotVGridHTML（V 槽
  .ss-vgrid 按值降序＋排名＋权威来源键）/slotPieHTML（weights 体 conic-gradient
  饼图——0.5 禁第二套图形语法，CSS 原生实现）。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run  # noqa: E402
from config.business_graph import BUSINESS_DSL  # noqa: E402
from config.slots import (  # noqa: E402
    classify_key,
    six_slot_view,
    tail_preview,
    top_preview,
)
from engine.time_source import BacktestClock  # noqa: E402

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


class ClassifyV11Tests(unittest.TestCase):
    """v1.1 加性分类：新窗口/横截面键，既有裁决例不回退。"""

    def test_new_l_window_keys(self):
        for key in ("closes", "history", "returns"):
            self.assertEqual(classify_key(key), "L", key)
        self.assertEqual(classify_key("closes_1m"), "L")

    def test_new_v_cross_section_keys(self):
        for key in ("ranks", "weights", "risk_weights"):
            self.assertEqual(classify_key(key), "V", key)

    def test_last_weights_stays_l_exact_phase(self):
        # 两阶段约定不回退：「last_weights」精确阶段命中 L，不被 V「weights」子串抢走
        self.assertEqual(classify_key("last_weights"), "L")

    def test_s_hist_keys_not_stolen(self):
        # 「history」精确命中 L；「histogram」/「hist_x」仍按「hist」子串归 S
        self.assertEqual(classify_key("histogram"), "S")
        self.assertEqual(classify_key("hist_x"), "S")

    def test_unclassified_honest_kept(self):
        for key in ("prices", "series", "factors", "phase", "alpha"):
            self.assertIsNone(classify_key(key), key)


class PreviewTests(unittest.TestCase):
    """tail/top 键级预览：有界、降序、非目标类型得 None。"""

    def test_tail_bounded(self):
        value = list(range(50))
        tail = tail_preview(value)
        self.assertEqual(tail, [str(i) for i in range(38, 50)])
        self.assertEqual(tail_preview([1, 2]), ["1", "2"])
        self.assertEqual(tail_preview(()), [])
        self.assertIsNone(tail_preview({"a": 1}))
        self.assertIsNone(tail_preview(3))

    def test_top_desc_and_bounded(self):
        top = top_preview({"b": 1.0, "a": 3.5, "c": 2.0})
        self.assertEqual([row["key"] for row in top], ["a", "c", "b"])
        self.assertEqual(len(top_preview({str(i): i for i in range(50)})), 12)
        self.assertIsNone(top_preview([1, 2]))
        self.assertIsNone(top_preview({}))

    def test_top_unsortable_returns_none(self):
        self.assertIsNone(top_preview({"a": 1, "b": "x"}))  # int 与 str 不可比

    def test_view_entries_additive(self):
        view = six_slot_view({"buf": [1, 2, 3], "ranks": {"x": 2, "y": 1}, "phase": 1})
        l_slot = next(slot for slot in view["slots"] if slot["key"] == "L")
        v_slot = next(slot for slot in view["slots"] if slot["key"] == "V")
        buf_entry = l_slot["entries"][0]
        self.assertEqual(buf_entry["key"], "buf")
        self.assertEqual(buf_entry["tail"], ["1", "2", "3"])
        self.assertIn("summary", buf_entry)  # 既有字段不动
        ranks_entry = v_slot["entries"][0]
        self.assertEqual(ranks_entry["top"][0]["key"], "x")
        phase_entry = view["unclassified"][0]
        self.assertNotIn("tail", phase_entry)
        self.assertNotIn("top", phase_entry)


class BusinessEvidenceTests(unittest.TestCase):
    """业务图实证：optimizer L 槽 tail 环形格子数据＋weights 体 V 槽 top 饼图数据。"""

    def test_optimizer_and_weights_previews(self):
        system = run.System(
            interval=0.02,
            dsl=copy.deepcopy(BUSINESS_DSL),
            clock=BacktestClock(0.0),
            advance_step=1.2,
        )
        system.set_fn_trace(True)
        for _ in range(240):
            system.pump()
        graph = system.graph()
        # (a) L 环形格子实证：signal.timing closes（列表）带 tail（240 帧业务图 4 处 tail 之一）
        timing = next(item for item in graph["bodies"] if item["id"] == "signal.timing")
        l_slot = next(slot for slot in timing["slots"]["slots"] if slot["key"] == "L")
        closes = [entry for entry in l_slot["entries"] if entry["key"] == "closes"]
        self.assertTrue(closes, "signal.timing L 槽应有 closes 键")
        self.assertIn("tail", closes[0], "closes 列表键应带 tail（环形格子数据）")
        # (b) 形态 D 优化器：L 槽 dict-of-series 键带 top（按值降序——增量窗口与权重字典）
        optimizer = next(item for item in graph["bodies"] if item["id"] == "portfolio.optimizer")
        opt_l = next(slot for slot in optimizer["slots"]["slots"] if slot["key"] == "L")
        self.assertTrue([entry for entry in opt_l["entries"] if "top" in entry])
        # (c) weights 体 V 槽：risk_weights dict 键带 top（饼图/网格数据源）
        weights = next(item for item in graph["bodies"] if item["id"] == "portfolio.weights")
        v_slot = next(slot for slot in weights["slots"]["slots"] if slot["key"] == "V")
        risk = [entry for entry in v_slot["entries"] if entry["key"] == "risk_weights"]
        self.assertTrue(risk, "weights 体 V 槽应有 risk_weights 键")
        self.assertIn("top", risk[0])


class UiContractTests(unittest.TestCase):
    def test_ring_grid_pie_wired(self):
        for needle in ("slotRingHTML", "slotVGridHTML", "slotPieHTML", "conic-gradient"):
            self.assertIn(needle, APP)
        self.assertIn('slot.key === "L" ? slotRingHTML', APP)
        self.assertIn('slot.key === "V" ? slotVGridHTML', APP)
        self.assertIn("权威来源", APP)
        self.assertIn("横截面（按值降序", APP)

    def test_css_selectors(self):
        for selector in (".ss-ring", ".ss-sq", ".ss-vgrid", ".ss-vcell", ".ss-pie", ".ss-pie-legend"):
            self.assertIn(selector + " {", CSS, selector)


if __name__ == "__main__":
    unittest.main()
