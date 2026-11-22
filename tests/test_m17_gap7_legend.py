"""任务 17 缺口 7：图例补端口族标记（五类 FAMILIES visual_mark 全数上图例＋徽章型 glyph）。

- 数据面：FAMILIES visual_mark 值域缺口 7 定五类 dot/ring/diverge/converge/badge；badge 族恰五家
  （CrossProcess/Migration/ProcessBoundary/PureOrganizerEliminated/Replica）。
- ui 面：portMark/portFamilyMark 对 badge 族发 pm-badge；图例端口标记节列全五类＋cross/bad；
  style.css 有 .pm-badge 主 glyph 与图例样片 .lg-swatch.pm-badge。
- 防漂移：app.js BADGE_FAMILIES 与 FAMILIES 中 visual_mark="badge"（除 CrossProcess——按跨界
  cross 渲染）一致；缺口 10 增 badge 族时此测试变红，提醒同步 ui 硬编码集合。
- 任务 17 缺口 10 扩展（VU-10）：值域加细分五类 funnel/ring-arrow/square/diverge-red/backpressure
  （Filtered/TimerTrigger/Control/PoolAlert/Backpressure；ProcessBoundary 仍 badge，双线断点＝
  UI pm-boundary 细化）；badge 族集合不变。
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.ports import FAMILIES

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def badge_families():
    """FAMILIES 中 visual_mark="badge" 的族名（排序后）。"""
    return sorted(name for name, fam in FAMILIES.items() if fam.visual_mark == "badge")


class BadgeTaxonomyDataTests(unittest.TestCase):
    """FAMILIES visual_mark 分类学（数据面，config/ports.py:148+）。"""

    def test_visual_mark_value_set(self):
        """标记值域十类：缺口 7 五类＋缺口 10 细分五类（§15.6 标记词汇表，VU-10）。"""
        self.assertEqual(
            sorted({fam.visual_mark for fam in FAMILIES.values()}),
            ["backpressure", "badge", "converge", "diverge", "diverge-red",
             "dot", "funnel", "ring", "ring-arrow", "square"],
        )

    def test_badge_families_exact(self):
        """badge 族恰五家：CrossProcess/Migration/ProcessBoundary/PureOrganizerEliminated/Replica。"""
        self.assertEqual(
            badge_families(),
            ["CrossProcess", "Migration", "ProcessBoundary",
             "PureOrganizerEliminated", "Replica"],
        )


class BadgeMarkStructuralTests(unittest.TestCase):
    """ui/ 结构锚：徽章标记落到 portMark/portFamilyMark/图例/CSS。"""

    def test_port_mark_emits_badge(self):
        """portMark 与 portFamilyMark 形状链各含 BADGE_FAMILIES 分支（发 pm-badge）。"""
        self.assertEqual(APP.count("BADGE_FAMILIES.has(fam)"), 2)
        self.assertIn('" pm-badge"', APP)

    def test_ui_badge_set_matches_families(self):
        """app.js BADGE_FAMILIES 与 FAMILIES badge 族（除 CrossProcess）一致——防增族漂移。"""
        m = re.search(r"BADGE_FAMILIES = new Set\(\[([^\]]*)\]\)", APP)
        self.assertTrue(m, "app.js 应定义 BADGE_FAMILIES")
        ui_set = sorted(x.strip().strip("\"'") for x in m.group(1).split(",") if x.strip())
        self.assertEqual(
            ui_set,
            sorted(name for name in badge_families() if name != "CrossProcess"),
        )

    def test_legend_lists_five_kinds(self):
        """图例端口标记节：dot 默认＋ring/converge/diverge/badge＋cross＋失败边全数在列。"""
        legend = APP[APP.index("function renderLegend"): APP.index("/* ---------- 顶栏")]
        for needle in (
            'lg-swatch pm-swatch"></span><span class="lg-name">dot',
            "pm-swatch pm-ring",
            "pm-swatch pm-converge",
            "pm-swatch pm-diverge",
            "pm-swatch pm-badge",
            "pm-swatch pm-cross",
            "lg-swatch pm-bad",
        ):
            self.assertIn(needle, legend, needle)

    def test_css_badge_glyphs(self):
        """.pm-badge 主 glyph＋图例样片 .lg-swatch.pm-badge 都在。"""
        self.assertIn(".pm-badge {", CSS)
        self.assertIn(".lg-swatch.pm-badge {", CSS)


if __name__ == "__main__":
    unittest.main()
