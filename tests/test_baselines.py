"""tests/test_baselines.py — 任务 12 基线工件测试（只增文件）。

三工件断言存在与字段完整（§19.42 选型基准记录 / §19.43 零分配基线 /
§19.43 预热后首调用延迟基线，均由 tools/baselines.py 落盘
artifacts/baselines/）：
- selection_baseline.json：选型五选一之一、逐热点无解释器循环、迁移
  bench_baseline.json 逐体延迟表（22 体 p50/p95＋key-hotspot 标记）；
- alloc_baseline.json：热点函数稳态净块率低于 0.5/调用阈值（全达标）；
- first_call_baseline.json：预热后首调用延迟逐轮记录＋分布落盘。

生成器冒烟走临时路径防覆盖正式工件（test_bench.py 先例）；另钉
§19.46 佐证：formulas 与生成器不 import engine（未新增引擎扩展点）。
不触 config/bodies：系统 digest（tests/test_m4.py 89a410a4…）不受影响。
"""

import ast
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.baselines import (
    ALLOC_NET_THRESHOLD_PER_CALL,
    KEY_BODIES,
    SCHEMA_ALLOC,
    SCHEMA_FIRST_CALL,
    SCHEMA_SELECTION,
    TECHNIQUES,
    run_alloc_baseline,
    run_first_call_baseline,
    run_selection_baseline,
)

BASELINES_DIR = os.path.join(ROOT, "artifacts", "baselines")
SELECTION_PATH = os.path.join(BASELINES_DIR, "selection_baseline.json")
ALLOC_PATH = os.path.join(BASELINES_DIR, "alloc_baseline.json")
FIRST_CALL_PATH = os.path.join(BASELINES_DIR, "first_call_baseline.json")
BENCH_PATH = os.path.join(ROOT, "artifacts", "bench", "bench_baseline.json")

EXPECTED_FUNCTIONS = {
    "formulas.family_b.rolling_roc[w=6]",
    "formulas.family_b.rolling_std[w=5]",
    "formulas.family_b.rolling_mean[w=5]",
    "formulas.family_b.rolling_mean[w=20]",
}


def _load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


