# -*- coding: utf-8 -*-
"""任务 10（P1-10 测试面板）：10.2 results.json 写回（RegistryBody）＋发布门禁输入。

两段式契约（tasks.md:118；doc C §5.2:206）：
- run_test_suites：只读跑八层测试套件（tester 体消费 run_tests Cmd 产出
  test.result）——零写盘零记录变更（tests/ 目录不创建，record 与盘上
  definition.json 逐字节不变）；
- apply_test_results：registry 体承接 test.result 写回——tests/
  results-<ms>.json＋tests/results.json 双写（稳定名供面板直读），
  record.testResults 回写，状态推进 Generated→Tested（套件失败留
  Generated），rev+1；
- 写回结果作发布门禁输入：GateBody 测试门禁读 testResults.passed 与
  状态（仅允许 Tested）；
- 多跳协议：run_tests Cmd → tester.test.result（meta.request 同源请求
  id）→ registry.definition.changed（请求-结果关联），审计三 kind 留痕。

写路径唯一经 sys.lifecycle（RegistryBody 唯一写者）；本文件直调
System.definition_http 与 DefinitionStore 两段 API（HTTP 路由面见
tests/test_definitions_api.py）。
"""

from __future__ import annotations

import json
import os
import unittest

from tests.test_lifecycle import LifecycleCase, make_definition

DEF_ID = "strategies.alpha"


class WritebackCase(LifecycleCase):
    """公共脚手架：tests/ 结果件清单读取（tests/ 随 _save 五子目录布局预建）。"""

    def _tests_dir(self):
        return os.path.join(
            self.definitions_root, "strategies", "alpha", "tests")

    def _results_files(self):
        """tests/ 目录下全部结果件（只读/拒绝断言以「无结果件」为准）。"""
        if not os.path.isdir(self._tests_dir()):
            return []
        return sorted(os.listdir(self._tests_dir()))

    def _stamped_files(self):
        return [
            name for name in self._results_files()
            if name.startswith("results-")
        ]


class TesterBodySplitTests(WritebackCase):
    """两段式：run_test_suites 只读跑 ＋ apply_test_results 写回（10.2）。"""

    def _pipeline_to_generated(self):
        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": DEF_ID})[0])
        self.assertEqual(200, self.call("generate", {"id": DEF_ID})[0])

    def test_run_test_suites_is_read_only(self):
        """只读段：结果可取但不落盘不碰记录（tests/ 不创建）。"""
        self._pipeline_to_generated()
        before = self.record()
        disk_path = os.path.join(
            self.definitions_root, "strategies", "alpha", "definition.json")
        with open(disk_path, encoding="utf-8") as handle:
            disk_before = handle.read()

        results = self.system.definition_store.run_test_suites(
            DEF_ID, operator="alice")

        self.assertTrue(results["passed"], results)
        self.assertEqual(7, results["counts"]["passed"])
        self.assertEqual(0, results["counts"]["failed"])
        self.assertEqual(
            ["contract", "snapshot", "property", "modules",
             "integration", "replay", "generation"],
            results["suitesRun"])
        # 零写：tests/ 无任何结果件（目录随 _save 预建，断结果件清单为空），
        # 记录与盘上定义逐字节不变
        self.assertEqual([], self._results_files())
        self.assertEqual(before, self.record())
        with open(disk_path, encoding="utf-8") as handle:
            self.assertEqual(disk_before, handle.read())

    def test_apply_test_results_double_writes_and_advances(self):
        """写回段：results-<ms>.json＋results.json 双写，记录回写推进 Tested。"""
        self._pipeline_to_generated()
        rev_before = self.rev()
        results = self.system.definition_store.run_test_suites(
            DEF_ID, operator="alice")

        record = self.system.definition_store.apply_test_results(
            DEF_ID, results, operator="alice")

        self.assertEqual("Tested", record["status"])
        self.assertEqual(rev_before + 1, self.rev())
        self.assertEqual(results["suites"], self.record()["testResults"]["suites"])
        self.assertTrue(self.record()["testResults"]["passed"])
        # 双写：稳定名 results.json（面板直读）＋唯一时间戳件 results-<ms>.json
        self.assertEqual(["results.json"], sorted(
            name for name in os.listdir(self._tests_dir())
            if not name.startswith("results-")))
        self.assertEqual(1, len(self._stamped_files()))
        with open(os.path.join(self._tests_dir(), "results.json"),
                  encoding="utf-8") as handle:
            stable = json.load(handle)
        self.assertEqual(
            self.record()["testResults"]["counts"], stable["counts"])
        with open(os.path.join(self._tests_dir(), self._stamped_files()[0]),
                  encoding="utf-8") as handle:
            stamped = json.load(handle)
        self.assertEqual(stable, stamped)

    def test_rerun_from_tested_appends_new_stamp(self):
        """Tested 态重跑：守卫放行（Generated/Tested），新时间戳件＋稳定名更新。"""
        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": DEF_ID})[0])
        self.assertEqual(200, self.call("generate", {"id": DEF_ID})[0])
        status, body = self.call("run_tests", {"id": DEF_ID})
        self.assertEqual(200, status, body)
        self.assertEqual("Tested", self.record()["status"])
        status, body = self.call("run_tests", {"id": DEF_ID})
        self.assertEqual(200, status, body)
        self.assertEqual("Tested", self.record()["status"])
        self.assertEqual(2, len(self._stamped_files()))
        with open(os.path.join(self._tests_dir(), "results.json"),
                  encoding="utf-8") as handle:
            self.assertTrue(json.load(handle)["passed"])


