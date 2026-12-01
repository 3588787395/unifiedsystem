# -*- coding: utf-8 -*-
"""任务 10（P1-10 测试面板）：面板分类学＋H10 失败详情四项＋九体注册。

checklist 10.1：GET /api/test/panel → layers 长度 8（curl 等价断言——本文件
走 run.WorkbenchHandler._api 路由桩；System.test_panel 同口径）。
checklist 10.4 H10：失败详情四项——JSON 断言 config.testing.FAILURE_FIELDS
==（input/expected/actual/diff）且真实套件失败记录键同源（面板结果投影）；
DOM 断言 ui/index.html（测试面板容器/一键跑按钮/层表）＋ui/ops.js（DS_TEST
状态、postJSON /test 调用、四项渲染标签）＋ui/style.css（.ds-test-* 家族）。

另覆盖（doc C §5.3:211-216）：TesterBody 六项骨架（十类注册/角色字面值/
订阅产出/状态计数/占位错误/拒绝路径）、TYPE_FACTORIES/TYPE_META tester
注册项、_mount 装配（生命周期链 registry→tester→gate→audit）。
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import run
from bodies.tester import TesterBody
from config.definition_store import DefinitionStore, DefinitionError
from config.designer import TYPE_META
from config.graph import (
    LIFECYCLE_STREAM,
    TYPE_FACTORIES,
    ConfigError,
)
from config.testing import (
    FAILURE_FIELDS,
    TEST_LAYERS,
    TEST_SUITES,
    test_layer_view,
)
from engine.envelope import new_event
from tests.test_lifecycle import LifecycleCase, make_definition

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(ROOT, "ui")


def _read(rel):
    with open(os.path.join(UI_DIR, rel), encoding="utf-8") as handle:
        return handle.read()


class PanelTaxonomyTests(unittest.TestCase):
    """10.1 面板分类学：八层表＋七套件词汇表＋失败详情四项（config.testing）。"""

    def test_eight_layers_ordered_with_union_note(self):
        self.assertEqual(8, len(TEST_LAYERS))
        self.assertEqual(8, len(test_layer_view()))
        self.assertEqual(
            ["contract", "snapshot", "property", "modules",
             "integration", "replay", "generation", "deletion"],
            [layer["id"] for layer in TEST_LAYERS],
        )
        for layer in TEST_LAYERS[:7]:
            self.assertTrue(layer["runnable"], layer["id"])
            self.assertIn("content", layer)
            self.assertIn("trigger", layer)
        # 删除检验：任务 20 交付执行面（runnable=True 翻转）——union_task=20
        # 交付出处保留机器可读，执行走 /deletion-check（run_deletion_check）
        deletion = TEST_LAYERS[7]
        self.assertEqual("deletion", deletion["id"])
        self.assertEqual("删除检验", deletion["name"])
        self.assertTrue(deletion["runnable"])
        self.assertEqual(20, deletion["union_task"])

    def test_suites_vocab_matches_runnable_layers(self):
        self.assertEqual(7, len(TEST_SUITES))
        self.assertEqual(
            list(TEST_SUITES),
            [layer["id"] for layer in TEST_LAYERS[:7]],
        )

    def test_layer_view_is_deep_copy(self):
        view = test_layer_view()
        view[0]["name"] = "污染"
        self.assertEqual("契约", TEST_LAYERS[0]["name"])

    def test_failure_fields_four_items(self):
        # H10（doc D :299）：失败详情四项——输入/期望/实际/diff
        self.assertEqual(("input", "expected", "actual", "diff"), FAILURE_FIELDS)


class _PanelStub:
    """路由桩：提供 _api 所需面＋self.path（/api/test/panel?id=… 查询串解析）。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, http_path=""):
        self.system = system
        self.path = http_path
        self.responses = []

    def _json(self, status, data):
        self.responses.append((status, data))


