"""任务 17 缺口 8b：函数族注册表浏览 UI（FormulaRegistry 面板，S22/VU-22 F 半）。

- 数据面：config/ports.py FORMULA_FAMILIES 静态声明四族 17 代表（矩阵 ⑤ S13-S16 全集）；
  formula_registry_view 运行时反射 formulas.family_a-d 的 __code__.co_firstlineno——
  锚「formulas/family_X.py:行」随源码漂移自动勘正（formulas 包按 §13.5 无运行时注册表，
  本测试同时锁定锚与源码 def 行逐一致）；run.py graph() "formulas" 键下发
  （镜像缺口 8 端口族注册表 /api/graph 通路，engine/sdk 零改动）。
- ui 面：FormulaRegistry 面板（panel-formulas/tag-formulas，PortInspector 与 BodyInspector
  之间）、过滤框 id=formula-fam-query（sidebar 委托＋焦点守卫——输入中轮询只刷列表/计数，
  不重建输入框）、列表 id=formula-fam-list、计数 id=formula-fam-count、
  族行 data-formula-fam-row 展开（formulaOpen 记忆）、tag 显示代表函数总数；
  过滤语义与 ui/app.js formulaRegistryHits 同构（族名/模块/说明/代表函数名＋说明小写子串）。
- CSS：.pfreg-fns/.pfreg-fn/.pfreg-fndesc 代表函数行主题（复用缺口 8 .psearch/.pfreg 框架）。
"""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.ports import formula_registry_view

APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
RUN = (ROOT / "run.py").read_text(encoding="utf-8")


def registry_hits(view, query):
    """与 ui/app.js formulaRegistryHits 同语义：族名/模块/说明/代表函数名＋说明连接小写子串。"""
    q = query.strip().lower()
    out = []
    for fam in view["families"]:
        hay = " ".join(
            [fam["name"], fam.get("module") or "", fam.get("desc") or ""]
            + [fn["name"] + " " + (fn.get("desc") or "") for fn in fam["functions"]]
        ).lower()
        if q in hay:
            out.append(fam["key"])
    return out


class FormulaRegistryDataTests(unittest.TestCase):
    """数据契约：四族 17 代表＋行号反射锚与源码 def 行逐一致。"""

    def test_view_contract_four_families_17_functions(self):
        """四族键序 family_a-d；代表 4/5/4/4＝17；summary 与列表一致。"""
        view = formula_registry_view()
        self.assertEqual([f["key"] for f in view["families"]],
                         ["family_a", "family_b", "family_c", "family_d"])
        counts = {f["key"]: len(f["functions"]) for f in view["families"]}
        self.assertEqual(counts, {"family_a": 4, "family_b": 5, "family_c": 4, "family_d": 4})
        self.assertEqual(view["summary"], {"families": 4, "functions": 17})
        self.assertEqual(sum(counts.values()), 17)

    def test_anchor_lines_match_actual_defs(self):
        """锚＝运行时反射 def 行：与源码 ^def NAME( 逐一致，格式 module:line。"""
        view = formula_registry_view()
        for fam in view["families"]:
            src = (ROOT / fam["module"]).read_text(encoding="utf-8")
            for fn in fam["functions"]:
                self.assertEqual(fn["anchor"], fam["module"] + ":" + str(fn["line"]), fn["name"])
                m = re.search(r"^def %s\(" % re.escape(fn["name"]), src, flags=re.M)
                self.assertIsNotNone(m, fn["name"])
                self.assertEqual(fn["line"], src[: m.start()].count("\n") + 1, fn["name"])

    def test_family_forms_and_signature_desc(self):
        """族名携形态 A-D；B 增量签名与 L 槽归属、D 绝不放热点路径写进说明。"""
        view = formula_registry_view()
        descs = {f["key"]: f["name"] + " " + f["desc"] for f in view["families"]}
        self.assertIn("形态 A", descs["family_a"])
        self.assertIn("(window_state, x, params)", descs["family_b"])
        self.assertIn("L 槽", descs["family_b"])
        self.assertIn("热点路径", descs["family_c"] + descs["family_d"])
        self.assertIn("绝不放事件热点路径", descs["family_d"])

    def test_run_graph_payload_wires_formulas(self):
        """run.py graph() 增 "formulas" 键（缺口 8b 下发）＋config.ports 导入。"""
        self.assertIn('"formulas": formula_registry_view()', RUN)
        self.assertIn("from config.ports import formula_registry_view, graph_port_view", RUN)


