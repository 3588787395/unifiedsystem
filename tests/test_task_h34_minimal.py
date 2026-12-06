# -*- coding: utf-8 -*-
"""任务 14（P14/H34/D-53:177）极简性收敛机器验收：五对话框→nav.ds-bottom 内嵌面板。

D-53（independent-audit.md:177）⚠️「有发布/生成/YAML 三个模态弹窗，且检查器 6 页
＋底部 10 页信息分层较深」；任务卡（close-audit-warnings-v3-7 spec.md:43 裁定终局）
「全部改动在 ui/index.html / ui/ops.js；ui/app.js 零改动（git diff 断言）；保留
#ds-yaml（doc D:250–253 明文允许 YAML 为可选高级视图）与迁移向导（步骤流）」。

本文件断言（五判据）：
㊀ 计数域收敛 7→2：.ds-dialog 容器恰 2（id 枚举＝#ds-yaml-dialog/#ds-mig-dialog），
    五流程容器（发布/发布向导/设计生成/测试面板/审查）改 class="ds-pane"（id 全保留
    ——绑定/选择器零破）且物理迁入 nav.ds-bottom（内嵌零弹窗）；#ds-palette 为
    .ds-palette 类不在 .ds-dialog 计数域（doc D:229 命令面板三层可达——不动）；
㊁ 机制：DS_PANES 映射＋dsBottomApplyTab/ShowTab/HideTab（DS_BOTTOM.tab 权威派生
    ——hidden 切换不销毁＝状态保留，形制同 #ds-dsl-pane 先例 style.css:6677-6692）；
    五 open 走 ShowTab（直开）、五 close 走 HideTab（条件收起）、dsBottomSetTab 增
    五激活分支（首次开走完整入口，再切回保留态）；页签行 flex-wrap（doc D:238
    「一屏可见（标签切换）」——二十页签窄窗换行全可见，修复二十按钮不换行时
    min-content 撑宽 grid 底区把检查器挤出 1280 视口的回归）；
㊂ 边界：ui/style.css 与 ui/app.js 相对 HEAD 零 diff（git diff --quiet 断言——
    任务卡 §3-4 裁定冻结 ui/app.js；style.css 零改动＝形制进 index.html 内联
    <style>（新面板样式域，仿 pub-wizard 内联先例））；
㊃ doc D §4.1-4.7 非回退：四引文逐字（D:229 三层可达 / D:232 一键 / D:238 一屏
    可见标签切换 / D:250-253 YAML 可选高级视图）仍在 docs 源文，且 UI 对应物在位
    （一键入口 data-ds-act publish/generate；YAML 对话框保留 .ds-dialog；迁移向导
    保留步骤流）；
㊄ 零跳转核对表：五流程容器锚点全部落在 nav.ds-bottom 开闭标签区间内（含
    #ds-bottom-body 之前），页签按钮 data-ds-tab 二十键含五新键；运行时链路由
    既有 Playwright 套件实证（test_task15_surface #ds-gen-dialog/:not(.hidden) 链、
    test_task10_test_panel 面板流、test_task9_schema_editor 迁移向导流、
    test_task11_h19_bottom 审查流——id 保留设计使选择器零改全绿）。

口径：纯静态源断言＋git 只读探针（零起服；同 t9/t10/t11 探锚口径）。运行时
Playwright 链路由上述四套件覆盖，本文件不重复起服。
"""

from __future__ import annotations

import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui")
DOC = os.path.join(ROOT, "docs", "deepseek_txt_20261123_2962bd.txt")

# 五流程页签→容器 id（ops.js DS_PANES 同源映射；键序＝data-ds-tab 语义相邻位）
PANE_IDS = {
    "testpanel": "ds-test-dialog",
    "review": "ds-review-dialog",
    "gen": "ds-gen-dialog",
    "publish": "ds-pub-dialog",
    "pubwiz": "ds-pub-wizard",
}
# .ds-dialog 计数域收敛后全集（任务 14 后恰 2；doc D:250-253 / spec.md:43 裁定保留）
DIALOG_DOMAIN = {"ds-yaml-dialog", "ds-mig-dialog"}


