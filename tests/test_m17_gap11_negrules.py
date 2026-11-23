"""任务 17 缺口 11：linter 设计规范负面规则 17.3/13.5.2/17.6/17.10/17.43。

matrix-visualization.md ⑥ 五行（S5 :191/S14 :194/S16 :195/S20 :197/S21 :198）负面
验收样例：构造违规 DSL → linter 命中对应设计条款；正向配置（cross_validate 开启、
周期定时优化器、统计事件化）不命中。规则实现 config/linter.py：目录五条
（"id": "17.3" :179 起）、检查函数 _check_17_3 :689 / _check_13_5_2 :708 /
_check_17_6 :727 / _check_17_10 :746 / _check_17_43 :769、_dsl_nodes 递归声明面
:668、lint_graph 分发 :820。规则读 DSL 声明面，引擎与 SDK 零改动；
Linter 面板渲染 ui/app.js renderLinter :2352 通用结构零改动（摘要标签
「规则 N（L1–L10 · E-PORT-01..17 · 设计规范负面）」:2375 同步）。
"""

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from config.demo_graph import build_demo_dsl
from config.graph import compile_graph
from config.linter import RULES, RULE_IDS, lint_graph

GAP11_RULES = ["17.3", "13.5.2", "17.6", "17.10", "17.43"]
GAP11_LEVELS = {"17.3": "error", "13.5.2": "warning", "17.6": "error", "17.10": "error", "17.43": "error"}


def _find_node(dsl, node_id):
    """按 id 递归定位 DSL 节点（含复合体 children）。"""
    stack = list(dsl.get("bodies") or [])
    while stack:
        node = stack.pop(0)
        if isinstance(node, dict):
            if node.get("id") == node_id:
                return node
            stack.extend(node.get("children") or [])
    raise AssertionError("节点不存在: %s" % node_id)


def _demo_with(node_id, **fields):
    """demo DSL 深拷贝后向指定节点注入负面声明字段。"""
    dsl = build_demo_dsl()
    _find_node(dsl, node_id).update(fields)
    return dsl


def _lint(dsl):
    return lint_graph(compile_graph(dsl), dsl=dsl)


def _issues_of(report, rule_id):
    return [item for item in report["issues"] if item["rule"] == rule_id]


class Gap11CatalogTests(unittest.TestCase):
    """目录五条：id 顺序、级别、文案与 DSL 声明面信号。"""

    def test_five_rules_appended_after_eport(self):
        """目录尾部六条 id 顺序锁定（v4.0 规则 4.4 追加于 17.43 之后）；RULE_IDS 共 33 条。"""
        ids = [rule["id"] for rule in RULES]
        self.assertEqual(ids[:10], ["L%d" % index for index in range(1, 11)])
        self.assertEqual(ids[10:27], ["E-PORT-%02d" % index for index in range(1, 18)])
        self.assertEqual(ids[27:], GAP11_RULES + ["4.4"])
        self.assertEqual(len(RULE_IDS), 33)

    def test_levels_and_texts(self):
        """17.3/17.6/17.10/17.43 error、13.5.2 warning；描述携带 DSL 信号说明。"""
        by_id = {rule["id"]: rule for rule in RULES}
        for rule_id in GAP11_RULES:
            self.assertEqual(by_id[rule_id]["level"], GAP11_LEVELS[rule_id])
            self.assertTrue(by_id[rule_id]["title"])
            self.assertTrue(by_id[rule_id]["description"])
        self.assertIn("merge_rules", by_id["17.3"]["description"])
        self.assertIn("cross_validate", by_id["13.5.2"]["description"])
        self.assertIn("self_timer", by_id["17.6"]["description"])
        self.assertIn("shared_stats", by_id["17.10"]["description"])
        self.assertIn("form=D", by_id["17.43"]["description"])


