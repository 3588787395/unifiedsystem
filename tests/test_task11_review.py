# -*- coding: utf-8 -*-
"""任务 11（P1-11 审查+diff+审计+协作）：审查四决策＋diff 聚合＋浏览器/审计体。

checklist 11.1（curl 等价）：/api/graph 含 definition_browser 与 audit 两装配
体 id（本文件走 System.graph()；DefinitionBrowserBody 骨架/视图角色/工厂注册
同覆盖——spec.md:114「视图角色，订阅注册表事件」）。
checklist 11.2：审查动作四决策（doc D §3.10:185 批准/拒绝/要求修改/指派）经
sys.lifecycle→registry→DefinitionStore.review_definition 落记录留痕（rev+1、
review/reviews、不改六态——批准≠发布）；审查 diff 聚合（H12:301 / §3.10:179-185：
字段级定义 diff＋产物哈希生成 diff＋风险标记四类＋测试结果同屏）；
GET /api/audit 审计时间线（count＝audit.jsonl 行数——AuditBody 唯一写者）。
另覆盖任务 12.7 ⑤：DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser
（state 计数 received/indexed/skipped＋镜像＋index.updated 产出）与拒绝留痕
（ok=False definition.changed 同样进审计与浏览器 skip 计数）。
"""

from __future__ import annotations

import json
import os
import unittest

