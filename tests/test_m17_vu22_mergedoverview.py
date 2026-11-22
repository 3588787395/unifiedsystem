"""任务 17 合并总览收口（S22/VU-22）：P/F 全集总览＋图例列全四族函数。

分立面板浏览（PortInspector「族注册表」P 半——缺口 8；FormulaRegistry F 半——缺口 8b）之外，
收口补合并总览：FormulaRegistry 顶部「全集总览（VU-22）」一行＋端口族 chip 行（A-I 九组全名）
＋图例「函数族 [A]-[D]」四行（S22 L805-812「图例完整列出九组端口族与四族函数」）。
纯 ui/ 侧（engine/sdk/formulas 零改动；数据仍走 /api/graph ports/formulas 既有键）。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def registry_slice():
    head = APP.index("function renderFormulaRegistry")
    tail = APP.index("/* ---------- BodyInspector ---------- */", head)
    return APP[head:tail]


def legend_slice():
    head = APP.index("function renderLegend")
    tail = APP.index("/* ---------- 顶栏 ---------- */", head)
    return APP[head:tail]


class MergedOverviewTests(unittest.TestCase):
    """FormulaRegistry 顶部合并总览：端口族全集＋函数族全集同屏（VU-22 收口）。"""

    def test_overview_block(self):
        slice_ = registry_slice()
        self.assertIn("任务 17 合并总览收口（S22/VU-22）", slice_)
        self.assertIn('id="formula-overview"', slice_)
        self.assertIn("全集总览（VU-22）", slice_)
        self.assertIn("端口族 \" + portFamNames.length + \" 族（A-I 九组）＋函数族 ", slice_)
        self.assertIn("reg.total + \" 族（A-D 四族）\" + totalFns + \" 代表函数\"", slice_)

    def test_overview_port_chips(self):
        slice_ = registry_slice()
        self.assertIn('id="formula-allreg"', slice_)
        self.assertIn("allreg-ports", slice_)
        self.assertIn('class="allreg-chip" title="端口族（A-I 九组之一）——PortInspector「族注册表」分立浏览"', slice_)

    def test_overview_data_wiring(self):
        """总览数据＝/api/graph 既有键：ports.families（P 半）＋formulas.families/summary（F 半），零新通道。"""
        slice_ = registry_slice()
        self.assertIn("state.graph ? state.graph.ports : null", slice_)
        self.assertIn("Object.keys(portsView.families).sort()", slice_)


class LegendFunctionFamilyTests(unittest.TestCase):
    """图例「函数族 [A]-[D]」四行（S22 L805-812：图例完整列出九组端口族与四族函数）。"""

    def test_legend_section_header(self):
        slice_ = legend_slice()
        self.assertIn("函数族 [A]-[D]（S22 图例列全：A-D 四族 17 代表——FormulaRegistry 浏览（缺口 8b）", slice_)

    def test_legend_four_rows_in_order(self):
        slice_ = legend_slice()
        rows = ["函数族 A", "函数族 B", "函数族 C", "函数族 D"]
        positions = []
        for row in rows:
            self.assertIn('<span class="lg-name">' + row + "</span>", slice_)
            positions.append(slice_.index('<span class="lg-name">' + row + "</span>"))
        self.assertEqual(positions, sorted(positions), "图例函数族四行按 A-D 序")

    def test_legend_family_swatch_classes(self):
        slice_ = legend_slice()
        for fam in ("A", "B", "C", "D"):
            self.assertIn('<span class="lg-swatch fam-' + fam + '"></span>', slice_)

    def test_legend_members_match_config(self):
        """图例四行列全 FORMULA_FAMILIES 声明的 17 个代表函数（config/ports.py:1919 静态声明对账）。"""
        import config.ports as ports_cfg
        head = legend_slice().index("函数族 [A]-[D]（S22 图例列全")
        slice_ = legend_slice()[head:]
        count = 0
        for fam in ports_cfg.FORMULA_FAMILIES:
            for fn in fam["functions"]:
                self.assertIn(fn["name"], slice_, fn["name"])
                count += 1
        self.assertEqual(count, 17, "四族 17 代表函数全列")

    def test_legend_port_marks_still_listed(self):
        """九组端口族既有图例行不漂（A-I 经端口标记行——缺口 7/10）。"""
        slice_ = legend_slice()
        for mark in ("TimerIn", "PoolWrite", "PoolRead", "Filtered", "TimerTrigger",
                     "Control", "PoolAlert", "Backpressure", "ProcessBoundary"):
            self.assertIn('<span class="lg-name">' + mark + "</span>", slice_, mark)


class MergedOverviewCssTests(unittest.TestCase):
    """合并总览 chip 行样式＋图例族签色（与 .cf-tag/.ft-family 同色板）。"""

    def test_css_overview_chips(self):
        self.assertIn(".allreg-ports {", CSS)
        self.assertIn(".allreg-chip {", CSS)

    def test_css_legend_fam_swatches(self):
        for fam in ("A", "B", "C", "D"):
            self.assertIn(".lg-swatch.fam-" + fam + " {", CSS)
        # 色板与缺口 5 缺口 3 族签一致
        self.assertIn("background: #7fb7f7;", CSS)
        self.assertIn("background: #6fd394;", CSS)
        self.assertIn("background: #e8b04b;", CSS)
        self.assertIn("background: #d87ab3;", CSS)


if __name__ == "__main__":
    unittest.main()
