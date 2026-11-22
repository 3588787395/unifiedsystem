"""② VU-19/V5-7（任务 17 缺口 14）：原始边界开关——消除记录切换原始/消除视图。

VU-19 要求「纯组织消除标记、端口等价、原始边界开关」，V5-7 要求「已消除容器可开关重现
原始边界」。缺口 14 落地（纯 ui/ 侧，消费既有 /api/linter eliminations 数据链，零后端改动）：
- ui/app.js:46 state.rawBoundary 默认 false（消除视图为默认）
- ui/app.js:2232-2246 linterEliminationsHTML 顶部切换芯片 lint-raw-toggle（原始视图/消除视图）
- ui/app.js:2940-2946 消除记录区委托点击：翻转 state.rawBoundary → 重渲染 linter ＋ drawLinks
- ui/app.js:712-782 drawLinks ghost 块：对每条消除记录重现被消除容器的原始虚线框
  （ghost-frame/ghost-frame-label/ghost-frame-sub）与原始进出边（ghost-edge：
  in_stream 生产者 → 虚线框 → rewired 下游；上下游不可追溯的记录仅由列表承载）
- 数据链：config/graph.py:2473-2483 eliminate_pure_bodies 记录（removed/in_stream/
  out_stream/rewired/equivalent）→ config/linter.py:683 lint_graph eliminations → /api/linter
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(*parts: str) -> str:
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


class EliminationRecordContractTests(unittest.TestCase):
    """消除记录数据链契约（config 侧只读锚定，UI ghost 消费的字段由此保证）。"""

    def test_eliminate_record_fields(self):
        """eliminate_pure_bodies 记录含 removed/in_stream/out_stream/rewired/equivalent/reason（config/graph.py:2473-2483）。"""
        src = read("config", "graph.py")
        self.assertIn('"removed": target.id', src)
        self.assertIn('"in_stream": in_stream', src)
        self.assertIn('"out_stream": out_stream', src)
        self.assertIn('"rewired": rewired', src)
        self.assertIn('"equivalent": True', src)
        self.assertIn('"reason": "S=∅ ∧ f=forward"', src)

    def test_linter_exposes_eliminations(self):
        """lint_graph 返回 eliminations（config/linter.py:683）→ /api/linter → pollLinter state.linter。"""
        src = read("config", "linter.py")
        self.assertIn('"eliminations": list(getattr(compiled, "eliminations", []) or [])', src)
        app = read("ui", "app.js")
        self.assertIn("state.linter = data", app)  # pollLinter 存 linter 载荷


class RawBoundaryToggleTests(unittest.TestCase):
    """原始边界开关：消除记录区切换芯片＋委托点击（默认消除视图）。"""

    def test_state_default_off(self):
        """state.rawBoundary 默认 false——消除视图为默认（ui/app.js:46）。"""
        app = read("ui", "app.js")
        self.assertIn("rawBoundary: false", app)

    def test_toggle_chip_in_eliminations_section(self):
        """linterEliminationsHTML 顶部切换芯片 lint-raw-toggle，标签随状态切换原始视图/消除视图（ui/app.js:2232-2246）。"""
        app = read("ui", "app.js")
        self.assertIn('class="lint-raw-toggle\' + (state.rawBoundary ? " on" : "")', app)
        self.assertIn('(state.rawBoundary ? "原始视图" : "消除视图")', app)
        self.assertIn('切换原始/消除视图（V5-7 原始边界开关）', app)

    def test_delegated_click_handler(self):
        """消除记录区委托点击：翻转 rawBoundary → 重渲染 linter ＋ drawLinks（ui/app.js:2940-2946）。"""
        app = read("ui", "app.js")
        self.assertIn('$("panel-linter").addEventListener("click"', app)
        self.assertIn('if (!event.target.closest(".lint-raw-toggle")) return;', app)
        self.assertIn("state.rawBoundary = !state.rawBoundary;", app)
        self.assertIn("safeRender(renderLinter, state.linter)", app)


class RawBoundaryGhostTests(unittest.TestCase):
    """原始虚线框重现：drawLinks ghost 块（V5-7 原始虚线框可开关重现）。"""

    def test_ghost_block_guarded_by_switch(self):
        """ghost 块由 state.rawBoundary 守卫（ui/app.js:712）。"""
        app = read("ui", "app.js")
        self.assertIn("if (state.rawBoundary) {", app)

    def test_ghost_frame_elements(self):
        """原始虚线框 ghost-frame＋框内 removed 体名与进出流标注（ghost-frame-label/ghost-frame-sub）。"""
        app = read("ui", "app.js")
        self.assertIn("class=\"ghost-frame\"", app)
        self.assertIn("class=\"ghost-frame-label\"", app)
        self.assertIn("ghost-frame-sub", app)
        self.assertIn("原始边界（V5-7）", app)

    def test_ghost_edge_paths(self):
        """原始进/出边 ghost-edge：in_stream 生产者 → 虚线框 → rewired 下游，色随流。"""
        app = read("ui", "app.js")
        self.assertIn('class="link ghost-edge"', app)
        self.assertIn("streamHue(inStream)", app)
        self.assertIn("streamHue(outStream)", app)

    def test_upstream_downstream_resolution(self):
        """上游＝当前仍在图中生产 in_stream 的卡；下游＝rewired 里仍在图中的卡。"""
        app = read("ui", "app.js")
        self.assertIn("c.prods.indexOf(inStream) < 0", app)
        self.assertIn('elements.get(String(row.body || ""))', app)

    def test_unresolvable_record_skipped(self):
        """上下游不可追溯（级联消除等）的记录跳过画布重现，仅由消除记录列表承载。"""
        app = read("ui", "app.js")
        self.assertIn("if (!ups.length || !downs.length) return;", app)


class RawBoundaryStyleTests(unittest.TestCase):
    """原始边界开关样式与帮助文档。"""

    def test_css_toggle_and_ghost(self):
        """style.css：lint-raw-toggle/on 芯片样式＋ghost-frame-label/ghost-frame-sub 文字样式。"""
        css = read("ui", "style.css")
        self.assertIn(".lint-raw-toggle {", css)
        self.assertIn(".lint-raw-toggle.on {", css)
        self.assertIn(".ghost-frame-label {", css)
        self.assertIn(".ghost-frame-sub {", css)

    def test_help_row_documents_switch(self):
        """帮助浮层记录原始边界开关用法（ui/index.html:288）。"""
        html = read("ui", "index.html")
        self.assertIn("<b>原始边界开关</b>", html)
        self.assertIn("原始虚线框与原始进出边", html)


if __name__ == "__main__":
    unittest.main()
