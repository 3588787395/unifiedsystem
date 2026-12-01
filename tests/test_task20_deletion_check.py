# -*- coding: utf-8 -*-
"""任务 20（P2-21 删除检验，doc C §5.1:201/§7.4:320）机器验收探针（checklist 20.1）。

绑定文本（逐字）：
- spec.md:135（.trae/specs/close-audit-gaps-v3-6/spec.md）：
  `P2-21（Task 20）删除检验（doc C §5.1:201）；`
- tasks.md:153-154：`## Task 20｜P2-21 删除检验（doc C §5.1:201）` /
  `- [ ] 20.1 删定义→其余仍生成/运行。`（复选框勾选无关正则——lead 复核
  勾选后本探针零改动；T19 口径）
- checklist.md:96：`20.1 删定义→其余仍生成/运行（测试）。`
- doc C §5.1:201（docs/deepseek_txt_20261123_8c4c78.txt，文件第 201 行）：
  `删除检验      删除该定义，其他定义仍生成与测试         发布前`
- doc C §7.4:320（同文件第 320 行）：
  `删除检验                     删除任一定义，其他仍生成与测试`
- 覆盖矩阵 spec-review-round1.md:348：
  `| P2-21 删除检验 | Task 20 | ✅ | doc C §5.1:201 |`

验收面（五段）：
① 执行器（DefinitionStore.run_deletion_check）：真删真恢复零回归门——
  基线（其余未归档定义只读全套件＋锁产物 sha256 快照）→ delete_definition
  真软删 → 删后复测 → 逐 Y 比对（套件通过谱 {suite: passed} 前后一致＋
  锁哈希零漂移＋删后可读）→ finally restore_definition；Y 全程零写
  （记录逐键全等＝rev/status/CHANGELOG 零增量）；X 净 rev+2 恢复原态
  （CHANGELOG 诚实多两条 archive/restore）；报告 {id/deleted/restored/
  checked/passed/counts/error/version/status/rev}；空真（无其余定义
  checked 空 passed=True）；X 已归档拒（TransitionError，409）／缺失
  （DefinitionNotFound，404）；谱漂移/删后不可读→regression 如实记账
  （X 仍恢复——回归≠异常）；基线段抛出时 X 未动。
② 管线（registry 体 _deletion_check＋LIFECYCLE_ACTIONS 增项）：
  System 级 definition_http("deletion_check")——检验完成即 200 报告承
  passed（镜像 /test 状态约定）；审计流留痕（operator 入行）；拒绝沿域错
  映射（not_found 404/transition 409）。
③ 面板翻转（config/testing.py）：删除检验层 runnable=True、union_task=20
  保留交付出处；TEST_SUITES 七词汇零改——deletion 不入套件词汇表（无回归
  门非套件），未知套件仍拒（DefinitionValidationError）。
④ UI 接线（ops.js 只增；app.js/index.html/style.css 零改动——H25 口径）：
  一键跑同场第 8 行 POST /{id}/deletion-check＋「删除检验」行渲染（✓/✗
  沿套件口径；失败文案＝error 或「回归 M/N 项」；deletion 缺省跳行）。
⑤ 钩子收紧（hooks/verify_staged.py:131 预扫独立行判定）：含标记字面量但
  非独立行的文件不再误报（修复前必红——旧子串预扫误触 verify_artifact
  「缺少 // hash: 头行」拒提交）；真生成物（独立行标记）仍检出核验；
  手改产物仍拒（修复后过）；常量等价钉仍绿。
"""

from __future__ import annotations

import faulthandler
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

faulthandler.enable()

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.definition_store import (  # noqa: E402
    DefinitionStore,
    DefinitionNotFound,
    DefinitionValidationError,
    TransitionError,
)
from config.generate import GENERATED_MARK, generate_artifact  # noqa: E402
from config.testing import TEST_LAYERS, TEST_SUITES, test_layer_view  # noqa: E402
from tests.test_lifecycle import LifecycleCase, make_definition  # noqa: E402

SPEC_DIR = ROOT / ".trae" / "specs" / "close-audit-gaps-v3-6"
DOC_C = ROOT / "docs" / "deepseek_txt_20261123_8c4c78.txt"

# verify_staged.py 的 import 闭包（config.graph → bodies/engine/sdk/formulas/
# market）：钩子 e2e 临时仓库需带全这六目录才能 import 同一核验语义（T14 口径）。
CLOSURE_DIRS = ("config", "bodies", "engine", "sdk", "formulas", "market")

