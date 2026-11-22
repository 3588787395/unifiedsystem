"""任务 18 单元 4（②VU-14/①F4，规范 13.5.2/13.6.1）：形态 B 增量算法交叉验证。

研究路径（批量重算）vs 生产路径（增量递推）共享同一函数契约——增量侧全部调用
真实 formulas.family_b 函数（禁桩），批量侧为本研究模块内的纯 Python 直接重算。
种子序列（LCG，seed=7）确定可复现；逐前缀比对增量输出与批量重算输出的
max |Δ|，精确增量算法容差 1e-12，P² 近似算法单独宽容差（13.6.1 流式分位＝近似，
Jain & Chlamtac 1985，精度随样本数收敛）。

结果按 (seed, n) 模块级缓存（毫秒级单次成本，/api/xvalidate 按需触发）。
"""

from __future__ import annotations

import time

from formulas import family_b

XVALIDATE_VERSION = "v1"
XVALIDATE_SEED = 7
XVALIDATE_N = 48
XVALIDATE_TOL = 1e-12
XVALIDATE_TOL_APPROX = 0.05

_CACHE: dict[tuple[int, int], dict] = {}


def _series(seed: int = XVALIDATE_SEED, n: int = XVALIDATE_N) -> list[float]:
    """LCG 确定性价格序列：x_{k+1} = (1103515245*x_k + 12345) mod 2^31，映射 [90, 110]。"""
    value = int(seed)
    out = []
    for _ in range(int(n)):
        value = (1103515245 * value + 12345) % (1 << 31)
        out.append(90.0 + 20.0 * (value / float(1 << 31)))
    return out


def _batch_roc(prefix: list[float]) -> float:
    """批量 ROC：取前缀末 6 点（window=6＝滞后 5），y=(末-最老)/最老。"""
    window = prefix[-6:]
    return (window[-1] - window[0]) / window[0]


def _batch_wilder_rsi(closes: list[float], period: int) -> float | None:
    if len(closes) < period + 1:
        return None
    changes = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    gains = [c if c > 0.0 else 0.0 for c in changes]
    losses = [-c if c < 0.0 else 0.0 for c in changes]
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(changes)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
    if avg_loss <= 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    if avg_gain <= 0.0:
        return 0.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def _batch_ema(series: list[float], period: int) -> float | None:
    if not series:
        return None
    alpha = 2.0 / (period + 1.0)
    value = series[0]
    for x in series[1:]:
        value = alpha * x + (1.0 - alpha) * value
    return value


def _batch_quantile(values: list[float], p: float) -> float:
    ordered = sorted(values)
    pos = p * (len(ordered) - 1)
    low = int(pos)
    high = min(low + 1, len(ordered) - 1)
    frac = pos - low
    return ordered[low] * (1.0 - frac) + ordered[high] * frac


