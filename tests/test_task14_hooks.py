# -*- coding: utf-8 -*-
"""任务 14（P1-14，doc C §7.4:315）预提交钩子负例测试：手改产物 → git commit
触发钩子 → 拒绝并提示；修复（改定义重新生成）后再提交通过。

钉死三个层次：
- 常量层（TestHookConstants，不依赖 git）：FALLBACK_MARK 与
  config.generate.GENERATED_MARK 等价；hooks/pre-commit 保持 LF 行尾
  （git-bash shebang 对 CRLF 敏感）。
- e2e 层（TestTask14HookE2E）：一次性临时仓库（真实 git init＋真实
  hooks/install.py 安装真实钩子，import 闭包 config/bodies/engine/sdk/
  formulas/market 拷贝自真实仓库，verify_staged.py 的 sys.path 兜底即
  临时仓库根），完整叙事——干净生成物提交通过（含 unborn HEAD 初始
  提交）→ 手改被拒（路径＋原因＋修复提示逐条断言）→ 改定义重新生成
  再提交通过（对应修复提示的路径，doc C §7.4:308 回滚/重生成语义）。
- 边界层：仅删 // hash: 行（标记仍在）→ 「缺少 // hash: 头行」拒绝；
  多文件同批手改 → 逐条全部列出；普通（无标记）文件 → 免检通过。

钩子核验的是暂存区（git cat-file blob :<path>）而非工作区；手改被拒后
每个测试都以"重新生成并提交成功"收尾，保证共享仓库无暂存残留、测试
彼此独立、可任意顺序运行。
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.generate import GENERATED_MARK, generate_artifact

# config.generate 的 import 闭包（config.graph → bodies/engine/sdk/
# formulas/market）：verify_staged.py 的 sys.path 兜底＝被核验仓库根，
# 故临时仓库需带全这六个目录才能 import 同一核验语义。
CLOSURE_DIRS = ("config", "bodies", "engine", "sdk", "formulas", "market")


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


def _t14_dsl(name):
    """最小可挂载图（与 tests/test_generate.py 的 _dsl 同构；名字可变，
    改名即改产物——对应"改定义重新生成"的修复路径）。"""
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


class TestHookConstants(unittest.TestCase):
    """钩子与生成器的常量等价（不依赖 git，任何环境可跑）。"""

    def test_fallback_mark_equals_generated_mark(self):
        spec = importlib.util.spec_from_file_location(
            "t14_verify_staged", str(ROOT / "hooks" / "verify_staged.py")
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(GENERATED_MARK, module.FALLBACK_MARK)

    def test_pre_commit_wrapper_is_lf_only(self):
        raw = (ROOT / "hooks" / "pre-commit").read_bytes()
        self.assertNotIn(b"\r", raw, "hooks/pre-commit 必须保持 LF 行尾")


@unittest.skipUnless(shutil.which("git"), "本机无 git，跳过钩子 e2e 测试")
class TestTask14HookE2E(unittest.TestCase):
    """手改产物 → git commit 触发钩子 → 拒绝并提示（14.1 负例，e2e）。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory(prefix="t14_hooks_")
        cls.repo = Path(cls._tmp.name) / "repo"
        cls.repo.mkdir()
        cls._git("init")
        cls._git("config", "user.email", "t14@example.com")
        cls._git("config", "user.name", "t14")
        for dirname in CLOSURE_DIRS:
            shutil.copytree(
                ROOT / dirname,
                cls.repo / dirname,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        # 用真实安装器把真实钩子装入临时仓库（二进制拷贝，不动真实仓库）。
        proc = subprocess.run(
            [sys.executable, str(ROOT / "hooks" / "install.py")],
            cwd=str(cls.repo),
            capture_output=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
        assert (cls.repo / ".git" / "hooks" / "pre-commit").is_file()
        assert (cls.repo / ".git" / "hooks" / "verify_staged.py").is_file()

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def _git(cls, *args):
        proc = subprocess.run(
            ["git"] + list(args), cwd=str(cls.repo), capture_output=True
        )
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

    def _clean_pass(self, filename, target, dsl_name, message):
        """干净生成物提交通过（正控）；返回生成文本。

        git-for-windows 会把 pre-commit 钩子的 stdout 一并重定向到
        stderr，故钩子消息（通过/拒绝）一律在 err 上断言。
        """
        art = generate_artifact(_t14_dsl(dsl_name), target)
        self._write(filename, art["text"])
        rc, out, err = self._commit([filename], message)
        self.assertEqual(0, rc, err)
        self.assertIn("核验通过", err)
        return art["text"]

    def _tampered_rejected(self, filename, tampered, reason, message):
        """手改提交被拒：路径、原因、修复提示逐条断言。"""
        self._write(filename, tampered)
        rc, out, err = self._commit([filename], message)
        self.assertNotEqual(0, rc)
        self.assertIn("拒绝提交", err)
        self.assertIn("检测到手改的生成物", err)
        self.assertIn(filename, err)
        self.assertIn(reason, err)
        self.assertIn("重新生成", err)

    def test_01_initial_commit_library_passes(self):
        """unborn HEAD 首次提交即过钩子（library：python 三引号包裹头）。"""
        self._clean_pass(
            "gen_t14_library.py", "library", "T14init", "initial generated"
        )

    def test_02_hand_append_docs_rejected_then_regen_passes(self):
        """手改追加（docs：裸头）→ 拒绝；改定义重新生成 → 提交通过。"""
        text = self._clean_pass(
            "gen_t14_docs.md", "docs", "T14docsA", "clean docs"
        )
        tampered = text + "手改测试\n"
        self.assertNotEqual(text, tampered)
        self._tampered_rejected(
            "gen_t14_docs.md",
            tampered,
            "与头后内容摘要不一致",
            "tampered docs",
        )
        regen = generate_artifact(_t14_dsl("T14docsB"), "docs")["text"]
        self._write("gen_t14_docs.md", regen)
        rc, out, err = self._commit(["gen_t14_docs.md"], "regen docs")
        self.assertEqual(0, rc, err)
        self.assertIn("核验通过", err)

    def test_03_midbody_insert_ui_package_rejected_then_regen_passes(self):
        """体中插一个字符（ui-package：html 注释包裹头）→ 摘要不一致拒绝。"""
        text = self._clean_pass(
            "gen_t14_index.html", "ui-package", "T14uiA", "clean ui"
        )
        mid = len(text) // 2
        tampered = text[:mid] + "x" + text[mid:]
        self.assertNotEqual(text, tampered)
        self._tampered_rejected(
            "gen_t14_index.html",
            tampered,
            "与头后内容摘要不一致",
            "tampered ui",
        )
        regen = generate_artifact(_t14_dsl("T14uiB"), "ui-package")["text"]
        self._write("gen_t14_index.html", regen)
        rc, out, err = self._commit(["gen_t14_index.html"], "regen ui")
        self.assertEqual(0, rc, err)

    def test_04_execution_plan_tamper_rejected_then_regen_passes(self):
        """execution-plan（json：裸头）手改 → 拒绝；重新生成通过。"""
        text = self._clean_pass(
            "gen_t14_plan.json", "execution-plan", "T14planA", "clean plan"
        )
        mid = len(text) // 2
        tampered = text[:mid] + "x" + text[mid:]
        self._tampered_rejected(
            "gen_t14_plan.json",
            tampered,
            "与头后内容摘要不一致",
            "tampered plan",
        )
        regen = generate_artifact(_t14_dsl("T14planB"), "execution-plan")["text"]
        self._write("gen_t14_plan.json", regen)
        rc, out, err = self._commit(["gen_t14_plan.json"], "regen plan")
        self.assertEqual(0, rc, err)

    def test_05_hash_line_deleted_rejected_then_regen_passes(self):
        """仅删 // hash: 行（标记仍在）→ 「缺少 // hash: 头行」拒绝。"""
        text = self._clean_pass(
            "gen_t14_hash.md", "docs", "T14hashA", "clean hash case"
        )
        lines = text.split("\n")
        hash_idx = [i for i, ln in enumerate(lines) if ln.startswith("// hash:")]
        self.assertEqual(1, len(hash_idx))
        del lines[hash_idx[0]]
        tampered = "\n".join(lines)
        self.assertNotEqual(text, tampered)
        self._tampered_rejected(
            "gen_t14_hash.md", tampered, "缺少 // hash: 头行", "hash line deleted"
        )
        regen = generate_artifact(_t14_dsl("T14hashB"), "docs")["text"]
        self._write("gen_t14_hash.md", regen)
        rc, out, err = self._commit(["gen_t14_hash.md"], "regen hash case")
        self.assertEqual(0, rc, err)

    def test_06_plain_files_pass_without_hook_scanning(self):
        """普通（无标记）文件免检通过——钩子不越界。"""
        self._write("plain_t14.txt", "hello\n")
        self._write("plain_t14.py", "x = 1\n")
        rc, out, err = self._commit(
            ["plain_t14.txt", "plain_t14.py"], "plain files"
        )
        self.assertEqual(0, rc, err)
        self.assertIn("不含生成物标记", err)

    def test_07_multiple_tampered_files_all_reported_then_regen_passes(self):
        """同批两个手改文件 → 逐条全部列出；两文件重新生成同批通过。"""
        docs = self._clean_pass(
            "gen_t14_multi_docs.md", "docs", "T14multiA", "clean multi docs"
        )
        ui = self._clean_pass(
            "gen_t14_multi_ui.html", "ui-package", "T14multiB", "clean multi ui"
        )
        tampered_docs = docs + "手改一\n"
        mid = len(ui) // 2
        tampered_ui = ui[:mid] + "y" + ui[mid:]
        self._write("gen_t14_multi_docs.md", tampered_docs)
        self._write("gen_t14_multi_ui.html", tampered_ui)
        rc, out, err = self._commit(
            ["gen_t14_multi_docs.md", "gen_t14_multi_ui.html"], "tampered multi"
        )
        self.assertNotEqual(0, rc)
        self.assertIn("拒绝提交", err)
        self.assertIn("gen_t14_multi_docs.md", err)
        self.assertIn("gen_t14_multi_ui.html", err)
        self.assertEqual(2, err.count("与头后内容摘要不一致"))
        self._write(
            "gen_t14_multi_docs.md",
            generate_artifact(_t14_dsl("T14multiA2"), "docs")["text"],
        )
        self._write(
            "gen_t14_multi_ui.html",
            generate_artifact(_t14_dsl("T14multiB2"), "ui-package")["text"],
        )
        rc, out, err = self._commit(
            ["gen_t14_multi_docs.md", "gen_t14_multi_ui.html"], "regen multi"
        )
        self.assertEqual(0, rc, err)
        self.assertIn("2 个标记文件", err)


if __name__ == "__main__":
    unittest.main()
