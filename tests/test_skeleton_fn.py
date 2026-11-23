# -*- coding: utf-8 -*-
"""Task 1（close-audit-gaps-v3-6 1.1–1.5）：六项骨架单一漏斗 + DSL fn。

覆盖：
  - 全量断言：DEMO/BUSINESS/四设计稿 DSL，折叠与 expand=True 展开图，复合体子体递归——
    每个体六项齐全（role/version/schemaVersion/contract/modules/fn），无 definitionVersion；
  - 配置期 ConfigError：fn.ref 缺模块/缺属性/形状错/不可调用/非字符串、fn.expr 编译失败、
    fn 非对象——报错一律含体 id；
  - 幂等：ensure_skeleton 重复调用属性值不变；已有属性不被覆盖；
  - _body_dict 六键暴露（/api/graph bodies[]，JSON 安全，含子体递归）；
  - 执行归一：expr 标量→(result, [])、tuple→(state, out_events)；ref 同一入口；
    ref+expr 并存以 ref 为准。
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.business_graph import BUSINESS_DSL
from config.demo_graph import DEMO_DSL
from config.graph import (
    MODULE_KEYS,
    ConfigError,
    _body_dict,
    compile_graph,
    dsl_to_dict,
    ensure_skeleton,
    run_body_fn,
)

DESIGN_FILES = [
    ROOT / ".trae" / "specs" / "free-design-workbench-v2" / "evidence" / "designs" / "1.json",
    ROOT / ".trae" / "specs" / "free-design-workbench-v2" / "evidence" / "designs" / "2.json",
    ROOT / ".trae" / "specs" / "free-design-workbench-v2" / "evidence" / "designs" / "3.json",
    ROOT / ".trae" / "specs" / "unified-body-platform-v3-6" / "evidence" / "designs" / "4.json",
]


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


def _base_dsl():
    """最小双体图：src 订阅 s 产出 t，sink 订阅 t（不声明任何骨架字段）。"""
    return {
        "version": "v1",
        "name": "六项骨架测试",
        "streams": [_stream("s", ["demo.in"]), _stream("t", ["demo.mapped"])],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
        ],
    }


def _body(compiled, body_id):
    return next(body for body in compiled.bodies if body.id == body_id)


def _walk(body):
    """递归产出体树：本体 + 复合体子体（折叠编译时子体不在顶层 bodies 里）。"""
    yield body
    for child in getattr(body, "children", None) or []:
        yield from _walk(child)


def _iter_all(compiled):
    for body in compiled.bodies:
        yield from _walk(body)


def _load_design(path):
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc.get("dsl") if isinstance(doc, dict) and isinstance(doc.get("dsl"), dict) else doc


def _assert_six_items(test, body):
    """六项齐全断言（逐体）：role/version/schemaVersion/contract/modules/fn_decl。"""
    for key in ("role", "version", "schemaVersion", "contract", "modules", "fn_decl"):
        test.assertTrue(hasattr(body, key), "%s 缺骨架属性 %s" % (body.id, key))
    test.assertFalse(hasattr(body, "definitionVersion"), "%s 不应出现 definitionVersion" % body.id)
    test.assertEqual(getattr(body, "dsl_role", ""), body.role)
    test.assertIsInstance(body.version, str)
    test.assertIsInstance(body.schemaVersion, str)
    test.assertEqual({"signature", "lifecycle", "fnRef"}, set(body.contract))
    test.assertIsInstance(body.contract["signature"], dict)
    test.assertIsInstance(body.contract["lifecycle"], dict)
    test.assertTrue(set(body.modules) <= set(MODULE_KEYS), "%s modules 键越界" % body.id)
    for flag in body.modules.values():
        test.assertIsInstance(flag, bool)
    test.assertEqual({"ref", "expr"}, set(body.fn_decl))
    for value in body.fn_decl.values():
        test.assertTrue(value is None or isinstance(value, str))


class TestSkeletonDefaults(unittest.TestCase):
    """缺省六项默认值与声明值生效；ref/expr 并存取 ref；body.fn 保持引擎可调用。"""

    def test_default_six_items_on_undeclared_body(self):
        compiled = compile_graph(_base_dsl())
        for body in compiled.bodies:
            _assert_six_items(self, body)
            self.assertEqual("1.0.0", body.version)
            self.assertEqual("1", body.schemaVersion)
            self.assertEqual(
                {"signature": {}, "lifecycle": {}, "fnRef": None},
                body.contract,
            )
            self.assertEqual({key: True for key in MODULE_KEYS}, body.modules)
            self.assertEqual({"ref": None, "expr": None}, body.fn_decl)

    def test_declared_version_schema_contract_role_respected(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["version"] = "2.3.1"
        dsl["bodies"][0]["schemaVersion"] = "7"
        dsl["bodies"][0]["role"] = "控制角色"
        dsl["bodies"][0]["contract"] = {
            "signature": {"in": ["demo.in"]},
            "lifecycle": {"draft": True},
        }
        compiled = compile_graph(dsl)
        src = _body(compiled, "src")
        self.assertEqual("2.3.1", src.version)
        self.assertEqual("7", src.schemaVersion)
        self.assertEqual("控制角色", src.role)
        self.assertEqual({"in": ["demo.in"]}, src.contract["signature"])
        self.assertEqual({"draft": True}, src.contract["lifecycle"])
        self.assertIsNone(src.contract["fnRef"])
        _assert_six_items(self, _body(compiled, "sink"))

    def test_ref_and_expr_coexistence_ref_wins(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["fn"] = {
            "ref": "operator:add",
            "expr": "state.get('x', 0) + 1",
        }
        compiled = compile_graph(dsl)
        sink = _body(compiled, "sink")
        self.assertEqual(
            {"ref": "operator:add", "expr": "state.get('x', 0) + 1"},
            sink.fn_decl,
        )
        # 执行以 ref 为准：operator.add(16, 5) == 21，而不是 expr 的 x+1
        self.assertEqual((21, []), run_body_fn(sink.fn_decl, 16, 5, "sink"))

    def test_body_fn_stays_engine_callable(self):
        compiled = compile_graph(_base_dsl())
        src = _body(compiled, "src")
        self.assertTrue(callable(src.fn), "body.fn 是引擎派发可调用对象，骨架不得覆盖")
        self.assertIsInstance(src.fn_decl, dict)


class TestFullCoverageAllDsls(unittest.TestCase):
    """仓库内每一份 DSL（DEMO、BUSINESS、四设计稿）折叠与展开全量六项断言。"""

    def _assert_compiled(self, compiled, label):
        bodies = list(_iter_all(compiled))
        self.assertGreater(len(bodies), 0, "%s 应有统一体" % label)
        for body in bodies:
            with self.subTest(label=label, body=body.id, expanded=compiled.expanded):
                _assert_six_items(self, body)

    def test_demo_dsl_all_bodies_six_items_folded_and_expanded(self):
        for expand in (False, True):
            compiled = compile_graph(DEMO_DSL, expand=expand)
            self.assertEqual(expand, compiled.expanded)
            self._assert_compiled(compiled, "DEMO_DSL")

    def test_business_dsl_all_bodies_six_items_folded_and_expanded(self):
        for expand in (False, True):
            compiled = compile_graph(BUSINESS_DSL, expand=expand)
            self._assert_compiled(compiled, "BUSINESS_DSL")

    def test_design_files_all_bodies_six_items_folded_and_expanded(self):
        for path in DESIGN_FILES:
            dsl = _load_design(path)
            for expand in (False, True):
                compiled = compile_graph(dsl, expand=expand)
                self._assert_compiled(compiled, path.name)

    def test_composite_children_recursive_six_items(self):
        compiled = compile_graph(DEMO_DSL)
        composite = next(
            body for body in compiled.bodies if getattr(body, "dsl_type", "") == "composite"
        )
        children = list(getattr(composite, "children", None) or [])
        self.assertGreater(len(children), 0, "DEMO 折叠图复合体应有子体")
        for child in children:
            with self.subTest(child=child.id):
                _assert_six_items(self, child)
        # 子体的六项由 ctx.build 递归漏斗注入（复合体工厂 children 经同一 build）
        for child in children:
            self.assertEqual({key: True for key in MODULE_KEYS}, child.modules)


class TestEnsureSkeletonIdempotent(unittest.TestCase):
    """幂等：对同一 (body, node) 重复调用属性值不变；已有属性不被覆盖。"""

    def test_ensure_skeleton_twice_values_unchanged(self):
        compiled = compile_graph(_base_dsl())
        body = _body(compiled, "src")
        node = next(n for n in compiled.dsl["bodies"] if n.get("id") == "src")
        snapshot = (
            body.role,
            body.version,
            body.schemaVersion,
            json.dumps(body.contract, sort_keys=True),
            json.dumps(body.modules, sort_keys=True),
            json.dumps(body.fn_decl, sort_keys=True),
        )
        ensure_skeleton(body, node)
        ensure_skeleton(body, node)
        self.assertEqual(
            snapshot,
            (
                body.role,
                body.version,
                body.schemaVersion,
                json.dumps(body.contract, sort_keys=True),
                json.dumps(body.modules, sort_keys=True),
                json.dumps(body.fn_decl, sort_keys=True),
            ),
        )

    def test_ensure_skeleton_existing_attributes_not_overwritten(self):
        compiled = compile_graph(_base_dsl())
        body = _body(compiled, "src")
        self.assertEqual("1.0.0", body.version)
        node = {"id": "src", "version": "9.9.9"}  # 已有 version 属性 → 不覆盖
        ensure_skeleton(body, node)
        self.assertEqual("1.0.0", body.version)
        self.assertEqual({"ref": None, "expr": None}, body.fn_decl)


class TestFnConfigError(unittest.TestCase):
    """配置期解析校验：非法 fn 一律 ConfigError 且报错含体 id。"""

    def _assert_config_error(self, dsl, body_id, needle):
        with self.assertRaises(ConfigError) as ctx:
            compile_graph(dsl)
        message = str(ctx.exception)
        self.assertIn(body_id, message)
        self.assertIn(needle, message)

    def test_fn_ref_missing_module_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"ref": "no_such_module_xyz:fn"}
        self._assert_config_error(dsl, "src", "no_such_module_xyz")

    def test_fn_ref_missing_attr_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"ref": "config.graph:no_such_attr_xyz"}
        self._assert_config_error(dsl, "src", "no_such_attr_xyz")

    def test_fn_ref_bad_shape_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"ref": "nosuchshape"}
        self._assert_config_error(dsl, "src", "module:attr")

    def test_fn_ref_not_callable_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"ref": "config.graph:MODULE_KEYS"}
        self._assert_config_error(dsl, "src", "不可调用")

    def test_fn_ref_not_string_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"ref": 123}
        self._assert_config_error(dsl, "src", "fn.ref")

    def test_fn_expr_syntax_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"expr": "state.get('x',"}
        self._assert_config_error(dsl, "src", "fn.expr")

    def test_fn_not_dict_error_has_body_id(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = "oops"
        self._assert_config_error(dsl, "src", "fn 声明必须是 {ref|expr} 对象")


class TestBodyDictExposure(unittest.TestCase):
    """_body_dict 六键暴露（/api/graph bodies[]）：六项 + JSON 安全 + 子体递归。"""

    def test_body_dict_exposes_six_keys(self):
        compiled = compile_graph(_base_dsl())
        for body in compiled.bodies:
            item = _body_dict(body)
            self.assertEqual(body.role, item["role"])
            self.assertEqual(body.version, item["version"])
            self.assertEqual(body.schemaVersion, item["schemaVersion"])
            self.assertEqual(body.contract, item["contract"])
            self.assertEqual(body.modules, item["modules"])
            self.assertEqual(body.fn_decl, item["fn"])

    def test_body_dict_composite_children_expose_keys(self):
        compiled = compile_graph(DEMO_DSL)
        item = _body_dict(
            next(
                body
                for body in compiled.bodies
                if getattr(body, "dsl_type", "") == "composite"
            )
        )
        self.assertGreater(len(item.get("children", [])), 0)
        for child in item["children"]:
            for key in ("role", "version", "schemaVersion", "contract", "modules", "fn"):
                self.assertIn(key, child)

    def test_dsl_to_dict_json_serializable(self):
        for dsl in (DEMO_DSL, BUSINESS_DSL, _base_dsl()):
            compiled = compile_graph(dsl)
            payload = json.dumps(dsl_to_dict(compiled), ensure_ascii=False)
            self.assertGreater(len(payload), 0)

    def test_body_dict_module_is_config_graph(self):
        self.assertEqual("config.graph", _body_dict.__module__)


class TestFnExecution(unittest.TestCase):
    """执行助手归一：expr/ref 同一入口；标量→(result, [])、tuple→(state, out_events)。"""

    def test_expr_scalar_result_normalized(self):
        decl = {"ref": None, "expr": "state.get('x', 0) + 1"}
        self.assertEqual((42, []), run_body_fn(decl, {"x": 41}, [], "src"))

    def test_expr_tuple_result_passthrough(self):
        decl = {"ref": None, "expr": "(state, [])"}
        self.assertEqual(({"x": 1}, []), run_body_fn(decl, {"x": 1}, [], "src"))

    def test_expr_binds_last_event(self):
        decl = {"ref": None, "expr": "e.get('v', 0) + 1"}
        self.assertEqual(
            (6, []),
            run_body_fn(decl, {}, [{"v": 2}, {"v": 5}], "src"),
        )

    def test_ref_scalar_result_normalized(self):
        decl = {"ref": "operator:add", "expr": None}
        self.assertEqual((21, []), run_body_fn(decl, 16, 5, "src"))

    def test_ref_tuple_result_passthrough(self):
        decl = {"ref": "builtins:divmod", "expr": None}
        self.assertEqual((3, 1), run_body_fn(decl, 16, 5, "src"))

    def test_empty_decl_returns_none_and_empty_events(self):
        self.assertEqual((None, []), run_body_fn({"ref": None, "expr": None}, {}, [], "src"))

    def test_declared_fn_executable_after_compile(self):
        dsl = _base_dsl()
        dsl["bodies"][0]["fn"] = {"expr": "state.get('x', 0) + 1"}
        compiled = compile_graph(dsl)
        src = _body(compiled, "src")
        self.assertEqual({"ref": None, "expr": "state.get('x', 0) + 1"}, src.fn_decl)
        self.assertEqual((42, []), run_body_fn(src.fn_decl, {"x": 41}, [], "src"))

    def test_contract_fnref_mirrors_fn_ref_and_body_dict_fn(self):
        dsl = _base_dsl()
        dsl["bodies"][1]["fn"] = {"ref": "operator:add"}
        compiled = compile_graph(dsl)
        sink = _body(compiled, "sink")
        self.assertEqual("operator:add", sink.contract["fnRef"])
        self.assertEqual("operator:add", sink.fn_decl["ref"])
        self.assertEqual({"ref": "operator:add", "expr": None}, _body_dict(sink)["fn"])


if __name__ == "__main__":
    unittest.main()
