# -*- coding: utf-8 -*-
"""任务 4（P0-6 生命周期）：七层存储路径表（doc C §3.3 / tasks.md 4.6）回归。

七层（definitions/ 唯一写者 DefinitionStore；审计层 audit.jsonl 唯一写者
AuditBody）：
  1 记录层   definitions/<ns>/<name>/definition.json
  2 版本层   definitions/<ns>/<name>/versions/<rev>-<version>.json
  3 状态层   definitions/<ns>/<name>/state.schema.json
  4 测试层   definitions/<ns>/<name>/tests/results-*.json
  5 发布层   definitions/<ns>/<name>/releases/<version>.json
  6 迁移层   definitions/<ns>/<name>/migrations/<from>__<to>.json
  7 审计层   artifacts/audit.jsonl（追加式 JSONL）
  ＋ 索引     definitions/index.json（registry 镜像，损坏自愈重建）
  ＋ 产物层   artifacts/<name>/<version>/<target>/（config.generate 落盘）

另覆盖旧设计库迁移（任务 4.6）：artifacts/designs/<N>.json → 发布层迁入
（幂等、遗留文件不动、回滚可取回、迁入后续版延续同一版本序列），以及
「无第二写者」源码级断言（run.py 不直呼 DefinitionStore 写方法）。
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
import unittest

import run
from config.designer import _design_digest  # 摘要口径单一实现（store 同源依赖）
from tests.test_lifecycle import make_definition


class SevenLayerCase(unittest.TestCase):
    """公共脚手架：临时目录 System。"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="task4_layers_")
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

    def call(self, kind, payload=None, operator="alice"):
        return self.system.definition_http(kind, payload or {}, operator=operator)

    def record_dir(self, def_id="strategies.alpha"):
        parts = def_id.rsplit(".", 1)
        return os.path.join(self.definitions_root, parts[0], parts[1])

    def write_legacy_design(self, number, name, note=""):
        """写入遗留 artifacts/designs/<N>.json（真实 digest——rollback 会重算校验）。"""
        legacy_dir = os.path.join(self.artifacts_dir, "designs")
        os.makedirs(legacy_dir, exist_ok=True)
        dsl = {"name": name, "bodies": [], "streams": [],
               "note": note or "legacy-%d" % number}
        manifest = {
            "version": str(number),
            "created": "2026-01-0%dT00:00:00" % number,
            "digest": _design_digest(dsl),
            "parent": "",
            "note": note or "legacy-%d" % number,
            "operator": "legacy",
        }
        with open(os.path.join(legacy_dir, "%d.json" % number), "w",
                  encoding="utf-8") as handle:
            json.dump({"dsl": dsl, "manifest": manifest}, handle,
                      ensure_ascii=False, sort_keys=True)
        return dsl, manifest