class BaselinesArtifactsTest(unittest.TestCase):
    maxDiff = None

    def test_three_artifacts_exist_with_schema(self):
        for path, schema in (
            (SELECTION_PATH, SCHEMA_SELECTION),
            (ALLOC_PATH, SCHEMA_ALLOC),
            (FIRST_CALL_PATH, SCHEMA_FIRST_CALL),
        ):
            self.assertTrue(os.path.isfile(path), path)
            payload = _load(path)
            self.assertEqual(schema, payload["schema"], path)
            self.assertTrue(str(payload["spec"]).startswith("§19."), path)
            self.assertIn("generated_at", payload)
            environment = payload["environment"]
            for key in ("cpu", "machine", "python_version", "platform"):
                self.assertIn(key, environment, "%s: %s" % (path, key))
                self.assertTrue(str(environment[key]).strip())

    def test_selection_baseline_fields(self):
        payload = _load(SELECTION_PATH)
        selection = payload["selection"]
        self.assertIn(selection["technique"], TECHNIQUES)
        self.assertEqual(sorted(selection["candidates_evaluated"]), sorted(TECHNIQUES))
        self.assertTrue(selection["rationale"].strip())
        excluded = selection["excluded"]
        for technique in TECHNIQUES:
            if technique != selection["technique"]:
                self.assertIn(technique, excluded, technique)
        hotspots = payload["hotspots"]
        self.assertEqual(
            EXPECTED_FUNCTIONS,
            {"%s[w=%d]" % (h["function"], h["window"]) for h in hotspots},
        )
        for hotspot in hotspots:
            self.assertEqual("B", hotspot["family"])
            self.assertTrue(hotspot["interpreter_loop_free"])
            self.assertTrue(hotspot["algorithm"].strip())
            self.assertTrue(hotspot["evidence"].strip())
            self.assertTrue(hotspot["callers"])
        # 迁移表与 bench_baseline.json 逐体键一致；key 六体标记；p95 >= p50
        with open(BENCH_PATH, "r", encoding="utf-8") as handle:
            bench = json.load(handle)
        reference = payload["body_latency_reference"]
        self.assertEqual("artifacts/bench/bench_baseline.json", reference["source"])
        bodies = reference["bodies"]
        self.assertEqual(set(bodies), set(bench["latency"]))
        for body_id, stats in bodies.items():
            self.assertGreaterEqual(stats["p95"], stats["p50"], body_id)
            expected_class = "key-hotspot" if body_id in KEY_BODIES else "steady-body"
            self.assertEqual(expected_class, stats["hotspot_class"], body_id)
        self.assertEqual(len(KEY_BODIES),
                         sum(1 for s in bodies.values() if s["hotspot_class"] == "key-hotspot"))

    def test_alloc_baseline_fields(self):
        payload = _load(ALLOC_PATH)
        functions = payload["functions"]
        self.assertEqual(EXPECTED_FUNCTIONS, set(functions))
        method = payload["method"]
        self.assertEqual("tracemalloc", method["tool"])
        self.assertEqual(ALLOC_NET_THRESHOLD_PER_CALL,
                         method["net_blocks_threshold_per_call"])
        for key, entry in functions.items():
            self.assertGreater(entry["measured_calls"], 0, key)
            self.assertGreaterEqual(entry["net_blocks"], 0, key)
            self.assertGreaterEqual(entry["net_bytes"], 0, key)
            self.assertLess(entry["net_blocks_per_call"],
                            ALLOC_NET_THRESHOLD_PER_CALL, key)
            self.assertTrue(entry["steady_ok"], key)
        self.assertTrue(payload["verdict"]["steady_state_ok"])

    def test_first_call_baseline_fields(self):
        payload = _load(FIRST_CALL_PATH)
        functions = payload["functions"]
        self.assertEqual(EXPECTED_FUNCTIONS, set(functions))
        self.assertEqual("time.perf_counter_ns", payload["method"]["clock"])
        for key, entry in functions.items():
            self.assertGreaterEqual(entry["rounds"], 1, key)
            self.assertEqual(entry["rounds"], len(entry["first_call_ns"]), key)
            self.assertGreater(entry["first_call_p50_ns"], 0, key)
            self.assertGreater(entry["p50_ns"], 0, key)
            self.assertGreaterEqual(entry["p95_ns"], entry["p50_ns"], key)
            self.assertGreaterEqual(entry["p50_ns"], entry["min_ns"], key)
            self.assertGreaterEqual(entry["max_ns"], entry["p95_ns"], key)
            for sample in entry["first_call_ns"]:
                self.assertGreater(sample, 0, key)
        self.assertTrue(payload["verdict"]["recorded"])

    def test_generator_smoke_writes_tmp_not_official(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            alloc_path = os.path.join(tmp_dir, "alloc_smoke.json")
            first_call_path = os.path.join(tmp_dir, "first_call_smoke.json")
            selection_path = os.path.join(tmp_dir, "selection_smoke.json")
            alloc = run_alloc_baseline(warmup_calls=20, measured_calls=20,
                                       output_path=alloc_path)
            first = run_first_call_baseline(rounds=2, warmup_calls=32,
                                            measured_calls=32,
                                            output_path=first_call_path)
            selection = run_selection_baseline(output_path=selection_path)
            with open(alloc_path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), alloc)
            with open(first_call_path, "r", encoding="utf-8") as handle:
                self.assertEqual(json.load(handle), first)
        # 小参数结构与正式工件同构（键集一致，数值为冒烟口径）
        self.assertEqual(set(alloc), set(_load(ALLOC_PATH)))
        self.assertEqual(set(first), set(_load(FIRST_CALL_PATH)))
        self.assertEqual(set(selection), set(_load(SELECTION_PATH)))
        self.assertEqual(EXPECTED_FUNCTIONS, set(alloc["functions"]))
        self.assertEqual(EXPECTED_FUNCTIONS, set(first["functions"]))
        for key, entry in alloc["functions"].items():
            self.assertLess(entry["net_blocks_per_call"],
                            ALLOC_NET_THRESHOLD_PER_CALL, key)
            self.assertTrue(entry["steady_ok"], key)

    def test_formulas_and_generator_do_not_import_engine(self):
        """§19.46 佐证：函数加速与基线生成不 import engine（无新扩展点）。

        用 ast 解析真实 import 语句；docstring 里的「不 import engine」
        约定叙述不误伤。
        """
        for relative in ("formulas/__init__.py", "formulas/family_a.py",
                         "formulas/family_b.py", "formulas/family_c.py",
                         "formulas/family_d.py", "tools/baselines.py"):
            path = os.path.join(ROOT, *relative.split("/"))
            with open(path, "r", encoding="utf-8") as handle:
                tree = ast.parse(handle.read(), filename=path)
            modules = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    modules.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom):
                    modules.append(node.module or "")
            for module in modules:
                self.assertFalse(
                    module == "engine" or module.startswith("engine."),
                    "%s: import %r" % (relative, module),
                )


if __name__ == "__main__":
    unittest.main()
