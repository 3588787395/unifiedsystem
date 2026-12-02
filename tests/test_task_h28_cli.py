# -*- coding: utf-8 -*-
"""任务 1（v3-7 H28 CLI 定义入口）：CLI 定义入口测试（子进程级为主）。

判据核对（.trae/specs/close-audit-warnings-v3-7/tasks.md 任务 1）：
1. 未过四门禁定义 `python -m config.cli publish <id> --note x` → 退出码 ≠ 0、
   stderr 含门禁阻断原因、releases/ 无新版本；
2. 已 Tested 定义 → 退出码 0、releases/<version>.json 存在且审计新增
   publish 一条；
3. monkeypatch config.definition_store 发布函数计数器，经 CLI 调用 →
   计数 +1（同一管线证明，无旁路）；
4. rollback → 版本回退＋审计留痕；--help 列全子命令；
5. CLI 每一操作在 UI 均可达（doc D:257-258 逐项核对：测试/生成/发布/
   回滚/审计）。

测试级说明：
- 判据 1/2/4 与 --help/用法错误为子进程级（python -m config.cli 真实冷启动）；
- 判据 3 进程内调 config.cli.main（monkeypatch 无法跨子进程注入——CLI 入口
  与子命令分派与判据 1/2 完全同一函数）；同一 monkeypatch 下另走 HTTP 等价
  入口 run.System.definition_http（run.py HTTP 路由同一方法）双向汇聚同一
  DefinitionStore.publish_definition；
- 判据 5 只读断言 ui/ 既有界面入口（不改 ui/）。
"""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

import run
import config.cli
import config.definition_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_definition(def_id="strategies.alpha", version="1.0.0"):
    """可全流程跑通的定义（test_lifecycle.make_definition 同形：graph=DEMO_DSL，
    contract 五套件可全过）。"""
    return {
        "id": def_id,
        "role": "strategy",
        "version": version,
        "name": "alpha",
        "graph": copy.deepcopy(run.DEMO_DSL),
        "targets": ["headless-script"],
        "contract": {"signature": {
            "inputs": [{"stream": "market.ticks", "kind": "Tick"}],
            "outputs": [{"stream": "strat.signals", "kind": "Signal"}],
        }},
    }


def cleanup_tmp(tmp):
    """Windows WinError 145 加固（仓库先例）：句柄延迟释放重试 3 次，
    仍失败 rmtree ignore_errors 兜底（临时目录不阻碍进程退出）。"""
    for _ in range(3):
        try:
            tmp.cleanup()
            return
        except OSError:
            time.sleep(0.5)
    shutil.rmtree(tmp.name, ignore_errors=True)