THREE = ("demo.alpha", "demo.bravo", "demo.charlie")


# ---- 钩子 e2e 用最小可挂载图（与 tests/test_task14_hooks._t14_dsl 同构） ----


def _stream(name, schema, capacity=8, semantics="Snapshot"):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _t20_dsl(name):
    """最小可挂载图（名字可变——改名即改产物，对应修复路径）。"""
    return {
        "version": "v1",
        "name": name,
        "streams": [
            _stream("s", ["demo.in"]),
            _stream("t", ["demo.mapped"]),
            _stream("ctl", ["ctrl.timer.register", "ctrl.graph.switch"], 32, "Command"),
            _stream("timer.ticks", ["timer.tick"], 64),
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
        ],
    }


class Task20BindingTextTests(unittest.TestCase):
    """⓪ 绑定文本：六处逐字＋20.1 勾选无关（lead 复核后勾选不改本探针）。"""

    def test_binding_texts(self):
        spec = (SPEC_DIR / "spec.md").read_text(encoding="utf-8")
        self.assertIn("P2-21（Task 20）删除检验（doc C §5.1:201）；", spec)
        tasks = (SPEC_DIR / "tasks.md").read_text(encoding="utf-8")
        self.assertIn("## Task 20｜P2-21 删除检验（doc C §5.1:201）", tasks)
        self.assertRegex(
            tasks, re.compile(r"- \[.\] 20\.1 删定义→其余仍生成/运行。"),
            "20.1 复选框勾选无关（lead 复核后勾选）")
        checklist = (SPEC_DIR / "checklist.md").read_text(encoding="utf-8")
        self.assertIn("20.1 删定义→其余仍生成/运行（测试）。", checklist)
        doc_c = DOC_C.read_text(encoding="utf-8")
        lines = doc_c.splitlines()
        # doc C §5.1:201（表行——列间空白用 \s+ 吸收，行位＝文件第 201 行）
        self.assertRegex(
            lines[200],
            re.compile(r"删除检验\s+删除该定义，其他定义仍生成与测试\s+发布前"),
            "doc C §5.1:201 表行漂移")
        # doc C §7.4:320（人工防错清单行，行位＝文件第 320 行）
        self.assertRegex(
            lines[319],
            re.compile(r"删除检验\s+删除任一定义，其他仍生成与测试"),
            "doc C §7.4:320 行漂移")
        matrix = (SPEC_DIR / "spec-review-round1.md").read_text(encoding="utf-8")
        self.assertIn("| P2-21 删除检验 | Task 20 | ✅ | doc C §5.1:201 |", matrix)