def _read(rel):
    with open(os.path.join(UI_DIR, rel), encoding="utf-8") as handle:
        return handle.read()


class ModalCountDomainTests(unittest.TestCase):
    """㊀ .ds-dialog 计数域 7→2（机器可核：正则枚举＋负向断言）。"""

    def test_dialog_domain_exactly_two_enumerated(self):
        page = _read("index.html")
        # 计数域定义（机器可核）：div 容器开标签，class 串以词 ds-dialog 起头
        # （词边界空格或闭引号；ds-dialog-head/-row/-msg/-wide 为内容/修饰类不入域）
        found = re.findall(r'<div id="([^"]+)" class="ds-dialog(?:[ "])', page)
        self.assertEqual(2, len(found), "计数域应恰 2：%r" % found)
        self.assertEqual(sorted(DIALOG_DOMAIN), sorted(set(found)),
                         "域成员应恰为 YAML＋迁移向导（spec.md:43 裁定保留）")

    def test_converted_containers_are_panes_not_dialogs(self):
        # 三重逐容器断言：class="ds-pane 开头＋同一开标签内 role="region"（tag 级——
        # 非页级全局检查）＋不得再挂 .ds-dialog
        page = _read("index.html")
        for cid in PANE_IDS.values():
            self.assertRegex(
                page, r'id="%s" class="ds-pane[^"]*" role="region"' % cid,
                "五流程容器应逐容器 .ds-pane＋role=region：%s" % cid)
            self.assertNotIn('id="%s" class="ds-dialog' % cid, page,
                             "已迁移容器不得再挂 .ds-dialog：%s" % cid)

    def test_yaml_and_migration_dialogs_retained(self):
        # doc D:250-253「YAML 是可选高级视图，不是必经路径」；spec.md:43 保留迁移
        # 向导（步骤流）——两容器保留浮动 .ds-dialog 形制
        page = _read("index.html")
        self.assertIn('id="ds-yaml-dialog" class="ds-dialog', page)
        self.assertIn('id="ds-mig-dialog" class="ds-dialog', page)

    def test_palette_outside_dialog_domain_untouched(self):
        # doc D:229 常用操作三层可达之一＝命令面板；.ds-palette 类不在 .ds-dialog
        # 计数域（历史从未计入；本任务不动）
        page = _read("index.html")
        self.assertIn('id="ds-palette" class="ds-palette', page)
        self.assertNotIn('id="ds-palette" class="ds-dialog', page)

    def test_no_dialog_class_left_in_designer_float_zone(self):
        # 负向：浮动区不得残留 class="ds-dialog" 起头的 div 容器（词边界同㊀；
        # 非 yaml/mig 即违）
        page = _read("index.html")
        for match in re.finditer(r'<div id="([^"]+)" class="ds-dialog(?:[ "])', page):
            self.assertIn(match.group(1), DIALOG_DOMAIN,
                          "浮动区残留未迁移 .ds-dialog：%s" % match.group(1))


