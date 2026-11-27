# -*- coding: utf-8 -*-
"""任务 9（P1-9 Schema 编辑器 + 迁移向导三栏 + 回放测试）回归测试。

文档锚点（测试声明引用）：
- doc C §7.4:319  迁移脚本受控：必须可回放、可测试、可审计；
- doc C A11:365   破坏性变更必须升主版本 + 迁移脚本 + 回放测试；
- doc C A19:373   迁移脚本可回放、可测试、可审计（审计留痕）；
- doc C §2.1:56-60  state{schema, version, migration}；
- doc D :36        配置 state → Schema 编辑器/向导；
- doc D §3.4:126-131  版本号 → 迁移脚本编辑器 → 回放测试按钮；
- doc D :133       所有编辑实时校验、非法 schema 立即标红；
- MF-11（spec-review-round1.md:237）：迁移向导三栏（旧 schema → 迁移脚本 →
  新 schema）＋回放测试按钮（用快照重放验证迁移幂等）；
- spec.md:128 / tasks.md:114-115 / checklist.md:69-70。

覆盖面：
① config/migration.py 执行器单元：四操作语义正例、逐操作幂等（词汇表自证）、
   幂等性实测检出非幂等操作（注入自增操作——证明回放试算是两次应用比对，
   非词汇表自证）、校验负例电池（结构/词汇/参数/上限）、rename 歧义拒绝、
   migration_trial 结构化两分支、入参深拷贝不被修改、changed_fields 前后对照；
② 生命周期管线（LifecycleCase 临时目录）：definition_http("write_migration") 200
   → migrations/<from>__<to>.json 落盘（namespace/name 目录布局）＋has_migration
   ＋审计含 write_migration 与 definition.changed（A19；拒绝同样留痕）、
   from 绑现行记录防漂移、to 语义化/≠from、steps 词汇表校验（400/404 负例）、
   回放试算纯函数零写盘（definitions/ 与审计不动）；
③ HTTP 路由（_StubHandler，同 tests/test_task8_inspector.py 口径）：
   POST /api/definitions/{id}/migrations、POST /api/designer/migration-trial、
   POST /api/designer/event kind=write_migration 传输别名；
④ 唯一写者口径：write_migration 双表注册（run.LIFECYCLE_ACTIONS ＋
   config.graph.LIFECYCLE_KINDS）、run.py 源码无 store 直通调用字面量；
⑤ 静态锚点：index.html 三栏/快照行/版本行/按钮/结果区标记、ops.js 绑定链与
   文案、style.css 样式块；
⑥ 无头验收（run.py 子进程＋Playwright Chromium）：API 播种定义（version 1.0.0
   ＋state.schema＋state.sample）→ 库面板定义行开记录模式 → 横幅「迁移向导」→
   三栏渲染预填（旧 schema 只读/steps []/新 schema＝旧 schema 起编/to 建议
   2.0.0/快照预填 state.sample）→ 编写迁移脚本 → 回放测试 → 结果区强轮询
   （回放通过/幂等/前后对照）→ 非法新 schema 实时标红（.ds-mig-bad，doc D :133）
   → 修复 → 应用迁移（confirm 自动接受）→ 强轮询向导关闭＋记录 version 2.0.0
   ＋state.schema 更新＋state.sample 保留（顶层键合并）；Esc 关向导。

无头验收偏差披露（同任务 8 先例）：定义经 API 播种（向导预填断言需要带
state.schema/state.sample 的真实记录，UI 新建骨架不含 state）；run.py 子进程
运行于仓库根 → 播种记录写入仓库 definitions/（id 含端口防撞；git clean 门控
清理，同任务 8 无头先例）。
"""

from __future__ import annotations

import faulthandler
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config.migration as migration  # noqa: E402  任务 9 执行器（纯函数）
from config.graph import LIFECYCLE_KINDS  # noqa: E402  生命周期 kind 注册表
import run  # noqa: E402
from tests.test_lifecycle import LifecycleCase, make_definition  # noqa: E402
from tests.test_task8_inspector import _StubHandler  # noqa: E402  路由脚手架（同口径）


def make_schema_definition(def_id="mig.demo", version="1.0.0"):
    """带 state（schema＋sample）的定义（任务 9：向导预填绑真实记录）。"""
    definition = make_definition(def_id=def_id, version=version)
    definition["state"] = {
        "schema": {
            "type": "object",
            "properties": {"old_sig": {"type": "integer"}},
            "required": ["old_sig"],
        },
        "sample": {"old_sig": 7},
    }
    return definition


GOOD_STEPS = [
    {"op": "add_field", "field": "level", "value": 0},
    {"op": "rename_field", "from": "old_sig", "to": "signal"},
]


# ---------------------------------------------------------------------------
# ① 执行器单元（config/migration.py 纯函数）
# ---------------------------------------------------------------------------