class SevenLayerPathTests(SevenLayerCase):
    """全流程后逐层断言路径与内容（4.6 路径表）。"""

    def test_seven_layer_paths_after_full_lifecycle(self):
        # 全流程：create→validate→generate→test→publish ＋ 迁移脚本
        self.assertEqual(200, self.call(
            "create_definition", {"definition": make_definition()})[0])
        for step in ("validate", "generate", "run_tests"):
            self.assertEqual(200, self.call(step, {"id": "strategies.alpha"})[0])
        self.system.definition_store.write_migration(
            "strategies.alpha", "1.0.0", "2.0.0", operator="alice")
        self.assertEqual(200, self.call("publish", {"id": "strategies.alpha"})[0])

        rdir = self.record_dir()
        # 1 记录层
        definition_path = os.path.join(rdir, "definition.json")
        self.assertTrue(os.path.isfile(definition_path), "记录层 definition.json")
        with open(definition_path, encoding="utf-8") as handle:
            record = json.load(handle)
        self.assertEqual("Published", record["status"])
        # 索引
        index_path = os.path.join(self.definitions_root, "index.json")
        self.assertTrue(os.path.isfile(index_path), "索引 index.json")
        with open(index_path, encoding="utf-8") as handle:
            index = json.load(handle)
        self.assertEqual(1, index["count"])
        self.assertIn("strategies.alpha", index["records"])
        # 2 版本层：每次保存落 <rev>-<version>.json
        versions = sorted(os.listdir(os.path.join(rdir, "versions")))
        self.assertEqual(
            ["1-1.0.0", "2-1.0.0", "3-1.0.0", "4-1.0.0", "5-1.0.0"],
            [name[:-5] for name in versions],
            "版本层逐 rev 落盘",
        )
        # 3 状态层
        self.assertTrue(os.path.isfile(os.path.join(rdir, "state.schema.json")))
        # 4 测试层
        tests = os.listdir(os.path.join(rdir, "tests"))
        results = [name for name in tests if name.startswith("results-")]
        self.assertEqual(1, len(results), "测试层 results-*.json")
        with open(os.path.join(rdir, "tests", results[0]), encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertTrue(payload["passed"])
        # 5 发布层
        self.assertTrue(os.path.isfile(
            os.path.join(rdir, "releases", "1.0.0.json")), "发布层 releases/")
        # 6 迁移层
        self.assertTrue(os.path.isfile(
            os.path.join(rdir, "migrations", "1.0.0__2.0.0.json")), "迁移层")
        # 7 审计层（追加式 JSONL，非空）
        self.assertTrue(os.path.isfile(self.audit_path), "审计层 audit.jsonl")
        with open(self.audit_path, encoding="utf-8") as handle:
            lines = [line for line in handle if line.strip()]
        self.assertTrue(lines)
        # 产物层：锁定 baseDir 在注入的 artifacts_dir 下且树存在
        base_dir = record["artifacts"]["baseDir"]
        self.assertTrue(base_dir.startswith(self.artifacts_dir))
        self.assertTrue(os.path.isdir(base_dir), "产物层目录树")
        headless = os.path.join(base_dir, "headless-script", "headless.py")
        self.assertTrue(os.path.isfile(headless), "产物层 headless.py")
        self.assertTrue(os.path.isfile(os.path.join(base_dir, "manifest.json")))
        # CHANGELOG 逐动作追加
        with open(os.path.join(rdir, "CHANGELOG.md"), encoding="utf-8") as handle:
            changelog = [line for line in handle if line.strip()]
        self.assertEqual(5, len(changelog), "五次保存五行 CHANGELOG")

    def test_index_self_heals_after_corruption(self):
        self.assertEqual(200, self.call(
            "create_definition", {"definition": make_definition()})[0])
        index_path = os.path.join(self.definitions_root, "index.json")
        with open(index_path, "w", encoding="utf-8") as handle:
            handle.write("{corrupted")
        index = self.system.definition_index()
        self.assertEqual(1, index["count"], "索引损坏自愈重建")
        self.assertEqual("strategies.alpha", index["records"][0]["id"])


class LegacyDesignsMigrationTests(SevenLayerCase):
    """旧 artifacts/designs/*.json → 定义库发布层迁移（4.6）。"""

    def test_migrate_legacy_designs_idempotent_and_recoverable(self):
        dsl1, manifest1 = self.write_legacy_design(1, "legacy-design")
        dsl2, manifest2 = self.write_legacy_design(2, "legacy-design")

        result = self.system.bootstrap_lifecycle()
        self.assertTrue(result["ok"])
        migrated = result["result"]
        self.assertEqual(2, migrated["imported"], "两个旧版本迁入")
        self.assertEqual(0, migrated["skipped"])

        # 发布层迁入：definitions/designs/legacy-design/releases/<N>.json
        releases = os.path.join(self.record_dir("designs.legacy-design"), "releases")
        self.assertTrue(os.path.isfile(os.path.join(releases, "1.json")))
        self.assertTrue(os.path.isfile(os.path.join(releases, "2.json")))
        with open(os.path.join(releases, "2.json"), encoding="utf-8") as handle:
            payload = json.load(handle)
        self.assertEqual(manifest2["digest"], payload["manifest"]["digest"])
        self.assertEqual(dsl2, payload["dsl"], "同形迁入（dsl 原样）")

        # 设计清单：manifest 升序（ui/ops.js 口径）
        designs = self.system.list_designs_library()
        self.assertEqual(
            [manifest1["digest"], manifest2["digest"]],
            [item["digest"] for item in designs],
        )
        self.assertEqual(["1", "2"], [item["version"] for item in designs])

        # 回滚可取回（digest 校验后返回 dsl＋manifest）
        checkout = self.system.rollback_design_library("2")
        self.assertEqual(dsl2, checkout["dsl"])
        self.assertEqual(manifest2["digest"], checkout["manifest"]["digest"])

        # 遗留文件不动（迁入为复制；legacy 目录非第二写者口径）
        legacy_dir = os.path.join(self.artifacts_dir, "designs")
        self.assertTrue(os.path.isfile(os.path.join(legacy_dir, "1.json")))
        self.assertTrue(os.path.isfile(os.path.join(legacy_dir, "2.json")))

        # 幂等：重跑只跳过不重导
        result = self.system.bootstrap_lifecycle()
        self.assertTrue(result["ok"])
        self.assertEqual(0, result["result"]["imported"])
        self.assertEqual(2, result["result"]["skipped"])

        # 迁入后新发布延续同一版本序列（version 3）
        new_dsl = {"name": "legacy-design", "bodies": [], "streams": [], "v": 3}
        manifest = self.system.publish_design_library(new_dsl, note="after-migrate")
        self.assertEqual("3", manifest["version"])
        designs = self.system.list_designs_library()
        self.assertEqual(["1", "2", "3"], [item["version"] for item in designs])

        # 迁移请求与设计动作均入审计
        with open(self.audit_path, encoding="utf-8") as handle:
            kinds = [json.loads(line)["event"]["kind"] for line in handle if line.strip()]
        self.assertIn("migrate_designs", kinds)
        self.assertIn("publish_design", kinds)
        self.assertIn("rollback_design", kinds)

    def test_bootstrap_with_absent_legacy_dir_is_ok(self):
        result = self.system.bootstrap_lifecycle(
            legacy_dir=os.path.join(self.root, "nope"))
        self.assertTrue(result["ok"])
        self.assertEqual(0, result["result"]["imported"])
        self.assertTrue(result["result"]["absent"], "缺目录不报错（首次部署场景）")


class SoleWriterSourceScanTests(unittest.TestCase):
    """「无第二写者」源码级断言（4.4/4.6）。"""

    _STORE_WRITES = (
        "create_definition", "update_definition", "delete_definition",
        "restore_definition", "validate_definition",
        # 任务 10（P1-10 测试面板）：run_tests 两段式（10.2）——tester 体只读
        # 跑套件、registry 体写回；run.py 两方法均不得直呼。
        "run_test_suites", "apply_test_results",
        "generate_artifacts", "publish_definition", "publish_design",
        "rollback_design", "migrate_legacy_designs", "write_migration",
        # 任务 11（P1-11 审查 11.2）：审查四决策落记录（review_definition）——
        # 唯一写者仍 DefinitionStore 经 registry 体（run.py System 包装只读聚合
        # definition_diff/audit_view 零写）。
        "review_definition",
    )

    def test_run_py_never_calls_store_write_methods(self):
        """run.py 写路径唯一经 sys.lifecycle——HTTP 层不直通 DefinitionStore。"""
        path = os.path.join(os.path.dirname(run.__file__) or ".", "run.py")
        with open(path, encoding="utf-8") as handle:
            source = handle.read()
        for name in self._STORE_WRITES:
            self.assertNotIn(
                "definition_store.%s(" % name, source,
                "run.py 不得直呼 DefinitionStore.%s（写旁路）" % name)

    def test_lifecycle_stream_wired_in_graph(self):
        """sys.lifecycle 在图常量注册（kind 全集＋内部流）。"""
        from config import graph
        self.assertIn("sys.lifecycle", graph.INTERNAL_STREAMS)
        for kind in ("create_definition", "patch_definition", "publish",
                     "publish_design", "rollback_design", "migrate_designs"):
            self.assertIn(kind, graph.LIFECYCLE_KINDS)
        for kind in ("definition.changed", "gate.result", "audit.record"):
            self.assertIn(kind, graph.LIFECYCLE_KINDS)


if __name__ == "__main__":
    unittest.main()
