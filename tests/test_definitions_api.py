# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：/api/definitions* REST 路由回归（tasks.md 4.5）。

路由 → 生命周期请求映射（HTTP 层不直通 DefinitionStore，写路径唯一经
sys.lifecycle；等价性：PATCH /api/definitions/{id} ≡ kind=patch_definition，
同一管道同一乐观锁同一审计）：

  GET    /api/definitions                       → 索引
  POST   /api/definitions                       → createDefinition
  GET    /api/definitions/{id}                  → 记录直读（404）
  PATCH  /api/definitions/{id}                  ≡ kind=patch_definition
  DELETE /api/definitions/{id}                  ≡ kind=archive_definition
  POST   /api/definitions/{id}/validate|test|generate|publish|restore
  POST   /api/designer/event {kind, payload}    → 生命周期事件统一入口
  GET    /api/designer/designs                  → 设计清单（定义库收口）
  POST   /api/designer/publish|rollback         → 设计发布/回滚（收口）
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import run
from tests.test_lifecycle import make_definition


class _StubHandler:
    """只提供 _api 所需面的桩：system + _read_json + _json（同
    tests/test_control_events.py 口径）；子路由方法直接绑真实实现。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class DefinitionsApiCase(unittest.TestCase):
    """公共脚手架：临时目录 System + 路由调用。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task4_api_")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.definitions_root = os.path.join(self.root, "definitions")
        self.artifacts_dir = os.path.join(self.root, "artifacts")
        self.audit_path = os.path.join(self.root, "audit.jsonl")
        self.system = run.System(
            interval=0.05,
            definitions_root=self.definitions_root,
            audit_path=self.audit_path,
            artifacts_dir=self.artifacts_dir,
        )

    def api(self, method, path, payload=None):
        stub = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(stub, method, path)
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def audit_kinds(self):
        if not os.path.isfile(self.audit_path):
            return []
        with open(self.audit_path, encoding="utf-8") as handle:
            return [json.loads(line)["event"]["kind"]
                    for line in handle if line.strip()]

    def create(self, definition=None):
        return self.api(
            "POST", "/api/definitions",
            {"definition": definition or make_definition(), "operator": "alice"})


class DefinitionsCrudRoutesTests(DefinitionsApiCase):
    """索引/新建/单读/修改/删除路由。"""

    def test_index_create_and_get(self):
        status, body = self.api("GET", "/api/definitions")
        self.assertEqual(200, status)
        self.assertEqual({"count": 0, "records": []}, body)

        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual("Draft", body["status"])
        self.assertEqual("strategies.alpha", body["id"])

        status, body = self.api("GET", "/api/definitions")
        self.assertEqual(200, status)
        self.assertEqual(1, body["count"])
        self.assertEqual("strategies.alpha", body["records"][0]["id"])

        status, body = self.api("GET", "/api/definitions/strategies.alpha")
        self.assertEqual(200, status)
        self.assertEqual("Draft", body["status"])

        status, body = self.api("GET", "/api/definitions/strategies.ghost")
        self.assertEqual(404, status)
        self.assertEqual("not_found", body["error_kind"])

    def test_post_definitions_requires_definition(self):
        status, body = self.api("POST", "/api/definitions", {"definition": {}})
        self.assertEqual(400, status)
        self.assertEqual("validation", body["error_kind"])

    def test_patch_route_is_patch_definition_kind(self):
        self.create()
        # 乐观锁过期 → 409（与 kind=patch_definition 同管道同错误）
        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"name": "renamed"}, "expectedVersion": 0})
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])
        self.assertEqual("patch_definition", body["request"],
                         "路由映射到 kind=patch_definition")

        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"name": "renamed"}, "expectedVersion": 1})
        self.assertEqual(200, status, body)
        self.assertEqual("Draft", body["status"])
        self.assertEqual(2, body["rev"])

    def test_delete_route_soft_deletes(self):
        self.create()
        status, body = self.api(
            "DELETE", "/api/definitions/strategies.alpha",
            {"expectedVersion": 1})
        self.assertEqual(200, status, body)
        self.assertEqual("Archived", body["status"])
        self.assertEqual("Draft", body["record"]["preArchiveStatus"])

        status, body = self.api(
            "DELETE", "/api/definitions/strategies.alpha",
            {"expectedVersion": 2})
        self.assertEqual(409, status, "重复删除拒绝")
        self.assertEqual("transition", body["error_kind"])