class MigrationExecutorTests(unittest.TestCase):
    """词汇表语义（每操作幂等）＋校验负例＋试算结构化（A19 可回放可测试）。"""

    def test_step_vocabulary_declared_in_spec(self):
        # MF-11 词汇表：四操作封闭集（doc C §7.4:319 受控词汇）
        self.assertEqual(
            ("add_field", "remove_field", "rename_field", "set_default"),
            migration.STEP_OPS)
        self.assertEqual(256, migration.MIGRATION_MAX_STEPS)

    def test_add_field_sets_absent_and_noops_present(self):
        after, err = migration.apply_steps(
            [{"op": "add_field", "field": "level", "value": 0}], {"old_sig": 7})
        self.assertIsNone(err)
        self.assertEqual({"old_sig": 7, "level": 0}, after)
        # 已在 → no-op（保留既有值，不覆盖）
        after, err = migration.apply_steps(
            [{"op": "add_field", "field": "old_sig", "value": 9}], {"old_sig": 7})
        self.assertIsNone(err)
        self.assertEqual({"old_sig": 7}, after)

    def test_remove_field_deletes_present_and_noops_absent(self):
        after, err = migration.apply_steps(
            [{"op": "remove_field", "field": "old_sig"}], {"old_sig": 7, "keep": 1})
        self.assertIsNone(err)
        self.assertEqual({"keep": 1}, after)
        after, err = migration.apply_steps(
            [{"op": "remove_field", "field": "nope"}], {"keep": 1})
        self.assertIsNone(err)
        self.assertEqual({"keep": 1}, after)

    def test_rename_field_moves_and_noops_absent(self):
        after, err = migration.apply_steps(
            [{"op": "rename_field", "from": "old_sig", "to": "signal"}],
            {"old_sig": 7})
        self.assertIsNone(err)
        self.assertEqual({"signal": 7}, after)
        # 源缺（已迁移/从未存在）→ no-op
        after, err = migration.apply_steps(
            [{"op": "rename_field", "from": "old_sig", "to": "signal"}],
            {"signal": 7})
        self.assertIsNone(err)
        self.assertEqual({"signal": 7}, after)

    def test_rename_field_refuses_when_both_present(self):
        # 歧义拒绝：迁移语义不做静默覆盖（结构化失败，非异常）
        after, err = migration.apply_steps(
            [{"op": "rename_field", "from": "old_sig", "to": "signal"}],
            {"old_sig": 7, "signal": 1})
        self.assertIsNotNone(err)
        self.assertIn("歧义", err["error"])
        self.assertIn("拒绝静默覆盖", err["error"])
        self.assertEqual({"old_sig": 7, "signal": 1}, after, "失败时快照原样返回")

    def test_set_default_sets_unconditionally(self):
        after, err = migration.apply_steps(
            [{"op": "set_default", "field": "retry", "value": 3}], {})
        self.assertIsNone(err)
        self.assertEqual({"retry": 3}, after)
        after, err = migration.apply_steps(
            [{"op": "set_default", "field": "retry", "value": 3}], {"retry": 9})
        self.assertIsNone(err)
        self.assertEqual({"retry": 3}, after)

    def test_each_vocabulary_op_is_idempotent(self):
        # 词汇表自证：四操作各应用两次，第二次结果与第一次恒等
        snapshot = {"old_sig": 7, "temp": 1, "keep": "x"}
        cases = [
            [{"op": "add_field", "field": "level", "value": 0}],
            [{"op": "remove_field", "field": "temp"}],
            [{"op": "rename_field", "from": "old_sig", "to": "signal"}],
            [{"op": "set_default", "field": "retry", "value": 3}],
        ]
        for steps in cases:
            once, err1 = migration.apply_steps(steps, snapshot)
            twice, err2 = migration.apply_steps(steps, once)
            self.assertIsNone(err1, steps)
            self.assertIsNone(err2, steps)
            self.assertEqual(once, twice, "词汇表操作幂等：%s" % steps)

    def test_apply_steps_never_mutates_input(self):
        snapshot = {"old_sig": 7, "nested": {"a": [1, 2]}}
        original = json.loads(json.dumps(snapshot))
        migration.apply_steps(
            [{"op": "set_default", "field": "nested", "value": {"b": []}}], snapshot)
        self.assertEqual(original, snapshot, "入参快照绝不被修改（深拷贝）")
        after, _ = migration.apply_steps(
            [{"op": "set_default", "field": "nested", "value": {"b": []}}], snapshot)
        self.assertIsNot(after["nested"], snapshot["nested"], "嵌套值亦深拷贝")

    def test_validate_steps_negative_battery(self):
        # 结构负例
        self.assertTrue(migration.validate_steps(None))
        self.assertEqual(
            ["steps 必须是 JSON 数组（得到 dict）"],
            migration.validate_steps({"op": "add_field"}))
        self.assertEqual(
            ["steps 为空数组（迁移脚本至少一步）"], migration.validate_steps([]))
        self.assertEqual(
            ["步骤 0 必须是 JSON 对象（得到 str）"],
            migration.validate_steps(["oops"]))
        self.assertEqual(
            ["步骤 1 必须是 JSON 对象（得到 int）"],
            migration.validate_steps([{"op": "remove_field", "field": "a"}, 5]))
        # 上限（防超长脚本拖垮回放）
        too_many = [{"op": "remove_field", "field": "f%d" % i}
                    for i in range(migration.MIGRATION_MAX_STEPS + 1)]
        self.assertEqual(
            ["steps 数量 %d 超上限 %d"
             % (len(too_many), migration.MIGRATION_MAX_STEPS)],
            migration.validate_steps(too_many))
        self.assertEqual(
            [], migration.validate_steps(too_many[:migration.MIGRATION_MAX_STEPS]),
            "恰好上限＝合法边界")
        # 词汇/参数负例
        self.assertEqual(
            ["步骤 0 未知操作 'zap'（词汇表：add_field/remove_field/rename_field/set_default）"],
            migration.validate_steps([{"op": "zap"}]))
        self.assertEqual(
            ["步骤 0 add_field 需非空字符串 field"],
            migration.validate_steps([{"op": "add_field", "value": 1}]))
        self.assertEqual(
            ["步骤 0 add_field 缺 value（值可为 null，但键必须在）"],
            migration.validate_steps([{"op": "add_field", "field": "x"}]))
        self.assertIn(
            "步骤 0 rename_field 需非空字符串 to",
            migration.validate_steps([{"op": "rename_field", "from": "a", "to": ""}]))
        self.assertEqual(
            ["步骤 0 rename_field from 与 to 相同（无意义）"],
            migration.validate_steps([{"op": "rename_field", "from": "a", "to": "a"}]))
        # 词汇表全通过正例
        self.assertEqual([], migration.validate_steps(GOOD_STEPS))

    def test_migration_trial_ok_shape(self):
        result = migration.migration_trial(GOOD_STEPS, {"old_sig": 7})
        self.assertEqual(
            {"ok": True, "steps": 2, "idempotent": True,
             "changed": ["level", "old_sig", "signal"],
             "before": {"old_sig": 7},
             "after": {"level": 0, "signal": 7},
             "after_twice": {"level": 0, "signal": 7}},
            result)

    def test_migration_trial_validation_branches(self):
        result = migration.migration_trial(None, {})
        self.assertEqual(
            {"ok": False, "stage": "validation",
             "error": "steps 缺失（应为 JSON 数组）",
             "errors": ["steps 缺失（应为 JSON 数组）"]},
            result)
        result = migration.migration_trial([{"op": "zap"}], {})
        self.assertFalse(result["ok"])
        self.assertEqual("validation", result["stage"])
        # 快照非对象 → 结构化校验失败（快照来源：向导样本框，state.sample 缺省 {}）
        result = migration.migration_trial(GOOD_STEPS, ["not", "a", "dict"])
        self.assertFalse(result["ok"])
        self.assertEqual("validation", result["stage"])
        self.assertIn("快照必须是 JSON 对象", result["error"])

    def test_migration_trial_apply_branch_reports_step(self):
        # apply 阶段失败（rename 歧义）：结构化回显步序，不抛异常
        result = migration.migration_trial(
            [{"op": "add_field", "field": "signal", "value": 1},
             {"op": "rename_field", "from": "old_sig", "to": "signal"}],
            {"old_sig": 7})
        self.assertFalse(result["ok"])
        self.assertEqual("apply", result["stage"])
        self.assertEqual(1, result["step"])
        self.assertIn("歧义", result["error"])

    def test_trial_detects_injected_non_idempotent_op(self):
        # 幂等性是实测比对（apply 两次），非词汇表自证：注入自增操作（非幂等），
        # 试算必须如实回显 idempotent=False（A19 可测试），而非假定通过
        def _bump(step, snapshot):
            snapshot["n"] = snapshot.get("n", 0) + 1
            return None

        original_ops = migration.STEP_OPS
        migration.STEP_OPS = original_ops + ("bump",)  # 词汇表放行（测试注入）
        migration._STEP_APPLY["bump"] = _bump  # 分派注册表注入
        try:
            result = migration.migration_trial(
                [{"op": "bump", "field": "n"}], {})
            self.assertTrue(result["ok"], "操作合法（词汇表已放行）且可应用")
            self.assertFalse(result["idempotent"], "非幂等操作被实测检出")
            self.assertEqual({"n": 1}, result["after"])
            self.assertEqual({"n": 2}, result["after_twice"])
        finally:
            migration.STEP_OPS = original_ops
            del migration._STEP_APPLY["bump"]

    def test_changed_fields_top_level_diff(self):
        self.assertEqual(
            ["a", "c"],
            migration.changed_fields({"a": 1, "b": 2}, {"b": 2, "c": 3}))