class PanelRouteTests(LifecycleCase):
    """10.1 路由：GET /api/test/panel（curl 等价）＋?id= 结果投影。"""

    def api(self, http_path):
        stub = _PanelStub(self.system, http_path)
        run.WorkbenchHandler._api(stub, "GET", "/api/test/panel")
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def test_panel_layers_eight(self):
        # checklist 10.1：len(json.load(...)['layers']) == 8（curl 等价）
        status, body = self.api("/api/test/panel")
        self.assertEqual(200, status)
        self.assertEqual(8, len(body["layers"]))
        self.assertEqual(
            ["contract", "snapshot", "property", "modules",
             "integration", "replay", "generation", "deletion"],
            [layer["id"] for layer in body["layers"]],
        )
        self.assertTrue(body["layers"][7]["runnable"])  # 任务 20 交付执行面翻转
        self.assertEqual(20, body["layers"][7]["union_task"])
        self.assertEqual(list(TEST_SUITES), body["suites"])
        # 纯面板：无 id 查询不带定义结果投影
        self.assertNotIn("results", body)

    def test_panel_with_id_projects_results(self):
        record = self.run_pipeline()  # create→validate→generate→test→publish
        self.assertEqual("Published", record["status"])
        status, body = self.api("/api/test/panel?id=strategies.alpha")
        self.assertEqual(200, status)
        self.assertEqual("strategies.alpha", body["id"])
        self.assertEqual("Published", body["results"]["status"])
        self.assertTrue(body["results"]["testResults"]["passed"])
        self.assertEqual(7, body["results"]["testResults"]["counts"]["passed"])

    def test_panel_with_failing_results_carries_four_field_details(self):
        status, body = self.create(make_definition(with_contract=False))
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        self.assertEqual(200, self.call("generate", {"id": "strategies.alpha"})[0])
        self.assertEqual(200, self.call("run_tests", {"id": "strategies.alpha"})[0])
        status, body = self.api("/api/test/panel?id=strategies.alpha")
        self.assertEqual(200, status)
        results = body["results"]["testResults"]
        self.assertFalse(results["passed"])
        self.assertEqual("Generated", body["results"]["status"])
        # H10 JSON 断言：失败详情四项键 == FAILURE_FIELDS（input/expected/actual/diff）
        failures = results["suites"]["contract"]["failures"]
        self.assertTrue(failures)
        self.assertEqual(set(FAILURE_FIELDS), set(failures[0].keys()))

    def test_panel_unknown_id_omits_results(self):
        status, body = self.create()
        self.assertEqual(200, status, body)
        status, body = self.api("/api/test/panel?id=strategies.ghost")
        self.assertEqual(200, status)
        self.assertEqual(8, len(body["layers"]))
        self.assertNotIn("results", body)


class TesterBodySkeletonTests(unittest.TestCase):
    """doc C §5.3：TesterBody 六项骨架（结构占位实例 store=None）。"""

    def _store(self):
        tmp = tempfile.TemporaryDirectory(prefix="task10_tester_")
        self.addCleanup(tmp.cleanup)
        return DefinitionStore(os.path.join(tmp.name, "definitions"))

    def test_body_shape_and_role_literal(self):
        body = TesterBody()
        self.assertEqual("tester", body.id)
        self.assertEqual("测试器", body.label)
        self.assertEqual("测试角色", body.dsl_role)
        self.assertEqual([LIFECYCLE_STREAM], list(body.subscribe))
        self.assertEqual([LIFECYCLE_STREAM], list(body.produce))
        self.assertEqual(
            {"received", "run", "passed", "failed", "rejected"},
            set(body.state),
        )
        self.assertIsNone(body.store)

    def test_placeholder_without_store_rejects_validation(self):
        body = TesterBody()  # DSL 工厂实例：结构占位
        state, out = body._apply(body.state, [new_event(
            "Cmd", "run_tests", "strategies.alpha",
            {"id": "strategies.alpha"}, {"operator": "alice"})])
        self.assertEqual(1, len(out))
        self.assertEqual("test.result", out[0].kind)
        self.assertFalse(out[0].payload["ok"])
        self.assertEqual("validation", out[0].payload["error_kind"])
        self.assertIn("未装配定义库", out[0].payload["error"])
        self.assertEqual(1, state["rejected"])

    def test_ignores_non_run_tests_events(self):
        body = TesterBody()
        _, out = body._apply(body.state, [
            new_event("Cmd", "validate", "strategies.alpha",
                      {"id": "strategies.alpha"}, {"operator": "alice"}),
            new_event("Evt", "definition.changed", "strategies.alpha",
                      {"ok": True}, {}),
        ])
        self.assertEqual([], out)

    def test_rejection_paths_map_error_kinds(self):
        store = self._store()
        store.create_definition(make_definition(), operator="alice")  # Draft
        body = TesterBody(store)
        # 未 generate 先跑 → TransitionError → error_kind=transition
        _, out = body._apply(body.state, [new_event(
            "Cmd", "run_tests", "strategies.alpha",
            {"id": "strategies.alpha"}, {"operator": "alice"})])
        self.assertEqual(1, len(out))
        self.assertFalse(out[0].payload["ok"])
        self.assertEqual("transition", out[0].payload["error_kind"])
        # 未知定义 → DefinitionNotFound → error_kind=not_found
        _, out = body._apply(body.state, [new_event(
            "Cmd", "run_tests", "strategies.ghost",
            {"id": "strategies.ghost"}, {"operator": "alice"})])
        self.assertEqual("not_found", out[0].payload["error_kind"])
        with self.assertRaises(DefinitionError):
            store.run_test_suites("strategies.ghost")


