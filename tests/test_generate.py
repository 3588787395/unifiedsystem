# -*- coding: utf-8 -*-
"""P0-5 七生成目标（doc C §6）测试：确定性、逐目标真实内容、M9 两半、落盘树。

MF-23（spec-review-round1.md:309-311）三点钉死：
- TARGETS 七目标（本文件 test_targets_are_exactly_seven：7 数量 + 名称集合）；
- headless 脚本旧断言（对 from run import System 导入的 assertIn 检查）反转
  为 assertNotIn，并新增 assertIn("// GENERATED - DO NOT EDIT", ...)；
- standalone 真空运行（TemporaryDirectory + cwd=tmp + 不注入 PYTHONPATH）；
  旧的"在仓库内跑"保留并诚实重命名（MF-23）。
M9（spec-review-round1.md:208）：体级 ui=False → ui-package 体表剔除、
headless-script 保留该体——两半都在 TestM9UiOffTargetExclusion 钉死。
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.generate import (
    GENERATED_MARK,
    TARGETS,
    generate_artifact,
    verify_artifact,
    write_artifact_tree,
)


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


def _dsl():
    """最小可挂载图（含 System 挂载必需的 ctl/timer.ticks 系统流）。"""
    return {
        "version": "v1",
        "name": "生成测试",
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


def _m9_dsl():
    """M9 样例：sink 体级 ui=False（其余体缺省全开）。"""
    dsl = _dsl()
    dsl["bodies"][1]["modules"] = {"ui": False}
    return dsl


def _load_module(path: Path, alias: str):
    """从产物文件加载模块（内容级断言用：可 import、属性可读）。"""
    spec = importlib.util.spec_from_file_location(alias, str(path))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestGenerateDeterminism(unittest.TestCase):
    """同一 DSL＋同一目标 → 字节级同一产物（doc C §6.1：生成即产物）。"""

    def test_targets_are_exactly_seven(self):
        self.assertEqual(7, len(TARGETS))
        self.assertEqual(
            {
                "sdk-skeleton",
                "library",
                "headless-script",
                "ui-package",
                "execution-plan",
                "test-stub",
                "docs",
            },
            set(TARGETS),
        )

    def test_each_target_deterministic(self):
        for target in TARGETS:
            with self.subTest(target=target):
                dsl = _dsl()
                first = generate_artifact(dsl, target)
                second = generate_artifact(_dsl(), target)
                self.assertEqual(first["sha256"], second["sha256"])
                self.assertEqual(first["text"], second["text"])

    def test_different_dsl_different_hash(self):
        base = _dsl()
        other = _dsl()
        other["bodies"][0]["id"] = "src2"
        for target in TARGETS:
            with self.subTest(target=target):
                self.assertNotEqual(
                    generate_artifact(base, target)["sha256"],
                    generate_artifact(other, target)["sha256"],
                )

    def test_dsl_not_mutated(self):
        import copy

        dsl = _dsl()
        frozen = copy.deepcopy(dsl)
        for target in TARGETS:
            generate_artifact(dsl, target)
        self.assertEqual(frozen, dsl)

    def test_unknown_target_raises(self):
        with self.assertRaises(ValueError):
            generate_artifact(_dsl(), "bogus")


class TestGeneratedArtifacts(unittest.TestCase):
    """产物形态：头四行原文 + 源定义摘要；计划包可解析；脚本可独立运行。"""

    def test_header_carries_mark_and_source_digest(self):
        dsl = _dsl()
        for target in TARGETS:
            with self.subTest(target=target):
                art = generate_artifact(dsl, target)
                self.assertIn(GENERATED_MARK, art["text"])
                self.assertIn("// source: 生成测试@v1", art["text"])
                self.assertIn("// generator: generator v1", art["text"])
                self.assertIn("// hash: %s" % art["hash"], art["text"])
                self.assertEqual(64, len(art["sha256"]))
                check = verify_artifact(art["text"])
                self.assertTrue(check["ok"], check["reason"])
                self.assertEqual(
                    [GENERATED_MARK, "// source: 生成测试@v1", "// generator: generator v1",
                     "// hash: %s" % art["hash"]],
                    check["header"],
                )

    def test_execution_plan_payload_parses(self):
        art = generate_artifact(_dsl(), "execution-plan")
        payload = json.loads(
            "\n".join(
                line
                for line in art["text"].splitlines()
                if not line.startswith(("//", "#"))
            )
        )
        self.assertEqual("execution-plan", payload["kind"])
        self.assertEqual("生成测试", payload["name"])
        for key in ("counts", "body_table", "subscription_table", "timer_registry",
                    "stream_contracts", "snapshot_slots", "execution_plan"):
            self.assertIn(key, payload)
        # MF-15：四段真实内容，非桩句式——体表含两体、快照槽位含两体、订阅表非空。
        self.assertEqual(2, len(payload["body_table"]))
        self.assertGreaterEqual(len(payload["snapshot_slots"]), 2)
        self.assertTrue(payload["subscription_table"])
        self.assertTrue(payload["stream_contracts"])

    def test_headless_script_has_no_timestamps(self):
        art = generate_artifact(_dsl(), "headless-script")
        self.assertNotIn("datetime", art["text"])
        self.assertIn("json.loads", art["text"])
        self.assertNotIn("from run import System", art["text"])
        self.assertIn("// GENERATED - DO NOT EDIT", art["text"])

    def test_headless_script_runs_standalone(self):
        art = generate_artifact(_dsl(), "headless-script")
        with tempfile.TemporaryDirectory(prefix="ds_gen_test_") as tmp:
            script = Path(tmp) / "gen_test.py"
            script.write_text(art["text"], encoding="utf-8")
            # 真空断言：不依赖 run/引擎仓库路径，也无 PYTHONPATH 注入（MF-23）。
            self.assertNotIn("from run import System", art["text"])
            self.assertNotIn("_find_root", art["text"])
            self.assertNotIn("os.getcwd", art["text"])
            self.assertNotIn(str(ROOT), art["text"])
            env = dict(os.environ)
            env.pop("PYTHONPATH", None)
            proc = subprocess.run(
                [sys.executable, "gen_test.py", "--iterations", "3", "--interval", "0"],
                capture_output=True,
                text=True,
                cwd=tmp,
                env=env,
                timeout=300,
            )
            self.assertEqual(0, proc.returncode, proc.stderr[-500:])
            summary = json.loads(proc.stdout.strip().splitlines()[-1])
            self.assertTrue(summary["ok"])
            self.assertEqual("生成测试", summary["name"])
            self.assertEqual(3, summary["iterations"])
            self.assertGreaterEqual(summary["bodies"], 2)
            self.assertGreaterEqual(summary["streams"], 4)

    def test_headless_script_runs_inside_repo(self):
        # 旧的"在仓库内跑"路径（MF-23：诚实重命名保留，不删；空目录路径由
        # test_headless_script_runs_standalone 覆盖）。
        art = generate_artifact(_dsl(), "headless-script")
        script = Path(tempfile.mkdtemp(prefix="ds_gen_repo_")) / "gen_repo.py"
        script.write_text(art["text"], encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(script), "--iterations", "3", "--interval", "0"],
            capture_output=True,
            text=True,
            cwd=str(ROOT),
            timeout=300,
        )
        self.assertEqual(0, proc.returncode, proc.stderr[-500:])
        summary = json.loads(proc.stdout.strip().splitlines()[-1])
        self.assertTrue(summary["ok"])


class TestTargetContents(unittest.TestCase):
    """MF-15：逐目标真实内容（拒绝"五个新目标返回 // stub"式的空壳）。"""

    def test_sdk_skeleton_contents(self):
        art = generate_artifact(_dsl(), "sdk-skeleton")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sdk_skeleton.py"
            path.write_text(art["text"], encoding="utf-8")
            module = _load_module(path, "sdk_skeleton_under_test")
            # 六项骨架常量（ensure_skeleton 缺省值钉死：version 1.0.0/schemaVersion 1）。
            self.assertEqual("", module.SRC_ROLE)
            self.assertEqual("1.0.0", module.SRC_VERSION)
            self.assertEqual("1", module.SRC_SCHEMA_VERSION)
            self.assertEqual({"signature": {}, "lifecycle": {}, "fnRef": None}, module.SRC_CONTRACT)
            self.assertTrue(module.SRC_MODULES["ui"])
            self.assertEqual({"ref": None, "expr": None}, module.SRC_FN_DECL)
            # state TypedDict（初值形状派生）+ fn 存根可调用。
            self.assertEqual({"processed": int}, module.SrcState.__annotations__)
            self.assertEqual(({"processed": 0}, []), module.fn_src({"processed": 0}, []))

    def test_library_contents(self):
        art = generate_artifact(_dsl(), "library")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "library.py"
            path.write_text(art["text"], encoding="utf-8")
            module = _load_module(path, "library_under_test")
            self.assertEqual(["fn_sink", "fn_src"], sorted(module.__all__))
            # 体函数可调用：内联策略与 headless 同一机器（方法源去 self）。
            from engine.envelope import new_event

            event = new_event("Evt", "demo.in", "alpha", {"n": 2, "subject": "alpha"})
            state, out = module.fn_src({"processed": 0}, [event])
            self.assertEqual({"processed": 1}, state)
            self.assertEqual(1, len(out))
            self.assertEqual("demo.mapped", out[0].kind)
            self.assertEqual(3, out[0].payload["n"])
            state2, out2 = module.fn_sink({"count": 0, "sum": 0}, out)
            self.assertEqual({"count": 1, "sum": 3}, state2)
            self.assertEqual([], out2)

    def test_ui_package_contents(self):
        art = generate_artifact(_dsl(), "ui-package")
        names = [entry["path"] for entry in art["files"]]
        self.assertEqual(["app.js", "index.html"], sorted(names))
        html = art["files"][0]["text"]
        js = art["files"][1]["text"]
        # 渲染契约说明（RenderSnapshotEvent）+ 渲染入口函数。
        self.assertIn("RenderSnapshotEvent 契约", html)
        self.assertIn("view.changed", html)
        self.assertIn("RENDER_SNAPSHOT_EVENT", js)
        self.assertIn("renderBoard", js)
        self.assertIn("applyEvent", js)
        self.assertIn("BODIES", js)
        self.assertIn("STREAM_CONTRACTS", js)
        self.assertIn("TIMER_REGISTRY", js)
        self.assertIn('"src"', js)
        self.assertIn('"sink"', js)

    def test_test_stub_contents(self):
        art = generate_artifact(_dsl(), "test-stub")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test_stub.py"
            path.write_text(art["text"], encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", "-v"],
                capture_output=True,
                text=True,
                cwd=tmp,
                timeout=120,
            )
            self.assertEqual(0, proc.returncode, (proc.stdout + proc.stderr)[-500:])
            self.assertIn("OK (skipped=3)", proc.stdout + proc.stderr)

    def test_docs_contents(self):
        art = generate_artifact(_dsl(), "docs")
        text = art["text"]
        self.assertIn("# 生成测试 — 定义文档", text)
        self.assertIn("# 生成测试 — Schema 文档", text)
        self.assertIn("## 统一体表（2 个）", text)
        self.assertIn("| src |", text)
        self.assertIn("| sink |", text)
        # 编译视图含自动补的 sys.metrics（5 条流契约，非 DSL 声明的 4 条）。
        self.assertIn("## 流 Schema（5 条）", text)
        self.assertIn("- **s**：schema {demo.in}", text)
        self.assertIn("- **sys.metrics**：schema {Mtr}", text)

    def test_headless_script_inline_literals(self):
        art = generate_artifact(_dsl(), "headless-script")
        text = art["text"]
        # 内联五物（doc C §6.2:236）：事件字典/流契约/定时注册/体定义/引擎。
        for literal in ("EVENTS = {", "STREAM_CONTRACTS = [", "TIMER_REGISTRY = [",
                        "BODIES_SPEC = [", "TRIO_SPEC = [", "EXCLUDED_BODIES = ["):
            self.assertIn(literal, text)
        for name in ("def load_config(", "def restore_snapshot_if_any(",
                     "def persist_snapshot(", "class TimerRegistry:",
                     "def _sys_timer_control(", "def _sys_monitor(", "def _sys_replay("):
            self.assertIn(name, text)
        # 拆写避开 test_m0 的全仓引擎类名文本计数（此处只断言生成文本）。
        self.assertIn("class " + "Engine:", text)
        # 三件套对齐 run.System._mount（sys.timer.control/sys.monitor/replay）。
        self.assertIn('"sys.timer.control"', text)
        self.assertIn('"sys.monitor"', text)
        self.assertIn('"replay"', text)


class TestM9UiOffTargetExclusion(unittest.TestCase):
    """M9（spec-review-round1.md:208）：ui=off 剔出 UI 体表，headless 保留。"""

    def test_ui_off_body_excluded_from_ui_package(self):
        art = generate_artifact(_m9_dsl(), "ui-package")
        js = art["files"][1]["text"]
        html = art["files"][0]["text"]
        self.assertIn('"src"', js)
        self.assertNotIn('"sink"', js)
        self.assertNotIn('"sink"', html)

    def test_ui_off_body_kept_in_headless_script(self):
        art = generate_artifact(_m9_dsl(), "headless-script")
        text = art["text"]
        # BODIES_SPEC 由 _py_literal（repr）嵌入：单引号 + Python 字面量。
        self.assertIn("'sink'", text)
        self.assertIn("'ui': False", text)


class TestArtifactTree(unittest.TestCase):
    """3.4 产物落盘：artifacts/<定义名>/<版本>/<目标>/ + manifest（单写者）。"""

    def test_write_artifact_tree_layout_and_manifest(self):
        dsl = _dsl()
        with tempfile.TemporaryDirectory() as tmp:
            out = write_artifact_tree(dsl, base_dir=tmp)
            root = Path(out["root"])
            self.assertEqual(Path(tmp) / "生成测试" / "v1", root)
            for target in TARGETS:
                self.assertTrue((root / target).is_dir(), target)
            self.assertTrue((root / "headless-script" / "headless.py").is_file())
            self.assertTrue((root / "ui-package" / "app.js").is_file())
            self.assertTrue((root / "ui-package" / "index.html").is_file())
            manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual("生成测试", manifest["name"])
            self.assertEqual("v1", manifest["version"])
            self.assertEqual(list(TARGETS), manifest["targets"])
            self.assertEqual(7, len(manifest["artifacts"]))
            # manifest 确定性：键序确定、无时间戳，重写逐字节相同。
            first = (root / "manifest.json").read_bytes()
            write_artifact_tree(dsl, base_dir=tmp)
            self.assertEqual(first, (root / "manifest.json").read_bytes())

    def test_write_artifact_tree_target_subset(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = write_artifact_tree(_dsl(), base_dir=tmp, targets=["docs", "library"])
            root = Path(out["root"])
            self.assertEqual(["docs", "library"], sorted(p.name for p in root.iterdir()
                                                         if p.is_dir()))
            self.assertEqual(["docs", "library"],
                             json.loads((root / "manifest.json").read_text(encoding="utf-8"))["targets"])
        with self.assertRaises(ValueError):
            write_artifact_tree(_dsl(), base_dir=tmp, targets=["bogus"])


class TestGeneratorBodyPlatform(unittest.TestCase):
    """3.6 GeneratorBody（doc C §6.3:242-249）：定义 → 产物 → 产物事件（含哈希）。"""

    def _engine(self):
        from bodies.generator import GeneratorBody
        from engine.bus import EventBus, StreamSpec
        from engine.core import Engine
        from engine.store import StateStore

        bus = EventBus()
        bus.add_stream(StreamSpec(
            name="ctl",
            schema=["ctrl.timer.register", "ctrl.graph.switch",
                    "generate.request", "definition.changed"],
            capacity=32,
        ))
        bus.add_stream(StreamSpec(
            name="sys.artifacts",
            schema=["artifact.generated", "artifact.error"],
            capacity=16,
        ))
        gen = GeneratorBody()
        engine = Engine([gen], bus, StateStore())
        return engine, bus, gen

    def test_generate_request_produces_artifact_event_with_hash(self):
        from engine.envelope import new_event

        engine, bus, gen = self._engine()
        engine.submit(
            "ctl",
            new_event("Evt", "generate.request", "sys.generator",
                      {"definition": _dsl(), "target": "execution-plan"}),
        )
        engine.iterate()
        self.assertEqual(1, gen.state["generated"])
        out = bus.stream("sys.artifacts").peek()
        self.assertEqual(1, len(out))
        art = out[0]
        self.assertEqual("artifact.generated", art.kind)
        self.assertEqual("execution-plan", art.payload["target"])
        self.assertEqual("generator v1", art.payload["generator"])
        self.assertEqual(64, len(art.payload["sha256"]))
        # 产物事件哈希与同 DSL 直调管线一致（单一管线，无第二实现）。
        direct = generate_artifact(_dsl(), "execution-plan")
        self.assertEqual(direct["sha256"], art.payload["sha256"])

    def test_bad_request_produces_artifact_error(self):
        from engine.envelope import new_event

        engine, bus, gen = self._engine()
        engine.submit(
            "ctl",
            new_event("Evt", "generate.request", "sys.generator",
                      {"definition": _dsl(), "target": "bogus"}),
        )
        engine.iterate()
        self.assertEqual(1, gen.state["failed"])
        self.assertEqual(0, gen.state["generated"])
        out = bus.stream("sys.artifacts").peek()
        self.assertEqual(1, len(out))
        self.assertEqual("artifact.error", out[0].kind)
        self.assertIn("未知生成目标", out[0].payload["error"])


if __name__ == "__main__":
    unittest.main()
