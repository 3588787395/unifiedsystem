# -*- coding: utf-8 -*-
"""任务 17 缺口 15：主画布「引擎」抽象框／卡片顶部签名／调用箭头闪烁（① S4 业务可视化）。

三件套（spec S4 业务可视化 L243-246）：
- 「引擎」抽象框：drawLinks 内 SVG 绘制（框＋唯一签名标注），箭头指向顶层激活卡片
  （iterate 只调顶层 fn，未激活虚线占位不画；engine/body.py:1 唯一签名实证）；
- 卡片顶部显示签名：cardHTML 每卡顶部 .card-sig 行 (S_b×ℰ)→(S_b×ℰ)；
- 调用箭头闪烁：renderTopbar 检出迭代推进 → #links 加 flash 类 620ms（CSS 动画脉冲）。

矩阵：① S4 业务可视化 ❌→✅（行 ⚠️→✅）；② VU-04 ⚠️→✅。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
CSS = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")
HTML = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")


class Gap15EngineBoxTests(unittest.TestCase):
    """主画布「引擎」抽象框：框体、签名标注、激活卡箭头、箭头闪烁链。"""

    def test_engine_box_and_signature_labels(self):
        """drawLinks 画引擎抽象框（ebox 框＋⚡ 标题行＋唯一签名副行＋S4 tooltip）。"""
        self.assertIn('class="ebox"', APP)
        self.assertIn("⚡ 引擎 Engine.iterate", APP)
        self.assertIn(
            '唯一签名 (S_b×ℰ)→(S_b×ℰ) · 调用顶层激活 \' + engineTargets.length +',
            APP,
        )
        self.assertIn("引擎抽象框（S4）: Engine.iterate 每帧按层调用顶层统一体 fn", APP)

    def test_engine_arrows_target_active_top_level_cards_only(self):
        """箭头只指向顶层激活卡片（未激活虚线占位不画），箭头带 earrow 箭头头部。"""
        self.assertIn("const engineTargets = [];", APP)
        self.assertIn("if (!c.active) return;", APP)
        self.assertIn('class="ecall"', APP)
        self.assertIn('marker id="earrow"', APP)
        self.assertIn('marker-end="url(#earrow)"', APP)

    def test_engine_flash_on_iteration_advance(self):
        """迭代推进触发 #links.flash（移除→强制重排→重加，620ms 后移除）。"""
        self.assertIn("state.lastEngineIter !== t.iteration", APP)
        self.assertIn('links.classList.add("flash");', APP)
        self.assertIn("}, 620);", APP)

    def test_card_top_signature_line(self):
        """cardHTML 每卡顶部 .card-sig 行：唯一签名 (S_b×ℰ)→(S_b×ℰ)，tooltip 双口径。"""
        self.assertIn(
            '<div class="card-sig" title="唯一签名（S4）：只有一种函数签名 '
            '(S_b×ℰ)→(S_b×ℰ)＝fn(state,[events])→(state,[events])">'
            "(S_b×ℰ)→(S_b×ℰ)</div>",
            APP,
        )
        # BodyInspector 既有签名行保留（① S4 调试可视化，锚收尾统一重勘）
        self.assertIn(
            '<div class="ins-kv"><em>签名</em> fn(state, [events]) → (state, [events])</div>',
            APP,
        )


class Gap15StyleTests(unittest.TestCase):
    """样式：引擎框/签名行/闪烁动画与顶部巷道。"""

    def test_engine_box_and_flash_styles(self):
        """ebox/ecall 基线样式＋flash 动画（ecall-pulse/ebox-pulse）。"""
        self.assertIn("#links .ebox {", CSS)
        self.assertIn("#links path.ecall {", CSS)
        self.assertIn("#links.flash path.ecall {", CSS)
        self.assertIn("animation: ecall-pulse 0.6s ease-out;", CSS)
        self.assertIn("animation: ebox-pulse 0.6s ease-out;", CSS)
        self.assertIn("@keyframes ecall-pulse {", CSS)
        self.assertIn("@keyframes ebox-pulse {", CSS)

    def test_card_sig_and_top_lane_styles(self):
        """.card-sig 行样式＋#columns 顶部巷道 56px（容纳引擎抽象框）。"""
        self.assertIn(".card-sig {", CSS)
        self.assertIn("padding: 56px 28px 40px;", CSS)


class Gap15HelpAndSemanticTests(unittest.TestCase):
    """帮助浮层与唯一签名语义实证。"""

    def test_help_row_for_engine_box(self):
        """交互帮助新增「引擎抽象框」行（S4 三件套说明）。"""
        self.assertIn("<b>引擎抽象框</b>", HTML)
        self.assertIn("随迭代推进闪烁", HTML)
        self.assertIn("(S_b×ℰ)→(S_b×ℰ)", HTML)

    def test_unique_signature_law(self):
        """引擎侧唯一签名实证：engine/body.py 头注「只有一种函数签名」＋fn 单可调用字段。"""
        body = (ROOT / "engine" / "body.py").read_text(encoding="utf-8")
        self.assertIn("只有一种函数签名", body)
        self.assertIn("fn: Callable", body)


if __name__ == "__main__":
    unittest.main()