class PaneMechanismTests(unittest.TestCase):
    """㊁ 页签机制：DS_BOTTOM.tab 权威派生（hidden 切换不销毁＝状态保留）。"""

    def test_ds_panes_mapping_complete(self):
        ops = _read("ops.js")
        self.assertIn("const DS_PANES = {", ops)
        for tab, cid in PANE_IDS.items():
            self.assertIn('%s: "%s",' % (tab, cid), ops,
                          "DS_PANES 映射缺：%s→%s" % (tab, cid))

    def test_apply_show_hide_tab_functions(self):
        ops = _read("ops.js")
        self.assertIn("function dsBottomApplyTab() {", ops)
        self.assertIn("function dsBottomShowTab(name) {", ops)
        self.assertIn("function dsBottomHideTab(name) {", ops)

    def test_five_open_functions_use_show_tab(self):
        # open 走直开（非 toggle——相位/顶栏/记录横幅/命令面板入口统一）
        ops = _read("ops.js")
        for tab in PANE_IDS:
            self.assertIn('dsBottomShowTab("%s");' % tab, ops,
                          "open 未走 ShowTab：%s" % tab)

    def test_five_close_functions_use_hide_tab(self):
        # close 走条件收起（当前页签同名才收；面板 DOM 保留不销毁）
        ops = _read("ops.js")
        for tab in PANE_IDS:
            self.assertIn('dsBottomHideTab("%s");' % tab, ops,
                          "close 未走 HideTab：%s" % tab)

    def test_set_tab_five_activation_branches(self):
        # 首次开页签走完整入口（取数/状态机）；已开再切回＝显示保留态
        ops = _read("ops.js")
        for guard in ('if (!DS_PUB.open) dsPubOpen();',
                      'if (!DS_PUBWIZ.open) dsPubWizOpen();',
                      'if (!DS_GEN.open) dsGenOpen();',
                      'if (!DS_TEST.open) dsTestOpen();',
                      'if (!DS_REVIEW.open) dsReviewOpen();'):
            self.assertIn(guard, ops, guard)

    def test_esc_chain_order_unchanged(self):
        # 模块 keydown Esc 链序原样（审查→测试→发布向导→四对话框并集→命令面板）
        ops = _read("ops.js")
        self.assertLess(ops.index('if (DS_REVIEW.open && key === "Escape")'),
                        ops.index('if (DS_TEST.open && key === "Escape")'))
        self.assertLess(ops.index('if (DS_TEST.open && key === "Escape")'),
                        ops.index('if (DS_PUBWIZ.open && key === "Escape")'))
        self.assertLess(
            ops.index('if (DS_PUBWIZ.open && key === "Escape")'),
            ops.index('(DS_YAML.open || DS_PUB.open || DS_GEN.open || DS_MIG.open)'))
        self.assertLess(
            ops.index('(DS_YAML.open || DS_PUB.open || DS_GEN.open || DS_MIG.open)'),
            ops.index('if (DS_PALETTE.open && key === "Escape")'))

    def test_pane_style_block_and_dsl_pane_precedent(self):
        # 内嵌面板形制：.ds-pane flex/240px/hidden 切换；#ds-dsl-pane 先例原样
        page = _read("index.html")
        self.assertIn(".ds-pane {", page)
        self.assertIn(".ds-pane.hidden { display: none; }", page)
        self.assertIn('<div id="ds-dsl-pane" class="hidden">', page)

    def test_tabs_flex_wrap_for_twenty_tabs(self):
        # 二十页签窄窗换行全可见（doc D:238 一屏可见）；不换行时二十按钮 min-content
        # 撑宽 grid 底区把检查器挤出 1280 视口（任务 9 无头 click 超时实证 1412>1280）
        page = _read("index.html")
        self.assertIn(".ds-tabs { flex-wrap: wrap; }", page)


