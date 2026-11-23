# -*- coding: utf-8 -*-
"""v4.0/v3-6 模块开关测试：11 键归一化、生效键、复合体约束、镜像与 lint 4.4。"""

from __future__ import annotations

import copy
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.graph import MODULE_KEYS, ConfigError, compile_graph, normalize_dsl_modules
from config.linter import lint_graph
from sdk.container import ConfigError as _CE  # noqa: F401  （ConfigError 同源再导出核对）


def _stream(name, schema, semantics="Snapshot", capacity=8):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _base_dsl(**overrides):
    """最小可挂载双体图：src 订阅 s 产出 t，sink 订阅 t。"""
    dsl = {
        "version": "v1",
        "name": "模块开关测试",
        "streams": [
            _stream("s", ["demo.in"]),
            _stream("t", ["demo.mapped"]),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
        ],
    }
    dsl.update(overrides)
    return dsl


def _body(compiled, body_id):
    return next(body for body in compiled.bodies if body.id == body_id)


class TestNormalizeDslModules(unittest.TestCase):
    """归一化：深拷贝幂等、调用方不动、非法值/未知键在配置期报错；children=off 合法（v3-6）。"""

    def test_module_keys_cover_eleven(self):
        self.assertEqual(11, len(MODULE_KEYS))
        self.assertIn("subscribe", MODULE_KEYS)
        self.assertIn("control", MODULE_KEYS)

    def test_normalize_bool_and_on_shape(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": True, "view": {"on": False}}
        out = normalize_dsl_modules(dsl)
        self.assertEqual({"observe": True, "view": False}, out["bodies"][0]["modules"])

    def test_normalize_does_not_touch_caller(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": {"on": True}}
        frozen = copy.deepcopy(dsl)
        normalize_dsl_modules(dsl)
        self.assertEqual(frozen, dsl)

    def test_normalize_is_idempotent(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": {"on": True}}
        once = normalize_dsl_modules(dsl)
        twice = normalize_dsl_modules(once)
        self.assertEqual(once, twice)

    def test_unknown_key_raises_at_compile(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"bogus": True}
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(dsl)
        self.assertIn("未知模块开关", str(ctx.exception))

    def test_bad_shape_raises(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": "yes"}
        with self.assertRaises(ConfigError):
            compile_graph(dsl)

    def test_children_off_legal_and_strips_children(self):
        """v3-6 P0-3 M4 合法化：children=off 不再报错——子体声明剔除，
        复合体编译为无子体叶子体（子体数 0）。"""
        dsl = _base_dsl()
        dsl["bodies"][0] = {
            "id": "c3",
            "type": "composite",
            "modules": {"children": False},
            "children": [
                {"id": "c3.src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            ],
        }
        compiled = compile_graph(dsl)
        composite = _body(compiled, "c3")
        self.assertEqual([], list(getattr(composite, "children", None) or []))
        self.assertNotIn("children", compiled.dsl["bodies"][0])
        self.assertEqual({"children": False}, composite.modules)


class TestEffectiveKeys(unittest.TestCase):
    """四生效键：subscribe/produce/timers/children 在编译产物上真实生效。"""

    def test_subscribe_off_clears_subscriptions(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["modules"] = {"subscribe": False}
        compiled = compile_graph(dsl)
        sink = _body(compiled, "sink")
        self.assertEqual([], sink.subscribe)

    def test_produce_off_clears_outputs(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"produce": False}
        compiled = compile_graph(dsl)
        src = _body(compiled, "src")
        self.assertEqual([], src.produce)
        self.assertEqual([], src.out_kinds)

    def test_timers_off_strips_node_and_neutralizes_body(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["timers"] = [
            {"kind": "demo.scan", "interval": 0.5, "payload": {"x": 1}}
        ]
        dsl["bodies"][0]["modules"] = {"timers": False}
        compiled = compile_graph(dsl)
        src = _body(compiled, "src")
        self.assertEqual([], src.timer_specs)
        self.assertEqual([], src.timer_registrations())
        self.assertNotIn("timers", compiled.dsl["bodies"][0])

    def test_timers_node_kept_when_on(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["timers"] = [
            {"kind": "demo.scan", "interval": 0.5, "payload": {"x": 1}}
        ]
        compiled = compile_graph(dsl)
        self.assertIn("timers", compiled.dsl["bodies"][0])

    def test_declarative_keys_register_on_body(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": True, "view": True, "ui": False}
        compiled = compile_graph(dsl)
        src = _body(compiled, "src")
        self.assertEqual({"observe": True, "view": True, "ui": False}, src.modules)


class TestCompositeConstraints(unittest.TestCase):
    """复合统一体约束：订阅/产出由子体并集派生，父体关闭属配置错误。"""

    def _composite_dsl(self, modules):
        dsl = _base_dsl()
        dsl["bodies"] = [
            {
                "id": "c3",
                "type": "composite",
                "modules": modules,
                "children": [
                    {"id": "c3.src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
                    {"id": "c3.sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
                ],
            }
        ]
        return dsl

    def test_composite_subscribe_off_raises(self):
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(self._composite_dsl({"subscribe": False}))
        self.assertIn("复合统一体 c3 的 subscribe 由子体并集派生", str(ctx.exception))

    def test_composite_produce_off_raises(self):
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(self._composite_dsl({"produce": False}))
        self.assertIn("复合统一体 c3 的 produce 由子体并集派生", str(ctx.exception))

    def test_child_off_switch_applies_to_child(self):
        dsl = self._composite_dsl({})
        dsl["bodies"][0]["children"][1]["modules"] = {"subscribe": False}
        compiled = compile_graph(dsl)
        composite = _body(compiled, "c3")
        sink = next(child for child in composite.children if child.id == "c3.sink")
        self.assertEqual([], sink.subscribe)


class TestMirrorAndLint44(unittest.TestCase):
    """镜像（_body_dict→/api/graph bodies[].modules）与 lint 规则 4.4。"""

    def test_body_dict_mirrors_modules(self):
        from config.graph import _body_dict

        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"observe": True}
        compiled = compile_graph(dsl)
        self.assertEqual({"observe": True}, _body_dict(_body(compiled, "src"))["modules"])

    def test_body_dict_modules_default_all_on_without_declaration(self):
        """v3-6 P0-4 后未声明 modules 的体骨架缺省全开（spec.md:98 modules={k:True}）。"""
        from config.graph import _body_dict

        compiled = compile_graph(_base_dsl())
        self.assertEqual(
            {key: True for key in MODULE_KEYS},
            _body_dict(_body(compiled, "sink"))["modules"],
        )

    def _hits(self, dsl):
        report = lint_graph(compile_graph(dsl), dsl)
        return [issue for issue in report["issues"] if issue.get("rule") == "4.4"]

    def test_lint_view_without_produce(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"produce": False, "view": True}
        self.assertTrue(self._hits(dsl))

    def test_lint_ui_without_view(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"ui": True, "view": False}
        self.assertTrue(self._hits(dsl))

    def test_lint_control_without_subscribe(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {"control": True, "subscribe": False}
        self.assertTrue(self._hits(dsl))

    def test_lint_coherent_off_switches_clean(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["modules"] = {
            "subscribe": False, "produce": False, "timers": False,
            "snapshot": False, "migration": False, "observe": False,
            "view": False, "ui": False, "persist": False, "control": False,
        }
        self.assertEqual([], self._hits(dsl))

    def test_lint_clean_without_modules(self):
        self.assertEqual([], self._hits(_base_dsl()))


if __name__ == "__main__":
    unittest.main()
