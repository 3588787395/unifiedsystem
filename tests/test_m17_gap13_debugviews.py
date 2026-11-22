"""⓪ 0.3（任务 17 缺口 13）：生产环境关闭调试视图开关——默认开规则＋结构锚。

规则 0.3：「开发者视图默认开、可关；生产可关调试视图」。缺口 13 落地（纯 ui/ 侧）：
- ui/index.html:44-45 顶栏按钮 btn-debugviews（默认 class="on"、文本「调试视图 开」）
- ui/app.js:45 state.debugViews 默认 true
- ui/app.js:2956-2979 initDebugViews：?debug=0/1 一次性设定并记忆 localStorage
  dsu-debug-views（存储被禁时仅本会话生效）；关闭＝body.no-debug-views 隐藏开发者侧栏
- ui/style.css:773-776 body.no-debug-views #sidebar { display:none }
- ui/index.html:287 帮助浮层记录 ?debug=0/1 用法（生产部署链接级默认关）
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_ui(name: str) -> str:
    return (ROOT / "ui" / name).read_text(encoding="utf-8")


class DebugViewsDefaultTests(unittest.TestCase):
    """0.3 前半句：开发者视图默认开（state 与按钮双默认）。"""

    def test_state_defaults_on(self):
        """state.debugViews 默认 true（ui/app.js:45）。"""
        app = read_ui("app.js")
        self.assertIn("debugViews: true", app)

    def test_button_defaults_on(self):
        """btn-debugviews 默认 class="on" 且显示「调试视图 开」（ui/index.html:44-45）。"""
        html = read_ui("index.html")
        self.assertIn('id="btn-debugviews"', html)
        self.assertIn(
            'class="on" title="切换调试视图（开发者侧栏；生产可关）">调试视图 开</button>',
            html,
        )


class DebugViewsStructuralTests(unittest.TestCase):
    """0.3 后半句：可关＋生产可关（切换、CSS 钩子、?debug 链接级、记忆、重排、文档）。"""

    def test_toggle_handler_flips_state(self):
        """点击 btn-debugviews 翻转 state.debugViews（ui/app.js:2971-2978）。"""
        app = read_ui("app.js")
        self.assertIn('$("btn-debugviews").addEventListener("click"', app)
        self.assertIn("state.debugViews = !state.debugViews;", app)

    def test_css_hook_hides_sidebar(self):
        """body.no-debug-views 钩子＋style.css 隐藏 #sidebar（ui/app.js:2968/:2974；ui/style.css:773-776）。"""
        app = read_ui("app.js")
        css = read_ui("style.css")
        self.assertIn('classList.toggle("no-debug-views"', app)
        self.assertIn("body.no-debug-views #sidebar", css)
        self.assertIn("display: none", css)

    def test_url_param_sets_and_persists(self):
        """?debug=0/1 URL 参数一次性设定并写入记忆（ui/app.js:2965-2966）。"""
        app = read_ui("app.js")
        self.assertIn('new URLSearchParams(location.search).get("debug")', app)
        self.assertIn('urlDebug === "0" || urlDebug === "1"', app)

    def test_localstorage_memory_with_fallback(self):
        """localStorage dsu-debug-views 记忆，存储被禁（隐私模式）时降级为本会话（ui/app.js:2960/:2963）。"""
        app = read_ui("app.js")
        self.assertIn('localStorage.getItem("dsu-debug-views")', app)
        self.assertIn('localStorage.setItem("dsu-debug-views"', app)
        self.assertIn("catch (err) { return null; }", app)

    def test_canvas_relayouts_on_toggle(self):
        """切换后调用 drawLinks() 立即重排主画布（与 window resize 同路径）。"""
        app = read_ui("app.js")
        self.assertIn("drawLinks(); // 侧栏隐藏/恢复后主画布立即重排", app)

    def test_help_overlay_documents_switch(self):
        """帮助浮层记录调试视图开关与 ?debug=0/1 用法（ui/index.html:287）。"""
        html = read_ui("index.html")
        self.assertIn("<b>调试视图 开/关</b>", html)
        self.assertIn("?debug=0 或 ?debug=1 一次性设定并记忆", html)


if __name__ == "__main__":
    unittest.main()
