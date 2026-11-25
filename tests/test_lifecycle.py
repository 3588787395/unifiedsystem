# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：sys.lifecycle 通道回归（tasks.md 4.2/4.3/4.4/4.5）。

覆盖：
- 六态状态机：Draft→Validated→Generated→Tested→Published，非法跳转拒绝
  并审计留痕（4.3）；
- 发布四门禁：semver / 破坏性变更（强制主版本提升＋迁移脚本）/ 生成一致性
  （锁定产物 sha256 重生成比对）/ 测试门禁（结果回写＋全通过）（4.2）；
- 乐观锁 expectedVersion（整数 rev 比对；缺失/过期/非整数 → 409 conflict）（4.5）；
- 归档软删除（Archived＋preArchiveStatus）与 restore 恢复（4.3）；
- AuditBody：sys.lifecycle 全事件（请求＋产出，含拒绝路径）追加 audit.jsonl，
  请求-结果事件经 meta.request 关联（4.4/4.5）。

写路径唯一经 sys.lifecycle（RegistryBody/GateBody 唯一写者）；本文件直调
System.definition_http / lifecycle_action（HTTP 路由面见
tests/test_definitions_api.py）。
"""

from __future__ import annotations

import copy
import json
import os
import tempfile
import unittest

import run
from config.definition_store import (
    DefinitionConflict,
    DefinitionError,
    DefinitionNotFound,
    DefinitionValidationError,
    TransitionError,
)


def make_definition(def_id="strategies.alpha", version="1.0.0", with_contract=True):
    """可全流程跑通的定义（graph=DEMO_DSL，contract 五套件可全过）。"""
    definition = {
        "id": def_id,
        "role": "strategy",
        "version": version,
        "name": "alpha",
        "graph": copy.deepcopy(run.DEMO_DSL),
        "targets": ["headless-script"],
    }
    if with_contract:
        definition["contract"] = {"signature": {
            "inputs": [{"stream": "market.ticks", "kind": "Tick"}],
            "outputs": [{"stream": "strat.signals", "kind": "Signal"}],
        }}
    return definition


class LifecycleCase(unittest.TestCase):
    """公共脚手架：临时目录 System + 生命周期调用 + 审计读取。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task4_lifecycle_")
        self.addCleanup(tmp.cleanup)
        root = tmp.name
        self.definitions_root = os.path.join(root, "definitions")
        self.artifacts_dir = os.path.join(root, "artifacts")
        self.audit_path = os.path.join(root, "audit.jsonl")
        self.system = run.System(
            interval=0.05,
            definitions_root=self.definitions_root,
            audit_path=self.audit_path,
            artifacts_dir=self.artifacts_dir,
        )

    # ---- 便捷调用 ----

    def call(self, kind, payload=None, operator="alice"):
        return self.system.definition_http(kind, payload or {}, operator=operator)

    def create(self, definition=None):
        return self.call(
            "create_definition",
            {"definition": definition or make_definition()},
        )

    def record(self, def_id="strategies.alpha"):
        return self.system.definition_get(def_id)

    def rev(self, def_id="strategies.alpha"):
        return int(self.record(def_id)["rev"])

    def run_pipeline(self, def_id="strategies.alpha", upto="publish"):
        """create→validate→generate→test(→publish) 全流程（每步 200）。"""
        status, body = self.create()
        self.assertEqual(200, status, body)
        for step in ("validate", "generate", "run_tests", "publish"):
            if upto == "test" and step == "publish":
                break
            status, body = self.call(step, {"id": def_id})
            self.assertEqual(200, status, body)
        return self.record(def_id)

    # ---- 审计读取 ----

    def audit_records(self):
        if not os.path.isfile(self.audit_path):
            return []
        rows = []
        with open(self.audit_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def audit_kinds(self):
        return [row["event"]["kind"] for row in self.audit_records()]


class SixStateHappyPathTests(LifecycleCase):
    """六态状态机：顺序跳转逐态验证（4.3）。"""

    def test_full_lifecycle_publishes_through_all_gates(self):
        record = self.run_pipeline()
        self.assertEqual("Published", record["status"])
        self.assertEqual("1.0.0", record["publish"]["version"])
        self.assertTrue(record["publish"]["digest"])
        # 发布层落盘：releases/<version>.json
        release = os.path.join(
            self.definitions_root, "strategies", "alpha", "releases", "1.0.0.json")
        self.assertTrue(os.path.isfile(release), "发布层 releases/1.0.0.json 落盘")
        with open(release, encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual("1.0.0", payload["version"])
        self.assertEqual(
            ["artifacts", "breaking", "semver", "tests", "transition"],
            sorted(check["name"] for check in payload["checks"]),
        )

    def test_intermediate_states_and_rev_progression(self):
        self.assertEqual(200, self.create()[0])
        self.assertEqual(("Draft", 1), (self.record()["status"], self.rev()))
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        self.assertEqual("Validated", self.record()["status"])
        self.assertEqual(2, self.rev())
        self.assertEqual(200, self.call("generate", {"id": "strategies.alpha"})[0])
        self.assertEqual("Generated", self.record()["status"])
        self.assertEqual(3, self.rev())
        self.assertTrue(self.record()["artifacts"]["targets"]["headless-script"]["sha256"])
        self.assertEqual(200, self.call("run_tests", {"id": "strategies.alpha"})[0])
        self.assertEqual("Tested", self.record()["status"])
        self.assertEqual(4, self.rev())
        self.assertTrue(self.record()["testResults"]["passed"])
        self.assertEqual(5, self.record()["testResults"]["counts"]["passed"])

    def test_validate_failure_keeps_status_and_returns_400(self):
        # graph 破坏 → integration 套件失败 → test 留 Generated、run_tests 200
        # 但未过 → Tested 不达；此处验证 validate 失败路径（合并定义不合法时
        # patch 已拒绝，故用 state.schema 非法 JSON 直造——patch 全字段校验后
        # 无法落库，改为验证 create 时即拒绝（400））。
        status, body = self.call(
            "create_definition",
            {"definition": {
                "id": "strategies.bad", "role": "strategy",
                "version": "1.0.0",
                "state": {"schema": "{not-json"},
            }},
        )
        self.assertEqual(400, status)
        self.assertEqual("validation", body["error_kind"])


class IllegalTransitionTests(LifecycleCase):
    """非法跳转拒绝并审计（4.3）。"""

    def test_publish_on_draft_blocked_by_transition_gate(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.call("publish", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertEqual("gate.result", body["kind"])
        self.assertEqual("gate", body["error_kind"])
        reasons = " ".join(body["reasons"])
        self.assertIn("仅允许 Tested", reasons)
        self.assertIn("Draft", reasons)
        # 拒绝留痕：审计含 publish 请求事件
        self.assertIn("publish", self.audit_kinds())
        # 状态不变
        self.assertEqual("Draft", self.record()["status"])

    def test_run_tests_before_generate_rejected(self):
        self.assertEqual(200, self.create()[0])
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        status, body = self.call("run_tests", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])
        self.assertIn("先 generate", body["error"])

    def test_generate_on_draft_rejected_and_audited(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.call("generate", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])
        self.assertIn("generate", self.audit_kinds())

    def test_validate_on_published_rejected(self):
        self.run_pipeline()
        status, body = self.call("validate", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])


class PublishGateTests(LifecycleCase):
    """发布四门禁（4.2）。"""

    def test_gate_blocks_when_test_suite_fails(self):
        # 缺 contract → contract 套件失败 → run_tests 留 Generated
        status, body = self.create(make_definition(with_contract=False))
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        self.assertEqual(200, self.call("generate", {"id": "strategies.alpha"})[0])
        status, body = self.call("run_tests", {"id": "strategies.alpha"})
        self.assertEqual(200, status, body)
        self.assertEqual("Generated", self.record()["status"])
        self.assertFalse(self.record()["testResults"]["passed"])
        status, body = self.call("publish", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        reasons = " ".join(body["reasons"])
        self.assertIn("测试门禁", reasons)
        self.assertIn("仅允许 Tested", reasons)

    def test_breaking_change_requires_major_bump_and_migration(self):
        def_id = "strategies.alpha"
        record = self.run_pipeline()  # 1.0.0 已发布
        self.assertEqual("Published", record["status"])

        # ① 破坏性变更（流契约）＋未提升主版本 → 阻断
        status, body = self.call("patch_definition", {
            "id": def_id,
            "patch": {"contract": {"signature": {
                "inputs": [{"stream": "market.ticks", "kind": "Tick"}],
                "outputs": [{"stream": "strat.signals", "kind": "SignalV2"}],
            }}},
            "expectedVersion": self.rev(),
        })
        self.assertEqual(200, status, body)
        self.assertTrue(self.record()["breaking"], "update 时计算破坏性风险标记")
        self.assertEqual("stream_contract", self.record()["breaking"][0]["kind"])
        self.assertEqual(200, self.call("validate", {"id": def_id})[0])
        self.assertEqual(200, self.call("generate", {"id": def_id})[0])
        self.assertEqual(200, self.call("run_tests", {"id": def_id})[0])
        status, body = self.call("publish", {"id": def_id})
        self.assertEqual(409, status)
        reasons = " ".join(body["reasons"])
        self.assertIn("主版本未提升", reasons)
        self.assertIn("迁移脚本缺失", reasons)

        # ② 提升主版本但迁移脚本缺失 → 阻断
        status, body = self.call("patch_definition", {
            "id": def_id,
            "patch": {"version": "2.0.0"},
            "expectedVersion": self.rev(),
        })
        self.assertEqual(200, status, body)
        self.assertTrue(self.record()["breaking"])
        self.assertEqual(200, self.call("validate", {"id": def_id})[0])
        self.assertEqual(200, self.call("generate", {"id": def_id})[0])
        self.assertEqual(200, self.call("run_tests", {"id": def_id})[0])
        status, body = self.call("publish", {"id": def_id})
        self.assertEqual(409, status)
        self.assertIn("主版本已提升", " ".join(body["reasons"]))
        self.assertIn("迁移脚本缺失", " ".join(body["reasons"]))

        # ③ 补迁移脚本 → 放行（主版本＋迁移脚本齐备）
        self.system.definition_store.write_migration(
            def_id, "1.0.0", "2.0.0", steps=["rename signal kind"], operator="alice")
        self.assertTrue(
            self.system.definition_store.has_migration(def_id, "2.0.0"))
        status, body = self.call("publish", {"id": def_id})
        self.assertEqual(200, status, body)
        self.assertEqual("pass", body["decision"])
        record = self.record()
        self.assertEqual("Published", record["status"])
        self.assertEqual("2.0.0", record["publish"]["version"])
        self.assertEqual([], record["breaking"], "发布即新基线：风险标记核销")
        self.assertTrue(os.path.isfile(os.path.join(
            self.definitions_root, "strategies", "alpha",
            "releases", "2.0.0.json")))

    def test_gate_blocks_stale_locked_artifacts(self):
        self.run_pipeline(upto="test")
        # 篡改锁定摘要（磁盘漂移）→ 生成一致性门禁阻断
        path = os.path.join(
            self.definitions_root, "strategies", "alpha", "definition.json")
        with open(path, encoding="utf-8") as handle:
            record = json.load(handle)
        record["artifacts"]["targets"]["headless-script"]["sha256"] = "0" * 64
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(record, handle, ensure_ascii=False, sort_keys=True, indent=2)
        status, body = self.call("publish", {"id": "strategies.alpha"})
        self.assertEqual(409, status)
        self.assertIn("摘要不一致", " ".join(body["reasons"]))


class OptimisticLockTests(LifecycleCase):
    """乐观锁 expectedVersion（4.5）：缺失/非整数/过期 → 409 conflict。"""

    def patch(self, expected_version, patch=None):
        return self.call("patch_definition", {
            "id": "strategies.alpha",
            "patch": patch or {"name": "alpha-2"},
            "expectedVersion": expected_version,
        })

    def test_missing_expected_version_conflicts(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.patch(None)
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])
        self.assertIn("缺少 expectedVersion", body["error"])

    def test_semver_string_rejected_expected_version_is_rev_counter(self):
        # 声明偏差：expectedVersion 是整数 rev 修订号（与 semver version 分离）
        self.assertEqual(200, self.create()[0])
        status, body = self.patch("1.0.0")
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])
        self.assertIn("非整数", body["error"])

    def test_stale_expected_version_conflicts(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.patch(0)  # rev=1，过期值
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])
        self.assertIn("已被并发修改", body["error"])
        self.assertEqual(1, self.rev(), "冲突拒绝不加 rev")

    def test_fresh_expected_version_passes_and_bumps_rev(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.patch(1)
        self.assertEqual(200, status, body)
        self.assertEqual(2, self.rev())
        self.assertEqual("Draft", self.record()["status"])

    def test_archive_and_restore_also_require_expected_version(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.call(
            "archive_definition", {"id": "strategies.alpha", "expectedVersion": 0})
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])


