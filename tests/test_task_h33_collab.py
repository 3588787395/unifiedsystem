# -*- coding: utf-8 -*-
"""任务 3（v3-7 P3/H33 协作）：任务/变更集/锁定端到端回归（tasks.md:35-47）。

判据映射：
1. 编辑锁：alice 持锁 → bob PATCH/publish → 409＋审计恰一行 lock_conflict
   （_collab_edit_guard 前置检查）；alice PATCH → 200；解锁后他人可写。
2. 任务流：审查批注 → 任务（source_comment_id 关联）→ 指派 → 推进
   （open→assigned→done），全程 collab.changed 审计留痕。
3. 变更集：register{def_id,from_rev,to_rev}×N → review → merge 逐项经
   Definition API 管道（每项一行 definition.changed，无 store 直通）；
   未 approved/rejected 合并 409 transition。
4. 体态：CollaborationBody.serialize → 新实例承接可续用；System 快照
   persist/restore 后 collab_view 不变（分片经 PLATFORM_MOUNT_BODY_IDS）。
5. 乐观锁正交：无编辑锁＋过期 expectedVersion → 409（store _check_lock，
   error_kind=conflict，无 lock_conflict 审计——两层锁独立）。
"""

from __future__ import annotations

import json
import os
import tempfile
import unittest

import run
from bodies.collab import CollaborationBody
from engine.envelope import new_event
from tests.test_lifecycle import make_definition


class _StubHandler:
    """只提供 _api 所需面的桩（tests/test_definitions_api.py 口径）；
    定义/协作子路由直接绑真实实现。"""

    _definitions_api = run.WorkbenchHandler._definitions_api
    _collab_api = run.WorkbenchHandler._collab_api

    def __init__(self, system, payload=None):
        self.system = system
        self._payload = payload if payload is not None else {}
        self.responses = []

    def _read_json(self):
        return dict(self._payload)

    def _json(self, status, data):
        self.responses.append((status, data))