def run_cli(argv, timeout=240):
    """子进程级 CLI 调用：python -m config.cli（cwd=仓库根；PYTHONUTF8=1）。"""
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONPATH"] = os.pathsep.join(
        [ROOT] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    proc = subprocess.run(
        [sys.executable, "-m", "config.cli"] + [str(item) for item in argv],
        cwd=str(ROOT), env=env, capture_output=True, timeout=timeout)
    return (
        proc.returncode,
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


def audit_rows(audit_path):
    """audit.jsonl 逐行解析（AuditBody 唯一写者；每行含 event 八字段）。"""
    rows = []
    if os.path.isfile(audit_path):
        with open(audit_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
    return rows


def release_files(definitions_root):
    """definitions_root 下全部 releases/*.json（发布层清单）。"""
    found = []
    for dirpath, _dirnames, filenames in os.walk(str(definitions_root)):
        if os.path.basename(dirpath) == "releases":
            found.extend(
                os.path.join(dirpath, name)
                for name in sorted(filenames) if name.endswith(".json"))
    return found


class PublishGateCliTests(unittest.TestCase):
    """判据 1/2（子进程级）：门禁阻断拒绝留痕、过门禁发布落层＋审计。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="h28_cli_pub_")
        root = cls._tmp.name
        cls.definitions_root = os.path.join(root, "definitions")
        cls.artifacts_dir = os.path.join(root, "artifacts")
        cls.audit_path = os.path.join(root, "audit.jsonl")
        cls.def_id = "strategies.alpha"
        cls.base = [
            "--definitions-root", cls.definitions_root,
            "--artifacts-dir", cls.artifacts_dir,
            "--audit-path", cls.audit_path,
        ]
        def_path = os.path.join(root, "def.json")
        with open(def_path, "w", encoding="utf-8") as handle:
            json.dump(make_definition(), handle, ensure_ascii=False)

        rc, out, err = run_cli(["create", "@" + def_path] + cls.base)
        if rc != 0:
            raise AssertionError("create 失败 rc=%s\nstdout=%s\nstderr=%s"
                                 % (rc, out, err))

        # 判据 1：Draft 未过四门禁直接 publish（--note x 同判据原文）
        cls.blocked = run_cli(["publish", cls.def_id, "--note", "x"] + cls.base)
        cls.blocked_releases = release_files(cls.definitions_root)

        # 全流程到 Tested（validate → generate → test，逐子命令子进程真实执行）
        for argv in (["validate", cls.def_id],
                     ["generate", cls.def_id],
                     ["test", cls.def_id]):
            rc, out, err = run_cli(argv + cls.base)
            if rc != 0:
                raise AssertionError("%s 失败 rc=%s\nstdout=%s\nstderr=%s"
                                     % (argv[0], rc, out, err))

        # 判据 2：已 Tested 定义发布
        cls.published = run_cli(
            ["publish", cls.def_id, "--note", "首次发布"] + cls.base)
        cls.published_releases = release_files(cls.definitions_root)

    @classmethod
    def tearDownClass(cls):
        cleanup_tmp(cls._tmp)

    def test_c1_blocked_publish_nonzero_stderr_reasons_no_release(self):
        """判据 1：未过四门禁 publish → 退出码 ≠ 0、stderr 含门禁阻断原因、
        releases/ 无新版本。"""
        rc, out, err = self.blocked
        self.assertNotEqual(0, rc, "未过门禁 publish 必须非零退出")
        body = json.loads(out)  # stdout 仍是完整 JSON 应答（脚本可解析）
        self.assertFalse(body.get("ok"))
        self.assertEqual("gate.result", body.get("kind"))
        self.assertEqual("gate", body.get("error_kind"))
        self.assertEqual("block", body.get("decision"))
        # stderr 含门禁阻断原因：HTTP 状态映射＋逐条 detail
        self.assertIn("error_kind=gate", err)
        self.assertIn("HTTP 409", err)
        self.assertIn("publish 仅允许 Tested", err)  # 前置态阻断
        self.assertIn("产物未锁定", err)              # 门禁③生成一致性
        self.assertIn("测试门禁未过", err)            # 门禁④测试门禁
        # releases/ 无新版本（阻断不落发布层）
        self.assertEqual([], self.blocked_releases,
                         "门禁阻断不得落 releases/")

    def test_c2_tested_publish_zero_release_file_and_audit(self):
        """判据 2：已 Tested 定义 publish → 退出码 0、releases/<version>.json
        存在且审计新增 publish 一条。"""
        rc, out, err = self.published
        self.assertEqual(0, rc, err)
        self.assertEqual("", err, "成功路径 stderr 必须为空")
        body = json.loads(out)
        self.assertTrue(body.get("ok"))
        self.assertEqual("pass", body.get("decision"))
        self.assertEqual("gate.result", body.get("kind"))
        self.assertEqual("publish", body.get("request"))
        self.assertEqual("1.0.0", body.get("version"))
        self.assertTrue(all(check.get("passed") for check in body.get("checks") or []),
                        "四门禁必须全过")
        # 发布层落盘：releases/<version>.json（恰一条，阻断未留残片）
        self.assertEqual(
            [os.path.join(self.definitions_root, "strategies", "alpha",
                          "releases", "1.0.0.json")],
            self.published_releases)
        release_path = self.published_releases[0]
        with open(release_path, encoding="utf-8") as handle:
            release = json.load(handle)
        self.assertEqual(self.def_id, release.get("id"))
        self.assertEqual("1.0.0", release.get("version"))
        self.assertEqual("cli", release.get("operator"))
        self.assertEqual("首次发布", (release.get("releaseMeta") or {}).get("note"))
        # 审计新增 publish 一条：publish 请求事件恰两条（阻断一条＋成功一条），
        # 全部 operator=cli（--operator 缺省）；gate.result 有通过记录。
        rows = audit_rows(self.audit_path)
        publish_rows = [
            row for row in rows
            if (row.get("event") or {}).get("kind") == "publish"]
        self.assertEqual(2, len(publish_rows),
                         "publish 请求事件＝阻断＋成功各一条")
        self.assertTrue(all(str(row.get("operator")) == "cli"
                            for row in publish_rows))
        gate_pass = [
            row for row in rows
            if (row.get("event") or {}).get("kind") == "gate.result"
            and ((row.get("event") or {}).get("payload") or {}).get("decision") == "pass"]
        self.assertTrue(gate_pass, "审计须含 gate.result 通过记录")


class RollbackCliTests(unittest.TestCase):
    """判据 4（子进程级）：rollback 版本回退＋审计留痕；负例版本拒绝。"""

    DESIGN_NAME = "h28-rollback-demo"

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="h28_cli_rb_")
        root = cls._tmp.name
        cls.definitions_root = os.path.join(root, "definitions")
        cls.artifacts_dir = os.path.join(root, "artifacts")
        cls.audit_path = os.path.join(root, "audit.jsonl")
        cls.base = [
            "--definitions-root", cls.definitions_root,
            "--artifacts-dir", cls.artifacts_dir,
            "--audit-path", cls.audit_path,
        ]
        # 设计发布基线（publish_design 经 lifecycle 透传——HTTP 同管线）
        payload_path = os.path.join(root, "design_payload.json")
        with open(payload_path, "w", encoding="utf-8") as handle:
            json.dump({
                "dsl": {
                    "name": cls.DESIGN_NAME,
                    "version": "1.0.0",
                    "bodies": [],
                    "streams": [],
                },
                "note": "H28 CLI 回滚基线",
            }, handle, ensure_ascii=False)
        rc, out, err = run_cli(
            ["lifecycle", "publish_design", "--payload", "@" + payload_path]
            + cls.base)
        if rc != 0:
            raise AssertionError("publish_design 失败 rc=%s\nstdout=%s\nstderr=%s"
                                 % (rc, out, err))
        cls.published_body = json.loads(out)
        # 判据 4：版本回退
        cls.rollback = run_cli(["rollback", "1"] + cls.base)
        cls.rollback_missing = run_cli(["rollback", "99"] + cls.base)

    @classmethod
    def tearDownClass(cls):
        cleanup_tmp(cls._tmp)

    def test_c4_rollback_version_and_audit(self):
        """判据 4：rollback → 版本回退（检出历史版本 dsl＋manifest）＋审计留痕。"""
        self.assertEqual(
            "1", str(self.published_body.get("version") or ""),
            "设计基线版本须为 1")
        rc, out, err = self.rollback
        self.assertEqual(0, rc, err)
        body = json.loads(out)
        self.assertTrue(body.get("ok"))
        self.assertEqual("rollback_design", body.get("request"))
        self.assertEqual("definition.changed", body.get("kind"))
        result = body.get("result") or {}
        manifest = result.get("manifest") or {}
        self.assertEqual("1", str(manifest.get("version") or ""),
                         "回退到版本 1")
        self.assertEqual(self.DESIGN_NAME, (result.get("dsl") or {}).get("name"),
                         "检出的历史版本 dsl 应为设计基线")
        # 版本文件仍在发布层（回退是检出，不删层）
        release = os.path.join(
            self.definitions_root, "designs", self.DESIGN_NAME,
            "releases", "1.json")
        self.assertTrue(os.path.isfile(release), "发布层 1.json 应存在")
        # 审计留痕：publish_design 与 rollback_design 请求均入账
        rows = audit_rows(self.audit_path)
        kinds = [(row.get("event") or {}).get("kind") for row in rows]
        self.assertIn("publish_design", kinds)
        self.assertIn("rollback_design", kinds,
                      "rollback 须审计留痕")

    def test_c4_rollback_missing_version_rejected(self):
        """判据 4 负例：不存在的版本 → 退出码 ≠ 0、stderr 含原因。"""
        rc, out, err = self.rollback_missing
        self.assertNotEqual(0, rc)
        body = json.loads(out)
        self.assertFalse(body.get("ok"))
        self.assertEqual("not_found", body.get("error_kind"))
        self.assertIn("版本不存在", err)


class HelpUsageCliTests(unittest.TestCase):
    """判据 4（--help 列全子命令）＋ expectedVersion 强制（用法级拒绝）。"""

    SUBCOMMANDS = ("create", "update", "delete", "validate", "test",
                   "generate", "publish", "rollback", "lifecycle")

    def test_c4_help_lists_all_subcommands(self):
        """判据 4：--help 列全九子命令。"""
        rc, out, err = run_cli(["--help"])
        self.assertEqual(0, rc)
        for name in self.SUBCOMMANDS:
            self.assertIn(name, out, "—help 须列出子命令 %s" % name)

    def test_c4_publish_help_shows_note_and_release_meta(self):
        """判据 1 判据原文用法（publish <id> --note x）：--note/--release-meta
        旗标可见。"""
        rc, out, err = run_cli(["publish", "--help"])
        self.assertEqual(0, rc)
        self.assertIn("--note", out)
        self.assertIn("--release-meta", out)

    def test_expected_version_required_on_update(self):
        """expectedVersion 强制：update 缺 --expected-version → exit 2。"""
        rc, out, err = run_cli(
            ["update", "strategies.alpha", "--patch", '{"name":"beta"}'])
        self.assertEqual(2, rc)
        self.assertIn("--expected-version", err)

    def test_expected_version_required_on_delete(self):
        """expectedVersion 强制：delete 缺 --expected-version → exit 2。"""
        rc, out, err = run_cli(["delete", "strategies.alpha"])
        self.assertEqual(2, rc)
        self.assertIn("--expected-version", err)

    def test_expected_version_required_on_lifecycle_lock_kinds(self):
        """expectedVersion 强制：lifecycle 透传乐观锁动作载荷缺整数
        expectedVersion → exit 2（入口先行拒绝，脚本快速失败）。"""
        rc, out, err = run_cli(
            ["lifecycle", "restore_definition",
             "--payload", '{"id":"strategies.alpha"}'])
        self.assertEqual(2, rc)
        self.assertIn("expectedVersion", err)

    def test_bad_json_usage_error(self):
        """用法负例：JSON 字面量非法 → exit 2（不触管线）。"""
        rc, out, err = run_cli(["create", "{not json"])
        self.assertEqual(2, rc)
        self.assertIn("不是合法 JSON", err)

    def test_lifecycle_payload_must_be_object(self):
        """用法负例：--payload 非 JSON 对象 → exit 2。"""
        rc, out, err = run_cli(["lifecycle", "review", "--payload", "[1,2]"])
        self.assertEqual(2, rc)
        self.assertIn("必须是 JSON 对象", err)


class SamePipelineMonkeypatchTests(unittest.TestCase):
    """判据 3（进程内）：monkeypatch config.definition_store 发布函数计数器
    → CLI 调用计数 +1；同一 monkeypatch 下 HTTP 等价入口同样计数——
    CLI 与 HTTP 汇聚同一 DefinitionStore.publish_definition（无旁路）。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="h28_cli_mp_")
        self.addCleanup(cleanup_tmp, self._tmp)
        root = self._tmp.name
        self.definitions_root = os.path.join(root, "definitions")
        self.artifacts_dir = os.path.join(root, "artifacts")
        self.audit_path = os.path.join(root, "audit.jsonl")
        self.def_id = "strategies.alpha"
        self.def_path = os.path.join(root, "def.json")
        with open(self.def_path, "w", encoding="utf-8") as handle:
            json.dump(make_definition(), handle, ensure_ascii=False)
        # 进程内 CLI 全流程到 Tested（判据 1/2 同一 main/分派函数）
        for argv in (["create", "@" + self.def_path],
                     ["validate", self.def_id],
                     ["generate", self.def_id],
                     ["test", self.def_id]):
            rc, out, err = self.cli(*argv)
            self.assertEqual(0, rc, "%s 失败: %s" % (argv[0], err))

    def cli(self, *argv):
        """进程内 CLI 调用（捕获 stdout/stderr，返回 (rc, out, err)）。"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = config.cli.main(list(argv) + [
                "--definitions-root", self.definitions_root,
                "--artifacts-dir", self.artifacts_dir,
                "--audit-path", self.audit_path,
            ])
        return rc, out.getvalue(), err.getvalue()

    def test_c3_cli_publish_increments_patched_store_function(self):
        """判据 3：monkeypatch DefinitionStore.publish_definition 计数器 →
        CLI publish 计数 +1（同一管线函数，发布照常落层＋审计走全）。"""
        store_mod = config.definition_store
        counter = {"n": 0}
        original = store_mod.DefinitionStore.publish_definition

        def counting(self, *args, **kwargs):
            counter["n"] += 1
            return original(self, *args, **kwargs)

        store_mod.DefinitionStore.publish_definition = counting
        try:
            rc, out, err = self.cli("publish", self.def_id, "--note", "same-pipeline")
            self.assertEqual(0, rc, err)
            body = json.loads(out)
            self.assertTrue(body.get("ok"))
        finally:
            store_mod.DefinitionStore.publish_definition = original
        # 计数 +1：CLI publish 经 GateBody 四门禁 → DefinitionStore.publish_definition
        self.assertEqual(1, counter["n"],
                         "CLI 须恰好一次命中 config.definition_store 发布函数")
        # 发布照常落层（计数包装透传原函数）
        release = os.path.join(
            self.definitions_root, "strategies", "alpha", "releases", "1.0.0.json")
        self.assertTrue(os.path.isfile(release), "发布层须落盘")
        # 门禁与审计走全（非旁路直写）
        rows = audit_rows(self.audit_path)
        kinds = [(row.get("event") or {}).get("kind") for row in rows]
        self.assertIn("publish", kinds)
        self.assertIn("gate.result", kinds, "须过 GateBody 门禁（非旁路）")

    def test_c3_http_publish_shares_the_same_function(self):
        """判据 3 补强：同一 monkeypatch 下 HTTP 等价入口（run.System.
        definition_http——run.py HTTP 路由同一方法）同样计数，且源级锚定
        HTTP publish 处理器与 GateBody 均调同一函数——双向汇聚无平行实现。"""
        store_mod = config.definition_store
        counter = {"n": 0}
        original = store_mod.DefinitionStore.publish_definition

        def counting(self, *args, **kwargs):
            counter["n"] += 1
            return original(self, *args, **kwargs)

        store_mod.DefinitionStore.publish_definition = counting
        try:
            system = run.System(
                definitions_root=self.definitions_root,
                audit_path=self.audit_path,
                artifacts_dir=self.artifacts_dir)
            http_def = make_definition(def_id="strategies.http")
            for kind, payload in (
                ("create_definition", {"definition": http_def}),
                ("validate", {"id": "strategies.http"}),
                ("generate", {"id": "strategies.http", "targets": None}),
                ("run_tests", {"id": "strategies.http", "suites": None}),
            ):
                status, body = system.definition_http(
                    kind, payload, operator="http")
                self.assertEqual(200, status, "%s 失败: %s" % (kind, body))
            status, body = system.definition_http(
                "publish",
                {"id": "strategies.http", "version": "", "releaseMeta": {}},
                operator="http")
            self.assertEqual(200, status, body)
        finally:
            store_mod.DefinitionStore.publish_definition = original
        self.assertEqual(1, counter["n"],
                         "HTTP 等价入口须同样恰好一次命中发布函数")
        release = os.path.join(
            self.definitions_root, "strategies", "http", "releases", "1.0.0.json")
        self.assertTrue(os.path.isfile(release), "HTTP 路径发布层须落盘")
        # 源级锚定（只读断言）：HTTP publish 处理器与 GateBody 调用同一函数
        with open(os.path.join(ROOT, "run.py"), encoding="utf-8") as handle:
            run_source = handle.read()
        with open(os.path.join(ROOT, "bodies", "gate.py"), encoding="utf-8") as handle:
            gate_source = handle.read()
        self.assertIsNotNone(
            re.search(r'system\.definition_http\(\s*"publish"', run_source),
            "run.py HTTP publish 处理器须走 definition_http")
        self.assertIsNotNone(
            re.search(r"self\.store\.publish_definition\(", gate_source),
            "bodies/gate.py 须调 DefinitionStore.publish_definition")


class UiReachabilityTests(unittest.TestCase):
    """判据 5（只读）：CLI 每一操作在 UI 均可达（doc D:257-258 逐项核对：
    测试/生成/发布/回滚/审计；不改 ui/）。"""

    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "ui", "index.html"), encoding="utf-8") as handle:
            cls.index_html = handle.read()
        with open(os.path.join(ROOT, "ui", "ops.js"), encoding="utf-8") as handle:
            cls.ops_js = handle.read()

    def test_c5_test_reachable_in_ui(self):
        """测试：测试面板（#ds-test-dialog 八层）＋ POST /api/definitions/{id}/test。"""
        self.assertIn('id="ds-test-dialog"', self.index_html)
        self.assertIn('测试面板', self.index_html)
        self.assertIn('encodeURIComponent(id) + "/test"', self.ops_js)

    def test_c5_generate_reachable_in_ui(self):
        """生成：生成产物对话框（#ds-gen-dialog）＋顶栏生成产物按钮＋
        POST /api/designer/generate。"""
        self.assertIn('id="ds-gen-dialog"', self.index_html)
        self.assertIn('data-ds-act="generate"', self.index_html)
        self.assertIn('"/api/designer/generate"', self.ops_js)

    def test_c5_publish_reachable_in_ui(self):
        """发布：发布/回滚对话框（发布当前草稿）＋ POST /api/designer/publish。"""
        self.assertIn('id="ds-pub-dialog"', self.index_html)
        self.assertIn('data-ds-pub-act="publish"', self.index_html)
        self.assertIn('"/api/designer/publish"', self.ops_js)

    def test_c5_rollback_reachable_in_ui(self):
        """回滚：顶栏回滚按钮＋ POST /api/designer/rollback。"""
        self.assertIn('data-ds-act="rollback"', self.index_html)
        self.assertIn('"/api/designer/rollback"', self.ops_js)

    def test_c5_audit_reachable_in_ui(self):
        """审计：审计页签（data-ds-tab="audit"）＋ GET /api/audit。"""
        self.assertIn('data-ds-tab="audit"', self.index_html)
        self.assertIn('"/api/audit', self.ops_js)

    def test_c5_create_update_validate_reachable_in_ui(self):
        """create/update/validate UI 可达补强：新建定义 POST /api/definitions、
        记录模式 PATCH /api/definitions/{id}、校验 POST /api/designer/validate。"""
        self.assertIn('postJSON("/api/definitions"', self.ops_js)
        self.assertIn('method: "PATCH"', self.ops_js)
        self.assertIn('"/api/designer/validate"', self.ops_js)


if __name__ == "__main__":
    unittest.main()
