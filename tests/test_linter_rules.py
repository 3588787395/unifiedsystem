# -*- coding: utf-8 -*-
"""v3-6 P0-3 任务 2.11：lint 4.4 十规则——正反 20 例全绿（doc B §3.3）。

十规则（每条规则一个正向例 + 一个反向例）：
  #1  produce 关 → observe/view 可关（合法化负面规则：仅关产出时干净）
  #2  subscribe 关 → control 可关（合法化：仅关订阅时干净）
  #3  subscribe+timers 关 → children 可关（合法化：关订阅定时子体时干净）
  #4  children 开 → 须声明非空 children 子体列表
  #5  view 开 → produce 开
  #6  ui 开 → view 开
  #7  snapshot 开 → 须声明 state.schema
  #8  migration 开 → 须声明 state{version,migration}
  #9  observe 开 → produce 开
  #10 control 开 → subscribe 开

显式键依赖语义（MF-R3-8）：#5/#6/#9/#10 仅当 key 与依赖键均在 modules 显式
声明、key 开而依赖键关时报违约——未声明键默认开（缺省合法化），旧实现的
「key 缺省开 × 依赖缺省关」假阳性由 #1/#2/#3 的正面例钉死为零。
"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.graph import ConfigError, compile_graph
from config.linter import lint_graph


def _stream(name, schema):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 8,
    }


def _dsl():
    """最小可编译双体图：src 订阅 demo.in 产出 demo.out，sink 订阅 demo.out。"""
    return {
        "version": "v1",
        "name": "lint_rules_4_4",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
            {"id": "sink", "type": "demo_sink",
             "subscribe": ["demo.out"], "produce": []},
        ],
    }


def _rule_44(dsl):
    """编译 + lint，返回 4.4 规则的 issue 列表（其余规则不在此断言范围）。"""
    compiled = compile_graph(dsl)
    report = lint_graph(compiled, dsl)
    return [issue for issue in report["issues"] if str(issue.get("rule")) == "4.4"]


def _lint_extra(modules=None, state=None, children=None, node_type="demo_sink"):
    """基图追加一个受测节点（默认叶子 sink，可指定复合体），返回 4.4 issues。"""
    dsl = _dsl()
    node = {
        "id": "extra",
        "type": node_type,
        "subscribe": ["demo.out"],
        "produce": [],
    }
    if modules is not None:
        node["modules"] = dict(modules)
    if state is not None:
        node["state"] = copy.deepcopy(state)
    if children is not None:
        node["children"] = copy.deepcopy(children)
    dsl["bodies"].append(node)
    return _rule_44(dsl)


_COMPOSITE_CHILDREN = [
    {"id": "extra.child", "type": "demo_sink",
     "subscribe": ["demo.out"], "produce": []},
]


class Rule1ProduceOffTests(unittest.TestCase):
    """#1 produce 关 → observe/view 可关：仅关产出（及其下游界面）时干净。"""

    def test_produce_off_alone_is_legal(self):
        issues = _lint_extra(modules={"produce": False})
        self.assertEqual([], issues, "仅 produce=off 不得触发 4.4 假阳性")

    def test_produce_observe_view_off_is_legal(self):
        issues = _lint_extra(
            modules={"produce": False, "observe": False, "view": False}
        )
        self.assertEqual([], issues, "produce 关时 observe/view 可关，不得违约")


class Rule2SubscribeOffTests(unittest.TestCase):
    """#2 subscribe 关 → control 可关：仅关订阅（及其控制面）时干净。"""

    def test_subscribe_off_alone_is_legal(self):
        issues = _lint_extra(modules={"subscribe": False})
        self.assertEqual([], issues, "仅 subscribe=off 不得触发 4.4 假阳性")

    def test_subscribe_control_off_is_legal(self):
        issues = _lint_extra(modules={"subscribe": False, "control": False})
        self.assertEqual([], issues, "subscribe 关时 control 可关，不得违约")


class Rule3TimersChildrenOffTests(unittest.TestCase):
    """#3 subscribe+timers 关 → children 可关：关订阅/定时/子体时干净。"""

    def test_subscribe_timers_off_is_legal(self):
        issues = _lint_extra(modules={"subscribe": False, "timers": False})
        self.assertEqual([], issues, "subscribe+timers 关不得触发 4.4 假阳性")

    def test_subscribe_timers_children_off_composite_is_legal(self):
        issues = _lint_extra(
            modules={"subscribe": False, "timers": False, "children": False},
            children=_COMPOSITE_CHILDREN,
            node_type="composite",
        )
        self.assertEqual(
            [], issues, "复合体声明 children=off 合法（编译产无子体叶子体）"
        )