class ArchiveRestoreTests(LifecycleCase):
    """归档软删除（Archived 可恢复，4.3）。"""

    def archive(self, expected_version):
        return self.call(
            "archive_definition",
            {"id": "strategies.alpha", "expectedVersion": expected_version},
        )

    def test_archive_then_restore_round_trip(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.archive(1)
        self.assertEqual(200, status, body)
        record = self.record()
        self.assertEqual("Archived", record["status"])
        self.assertEqual("Draft", record["preArchiveStatus"])
        self.assertTrue(record["archivedAt"])
        self.assertEqual(2, self.rev())
        # 归档后仍在索引（软删除不除名）
        index = self.system.definition_index()
        self.assertEqual(1, index["count"])
        # Archived 禁改：patch → transition 409
        status, body = self.call("patch_definition", {
            "id": "strategies.alpha", "patch": {"name": "x"},
            "expectedVersion": 2})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])
        # 重复删除拒绝
        status, body = self.archive(2)
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])
        # 恢复（乐观锁）
        status, body = self.call("restore_definition", {
            "id": "strategies.alpha", "expectedVersion": 1})
        self.assertEqual(409, status, "restore 乐观锁冲突")
        status, body = self.call("restore_definition", {
            "id": "strategies.alpha", "expectedVersion": 2})
        self.assertEqual(200, status, body)
        record = self.record()
        self.assertEqual("Draft", record["status"], "恢复到 preArchiveStatus")
        self.assertEqual(3, self.rev())
        # 审计留痕：archive_definition + restore_definition 均在
        kinds = self.audit_kinds()
        self.assertIn("archive_definition", kinds)
        self.assertIn("restore_definition", kinds)

    def test_restore_only_from_archived(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.call("restore_definition", {
            "id": "strategies.alpha", "expectedVersion": 1})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])