class RegistryWritebackHopTests(WritebackCase):
    """多跳协议：Cmd→tester→registry 写回 definition.changed（10.2）。"""

    def test_multi_hop_threads_request_id(self):
        """run_tests 三 kind 留痕且 definition.changed 经 meta.request 关联请求。"""
        status, body = self.create()
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": DEF_ID})[0])
        self.assertEqual(200, self.call("generate", {"id": DEF_ID})[0])
        status, body = self.call("run_tests", {"id": DEF_ID})
        self.assertEqual(200, status, body)
        self.assertEqual("Tested", self.record()["status"])

        rows = self.audit_records()
        by_kind = {}
        for row in rows:
            by_kind.setdefault(row["event"]["kind"], []).append(row["event"])
        self.assertIn("run_tests", by_kind)
        self.assertIn("test.result", by_kind)
        self.assertIn("definition.changed", by_kind)
        cmd = by_kind["run_tests"][0]
        result = by_kind["test.result"][0]
        changed = [
            event for event in by_kind["definition.changed"]
            if event["payload"].get("change") == "run_tests"
        ]
        self.assertEqual(1, len(changed))
        # 请求-结果关联：test.result 与 definition.changed 的 meta.request
        # 均指向 run_tests Cmd 事件 id（任务 4.5 关联协议）
        self.assertEqual(cmd["id"], (result["meta"] or {}).get("request"))
        self.assertEqual(cmd["id"], (changed[0]["meta"] or {}).get("request"))
        # 写回落盘（RegistryBody 承接，稳定名）
        self.assertTrue(os.path.isfile(os.path.join(
            self.definitions_root, "strategies", "alpha", "tests",
            "results.json")))

    def test_rejected_run_tests_leaves_no_write(self):
        """未 generate 先跑：tester 拒绝（409）不产生任何 tests/ 落盘。"""
        status, body = self.create()
        self.assertEqual(200, status, body)
        status, body = self.call("run_tests", {"id": DEF_ID})
        self.assertEqual(409, status)
        self.assertEqual("transition", body["error_kind"])
        self.assertEqual([], self._results_files())
        # 记录布局预置 testResults=None（任务 4）：拒绝路径保持 None 不写
        self.assertIsNone(self.record()["testResults"])


class GateInputTests(LifecycleCase):
    """写回结果作发布门禁输入（10.2：失败阻断发布）。"""

    def test_failed_results_block_publish_with_four_field_details(self):
        """套件失败：results.json 照写（passed False）→ 门禁拦发布＋H10 四项。"""
        status, body = self.create(make_definition(with_contract=False))
        self.assertEqual(200, status, body)
        self.assertEqual(200, self.call("validate", {"id": DEF_ID})[0])
        self.assertEqual(200, self.call("generate", {"id": DEF_ID})[0])
        status, body = self.call("run_tests", {"id": DEF_ID})
        self.assertEqual(200, status, body)
        # 写回成功（HTTP 200）但 passed False：状态留 Generated
        self.assertEqual("Generated", self.record()["status"])
        self.assertFalse(self.record()["testResults"]["passed"])
        results_path = os.path.join(
            self.definitions_root, "strategies", "alpha", "tests",
            "results.json")
        self.assertTrue(os.path.isfile(results_path))
        with open(results_path, encoding="utf-8") as handle:
            stable = json.load(handle)
        self.assertFalse(stable["passed"])
        # H10 失败详情四项：契约套件 failures 逐条 input/expected/actual/diff
        failures = stable["suites"]["contract"]["failures"]
        self.assertTrue(failures)
        self.assertEqual(
            {"input", "expected", "actual", "diff"},
            set(failures[0].keys()))
        # 门禁输入：publish 读 testResults.passed/状态 → 阻断
        status, body = self.call("publish", {"id": DEF_ID})
        self.assertEqual(409, status)
        reasons = " ".join(body["reasons"])
        self.assertIn("测试门禁", reasons)
        self.assertIn("仅允许 Tested", reasons)

    def test_passed_results_admit_publish(self):
        """全部通过：testResults.passed True＋状态 Tested → 门禁放行。"""
        record = self.run_pipeline()  # create→validate→generate→test→publish
        self.assertEqual("Published", record["status"])
        self.assertTrue(self.record()["testResults"]["passed"])


if __name__ == "__main__":
    unittest.main()