import run
from bodies.definition_browser import DefinitionBrowserBody
from config.definition_store import DefinitionStore, REVIEW_DECISIONS
from config.designer import TYPE_META
from config.graph import (
    LIFECYCLE_KINDS,
    LIFECYCLE_STREAM,
    TYPE_FACTORIES,
    ConfigError,
)
from tests.test_lifecycle import LifecycleCase, make_definition

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read_repo(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
        return handle.read()


class _ReviewStub:
    """路由桩：run.WorkbenchHandler 面（_definitions_api/_api/_json/_read_json）。"""

    _definitions_api = run.WorkbenchHandler._definitions_api

    def __init__(self, system, http_path="", payload=None):
        self.system = system
        self.path = http_path
        self.responses = []
        self._payload = dict(payload or {})

    def _json(self, status, data):
        self.responses.append((status, data))

    def _read_json(self):
        return self._payload


class BrowserRegistrationTests(LifecycleCase):
    """11.1：curl 等价（graph ids）＋定义浏览器体骨架/角色/工厂注册。"""

    def test_graph_contains_browser_and_audit_ids(self):
        # checklist 11.1：curl /api/graph | jq ids —— definition_browser 与 audit 并存
        graph = self.system.graph()
        ids = [body.get("id") for body in graph["bodies"]]
        self.assertIn("definition_browser", ids)
        self.assertIn("audit", ids)

    def test_browser_skeleton_view_role(self):
        browser = DefinitionBrowserBody()  # 零 I/O 构造（镜像来自事件流）
        self.assertEqual("definition_browser", browser.id)
        self.assertEqual("定义浏览器", browser.label)
        self.assertEqual([LIFECYCLE_STREAM], browser.subscribe)
        self.assertEqual([LIFECYCLE_STREAM], browser.produce)
        self.assertEqual("视图角色", browser.dsl_role)  # spec.md:114 / doc C §9:347
        self.assertEqual(
            {"received": 0, "indexed": 0, "skipped": 0, "index": {}, "last": None},
            browser.state,
        )
        self.assertEqual(
            {"count": 0, "records": []},
            browser.index_view(),
        )

    def test_browser_factory_meta_registered(self):
        # 工厂与 META 同注册（config/graph.py + config/designer.py）
        self.assertIn("definition_browser", TYPE_FACTORIES)
        self.assertIn("definition_browser", TYPE_META)
        built = TYPE_FACTORIES["definition_browser"](
            {"id": "definition_browser", "type": "definition_browser"}, None)
        self.assertIsInstance(built, DefinitionBrowserBody)
        self.assertEqual("definition_browser", built.id)
        self.assertEqual("视图角色", built.dsl_role)
        self.assertEqual(["index.updated"], built.out_kinds)
        self.assertIn("index.updated", LIFECYCLE_KINDS)  # 总线 kind 词汇表声明
        with self.assertRaises(ConfigError):  # 平台单例体：撞名拒绝（tester 先例）
            TYPE_FACTORIES["definition_browser"](
                {"id": "other.definition_browser", "type": "definition_browser"}, None)

    def test_browser_deck_and_infra_declarations(self):
        self.assertIn("definition_browser", run.DECK_INFRA_IDS)  # 不产生甲板卡片
        self.assertIn("definition_browser", run.LIFECYCLE_INFRA_IDS)  # DSL 撞名让位
        self.assertIn("review", run.LIFECYCLE_ACTIONS)  # 生命周期 kind 词汇表声明

    def test_mount_source_wires_browser_after_audit(self):
        # 装配链序（run.py 源锚）：registry→tester→gate→audit→definition_browser
        source = _read_repo("run.py")
        self.assertIn(
            "self.definition_browser_body = DefinitionBrowserBody()",
            source,
        )
        self.assertIn(
            "self.gate_body, self.audit_body,",
            source,
        )
        self.assertIn(
            "self.definition_browser_body,",
            source,
        )

    def test_mounted_browser_state_and_ids(self):
        system = self.system
        self.assertIsInstance(system.definition_browser_body, DefinitionBrowserBody)
        self.assertIsInstance(system.audit_body, object)
        # _lifecycle_body_ids 五体链（registry→tester→gate→audit→definition_browser）
        self.assertIn("definition_browser", system._lifecycle_body_ids)


class ReviewDecisionTests(LifecycleCase):
    """11.2：四决策落记录留痕（§3.10:185 批准/拒绝/要求修改/指派）。"""

    def test_review_approve_records_without_state_change(self):
        status, body = self.create()
        self.assertEqual(200, status, body)
        status, body = self.call("review", {
            "id": "strategies.alpha",
            "decision": "approve",
            "comment": "首次受审通过",
        }, operator="reviewer")
        self.assertEqual(200, status, body)
        record = self.record()
        self.assertEqual(2, record["rev"])  # rev+1（审查留痕落盘）
        self.assertEqual("Draft", record["status"])  # 批准≠发布（六态不动）
        self.assertEqual("approve", record["review"]["decision"])
        self.assertEqual("首次受审通过", record["review"]["comment"])
        self.assertEqual("reviewer", record["review"]["operator"])
        self.assertEqual(1, record["review"]["rev"])  # 受审时点 rev（留痕口径）
        self.assertTrue(record["review"]["reviewedAt"] > 0)
        self.assertEqual(1, len(record["reviews"]))
        # 审计留痕：definition.changed(ok) 与 index.updated 均落 audit.jsonl
        kinds = self.audit_kinds()
        self.assertIn("review", kinds)
        self.assertIn("definition.changed", kinds)
        self.assertIn("index.updated", kinds)

    def test_review_four_decisions_history(self):
        self.create()
        for decision, extra in (
            ("approve", {}),
            ("reject", {"comment": "回退重做"}),
            ("request_changes", {"comment": "补事件字典"}),
            ("assign", {"assignee": "bob"}),
        ):
            payload = {"id": "strategies.alpha", "decision": decision}
            payload.update(extra)
            status, body = self.call("review", payload, operator="reviewer")
            self.assertEqual(200, status, body)
        record = self.record()
        self.assertEqual(5, record["rev"])  # create=1＋四次审查
        self.assertEqual("Draft", record["status"])
        self.assertEqual(
            ["approve", "reject", "request_changes", "assign"],
            [entry["decision"] for entry in record["reviews"]],
        )
        self.assertEqual("assign", record["review"]["decision"])
        self.assertEqual("bob", record["review"]["assignee"])
        self.assertEqual("", record["review"]["comment"])

    def test_review_assign_requires_assignee(self):
        self.create()
        status, body = self.call("review", {
            "id": "strategies.alpha", "decision": "assign",
        })
        self.assertEqual(400, status, body)
        self.assertFalse(body.get("ok"))
        self.assertTrue(body.get("error_kind"))
        self.assertEqual(1, self.rev())  # 拒绝不落盘
        self.assertIsNone(self.record().get("review"))

    def test_review_rejects_unknown_decision(self):
        self.create()
        status, body = self.call("review", {
            "id": "strategies.alpha", "decision": "bogus",
        })
        self.assertEqual(400, status, body)
        self.assertFalse(body.get("ok"))
        self.assertEqual(1, self.rev())

    def test_review_archived_rejected(self):
        record = self.run_pipeline()  # create→validate→generate→test→publish
        self.assertEqual("Published", record["status"])
        status, body = self.call("archive_definition", {
            "id": "strategies.alpha",
            "expectedVersion": record["rev"],  # 乐观锁＝记录 rev（整数修订号）
        })
        self.assertEqual(200, status, body)
        self.assertEqual("Archived", self.record()["status"])
        status, body = self.call("review", {
            "id": "strategies.alpha", "decision": "approve",
        })
        self.assertEqual(409, status, body)  # Archived 禁审查（TransitionError→409）
        self.assertFalse(body.get("ok"))
        self.assertEqual("transition", body["error_kind"])


class BrowserChainTests(LifecycleCase):
    """12.7 ⑤：DefinitionChanged→Registry→IndexUpdated→DefinitionBrowser。"""

    def test_chain_counts_rejects_skipped(self):
        self.create()
        self.call("review", {"id": "strategies.alpha", "decision": "assign"})  # 400
        self.call("review", {"id": "strategies.alpha", "decision": "bogus"})  # 400
        self.call("review", {"id": "strategies.alpha", "decision": "approve"})
        browser = self.system.definition_browser_body
        state = browser.state
        self.assertEqual(4, state["received"])  # create＋两拒绝＋一次通过
        self.assertEqual(2, state["indexed"])   # create＋approve（拒绝不留镜像）
        self.assertEqual(2, state["skipped"])   # 两拒绝同样承接并跳过
        entry = state["index"]["strategies.alpha"]
        self.assertEqual("review", entry["change"])
        self.assertEqual("Draft", entry["status"])
        self.assertEqual("1.0.0", entry["version"])
        self.assertEqual(2, entry["rev"])
        self.assertEqual(entry, state["last"])  # last＝最近镜像摘要
        view = browser.index_view()
        self.assertEqual(1, view["count"])
        self.assertEqual(["strategies.alpha"], [rec["id"] for rec in view["records"]])

    def test_rejects_are_audited_not_indexed(self):
        self.create()
        self.call("review", {"id": "strategies.alpha", "decision": "bogus"})  # 400
        browser = self.system.definition_browser_body
        self.assertEqual(2, browser.state["received"])
        self.assertEqual(1, browser.state["indexed"])
        self.assertEqual(1, browser.state["skipped"])
        # 拒绝的 definition.changed(ok=False) 同样进审计（审计全承接）
        changed = [
            row for row in self.audit_records()
            if row["event"]["kind"] == "definition.changed"
        ]
        self.assertEqual(2, len(changed))


class DefinitionDiffTests(LifecycleCase):
    """11.2：审查 diff 聚合（§3.10:179-185 三栏＋H12:301 测试结果同屏）。"""

    def _patched(self):
        """create→validate→approve→patch(modules.timers＋version 1.1.0)。"""
        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        self.assertEqual(200, self.call("review", {
            "id": "strategies.alpha", "decision": "approve"}, operator="reviewer")[0])
        status, body = self.call("patch_definition", {
            "id": "strategies.alpha",
            "expectedVersion": 3,  # 乐观锁＝记录 rev（任务 4.5 口径）
            "patch": {
                "version": "1.1.0",
                "modules": {"timers": {"on": True}},
            },
        })
        self.assertEqual(200, status, body)
        return self.record()

    def test_diff_first_revision_against_empty_baseline(self):
        self.create()
        diff = self.system.definition_diff("strategies.alpha")
        self.assertEqual("strategies.alpha", diff["id"])
        self.assertIsNone(diff["base"])  # 无任何有异快照 → 对空基线
        self.assertEqual(1, diff["head"]["rev"])
        fields = {field["field"]: field for field in diff["fields"]}
        # /dev/null 语义：全字段 added（首版受审即全量呈现）
        self.assertEqual(
            {"added"}, {field["kind"] for field in diff["fields"]})
        self.assertEqual(
            {"contract", "graph", "id", "name", "role", "targets", "version"},
            set(fields),
        )
        self.assertEqual([], diff["artifacts"])  # 未生成：诚实空
        self.assertEqual([], diff["risks"])  # 无基线不标风险（诚实空）
        self.assertIsNone(diff["testResults"])

    def test_diff_after_patch_fields_and_module_risk(self):
        record = self._patched()
        self.assertEqual(4, record["rev"])
        diff = self.system.definition_diff("strategies.alpha")
        self.assertEqual(3, diff["base"]["rev"])  # 回溯至真正有异快照（审查留痕不占位）
        self.assertEqual(4, diff["head"]["rev"])
        fields = {field["field"]: field for field in diff["fields"]}
        self.assertEqual({"modules", "version"}, set(fields))
        self.assertEqual("added", fields["modules"]["kind"])
        self.assertEqual("changed", fields["version"]["kind"])
        self.assertEqual("1.0.0", fields["version"]["base"])
        self.assertEqual("1.1.0", fields["version"]["head"])
        risk_kinds = {risk["kind"] for risk in diff["risks"]}
        self.assertIn("timers", risk_kinds)  # 模块开关变更（§3.10:181 定时变更）

    def test_diff_explicit_base_and_head(self):
        record = self._patched()
        diff = self.system.definition_diff(
            "strategies.alpha", base_rev=1, head_rev=record["rev"])
        self.assertEqual(1, diff["base"]["rev"])
        self.assertEqual(4, diff["head"]["rev"])
        fields = {field["field"] for field in diff["fields"]}
        self.assertIn("modules", fields)
        self.assertIn("version", fields)

    def test_diff_route_and_not_found(self):
        self.create()
        stub = _ReviewStub(self.system, "/api/definitions/strategies.alpha/diff")
        run.WorkbenchHandler._api(stub, "GET", "/api/definitions/strategies.alpha/diff")
        status, body = stub.responses[0]
        self.assertEqual(200, status)
        self.assertEqual("strategies.alpha", body["id"])
        # 未知定义 → 404 error_kind=not_found
        stub = _ReviewStub(self.system, "/api/definitions/nope.alpha/diff")
        run.WorkbenchHandler._api(stub, "GET", "/api/definitions/nope.alpha/diff")
        status, body = stub.responses[0]
        self.assertEqual(404, status)
        self.assertEqual("not_found", body["error_kind"])


class ReviewRouteTests(LifecycleCase):
    """11.2：REST 别名 POST /api/definitions/{id}/review（传输等价 kind=review）。"""

    def api(self, method, path, payload=None):
        stub = _ReviewStub(self.system, path, payload)
        run.WorkbenchHandler._api(stub, method, path.split("?")[0])
        self.assertEqual(1, len(stub.responses), "单次 _api 单次应答")
        return stub.responses[0]

    def test_review_route_approve(self):
        self.create()
        status, body = self.api(
            "POST",
            "/api/definitions/strategies.alpha/review",
            {"decision": "approve", "comment": "路由受审", "operator": "reviewer"},
        )
        self.assertEqual(200, status, body)
        record = self.record()
        self.assertEqual(2, record["rev"])
        self.assertEqual("approve", record["review"]["decision"])
        self.assertEqual("路由受审", record["review"]["comment"])
        self.assertEqual("reviewer", record["review"]["operator"])

    def test_review_route_rejects_bad_decision(self):
        self.create()
        status, body = self.api(
            "POST",
            "/api/definitions/strategies.alpha/review",
            {"decision": "nope"},
        )
        self.assertEqual(400, status, body)
        self.assertEqual(1, self.rev())


class AuditViewTests(LifecycleCase):
    """11.2/11.3：GET /api/audit 审计时间线（H19 审计类目数据面）。"""

    def api(self, path):
        # 真 HTTP 面口径：_api 收净路径（查询串留在桩 path 供 parse_qs 解析）
        stub = _ReviewStub(self.system, path)
        run.WorkbenchHandler._api(stub, "GET", path.split("?")[0])
        self.assertEqual(1, len(stub.responses))
        return stub.responses[0]

    def test_audit_view_shape_and_count_matches_file(self):
        self.create()
        self.call("review", {"id": "strategies.alpha", "decision": "approve"},
                  operator="reviewer")
        status, body = self.api("/api/audit")
        self.assertEqual(200, status)
        # count＝audit.jsonl 行数（AuditBody 唯一写者；出口零读盘）
        with open(self.audit_path, encoding="utf-8") as handle:
            lines = [line for line in handle if line.strip()]
        self.assertEqual(len(lines), body["count"])
        self.assertEqual(50, body["limit"])  # 缺省 limit=50
        self.assertTrue(body["records"])
        kinds = {record["kind"] for record in body["records"]}
        self.assertIn("definition.changed", kinds)
        self.assertIn("index.updated", kinds)
        for record in body["records"]:
            self.assertIn("id", record)
            self.assertIn("kind", record)
            self.assertIn("operator", record)
            self.assertIn("ts", record)

    def test_audit_view_limit_clamped_and_newest_last(self):
        self.create()
        status, body = self.api("/api/audit?limit=1")
        self.assertEqual(200, status)
        self.assertEqual(1, body["limit"])
        self.assertEqual(1, len(body["records"]))
        status, body = self.api("/api/audit?limit=abc")  # 非法 → 缺省 50
        self.assertEqual(200, status)
        self.assertEqual(50, body["limit"])

    def test_audit_view_empty_file_count_zero(self):
        status, body = self.api("/api/audit")
        self.assertEqual(200, status)
        self.assertEqual(0, body["count"])
        self.assertEqual([], body["records"])


class ReviewStoreUnitTests(unittest.TestCase):
    """11.2 store 层单元：REVIEW_DECISIONS 词汇表（doc D §3.10:185 四决策）。"""

    def test_review_decisions_vocabulary(self):
        # 批准/拒绝/要求修改/指派（doc D §3.10:185）——审查动作唯一词汇表
        self.assertEqual(
            ("approve", "reject", "request_changes", "assign"),
            REVIEW_DECISIONS,
        )


if __name__ == "__main__":
    unittest.main()