class AuditTrailTests(LifecycleCase):
    """AuditBody：全事件留痕（4.4）＋请求-结果事件关联（4.5）。"""

    def test_every_lifecycle_event_audited_including_rejections(self):
        self.assertEqual(200, self.create()[0])
        self.assertEqual(404, self.call("validate", {"id": "strategies.nope"})[0])
        self.assertEqual(409, self.call("generate", {"id": "strategies.alpha"})[0])
        records = self.audit_records()
        self.assertTrue(records)
        for row in records:
            self.assertIn("recordedAt", row)
            self.assertIn("operator", row)
            self.assertIn("event", row)
            self.assertEqual("alice", row["operator"])
        kinds = [row["event"]["kind"] for row in records]
        self.assertIn("create_definition", kinds, "成功请求入账")
        self.assertIn("validate", kinds, "404 拒绝请求入账")
        self.assertIn("generate", kinds, "409 拒绝请求入账")
        self.assertIn("definition.changed", kinds, "产出事件入账")
        # 审计体自身产出不入账（防自激）
        self.assertNotIn("audit.record", kinds)
        # 读接口：line_count 与文件一致；recent 返回尾部摘要
        self.assertEqual(len(records), self.system.audit_body.line_count())
        tail = self.system.audit_body.recent(2)
        self.assertEqual(2, len(tail))
        self.assertEqual(kinds[-1], tail[-1]["kind"])

    def test_audit_append_only_grows(self):
        self.assertEqual(200, self.create()[0])
        first = self.audit_records()
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        second = self.audit_records()
        self.assertGreater(len(second), len(first))
        self.assertEqual(first, second[:len(first)], "既有行不被改写")

    def test_request_result_events_linked_via_meta_request(self):
        status, body = self.create()
        self.assertEqual(200, status)
        self.assertEqual("definition.changed", body["kind"])
        self.assertEqual("create_definition", body["request"])
        self.assertTrue(body["event_id"])
        audited_ids = {row["event"]["id"] for row in self.audit_records()}
        self.assertIn(body["event_id"], audited_ids, "结果事件入审计")
        # 补齐流程到 Tested → publish → gate.result
        for step in ("validate", "generate", "run_tests"):
            self.assertEqual(
                200, self.call(step, {"id": "strategies.alpha"})[0])
        status, body = self.call("publish", {"id": "strategies.alpha"})
        self.assertEqual("gate.result", body["kind"])
        self.assertEqual("publish", body["request"])

    def test_unknown_kind_rejected_as_validation_400(self):
        with self.assertRaises(ValueError):
            self.system.lifecycle_action("not_a_kind", {})
        status, body = self.call("not_a_kind", {})
        self.assertEqual(400, status)
        self.assertEqual("validation", body["error_kind"])
        self.assertIn("not_a_kind", body["error"])

    def test_lifecycle_queue_drained_after_each_call(self):
        # 排空防护：每次调用后 sys.lifecycle 队列为空（pump 安全，4.4）
        self.assertEqual(200, self.create()[0])
        self.assertEqual(200, self.call("validate", {"id": "strategies.alpha"})[0])
        self.assertEqual(
            [], self.system.bus.stream(run.LIFECYCLE_STREAM).drain())


