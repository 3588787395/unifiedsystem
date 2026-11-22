"""任务 18 单元 5：原语族（①S5/②VU-05——规范 docs/deepseek_text_20261111_31e20d.txt
L260-284：S5 固定原语；L267-271 viz 算段原语图标序列＋L/S 槽变更高亮；
L273-278 F 类「原语调用」标签页——最近 10 次原语调用：原语名、参数摘要、影响槽、耗时）。

- 通道：run.py primcalls_view()——槽变更环形记录（任务 18 单元 1）摊平，
  每条记录按具名原语增量逐行；graph()["primcalls"] 有界内嵌（≤10 行）。
- 耗时口径：来源 fn 本帧 ms（trace.calls 段级）——原语级无独立计时通道，诚实标注。
- viz：cards[].five.compute.prims（_body_recent_prims 最近一帧原语增量）→
  ui/app.js primChipsHTML 算段原语图标序列（五类字形）；
  六槽槽格 slotBytes 对比 → .slot-flash 变更高亮（L 槽变更高亮/S 槽累加高亮）。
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
from engine.time_source import BacktestClock  # noqa: E402

RUNPY = (ROOT / "run.py").read_text(encoding="utf-8")
APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def make_system():
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(BUSINESS_DSL),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


class PrimcallsChannelTests(unittest.TestCase):
    """graph().primcalls：最近 10 次原语调用（原语名/参数摘要/影响槽/耗时）。"""

    def test_primcalls_rows_bounded_and_sorted(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(60):
            system.pump()
        primcalls = system.graph()["primcalls"]
        self.assertEqual(primcalls["version"], "v1")
        self.assertEqual(primcalls["max"], 10)
        self.assertTrue(primcalls["enabled"])
        rows = primcalls["rows"]
        self.assertLessEqual(len(rows), 10)
        self.assertTrue(rows, "业务图运行后应有原语调用记录")
        for row in rows:
            for field in ("prim", "body_id", "slot", "iter", "params", "ms", "fn"):
                self.assertIn(field, row)
        iters = [int(row["iter"]) for row in rows]
        self.assertEqual(iters, sorted(iters), "行按 (iter, ts) 升序——尾 10 最近在后")

    def test_primcalls_named_prim_and_duration(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(60):
            system.pump()
        rows = system.graph()["primcalls"]["rows"]
        named = [row for row in rows if row["prim"]]
        self.assertTrue(named, "应有具名原语增量行（formulas.* 算段原语）")
        self.assertTrue(any(row["ms"] is not None for row in named),
                        "耗时＝来源 fn 本帧 ms（trace.calls 段级口径）")
        self.assertTrue(all(row["slot"] in ("L", "E", "C", "B", "S", "V") for row in rows),
                        "影响槽＝六槽键")

    def test_five_compute_prims(self):
        system = make_system()
        system.set_fn_trace(True)
        for _ in range(60):
            system.pump()
        bodies = system.graph()["bodies"]
        with_prims = [
            body for body in bodies
            if (body["five"]["compute"].get("prims") or {})
        ]
        self.assertTrue(with_prims, "至少一个体的算段应带最近一帧原语增量")
        prims = with_prims[0]["five"]["compute"]["prims"]
        self.assertTrue(all(isinstance(count, int) for count in prims.values()))


class UiContractTests(unittest.TestCase):
    """原语图标序列＋原语调用标签页＋槽变更高亮契约。"""

    def test_ui_prim_chips_and_tab(self):
        self.assertIn("function primGlyph(", APP)
        self.assertIn("function primChipsHTML(", APP)
        self.assertIn("function primCallsHTML(", APP)
        self.assertIn("原语调用（最近 10 次：原语名/参数摘要/影响槽/耗时）", APP)
        self.assertIn('pc-row', APP)
        self.assertIn("primChipsHTML(compute.prims)", APP)
        self.assertIn("primCallsHTML(state.graph && state.graph.primcalls)", APP)
        self.assertIn("段级口径——原语级无独立计时通道", APP)

    def test_ui_slot_flash(self):
        self.assertIn("slotBytes: {},", APP)
        self.assertIn('el.classList.add("slot-flash");', APP)
        self.assertIn('state.slotBytes[card.id] = next;', APP)

    def test_css_selectors(self):
        for selector in (".prims {", ".prim-chip.p-state {", ".pc-row {",
                         ".pc-params {", ".cs-cell.slot-flash {", "@keyframes slotflash"):
            self.assertIn(selector, CSS)

    def test_backend_wiring(self):
        self.assertIn("def primcalls_view(", RUNPY)
        self.assertIn("def _primcall_row(", RUNPY)
        self.assertIn("def _body_recent_prims(", RUNPY)
        self.assertIn('"primcalls": self.primcalls_view()', RUNPY)
        self.assertIn('"prims": self._body_recent_prims(str(body.id))', RUNPY)


if __name__ == "__main__":
    unittest.main()