# ---------------------------------------------------------------------------
# ② 生命周期管线（LifecycleCase：临时目录 System，不触碰仓库 definitions/）
# ---------------------------------------------------------------------------

class MigrationPipelineTests(LifecycleCase):
    """write_migration 生命周期管线：落盘（namespace/name 布局）＋审计（A19）。"""

    def _create(self, def_id="mig.demo"):
        status, body = self.call(
            "create_definition",
            {"definition": make_schema_definition(def_id=def_id)}, operator="alice")
        self.assertEqual(200, status, body)
        return body

    def _migration_files(self):
        found = []
        for base, _dirs, files in os.walk(self.definitions_root):
            for name in files:
                if name.endswith(".json") and os.path.basename(base) == "migrations":
                    found.append(os.path.join(base, name))
        return sorted(found)

    def test_write_migration_lands_file_and_audits(self):
        self._create()
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "1.0.0", "to": "2.0.0",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(200, status, body)
        # 生命周期响应富化：产物 kind=definition.changed、request=write_migration、
        # event_id（非确定，存在性断言）——业务字段子集精确比对
        for key, value in (
                ("change", "write_migration"), ("ok", True), ("id", "mig.demo"),
                ("version", "2.0.0"), ("kind", "definition.changed"),
                ("request", "write_migration")):
            self.assertEqual(value, body.get(key), key)
        self.assertTrue(body.get("event_id"), "响应携带事件 id（审计可追溯）")
        self.assertEqual(
            {"from": "1.0.0", "to": "2.0.0", "steps": 2,
             "migration": "1.0.0__2.0.0.json", "operator": "inspector"},
            {key: value for key, value in body["result"].items()
             if key != "writtenAt"})
        self.assertTrue(body["result"]["writtenAt"])
        # 落盘：namespace/name 目录布局（mig.demo → definitions/mig/demo/…）
        expected = os.path.join(
            self.definitions_root, "mig", "demo", "migrations",
            "1.0.0__2.0.0.json")
        self.assertEqual([expected], self._migration_files())
        with open(expected, encoding="utf-8") as handle:
            script = json.load(handle)
        self.assertEqual(GOOD_STEPS, script["steps"])
        # has_migration（to 后缀查询）
        record = self.record("mig.demo")
        self.assertEqual("1.0.0", record["version"],
                         "迁移脚本落盘不推进记录版本（推进走 patch_definition）")
        # 审计（A19 可审计）：请求 kind=write_migration＋产物 kind=definition.changed
        kinds = self.audit_kinds()
        self.assertIn("write_migration", kinds)
        self.assertIn("definition.changed", kinds)
        request_rows = [row for row in self.audit_records()
                        if row["event"]["kind"] == "write_migration"]
        self.assertEqual(1, len(request_rows), "一次调用一条请求审计")

    def test_write_migration_binds_current_version(self):
        self._create()
        # from 漂移（≠现行 1.0.0）→ 400 validation（防漂移脚本）
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "0.9.0", "to": "2.0.0",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])
        self.assertIn("不符（向导绑定现行记录，防漂移脚本）", body["error"])
        self.assertEqual([], self._migration_files(), "拒绝即不落盘")

    def test_write_migration_target_version_gate(self):
        self._create()
        # to 非语义化 → 400
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "1.0.0", "to": "2.0",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(400, status, body)
        self.assertIn("to 必须语义化", body["error"])
        # to == from → 400（无迁移意义）
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "1.0.0", "to": "1.0.0",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(400, status, body)
        self.assertIn("to 与 from 相同", body["error"])
        # to 空 → 400
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "1.0.0", "to": "",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(400, status, body)
        self.assertEqual([], self._migration_files())

    def test_write_migration_steps_vocabulary_gate(self):
        self._create()
        status, body = self.call(
            "write_migration",
            {"id": "mig.demo", "from": "1.0.0", "to": "2.0.0",
             "steps": [{"op": "zap"}]}, operator="inspector")
        self.assertEqual(400, status, body)
        self.assertEqual("validation", body["error_kind"])
        self.assertIn("迁移脚本未过词汇表校验", body["error"])
        self.assertEqual([], self._migration_files())

    def test_write_migration_unknown_definition_404(self):
        status, body = self.call(
            "write_migration",
            {"id": "nope.none", "from": "1.0.0", "to": "2.0.0",
             "steps": GOOD_STEPS}, operator="inspector")
        self.assertEqual(404, status, body)
        self.assertEqual("not_found", body["error_kind"])

    def test_rejected_writes_are_audited_too(self):
        # A19 可审计：拒绝同样留痕（审计不过滤成败）
        self._create()
        for payload in (
                {"id": "mig.demo", "from": "0.9.0", "to": "2.0.0",
                 "steps": GOOD_STEPS},  # from 漂移
                {"id": "mig.demo", "from": "1.0.0", "to": "2.0.0",
                 "steps": [{"op": "zap"}]}):  # 词汇表外
            status, _body = self.call("write_migration", payload)
            self.assertEqual(400, status)
        self.assertEqual(
            2, self.audit_kinds().count("write_migration"),
            "两次拒绝各留一条请求审计")
        self.assertEqual([], self._migration_files(), "全拒＝零落盘")

    def test_migration_trial_is_pure_no_store_write(self):
        # 回放试算纯函数：definitions/ 与审计零变化（落盘只走 write_migration 管线）
        self._create()
        files_before = sorted(
            os.path.join(base, name)
            for base, _dirs, names in os.walk(self.definitions_root)
            for name in names)
        audit_before = len(self.audit_records())
        result = migration.migration_trial(GOOD_STEPS, {"old_sig": 7})
        self.assertTrue(result["ok"])
        self.assertTrue(result["idempotent"])
        files_after = sorted(
            os.path.join(base, name)
            for base, _dirs, names in os.walk(self.definitions_root)
            for name in names)
        self.assertEqual(files_before, files_after, "试算零写盘")
        self.assertEqual(audit_before, len(self.audit_records()), "试算零审计")
        # 试算失败（校验/应用）同样零写盘零审计
        migration.migration_trial(None, {})
        migration.migration_trial(GOOD_STEPS, ["not-a-dict"])
        self.assertEqual(files_before, sorted(
            os.path.join(base, name)
            for base, _dirs, names in os.walk(self.definitions_root)
            for name in names))
        self.assertEqual(audit_before, len(self.audit_records()))