class TesterRegistrationTests(unittest.TestCase):
    """十类注册（spec.md:112 九体表）：TYPE_FACTORIES/TYPE_META/装配链。"""

    def test_factory_meta_and_infra_ids_registered(self):
        self.assertIn("tester", TYPE_FACTORIES)
        meta = TYPE_META["tester"]
        self.assertEqual("测试器", meta["label"])
        self.assertIn("测试器体", meta["desc"])
        self.assertIn("run_tests", meta["desc"])
        self.assertIn("tester", run.DECK_INFRA_IDS)
        self.assertIn("tester", run.LIFECYCLE_INFRA_IDS)

    def test_factory_builds_placeholder_with_tester_role(self):
        body = TYPE_FACTORIES["tester"](
            {"id": "tester", "type": "tester", "label": "测试器"}, None)
        self.assertIsInstance(body, TesterBody)
        self.assertEqual("tester", body.id)
        self.assertEqual("测试角色", body.dsl_role)
        self.assertEqual("tester", body.dsl_type)
        self.assertIsNone(body.store)
        self.assertEqual(["test.result"], list(body.out_kinds))

    def test_factory_singleton_guard(self):
        with self.assertRaises(ConfigError):
            TYPE_FACTORIES["tester"](
                {"id": "other.tester", "type": "tester"}, None)

    def test_mounted_instance_binds_store_and_lifecycle_chain(self):
        tmp = tempfile.TemporaryDirectory(prefix="task10_mount_")
        self.addCleanup(tmp.cleanup)
        system = run.System(
            interval=0.05,
            definitions_root=os.path.join(tmp.name, "definitions"),
            audit_path=os.path.join(tmp.name, "audit.jsonl"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"),
        )
        # 装配实例绑定义库（与 registry/gate/audit 同生命周期链）
        self.assertIsInstance(system.tester_body, TesterBody)
        self.assertIs(system.definition_store, system.tester_body.store)
        self.assertIn("tester", system._lifecycle_body_ids)
        # 链序（_drain_lifecycle 体表）：registry→tester→gate→audit
        with open(os.path.join(ROOT, "run.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn(
            "self.registry_body, self.tester_body,", source)
        self.assertIn(
            "self.gate_body, self.audit_body,", source)
        # 行为级：多跳 run_tests（tester 产 test.result → registry 写回）
        status, body = system.definition_http(
            "create_definition", {"definition": make_definition()},
            operator="alice")
        self.assertEqual(200, status, body)
        for step in ("validate", "generate", "run_tests"):
            status, body = system.definition_http(
                step, {"id": "strategies.alpha"}, operator="alice")
            self.assertEqual(200, status, body)
        self.assertEqual(
            "Tested", system.definition_get("strategies.alpha")["status"])


class H10DomTests(unittest.TestCase):
    """10.4 H10 DOM 断言：测试面板容器＋一键跑＋失败详情四项渲染。"""

    @classmethod
    def setUpClass(cls):
        cls.html = _read("index.html")
        cls.ops = _read("ops.js")
        cls.css = _read("style.css")

    def test_index_has_test_dialog_and_controls(self):
        html = self.html
        self.assertIn('id="ds-test-dialog"', html)
        self.assertIn('aria-label="测试面板"', html)
        self.assertIn("测试面板（八层）", html)
        self.assertIn('id="ds-test-layers"', html)
        self.assertIn('id="ds-test-defs"', html)
        self.assertIn('data-ds-test-run="1"', html)
        self.assertIn('data-ds-test-close="1"', html)
        self.assertIn('id="ds-test-results"', html)

    def test_ops_js_panel_state_run_call_and_layer_render(self):
        ops = self.ops
        self.assertIn("const DS_TEST", ops)
        self.assertIn("function dsTestRun", ops)
        self.assertIn('function dsTestOpen', ops)
        self.assertIn("function dsTestRenderLayers", ops)
        # 一键跑走 sys.lifecycle 两段式（POST /api/definitions/{id}/test）
        self.assertIn(
            '"/api/definitions/" + encodeURIComponent(id) + "/test"', ops)
        self.assertIn('{ operator: "tester" }', ops)
        # 八层表渲染（含删除检验 union_task 注记）
        self.assertIn('getElementById("ds-test-layers")', ops)
        self.assertIn("union_task", ops)

    def test_ops_js_failure_detail_four_labels(self):
        ops = self.ops
        # H10 失败详情四项（doc D :299）：输入/期望/实际/diff 逐格渲染标签
        for label in ("输入", "期望", "实际", "diff"):
            self.assertIn("<i>%s</i>" % label, ops, "H10 四项标签缺失：%s" % label)
        self.assertIn("function dsTestRenderResults", ops)
        self.assertIn("function dsTestText", ops)

    def test_style_css_has_test_family(self):
        css = self.css
        for selector in (".ds-test-layers", ".ds-test-layer",
                         ".ds-test-layer-pending", ".ds-test-results",
                         ".ds-test-summary", ".ds-test-suite", ".ds-test-failure",
                         ".ds-test-failure-item"):
            self.assertIn(selector + " {", css, "样式块缺失：%s" % selector)

    def test_run_py_panel_route_string(self):
        with open(os.path.join(ROOT, "run.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertIn('"/api/test/panel"', source)
        self.assertIn("test_layer_view", source)


if __name__ == "__main__":
    unittest.main()
