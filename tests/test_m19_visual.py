# -*- coding: utf-8 -*-
"""任务 19 视觉契约：场动态数值层 UI 接线（app.js/style.css 标记面）。

覆盖 12 行翻转的前端语义——F-DYN-04 引力辉光（--fd-g 内晕）、F-DYN-06/07＋
V-DYN-06/V-OP-07 层差速漂移（field-drift 关键帧×列惯性）、F-DYN-08 折叠涌现
（field-fold 状态类）、F-DYN-09/10 参数配置单源＋模式切换控件（field-mode）、
V-DYN-01 热点光晕（--fd-hot 卡面暖晕＋画布背景场光）、V-DYN-02/07 粒子场梯度
×流出速率调制（fieldFactor）。
设计规范：docs/deepseek_text_20261107_8121c1.txt L885-891/L1010/L1040/1041/
1045/1046/L1357；V-NO-17（L1054）同一卡片语法——只加 CSS 变量与状态类。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

UI = ROOT / "ui"
APP = (UI / "app.js").read_text(encoding="utf-8")
CSS = (UI / "style.css").read_text(encoding="utf-8")


class AppJsFieldModuleTests(unittest.TestCase):
    """app.js 场动态模块：计算/应用/切换三段函数族齐全且被 pollGraph 挂钩。"""

    def test_field_module_functions(self):
        for name in (
            "fieldHotSamples", "fieldHotNorm", "fieldPassRate", "fieldActiveView",
            "computeFieldLayer", "applyFieldGlow", "buildFieldModeSwitch",
            "syncFieldModeSwitch", "applyFieldMode",
        ):
            self.assertIn("function " + name + "(", APP, "场动态函数 %s 缺失" % name)

    def test_pollgraph_hooks_in_order(self):
        """计算层在 renderColumns 前、光晕定位在渲染后（时序契约）。"""
        self.assertIn("computeFieldLayer();", APP)
        self.assertIn("buildFieldModeSwitch();", APP)
        self.assertIn("applyFieldGlow();", APP)
        compute_at = APP.index("computeFieldLayer();")
        render_at = APP.index("renderColumns(state.graph);")
        glow_at = APP.rindex("applyFieldGlow();")
        self.assertLess(compute_at, render_at, "场层必须先算后渲染（卡级变量依赖）")
        self.assertLess(render_at, glow_at, "背景光晕须在 DOM 渲染后定位")

    def test_state_field_persistence(self):
        self.assertIn("modeOverride: null", APP, "模式切换须跨 2s 轮询保持（F-DYN-10）")
        self.assertIn("prev: {}", APP, "EMA 漂移记忆须持久（F-DYN-07 惯性约束）")
        self.assertIn("field.prev[card.id] = amp;", APP)
        self.assertIn("state.field.modeOverride = mode;", APP)

    def test_card_variables_and_fold_class(self):
        for marker in (
            "--fd-hot:", "--fd-ax:", "--fd-ay:", "--fd-dur:", "--fd-g:",
            "--fd-fold-t:", "field-fold",
        ):
            self.assertIn(marker, APP, "卡级场变量/折叠类 %s 缺失" % marker)

    def test_hot_sampling_digs_composite_children(self):
        """热点数据在复合体子体 state（sdk/composite.py children）——递归一层。"""
        self.assertIn("node.children", APP)
        self.assertIn("node.hot", APP)
        self.assertIn("node.last", APP)
        self.assertIn('collect(node.children[key]);', APP)

    def test_pass_rate_from_real_throughput(self):
        """通过率＝admitted/submitted（真实吞吐，非预设）。"""
        self.assertIn("pool.throughput", APP)
        self.assertIn("thr.submitted", APP)
        self.assertIn("thr.admitted", APP)
        self.assertIn("collapse_pass_weight", APP)
        self.assertIn("collapse_capacity_weight", APP)
        self.assertIn("collapse_threshold", APP)

    def test_tooltip_field_row(self):
        self.assertIn('class="tt-field"', APP)
        self.assertIn("通过率 ", APP)
        self.assertIn("惯性 ", APP)

    def test_legend_field_section(self):
        self.assertIn("场动态（任务 19", APP)
        for marker in ("fd-hot-swatch", "fd-glow-swatch", "fd-drift-swatch",
                       "fd-fold-swatch", "fd-flow-swatch"):
            self.assertIn(marker, APP, "图例场动态色块 %s 缺失" % marker)


class AppJsParticleModulationTests(unittest.TestCase):
    """V-DYN-02（流向反映场梯度）/V-DYN-07（通过率低流出慢）粒子速度调制。"""

    def test_particle_field_factor(self):
        self.assertIn("fieldFactor", APP)
        self.assertIn("path.dataset.src", APP)
        self.assertIn("path.dataset.dst", APP)
        self.assertIn("gradient_gain", APP)
        self.assertIn("srcInfo.outflow", APP)
        self.assertIn("* fieldFactor", APP, "粒子速度必须乘场调制因子")

    def test_outflow_from_pass_rate(self):
        self.assertIn("outflow_min", APP)
        self.assertIn("params.outflow_min + (1 - params.outflow_min) * pass", APP)


class StyleCssFieldTests(unittest.TestCase):
    """style.css：漂移关键帧/热点光晕/折叠压缩/模式选择器/画布场光。"""

    def test_field_drift_keyframes(self):
        self.assertIn("@keyframes field-drift", CSS)
        self.assertIn("translate: var(--fd-ax, 0px) var(--fd-ay, 0px);", CSS,
                      "独立 translate 属性（不覆盖 transform:scale/translateY）")
        self.assertIn("animation: field-drift var(--fd-dur, 6s) ease-in-out infinite;", CSS)

    def test_hot_halo_on_active_card(self):
        self.assertIn("hsl(42 96% 58% / var(--fd-hot, 0))", CSS,
                      "V-DYN-01 卡面热点暖晕")
        self.assertIn(".card.active {", CSS)

    def test_canvas_ambient_glow(self):
        self.assertIn("--field-glow", CSS, "画布背景场光（跟随最强热点卡）")
        self.assertIn("calc(var(--field-glow, 0) * 0.14)", CSS)

    def test_gravity_glow_layer(self):
        self.assertIn("var(--fd-g, 0) * 24px", CSS, "F-DYN-04 引力辉光内晕")
        self.assertIn("hsl(38 92% 56% / calc(var(--fd-g, 0) * 0.2))", CSS)

    def test_fold_emergence_rules(self):
        self.assertIn(".card.field-fold .card-viz {", CSS)
        self.assertIn(".card.field-fold .card-five {", CSS)
        self.assertIn("max-height: 30px;", CSS, "折叠压缩量化区（F-DYN-08 涌现）")
        self.assertIn("var(--fd-fold-t, 900ms)", CSS, "折叠过渡时长可配置")

    def test_mode_switch_style(self):
        self.assertIn("#field-mode {", CSS)

    def test_freeze_rules_untouched(self):
        """body.paused/no-motion 全局冻结规则免费覆盖新动画（验收 #12 前提）。"""
        self.assertIn("animation-play-state: paused !important", CSS)
        self.assertIn("animation: none !important", CSS)


if __name__ == "__main__":
    unittest.main()