# ---------------------------------------------------------------------------
# ③ HTTP 路由（_StubHandler，同 tests/test_task8_inspector.py 口径）
# ---------------------------------------------------------------------------

class MigrationHttpRouteTests(LifecycleCase):
    """POST /api/definitions/{id}/migrations、/api/designer/migration-trial、
    designer 事件传输别名——同 definition_http 单一管线（无第二写者）。"""

    def api(self, method, path, payload=None):
        handler = _StubHandler(self.system, payload)
        run.WorkbenchHandler._api(handler, method, path)
        self.assertEqual(1, len(handler.responses), "单次 _api 调用单次应答")
        return handler.responses[0]

    def test_http_migrations_route_write_ok(self):
        status, body = self.api(
            "POST", "/api/definitions",
            {"definition": make_schema_definition(), "operator": "alice"})
        self.assertEqual(200, status, body)
        status, body = self.api(
            "POST", "/api/definitions/mig.demo/migrations",
            {"from": "1.0.0", "to": "2.0.0", "steps": GOOD_STEPS,
             "operator": "inspector"})
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"])
        self.assertEqual("write_migration", body["change"])
        self.assertEqual("2.0.0", body["version"])
        self.assertEqual("1.0.0__2.0.0.json", body["result"]["migration"])
        expected = os.path.join(
            self.definitions_root, "mig", "demo", "migrations",
            "1.0.0__2.0.0.json")
        self.assertTrue(os.path.isfile(expected), "HTTP 路由同管线落盘")
        # HTTP 路由负例同映射（400 validation）
        status, body = self.api(
            "POST", "/api/definitions/mig.demo/migrations",
            {"from": "0.9.0", "to": "2.0.0", "steps": GOOD_STEPS})
        self.assertEqual(400, status, body)

    def test_http_migration_trial_route_structured(self):
        # 回放试算路由：结构化应答（通过/幂等/前后对照），失败同样结构化不抛异常
        status, body = self.api(
            "POST", "/api/designer/migration-trial",
            {"steps": GOOD_STEPS, "snapshot": {"old_sig": 7}})
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"])
        self.assertTrue(body["idempotent"])
        self.assertEqual({"old_sig": 7}, body["before"])
        self.assertEqual({"level": 0, "signal": 7}, body["after"])
        self.assertEqual(body["after"], body["after_twice"])
        status, body = self.api(
            "POST", "/api/designer/migration-trial", {"steps": [{"op": "zap"}]})
        self.assertEqual(200, status, "结构化应答永不 5xx")
        self.assertFalse(body["ok"])
        self.assertEqual("validation", body["stage"])

    def test_designer_event_write_migration_alias(self):
        # 传输别名（同任务 4/8 口径）：designer 事件 kind=write_migration ≡ 直调
        status, body = self.api(
            "POST", "/api/definitions",
            {"definition": make_schema_definition(), "operator": "alice"})
        self.assertEqual(200, status, body)
        status, body = self.api(
            "POST", "/api/designer/event",
            {"kind": "write_migration", "operator": "inspector",
             "payload": {"id": "mig.demo", "from": "1.0.0", "to": "2.0.0",
                         "steps": GOOD_STEPS}})
        self.assertEqual(200, status, body)
        self.assertTrue(body["ok"])
        self.assertEqual("write_migration", body["change"])
        expected = os.path.join(
            self.definitions_root, "mig", "demo", "migrations",
            "1.0.0__2.0.0.json")
        self.assertTrue(os.path.isfile(expected), "别名同管线落盘")


