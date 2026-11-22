"""任务 17 缺口 2：PortInspector 面板契约测试（ports 视图数据形状＋ui/ 结构锚）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System

# §15.2 端口切面序列化字段全集（InPort/OutPort.to_dict → config/ports.py:74/:104）
IN_PORT_FIELDS = {
    "stream", "kinds", "subjects", "expect_sem", "version_range",
    "key", "order_req", "droppable", "family", "role",
}
OUT_PORT_FIELDS = {
    "stream", "schema", "sem", "key", "order", "version",
    "pri_class", "family", "role",
}
# 端口边（derive_ports → config/ports.py:2114-2121）与族表（PortFamily.to_dict）
EDGE_FIELDS = {"stream", "from", "to", "family", "valid", "dim"}
FAMILY_FIELDS = {
    "name", "direction", "sem", "schema_domain", "allowed_roles",
    "forbidden_roles", "default_match", "linter_rule", "visual_mark",
}


class PortInspectorDataTests(unittest.TestCase):
    """ports 视图（graph_port_view → run.py:918 → PortInspector 面板）数据契约。"""

    @classmethod
    def setUpClass(cls):
        cls.system = System(clock=BacktestClock(0.0), advance_step=1.2, dsl=BUSINESS_DSL)
        cls.ports = cls.system.graph()["ports"]

    def test_view_top_level_keys(self):
        """ports 视图六键：bodies/edges/families/groups（缺口 10 A-I 分组）/issues/summary。"""
        self.assertEqual(
            {"bodies", "edges", "families", "groups", "issues", "summary"},
            set(self.ports),
        )

    def test_bodies_in_out_port_fields(self):
        """每体 in 端口十字段、out 端口九字段全集（§15.2）。"""
        bodies = self.ports["bodies"]
        self.assertTrue(bodies)
        in_ports = []
        out_ports = []
        for body in bodies.values():
            self.assertEqual({"in", "out"}, set(body))
            in_ports.extend(body["in"])
            out_ports.extend(body["out"])
        self.assertTrue(in_ports)
        self.assertTrue(out_ports)
        for port in in_ports:
            self.assertEqual(IN_PORT_FIELDS, set(port), port["stream"])
        for port in out_ports:
            self.assertEqual(OUT_PORT_FIELDS, set(port), port["stream"])

    def test_edges_fields_and_valid_bool(self):
        """端口边六字段全集，valid 恒为 bool（面板 ✓/✗ 匹配状态列）。"""
        edges = self.ports["edges"]
        self.assertTrue(edges)
        for edge in edges:
            self.assertEqual(EDGE_FIELDS, set(edge), edge["stream"])
            self.assertIsInstance(edge["valid"], bool)

    def test_families_fields_and_timer_ring(self):
        """端口族九字段全集；Timer 族行内标记为 ring。"""
        families = self.ports["families"]
        self.assertTrue(families)
        for name, family in families.items():
            self.assertEqual(name, family["name"])
            self.assertEqual(FAMILY_FIELDS, set(family), name)
        self.assertEqual(families["Timer"]["visual_mark"], "ring")

    def test_issues_count_matches_summary(self):
        """E-PORT 问题清单条数与 summary.issues 一致。"""
        self.assertEqual(self.ports["summary"]["issues"], len(self.ports["issues"]))


class PortInspectorStructuralTests(unittest.TestCase):
    """PortInspector 面板 ui/ 结构锚：面板壳、渲染入口与事件委托、样式类。"""

    @classmethod
    def setUpClass(cls):
        cls.page = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        cls.app = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")

    def test_index_html_panel_anchors(self):
        """面板壳：panel-ports/tag-ports/PortInspector，位于 SubscriptionTable 与 BodyInspector 之间。"""
        for anchor in ("PortInspector", "panel-ports", "tag-ports", "任务 17 缺口 2"):
            self.assertIn(anchor, self.page, anchor)
        self.assertLess(self.page.index("SubscriptionTable"), self.page.index("PortInspector"))
        self.assertLess(self.page.index("PortInspector"), self.page.index("BodyInspector"))

    def test_app_js_render_and_delegation(self):
        """渲染入口与委托：renderPortInspector、体 chips（data-port-body）、族标签（data-port-fam）、展开记忆 portFamOpen。"""
        for anchor in (
            "function renderPortInspector",
            "data-port-body",
            "data-port-fam",
            "portFamOpen",
            "portBody",
        ):
            self.assertIn(anchor, self.app, anchor)
        # 渲染入口 ≥4：pollGraph 钩子、画布选卡联动、体 chips 委托、族标签委托
        self.assertGreaterEqual(self.app.count("renderPortInspector();"), 4)

    def test_style_css_classes(self):
        """样式类：端口行 .pport、族属性块 .pfam-block、端口边 .pedge、行内族标记 .pm-inline。"""
        for anchor in (".pport", ".pfam-block", ".pedge", ".pm-inline"):
            self.assertIn(anchor, self.css, anchor)


if __name__ == "__main__":
    unittest.main()