class DefinitionsActionRoutesTests(DefinitionsApiCase):
    """{id}/{validate|test|generate|publish|restore} 子动作路由。"""

    def test_full_pipeline_over_action_routes(self):
        self.create()
        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/validate")
        self.assertEqual(200, status, body)
        self.assertEqual("Validated", body["status"])

        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/generate")
        self.assertEqual(200, status, body)
        self.assertEqual("Generated", body["status"])

        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/test")
        self.assertEqual(200, status, body)
        self.assertEqual("Tested", body["status"])

        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/publish",
            {"releaseMeta": {"note": "via-rest"}})
        self.assertEqual(200, status, body)
        self.assertEqual("pass", body["decision"])
        self.assertEqual("Published",
                         self.system.definition_get("strategies.alpha")["status"])

    def test_restore_route_after_archive(self):
        self.create()
        self.api("DELETE", "/api/definitions/strategies.alpha",
                 {"expectedVersion": 1})
        status, body = self.api(
            "POST", "/api/definitions/strategies.alpha/restore",
            {"expectedVersion": 2})
        self.assertEqual(200, status, body)
        self.assertEqual("Draft", body["status"])

    def test_unknown_routes_404(self):
        self.create()
        status, _ = self.api("GET", "/api/definitions/a/b/c")
        self.assertEqual(404, status)
        status, _ = self.api(
            "POST", "/api/definitions/strategies.alpha/bogus")
        self.assertEqual(404, status)
        status, _ = self.api(
            "GET", "/api/definitions/strategies.alpha/validate")
        self.assertEqual(404, status, "子动作仅 POST")


class DesignerEventAndRoutesTests(DefinitionsApiCase):
    """/api/designer/event 统一入口与设计收口路由（4.5/4.6）。"""

    def test_designer_event_unknown_kind_400(self):
        status, body = self.api(
            "POST", "/api/designer/event",
            {"kind": "explode", "payload": {}})
        self.assertEqual(400, status)
        self.assertIn("explode", body["error"])

    def test_designer_event_patch_equivalent_to_patch_route(self):
        """PATCH 路由 ≡ POST kind=patch_definition：同版本推进同审计。"""
        self.create()
        status, body = self.api(
            "POST", "/api/designer/event",
            {"kind": "patch_definition",
             "payload": {"id": "strategies.alpha",
                         "patch": {"name": "via-event"},
                         "expectedVersion": 1},
             "operator": "bob"})
        self.assertEqual(200, status, body)
        self.assertEqual(2, body["rev"])
        self.assertEqual("via-event",
                         self.system.definition_get("strategies.alpha")["definition"]["name"])

        status, body = self.api(
            "PATCH", "/api/definitions/strategies.alpha",
            {"patch": {"name": "via-rest"}, "expectedVersion": 2})
        self.assertEqual(200, status, body)
        self.assertEqual(3, body["rev"])

        # 两条路径均落审计（同管道）
        kinds = self.audit_kinds()
        self.assertEqual(2, kinds.count("patch_definition"),
                         "两种入口同一 kind 审计留痕")

    def test_designer_publish_designs_rollback_routes(self):
        dsl = {"name": "api-design", "bodies": [], "streams": []}
        status, body = self.api(
            "POST", "/api/designer/publish", {"dsl": dsl, "note": "n1"})
        self.assertEqual(200, status, body)
        self.assertEqual("1", body["version"], "ui/ops.js 读 res.version")
        self.assertEqual("designs.api-design", body["id"])

        status, body = self.api("GET", "/api/designer/designs")
        self.assertEqual(200, status)
        self.assertEqual(1, len(body))
        self.assertEqual("1", body[0]["version"])

        status, body = self.api(
            "POST", "/api/designer/rollback", {"version": "1"})
        self.assertEqual(200, status, body)
        self.assertEqual(dsl, body["dsl"], "ui/ops.js 读 res.dsl")

        status, body = self.api(
            "POST", "/api/designer/rollback", {"version": "9"})
        self.assertEqual(400, status, "版本不存在 400（ui/ops.js 口径）")

        # 发布二版：版本序列延续
        status, body = self.api(
            "POST", "/api/designer/publish",
            {"dsl": {"name": "api-design", "v": 2}, "note": "n2"})
        self.assertEqual(200, status, body)
        self.assertEqual("2", body["version"])
        status, body = self.api("GET", "/api/designer/designs")
        self.assertEqual(["1", "2"], [item["version"] for item in body])


if __name__ == "__main__":
    unittest.main()
