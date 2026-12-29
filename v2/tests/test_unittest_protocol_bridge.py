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

    def test_r21_static_suite_is_classified_under_l4(self):
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/test_layers_report.py", "--json"], cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        self.assertIn('"L4": 62', cp.stdout)
        self.assertIn('"L1": 12', cp.stdout)
        self.assertIn('"unclassified": []', cp.stdout)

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

    def test_bootstrap_probe_runtime_loads_all_without_engine(self):
        import json
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/bootstrap_probe.py"], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stderr[-500:])
        d = json.loads(cp.stdout)
        self.assertTrue(d["runtime_load"]["all_ok"])
        self.assertEqual(len(d["runtime_load"]["loaded"]), 17)
        self.assertTrue(all(d["runtime_load"]["loaded"].values()))
        self.assertFalse(d["engine_participates"])

    def test_t28_behavior_comparator_self_test_and_oracle(self):
        import json
        cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/t28_behavior_compare.py"], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        ev = json.loads((ROOT / "v2/evidence/audit/T2-8-handwritten-vs-generated.json").read_text(encoding="utf-8"))
        self.assertTrue(ev["all_equivalent"])
        self.assertTrue(ev["discrimination_self_test"]["all_ok"])
        self.assertTrue(ev["spec_oracle_ok"])

    def test_v10_latency_evidence_under_25ms(self):
        import json
        ev = json.loads((ROOT / "v2/evidence/h-wb/V10-latency.json").read_text(encoding="utf-8"))
        self.assertTrue(ev["all_under_limit"])
        self.assertLess(ev["max_ms"], 25.0)
        self.assertEqual(ev["limit_ms"], 25.0)
        self.assertEqual(len(ev["samples_ms"]), 30)
        self.assertEqual(ev["warmup"], 10)
        self.assertEqual(ev["prewarm_rounds"], 1)
        self.assertEqual(ev["max_attempts"], 5)
        self.assertTrue(1 <= ev["attempts_used"] <= 5)

    def test_stage3_every_template_downstream_or_sink_effect(self):
        import json
        s3 = json.loads((ROOT / "v2/evidence/stage3/live-deploy/live-deploy-evidence.json").read_text(encoding="utf-8"))
        self.assertEqual(len(s3["templates"]), 100)
        for tid, row in s3["templates"].items():
            self.assertTrue(row["live_effect_observed"], tid)
            if row["output_mode"] == "event":
                self.assertGreater(row["live_outputs"], 0, tid)
            else:
                self.assertEqual(row["output_mode"], "sink_side_effect", tid)
                self.assertTrue(row["sink_effect_observed"], tid)

    def test_stage4_four_entries_and_ci_workflow_steps(self):
        import json
        ev = json.loads((ROOT / "v2/evidence/stage4/T4-5-8-four-entry.json").read_text(encoding="utf-8"))
        self.assertTrue(ev["four_entries"]["all_ok"])
        self.assertEqual(ev["four_entries"]["unique_pids"], 4)
        self.assertEqual(ev["four_entries"]["unique_artifact_digests"], 1)
        wf = (ROOT / ".github/workflows/v2-seal.yml").read_text(encoding="utf-8")
        self.assertIn("v2/tools/stage3_live_deploy.py", wf)
        self.assertIn("v2/tools/stage4_independent.py", wf)