class CollabApiCase(unittest.TestCase):
    """公共脚手架：临时目录 System ＋ /api/collab/* 与 /api/definitions* 路由调用。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task_h33_")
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

    def create(self, definition=None, operator="alice"):
        return self.api(
            "POST", "/api/definitions",
            {"definition": definition or make_definition(), "operator": operator})

    def lock(self, def_id, operator, action="lock"):
        return self.api(
            "POST", "/api/collab/locks",
            {"id": def_id, "action": action, "operator": operator})


class CollabLockTests(CollabApiCase):
    """判据 1/5：编辑锁（H33）＋乐观锁正交。"""

    def test_lock_conflict_single_audit_line_then_holder_patch_ok(self):
        status, body = self.create()
        self.assertEqual(200, status, body)
        def_id = body["id"]
        rev = body["rev"]

        status, body = self.lock(def_id, "alice")
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"])

        # bob 被拒：409 ＋ 恰一行 lock_conflict（判据 1）
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "bob 改"}, "expectedVersion": rev,
             "operator": "bob"})
        self.assertEqual(409, status, body)
        self.assertEqual("conflict", body["error_kind"])
        self.assertEqual("alice", body["locked_by"])
        self.assertEqual(1, self.audit_kinds().count("lock_conflict"),
                         "一次冲突恰一行 lock_conflict（判据 1）")

        # alice 持锁人放行（判据 1 后半）
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "alice 改"}, "expectedVersion": rev,
             "operator": "alice"})
        self.assertEqual(200, status, body)
        self.assertEqual(rev + 1, body["rev"])

        # 解锁后 bob 可写
        status, body = self.lock(def_id, "alice", action="unlock")
        self.assertEqual(200, status, body)
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "bob 再改"}, "expectedVersion": rev + 1,
             "operator": "bob"})
        self.assertEqual(200, status, body)

    def test_publish_blocked_by_foreign_lock(self):
        status, body = self.create()
        def_id = body["id"]
        self.lock(def_id, "alice")
        status, body = self.api(
            "POST", "/api/definitions/" + def_id + "/publish",
            {"version": "0.2.0", "operator": "bob"})
        self.assertEqual(409, status, body)
        self.assertEqual("alice", body["locked_by"])
        self.assertEqual(1, self.audit_kinds().count("lock_conflict"))

    def test_same_holder_lock_is_idempotent(self):
        status, body = self.create()
        def_id = body["id"]
        status, body = self.lock(def_id, "alice")
        self.assertEqual(200, status, body)
        status, body = self.lock(def_id, "alice")  # 幂等续锁
        self.assertEqual(200, status, body)

    def test_unlock_by_non_holder_conflicts_and_lock_holds(self):
        status, created = self.create()
        def_id = created["id"]
        rev = created["rev"]
        self.lock(def_id, "alice")
        status, body = self.lock(def_id, "bob", action="unlock")
        self.assertEqual(409, status, body)
        self.assertEqual("conflict", body["error_kind"])
        # 锁仍在：bob 依旧被编辑锁挡住
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "x"}, "expectedVersion": rev, "operator": "bob"})
        self.assertEqual(409, status, body)
        self.assertEqual("alice", body["locked_by"])

    def test_stale_expected_version_without_lock_conflicts(self):
        """判据 5：无编辑锁＋过期 expectedVersion → 409（乐观锁兜底独立生效）。"""
        status, body = self.create()
        def_id = body["id"]
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "r2"}, "expectedVersion": 1, "operator": "carol"})
        self.assertEqual(200, status, body)
        self.assertEqual(2, body["rev"])

        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": "r3"}, "expectedVersion": 0, "operator": "carol"})
        self.assertEqual(409, status, body)
        self.assertEqual("conflict", body["error_kind"])
        self.assertNotIn("lock_conflict", self.audit_kinds(),
                         "乐观锁冲突不产 lock_conflict（两层锁正交）")


class CollabTaskTests(CollabApiCase):
    """判据 2：审查批注 → 任务（指派→推进）端到端留痕。"""

    def test_review_comment_to_task_assigned_done(self):
        status, body = self.create()
        self.assertEqual(200, status, body)
        def_id = body["id"]

        status, comment = self.api(
            "POST", "/api/collab/comments",
            {"id": def_id, "text": "补上风险说明", "operator": "reviewer"})
        self.assertEqual(200, status, comment)
        self.assertTrue(comment["comment_id"])

        status, task = self.api(
            "POST", "/api/collab/tasks",
            {"def_id": def_id, "title": "按批注补风险说明", "source": "review",
             "source_comment_id": comment["comment_id"], "operator": "reviewer"})
        self.assertEqual(200, status, task)
        task_id = task["task_id"]
        self.assertEqual("open", task["status"])

        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/assign",
            {"assignee": "bob", "operator": "reviewer"})
        self.assertEqual(200, status, body)
        self.assertEqual("assigned", body["status"])

        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/transition",
            {"operator": "bob"})
        self.assertEqual(200, status, body)
        self.assertEqual("done", body["status"])

        status, view = self.api("GET", "/api/collab/state")
        self.assertEqual(200, status)
        record = view["tasks"][task_id]
        self.assertEqual("done", record["status"])
        self.assertEqual(comment["comment_id"], record["source_comment_id"])
        self.assertEqual("review", record["source"])
        self.assertEqual("bob", record["assignee"])
        self.assertEqual(3, len(record["history"]),
                         "create/assign/transition 三条留痕")

        kinds = self.audit_kinds()
        self.assertGreaterEqual(kinds.count("collab.changed"), 4,
                                "任务流全程协作审计留痕（判据 2）")
        self.assertGreaterEqual(kinds.count("definition.changed"), 1)

    def test_task_assign_validation_and_transition_guards(self):
        status, created = self.create()
        def_id = created["id"]
        status, task = self.api(
            "POST", "/api/collab/tasks",
            {"def_id": def_id, "title": "守卫校验", "operator": "reviewer"})
        self.assertEqual(200, status, task)
        task_id = task["task_id"]

        # 空 assignee → 400 validation
        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/assign",
            {"assignee": "", "operator": "reviewer"})
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])

        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/assign",
            {"assignee": "bob", "operator": "reviewer"})
        self.assertEqual(200, status, body)

        # 已 assigned 再指派 → 409 transition（须 open）
        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/assign",
            {"assignee": "carol", "operator": "reviewer"})
        self.assertEqual(409, status, body)
        self.assertEqual("transition", body["error_kind"])

        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/transition",
            {"operator": "bob"})
        self.assertEqual(200, status, body)
        self.assertEqual("done", body["status"])

        # 终态再推进 → 409 transition（done 无后继）
        status, body = self.api(
            "POST", "/api/collab/tasks/" + task_id + "/transition",
            {"operator": "bob"})
        self.assertEqual(409, status, body)
        self.assertEqual("transition", body["error_kind"])

    def test_task_create_requires_def_and_title(self):
        self.create()
        status, body = self.api(
            "POST", "/api/collab/tasks",
            {"def_id": "", "title": "缺定义", "operator": "reviewer"})
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])


class CollabChangesetTests(CollabApiCase):
    """判据 3：注册 → 审查 → 合并（逐项 Definition API 管道）。"""

    def _patch_to_rev2(self, def_id):
        status, body = self.api(
            "PATCH", "/api/definitions/" + def_id,
            {"patch": {"name": def_id + " rev2"}, "expectedVersion": 1,
             "operator": "alice"})
        self.assertEqual(200, status, body)
        self.assertEqual(2, body["rev"])

    def test_register_review_merge_applies_each_item_via_pipeline(self):
        status, a = self.create()
        status, b = self.create(make_definition("strategies.beta"))
        self.assertEqual(200, status, b)
        self._patch_to_rev2(a["id"])
        self._patch_to_rev2(b["id"])

        items = [
            {"def_id": a["id"], "from_rev": 1, "to_rev": 2},
            {"def_id": b["id"], "from_rev": 1, "to_rev": 2},
        ]
        status, cs = self.api(
            "POST", "/api/collab/changesets",
            {"items": items, "operator": "alice"})
        self.assertEqual(200, status, cs)
        cs_id = cs["changeset_id"]

        # 未审批先合并 → 409 transition（须 approved）
        status, body = self.api(
            "POST", "/api/collab/changesets/" + cs_id + "/merge",
            {"operator": "alice"})
        self.assertEqual(409, status, body)
        self.assertEqual("transition", body["error_kind"])

        status, body = self.api(
            "POST", "/api/collab/changesets/" + cs_id + "/review",
            {"decision": "approve", "operator": "reviewer"})
        self.assertEqual(200, status, body)
        self.assertEqual("approved", body["status"])

        before = self.audit_kinds().count("definition.changed")  # 2 create＋2 patch
        status, merged = self.api(
            "POST", "/api/collab/changesets/" + cs_id + "/merge",
            {"operator": "alice"})
        self.assertEqual(200, status, merged)
        self.assertEqual("merged", merged["status"])
        self.assertEqual(2, len(merged["applied"]))
        for entry, def_id in zip(merged["applied"], (a["id"], b["id"])):
            self.assertEqual(def_id, entry["def_id"])
            self.assertEqual(3, entry["rev"])

        # 每项恰一行 definition.changed（判据 3：逐项走管道，无 store 直通）
        after = self.audit_kinds().count("definition.changed")
        self.assertEqual(before + 2, after)

        # 终态：rev3 且 name == to_rev 版本内容
        for def_id in (a["id"], b["id"]):
            status, record = self.api("GET", "/api/definitions/" + def_id)
            self.assertEqual(200, status)
            self.assertEqual(3, record["rev"])
            self.assertEqual(def_id + " rev2", record["definition"]["name"])

    def test_rejected_changeset_cannot_merge(self):
        status, a = self.create()
        self._patch_to_rev2(a["id"])
        status, cs = self.api(
            "POST", "/api/collab/changesets",
            {"items": [{"def_id": a["id"], "from_rev": 1, "to_rev": 2}],
             "operator": "alice"})
        self.assertEqual(200, status, cs)
        status, body = self.api(
            "POST", "/api/collab/changesets/" + cs["changeset_id"] + "/review",
            {"decision": "reject", "operator": "reviewer"})
        self.assertEqual(200, status, body)
        self.assertEqual("rejected", body["status"])

        status, body = self.api(
            "POST", "/api/collab/changesets/" + cs["changeset_id"] + "/merge",
            {"operator": "alice"})
        self.assertEqual(409, status, body)
        self.assertEqual("transition", body["error_kind"])

    def test_register_rejects_bad_items(self):
        status, a = self.create()
        self.assertEqual(200, status, a)
        status, body = self.api(
            "POST", "/api/collab/changesets",
            {"items": [{"def_id": a["id"], "from_rev": 2, "to_rev": 1}],
             "operator": "alice"})
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])

        status, body = self.api(
            "POST", "/api/collab/changesets",
            {"items": "nope", "operator": "alice"})
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])


class CollabBodyStateTests(CollabApiCase):
    """判据 4：体态序列化/快照恢复往返（新实例承接）。"""

    def _populate(self):
        status, a = self.create()
        def_id = a["id"]
        self.lock(def_id, "alice")
        self.api("POST", "/api/collab/comments",
                 {"id": def_id, "text": "批注留痕", "operator": "reviewer"})
        self.api("POST", "/api/collab/tasks",
                 {"def_id": def_id, "title": "体态往返", "operator": "reviewer"})
        self.api("POST", "/api/collab/changesets",
                 {"items": [{"def_id": def_id, "from_rev": 1, "to_rev": 2}],
                  "operator": "alice"})
        return def_id

    def test_state_survives_serialize_into_fresh_instance(self):
        def_id = self._populate()
        raw = self.system.collab_body.serialize(self.system.collab_body.state)
        fresh = CollaborationBody()  # 新实例：体态经序列化承接（判据 4）
        fresh.state = json.loads(raw)
        self.assertEqual(
            json.loads(raw), json.loads(fresh.serialize(fresh.state)))

        # 新实例可续用：解锁生效（同批处理契约 fn(state, events)）
        event = new_event(
            "Cmd", "unlock", def_id,
            {"id": def_id, "operator": "alice"},
            {"source": "workbench", "operator": "alice"}, ts=1.0)
        state, out = fresh.fn(fresh.state, [event])
        fresh.state = state
        self.assertEqual({}, fresh.state["locks"])
        self.assertEqual(1, len(out))
        self.assertEqual("collab.changed", out[0].kind)

    def test_state_survives_persist_restore_roundtrip(self):
        def_id = self._populate()
        before = self.system.collab_view()
        for _ in range(2):
            self.system.pump()
        snap = os.path.join(self.root, "snap")
        self.system.persist_snapshots(snap)

        meta_path = os.path.join(snap, "meta.json")
        with open(meta_path, encoding="utf-8") as handle:
            meta = json.load(handle)
        part_ids = [part["body_id"] for part in meta["parts"]]
        self.assertIn("collab", part_ids,
                      "协作分片入 parts（PLATFORM_MOUNT_BODY_IDS 口径）")
        self.assertNotIn("collab", meta["bodies"],
                         "协作体不在 snapshot bodies（排除口径不变）")

        self.system.restore_snapshots(snap)
        self.assertEqual(before, self.system.collab_view(),
                         "restore 后协作体只读投影逐键一致（判据 4）")


class CollabRestShapeTests(CollabApiCase):
    """REST 形状：state 投影六键；未知动作/路由 400/404。"""

    def test_state_view_shape(self):
        status, body = self.api("GET", "/api/collab/state")
        self.assertEqual(200, status)
        for key in ("seq", "comments", "tasks", "changesets", "locks",
                    "history"):
            self.assertIn(key, body)

    def test_unknown_lock_action_rejected(self):
        self.create()
        status, body = self.api(
            "POST", "/api/collab/locks",
            {"id": "strategies.alpha", "action": "foo"})
        self.assertEqual(400, status, body)

    def test_unknown_collab_route_404(self):
        status, body = self.api("POST", "/api/collab/nonsense", {})
        self.assertEqual(404, status, body)


if __name__ == "__main__":
    unittest.main()