class Rule4ChildrenOnTests(unittest.TestCase):
    """#4 children 开 → 须声明非空 children 子体列表。"""

    def test_children_on_with_children_declared_is_legal(self):
        issues = _lint_extra(
            modules={"children": True},
            children=_COMPOSITE_CHILDREN,
            node_type="composite",
        )
        self.assertEqual([], issues)

    def test_children_on_without_children_declared_errors(self):
        # children=on 却无 children 声明：体级模块契约违约由 4.4 报告
        #（composite 缺 children 在编译期 T3 已拦截，属更早一道闸）。
        issues = _lint_extra(modules={"children": True})
        self.assertEqual(1, len(issues))
        self.assertIn("extra", issues[0]["message"])
        self.assertIn("children=on 却未声明 children", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule5ViewNeedsProduceTests(unittest.TestCase):
    """#5 view 开 → produce 开（显式键：view/produce 均声明才检查）。"""

    def test_view_on_produce_on_is_legal(self):
        issues = _lint_extra(modules={"view": True, "produce": True})
        self.assertEqual([], issues)

    def test_view_on_produce_off_errors(self):
        issues = _lint_extra(modules={"view": True, "produce": False})
        self.assertEqual(1, len(issues))
        self.assertIn("view 开启要求 produce 同开", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule6UiNeedsViewTests(unittest.TestCase):
    """#6 ui 开 → view 开（显式键：ui/view 均声明才检查）。"""

    def test_ui_on_view_on_is_legal(self):
        issues = _lint_extra(modules={"ui": True, "view": True})
        self.assertEqual([], issues)

    def test_ui_on_view_off_errors(self):
        issues = _lint_extra(modules={"ui": True, "view": False})
        self.assertEqual(1, len(issues))
        self.assertIn("ui 开启要求 view 同开", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule7SnapshotNeedsSchemaTests(unittest.TestCase):
    """#7 snapshot 开 → 须声明 state.schema（声明=键存在）。"""

    def test_snapshot_on_with_state_schema_is_legal(self):
        issues = _lint_extra(
            modules={"snapshot": True},
            state={"schema": {"count": "int"}},
        )
        self.assertEqual([], issues)

    def test_snapshot_on_without_state_schema_errors(self):
        issues = _lint_extra(modules={"snapshot": True})
        self.assertEqual(1, len(issues))
        self.assertIn("snapshot=on 却未声明 state.schema", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule8MigrationNeedsStateTests(unittest.TestCase):
    """#8 migration 开 → 须声明 state{version,migration}（声明=键存在）。"""

    def test_migration_on_with_state_is_legal(self):
        issues = _lint_extra(
            modules={"migration": True},
            state={"version": "1.0.0", "migration": [{"from": "0.9.0", "to": "1.0.0"}]},
        )
        self.assertEqual([], issues)

    def test_migration_on_without_state_errors(self):
        issues = _lint_extra(modules={"migration": True})
        self.assertEqual(1, len(issues))
        self.assertIn("migration=on 却未声明 state{version,migration}", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule9ObserveNeedsProduceTests(unittest.TestCase):
    """#9 observe 开 → produce 开（显式键：observe/produce 均声明才检查）。"""

    def test_observe_on_produce_on_is_legal(self):
        issues = _lint_extra(modules={"observe": True, "produce": True})
        self.assertEqual([], issues)

    def test_observe_on_produce_off_errors(self):
        issues = _lint_extra(modules={"observe": True, "produce": False})
        self.assertEqual(1, len(issues))
        self.assertIn("observe 开启要求 produce 同开", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class Rule10ControlNeedsSubscribeTests(unittest.TestCase):
    """#10 control 开 → subscribe 开（显式键：control/subscribe 均声明才检查）。"""

    def test_control_on_subscribe_on_is_legal(self):
        issues = _lint_extra(modules={"control": True, "subscribe": True})
        self.assertEqual([], issues)

    def test_control_on_subscribe_off_errors(self):
        issues = _lint_extra(modules={"control": True, "subscribe": False})
        self.assertEqual(1, len(issues))
        self.assertIn("control 开启要求 subscribe 同开", issues[0]["message"])
        self.assertEqual("extra", issues[0]["body"])


class RuleMatrixRegressionTests(unittest.TestCase):
    """十规则矩阵回归：全 20 例一次跑通（防单例漂移）。"""

    def test_full_matrix_pos_neg(self):
        cases = [
            # (正向例参数, 反向例参数)
            ({"modules": {"produce": False}},
             {"modules": {"produce": False, "observe": False, "view": False}}),
            ({"modules": {"subscribe": False}},
             {"modules": {"subscribe": False, "control": False}}),
            ({"modules": {"subscribe": False, "timers": False}},
             {"modules": {"subscribe": False, "timers": False, "children": False},
              "children": _COMPOSITE_CHILDREN, "node_type": "composite"}),
        ]
        for kwargs_pos, kwargs_neg in cases:
            self.assertEqual([], _lint_extra(**kwargs_pos))
            self.assertEqual([], _lint_extra(**kwargs_neg))
        error_cases = [
            {"modules": {"children": True}},
            {"modules": {"view": True, "produce": False}},
            {"modules": {"ui": True, "view": False}},
            {"modules": {"snapshot": True}},
            {"modules": {"migration": True}},
            {"modules": {"observe": True, "produce": False}},
            {"modules": {"control": True, "subscribe": False}},
        ]
        for kwargs in error_cases:
            issues = _lint_extra(**kwargs)
            self.assertTrue(issues, "反向例必须报 4.4: %r" % (kwargs,))
            self.assertEqual("error", issues[0]["level"])


if __name__ == "__main__":
    unittest.main()