# ---------------------------------------------------------------------------
# ④ 唯一写者口径（无第二写者）
# ---------------------------------------------------------------------------

class SoleWriterParityTests(unittest.TestCase):
    """write_migration 注册于双表且 run.py 无 store 直通调用（test_seven_layers 同源）。"""

    def test_kind_registered_in_both_tables(self):
        self.assertIn("write_migration", run.LIFECYCLE_ACTIONS,
                      "run.py LIFECYCLE_ACTIONS 注册（HTTP/事件路由层）")
        self.assertIn("write_migration", LIFECYCLE_KINDS,
                      "config.graph LIFECYCLE_KINDS 注册（请求 kind 组）")

    def test_run_source_has_no_direct_store_write(self):
        source = (ROOT / "run.py").read_text(encoding="utf-8")
        self.assertNotIn("definition_store.write_migration(", source,
                         "run.py 不得直通调用 store（唯一写者＝生命周期管线）")
        self.assertNotIn("store.write_migration(", source,
                         "run.py 不得持有 store 引用直写")
        # 入口经 System.definition_http（kind 派发）
        self.assertIn('elif action == "migrations":', source)


# ---------------------------------------------------------------------------
# ⑤ 静态锚点（index.html / ops.js / style.css）
# ---------------------------------------------------------------------------

