# -*- coding: utf-8 -*-
"""任务 2（v3-7 H29 CI 哈希校验侧＋verify_artifacts）：测试模块。

判据核对（.trae/specs/close-audit-warnings-v3-7/tasks.md 任务 2）：
1. 干净仓库 ``python -X utf8 tools/verify_artifacts.py --all`` → 退出码 0
   （空/缺失 definitions_root＝无可校验项，非错误；子进程级实证，且全程
   零新建文件——不补写 definitions/index.json，只读声明落地）；
2. 篡改任一产物一字节 → 退出码 ≠ 0 且输出定位到定义与目标（含落盘
   manifest 记录哈希篡改与产物树缺失 fail-closed 两变体）；
3. 同一定义连续两次生成逐字节相同（确定性，A5，doc C:359）；
4. ``.github/workflows/ci.yml`` 存在且步骤含全量测试与哈希校验两条
   （结构断言，文本解析，不引入 pyyaml）；
5. 全量测试 PYTHONUTF8=1 全绿、退出码 0——本模块断言电池环境 UTF-8
   模式在位（sys.flags.utf8_mode==1＋tests/__init__ 守卫通过标记）；
   全电池绿由电池实跑在案（报告 (d) 项证据，1983 基线只增不减）。

附：tests/__init__.py UTF-8 入口守卫双态验证（spec §8 自定工程项）——
PYTHONUTF8=1 正常导入跑测试；无 UTF-8 环境两入口（直接导入 tests 包、
discover -s tests 电池入口）均 os._exit(2) 硬拒（退出码恒 2、中文原因、
先于任何测试执行；CPython 3.11 loader 裸 except: 会吞 SystemExit，故
守卫为进程级硬退，不可吞）。

测试级说明：
- 判据 1 为子进程级（真实 CLI 冷启动）；判据 2 的三变体进程内调
  tools.verify_artifacts.main（与子进程同一入口函数），篡改均在
  finally 恢复，测试顺序无关；
- 夹具经 config.cli.main（任务 1 CLI）全流程驱动：create→validate→
  generate→test→publish（1.0.0）→update 升版 1.1.0→再全流程→publish
  （两发布版本共享同一棵产物树——write_artifact_tree 以图 DSL
  name/version 定树根，记录 version 不改图，树根不变为系统真实行为）。
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

import run
import tests
import config.cli
import config.definition_store
import tools.verify_artifacts as verify_artifacts
from config.generate import write_artifact_tree
from tests.test_task_h28_cli import cleanup_tmp, make_definition

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_VERIFY = os.path.join(ROOT, "tools", "verify_artifacts.py")
WORKFLOW_YAML = os.path.join(ROOT, ".github", "workflows", "ci.yml")


class CleanRepoVerifyTests(unittest.TestCase):
    """判据 1：干净仓库 → 退出码 0（无可校验项非错误）且零新建文件。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="h29_clean_")
        self.root = self._tmp.name
        self.definitions_root = os.path.join(self.root, "definitions")
        self.artifacts_dir = os.path.join(self.root, "artifacts")

    def tearDown(self):
        cleanup_tmp(self._tmp)

    def _spawn(self, definitions_root=None):
        """子进程级真实冷启动：python -X utf8 tools/verify_artifacts.py --all。"""
        env = dict(os.environ)
        env["PYTHONUTF8"] = "1"
        argv = [sys.executable, "-X", "utf8", TOOLS_VERIFY, "--all",
                "--definitions-root", definitions_root or self.definitions_root,
                "--artifacts-dir", self.artifacts_dir]
        return subprocess.run(argv, cwd=ROOT, env=env,
                              capture_output=True, timeout=240)

    def test_c1_empty_roots_exit_zero_and_no_files_created(self):
        os.makedirs(self.definitions_root)  # 空定义库（零定义）
        before = sorted(os.listdir(self.root))
        proc = self._spawn()
        self.assertEqual(proc.returncode, 0,
                         proc.stderr.decode("utf-8", "replace"))
        out = proc.stdout.decode("utf-8", "replace")
        self.assertIn("结论：0 项不一致", out)
        self.assertNotIn("[不一致]", out)
        # 只读声明落地：零新建文件/目录，不补写 definitions/index.json
        self.assertEqual(sorted(os.listdir(self.root)), before)
        self.assertFalse(os.path.exists(
            os.path.join(self.definitions_root, "index.json")))

    def test_c1_missing_roots_exit_zero(self):
        proc = self._spawn(definitions_root=os.path.join(self.root, "absent"))
        self.assertEqual(proc.returncode, 0,
                         proc.stderr.decode("utf-8", "replace"))
        out = proc.stdout.decode("utf-8", "replace")
        self.assertIn("结论：0 项不一致", out)


