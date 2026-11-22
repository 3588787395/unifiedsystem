"""生产压测基线：业务图全链路吞吐、关键统一体延迟与快照耗时。

入口模式沿用 tools/lint.py 先例（ROOT 引导 + main() -> int + raise SystemExit(main())）。
装配参数与 run.py:478 一致：compile_graph(BUSINESS_DSL, expand=False, eliminate_pure=True)。
确定性：BacktestClock + 固定 seed（默认 7），无未播种随机；复跑间结构/键集/统一体集合
逐次一致，仅计时指标自然波动（GC/调度噪声）。seed=7 轨迹下订单执行链仅在最初约 30 帧
的爆发窗口内活跃，其后为上游恒稳段（行情/因子/池/权重/指标每帧持续投递），故预热帧数
取小值（6）以让两类工作负载都落入计量段。

三组指标：
- 吞吐：计量段投递到统一体的事件总数（engine.iterate() 返回帧的 deliveries 口径，
  逐统一体逐事件累计）÷ wall 秒；time.perf_counter 计时，预热轮不计入。
- 延迟：把 engine.trace_sink 替换为采样侧车，按引擎 _trace_call 送来的 elapsed_ms
  逐调用采样各统一体 p50/p95/样本数 n（仅计量段采样）；覆盖关键热点统一体
  （factor.momentum / factor.volatility / signal.threshold / portfolio.weights /
  risk.gate / risk.drawdown）及计量段被调用的全部统一体。
  注：DualMaSignalBody 注册类型为 dual_ma（config/graph.py:375 工厂、:2194 TYPE_FACTORIES 注册），仅存在于
  真实图（config/real_graph.py:67），不在 BUSINESS_DSL 内，故本基线无法采样，
  以业务图信号统一体 signal.threshold（SignalThresholdBody）为延迟覆盖对象。
- 快照：终态上重复 M 次引擎每帧字节级快照路径 engine._snapshot()
  （body.snapshot_parts -> store.put + 逐片 sha256，幂等可重复），报告 mean/p50/p95/n。

结果默认写 artifacts/bench/bench_baseline.json（--output 可改，测试写临时路径防覆盖）。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from config.business_graph import BUSINESS_DSL
from engine.time_source import BacktestClock
from run import System

DEFAULT_WARMUP = 6
DEFAULT_ITERATIONS = 240
DEFAULT_SNAPSHOT_RUNS = 50
DEFAULT_SEED = 7
ADVANCE_STEP = 1.2

# 预热帧数取小值（6）：seed=7 确定性轨迹下，订单执行链（weights -> gate -> intent ->
# router -> matcher -> fill -> book -> drawdown）仅在最初约 30 帧的爆发窗口内被调用，
# 预热过长会把该窗口排除在计量段外，导致 risk.gate / risk.drawdown 等关键统一体
# 无延迟样本。预热 6 帧已排除退化的首帧（仅 1 次投递）与冷启动抖动，并让爆发窗口
# 完整落入计量段；400 帧逐桶诊断（record_call iteration 分桶）确认上述调用分布。

DEFAULT_OUTPUT = os.path.join(ROOT, "artifacts", "bench", "bench_baseline.json")

# 关键热点统一体（业务图内存在的延迟覆盖对象；类名映射见 bodies/business.py 与
# config/graph.py 工厂注册表）。DualMaSignalBody 仅真实图，见模块 docstring 说明。
KEY_BODIES = [
    "factor.momentum",
    "factor.volatility",
    "signal.threshold",
    "portfolio.weights",
    "risk.gate",
    "risk.drawdown",
]


class BenchSink:
    """被动 trace 侧车：逐统一体采样每次调用耗时（毫秒）。

    引擎 _deliver 在每次统一体调用后经 _trace_call 送
    record_call(body_id, ..., elapsed_ms, iteration=..., received=...)；
    引擎各 trace 调用点均为被动判空 + 动态查属性，替换 trace_sink 不影响引擎行为。
    采样仅在外部 set_recording(True) 的计量段进行；其余 record_* 一律空实现。
    """

    def __init__(self):
        self.samples: dict[str, list[float]] = {}
        self.recording = False
        self.subscriptions: dict = {}

    def set_recording(self, enabled: bool) -> None:
        self.recording = bool(enabled)

    def record_call(self, body_id, input_count, in_bytes, out_bytes, outputs,
                    elapsed_ms, iteration=None, received=None):
        if self.recording:
            self.samples.setdefault(str(body_id), []).append(float(elapsed_ms))

    def record_event(self, *args, **kwargs):
        pass

    def record_frame(self, *args, **kwargs):
        pass

    def record_snapshot(self, *args, **kwargs):
        pass

    def record_switch(self, *args, **kwargs):
        pass


def _percentile(sorted_samples, ratio: float) -> float:
    """有序样本取分位（最近秩）：index = round(ratio * (n-1))，确定性且 p50 <= p95。"""
    if not sorted_samples:
        return 0.0
    index = int(round(ratio * (len(sorted_samples) - 1)))
    return float(sorted_samples[index])


def _latency_stats(samples) -> dict:
    ordered = sorted(samples)
    return {
        "p50": round(_percentile(ordered, 0.50), 6),
        "p95": round(_percentile(ordered, 0.95), 6),
        "n": len(ordered),
    }


def run_benchmark(warmup=DEFAULT_WARMUP, iterations=DEFAULT_ITERATIONS,
                  snapshot_runs=DEFAULT_SNAPSHOT_RUNS, seed=DEFAULT_SEED,
                  output_path=None) -> dict:
    """跑一次压测并返回指标字典；output_path 给定时另存 JSON（UTF-8, sort_keys）。"""
    system = System(
        clock=BacktestClock(0.0),
        advance_step=ADVANCE_STEP,
        dsl=BUSINESS_DSL,
        seed=seed,
    )
    compiled = system.compiled
    sink = BenchSink()
    system.engine.trace_sink = sink

    # 预热段：不计入吞吐与延迟采样。
    for _ in range(int(warmup)):
        system.clock.advance(ADVANCE_STEP)
        system.engine.iterate()

    # 计量段：吞吐 = 投递事件总数 / wall 秒（perf_counter）。
    sink.set_recording(True)
    events = 0
    started = time.perf_counter()
    for _ in range(int(iterations)):
        system.clock.advance(ADVANCE_STEP)
        frame = system.engine.iterate()
        events += int(frame["deliveries"])
    seconds = time.perf_counter() - started

    # 快照段：终态重复 M 次引擎每帧字节级快照路径（幂等）。
    snap_ms: list[float] = []
    for _ in range(int(snapshot_runs)):
        snap_started = time.perf_counter()
        system.engine._snapshot()
        snap_ms.append((time.perf_counter() - snap_started) * 1000.0)

    latency = {}
    for body_id in sorted(sink.samples):
        latency[body_id] = _latency_stats(sink.samples[body_id])

    ordered_snap = sorted(snap_ms)
    iterations = int(iterations)
    result = {
        "environment": {
            "cpu": platform.processor() or os.environ.get("PROCESSOR_IDENTIFIER", "unknown"),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "platform": platform.platform(),
        },
        "config": {
            "iterations": iterations,
            "warmup": int(warmup),
            "events_per_iter": round(events / iterations, 4) if iterations else 0.0,
            "snapshot_runs": int(snapshot_runs),
            "seed": int(seed),
            "advance_step": ADVANCE_STEP,
            "bodies": len(compiled.bodies),
            "streams": len(compiled.streams),
            "graph": "business",
            "compile": {"expand": False, "eliminate_pure": True},
        },
        "throughput": {
            "events": events,
            "seconds": round(seconds, 6),
            "events_per_sec": round(events / seconds, 3) if seconds > 0 else 0.0,
        },
        "latency": latency,
        "snapshot": {
            "mean": round(sum(ordered_snap) / len(ordered_snap), 6) if ordered_snap else 0.0,
            "p50": round(_percentile(ordered_snap, 0.50), 6),
            "p95": round(_percentile(ordered_snap, 0.95), 6),
            "n": len(ordered_snap),
        },
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if output_path:
        directory = os.path.dirname(os.path.abspath(output_path))
        os.makedirs(directory, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, sort_keys=True, indent=2)
            handle.write("\n")
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="业务图生产压测基线（吞吐 / 关键统一体延迟 / 快照耗时）"
    )
    parser.add_argument("--warmup", type=int, default=DEFAULT_WARMUP,
                        help="预热帧数（不计入指标，默认 %d）" % DEFAULT_WARMUP)
    parser.add_argument("--iterations", type=int, default=DEFAULT_ITERATIONS,
                        help="计量帧数（默认 %d）" % DEFAULT_ITERATIONS)
    parser.add_argument("--snapshot-runs", type=int, default=DEFAULT_SNAPSHOT_RUNS,
                        help="快照重复次数（默认 %d）" % DEFAULT_SNAPSHOT_RUNS)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED,
                        help="行情源随机种子（默认 %d）" % DEFAULT_SEED)
    parser.add_argument("--output", default=DEFAULT_OUTPUT,
                        help="结果 JSON 输出路径（默认 artifacts/bench/bench_baseline.json）")
    args = parser.parse_args(argv)

    if args.warmup < 0 or args.iterations <= 0 or args.snapshot_runs <= 0:
        parser.error("iterations/snapshot-runs 需为正整数，warmup 需为非负整数")

    print("[BENCH] 业务图全链路压测：warmup=%d iterations=%d snapshot_runs=%d seed=%d"
          % (args.warmup, args.iterations, args.snapshot_runs, args.seed))
    result = run_benchmark(
        warmup=args.warmup,
        iterations=args.iterations,
        snapshot_runs=args.snapshot_runs,
        seed=args.seed,
        output_path=args.output,
    )
    config = result["config"]
    throughput = result["throughput"]
    snapshot = result["snapshot"]
    print("[BENCH] 装配：%d 统一体 / %d 流（expand=False, eliminate_pure=True，与 run.py:478 一致）"
          % (config["bodies"], config["streams"]))
    print("[BENCH] 吞吐：%d 事件 / %.3f s = %.1f 事件/秒（deliveries 口径，预热不计入）"
          % (throughput["events"], throughput["seconds"], throughput["events_per_sec"]))
    print("[BENCH] 延迟：计量段共采样 %d 个统一体" % len(result["latency"]))
    for body_id in KEY_BODIES:
        stats = result["latency"].get(body_id)
        if stats is None:
            print("[BENCH] 延迟：%s 无样本" % body_id)
        else:
            print("[BENCH] 延迟：%s p50=%.4f ms p95=%.4f ms n=%d"
                  % (body_id, stats["p50"], stats["p95"], stats["n"]))
    print("[BENCH] 快照：mean=%.4f ms p50=%.4f ms p95=%.4f ms n=%d"
          % (snapshot["mean"], snapshot["p50"], snapshot["p95"], snapshot["n"]))
    print("[BENCH] 结果已写入 %s" % args.output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