class DeletionCheckExecutorTests(unittest.TestCase):
    """① 执行器：真删真恢复＋零回归门＋Y 零写＋X 净 rev+2（裸 store 直调）。"""

    def _store(self):
        tmp = tempfile.TemporaryDirectory(prefix="task20_store_")
        self.addCleanup(tmp.cleanup)
        # artifacts_dir 必须显式指到临时目录：裸 store 缺省 "artifacts" 相对
        # CWD——生成产物会写进真仓库 artifacts/（污染＋非确定性）。
        return DefinitionStore(
            os.path.join(tmp.name, "definitions"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"))

    def _pipeline(self, store, def_id):
        store.create_definition(make_definition(def_id=def_id), operator="alice")
        store.validate_definition(def_id, operator="alice")
        store.generate_artifacts(def_id, operator="alice")

    def _three(self):
        store = self._store()
        for def_id in THREE:
            self._pipeline(store, def_id)
        return store

    def _changelog(self, store, def_id):
        namespace, name = def_id.rsplit(".", 1)
        path = os.path.join(store.root, namespace, name, "CHANGELOG.md")
        with open(path, "rb") as handle:
            return handle.read()

    def test_three_definitions_zero_regression(self):
        """≥3 定义删中间：其余哈希逐字节同＋套件绿＋Y 零写＋X 恢复 rev+2＋报告形状。"""
        store = self._three()
        before = {d: store.get(d) for d in THREE}
        # 生成产物锁存在（三定义皆有）
        for def_id in THREE:
            self.assertTrue(before[def_id]["artifacts"]["targets"])
        changelog_before = {d: self._changelog(store, d) for d in THREE}
        report = store.run_deletion_check("demo.bravo", operator="carol")
        # 报告形状（lead 要求七键＋执行面增补 version/status/rev 三键）
        self.assertEqual("demo.bravo", report["id"])
        self.assertTrue(report["deleted"])
        self.assertTrue(report["restored"])
        self.assertTrue(report["passed"])
        self.assertEqual("", report["error"])
        self.assertEqual({"checked": 2, "regressed": 0}, report["counts"])
        self.assertEqual(set(("demo.alpha", "demo.charlie")), set(report["checked"]))
        # 逐 Y：基线＝删后（谱等＋锁哈希清单等＋全绿）；ms/ranAt 逐次不同不比
        for other in ("demo.alpha", "demo.charlie"):
            entry = report["checked"][other]
            self.assertFalse(entry["regression"])
            self.assertTrue(entry["baseline"]["passed"])
            self.assertTrue(entry["after"]["passed"])
            self.assertEqual(set(TEST_SUITES), set(entry["baseline"]["suites"]))
            self.assertEqual(set(TEST_SUITES), set(entry["after"]["suites"]))
            spectrum = {
                suite: item["passed"]
                for suite, item in entry["baseline"]["suites"].items()}
            spectrum_after = {
                suite: item["passed"]
                for suite, item in entry["after"]["suites"].items()}
            self.assertEqual(spectrum, spectrum_after, "Y 套件通过谱前后一致")
            self.assertTrue(all(spectrum.values()), "七套件全绿")
        # X 恢复原态：rev+2、状态回 Generated、版本同、产物锁零漂移
        after_bravo = store.get("demo.bravo")
        self.assertEqual(int(before["demo.bravo"]["rev"]) + 2, int(after_bravo["rev"]))
        self.assertEqual(before["demo.bravo"]["status"], after_bravo["status"])
        self.assertEqual("Generated", after_bravo["status"])
        self.assertEqual(before["demo.bravo"]["version"], after_bravo["version"])
        self.assertEqual(
            before["demo.bravo"]["artifacts"]["targets"],
            after_bravo["artifacts"]["targets"])
        # 报告增补键＝X 恢复后真值（浏览器镜像保真）
        self.assertEqual(after_bravo["version"], report["version"])
        self.assertEqual(after_bravo["status"], report["status"])
        self.assertEqual(int(after_bravo["rev"]), int(report["rev"]))
        # X 诚实成本：CHANGELOG 恰多两条真实记录（archive/restore）
        changelog_after = self._changelog(store, "demo.bravo").decode("utf-8")
        self.assertIn("action=archive_definition", changelog_after)
        self.assertIn("action=restore_definition", changelog_after)
        # Y 全程零写：记录逐键全等（rev/status/时间戳/落盘全不动——文件未重写）
        self.assertEqual(before["demo.alpha"], store.get("demo.alpha"))
        self.assertEqual(before["demo.charlie"], store.get("demo.charlie"))
        # Y 零审计增量：CHANGELOG 字节全等
        for other in ("demo.alpha", "demo.charlie"):
            self.assertEqual(changelog_before[other], self._changelog(store, other))

    def test_vacuous_single_definition_passes(self):
        """空真：单定义库删 X → checked 空、passed=True（无其他定义即无回归）。"""
        store = self._store()
        self._pipeline(store, "demo.solo")
        before_rev = int(store.get("demo.solo")["rev"])
        report = store.run_deletion_check("demo.solo", operator="carol")
        self.assertTrue(report["deleted"])
        self.assertTrue(report["restored"])
        self.assertEqual({}, report["checked"])
        self.assertEqual({"checked": 0, "regressed": 0}, report["counts"])
        self.assertTrue(report["passed"], "空真：无其余定义即无回归")
        self.assertEqual("Generated", report["status"])
        self.assertEqual(before_rev + 2, int(report["rev"]))
        self.assertEqual("Generated", store.get("demo.solo")["status"])

    def test_archived_rejected_before_baseline(self):
        """X 已归档拒（重复删除）——先于基线段拒绝，X 不动、Y 不触。"""
        store = self._three()
        expected = int(store.get("demo.bravo")["rev"])
        store.delete_definition("demo.bravo", expected, operator="alice")
        y_before = {d: store.get(d) for d in ("demo.alpha", "demo.charlie")}
        with self.assertRaises(TransitionError):
            store.run_deletion_check("demo.bravo", operator="carol")
        self.assertEqual("Archived", store.get("demo.bravo")["status"])
        self.assertEqual(y_before["demo.alpha"], store.get("demo.alpha"))
        self.assertEqual(y_before["demo.charlie"], store.get("demo.charlie"))

    def test_unknown_id_raises_not_found(self):
        store = self._three()
        with self.assertRaises(DefinitionNotFound):
            store.run_deletion_check("demo.ghost", operator="carol")

    def test_spectrum_shift_detected_and_x_still_restored(self):
        """谱漂移→regression 如实记账（回归≠异常：X 仍恢复，finally 路径）。"""
        store = self._three()
        calls = {}
        real = store._run_suites

        def fake_run_suites(record, suites):
            result = real(record, suites)
            key = record["id"]
            calls[key] = calls.get(key, 0) + 1
            if key == "demo.alpha" and calls[key] > 1:  # 删后第二次：谱翻失败
                result["suites"]["contract"]["passed"] = False
                result["passed"] = False
            return result

        store._run_suites = fake_run_suites  # 实例接缝：临时 store 生命周期内
        before_rev = int(store.get("demo.bravo")["rev"])
        report = store.run_deletion_check("demo.bravo", operator="carol")
        self.assertTrue(report["deleted"])
        self.assertTrue(report["restored"])
        self.assertFalse(report["passed"])
        self.assertEqual({"checked": 2, "regressed": 1}, report["counts"])
        self.assertTrue(report["checked"]["demo.alpha"]["regression"])
        self.assertFalse(report["checked"]["demo.charlie"]["regression"])
        self.assertEqual("", report["error"], "恢复成功：error 留空")
        # 回归不阻断恢复（X 仍回原态）
        self.assertEqual(before_rev + 2, int(store.get("demo.bravo")["rev"]))
        self.assertEqual("Generated", store.get("demo.bravo")["status"])

    def test_after_missing_counts_as_regression(self):
        """删后 Y 不可读 → after=None 如实记回归（不误报为通过）。"""
        store = self._three()
        state = {}
        real_load = store._load
        real_delete = store.delete_definition

        def fake_delete(def_id, expected_version, operator=""):
            record = real_delete(def_id, expected_version, operator=operator)
            state["deleted"] = True
            return record

        def fake_load(def_id):
            if state.get("deleted") and def_id == "demo.alpha":
                raise DefinitionNotFound("模拟删后不可读：%s" % def_id)
            return real_load(def_id)

        store.delete_definition = fake_delete
        store._load = fake_load
        report = store.run_deletion_check("demo.bravo", operator="carol")
        self.assertFalse(report["passed"])
        entry = report["checked"]["demo.alpha"]
        self.assertTrue(entry["regression"])
        self.assertIsNone(entry["after"])
        self.assertTrue(report["restored"])
        self.assertEqual("Generated", store.get("demo.bravo")["status"])


class DeletionCheckRouteTests(LifecycleCase):
    """② 管线路由：definition_http("deletion_check")——200 报告承 passed（镜像 /test）。"""

    def _make_three_generated(self):
        for def_id in THREE:
            status, body = self.create(make_definition(def_id=def_id))
            self.assertEqual(200, status, body)
            for kind in ("validate", "generate"):
                status, body = self.call(kind, {"id": def_id})
                self.assertEqual(200, status, body)

    def test_route_deletion_check_report(self):
        """三定义 System 级全流程：检验完成 200，报告承 passed，X 恢复 Y 零写。"""
        self._make_three_generated()
        before = {d: self.record(d) for d in THREE}
        status, body = self.call("deletion_check", {"id": "demo.bravo"}, operator="carol")
        self.assertEqual(200, status, body)
        self.assertEqual("deletion_check", body["change"])
        self.assertTrue(body["ok"])
        report = body["result"]
        self.assertTrue(report["deleted"])
        self.assertTrue(report["restored"])
        self.assertTrue(report["passed"])
        self.assertEqual({"checked": 2, "regressed": 0}, report["counts"])
        self.assertEqual("", report["error"])
        # X 恢复：状态/版本同、rev+2（管道经 run_deletion_check 同一执行器）
        after = self.record("demo.bravo")
        self.assertEqual(before["demo.bravo"]["status"], after["status"])
        self.assertEqual(before["demo.bravo"]["version"], after["version"])
        self.assertEqual(int(before["demo.bravo"]["rev"]) + 2, int(after["rev"]))
        # Y 零写（管道外直读逐键一致）
        self.assertEqual(before["demo.alpha"], self.record("demo.alpha"))
        self.assertEqual(before["demo.charlie"], self.record("demo.charlie"))
        # 审计流留痕：deletion_check 行携带 operator（管道级真事件）
        row = next(
            r for r in self.audit_records()
            if r["event"]["kind"] == "deletion_check")
        self.assertIn("carol", json.dumps(row, ensure_ascii=False))
        self.assertIn("deletion_check", self.audit_kinds())

    def test_route_vacuous_single_definition(self):
        self.assertEqual(200, self.create(make_definition(def_id="demo.solo"))[0])
        for kind in ("validate", "generate"):
            status, body = self.call(kind, {"id": "demo.solo"})
            self.assertEqual(200, status, body)
        status, body = self.call("deletion_check", {"id": "demo.solo"})
        self.assertEqual(200, status, body)
        self.assertTrue(body["result"]["passed"])
        self.assertEqual({}, body["result"]["checked"])

    def test_route_unknown_id_404(self):
        self._make_three_generated()
        status, body = self.call("deletion_check", {"id": "demo.ghost"})
        self.assertEqual(404, status)
        self.assertFalse(body["ok"])
        self.assertEqual("not_found", body["error_kind"])

    def test_route_archived_x_409(self):
        """X 已归档 → 重复删除拒绝（TransitionError → 409）。"""
        self._make_three_generated()
        status, body = self.call("archive_definition", {
            "id": "demo.bravo", "expectedVersion": self.rev("demo.bravo")})
        self.assertEqual(200, status, body)
        status, body = self.call("deletion_check", {"id": "demo.bravo"})
        self.assertEqual(409, status)
        self.assertFalse(body["ok"])
        self.assertEqual("transition", body["error_kind"])
        self.assertIn("重复删除", body["error"])

    def test_panel_view_flip_through_system(self):
        """③ 面板翻转（System.test_panel 同口径）：第 8 层可跑＋union_task=20。"""
        self.assertEqual(200, self.create()[0])
        panel = self.system.test_panel()
        deletion = panel["layers"][7]
        self.assertEqual("deletion", deletion["id"])
        self.assertTrue(deletion["runnable"], "任务 20 翻转：删除检验层可跑")
        self.assertEqual(20, deletion["union_task"])


class PanelFlipAndVocabTests(unittest.TestCase):
    """③ 面板翻转＋词汇表守卫（config.testing；不动 TEST_SUITES 七词汇）。"""

    def test_deletion_layer_flipped_runnable_union_task_kept(self):
        deletion = TEST_LAYERS[7]
        self.assertEqual("deletion", deletion["id"])
        self.assertEqual("删除检验", deletion["name"])
        self.assertTrue(deletion["runnable"], "任务 20 交付执行面翻转")
        self.assertEqual(20, deletion["union_task"], "交付出处保留机器可读")
        view = test_layer_view()[7]
        self.assertTrue(view["runnable"])
        self.assertEqual(20, view["union_task"])

    def test_suites_vocab_unchanged_and_deletion_excluded(self):
        self.assertEqual(7, len(TEST_SUITES))
        self.assertNotIn("deletion", TEST_SUITES, "删除检验非套件（无回归门不入词汇表）")
        self.assertEqual(
            ("contract", "snapshot", "property", "modules",
             "integration", "replay", "generation"),
            tuple(TEST_SUITES))

    def test_unknown_suite_still_rejected(self):
        """未知套件（含假 "deletion"）仍拒——词汇表闭合面不因任务 20 松动。"""
        tmp = tempfile.TemporaryDirectory(prefix="task20_vocab_")
        self.addCleanup(tmp.cleanup)
        store = DefinitionStore(
            os.path.join(tmp.name, "definitions"),
            artifacts_dir=os.path.join(tmp.name, "artifacts"))
        store.create_definition(make_definition(), operator="alice")
        store.validate_definition("strategies.alpha", operator="alice")
        store.generate_artifacts("strategies.alpha", operator="alice")
        with self.assertRaises(DefinitionValidationError):
            store.run_test_suites("strategies.alpha", suites=["deletion"])


class WiringPinningTests(unittest.TestCase):
    """④ 源码钉：执行面接线五文件逐串钉（store/registry/run/testing/ops）。"""

    def test_executor_and_handler_pins(self):
        store_src = (ROOT / "config" / "definition_store.py").read_text(encoding="utf-8")
        self.assertIn(
            'def run_deletion_check(self, def_id, operator="") -> dict:',
            store_src)
        self.assertIn(
            "def _locked_hashes(record) -> dict:", store_src)
        reg = (ROOT / "bodies" / "registry.py").read_text(encoding="utf-8")
        self.assertIn("def _deletion_check(self, payload, operator):", reg)
        self.assertIn('"deletion_check": _deletion_check,', reg)

    def test_run_route_pins(self):
        src = (ROOT / "run.py").read_text(encoding="utf-8")
        self.assertIn('        "deletion_check",\n', src)  # LIFECYCLE_ACTIONS 增项
        self.assertIn('elif action == "deletion-check":', src)
        self.assertIn('"deletion_check",\n                {"id": def_id},', src)
        self.assertIn("POST   /{id}/deletion-check", src)  # 文档串表行
        # 面板文档串同步（task 20 交付执行面口径）
        self.assertIn("执行走 POST /api/definitions/{id}/deletion-check", src)

    def test_testing_layer_flip_pins(self):
        src = (ROOT / "config" / "testing.py").read_text(encoding="utf-8")
        self.assertIn(
            '{"id": "deletion", "name": "删除检验", "runnable": True, "union_task": 20,',
            src)
        self.assertNotIn('"runnable": False', src, "翻转后无 False 残留")

    def test_ops_ui_pins(self):
        """ops.js 一键跑同场第 8 行＋渲染行逐串钉（app.js/index.html 零改动口径）。"""
        ops = (ROOT / "ui" / "ops.js").read_text(encoding="utf-8")
        # 一键跑：/test 后同场 POST /{id}/deletion-check（同 operator）
        self.assertIn('"/deletion-check", { operator: "tester" });', ops)
        self.assertIn(
            "deletion = (del && del.result) ? del.result : null;", ops)
        self.assertIn(
            "deletion = { passed: false, error: String((delErr && delErr.message) || delErr) };",
            ops)
        # 渲染签名扩 deletion 参＋调用点
        self.assertIn(
            "function dsTestRenderResults(results, deletion) {", ops)
        self.assertIn(
            "dsTestRenderResults(record ? record.testResults : null, deletion);", ops)
        # 第 8 行「删除检验」✓/✗ 渲染（沿套件口径）
        self.assertIn('(deletion.passed ? "✓ " : "✗ ") + "删除检验"', ops)
        self.assertIn('deletion.passed ? " ok" : " bad"', ops)
        # 失败文案：error 优先，否则「回归 M/N 项」
        self.assertIn(
            '("回归 " + num(delCounts.regressed, 0) + "/" + num(delCounts.checked, 0) + " 项")',
            ops)
        # deletion 缺省跳行（旧调用点不渲染假数据）
        self.assertIn("dsTestRenderResults(null);", ops)


class HookPrescanTighteningTests(unittest.TestCase):
    """⑤ 钩子收紧（不依赖 git）：独立行判定钉＋常量等价钉仍绿。"""

    @staticmethod
    def _load_hook():
        spec = importlib.util.spec_from_file_location(
            "t20_verify_staged", str(ROOT / "hooks" / "verify_staged.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_fallback_mark_equals_generated_mark(self):
        module = self._load_hook()
        self.assertEqual(GENERATED_MARK, module.FALLBACK_MARK)

    def test_prescan_is_standalone_line_not_substring(self):
        """预扫独立行判定逐串钉；旧子串预扫形态不得残留（修复回归负例）。"""
        src = (ROOT / "hooks" / "verify_staged.py").read_text(encoding="utf-8")
        self.assertIn(
            "any(line == FALLBACK_MARK for line in text.splitlines())", src)
        self.assertNotIn("FALLBACK_MARK in text:", src, "旧子串预扫不得残留")


@unittest.skipUnless(shutil.which("git"), "本机无 git，跳过钩子 e2e 测试")
class HookTighteningE2ETests(unittest.TestCase):
    """⑤ 钩子收紧 e2e（真实 git 仓库＋真实安装钩子＋真实 import 闭包）。

    修复回归负例正控：含标记字面量但非独立行的文件 → 预扫不触发 → 提交
    通过「不含生成物标记」（旧子串预扫会误触 verify_artifact「缺少 // hash:
    头行」拒提交——修复前必红）；真生成物（独立行标记）仍检出核验；
    手改产物仍拒（改定义重新生成后过——doc C §7.4:308 修复语义）。
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="t20_hooks_")
        cls.repo = Path(cls._tmp.name) / "repo"
        cls.repo.mkdir()
        cls._git("init")
        cls._git("config", "user.email", "t20@example.com")
        cls._git("config", "user.name", "t20")
        for dirname in CLOSURE_DIRS:
            shutil.copytree(
                ROOT / dirname, cls.repo / dirname,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "install.py")],
            cwd=str(cls.repo), capture_output=True)
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
        assert (cls.repo / ".git" / "hooks" / "pre-commit").is_file()
        assert (cls.repo / ".git" / "hooks" / "verify_staged.py").is_file()

    @classmethod
    def tearDownClass(cls):
        # Windows WinError 145 加固（T19 先例）：git 子进程句柄延迟释放重试 3 次，
        # 仍失败则 rmtree ignore_errors 兜底（临时目录不阻碍进程退出）。
        for _ in range(3):
            try:
                cls._tmp.cleanup()
                return
            except OSError:
                time.sleep(0.5)
        shutil.rmtree(cls.repo.parent, ignore_errors=True)

    @classmethod
    def _git(cls, *args):
        proc = subprocess.run(
            ["git"] + list(args), cwd=str(cls.repo), capture_output=True)
        return (
            proc.returncode,
            proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"),
        )

    def _commit(self, names, message):
        for name in names:
            self._git("add", "--", name)
        return self._git("commit", "-m", message)

    def _write(self, name, text):
        (self.repo / name).write_bytes(text.encode("utf-8"))

    def test_01_literal_not_standalone_passes(self):
        """收紧正例（修复回归负例）：标记字面量非独立行 → 免检通过。"""
        self._write("literal_holder.py", 'MARK = "%s"\n' % GENERATED_MARK)
        rc, out, err = self._commit(["literal_holder.py"], "literal not standalone")
        self.assertEqual(0, rc, err)
        self.assertIn("不含生成物标记", err)

    def test_02_real_artifact_standalone_detected_and_verified(self):
        """真生成物（首行独立标记）→ 检出并核验通过（收紧不放松）。"""
        art = generate_artifact(_t20_dsl("T20real"), "library")
        # library 产物头经 python 三引号包裹（T14 口径）——标记非首行但为独立行
        # （独立行判定＝预扫检出前提，verify_artifact 头行语义同源）。
        self.assertTrue(
            any(line == GENERATED_MARK for line in art["text"].splitlines()),
            "真生成物含独立行标记（预扫检出前提）")
        self._write("gen_t20_real.py", art["text"])
        rc, out, err = self._commit(["gen_t20_real.py"], "real artifact")
        self.assertEqual(0, rc, err)
        self.assertIn("生成物核验通过：1 个标记文件", err)

    def test_03_tampered_artifact_rejected_then_regen_passes(self):
        """手改产物 → 拒绝（路径＋摘要原因＋修复提示）；重新生成 → 通过。"""
        art = generate_artifact(_t20_dsl("T20tamper"), "docs")
        self._write("gen_t20_docs.md", art["text"])
        rc, out, err = self._commit(["gen_t20_docs.md"], "clean docs")
        self.assertEqual(0, rc, err)
        tampered = art["text"] + "手改测试\n"
        self._write("gen_t20_docs.md", tampered)
        rc, out, err = self._commit(["gen_t20_docs.md"], "tampered docs")
        self.assertNotEqual(0, rc)
        self.assertIn("拒绝提交", err)
        self.assertIn("检测到手改的生成物", err)
        self.assertIn("gen_t20_docs.md", err)
        self.assertIn("与头后内容摘要不一致", err)
        self.assertIn("重新生成", err)
        regen = generate_artifact(_t20_dsl("T20tamper2"), "docs")
        self._write("gen_t20_docs.md", regen["text"])
        rc, out, err = self._commit(["gen_t20_docs.md"], "regen docs")
        self.assertEqual(0, rc, err)


if __name__ == "__main__":
    unittest.main()
