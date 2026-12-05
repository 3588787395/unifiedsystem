"""tests/test_bench.py — Task 7 压测基线冒烟（小迭代数；输出走临时路径，防覆盖正式基线）。

只钉结构与相对性质：JSON 键集 / 环境字段齐全 / p50 <= p95 / 吞吐 > 0 / 快照字段齐全 /
关键统一体覆盖（factor.momentum、factor.volatility、signal.threshold、portfolio.weights、
risk.gate、risk.drawdown）。不钉绝对吞吐与时延（性能自然波动，报告记录复跑差异）；
计时断言留 >=5x 裕度（实测单跑约 1.5~2.5 s，预算 10 s）。
"""

import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.bench import (
    ADVANCE_STEP,
    DEFAULT_SEED,
    KEY_BODIES,
    run_benchmark,
)

SMOKE_WARMUP = 6
SMOKE_ITERATIONS = 30
SMOKE_SNAPSHOT_RUNS = 8
WALL_BUDGET_SECONDS = 10.0  # 实测单跑约 1.5~2.5 s，留 >=5x 裕度

EXPECTED_TOP_KEYS = {
    "environment",
    "config",
    "throughput",
    "latency",
    "snapshot",
    "generated_at",
}


class BenchSmokeTest(unittest.TestCase):
    maxDiff = None

    def _run_smoke(self):
        started = time.perf_counter()
        result = run_benchmark(
            warmup=SMOKE_WARMUP,
            iterations=SMOKE_ITERATIONS,
            snapshot_runs=SMOKE_SNAPSHOT_RUNS,
            seed=DEFAULT_SEED,
        )
        elapsed = time.perf_counter() - started
        return result, elapsed

    def test_small_iteration_smoke(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            output_path = os.path.join(tmp_dir, "bench_smoke.json")
            started = time.perf_counter()
            result = run_benchmark(
                warmup=SMOKE_WARMUP,
                iterations=SMOKE_ITERATIONS,
                snapshot_runs=SMOKE_SNAPSHOT_RUNS,
                seed=DEFAULT_SEED,
                output_path=output_path,
            )
            elapsed = time.perf_counter() - started
            with open(output_path, "r", encoding="utf-8") as handle:
                from_disk = json.load(handle)
        self.assertLess(elapsed, WALL_BUDGET_SECONDS)
        self.assertEqual(from_disk, result)
        self.assertEqual(set(result), EXPECTED_TOP_KEYS)

        environment = result["environment"]
        for key in ("cpu", "machine", "python_version", "platform"):
            self.assertIn(key, environment)
            self.assertTrue(str(environment[key]).strip())

        config = result["config"]
        self.assertEqual(config["iterations"], SMOKE_ITERATIONS)
        self.assertEqual(config["warmup"], SMOKE_WARMUP)
        self.assertEqual(config["snapshot_runs"], SMOKE_SNAPSHOT_RUNS)
        self.assertEqual(config["seed"], DEFAULT_SEED)
        self.assertEqual(config["advance_step"], ADVANCE_STEP)
        # 任务 8（P8/H24）：三视图体（view.dashboard/log/dynamic_graph）入册 91→94。
        self.assertEqual(config["bodies"], 94)
        # 任务 6（R1）：sys.metrics 恒注册（compile_graph Option B），流数 100 → 101
        # （任务 8 增 view.render 声明流）。
        self.assertEqual(config["streams"], 101)
        self.assertEqual(config["compile"], {"expand": False, "eliminate_pure": True})
        self.assertGreater(config["events_per_iter"], 0.0)

        throughput = result["throughput"]
        self.assertGreater(throughput["events"], 0)
        self.assertGreater(throughput["seconds"], 0.0)
        self.assertGreater(throughput["events_per_sec"], 0.0)

        latency = result["latency"]
        # 任务 6（R1）：基础设施体 sys.monitor/replay 每帧运行，计入延迟采样。
        # 任务 5（P0-1）：设计器六体驻留装配侧——designer 订阅 timer.ticks
        # （autosave/autovalidate 双节拍，BacktestClock 确定性到点），计量帧内
        # 必有采样；采样数 = 图体 + 2 基础设施 + 1 designer。
        self.assertEqual(len(latency), config["bodies"] + 3)
        for body_id in KEY_BODIES:
            self.assertIn(body_id, latency)
        for stats in latency.values():
            self.assertGreaterEqual(stats["n"], 1)
            self.assertGreaterEqual(stats["p95"], stats["p50"])

        snapshot = result["snapshot"]
        self.assertEqual(set(snapshot), {"mean", "p50", "p95", "n"})
        self.assertEqual(snapshot["n"], SMOKE_SNAPSHOT_RUNS)
        self.assertGreaterEqual(snapshot["p95"], snapshot["p50"])
        self.assertGreater(snapshot["mean"], 0.0)

    def test_rerun_structure_stable(self):
        first, first_elapsed = self._run_smoke()
        second, second_elapsed = self._run_smoke()
        self.assertLess(first_elapsed, WALL_BUDGET_SECONDS)
        self.assertLess(second_elapsed, WALL_BUDGET_SECONDS)
        self.assertEqual(set(first), EXPECTED_TOP_KEYS)
        self.assertEqual(set(first), set(second))
        self.assertEqual(first["config"], second["config"])
        self.assertEqual(set(first["latency"]), set(second["latency"]))
        # 任务 6（R1）：装配侧基础设施体（sys.monitor/replay）每帧运行，
        # 计入延迟采样；config["bodies"] 只计编译图体，故采样数 = 图体 + 2。
        # 任务 5（P0-1）：designer 装配体（timer.ticks 双节拍）计量帧内必有
        # 采样，采样数 = 图体 + 3（两次复跑确定性一致）。
        self.assertEqual(len(first["latency"]), first["config"]["bodies"] + 3)
        # 确定性：两次复跑事件数逐次一致；计时指标自然波动，不钉绝对值。
        self.assertEqual(
            first["throughput"]["events"], second["throughput"]["events"]
        )
        for body_id in KEY_BODIES:
            self.assertIn(body_id, first["latency"])
            self.assertIn(body_id, second["latency"])
        for result in (first, second):
            self.assertGreater(result["throughput"]["events_per_sec"], 0.0)
            for stats in result["latency"].values():
                self.assertGreaterEqual(stats["n"], 1)
                self.assertGreaterEqual(stats["p95"], stats["p50"])


if __name__ == "__main__":
    unittest.main()
