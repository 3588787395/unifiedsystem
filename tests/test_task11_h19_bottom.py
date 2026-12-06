# -*- coding: utf-8 -*-
"""任务 11（P1-11）11.3 H19：底部面板八类（doc D H19:308）DOM 断言。

H19:308「底部面板：问题/测试/定义diff/生成产物/定时器堆/快照差异/审计/协作
齐全。」——本文件断言：①二十页签容器（data-ds-tab 计数与键序——任务 11 增
测试/定义diff/生成产物/审计/协作五页签；任务 14（P14/H34）五对话框转内嵌面板
再增 publish/pubwiz/gen/testpanel/review 五页签，计数 15→20 修订史见各测试
注）；②H19 八类标签逐字且相对顺序不偏；③五新页签渲染/拉取函数与页签激活
接线、定义下拉切换、拉取令牌（旧响应不覆
盖新请求）；④审查视图对话框（H12:301 三栏＋§3.10:185 四决策操作行）DOM 与
ops.js 接线（阶段条·审查、Esc 优先级、POST /review operator 固定）；
⑤style.css .ds-review-*/.ds-diff-*/.ds-audit-row 家族；⑥run.py /api/audit
只读出口。纯静态源断言（同 t9/t10 探锚口径，零起服）。
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui")

H19_TAB_KEYS = [  # H19:308 八类页签键（相对顺序不得偏）
    "issues", "tests", "defdiff", "artifacts",
    "timers", "snapshots", "audit", "collab",
]
H19_TAB_LABELS = {  # H19:308 标签逐字
    "issues": "问题", "tests": "测试", "defdiff": "定义diff",
    "artifacts": "生成产物", "timers": "定时器堆", "snapshots": "快照差异",
    "audit": "审计", "collab": "协作",
}
ALL_TAB_KEYS = [  # 二十页签键序（任务 11 后全集；任务 14（P14/H34）增 testpanel/review/
    # gen/publish/pubwiz 五流程页签——五对话框转 nav.ds-bottom 内嵌面板，doc D:238 认可机制）
    "issues", "tests", "testpanel", "defdiff", "review", "artifacts", "gen",
    "expression", "events", "contracts", "timers", "snapshots", "audit",
    "collab", "refactor", "publish", "pubwiz", "compile", "dsl", "observe",
]


def _read(rel):
    with open(os.path.join(UI_DIR, rel), encoding="utf-8") as handle:
        return handle.read()


class H19BottomTabsTests(unittest.TestCase):
    """11.3：二十页签容器（任务 14 增五流程页签）＋H19 八类标签逐字＋相对顺序。"""

    def test_tab_buttons_count_twenty(self):
        # 修订史（任务 14/H34）：旧断言 15（assertEqual(15, ...)）→ 新 20——任务 14 五
        # 对话框转内嵌面板增 publish/pubwiz/gen/testpanel/review 五页签按钮；不弱化：
        # 计数唯一真值随页签全集更新（20>15 含全部旧面）
        page = _read("index.html")
        self.assertEqual(20, page.count("data-ds-tab="))

    def test_tab_keys_ordered_twenty(self):
        # 修订史（任务 14/H34）：旧 15 键序 → 新 20 键序（五新键插入位＝语义相邻：
        # testpanel 随 tests、review 随 defdiff、gen 随 artifacts、publish/pubwiz 随
        # refactor；H19 八类相对顺序仍不偏——test_h19_eight_labels 独立断言）
        page = _read("index.html")
        keys = re.findall(r'data-ds-tab="([a-z]+)"', page)
        self.assertEqual(ALL_TAB_KEYS, keys)

    def test_h19_eight_labels_verbatim_and_in_order(self):
        page = _read("index.html")
        # 键→标签逐字（H19:308；data-ds-tab="KEY"…>标签</button> 同按钮内）
        buttons = re.findall(
            r'<button[^>]*data-ds-tab="([a-z]+)"[^>]*>([^<]+)</button>', page)
        labels = dict(buttons)
        for key in H19_TAB_KEYS:
            self.assertIn(key, labels, "H19 页签缺失：%s" % key)
            self.assertEqual(H19_TAB_LABELS[key], labels[key].strip(),
                             "H19 标签不逐字：%s" % key)
        keys = [key for key, _ in buttons]
        positions = [keys.index(key) for key in H19_TAB_KEYS]
        self.assertEqual(sorted(positions), positions,
                         "H19 八类相对顺序不偏（H19:308）")

    def test_new_tabs_content_containers(self):
        page = _read("index.html")
        self.assertIn('id="ds-bottom-body"', page)  # 二十页签内容容器
        # 修订史（任务 14/H34）：旧断言「十五页签内容容器」→「二十页签」（五流程页签并入；
        # 注释随 index.html 计数更新，容器本体不变——不弱化）
        self.assertIn("二十页签内容容器", page)


class BottomTabWiringTests(unittest.TestCase):
    """11.3：五新页签渲染/拉取接线＋定义下拉切换＋拉取令牌。"""

    def test_new_tab_render_and_run_functions(self):
        ops = _read("ops.js")
        for tab in ("tests", "defdiff", "artifacts", "audit", "collab"):
            self.assertIn("dsBottom%sHtml" % tab.capitalize(), ops)
            self.assertIn("dsBottom%sRun" % tab.capitalize(), ops)

    def test_tab_activation_branches(self):
        ops = _read("ops.js")
        for tab in ("tests", "defdiff", "artifacts", "audit", "collab"):
            self.assertIn('tab === "%s"' % tab, ops)

    def test_fetch_seq_tokens_and_def_memory(self):
        ops = _read("ops.js")
        for token in ("testsSeq", "defdiffSeq", "artifactsSeq", "auditSeq", "collabSeq"):
            self.assertIn(token, ops)
        for mem in ("testsDef", "defdiffDef", "artifactsDef", "collabDef"):
            self.assertIn(mem, ops)

    def test_defsel_change_delegation(self):
        ops = _read("ops.js")
        self.assertIn("[data-ds-bottom-defsel]", ops)
        self.assertIn('dataset.dsBottomDefsel', ops)

    def test_new_tab_data_sources(self):
        # 数据面（真实数据不摆设）：tests→面板+testResults；defdiff→/diff；
        # artifacts→记录 targets；audit→/api/audit；collab→review/reviews
        ops = _read("ops.js")
        self.assertIn('"/api/test/panel"', ops)
        self.assertIn('"/api/audit?limit=100"', ops)
        self.assertIn("/diff", ops)
        self.assertIn('"/review"', ops)


class ReviewDialogTests(unittest.TestCase):
    """11.2（H12:301 / §3.10:179-187）：审查视图对话框 DOM＋接线。"""

    def test_review_dialog_dom_three_columns(self):
        page = _read("index.html")
        self.assertIn('id="ds-review-dialog"', page)
        self.assertIn('aria-label="审查视图"', page)
        self.assertIn('id="ds-review-defdiff"', page)  # 定义 diff（可评论）
        self.assertIn('id="ds-review-artifacts"', page)  # 生成 diff（只读）
        self.assertIn('id="ds-review-risks"', page)  # 风险标记（高亮）
        self.assertIn('id="ds-review-tests"', page)  # 测试结果同屏（H12:301）
        self.assertIn('id="ds-review-history"', page)

    def test_review_dialog_four_actions(self):
        page = _read("index.html")
        for act in ("approve", "reject", "request_changes", "assign"):
            self.assertIn('data-ds-review-act="%s"' % act, page)
        self.assertIn('id="ds-review-assignee"', page)  # 指派对象（§3.10:185）
        self.assertIn('id="ds-review-comment"', page)  # 批注（可评论）
        self.assertIn('data-ds-review-close', page)

    def test_review_phase_wiring(self):
        ops = _read("ops.js")
        self.assertIn('else if (phase === "review") dsReviewOpen();', ops)
        self.assertIn("const DS_REVIEW = {", ops)
        self.assertIn("dsReviewRun", ops)

    def test_review_operator_fixed_reviewer(self):
        ops = _read("ops.js")
        self.assertIn('operator: "reviewer"', ops)

    def test_review_esc_before_test_panel(self):
        # 审查视图 Esc 优先于测试面板分支（独立分支置于其前——审查常叠开测试）
        ops = _read("ops.js")
        review_at = ops.find('if (DS_REVIEW.open && key === "Escape")')
        test_at = ops.find('if (DS_TEST.open && key === "Escape")')
        self.assertGreater(review_at, 0)
        self.assertGreater(test_at, 0)
        self.assertLess(review_at, test_at)

    def test_review_styles_family(self):
        css = _read("style.css")
        for selector in (".ds-review-cols", ".ds-review-col", ".ds-review-risk",
                         ".ds-review-tests", ".ds-review-actions",
                         ".ds-review-history", ".ds-review-badge"):
            self.assertIn(selector, css)

    def test_bottom_tab_styles_family(self):
        css = _read("style.css")
        for selector in (".ds-bottom-defsel", ".ds-diff-row", ".ds-diff-badge",
                         ".ds-diff-old", ".ds-diff-new", ".ds-diff-risk",
                         ".ds-audit-row"):
            self.assertIn(selector, css)


class AuditRouteSourceTests(unittest.TestCase):
    """11.2/11.3：run.py /api/audit 只读出口（H19 审计类目数据面源）。"""

    def test_audit_route_and_view_source(self):
        source = _read(os.path.join("..", "run.py"))
        self.assertIn('path == "/api/audit" and method == "GET"', source)
        self.assertIn("def audit_view(self, limit=50)", source)
        self.assertIn("def definition_diff(self, def_id", source)


if __name__ == "__main__":
    unittest.main()