class Gap11NegativeSampleTests(unittest.TestCase):
    """五个负面验收样例：违规 DSL 命中设计条款；正向配置不命中。"""

    def test_s5_17_3_merge_rules_blocked(self):
        """S5：自造合并规则（merge_rules）被 17.3 拦下。"""
        report = _lint(_demo_with("demo.mapper", merge_rules=[{"op": "custom_merge"}]))
        issues = _issues_of(report, "17.3")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["level"], "error")
        self.assertEqual(issues[0]["body"], "demo.mapper")
        self.assertIn("自造状态合并规则", issues[0]["message"])
        self.assertIn("固定原语", issues[0]["fix"])
        self.assertIn("demo.mapper", dict((r["id"], r) for r in report["rules"])["17.3"]["hits"])

    def test_s14_13_5_2_unverified_warns(self):
        """S14：未交叉验证的增量算法（form=B）显示「未验证」警告。"""
        report = _lint(_demo_with("demo.mapper", form="B"))
        issues = _issues_of(report, "13.5.2")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["level"], "warning")
        self.assertIn("未验证", issues[0]["message"])
        self.assertIn("cross_validate", issues[0]["fix"])

    def test_s14_cross_validate_silences(self):
        """S14 正向：cross_validate=True 后不再警告。"""
        report = _lint(_demo_with("demo.mapper", form="B", cross_validate=True))
        self.assertEqual(_issues_of(report, "13.5.2"), [])

    def test_s14_incremental_alias(self):
        """S14 别名：incremental=True 同样命中。"""
        report = _lint(_demo_with("demo.mapper", incremental=True))
        self.assertEqual(len(_issues_of(report, "13.5.2")), 1)

    def test_s16_17_43_optimizer_on_event_path(self):
        """S16：优化器（form=D）订阅每事件流被 17.43 拦截。"""
        report = _lint(_demo_with("demo.mapper", form="D"))
        issues = _issues_of(report, "17.43")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["level"], "error")
        self.assertEqual(issues[0]["stream"], "demo.in")
        self.assertIn("17.43", issues[0]["message"])
        self.assertIn("周期注册", issues[0]["fix"])

    def test_s16_17_43_optimizer_alias(self):
        """S16 别名：optimizer=True 同样命中。"""
        report = _lint(_demo_with("demo.mapper", optimizer=True))
        self.assertEqual(len(_issues_of(report, "17.43")), 1)

    def test_s16_17_43_periodic_optimizer_clean(self):
        """S16 正向：优化器只订阅 timer.ticks（周期调用）不命中。"""
        report = _lint(_demo_with("clock.heartbeat", form="D"))
        self.assertEqual(_issues_of(report, "17.43"), [])

    def test_s20_17_6_self_timer_blocked(self):
        """S20：自建定时器（self_timer）被 17.6 拦截。"""
        report = _lint(_demo_with("demo.mapper", self_timer=True))
        issues = _issues_of(report, "17.6")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["level"], "error")
        self.assertIn("唯一定时器", issues[0]["fix"])

    def test_s21_17_10_shared_stats_blocked(self):
        """S21：跨体共享统计（shared_stats）被 17.10 拦截。"""
        report = _lint(_demo_with("demo.mapper", shared_stats=["score.q", "risk.v"]))
        issues = _issues_of(report, "17.10")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["level"], "error")
        self.assertIn("score.q,risk.v", issues[0]["message"])
        self.assertIn("事件化", issues[0]["fix"])

    def test_nested_child_node_checked(self):
        """递归声明面：复合体子体（hotspot.score）同样受 13.5.2 约束。"""
        report = _lint(_demo_with("hotspot.score", form="B"))
        issues = _issues_of(report, "13.5.2")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["body"], "hotspot.score")

    def test_summary_counts_increment(self):
        """双违规（17.3＋17.6）使 errors 增至 2（demo 基线 0）。"""
        report = _lint(_demo_with("demo.mapper", merge_rules=[{"op": "x"}], self_timer=True))
        self.assertEqual(report["summary"]["errors"], 2)
        self.assertEqual(report["summary"]["warnings"], _lint(build_demo_dsl())["summary"]["warnings"])

    def test_issue_shape(self):
        """命中条目六字段：rule/level/body/stream/message/fix。"""
        report = _lint(_demo_with("demo.mapper", self_timer=True))
        item = _issues_of(report, "17.6")[0]
        self.assertEqual(
            set(item), {"rule", "level", "body", "stream", "message", "fix"}
        )


class Gap11CleanGraphTests(unittest.TestCase):
    """既有图零新增命中：demo 图五规则全空、errors 0；dsl=None 静默跳过。"""

    def test_demo_graph_zero_new_hits(self):
        """demo 图：五规则＋4.4 hits 全空、errors 0、rules 33。"""
        report = _lint(build_demo_dsl())
        by_id = {rule["id"]: rule for rule in report["rules"]}
        for rule_id in GAP11_RULES:
            self.assertEqual(by_id[rule_id]["hits"], [], rule_id)
        self.assertEqual(by_id["4.4"]["hits"], [])  # demo 图无模块声明：4.4 零命中
        self.assertEqual(_issues_of(report, "17.3") + _issues_of(report, "13.5.2")
                         + _issues_of(report, "17.6") + _issues_of(report, "17.10")
                         + _issues_of(report, "17.43"), [])
        self.assertEqual(report["summary"]["errors"], 0)
        self.assertEqual(report["summary"]["rules"], 33)

    def test_dsl_none_silent(self):
        """dsl=None（无声明面）时五检查静默跳过不崩溃。"""
        report = lint_graph(compile_graph(build_demo_dsl()), dsl=None)
        by_id = {rule["id"]: rule for rule in report["rules"]}
        for rule_id in GAP11_RULES:
            self.assertEqual(by_id[rule_id]["hits"], [])


class Gap11StructuralTests(unittest.TestCase):
    """源结构锚：检查函数唯一、lint_graph 分发齐、UI 摘要标签更新。"""

    def test_linter_source_pins(self):
        """五检查函数各一次、lint_graph 分发五行齐、目录五条各一次。"""
        src = (ROOT / "config" / "linter.py").read_text(encoding="utf-8")
        for token in (
            "def _check_17_3(", "def _check_13_5_2(", "def _check_17_6(",
            "def _check_17_10(", "def _check_17_43(", "def _dsl_nodes(",
        ):
            self.assertEqual(src.count(token), 1, token)
        for rule_id in GAP11_RULES:
            self.assertEqual(src.count('("%s", _check_%s)' % (rule_id, rule_id.replace(".", "_"))), 1, rule_id)
        self.assertIn("设计规范负面规则（缺口 11）", src)

    def test_app_js_summary_label(self):
        """UI 摘要标签由「L1–L N」改为「规则 N（…设计规范负面）」。"""
        src = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
        self.assertIn("规则 ' + counts.rules", src)
        self.assertIn("设计规范负面", src)
        self.assertNotIn("L1–L' + counts.rules", src)


if __name__ == "__main__":
    unittest.main()