class StaticAnchorTests(unittest.TestCase):
    """三栏标记/绑定链/样式块静态锚点（渲染与交互的 DOM 基座）。"""

    @classmethod
    def setUpClass(cls):
        cls.index = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        cls.ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "ui" / "style.css").read_text(encoding="utf-8")

    def test_index_dialog_three_columns_markup(self):
        # 三栏对话框骨架（MF-11：旧 schema → 迁移脚本 → 新 schema）
        self.assertIn('id="ds-mig-dialog" class="ds-dialog ds-dialog-wide hidden"',
                      self.index)
        self.assertIn('id="ds-mig-old"', self.index)   # 旧 schema（只读）
        self.assertIn('id="ds-mig-steps"', self.index)  # 迁移脚本
        self.assertIn('id="ds-mig-new"', self.index)   # 新 schema
        # 版本行（from 只读 → to 输入）＋快照样本行＋回放/应用按钮＋结果区
        self.assertIn('id="ds-mig-from"', self.index)
        self.assertIn('id="ds-mig-to"', self.index)
        self.assertIn('id="ds-mig-snap"', self.index)
        self.assertIn('data-ds-mig-act="replay"', self.index)
        self.assertIn('data-ds-mig-act="apply"', self.index)
        self.assertIn('id="ds-mig-result"', self.index)
        self.assertIn('data-ds-mig-close', self.index)
        self.assertEqual(3, self.index.count('data-ds-mig-json='),
                         "三 JSON 框实时校验标记（steps/schema/snap）")

    def test_ops_wizard_wiring_anchors(self):
        # 端点：回放试算（纯试算）＋迁移脚本写入（生命周期管线）＋记录推进 PATCH
        self.assertEqual(1, self.ops.count('"/api/designer/migration-trial"'),
                         "回放试算端点（doc D §3.4 回放测试按钮）")
        self.assertIn("/migrations", self.ops)
        # 状态块与四函数（开/关/回放/应用）
        self.assertEqual(1, self.ops.count("const DS_MIG = {"))
        self.assertEqual(1, self.ops.count("function dsMigOpen()"))
        self.assertEqual(1, self.ops.count("function dsMigClose()"))
        self.assertEqual(1, self.ops.count("async function dsMigReplay()"))
        self.assertEqual(1, self.ops.count("async function dsMigApply()"))
        # 记录横幅入口＋检查器委托（无画布 DSL 依赖的早期分支）
        self.assertEqual(1, self.ops.count('data-ds-insp-btn="mig-open"'))
        self.assertEqual(1, self.ops.count("迁移向导</button>"))
        # Esc 链（画布/顶栏焦点路径）＋容器 Esc（文本域聚焦路径）
        self.assertEqual(1, self.ops.count("|| DS_MIG.open) && key === \"Escape\""))
        # 实时标红（doc D :133）与预填文案
        self.assertIn("ds-mig-bad", self.ops)
        self.assertIn("JSON 语法错误", self.ops)
        self.assertIn("快照重放验证迁移幂等", self.ops)
        self.assertIn("幂等 ✓（两次应用结果一致）", self.ops)
        self.assertIn("⚠ 幂等失败（两次应用结果不一致）", self.ops)
        self.assertIn("前后对照", self.ops)
        self.assertIn("升主版本建议", self.ops)
        # 两步应用次序注释（迁移脚本先落库→PATCH 记录；反序残留更重）
        self.assertIn("迁移脚本已落库，推进记录版本", self.ops)

    def test_css_wizard_blocks(self):
        for selector in (".ds-dialog-wide", ".ds-mig-cols", ".ds-mig-col",
                         ".ds-mig-ver", ".ds-mig-snaprow", ".ds-mig-snap",
                         ".ds-mig-err", ".ds-mig-result", ".ds-insp-recbar-mig"):
            self.assertIn(selector + " {", self.css, "样式块缺失：%s" % selector)
        # 非法实时标红样式（红边/深红底）
        self.assertIn(".ds-mig-bad", self.css)
        # 错误行空态隐藏（:empty 优化）
        self.assertIn(".ds-mig-err:empty", self.css)


# ---------------------------------------------------------------------------
# ⑥ 无头验收（run.py 子进程＋Playwright Chromium）
# ---------------------------------------------------------------------------

