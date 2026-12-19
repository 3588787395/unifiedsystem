"""统一测试协议桥：让 `unittest discover -s v2/tests` 不再发现 0 用例。

v2 套件本体是 pytest 函数式测试；本用例在 unittest 发现路径下验证 pytest 能收集到全量用例，
从而让旧协议入口不静默变成 0 用例（不重复执行套件，避免递归）。
"""
from __future__ import annotations
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class V2PytestProtocolBridge(unittest.TestCase):
    def test_pytest_collects_full_v2_suite(self):
        cp = subprocess.run([sys.executable, "-X", "utf8", "-m", "pytest", "v2/tests", "--collect-only", "-q"],
                            cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        collected = [line for line in cp.stdout.splitlines() if "::test_" in line or "::V2PytestProtocolBridge::" in line]
        self.assertGreaterEqual(len(collected), 500, f"pytest 只收集到 {len(collected)} 个用例")

    def test_ci_r1_r7_gate_passes(self):
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/ci_r1_r7.py"], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        self.assertIn('"ok": true', cp.stdout)

    def test_test_first_gate_manifest_ok(self):
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/test_first_gate.py", "check"], cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)

    def test_loc_budgets_ok(self):
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/loc.py"], cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)

    def test_stage3_stage4_evidence_ok(self):
        import json
        s3 = json.loads((ROOT / "v2/evidence/stage3/live-deploy/live-deploy-evidence.json").read_text(encoding="utf-8"))
        s4 = json.loads((ROOT / "v2/evidence/stage4/independent-bootstrap-rollback.json").read_text(encoding="utf-8"))
        self.assertTrue(s3["summary"]["all_done"])
        self.assertEqual(s3["summary"]["templates_event_output"] + s3["summary"]["templates_sink_side_effect"], 100)
        self.assertEqual(s3["summary"]["templates_zero_unexpected_output"], [])
        self.assertTrue(s4["summary"]["all_ok"])
        self.assertTrue(s4["summary"]["runtime_load_all_ok"])