class ArtifactTamperTests(unittest.TestCase):
    """判据 2：篡改即非零退出＋定位；健康夹具全链绿（链 A/链 B 端到端）。

    夹具（setUpClass，任务 1 CLI 进程内同管线驱动）：
    strategies.alpha 1.0.0 全流程发布 → 升版 1.1.0 再全流程发布
    （两发布版本；产物树根取记录 baseDir——write_artifact_tree 唯一写者）。
    """

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="h29_verify_")
        root = cls._tmp.name
        cls.definitions_root = os.path.join(root, "definitions")
        cls.artifacts_dir = os.path.join(root, "artifacts")
        cls.audit_path = os.path.join(root, "audit.jsonl")
        cls.base = ["--definitions-root", cls.definitions_root,
                    "--artifacts-dir", cls.artifacts_dir,
                    "--audit-path", cls.audit_path]
        cls.def_id = "strategies.alpha"
        cls.target = "headless-script"

        def_path = os.path.join(root, "def.json")
        with open(def_path, "w", encoding="utf-8") as handle:
            json.dump(make_definition(), handle, ensure_ascii=False)
        cls._cli_ok(["create", "@" + def_path])
        for argv in (["validate", cls.def_id], ["generate", cls.def_id],
                     ["test", cls.def_id]):
            cls._cli_ok(argv)
        cls._cli_ok(["publish", cls.def_id, "--note", "首次发布"])

        # 升版 1.1.0（update 顶层 patch，乐观锁取实读 rev）→ 再全流程 → 二次发布
        rev = cls._record_rev()
        patch_path = os.path.join(root, "patch.json")
        with open(patch_path, "w", encoding="utf-8") as handle:
            json.dump({"version": "1.1.0"}, handle)
        cls._cli_ok(["update", cls.def_id, "--expected-version", str(rev),
                     "--patch", "@" + patch_path])
        for argv in (["validate", cls.def_id], ["generate", cls.def_id],
                     ["test", cls.def_id]):
            cls._cli_ok(argv)
        cls._cli_ok(["publish", cls.def_id, "--note", "二次发布"])

        record = config.definition_store.DefinitionStore(
            root=cls.definitions_root,
            artifacts_dir=cls.artifacts_dir).get(cls.def_id)
        cls.tree_root = record["artifacts"]["baseDir"]

    @classmethod
    def tearDownClass(cls):
        cleanup_tmp(cls._tmp)

    @classmethod
    def _cli(cls, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = config.cli.main([str(item) for item in argv] + cls.base)
        return rc, out.getvalue(), err.getvalue()

    @classmethod
    def _cli_ok(cls, argv):
        rc, out, err = cls._cli(argv)
        if rc != 0:
            raise AssertionError("%s 失败 rc=%s\nstdout=%s\nstderr=%s"
                                 % (argv[0], rc, out, err))

    @classmethod
    def _record_rev(cls):
        record = config.definition_store.DefinitionStore(
            root=cls.definitions_root,
            artifacts_dir=cls.artifacts_dir).get(cls.def_id)
        return int(record["rev"])

    def _run_tool(self):
        argv = ["--all", "--definitions-root", self.definitions_root,
                "--artifacts-dir", self.artifacts_dir]
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = verify_artifacts.main([str(item) for item in argv])
        return rc, out.getvalue()

    def test_healthy_fixture_exit_zero(self):
        """健康夹具：链 A（载入/校验/测试/生成→再生成→比对）＋链 B（两发布
        版本记录哈希 vs 重生成）全绿——后续篡改检测的非空真前提。"""
        rc, out = self._run_tool()
        self.assertEqual(rc, 0)
        self.assertNotIn("[不一致]", out)
        self.assertIn("结论：0 项不一致", out)
        self.assertIn("定义 1 受检", out)
        self.assertIn("发布版本受检 2", out)
        self.assertIn("套件执行 7 次", out)

    def test_c2_tampered_artifact_byte_nonzero_with_location(self):
        """判据 2：产物文件翻一位字节 → 退出码 ≠ 0，定位到定义与目标。"""
        target_dir = os.path.join(self.tree_root, self.target)
        names = sorted(os.listdir(target_dir))
        victim = os.path.join(target_dir, names[0])
        with open(victim, "rb") as handle:
            original = handle.read()
        try:
            tampered = bytearray(original)
            tampered[min(10, len(tampered) - 1)] ^= 0x01
            with open(victim, "wb") as handle:
                handle.write(bytes(tampered))
            rc, out = self._run_tool()
            self.assertNotEqual(rc, 0)
            self.assertIn("[不一致]", out)
            self.assertIn(self.def_id, out)   # 定位到定义
            self.assertIn(self.target, out)   # 定位到目标（文件相对路径含目标段）
            self.assertIn(names[0], out)      # 定位到文件
            self.assertIn("落盘与重生成字节不一致", out)
        finally:
            with open(victim, "wb") as handle:
                handle.write(original)

    def test_c2_tampered_manifest_hash_nonzero_with_target(self):
        """判据 2 变体：落盘 manifest 记录哈希篡改 → 退出码 ≠ 0，
        「记录哈希 ≠ 重生成哈希」定位到定义与目标（判据原文口径）。"""
        manifest_path = os.path.join(self.tree_root, "manifest.json")
        with open(manifest_path, encoding="utf-8") as handle:
            original_text = handle.read()
        try:
            manifest = json.loads(original_text)
            self.assertTrue(manifest.get("artifacts"))
            manifest["artifacts"][0]["sha256"] = "0" * 64
            with open(manifest_path, "w", encoding="utf-8", newline="\n") as handle:
                json.dump(manifest, handle, ensure_ascii=False,
                          sort_keys=True, indent=2)
                handle.write("\n")
            rc, out = self._run_tool()
            self.assertNotEqual(rc, 0)
            self.assertIn("记录哈希", out)
            self.assertIn(self.def_id, out)
            self.assertIn(self.target, out)
        finally:
            with open(manifest_path, "w", encoding="utf-8",
                      newline="\n") as handle:
                handle.write(original_text)

    def test_c2_missing_artifact_tree_fail_closed(self):
        """判据 2 变体：产物树整体缺失 → fail-closed 非零退出（发布版本
        无产物记录即不可校验，非静默通过）。"""
        hidden = self.tree_root + ".hidden"
        os.rename(self.tree_root, hidden)
        try:
            rc, out = self._run_tool()
            self.assertNotEqual(rc, 0)
            self.assertIn("产物树缺失", out)
            self.assertIn(self.def_id, out)
        finally:
            os.rename(hidden, self.tree_root)


class DeterminismTests(unittest.TestCase):
    """判据 3：同一定义连续两次生成逐字节相同（确定性，A5，doc C:359）。"""

    def test_c3_two_consecutive_generations_byte_identical(self):
        graph = copy.deepcopy(run.DEMO_DSL)
        with tempfile.TemporaryDirectory(prefix="h29_determinism_") as tmp:
            tree_a = write_artifact_tree(
                graph, os.path.join(tmp, "first", "artifacts"),
                targets=["headless-script"])
            tree_b = write_artifact_tree(
                graph, os.path.join(tmp, "second", "artifacts"),
                targets=["headless-script"])
            files_a = verify_artifacts._tree_files(tree_a["root"])
            files_b = verify_artifacts._tree_files(tree_b["root"])
            self.assertTrue(files_a)  # 树非空：目标文件＋manifest.json
            self.assertIn("manifest.json", files_a)
            self.assertEqual(sorted(files_a), sorted(files_b))
            for rel in sorted(files_a):
                self.assertEqual(files_a[rel], files_b[rel],
                                 "两次生成 %s 字节不一致（非确定性）" % rel)


class WorkflowYamlTests(unittest.TestCase):
    """判据 4：工作流 YAML 存在且步骤含全量测试与哈希校验两条
    （结构断言，文本解析，不引入 pyyaml）。"""

    def setUp(self):
        with open(WORKFLOW_YAML, encoding="utf-8") as handle:
            self.yaml_text = handle.read()

    def test_c4_workflow_triggers_and_setup_steps(self):
        self.assertIn("on:", self.yaml_text)
        self.assertIn("push:", self.yaml_text)
        self.assertIn("pull_request:", self.yaml_text)
        self.assertIn("actions/checkout@", self.yaml_text)
        self.assertIn("actions/setup-python@", self.yaml_text)

    def test_c4_steps_contain_full_tests_and_hash_verify(self):
        self.assertIn(
            "PYTHONUTF8=1 python -X utf8 -m unittest discover -s tests -v",
            self.yaml_text)
        self.assertIn(
            "python -X utf8 tools/verify_artifacts.py --all",
            self.yaml_text)


class Utf8GuardTests(unittest.TestCase):
    """spec §8 自定工程项：UTF-8 入口守卫双态（判据 5 环境断言）。"""

    def test_c5_utf8_mode_on_and_guard_passed(self):
        """判据 5 环境断言：全电池协议 PYTHONUTF8=1 在位（守卫已随包导入
        通过——本模块得以加载即证明；标记再显式断言）。"""
        self.assertEqual(sys.flags.utf8_mode, 1)
        self.assertTrue(tests.UTF8_GUARD_PASSED)

    @staticmethod
    def _child_without_utf8(argv):
        """无 PYTHONUTF8 子进程（真实非 UTF-8 环境，守卫唯一触发态）。
        stderr 双解码合并断言（子进程控制台编码随环境：cp936 下 GBK 解码
        命中中文、UTF-8 环境下 UTF-8 解码命中；ASCII 锚点两者均可达）。"""
        env = dict(os.environ)
        env.pop("PYTHONUTF8", None)
        proc = subprocess.run([sys.executable] + argv, cwd=ROOT, env=env,
                              capture_output=True, timeout=240)
        combined = (proc.stderr.decode("utf-8", "replace") + "\n"
                    + proc.stderr.decode("gbk", "replace"))
        return proc.returncode, combined

    def test_guard_refuses_direct_import_exit_two(self):
        """守卫本体：无 UTF-8 环境直接导入 tests 包 → os._exit(2) 硬拒
        （CPython 3.11 loader.py:422/:455 裸 except: 会把导入期 SystemExit
        吞成 _FailedTest 后照跑电池，故守卫为进程级硬退，不可吞）。"""
        rc, err = self._child_without_utf8(["-c", "import tests"])
        self.assertEqual(rc, 2)
        self.assertIn("[tests]", err)
        self.assertIn("PYTHONUTF8", err)
        self.assertIn("拒绝运行", err)

    def test_guard_refuses_discover_battery_entry_exit_two(self):
        """电池入口（discover -s tests）无 UTF-8：收集期导入即硬拒——
        退出码恒 2、中文原因、先于任何测试执行。"""
        rc, err = self._child_without_utf8(
            ["-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"])
        self.assertEqual(rc, 2)
        self.assertIn("[tests]", err)
        self.assertIn("PYTHONUTF8", err)
        self.assertIn("拒绝运行", err)


class CliSurfaceTests(unittest.TestCase):
    """CLI 面：--help 旗标清单；缺 --all 用法错误（argparse 退出码 2）。"""

    def test_help_lists_flags(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as ctx:
                verify_artifacts.main(["--help"])
        self.assertEqual(ctx.exception.code, 0)
        text = out.getvalue()
        for flag in ("--all", "--definitions-root",
                     "--artifacts-dir", "--audit-path"):
            self.assertIn(flag, text)

    def test_missing_all_flag_usage_error_exit_two(self):
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit) as ctx:
                verify_artifacts.main([])
        self.assertEqual(ctx.exception.code, 2)
        self.assertIn("--all", err.getvalue())


class ChainCEngineBaselineTests(unittest.TestCase):
    """任务 12（P12/H30/D-12）链 C：verify_artifacts 增引擎基线完整性核。

    判据 5：基线文件 tools/engine_baseline.json 进 CI 哈希校验清单——
    engine/*.py 异常变更 → 「[不一致]」失败项（退出码 1）；基线缺失
    fail-closed 非静默。共享单一语义源 tools/engine_baseline.py（与
    run.py status_view 引擎不变指示同 import，零旁路）。篡改均在临时
    副本/临时仓库骨架上做，测试顺序无关，零工作树污染（审计隔离令）。
    """

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="h29_chainc_")
        self.addCleanup(cleanup_tmp, self._tmp)
        self.engine_root = os.path.join(ROOT, "engine")
        self.baseline_path = os.path.join(
            ROOT, "tools", "engine_baseline.json")

    def test_chain_c_healthy_repo_ok_note(self):
        """链 C 集成正例：空定义库 verify() 全链——注记含引擎基线通过、零失败。"""
        definitions_root = os.path.join(self._tmp.name, "definitions")
        os.makedirs(definitions_root)
        findings, notes, _stats = verify_artifacts.verify(
            types.SimpleNamespace(
                definitions_root=definitions_root,
                artifacts_dir=os.path.join(self._tmp.name, "artifacts")))
        self.assertEqual([], findings)
        self.assertTrue(
            any("引擎基线" in line and line.startswith("[verify]")
                for line in notes), notes)

    def test_chain_c_tampered_engine_copy_detected(self):
        """链 C 负例一（副本注入）：engine 副本追加一行篡改 core.py →
        check_integrity False＋定位到文件＋哈希差异口径。"""
        copy_root = os.path.join(self._tmp.name, "engine")
        shutil.copytree(self.engine_root, copy_root)
        with open(os.path.join(copy_root, "core.py"), "a",
                  encoding="utf-8") as handle:
            handle.write("# tamper\n")
        ok, detail = verify_artifacts.check_integrity(
            copy_root, self.baseline_path)
        self.assertFalse(ok)
        self.assertIn("core.py", detail)
        self.assertIn("哈希与基线不一致", detail)

    def test_chain_c_missing_engine_file_set_mismatch(self):
        """链 C 负例二（副本注入）：删副本 store.py → 文件集不一致定位。"""
        copy_root = os.path.join(self._tmp.name, "engine")
        shutil.copytree(self.engine_root, copy_root)
        os.remove(os.path.join(copy_root, "store.py"))
        ok, detail = verify_artifacts.check_integrity(
            copy_root, self.baseline_path)
        self.assertFalse(ok)
        self.assertIn("文件集与基线不一致", detail)
        self.assertIn("store.py", detail)

    def test_chain_c_missing_baseline_fail_closed(self):
        """链 C 负例三：基线文件缺失 → fail-closed（非静默通过）。"""
        copy_root = os.path.join(self._tmp.name, "engine")
        shutil.copytree(self.engine_root, copy_root)
        ok, detail = verify_artifacts.check_integrity(
            copy_root, os.path.join(self._tmp.name, "absent.json"))
        self.assertFalse(ok)
        self.assertIn("fail-closed", detail)

    def test_chain_c_verify_detects_tampered_copy_via_main(self):
        """链 C 集成负例（临时仓库骨架注入）：main --all 对篡改引擎骨架
        → 退出码 1＋输出定位「引擎基线/core.py」——链 C 在 verify() 全链
        内、退出码口径 findings→1 不变（工作树零污染）。"""
        fake_root = self._tmp.name
        os.makedirs(os.path.join(fake_root, "tools"))
        os.makedirs(os.path.join(fake_root, "definitions"))
        shutil.copytree(self.engine_root, os.path.join(fake_root, "engine"))
        shutil.copy(self.baseline_path, os.path.join(
            fake_root, "tools", "engine_baseline.json"))
        with open(os.path.join(fake_root, "engine", "core.py"), "a",
                  encoding="utf-8") as handle:
            handle.write("# tamper\n")
        original_root = verify_artifacts.ROOT
        verify_artifacts.ROOT = fake_root  # monkey-patch：链 C 骨架定位
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = verify_artifacts.main([
                    "--all",
                    "--definitions-root",
                    os.path.join(fake_root, "definitions")])
        finally:
            verify_artifacts.ROOT = original_root
        self.assertEqual(1, rc)
        self.assertIn("引擎基线", out.getvalue())
        self.assertIn("core.py", out.getvalue())


if __name__ == "__main__":
    unittest.main()
