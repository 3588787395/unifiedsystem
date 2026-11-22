"""任务 17 缺口 4（②VU-01/①S1/③业务1）：卡片四区合并收口。

顶部（.card-top 名/角色＋.card-sig 唯一签名）/中部六槽（.card-slots）/下部五段（.card-five）
/边缘端口（.card-ports 顶入底出）四区已随缺口 15/1/6/9 落齐；缺口 4 收口＝
cardHTML 四区序锁＋各区 title 注解＋图例「卡片四区」分区说明＋帮助行。
纯 ui/ 侧（engine/sdk/formulas 零改动）。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def cardhtml_slice():
    head = APP.index("function cardHTML")
    tail = APP.index("function renderColumns")
    return APP[head:tail]


class CardFourRegionTests(unittest.TestCase):
    """ui/app.js cardHTML：四区按规范序（顶部→中部六槽→下部五段→边缘端口）完整落成。"""

    def test_four_regions_in_spec_order(self):
        slice_ = cardhtml_slice()
        marks = [
            'portStrip(pinPorts, "in")',        # 边缘端口·顶入（VU-01 四区之一）
            'class="card-top"',                 # 顶部区
            'class="card-sig"',                 # 顶部区·唯一签名（缺口 15，随顶区直下）
            'class="card-slots"',               # 中部六槽
            'class="card-five"',                # 下部五段
            'portStrip(poutPorts, "out")',      # 边缘端口·底出
        ]
        positions = []
        for mark in marks:
            self.assertIn(mark, slice_)
            positions.append(slice_.index(mark))
        self.assertEqual(positions, sorted(positions),
                         "VU-01 四区序：顶入端口条→顶部（含签名）→中部六槽→下部五段→底出端口条")
        # 顶部区（含签名）先于六槽、六槽先于五段（S0 L137-140：顶部/中部六槽/下部五段/边缘端口）
        self.assertLess(positions[1], positions[3])
        self.assertLess(positions[3], positions[4])

    def test_top_region_annotated(self):
        slice_ = cardhtml_slice()
        self.assertIn('class="card-top"', slice_)
        self.assertIn("顶部区（VU-01 卡片四区之一）：统一体名/角色；下方唯一签名", slice_)
        # 顶部区＝名/角色（S1）＋唯一签名（缺口 15）
        self.assertIn('class="card-name"', slice_)
        self.assertIn('class="card-role"', slice_)

    def test_edge_port_region_annotated(self):
        head = APP.index("function portStrip")
        tail = APP.index("/**", head)
        slice_ = APP[head:tail]
        self.assertIn("边缘端口区（VU-01 卡片四区之一）：", slice_)
        self.assertIn("顶边＝输入端口", slice_)
        self.assertIn("底边＝输出端口", slice_)
        # 源码以串联拼 class（card-ports-' + side），按前缀断言（同缺口 5 cf-tag 先例）
        self.assertIn('class="card-ports card-ports-', slice_)

    def test_slots_region_annotated(self):
        slice_ = cardhtml_slice()
        self.assertIn('title="六槽摘要 L/E/C/B/S/V（VU-02：与 SixSlotViewer 同源）"', slice_)

    def test_five_region_annotated(self):
        slice_ = cardhtml_slice()
        self.assertIn('title="五段流程 收/路/调/算/发（VU-03）：可推导数据', slice_)

    def test_four_region_wiring(self):
        """四区数据全接：端口＝portView.bodies；六槽＝card.slots；五段＋族签＝card.five/card.families。"""
        slice_ = cardhtml_slice()
        self.assertIn("portView.bodies[card.id]", slice_)
        self.assertIn("card.slots", slice_)
        self.assertIn("fiveCellsHTML(card.five, card.families)", slice_)


class LegendFourRegionTests(unittest.TestCase):
    """图例「卡片四区」分区说明：合并收口的四区一览（顶部/六槽/五段/端口）。"""

    def test_legend_section_header(self):
        # 「卡片四区」段头全文唯一，直接对全量 APP 断言（renderLegend 内含内联 function，
        # 按 function 边界切片会被 streams.map(function (spec)) 截断）
        self.assertIn("卡片四区（任务 17 缺口 4 合并收口：顶部/中部六槽/下部五段/边缘端口——VU-01/S1/业务1）",
                      APP)

    def test_legend_four_rows_in_order(self):
        head = APP.index("卡片四区（任务 17 缺口 4 合并收口")
        tail = APP.index("端口标记（顶边=输入", head)
        slice_ = APP[head:tail]
        rows = ["顶部区", "中部六槽", "下部五段", "边缘端口"]
        positions = []
        for row in rows:
            self.assertIn('<span class="lg-name">' + row + "</span>", slice_)
            positions.append(slice_.index('<span class="lg-name">' + row + "</span>"))
        self.assertEqual(positions, sorted(positions), "图例四区行按规范序")

    def test_legend_row_details(self):
        head = APP.index("卡片四区（任务 17 缺口 4 合并收口")
        tail = APP.index("端口标记（顶边=输入", head)
        slice_ = APP[head:tail]
        self.assertIn("名/角色/签名", slice_)          # 顶部区
        self.assertIn("VU-02 与 SixSlotViewer 同源——缺口 1", slice_)  # 六槽
        self.assertIn("VU-03——缺口 6", slice_)          # 五段
        self.assertIn("顶入/底出", slice_)               # 端口


class HelpRowTests(unittest.TestCase):
    """ui/index.html 帮助行：卡片四区一览（任务 17 缺口 4 合并收口）。"""

    def test_help_card_four_regions(self):
        self.assertIn("<b>卡片四区</b>", HTML)
        head = HTML.index("<b>卡片四区</b>")
        row = HTML[head:HTML.index("</div>", head)]
        self.assertIn("VU-01 四区完整", row)
        self.assertIn("顶部（名/角色/唯一签名）", row)
        self.assertIn("中部六槽摘要 L/E/C/B/S/V", row)
        self.assertIn("下部五段流程 收/路/调/算/发", row)
        self.assertIn("边缘端口（顶入/底出）", row)
        self.assertIn("任务 17 缺口 4 合并收口", row)


class CssRegionTests(unittest.TestCase):
    """四区样式类齐（.card-top/.card-ports 既有 M5＋.card-slots 缺口 1＋.card-five 缺口 6）。"""

    def test_four_region_css_classes(self):
        for cls in (".card-top {", ".card-ports {", ".card-ports-in {", ".card-ports-out {",
                    ".card-slots {", ".card-five {"):
            self.assertIn(cls, CSS, cls)

    def test_gap5_gap6_css_untouched(self):
        """缺口 5/6 样式锚不漂（合并收口不重构既有区）。"""
        self.assertIn(".cf-tag.fam-A {", CSS)
        self.assertIn(".cf-cell.cf-on .cf-flow {", CSS)


if __name__ == "__main__":
    unittest.main()
