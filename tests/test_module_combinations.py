# -*- coding: utf-8 -*-
"""v3-6 P0-3 任务 2.10：doc B §4 十四种模块组合参数化用例。

组合矩阵（doc B §4:178–193；列出 = 开，未列 = 关；M1/M2 全开）：
  1 纯计算 M1 M2                     8 动态图 M1 M2 M8 M9
  2 纯源 M2 M3                       9 设计器 M1 M2 M3 M4 M5 M6 M7 M8 M9 M11
  3 纯池 M1 M2 M3 M5 M6             10 校验器 M1 M2 M7 M8
  4 复合 M1 M2 M3 M4 M5 M6          11 编译器 M1 M2 M7
  5 物化 M1 M2 M5                    12 无UI叶子 M1 M2
  6 看板 M1 M2 M8 M9                13 无UI池 M1 M2 M3 M5 M6
  7 日志 M1 M2 M8 M9 M10            14 无UI全栈 M1 M2 M3 M4 M5 M6
形状：leaf=1/2/3/5/11/12/13，view=6/7/8/10，composite=4/9/14。
等价对（同开集，逐一仍独立验证）：1≡12、3≡13、4≡14、6≡8。
每组合：编译+lint（无 4.4）+ 挂载+pump + 11 键镜像精确 + 双产物生成 +
各开/关键的运行期可观测效应（零成本 = 编译期不生成）。
"""

from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import run
from config.generate import generate_artifact
from config.graph import compile_graph
from config.linter import lint_graph
from engine.time_source import BacktestClock
from sdk.composite import CompositeBody

MODULE_ORDER = (
    "subscribe", "produce", "timers", "children", "snapshot", "migration",
    "observe", "view", "ui", "persist", "control",
)

COMBOS = {
    1: ("纯计算", ("subscribe", "produce"), "leaf"),
    2: ("纯源", ("produce", "timers"), "leaf"),
    3: ("纯池", ("subscribe", "produce", "timers", "snapshot", "migration"), "leaf"),
    4: ("复合", ("subscribe", "produce", "timers", "children", "snapshot", "migration"), "composite"),
    5: ("物化", ("subscribe", "produce", "snapshot"), "leaf"),
    6: ("看板", ("subscribe", "produce", "view", "ui"), "view"),
    7: ("日志", ("subscribe", "produce", "view", "ui", "persist"), "view"),
    8: ("动态图", ("subscribe", "produce", "view", "ui"), "view"),
    9: ("设计器", ("subscribe", "produce", "timers", "children", "snapshot",
                  "migration", "observe", "view", "ui", "control"), "composite"),
    10: ("校验器", ("subscribe", "produce", "observe", "view"), "view"),
    11: ("编译器", ("subscribe", "produce", "observe"), "leaf"),
    12: ("无UI叶子", ("subscribe", "produce"), "leaf"),
    13: ("无UI池", ("subscribe", "produce", "timers", "snapshot", "migration"), "leaf"),
    14: ("无UI全栈", ("subscribe", "produce", "timers", "children", "snapshot", "migration"), "composite"),
}

EQUIVALENT_PAIRS = ((1, 12), (3, 13), (4, 14), (6, 8))


def _stream(name, schema, buffer="Bounded", semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
        "order": "FIFO",
        "buffer": buffer,
        "semantics": semantics,
        "capacity": capacity,
    }


def _modules(on):
    return {key: (key in on) for key in MODULE_ORDER}


def _state_decl(on):
    state = {}
    if "snapshot" in on:
        state["schema"] = {"processed": "int"}
    if "migration" in on:
        state["version"] = "1.0.0"
        state["migration"] = [{"from": "0.9.0", "to": "1.0.0"}]
    return state


def _system_streams(dsl):
    dsl["streams"].extend([
        _stream("timer.ticks", ["timer.tick", "demo.scan"], capacity=64),
        _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"],
                semantics="Command", capacity=32),
    ])


def _leaf_dsl(on):
    dsl = {
        "version": "v1",
        "name": "combo_leaf",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [],
    }
    _system_streams(dsl)
    node = {
        "id": "src",
        "type": "demo_mapper",
        "subscribe": ["demo.in"],
        "produce": ["demo.out"],
        "modules": _modules(on),
    }
    state = _state_decl(on)
    if state:
        node["state"] = state
    if "timers" in on:
        # 定时声明 interval=9999：注册可观、测试期内不触发。
        node["timers"] = [{"kind": "demo.scan", "interval": 9999.0}]
    if "observe" in on:
        dsl["streams"].append(
            _stream("sys.metrics", ["Mtr"], buffer="Latest",
                    semantics="Command", capacity=64))
    dsl["bodies"].append(node)
    return dsl