class DomainErrorMapTests(LifecycleCase):
    """域错 → HTTP 状态映射（409/404/400，4.5）。"""

    def test_not_found_maps_404(self):
        status, body = self.call("validate", {"id": "strategies.ghost"})
        self.assertEqual(404, status)
        self.assertEqual("not_found", body["error_kind"])

    def test_duplicate_create_maps_409_conflict(self):
        self.assertEqual(200, self.create()[0])
        status, body = self.create()
        self.assertEqual(409, status)
        self.assertEqual("conflict", body["error_kind"])
        self.assertIn("已存在", body["error"])

    def test_invalid_definition_maps_400_validation(self):
        status, body = self.call(
            "create_definition", {"definition": {"role": "strategy"}})
        self.assertEqual(400, status)
        self.assertEqual("validation", body["error_kind"])
        self.assertIn("id", body["error"])

    def test_store_exceptions_are_definition_errors(self):
        # 域错族系统一（ValueError 基）：HTTP 层无需独立 try 分支
        for exc_type in (
            DefinitionConflict, DefinitionNotFound,
            DefinitionValidationError, TransitionError,
        ):
            self.assertTrue(issubclass(exc_type, DefinitionError))
            self.assertTrue(issubclass(exc_type, ValueError))


if __name__ == "__main__":
    unittest.main()
