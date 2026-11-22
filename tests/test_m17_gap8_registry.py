"""任务 17 缺口 8：端口族注册表浏览 UI（PortInspector「族注册表」视图）。

- 数据面：families 视图＝FAMILIES 全量（run.py graph_port_view 下发，经 /api/graph）；
  过滤语义与 ui/app.js portRegistryHits 同构——族名/schema_domain/sem/linter_rule/
  visual_mark 连接后小写子串匹配，空词＝全量。
- ui 面：双视图切换（逐体/族注册表，data-port-view）、过滤框 id=port-fam-query
  （委托到 sidebar 监听、焦点守卫——输入中轮询只刷列表不重建输入框）、
  列表 id=port-fam-list、计数 id=port-fam-count、族行 data-port-fam-row 展开
  （复用 portFamOpen/portFamilyBlock）、tag 显示族总数。
- CSS：.psearch 过滤框、.pfreg 族行主题。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.ports import FAMILIES

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")


def registry_hits(query):
    """与 ui/app.js portRegistryHits 同语义：名称+schema_domain+sem+linter_rule+visual_mark 小写子串。"""
    q = query.strip().lower()
    hits = []
    for name, fam in sorted(FAMILIES.items()):
        hay = " ".join([
            name,
            fam.schema_domain or "",
            fam.sem or "",
            " ".join(fam.linter_rule or []),
            fam.visual_mark or "",
        ]).lower()
        if q in hay:
            hits.append(name)
    return hits


class RegistryFilterDataTests(unittest.TestCase):
    """注册表过滤语义数据面（与 portRegistryHits 同构）。"""

    def test_empty_query_lists_all_families(self):
        """空过滤词＝注册表全量（families 视图下发 FAMILIES 全量）。"""
        self.assertEqual(len(registry_hits("")), len(FAMILIES))

    def test_name_sem_and_linter_hits(self):
        """命中族名（timer）、linter 规则（e-port-17）、域内词（migration）。"""
        self.assertIn("Timer", registry_hits("timer"))
        self.assertIn("CrossProcess", registry_hits("e-port-17"))
        self.assertIn("Migration", registry_hits("migration"))

    def test_dot_families_not_hit_by_badge_query(self):
        """「badge」只命徽章五族，Normal（dot）不在其中。"""
        hits = registry_hits("badge")
        self.assertIn("CrossProcess", hits)
        for name in ("PureOrganizerEliminated", "ProcessBoundary", "Replica", "Migration"):
            self.assertIn(name, hits, name)
        self.assertNotIn("Normal", hits)


class RegistryStructuralTests(unittest.TestCase):
    """ui/ 结构锚：视图切换、过滤框、焦点守卫、族行展开。"""

    def test_view_toggle_chips(self):
        """双视图 chips：逐体（body，默认）与族注册表（registry）。"""
        self.assertIn('data-port-view="body"', APP)
        self.assertIn('data-port-view="registry"', APP)
        self.assertIn('portView: "body"', APP)

    def test_state_and_filter_query_init(self):
        """状态初始化：portView 默认逐体；portFamQuery 过滤词初值空。"""
        self.assertIn("portFamQuery", APP)
        self.assertIn('portFamQuery: ""', APP)

    def test_registry_helpers_and_ids(self):
        """注册表三助手（命中/行/计数）与三个稳定 DOM id。"""
        for needle in (
            "function portRegistryHits",
            "function portRegistryRows",
            "function portRegistryCountHTML",
            'id="port-fam-query"',
            'id="port-fam-list"',
            'id="port-fam-count"',
        ):
            self.assertIn(needle, APP, needle)

    def test_focus_guard_light_update(self):
        """焦点守卫：输入中轮询只刷新列表/计数（activeElement 判定），不重建输入框。"""
        self.assertIn("document.activeElement === queryEl", APP)

    def test_delegated_input_listener(self):
        """过滤输入委托到 sidebar（渲染重建输入框后监听仍有效），非过滤框输入直接返回。"""
        self.assertIn('event.target.id !== "port-fam-query"', APP)

    def test_row_expand_and_state_reuse(self):
        """族行 data-port-fam-row 展开，复用 portFamOpen 记忆与 portFamilyBlock 属性块。"""
        self.assertIn("data-port-fam-row", APP)

    def test_registry_tag_shows_total(self):
        """注册表视图下面板 tag 显示族总数（String(reg.total)）。"""
        self.assertIn("String(reg.total)", APP)

    def test_css_theme(self):
        """样式：过滤框 .psearch 与族行 .pfreg 系（含名称/概要/meta）。"""
        for needle in (".psearch", ".pfreg", ".pfreg-name", ".pfreg-meta"):
            self.assertIn(needle, CSS, needle)


if __name__ == "__main__":
    unittest.main()
