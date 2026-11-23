# -*- coding: utf-8 -*-
"""v4.0 §5/v5.0 §6 确定性产物生成测试：同一定义同哈希、双目标、无头脚本实跑。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.generate import GENERATED_MARK, TARGETS, generate_artifact


def _stream(name, schema):
    return {
        "name": name,
        "schema": schema,
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 8,
    }


def _dsl():
    """最小可挂载图（含 System 挂载必需的 ctl/timer.ticks 系统流）。"""
    return {
        "version": "v1",
        "name": "生成测试",
        "streams": [
            _stream("s", ["demo.in"]),
            _stream("t", ["demo.mapped"]),
            {"name": "ctl", "schema": ["ctrl.timer.register", "ctrl.graph.switch"],
             "key": "subject", "order": "FIFO", "buffer": "Bounded",
             "semantics": "Command", "capacity": 32},
            {"name": "timer.ticks", "schema": ["timer.tick"], "key": "subject",
             "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
             "capacity": 64},
        ],
        "bodies": [
            {"id": "src", "type": "demo_mapper", "subscribe": ["s"], "produce": ["t"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["t"], "produce": []},
        ],
    }


class TestGenerateDeterminism(unittest.TestCase):
    """同一 DSL＋同一目标 → 字节级同一产物（v5.0：生成即产物）。"""

    def test_targets_are_exactly_two(self):
        self.assertEqual(("execution-plan", "headless-script"), TARGETS)

    def test_execution_plan_deterministic(self):
        dsl = _dsl()
        first = generate_artifact(dsl, "execution-plan")
        second = generate_artifact(dsl, "execution-plan")
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(first["text"], second["text"])

    def test_headless_script_deterministic(self):
        dsl = _dsl()
        first = generate_artifact(dsl, "headless-script")
        second = generate_artifact(dsl, "headless-script")
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertEqual(first["text"], second["text"])

    def test_different_dsl_different_hash(self):
        base = _dsl()
        other = _dsl()
        other["bodies"][0]["id"] = "src2"
        self.assertNotEqual(
            generate_artifact(base, "headless-script")["sha256"],
            generate_artifact(other, "headless-script")["sha256"],
        )

    def test_dsl_not_mutated(self):
        import copy

        dsl = _dsl()
        frozen = copy.deepcopy(dsl)
        generate_artifact(dsl, "execution-plan")
        generate_artifact(dsl, "headless-script")
        self.assertEqual(frozen, dsl)

    def test_unknown_target_raises(self):
        with self.assertRaises(ValueError):
            generate_artifact(_dsl(), "bogus")


class TestGeneratedArtifacts(unittest.TestCase):
    """产物形态：GENERATED 头＋源定义摘要；计划包可解析；脚本可独立运行。"""

    def test_header_carries_mark_and_source_digest(self):
        dsl = _dsl()
        for target in TARGETS:
            art = generate_artifact(dsl, target)
            self.assertIn(GENERATED_MARK, art["text"])
            self.assertIn(art["source_digest"], art["text"])
            self.assertEqual(len(art["sha256"]), 64)

    def test_execution_plan_payload_parses(self):
        art = generate_artifact(_dsl(), "execution-plan")
        payload = json.loads(
            art["text"].split("# ============================================================\n")[-1]
        )
        self.assertEqual("execution-plan", payload["kind"])
        self.assertEqual("生成测试", payload["name"])
        for key in ("counts", "body_table", "subscription_table", "timer_registry",
                    "stream_contracts", "snapshot_slots", "execution_plan"):
            self.assertIn(key, payload)

    def test_headless_script_has_no_timestamps(self):
        art = generate_artifact(_dsl(), "headless-script")
        self.assertNotIn("datetime", art["text"])
        self.assertNotIn("time.time()", art["text"])
        self.assertIn("json.loads", art["text"])
        self.assertIn("from run import System", art["text"])

    def test_headless_script_runs_standalone(self):
        art = generate_artifact(_dsl(), "headless-script")
        with tempfile.TemporaryDirectory(prefix="ds_gen_test_") as tmp:
            script = Path(tmp) / "gen_test.py"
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
            self.assertEqual("生成测试", summary["name"])
            self.assertEqual(3, summary["iterations"])
            self.assertGreaterEqual(summary["bodies"], 2)
            self.assertGreaterEqual(summary["streams"], 4)


if __name__ == "__main__":
    unittest.main()