class BoundaryZeroDiffTests(unittest.TestCase):
    """㊂ 任务卡 §3-4 裁定边界：style.css/app.js 相对 HEAD 零 diff（git 断言）。"""

    def _git(self, *args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")

    def test_style_css_zero_diff_vs_head(self):
        proc = self._git("diff", "--quiet", "HEAD", "--", "ui/style.css")
        self.assertEqual(0, proc.returncode,
                         "ui/style.css 须零 diff（任务 14 形制走 index.html 内联；"
                         "若有 diff：\n%s" % proc.stdout)

    def test_app_js_zero_diff_vs_head(self):
        proc = self._git("diff", "--quiet", "HEAD", "--", "ui/app.js")
        self.assertEqual(0, proc.returncode,
                         "ui/app.js 须零 diff（spec.md:43 冻结裁定）：\n%s" % proc.stdout)


class MinimalDocNonRegressionTests(unittest.TestCase):
    """㊃ doc D §4.1-4.7 引文逐字＋UI 对应物在位（极简性非回退）。"""

    def _doc(self):
        with open(DOC, encoding="utf-8") as handle:
            return handle.read()

    def test_doc_verbatim_quotes(self):
        doc = self._doc()
        for quote in (
            "常用操作在右键菜单/命令面板/快捷键三层可达。",  # D:229 三层可达
            "一键：校验/测试/生成/发布都有“一键”入口。",  # D:232 一键
            "一屏可见（标签切换）。",  # D:238 标签切换
            "YAML 是可选高级视图，不是必经路径。",  # D:251
            "新手可完全不用 YAML；专家可用 YAML 提速。",  # D:253
        ):
            self.assertIn(quote, doc, "doc D 引文变动（只读域？）：%s" % quote)

    def test_ui_one_click_entries_alive(self):
        # D:232 一键对应物：顶栏发布/生成入口未动（data-ds-act 绑定原样）
        page = _read("index.html")
        self.assertIn('data-ds-act="publish"', page)
        self.assertIn('data-ds-act="generate"', page)

    def test_ui_yaml_and_mig_step_flow_alive(self):
        # D:250-253 YAML 可选高级视图：#ds-yaml-dialog 保留浮动对话框；迁移向导
        # 步骤流（回放/应用）在位
        page = _read("index.html")
        self.assertIn('aria-label="YAML 双向转换"', page)
        self.assertIn('data-ds-mig-act="replay"', page)
        self.assertIn('data-ds-mig-act="apply"', page)


class ZeroJumpChecklistTests(unittest.TestCase):
    """㊄ 零跳转核对表：五容器锚在 nav.ds-bottom 区间＋页签二十键含五新键。"""

    def test_five_containers_inside_bottom_nav_region(self):
        # 双条件并列逐容器：nav.ds-bottom 开闭区间内 且 #ds-bottom-body 之前
        page = _read("index.html")
        nav_start = page.index('<nav class="ds-bottom"')
        nav_end = page.index("</nav>", nav_start)
        body_pos = page.index('id="ds-bottom-body"')
        self.assertTrue(nav_start < body_pos < nav_end)
        for cid in PANE_IDS.values():
            pos = page.index('id="%s"' % cid)
            self.assertTrue(nav_start < pos < nav_end,
                            "容器须在 nav.ds-bottom 内（零跳转内嵌）：%s" % cid)
            self.assertLess(pos, body_pos,
                            "容器须在 #ds-bottom-body 前（页签内容区之上、"
                            "同 #ds-dsl-pane 先例位序）：%s" % cid)
        self.assertLess(page.index('id="ds-dsl-pane"'), body_pos,
                        "#ds-dsl-pane 先例位序不破")

    def test_twenty_tab_keys_with_five_new(self):
        page = _read("index.html")
        self.assertEqual(20, page.count("data-ds-tab="))
        for tab in PANE_IDS:
            self.assertIn('data-ds-tab="%s"' % tab, page, tab)

    def test_tab_binding_delegate_covers_new_buttons(self):
        # ops.js 页签按钮自动绑定（querySelectorAll 全量委托）——新按钮零 JS 改接线
        ops = _read("ops.js")
        self.assertIn('querySelectorAll("#designer [data-ds-tab]")', ops)

    def test_runtime_chain_reference_untouched_selectors(self):
        # id 保留设计：五容器 id 原样（Playwright 选择器/绑定零改——运行时绿由
        # test_task15_surface / test_task10_test_panel / test_task9_schema_editor /
        # test_task11_h19_bottom 实证）
        page = _read("index.html")
        for cid in PANE_IDS.values():
            self.assertEqual(1, page.count('id="%s"' % cid),
                             "容器 id 唯一：%s" % cid)


if __name__ == "__main__":
    unittest.main()