class FormulaFilterSemanticTests(unittest.TestCase):
    """过滤语义数据面（与 formulaRegistryHits 同构）。"""

    def test_empty_query_lists_all_families(self):
        """空过滤词＝四族全量。"""
        view = formula_registry_view()
        self.assertEqual(len(registry_hits(view, "")), 4)

    def test_function_desc_hits_own_family(self):
        """代表函数说明词回命中其族（welford→B、回撤→A、风险平价→D）。"""
        view = formula_registry_view()
        self.assertEqual(registry_hits(view, "welford"), ["family_b"])
        self.assertEqual(registry_hits(view, "回撤"), ["family_a"])
        self.assertEqual(registry_hits(view, "风险平价"), ["family_d"])

    def test_form_words_hit(self):
        """形态词命中对应族（横截面→C、形态 D→D），互不误伤。"""
        view = formula_registry_view()
        self.assertEqual(registry_hits(view, "横截面"), ["family_c"])
        self.assertEqual(registry_hits(view, "形态 D"), ["family_d"])

    def test_garbage_query_hits_nothing(self):
        """乱词零命中（UI 显示「无匹配函数族」）。"""
        view = formula_registry_view()
        self.assertEqual(registry_hits(view, "zzz不存在"), [])


class FormulaRegistryStructuralTests(unittest.TestCase):
    """ui/ 结构锚：面板壳、四助手、稳定 id、焦点守卫、委托、pollGraph 钩子、CSS。"""

    def test_panel_shell_position(self):
        """面板壳：FormulaRegistry/panel-formulas/tag-formulas，位于 PortInspector 与 BodyInspector 之间。"""
        self.assertLess(HTML.index('id="panel-ports"'), HTML.index('id="panel-formulas"'))
        self.assertLess(HTML.index('id="panel-formulas"'), HTML.index('id="panel-inspector"'))
        for anchor in ("FormulaRegistry", "任务 17 缺口 8b", "tag-formulas", "panel-formulas"):
            self.assertIn(anchor, HTML, anchor)

    def test_helpers_and_ids(self):
        """注册表四助手（命中/行/计数/渲染）与三个稳定 DOM id。"""
        for needle in (
            "function formulaRegistryHits",
            "function formulaRegistryRows",
            "function formulaRegistryCountHTML",
            "function renderFormulaRegistry",
            'id="formula-fam-query"',
            'id="formula-fam-list"',
            'id="formula-fam-count"',
        ):
            self.assertIn(needle, APP, needle)

    def test_state_init_and_row_expand(self):
        """状态初始化（formulaOpen/formulaQuery）与族行 data-formula-fam-row 展开。"""
        self.assertIn("formulaOpen: new Set()", APP)
        self.assertIn('formulaQuery: ""', APP)
        self.assertIn("data-formula-fam-row", APP)
        self.assertIn("state.formulaOpen.has(famKey)", APP)

    def test_focus_guard_and_delegated_input(self):
        """焦点守卫（activeElement 判定，输入中轮询不重建输入框）与 sidebar 输入委托。"""
        self.assertIn("document.activeElement === queryEl", APP)
        self.assertIn('event.target.id !== "formula-fam-query"', APP)

    def test_pollgraph_hook_after_portinspector(self):
        """pollGraph 图刷新渲染函数族注册表（renderPortInspector 之后）。"""
        self.assertIn("renderPortInspector();\n    renderFormulaRegistry();", APP)

    def test_css_theme(self):
        """样式：代表函数行主题 .pfreg-fns/.pfreg-fn/.pfreg-fndesc（复用缺口 8 框架）。"""
        for needle in (".pfreg-fns", ".pfreg-fn", ".pfreg-fndesc"):
            self.assertIn(needle, CSS, needle)


if __name__ == "__main__":
    unittest.main()
