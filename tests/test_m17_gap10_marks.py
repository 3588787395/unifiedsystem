"""任务 17 缺口 10：补 35 端口代表的族定义与标记＋A-I 分组可浏览（VU-10；④ 六行细分）。

- 数据面（config/ports.py）：六族 visual_mark 细分——Filtered=funnel（圆形＋小漏斗）、
  TimerTrigger=ring-arrow（环形＋外箭头）、Control=square（方形）、PoolAlert=diverge-red
  （发散＋红色，Alert 映射）、Backpressure=backpressure（反向箭头）、ProcessBoundary=badge
  （缺口 10 不增 badge 族；双线断点＝UI pm-boundary 细化）。FAMILY_GROUPS（config/ports.py:1902）
  A-I 9 组 37 族名全在 FAMILIES：TimerIn 代表＝注册族名 "Timer"，ResyncRequest/Response、
  Fanout/Fanin 各拆两族名共一代表（35 代表＝37 族名）。graph_port_view（config/ports.py:2744
  "groups"）下发分组，run.py:918 原样透传零改动。
- ui 面（ui/app.js + ui/style.css）：portMark（ui/app.js:421）/portFamilyMark（:1358）各含
  六族细分分支（badge 分支 ProcessBoundary 加 pm-boundary 双线断点）；图例（:973 renderLegend）
  列六细分行；族注册表 A-I 分组渲染（portRegistryHits :1421/portRegistryRows :1448/
  portRegistryCountHTML :1478——组头＋组内命中数＋未分组段收尾＋计数行 A-I 概览）；
  CSS 主 glyph .pm-funnel/.pm-ring-arrow/.pm-square/.pm-alert/.pm-backpressure/.pm-boundary/
  .pfreg-group（ui/style.css:337/354/375/384/389/394/503）。
- 防漂移：值域十类由 test_m17_gap7_legend 锁定；本文件锁 35 代表 37 族名结构、
  图视图 "groups" 集成（graph_port_view＋System.graph()）与 ui 六细分锚。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.demo_graph import build_demo_dsl
from config.graph import compile_graph
from config.ports import FAMILIES, FAMILY_GROUPS, graph_port_view

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
PORTS = (ROOT / "config" / "ports.py").read_text(encoding="utf-8")

# 六族细分标记（spec 第 5 章 L983-1017；④ 表 :130/:134/:135/:139/:149/:162 六行）
GAP10_MARKS = {
    "Filtered": "funnel",
    "TimerTrigger": "ring-arrow",
    "Control": "square",
    "PoolAlert": "diverge-red",
    "Backpressure": "backpressure",
    "ProcessBoundary": "badge",  # 双线断点＝UI pm-boundary 细化，不增 badge 族
}

# A-I 分组（9 组 37 族名；组序＝规范第 5 章）
GAP10_GROUP_KEYS = ["A 基础", "B 定时", "C 池", "D 快照", "E 分片", "F 缓冲", "G 统计", "H 业务", "I 部署"]


class Gap10FamilyMarkDataTests(unittest.TestCase):
    """数据面：六族 visual_mark 细分＋A-I 分组结构（config/ports.py）。"""

    def test_six_refined_marks(self):
        """六族标记值逐一对表（Filtered 漏斗/TimerTrigger 外箭头/Control 方形/PoolAlert 发散红/Backpressure 反向箭头/ProcessBoundary badge）。"""
        for name, want in GAP10_MARKS.items():
            self.assertEqual(FAMILIES[name].visual_mark, want, name)

    def test_family_groups_structure(self):
        """FAMILY_GROUPS：A-I 9 组、37 族名、无重复、全在 FAMILIES；TimerIn 代表＝注册族名 Timer。"""
        groups = list(FAMILY_GROUPS)
        self.assertEqual([g for g, _ in groups], GAP10_GROUP_KEYS)
        flat = [x for _, fs in groups for x in fs]
        self.assertEqual(len(flat), 37)
        self.assertEqual(len(set(flat)), 37)
        for x in flat:
            self.assertIn(x, FAMILIES, x)
        mapping = dict(FAMILY_GROUPS)
        self.assertEqual(mapping["A 基础"], ("Normal", "Filtered", "Reliable", "Broadcast"))
        self.assertIn("Timer", mapping["B 定时"])  # TimerIn 代表＝注册族名 "Timer"
        self.assertIn("PoolAlert", mapping["C 池"])
        self.assertIn("ProcessBoundary", mapping["I 部署"])

    def test_35_reps_37_names(self):
        """35 代表＝37 族名：ResyncRequest/Response 与 Fanout/Fanin 各拆两族名共一代表。"""
        names = sum(len(fs) for _, fs in FAMILY_GROUPS)
        self.assertEqual(names, 37)
        self.assertEqual(names - 2, 35)


class Gap10GroupsViewTests(unittest.TestCase):
    """图视图集成：graph_port_view / System.graph() 下发 "groups"（run.py:918 零改动透传）。"""

    def test_graph_port_view_groups(self):
        """graph_port_view：键含 groups，内容＝A-I 9 组 37 族名（config/ports.py:2744）。"""
        compiled = compile_graph(build_demo_dsl(), expand=False)
        view = graph_port_view(compiled)
        self.assertIn("groups", view)
        self.assertEqual(list(view["groups"].keys()), GAP10_GROUP_KEYS)
        flat = [x for fs in view["groups"].values() for x in fs]
        self.assertEqual(len(flat), 37)
        for x in flat:
            self.assertIn(x, view["families"], x)

    def test_groups_line_pinned(self):
        """源锚：config/ports.py 有 "groups": dict(FAMILY_GROUPS), 一处（防漏发）。"""
        self.assertEqual(PORTS.count('"groups": dict(FAMILY_GROUPS),'), 1)


class Gap10MarkStructuralTests(unittest.TestCase):
    """ui/ 结构锚：细分标记落到 portMark/portFamilyMark/图例/注册表分组/CSS。"""

    def test_mark_chain_refinements(self):
        """portMark 与 portFamilyMark 各含五族细分分支（PM-FUNNEL/RING-ARROW/SQUARE/ALERT/BACKPRESSURE）。"""
        for needle in (
            'fam === "Filtered") shape = " pm-funnel"',
            'fam === "TimerTrigger") shape = " pm-ring-arrow"',
            'fam === "Control") shape = " pm-square"',
            'fam === "PoolAlert") shape = " pm-diverge pm-alert"',
            'fam === "Backpressure") shape = " pm-backpressure"',
        ):
            self.assertEqual(APP.count(needle), 2, needle)  # portMark ＋ portFamilyMark

    def test_boundary_decoration(self):
        """badge 分支 ProcessBoundary 加 pm-boundary 双线断点（两链各一处）。"""
        self.assertEqual(APP.count('(fam === "ProcessBoundary" ? " pm-boundary" : "")'), 2)

    def test_legend_refinement_rows(self):
        """图例端口标记节：六细分行全数在列（含 Filtered/TimerTrigger/Control/PoolAlert/Backpressure/ProcessBoundary）。"""
        legend = APP[APP.index("function renderLegend"): APP.index("/* ---------- 顶栏")]
        for needle in (
            "pm-swatch pm-funnel",
            "pm-swatch pm-ring-arrow",
            "pm-swatch pm-square",
            "pm-swatch pm-diverge pm-alert",
            "pm-swatch pm-backpressure",
            "pm-swatch pm-badge pm-boundary",
            "（缺口 10）",
        ):
            self.assertIn(needle, legend, needle)

    def test_registry_grouping(self):
        """族注册表 A-I 分组：组头＋未分组段收尾＋组内命中过滤＋计数行 A-I 概览。"""
        for needle in (
            "pfreg-group",
            "未分组（",
            "hitSet",
            'A-I 分组 " + groupKeys.length + " 组（35 代表）',
            "ports.groups",
        ):
            self.assertIn(needle, APP, needle)

    def test_css_glyphs(self):
        """CSS：六细分主 glyph＋注册表分组头全数在（ui/style.css:337/354/375/384/389/394/503）。"""
        for sel in (
            ".pm-funnel {",
            ".pm-funnel::after {",
            ".pm-ring-arrow {",
            ".pm-square {",
            ".pm-alert {",
            ".pm-backpressure {",
            ".pm-boundary {",
            ".pm-boundary::before",
            ".pm-boundary::after",
            ".pfreg-group {",
        ):
            self.assertIn(sel, CSS, sel)


if __name__ == "__main__":
    unittest.main()
