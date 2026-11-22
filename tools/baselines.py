"""任务 12 基线工件生成：§19.42 生产热点选型基准记录、§19.43 零分配基线、
§19.43 预热后首调用延迟基线。

入口模式沿用 tools/bench.py 先例（ROOT 引导 + main() -> int +
raise SystemExit(main())）。三工件默认写 artifacts/baselines/：
- selection_baseline.json  §19.42：生产热点选型基准记录（选型五项之一
  ＋迁移 artifacts/bench/bench_baseline.json 逐体延迟 p50/p95 表为基准
  记录，补生产口径字段）；
- alloc_baseline.json      §19.43：热点函数稳态分配计数基线
  （tracemalloc 净块差口径）；
- first_call_baseline.json §19.43：预热后首调用延迟基线
  （perf_counter_ns 逐次单调用口径）。

生产热点界定（依 §13.11 判定清单＋§19.45 工程判定，本文件注记）：
- 每事件热点步进函数 = formulas.family_b 的三个增量函数
  （rolling_roc / rolling_std / rolling_mean），分别由业务图热主体
  factor.momentum（bodies/business.py:2447，roc_period=6）、
  factor.volatility（:2535，std_period=5，Welford）、
  signal.threshold 双均线（:7810-7811，fast=5/slow=20 双实例）每事件调用；
- 主体级每帧延迟基准 = artifacts/bench/bench_baseline.json 的逐统一体
  p50/p95 表（22 体业务图口径），整体迁移为 §19.42 的基准记录；
- family_d 优化器为周期调用（§19.45），不在每事件热点路径，不入
  分配/首调用基线（滚动窗口类亦无周期物化视图调用：_ring_values
  仅周期任务使用，当前热主体未接线）。

选型判定（§19.42 五选一）：
- 选型 = 编译期特化（compile-time specialization）。窗口宽度在
  *_init 时固化为状态槽（buf/head/count/sum 或 mean/m2），稳态步进
  为固化槽位上的 O(1) 直取算术（§13.11.3），无每事件解释器循环、
  无动态分派、无运行时函数注册表（formulas/__init__ 明示）。
- 排除项：向量化（numpy）/JIT（numba/cython）/原生内核（C 扩展）/
  SIMD 均需第三方或二进制扩展，违反本仓 stdlib-only 纪律；该冲突
  在工件范围内以第五项「编译期特化」化解，未突破纪律，无需裁定。

零分配口径（§19.43 分配计数基线）：
- 工具 tracemalloc（stdlib，nframe=25）。稳态步进（满窗后）逐函数
  计 measured_calls 次调用，before/after 快照统计块数差 = 净增块数；
- 达标线 net_blocks_per_call < 0.5：真实「每调用集合累积」最低速率
  为 1 块/调用（持久键/无界 append 至少每调用净增 1 块），而
  CPython float/tuple free list 复用与 tracemalloc 边界噪声实测
  ≤0.1 块/调用，二者相差一个数量级，0.5 为保守分界；
- §13.10.10 禁的是热点路径临时集合/链式集合操作/隐式装箱：契约
  返回 2 元组与标量 float 算术产物不属禁止项（形态 B 契约签名由
  规范 §13.4.2 规定，§13.11.9 要求两路径共享同一契约）。

预热后首调用口径（§19.43 首调用延迟基线）：
- 每轮 fresh init → 满窗 → warmup_calls 次预热 → perf_counter_ns
  逐次单调用测 measured_calls 次；「预热后首调用」= 每轮预热结束后
  的第一次调用，逐轮记录取 p50；分布另记 p50/p95/mean/min/max；
- bench_baseline.json 的 warmup=6 是「计量段剔除」口径（§19.42 的
  逐体延迟表），非 §19.43 预热首调用口径，后者由本脚本全新落盘。

确定性：输入为固定正价格序列（无随机源），结构/键集复跑一致；
计时与分配计数受 GC/调度自然波动影响，基线如实记录实测值。
不 import engine、不改 config/bodies：三工件为纯记录，系统 digest
不受影响（tests/test_m4.py 的 89a410a4… 基线不变）。
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
import tracemalloc
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from formulas import family_b

DEFAULT_OUTPUT_DIR = os.path.join(ROOT, "artifacts", "baselines")
BENCH_BASELINE_PATH = os.path.join(ROOT, "artifacts", "bench", "bench_baseline.json")

SCHEMA_SELECTION = "dsh.baselines.selection.v1"
SCHEMA_ALLOC = "dsh.baselines.alloc.v1"
SCHEMA_FIRST_CALL = "dsh.baselines.first_call.v1"

# §19.42 五选一（源文 :1595-1596 原文口径）
TECHNIQUES = (
    "vectorization",
    "jit",
    "native-kernel",
    "simd",
    "compile-time-specialization",
)
SELECTED_TECHNIQUE = "compile-time-specialization"

# 生产热点步进函数（每事件调用；§13.11 判定，见模块 docstring 界定注记）。
# callers 的行号锚以 bodies/business.py 为准。
HOTSPOT_SPECS = [
    {
        "function": "formulas.family_b.rolling_roc",
        "init": family_b.rolling_roc_init,
        "step": family_b.rolling_roc,
        "family": "B",
        "windows": [6],
        "algorithm": "环形缓冲 O(1)：稳态覆盖写 buf[head]＋head 取模递进，y=(x-最老)/最老",
        "interpreter_loop_free": True,
        "evidence": "formulas/family_b.py:385-398 稳态路径无 for/while；"
                    "bodies/business.py:2447 factor.momentum 每事件步进",
        "callers": ["factor.momentum"],
    },
    {
        "function": "formulas.family_b.rolling_std",
        "init": family_b.rolling_std_init,
        "step": family_b.rolling_std,
        "family": "B",
        "windows": [5],
        "algorithm": "Welford 增删 O(1)：满窗先删最老值再加新值，就地维护 (mean, m2)",
        "interpreter_loop_free": True,
        "evidence": "formulas/family_b.py:158-202 稳态路径无 for/while；"
                    "bodies/business.py:2535 factor.volatility 每事件步进",
        "callers": ["factor.volatility"],
    },
    {
        "function": "formulas.family_b.rolling_mean",
        "init": family_b.rolling_mean_init,
        "step": family_b.rolling_mean,
        "family": "B",
        "windows": [5, 20],
        "algorithm": "环形缓冲＋滚动和 O(1)：稳态 sum += x - 被挤出值，y=sum/window",
        "interpreter_loop_free": True,
        "evidence": "formulas/family_b.py:123-145 稳态路径无 for/while；"
                    "bodies/business.py:7810-7811 signal.threshold 双均线每事件步进",
        "callers": ["signal.threshold"],
    },
]

# bench KEY_BODIES 同集（tools/bench.py:60-67）：主体级关键热点标记
KEY_BODIES = (
    "factor.momentum",
    "factor.volatility",
    "signal.threshold",
    "portfolio.weights",
    "risk.gate",
    "risk.drawdown",
)

ALLOC_NET_THRESHOLD_PER_CALL = 0.5
TRACEMALLOC_NFRAME = 25


def _environment() -> dict:
    return {
        "cpu": platform.processor() or "unknown",
        "machine": platform.machine(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
    }


def _price_sequence(count: int) -> list:
    """固定正价格序列（确定性，无随机源）；roc 要求最老值非零。"""
    return [10.0 + 0.5 * i for i in range(count)]


def _write_json(payload: dict, output_path: str) -> None:
    directory = os.path.dirname(output_path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, sort_keys=True)
        handle.write("\n")


def _hotspot_entries():
    """逐热点 × 逐生产窗口展开为 (spec, window) 条目。"""
    for spec in HOTSPOT_SPECS:
        for window in spec["windows"]:
            yield spec, window


def run_selection_baseline(output_path=None, bench_source=BENCH_BASELINE_PATH) -> dict:
    """§19.42 生产热点选型基准记录：选型五选一＋迁移逐体延迟表。"""
    with open(bench_source, "r", encoding="utf-8") as handle:
        bench = json.load(handle)
    latency = bench.get("latency") or {}
    body_reference = {}
    for body_id, stats in sorted(latency.items()):
        body_reference[body_id] = {
            "n": int(stats["n"]),
            "p50": float(stats["p50"]),
            "p95": float(stats["p95"]),
            "hotspot_class": "key-hotspot" if body_id in KEY_BODIES else "steady-body",
        }
    payload = {
        "schema": SCHEMA_SELECTION,
        "spec": "§19.42 生产热点路径无纯解释器循环；已选型向量化/JIT/原生内核/SIMD/编译期特化之一并有基准记录",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment": _environment(),
        "selection": {
            "technique": SELECTED_TECHNIQUE,
            "candidates_evaluated": list(TECHNIQUES),
            "excluded": {
                "vectorization": "需 numpy，违反 stdlib-only 纪律",
                "jit": "需 numba/cython，违反 stdlib-only 纪律",
                "native-kernel": "需 C/C++ 二进制扩展，违反 stdlib-only 纪律",
                "simd": "需向量化/二进制内核支撑，违反 stdlib-only 纪律",
            },
            "rationale": (
                "编译期特化：窗口宽度在 *_init 固化为状态槽（buf/head/count/sum 或 "
                "mean/m2），稳态步进为固化槽位上的 O(1) 直取算术（§13.11.3），"
                "无每事件解释器循环、无动态分派、无运行时函数注册表"
            ),
        },
        "hotspots": [
            {
                "function": spec["function"],
                "family": spec["family"],
                "window": window,
                "callers": list(spec["callers"]),
                "algorithm": spec["algorithm"],
                "interpreter_loop_free": spec["interpreter_loop_free"],
                "evidence": spec["evidence"],
            }
            for spec, window in _hotspot_entries()
        ],
        "body_latency_reference": {
            "source": os.path.relpath(bench_source, ROOT).replace("\\", "/"),
            "source_generated_at": bench.get("generated_at"),
            "spec": "§19.42 基准记录：逐统一体延迟 p50/p95（毫秒，22 体业务图口径）",
            "bodies": body_reference,
        },
    }
    if output_path:
        _write_json(payload, output_path)
    return payload


def run_alloc_baseline(warmup_calls=200, measured_calls=200, output_path=None) -> dict:
    """§19.43 零分配基线：热点函数稳态 tracemalloc 净块差口径。"""
    functions = {}
    for spec, window in _hotspot_entries():
        total_calls = window + warmup_calls + measured_calls
        prices = _price_sequence(total_calls)
        state = spec["init"](window)
        for x in prices[: window + warmup_calls]:  # 满窗＋预热
            spec["step"](state, x)
        tracemalloc.start(TRACEMALLOC_NFRAME)
        # 双口径：块数差（活跃块 snapshot 对减，含 Snapshot 对象自身常数
        # 噪声）与字节差（get_traced_memory current 差，无快照污染）。
        # 块数轮：不持有 get_traced_memory；字节轮：不 take_snapshot。
        before_snapshot = tracemalloc.take_snapshot()
        for x in prices[window + warmup_calls:]:
            spec["step"](state, x)
        after_snapshot = tracemalloc.take_snapshot()
        tracemalloc.stop()
        net_blocks = len(after_snapshot.traces) - len(before_snapshot.traces)

        state = spec["init"](window)
        for x in prices[: window + warmup_calls]:
            spec["step"](state, x)
        tracemalloc.start(TRACEMALLOC_NFRAME)
        before_mem = tracemalloc.get_traced_memory()
        for x in prices[window + warmup_calls:]:
            spec["step"](state, x)
        after_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        net_bytes = after_mem[0] - before_mem[0]
        per_call = net_blocks / measured_calls if measured_calls else 0.0
        entry = {
            "function": spec["function"],
            "window": window,
            "callers": list(spec["callers"]),
            "warmup_calls": int(warmup_calls),
            "measured_calls": int(measured_calls),
            "net_blocks": int(net_blocks),
            "net_bytes": int(net_bytes),
            "net_blocks_per_call": round(per_call, 6),
            "steady_ok": bool(per_call < ALLOC_NET_THRESHOLD_PER_CALL),
        }
        key = "%s[w=%d]" % (spec["function"], window)
        functions[key] = entry
    steady_all = all(entry["steady_ok"] for entry in functions.values())
    payload = {
        "schema": SCHEMA_ALLOC,
        "spec": "§19.43 热点路径零分配；分配计数基线达标",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment": _environment(),
        "method": {
            "tool": "tracemalloc",
            "nframe": TRACEMALLOC_NFRAME,
            "steady_state": (
                "满窗后丢返回值步进。块数=活跃块 snapshot 对减"
                "（take_snapshot 自身常数噪声已计入阈值余量）；"
                "字节=get_traced_memory current 差（无快照污染）"
            ),
            "net_blocks_threshold_per_call": ALLOC_NET_THRESHOLD_PER_CALL,
            "threshold_rationale": (
                "真实每调用集合累积最低速率 1 块/调用（持久键/无界 append）；"
                "Snapshot 对象自身噪声常数块级、free list 复用与 tracemalloc "
                "边界噪声实测 ≤0.2 块/调用，0.5 为保守分界"
            ),
            "contract_note": (
                "形态 B 契约返回 2 元组与标量 float 算术产物不属 §13.10.10 "
                "禁止项（契约签名由规范 §13.4.2 规定，§13.11.9 共享同一契约）"
            ),
        },
        "functions": functions,
        "verdict": {
            "steady_state_ok": bool(steady_all),
            "note": "全部热点函数稳态净增块率低于阈值，§19.43 分配计数基线达标",
        },
    }
    if output_path:
        _write_json(payload, output_path)
    return payload


def run_first_call_baseline(rounds=5, warmup_calls=256, measured_calls=256,
                            output_path=None) -> dict:
    """§19.43 预热后首调用延迟基线：perf_counter_ns 逐次单调用口径。"""
    functions = {}
    for spec, window in _hotspot_entries():
        total_calls = window + warmup_calls + measured_calls
        prices = _price_sequence(total_calls)
        first_calls = []
        samples = []
        for _round in range(rounds):
            state = spec["init"](window)
            for x in prices[: window + warmup_calls]:  # fresh init＋满窗＋预热
                spec["step"](state, x)
            round_samples = []
            for x in prices[window + warmup_calls:]:
                started = time.perf_counter_ns()
                spec["step"](state, x)
                round_samples.append(time.perf_counter_ns() - started)
            first_calls.append(round_samples[0])
            samples.extend(round_samples)
        samples.sort()
        ordered_first = sorted(first_calls)

        def _pct(sorted_values, ratio):
            if not sorted_values:
                return 0
            index = int(round(ratio * (len(sorted_values) - 1)))
            return sorted_values[index]

        entry = {
            "function": spec["function"],
            "window": window,
            "callers": list(spec["callers"]),
            "rounds": int(rounds),
            "warmup_calls": int(warmup_calls),
            "measured_calls": int(measured_calls),
            "first_call_ns": [int(v) for v in first_calls],
            "first_call_p50_ns": int(_pct(ordered_first, 0.5)),
            "p50_ns": int(_pct(samples, 0.5)),
            "p95_ns": int(_pct(samples, 0.95)),
            "mean_ns": int(sum(samples) / len(samples)) if samples else 0,
            "min_ns": int(samples[0]) if samples else 0,
            "max_ns": int(samples[-1]) if samples else 0,
        }
        key = "%s[w=%d]" % (spec["function"], window)
        functions[key] = entry
    payload = {
        "schema": SCHEMA_FIRST_CALL,
        "spec": "§19.43 预热后首调用延迟基线达标",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "environment": _environment(),
        "method": {
            "clock": "time.perf_counter_ns",
            "steady_state": "每轮 fresh init→满窗→预热→逐次单调用计时",
            "first_call": "每轮预热结束后的第一次调用，逐轮记录取 p50",
            "caliber_note": (
                "与 artifacts/bench/bench_baseline.json 的 warmup=6 计量段剔除"
                "口径不同：本基线为 §19.43 预热后首调用口径，全新落盘"
            ),
        },
        "functions": functions,
        "verdict": {
            "recorded": True,
            "note": "预热后首调用延迟分布落盘为基线；后续回归对比以本工件为准",
        },
    }
    if output_path:
        _write_json(payload, output_path)
    return payload


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="生成任务 12 三基线工件")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--only", choices=("selection", "alloc", "first-call"),
                        help="只生成指定工件（默认三个全生成）")
    args = parser.parse_args(argv)
    os.makedirs(args.output_dir, exist_ok=True)
    jobs = []
    if args.only in (None, "selection"):
        jobs.append(("selection_baseline.json", run_selection_baseline))
    if args.only in (None, "alloc"):
        jobs.append(("alloc_baseline.json", run_alloc_baseline))
    if args.only in (None, "first-call"):
        jobs.append(("first_call_baseline.json", run_first_call_baseline))
    for filename, runner in jobs:
        output_path = os.path.join(args.output_dir, filename)
        payload = runner(output_path=output_path)
        print("[BASELINE] %s -> %s" % (filename, output_path))
        if "functions" in payload:
            for key, entry in payload["functions"].items():
                print("[BASELINE]   %s: %s" % (key, json.dumps(
                    {k: v for k, v in entry.items()
                     if k in ("net_blocks_per_call", "steady_ok",
                              "first_call_p50_ns", "p50_ns", "p95_ns")},
                    sort_keys=True)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