def _pair_specs() -> list[dict]:
    """增量侧＝真实 family_b 函数；(window_full, inc_y) 与批量值逐前缀比对。"""
    return [
        {"name": "rolling_sum", "window": 4,
         "init": lambda: family_b.rolling_sum_init(4),
         "step": lambda st, x: family_b.rolling_sum(st, x)[1],
         "batch": lambda s: sum(s[-4:]), "full_from": 4},
        {"name": "rolling_mean", "window": 4,
         "init": lambda: family_b.rolling_mean_init(4),
         "step": lambda st, x: family_b.rolling_mean(st, x)[1],
         "batch": lambda s: sum(s[-4:]) / 4.0, "full_from": 4},
        {"name": "rolling_var_welford", "window": 4,
         "init": lambda: family_b.rolling_var_init(4),
         "step": lambda st, x: family_b.rolling_var(st, x)[1],
         "batch": lambda s: (lambda m: sum((v - m) ** 2 for v in s[-4:]) / 4.0)(sum(s[-4:]) / 4.0),
         "full_from": 4},
        {"name": "rolling_std_welford", "window": 4,
         "init": lambda: family_b.rolling_std_init(4),
         "step": lambda st, x: family_b.rolling_std(st, x)[1],
         "batch": lambda s: (sum((v - (sum(s[-4:]) / 4.0)) ** 2 for v in s[-4:]) / 4.0) ** 0.5,
         "full_from": 4},
        {"name": "rolling_zscore", "window": 4,
         "init": lambda: family_b.rolling_zscore_init(4),
         "step": lambda st, x: family_b.rolling_zscore(st, x)[1],
         "batch": lambda s: (lambda m, sd: (s[-1] - m) / sd if sd > 0 else 0.0)(
             sum(s[-4:]) / 4.0, (sum((v - (sum(s[-4:]) / 4.0)) ** 2 for v in s[-4:]) / 4.0) ** 0.5),
         "full_from": 4},
        {"name": "rolling_max_monotonic_dq", "window": 4,
         "init": lambda: family_b.rolling_max_init(4),
         "step": lambda st, x: family_b.rolling_max(st, x)[1],
         "batch": lambda s: max(s[-4:]), "full_from": 4},
        {"name": "rolling_min_monotonic_dq", "window": 4,
         "init": lambda: family_b.rolling_min_init(4),
         "step": lambda st, x: family_b.rolling_min(st, x)[1],
         "batch": lambda s: min(s[-4:]), "full_from": 4},
        {"name": "rolling_roc", "window": 6,
         "init": lambda: family_b.rolling_roc_init(6),
         "step": lambda st, x: family_b.rolling_roc(st, x)[1],
         "batch": _batch_roc, "full_from": 6},
        {"name": "ema_recursive", "window": 5,
         "init": lambda: family_b.ema_init(5),
         "step": lambda st, x: family_b.ema(st, x)[1],
         "batch": lambda s: _batch_ema(s, 5), "full_from": 1},
        {"name": "rsi_wilder", "window": 5,
         "init": lambda: family_b.rsi_init(5),
         "step": lambda st, x: family_b.rsi(st, x)[1],
         "batch": lambda s: _batch_wilder_rsi(s, 5), "full_from": 6},
        {"name": "vwap_dual_accumulator", "window": 0,
         "init": family_b.vwap_init,
         "step": lambda st, x: family_b.vwap(st, (x, 1.0 + (x - 90.0) / 20.0))[1],
         "batch": lambda s: sum(x * (1.0 + (x - 90.0) / 20.0) for x in s) / sum(1.0 + (x - 90.0) / 20.0 for x in s),
         "full_from": 1},
        {"name": "p2_quantile_approx", "window": 0, "approx": True,
         "init": lambda: family_b.p2_quantile_init(0.5),
         "step": lambda st, x: family_b.p2_quantile(st, x)[1],
         "batch": lambda s: _batch_quantile(s, 0.5), "full_from": 1},
    ]


def run_xvalidate(seed: int = XVALIDATE_SEED, n: int = XVALIDATE_N) -> dict:
    """运行全部交叉验证对：增量（生产路径）vs 批量（研究路径）逐前缀 max |Δ|。"""
    key = (int(seed), int(n))
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    series = _series(seed, n)
    pairs = []
    worst = 0.0
    for spec in _pair_specs():
        state = spec["init"]()
        inc_values: list[float | None] = []
        inc_ns = 0
        for x in series:
            t0 = time.perf_counter_ns()
            y = spec["step"](state, x)
            inc_ns += time.perf_counter_ns() - t0
            inc_values.append(y)
        max_abs_diff = 0.0
        compared = 0
        t0 = time.perf_counter_ns()
        for i in range(1, len(series) + 1):
            if i < spec["full_from"]:
                continue
            expected = inc_values[i - 1]
            if expected is None:
                continue
            batch_value = spec["batch"](series[:i])
            if batch_value is None:
                continue
            max_abs_diff = max(max_abs_diff, abs(float(expected) - float(batch_value)))
            compared += 1
        batch_ns = time.perf_counter_ns() - t0
        tol = XVALIDATE_TOL_APPROX if spec.get("approx") else XVALIDATE_TOL
        error = max_abs_diff
        if spec.get("approx"):
            # 近似算法（P²）容差＝相对误差（13.6.1：精度随样本数收敛）
            error = max(
                (abs(float(inc_values[i - 1]) - float(spec["batch"](series[:i])))
                 / max(1e-12, abs(float(spec["batch"](series[:i])))))
                for i in range(1, len(series) + 1)
                if i >= spec["full_from"] and inc_values[i - 1] is not None
            )
        row = {
            "name": spec["name"],
            "window": spec["window"],
            "compared": compared,
            "tol": tol,
            "max_abs_diff": max_abs_diff,
            "error": error,
            "pass": bool(error <= tol),
            "approx": bool(spec.get("approx", False)),
            "inc_ns": inc_ns,
            "batch_ns": batch_ns,
        }
        pairs.append(row)
        if not spec.get("approx"):
            worst = max(worst, error)
    result = {
        "version": XVALIDATE_VERSION,
        "seed": key[0],
        "n": key[1],
        "tol": XVALIDATE_TOL,
        "tol_approx": XVALIDATE_TOL_APPROX,
        "pairs": pairs,
        "exact_pairs": sum(1 for row in pairs if not row["approx"]),
        "exact_pass": sum(1 for row in pairs if not row["approx"] and row["pass"]),
        "approx_pass": sum(1 for row in pairs if row["approx"] and row["pass"]),
        "all_pass": all(row["pass"] for row in pairs),
        "exact_worst_diff": worst,
    }
    _CACHE[key] = result
    return result