def _view_dsl(on):
    dsl = {
        "version": "v1",
        "name": "combo_view",
        "streams": [
            _stream("ui.command", ["view.layout", "view.deck", "view.reset"]),
            _stream("demo.out", ["view.changed"]),
        ],
        "bodies": [
            {
                "id": "view",
                "type": "view",
                "params": {"command_stream": "ui.command",
                           "change_stream": "demo.out"},
                "modules": _modules(on),
            },
        ],
    }
    _system_streams(dsl)
    if "observe" in on:
        dsl["streams"].append(
            _stream("sys.metrics", ["Mtr"], buffer="Latest",
                    semantics="Command", capacity=64))
    return dsl


def _composite_dsl(on):
    dsl = {
        "version": "v1",
        "name": "combo_composite",
        "streams": [
            _stream("demo.in", ["demo.in"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": [],
    }
    _system_streams(dsl)
    if "observe" in on:
        dsl["streams"].append(
            _stream("sys.metrics", ["Mtr"], buffer="Latest",
                    semantics="Command", capacity=64))
    if "control" in on:
        dsl["streams"].append(
            _stream("sys.control", ["sys.control"], buffer="Latest",
                    semantics="Command", capacity=64))
    node = {
        "id": "comp",
        "type": "composite",
        "children": [
            {"id": "comp.src", "type": "demo_mapper",
             "subscribe": ["demo.in"], "produce": ["demo.out"]},
        ],
        "timers": [{"kind": "demo.scan", "interval": 9999.0}],
        "modules": _modules(on),
    }
    state = _state_decl(on)
    if state:
        node["state"] = state
    dsl["bodies"].append(node)
    return dsl


def build_dsl(num):
    _, on, shape = COMBOS[num]
    if shape == "view":
        return _view_dsl(on)
    if shape == "composite":
        return _composite_dsl(on)
    return _leaf_dsl(on)


def main_body_id(num):
    return {"leaf": "src", "view": "view", "composite": "comp"}[COMBOS[num][2]]


def make_system(dsl):
    return run.System(
        interval=0.02,
        dsl=copy.deepcopy(dsl),
        clock=BacktestClock(0.0),
        advance_step=1.2,
    )


def _plan_slot_ids(dsl):
    artifact = generate_artifact(dsl, "execution-plan")
    text = "\n".join(
        line for line in artifact["text"].splitlines()
        if not line.startswith(("#", "//"))
    )
    return {str(item["id"]) for item in json.loads(text)["snapshot_slots"]}


class FourteenCombinationTests(unittest.TestCase):
    """14 组合逐一：编译/镜像/挂载/行为/产物 + 各键开/关效应。"""

    def _check_combo(self, num):
        name, on, shape = COMBOS[num]
        main_id = main_body_id(num)
        dsl = build_dsl(num)

        # 1) 编译 + lint：无 4.4 违约
        compiled = compile_graph(copy.deepcopy(dsl))
        report = lint_graph(compiled, copy.deepcopy(dsl))
        rule_44 = [i for i in report["issues"]
                   if str(i.get("rule", "")).startswith("4.4")]
        self.assertEqual([], rule_44, "组合 %d %s 不得有 4.4 违约" % (num, name))

        # 2) 挂载 + 运行一拍
        system = make_system(dsl)
        system.pump()
        main = system.engine.body_table[main_id]

        # 3) 11 键镜像精确（列出 = 开，未列 = 关）
        self.assertEqual(_modules(on), main.modules,
                         "组合 %d %s 镜像与 doc B §4 矩阵一致" % (num, name))

        # 4) 各键运行期可观测效应
        # M1：开 → 入订阅表；关 → 订阅清空（组合 2 唯一 M1-off）
        input_stream = {"leaf": "demo.in", "composite": "demo.in",
                        "view": "ui.command"}[shape]
        if "subscribe" in on:
            self.assertIn(main_id,
                          system.engine.subscription_table.get(input_stream, []),
                          "M1=on 入订阅表")
        else:
            self.assertEqual([], main.subscribe, "M1=off 订阅清空")
        # M2：全组合开 → 产出面保留
        self.assertIn({"leaf": "demo.out", "composite": "demo.out",
                       "view": "demo.out"}[shape], main.produce,
                      "M2=on 产出保留")
        # M3：composite 开 → 注册 + 堆；leaf 开 → 镜像态（定时机件属复合/系统体）；
        #     关 → 两条注册路径编译期清空
        if "timers" in on:
            if shape == "composite":
                self.assertTrue(main.timer_registrations(), "M3=on 复合注册非空")
                heap = [e for e in system.timer.entries()
                        if str(e.get("body")) == main_id]
                self.assertEqual(1, len(heap), "M3=on 占定时器堆")
            else:
                self.assertEqual(
                    [], getattr(main, "timer_registrations", lambda: [])(),
                    "M3=on 叶子为镜像态（定时机件属复合/系统体）")
        else:
            self.assertEqual([], main.timer_specs, "M3=off 定时规格编译期清空")
            self.assertEqual([], main.timer_registrations(),
                             "M3=off 注册路径编译期清空")
        # M4：composite 开 → 复合实例 + 子体保留
        if shape == "composite":
            self.assertIsInstance(main, CompositeBody, "M4=on 复合实例")
            self.assertEqual(1, len(main.children), "M4=on 子体保留")
        # M5：开 → 原生 snapshot_parts 保留；关 → 编译期置空
        if "snapshot" in on:
            self.assertNotEqual("<lambda>", main.snapshot_parts.__name__,
                                "M5=on 原生快照分片保留")
        else:
            self.assertEqual({}, main.snapshot_parts(main.state),
                             "M5=off 快照分片编译期置空")
            self.assertEqual("<lambda>", main.snapshot_parts.__name__)
        # M6：开 → 迁移声明被接受（编译即验）；关 → 镜像关
        self.assertEqual("migration" in on, main.modules["migration"])
        # M7：开 → 接线 sys.metrics（produce + 出类）；关 → 不接线
        if "observe" in on:
            self.assertIn("sys.metrics", main.produce, "M7=on 接线 sys.metrics")
            self.assertIn("Mtr", main.out_kinds, "M7=on 出类含 Mtr")
            if shape in ("leaf", "composite"):
                self.assertGreater(
                    system.bus.stream("sys.metrics").stats()["pushed"], 0,
                    "M7=on 运行期产生观测指标事件")
        else:
            self.assertNotIn("sys.metrics", main.produce, "M7=off 不接线")
        # M8：view 形状开 → view.changed 出类 + 行为产出
        if shape == "view":
            self.assertEqual("demo.out", main.change_stream, "M8=on 渲染产出面")
            self.assertIn("view.changed", main.out_kinds)
            system.submit_event("ui.command", "view.deck", "view",
                                {"mode": "rows"})
            system.step()
            self.assertGreater(
                system.bus.stream("demo.out").stats()["pushed"], 0,
                "M8=on view.changed 行为产出")
        else:
            self.assertNotIn("view.changed",
                             getattr(main, "out_kinds", None) or [],
                             "M8=off 无渲染快照出类")
        # M9：开 → ui 镜像开；headless 单文件脚本保留该体（ui 包目标另行）
        self.assertEqual("ui" in on, main.modules["ui"])
        # M10：开 → 落盘剔除集为空；关 → 该体（含复合子树）不落盘
        if "persist" in on:
            self.assertEqual(set(), system._persist_skip_ids(), "M10=on 全落盘")
        else:
            self.assertIn(main_id, system._persist_skip_ids(),
                          "M10=off 该体不落盘")
        # M11：开 → 接线 sys.control；关 → 不接线
        if "control" in on:
            self.assertIn("sys.control", main.subscribe, "M11=on 接线控制流")
        else:
            self.assertNotIn("sys.control", main.subscribe, "M11=off 不接线")

        # 5) 双产物生成：execution-plan 快照槽位随 M5 开关
        slot_ids = _plan_slot_ids(dsl)
        if "snapshot" in on:
            self.assertIn(main_id, slot_ids, "M5=on 计划快照槽位保留")
        else:
            self.assertNotIn(main_id, slot_ids, "M5=off 计划快照槽位剔除")
        headless = generate_artifact(dsl, "headless-script")
        self.assertIn(main_id, headless["text"],
                      "headless 单文件脚本保留该体（M9 体级声明不剔体）")
        self.assertTrue(headless["sha256"])

        # 6) M10 落盘实证：开 → store 内全体落盘（M5 另行主导谁进 store）；
        #    关 → 该体分片不落盘（M5=on 组合下即剔除效应实证）
        with tempfile.TemporaryDirectory() as tmp:
            result = system.persist_snapshots(tmp)
            persisted = {record["body_id"] for record in result["records"]}
            if "persist" in on:
                self.assertEqual(set(system.store.ids()), persisted,
                                 "M10=on store 内全体落盘")
            else:
                self.assertNotIn(main_id, persisted, "M10=off 该体不落盘")
                self.assertFalse(
                    os.path.isfile(os.path.join(tmp, "parts",
                                                "%s.json" % main_id)),
                    "M10=off 分片文件不存在")

    def test_all_fourteen_combinations(self):
        for num in sorted(COMBOS):
            name, _, _ = COMBOS[num]
            with self.subTest(combo=num, name=name):
                self._check_combo(num)

    def test_equivalent_pairs_share_module_sets(self):
        """等价对：1≡12、3≡13、4≡14、6≡8（同开集；逐一仍独立验证）。"""
        for left, right in EQUIVALENT_PAIRS:
            self.assertEqual(COMBOS[left][1], COMBOS[right][1])
            self.assertEqual(COMBOS[left][2], COMBOS[right][2])
            self.assertEqual(_modules(COMBOS[left][1]),
                             _modules(COMBOS[right][1]))

    def test_matrix_covers_all_eleven_keys_and_shapes(self):
        """矩阵完备性：11 键全覆盖；三种形状各有用例。"""
        seen = set()
        for _, on, _ in COMBOS.values():
            seen.update(on)
        self.assertEqual(set(MODULE_ORDER), seen)
        self.assertEqual(
            {"leaf", "view", "composite"},
            {shape for _, _, shape in COMBOS.values()})


if __name__ == "__main__":
    unittest.main()