def _http_json(url, payload=None, timeout=15, method=None):
    """轻量 JSON 请求（同任务 8 口径）：无 payload 且无 method 为 GET。"""
    if payload is None and method is None:
        request = urllib.request.Request(url, method="GET")
    else:
        request = urllib.request.Request(
            url,
            data=json.dumps(payload or {}, ensure_ascii=False).encode("utf-8"),
            method=(method or ("POST" if payload is not None else "GET")))
        request.add_header("Content-Type", "application/json; charset=utf-8")
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


class Task9HeadlessTests(unittest.TestCase):
    """迁移向导无头验收：三栏渲染预填 → 回放测试（幂等）→ 实时标红 → 应用迁移。"""

    @classmethod
    def setUpClass(cls):
        faulthandler.dump_traceback_later(600, exit=True)
        cls._log = tempfile.NamedTemporaryFile(
            prefix="task9_server_", suffix=".log", delete=False)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cls.port = probe.getsockname()[1]
        cls.base = "http://127.0.0.1:%d" % cls.port
        cls.server = subprocess.Popen(
            [sys.executable, "run.py", "--port", str(cls.port)],
            cwd=str(ROOT), stdout=cls._log, stderr=subprocess.STDOUT,
            env=dict(os.environ, PYTHONUTF8="1"))
        deadline = time.time() + 90
        while True:
            if cls.server.poll() is not None:
                raise AssertionError("服务进程提前退出：%s" % cls._read_log())
            try:
                _http_json(cls.base + "/api/graph", timeout=2)
                break
            except Exception:  # noqa: BLE001 —— 未就绪继续等
                if time.time() > deadline:
                    raise AssertionError("服务 90s 未就绪：%s" % cls._read_log())
                time.sleep(0.5)
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            cls._stop_server()
            raise AssertionError("playwright 缺失（pip install playwright）：%s" % exc)
        cls.pw = sync_playwright().start()
        try:
            cls.browser = cls.pw.chromium.launch()
        except Exception as exc:  # noqa: BLE001 —— 浏览器缺失给出安装指引
            cls._stop_server()
            raise AssertionError(
                "chromium 缺失（python -m playwright install chromium）：%s" % exc)

    @classmethod
    def tearDownClass(cls):
        faulthandler.cancel_dump_traceback_later()
        if getattr(cls, "browser", None):
            cls.browser.close()
        if getattr(cls, "pw", None):
            cls.pw.stop()
        cls._stop_server()
        if getattr(cls, "_log", None):
            cls._log.close()
            try:
                os.unlink(cls._log.name)
            except OSError:
                pass

    @classmethod
    def _stop_server(cls):
        server = getattr(cls, "server", None)
        if server is not None and server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)

    @classmethod
    def _read_log(cls):
        try:
            with open(cls._log.name, "rb") as handle:
                handle.seek(0, os.SEEK_END)
                size = handle.tell()
                handle.seek(max(0, size - 4000))
                return handle.read().decode("utf-8", "replace")
        except OSError:
            return ""

    # -- 播种与等待助手 -----------------------------------------------------

    def _seed_definition(self):
        """API 播种带 state 的真实记录（向导预填断言的基座）；已播种则复用。"""
        def_id = "mig.demo%d" % self.port  # 端口防撞（definitions/ 复跑残留）
        try:
            _http_json(self.base + "/api/definitions/" + def_id)
            return def_id  # 同进程复跑（Esc 用例先于主用例执行时已播种）
        except Exception:  # noqa: BLE001 —— 404 → 首次播种
            pass
        body = _http_json(
            self.base + "/api/definitions",
            {"definition": make_schema_definition(def_id=def_id),
             "operator": "seed"})
        self.assertTrue(body.get("ok"), body)
        self.assertEqual("1.0.0", body.get("version"))
        return def_id

    def _enter_design(self, page):
        page.click('#mode-bar [data-mode="design"]')
        page.wait_for_function(
            """() => {
                const el = document.getElementById("design-json");
                return !!el && (el.value || "").length > 10;
            }""", timeout=30000)

    def _open_record_and_wizard(self, page, def_id):
        """库面板定义行 → 记录模式 → 横幅「迁移向导」→ 三栏向导可见。"""
        page.wait_for_selector('.ds-lib-def[data-def-id="%s"]' % def_id,
                               timeout=30000)
        page.click('.ds-lib-def[data-def-id="%s"]' % def_id)
        page.wait_for_selector(".ds-insp-recbar", timeout=15000)
        page.wait_for_selector('[data-ds-insp-btn="mig-open"]', timeout=15000)
        page.click('[data-ds-insp-btn="mig-open"]')
        page.wait_for_selector("#ds-mig-dialog:not(.hidden)", timeout=15000)

    def _poll_record(self, def_id, version, timeout=20.0):
        deadline = time.time() + timeout
        last = {}
        while time.time() < deadline:
            last = _http_json(self.base + "/api/definitions/" + def_id)
            if last.get("version") == version:
                return last
            time.sleep(0.25)
        self.fail("定义 %s 未推进到版本 %s（末次 rev=%s version=%s）" % (
            def_id, version, last.get("rev"), last.get("version")))

    # -- 主用例：三栏预填 → 回放幂等 → 标红 → 应用迁移 ----------------------

    def test_wizard_three_columns_replay_and_apply(self):
        def_id = self._seed_definition()
        new_schema = {
            "type": "object",
            "properties": {"old_sig": {"type": "integer"},
                           "level": {"type": "integer"}},
            "required": ["old_sig"],
        }
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            self._open_record_and_wizard(page, def_id)

            # 三栏渲染预填（绑真实记录：doc D :36 state → 向导）
            self.assertEqual(def_id, page.eval_on_selector(
                "#ds-mig-id", "el => el.textContent"))
            self.assertEqual("1.0.0", page.eval_on_selector(
                "#ds-mig-from", "el => el.textContent"))
            self.assertEqual("2.0.0", page.input_value("#ds-mig-to"),
                             "to 预填升主版本建议（doc A11 破坏性变更口径）")
            old_schema_text = page.input_value("#ds-mig-old")
            self.assertIn("old_sig", old_schema_text, "旧 schema 栏回填 state.schema")
            self.assertTrue(page.eval_on_selector(
                "#ds-mig-old", "el => el.readOnly"), "旧 schema 栏只读")
            self.assertEqual("[]", page.input_value("#ds-mig-steps"),
                             "迁移脚本栏空起步")
            self.assertEqual(old_schema_text, page.input_value("#ds-mig-new"),
                             "新 schema 栏＝旧 schema 起编")
            self.assertFalse(page.eval_on_selector(
                "#ds-mig-new", "el => el.readOnly"), "新 schema 栏可编辑")
            self.assertIn('"old_sig": 7', page.input_value("#ds-mig-snap"),
                          "快照样本预填 state.sample")

            # 编写迁移脚本 → 回放测试（快照重放验证迁移幂等，checklist 69-70）
            steps = json.dumps(
                [{"op": "add_field", "field": "level", "value": 0}],
                ensure_ascii=False)
            page.fill("#ds-mig-steps", steps)
            page.click('[data-ds-mig-act="replay"]')
            page.wait_for_function(
                """() => {
                    const el = document.getElementById("ds-mig-result");
                    const text = el ? el.textContent : "";
                    return text.indexOf("回放通过") >= 0
                        && text.indexOf("幂等 ✓（两次应用结果一致）") >= 0
                        && text.indexOf("前后对照") >= 0
                        && text.indexOf('"level"') >= 0;
                }""", timeout=30000)
            result_text = page.eval_on_selector(
                "#ds-mig-result", "el => el.textContent")
            self.assertIn('"old_sig": 7', result_text, "前对照＝快照")
            self.assertIn('"level": 0', result_text, "后对照＝第一轮应用")

            # 非法新 schema 实时标红（doc D :133：非法立即标红）
            page.fill("#ds-mig-new", "{oops")
            page.wait_for_function(
                """() => document.getElementById("ds-mig-new")
                            .classList.contains("ds-mig-bad")
                    && document.querySelector('[data-ds-mig-err="schema"]')
                            .textContent.indexOf("JSON 语法错误") >= 0""",
                timeout=15000)
            # 修复为新 schema（旧 schema ＋ level 字段）
            page.fill("#ds-mig-new", json.dumps(new_schema, ensure_ascii=False))
            page.wait_for_function(
                """() => !document.getElementById("ds-mig-new")
                             .classList.contains("ds-mig-bad")""",
                timeout=15000)

            # 应用迁移：confirm 自动接受 → 迁移脚本落库＋记录推进（两步申报次序）
            page.once("dialog", lambda dialog: dialog.accept())
            page.click('[data-ds-mig-act="apply"]')
            page.wait_for_function(
                """() => document.getElementById("ds-mig-dialog")
                            .classList.contains("hidden")""",
                timeout=30000)
            # 记录重同步：身份页 version 回显 2.0.0（服务端强轮询兜底同口径）
            page.wait_for_function(
                """() => {
                    const el = document.querySelector("[data-ds-insp-rec='version']");
                    return !!el && el.value === "2.0.0";
                }""", timeout=30000)
            record = self._poll_record(def_id, "2.0.0")
            state = record["definition"]["state"]
            self.assertEqual(new_schema, state["schema"],
                             "新 schema 已写入 state.schema")
            self.assertEqual({"old_sig": 7}, state["sample"],
                             "state 兄弟键（sample）保留——顶层键合并语义")
        finally:
            page.close()

    def test_wizard_esc_closes(self):
        # Esc 关闭（文本域聚焦路径 → 容器 keydown；画布焦点路径走模块 Esc 链）
        def_id = self._seed_definition()
        page = self.browser.new_page()
        try:
            page.goto(self.base + "/")
            self._enter_design(page)
            self._open_record_and_wizard(page, def_id)
            page.focus("#ds-mig-steps")
            page.keyboard.press("Escape")
            page.wait_for_function(
                """() => document.getElementById("ds-mig-dialog")
                            .classList.contains("hidden")""",
                timeout=15000)
        finally:
            page.close()


if __name__ == "__main__":
    unittest.main()
