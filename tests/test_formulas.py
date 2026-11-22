# -*- coding: utf-8 -*-
"""formulas 函数公式库单元测试（设计规范 v1.4 §13 验收）。

覆盖：
- family_a：无状态纯函数手算用例（§13.4.1）；
- family_b：增量滚动 vs 批量口径交叉验证（相对误差默认 <= 1e-9；
  P² 为近似算法，单独声明宽松容差）、预热期 None、全等值、NaN 传播、
  单调队列退化、Welford 大常数偏移、状态 JSON 快照往返（引擎恢复语义）；
- family_c：截面变换手算用例，与 bodies.business._cross_section 算术一致；
- family_d：组合优化手算用例（LW2004 / Spinu CCD / Duchi / 高斯-约当）；
- 模块级约定：不依赖 engine、无模块级可变全局状态（§13.10.4）。
"""

from __future__ import annotations

import copy
import json
import math
import os
import random
import subprocess
import sys
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from formulas import family_a, family_b, family_c, family_d  # noqa: E402


def _stream(count, seed=7, lo=50.0, hi=150.0):
    """确定性随机流（测试数据源）。"""
    rng = random.Random(seed)
    return [rng.uniform(lo, hi) for _ in range(count)]


def _rel_close(actual, expected, tol=1e-9):
    """相对误差判定；None 对 None；期望为 0 时退化为绝对误差。"""
    if expected is None or actual is None:
        return actual is None and expected is None
    if expected == 0.0:
        return abs(actual - expected) <= tol
    return abs(actual - expected) / abs(expected) <= tol


def _assert_series_close(testcase, actual, expected, tol=1e-9, label=""):
    """逐点相对误差断言（长度先对齐）。"""
    testcase.assertEqual(
        len(actual), len(expected), f"{label} 长度不一致: {len(actual)} vs {len(expected)}"
    )
    for i, (a, e) in enumerate(zip(actual, expected)):
        testcase.assertTrue(
            _rel_close(a, e, tol),
            f"{label}[{i}]: {a!r} vs {e!r} (tol={tol})",
        )


def _run_step(init_state, step, xs):
    """从初始状态起逐样本步进，返回 (最终状态, y 列表)。"""
    state = init_state
    out = []
    for x in xs:
        state, y = step(state, x)
        out.append(y)
    return state, out


class FamilyAHandTests(unittest.TestCase):
    """family_a 手算用例（§13.4.1）。"""

    def test_clip_scalar(self):
        self.assertEqual(family_a.clip(-1.5), 0.0)
        self.assertEqual(family_a.clip(0.5), 0.5)
        self.assertEqual(family_a.clip(2.0), 1.0)
        self.assertEqual(family_a.clip(-5.0, -2.0, -1.0), -2.0)
        self.assertIsInstance(family_a.clip(0), float)

    def test_sign_and_zero(self):
        self.assertEqual(family_a.sign(3), 1.0)
        self.assertEqual(family_a.sign(-0.001), -1.0)
        self.assertEqual(family_a.sign(0), 0.0)
        self.assertEqual(family_a.sign(-0.0), 0.0)

    def test_sigmoid_tanh_log1p(self):
        self.assertEqual(family_a.sigmoid(0.0), 0.5)
        self.assertLess(family_a.sigmoid(-1.0), 0.5)
        self.assertGreater(family_a.sigmoid(1.0), 0.5)
        self.assertEqual(family_a.tanh(0.0), 0.0)
        self.assertTrue(_rel_close(family_a.tanh(1.0), 0.7615941559557649))
        self.assertEqual(family_a.log1p(0.0), 0.0)
        self.assertTrue(_rel_close(family_a.log1p(1e-10), 1e-10))

    def test_quantile_linear_interp(self):
        data = [1.0, 2.0, 3.0, 4.0]
        self.assertEqual(family_a.quantile(data, 0.0), 1.0)
        self.assertEqual(family_a.quantile(data, 1.0), 4.0)
        self.assertEqual(family_a.quantile(data, 0.5), 2.5)
        self.assertTrue(_rel_close(family_a.quantile(data, 0.25), 1.75))
        self.assertEqual(family_a.quantile([7.0], 0.3), 7.0)
        with self.assertRaises(ValueError):
            family_a.quantile([], 0.5)

    def test_mean_variance_std(self):
        self.assertEqual(family_a.mean([1, 2, 3]), 2.0)
        self.assertTrue(_rel_close(family_a.variance([1, 2, 3]), 2.0 / 3.0))
        self.assertTrue(_rel_close(family_a.std([1, 2, 3]), math.sqrt(2.0 / 3.0)))
        for fn in (family_a.mean, family_a.variance, family_a.std):
            with self.assertRaises(ValueError):
                fn([])

    def test_zscore_zero_variance(self):
        expected = [-math.sqrt(1.5), 0.0, math.sqrt(1.5)]
        _assert_series_close(self, family_a.zscore([1, 2, 3]), expected, 1e-12, "zscore")
        self.assertEqual(family_a.zscore([5, 5, 5]), [0.0, 0.0, 0.0])
        self.assertEqual(family_a.zscore([]), [])

    def test_rank_and_ties(self):
        self.assertEqual(family_a.rank([3, 1, 2]), [2.0, 0.0, 1.0])
        self.assertEqual(family_a.rank([1, 1, 2]), [0.5, 0.5, 2.0])
        self.assertEqual(family_a.rank([]), [])
        self.assertEqual(family_a.rank([7]), [0.0])

    def test_scale_l1(self):
        scaled = family_a.scale([3.0, 4.0], 1.0)
        _assert_series_close(self, scaled, [3.0 / 7.0, 4.0 / 7.0], 1e-12, "scale")
        self.assertEqual(family_a.scale([1.0, -1.0], 2.0), [1.0, -1.0])
        self.assertEqual(family_a.scale([0.0, 0.0], 1.0), [0.0, 0.0])

    def test_demean_and_winsorize(self):
        self.assertEqual(family_a.demean([1, 2, 3]), [-1.0, 0.0, 1.0])
        self.assertEqual(family_a.demean([]), [])
        self.assertEqual(family_a.winsorize([1, 2, 3, 4, 5], 0.25, 0.75), [2.0, 2.0, 3.0, 4.0, 4.0])

    def test_ma_window(self):
        self.assertEqual(family_a.ma([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
        self.assertEqual(family_a.ma([1, 2], 3), [None, None])
        with self.assertRaises(ValueError):
            family_a.ma([1, 2], 0)

    def test_ema_seed(self):
        _assert_series_close(
            self, family_a.ema([1, 2, 3], 2), [1.0, 5.0 / 3.0, 23.0 / 9.0], 1e-12, "ema"
        )
        self.assertEqual(family_a.ema([], 3), [])
        self.assertEqual(family_a.ema([1, 2, 3], 1), [1.0, 2.0, 3.0])

    def test_dema_tema_hand(self):
        # 手算（period=2, alpha=2/3）：
        # e1 = [1, 5/3, 23/9]; e2 = ema(e1) = [1, 13/9, 59/27]; e3 = [1, 35/27, 17/9]
        _assert_series_close(
            self, family_a.dema([1, 2, 3], 2), [1.0, 17.0 / 9.0, 79.0 / 27.0], 1e-12, "dema"
        )
        _assert_series_close(
            self, family_a.tema([1, 2, 3], 2), [1.0, 53.0 / 27.0, 3.0], 1e-12, "tema"
        )

    def test_rsi_hand(self):
        self.assertEqual(family_a.rsi([1, 2, 3, 2], 2), [None, None, 100.0, 50.0])
        self.assertEqual(family_a.rsi([3, 2, 1], 2), [None, None, 0.0])
        self.assertEqual(family_a.rsi([5], 2), [None])

    def test_atr_hand(self):
        result = family_a.atr([10, 11, 12, 13], [9, 10, 11, 11], [9.5, 10.5, 11.5, 10.5], 2)
        _assert_series_close(self, result, [None, 1.25, 1.375, 1.6875], 1e-12, "atr")
        with self.assertRaises(ValueError):
            family_a.atr([1, 2], [1], [1, 2], 2)

    def test_macd_structure(self):
        result = family_a.macd([1, 2, 3], fast=1, slow=2, signal=1)
        self.assertEqual(set(result.keys()), {"macd", "signal", "hist"})
        for key in ("macd", "signal", "hist"):
            self.assertEqual(len(result[key]), 3)
        _assert_series_close(
            self, result["macd"], [None, 1.0 / 3.0, 4.0 / 9.0], 1e-12, "macd"
        )
        _assert_series_close(
            self, result["signal"], [None, 1.0 / 3.0, 4.0 / 9.0], 1e-12, "signal"
        )
        _assert_series_close(self, result["hist"], [None, 0.0, 0.0], 1e-12, "hist")

    def test_bollinger(self):
        bands = family_a.bollinger([1.0, 2.0, 3.0, 4.0, 5.0], window=3, k=1.0)
        # 手算：各 3 点窗口均值 2/3/4，std = sqrt(2/3)
        s3 = math.sqrt(2.0 / 3.0)
        self.assertEqual(bands["mid"][:2], [None, None])
        _assert_series_close(self, bands["mid"][2:], [2.0, 3.0, 4.0], 1e-12, "bollinger.mid")
        _assert_series_close(
            self, bands["upper"][2:], [2.0 + s3, 3.0 + s3, 4.0 + s3], 1e-12, "bollinger.upper"
        )
        _assert_series_close(
            self, bands["lower"][2:], [2.0 - s3, 3.0 - s3, 4.0 - s3], 1e-12, "bollinger.lower"
        )
        # §19.40 批参照交叉验证：中轨 ≡ ma()；带宽 ≡ k*std(窗口)（独立重算）
        data = _stream(30, seed=11)
        w = 6
        cross = family_a.bollinger(data, window=w, k=2.0)
        _assert_series_close(self, cross["mid"], family_a.ma(data, w), 1e-12, "bollinger.mid==ma")
        for i in range(w - 1, len(data)):
            s = family_a.std(data[i - w + 1 : i + 1])
            self.assertAlmostEqual(cross["upper"][i] - cross["mid"][i], 2.0 * s, places=12)
            self.assertAlmostEqual(cross["mid"][i] - cross["lower"][i], 2.0 * s, places=12)

    def test_bollinger_stability(self):
        # 常量序列：窗口 std=0 → 三轨重合
        flat = family_a.bollinger([5.0] * 4, window=2)
        for key in ("upper", "mid", "lower"):
            self.assertEqual(flat[key], [None, 5.0, 5.0, 5.0])
        # NaN 按窗口传播、离开窗口恢复（默认 k=2：[3,4] 窗口 std=0.5）
        poisoned = family_a.bollinger([1.0, float("nan"), 3.0, 4.0], window=2)
        for key in ("upper", "mid", "lower"):
            for i in (1, 2):
                self.assertTrue(math.isnan(poisoned[key][i]), f"{key}[{i}] 须为 NaN")
        self.assertEqual(poisoned["upper"][3], 4.5)
        self.assertEqual(poisoned["mid"][3], 3.5)
        self.assertEqual(poisoned["lower"][3], 2.5)
        # 空输入 / 窗口大于长度 / 非法窗口
        empty = family_a.bollinger([], window=3)
        self.assertEqual(empty, {"upper": [], "mid": [], "lower": []})
        self.assertEqual(family_a.bollinger([1.0, 2.0], window=5)["mid"], [None, None])
        with self.assertRaises(ValueError):
            family_a.bollinger([1.0], window=0)

    def test_cov_corr_beta(self):
        xs = [1.0, 2.0, 3.0]
        self.assertTrue(_rel_close(family_a.cov(xs, [2, 4, 6]), 4.0 / 3.0))
        self.assertTrue(_rel_close(family_a.corr(xs, [2, 4, 6]), 1.0))
        self.assertTrue(_rel_close(family_a.corr(xs, [3, 2, 1]), -1.0))
        self.assertTrue(_rel_close(family_a.beta([2, 4, 6], xs), 2.0))
        self.assertEqual(family_a.corr([5, 5, 5], xs), 0.0)
        with self.assertRaises(ValueError):
            family_a.cov([1, 2], [1])

    def test_tracking_error(self):
        # 手算：差值 [-1, 0, 1] → std = sqrt(2/3)
        self.assertTrue(
            _rel_close(family_a.tracking_error([1.0, 2.0, 3.0], [2.0, 2.0, 2.0]), math.sqrt(2.0 / 3.0))
        )
        # 完全同步 → 0；反向同步 → 2*std
        self.assertEqual(family_a.tracking_error([1.0, 2.0], [1.0, 2.0]), 0.0)
        xs = _stream(30, seed=3)
        self.assertTrue(
            _rel_close(family_a.tracking_error(xs, [-v for v in xs]), 2.0 * family_a.std(xs))
        )
        # §19.40 批参照交叉验证：≡ std(逐点差)（独立重算）＋恒等式 TE² = var(x)+var(y)-2*cov(x,y)
        ys = _stream(30, seed=9)
        diff = [x - y for x, y in zip(xs, ys)]
        self.assertTrue(_rel_close(family_a.tracking_error(xs, ys), family_a.std(diff)))
        identity = family_a.variance(xs) + family_a.variance(ys) - 2.0 * family_a.cov(xs, ys)
        self.assertTrue(_rel_close(family_a.tracking_error(xs, ys) ** 2, identity, 1e-12))

    def test_tracking_error_stability(self):
        # 空序列 / 长度不一致 / NaN 传播 / 单点退化
        with self.assertRaises(ValueError):
            family_a.tracking_error([], [])
        with self.assertRaises(ValueError):
            family_a.tracking_error([1.0, 2.0], [1.0])
        self.assertTrue(math.isnan(family_a.tracking_error([1.0, float("nan")], [0.0, 0.0])))
        self.assertEqual(family_a.tracking_error([4.0], [1.0]), 0.0)
        # 常量对常量（差恒 0）与大幅值稳定性
        self.assertEqual(family_a.tracking_error([7.0, 7.0, 7.0], [7.0, 7.0, 7.0]), 0.0)
        big = [1e8, 2e8, 3e8]
        self.assertTrue(_rel_close(family_a.tracking_error(big, [0.0, 0.0, 0.0]), family_a.std(big)))

    def test_sharpe_sortino(self):
        # r = [-0.01, 0.02, -0.03]：m = -1/150；
        # var = 114/270000 -> sharpe = -sqrt(2/19)；
        # downside = sqrt(1/3000) -> sortino = -sqrt(2/15)
        data = [-0.01, 0.02, -0.03]
        self.assertTrue(_rel_close(family_a.sharpe(data), -math.sqrt(2.0 / 19.0)))
        self.assertTrue(_rel_close(family_a.sortino(data), -math.sqrt(2.0 / 15.0)))
        self.assertEqual(family_a.sharpe([0.01, 0.01]), 0.0)
        self.assertEqual(family_a.sortino([0.01, 0.02]), 0.0)
        with self.assertRaises(ValueError):
            family_a.sharpe([])
        with self.assertRaises(ValueError):
            family_a.sortino([])

    def test_calmar(self):
        # 手算：equity [100,120,60,90]：全期收益 -0.1，最大回撤 -0.5 → calmar = -0.2
        self.assertTrue(_rel_close(family_a.calmar([100.0, 120.0, 60.0, 90.0]), -0.2))
        # 极小回撤精确值：growth = 0.05/100，|dd| = 0.05/100.1 → calmar = 1.001
        self.assertAlmostEqual(family_a.calmar([100.0, 100.1, 100.05]), 1.001, places=12)
        # §19.40 批参照交叉验证：≡ (E_T/E_0 - 1) / |max_drawdown()|（公开函数独立重算）
        rng = random.Random(5)
        equity = [100.0]
        for _ in range(40):
            equity.append(equity[-1] * (1.0 + rng.uniform(-0.05, 0.05)))
        expected = (equity[-1] / equity[0] - 1.0) / abs(family_a.max_drawdown(equity))
        self.assertTrue(_rel_close(family_a.calmar(equity), expected, 1e-12))
        # 单调上涨零回撤 → 0（与 sharpe 零波动返 0 同约）
        self.assertEqual(family_a.calmar([100.0, 110.0, 120.0]), 0.0)

    def test_calmar_stability(self):
        # 不足两点 / 空输入 / 首值非正 / 平坦权益 → 0
        self.assertEqual(family_a.calmar([100.0]), 0.0)
        self.assertEqual(family_a.calmar([]), 0.0)
        self.assertEqual(family_a.calmar([0.0, 50.0]), 0.0)
        self.assertEqual(family_a.calmar([-100.0, -80.0]), 0.0)
        self.assertEqual(family_a.calmar([50.0, 50.0, 50.0]), 0.0)
        # NaN 语义继承 max_drawdown：首值 NaN 走零回撤路径 → 0；中段 NaN 被回撤口径跳过
        self.assertEqual(family_a.calmar([float("nan"), 100.0]), 0.0)
        self.assertEqual(family_a.calmar([100.0, float("nan"), 90.0]), -1.0)
        # 大幅值稳定性：growth = 0.5，|dd| = 0.25 → calmar = 2.0
        self.assertTrue(_rel_close(family_a.calmar([1e6, 2e6, 1.5e6]), 2.0))

    def test_max_drawdown(self):
        self.assertTrue(_rel_close(family_a.max_drawdown([100, 120, 60, 90]), -0.5))
        self.assertEqual(family_a.max_drawdown([1, 2, 3]), 0.0)
        self.assertEqual(family_a.max_drawdown([100]), 0.0)
        self.assertEqual(family_a.max_drawdown([]), 0.0)

    def test_var_cvar_hist(self):
        data = [-0.10, -0.05, 0.0, 0.05]
        self.assertTrue(_rel_close(family_a.var_hist(data), 0.0925))
        self.assertTrue(_rel_close(family_a.cvar_hist(data), 0.10))
        with self.assertRaises(ValueError):
            family_a.var_hist([])
        with self.assertRaises(ValueError):
            family_a.cvar_hist([])

    def test_returns_family(self):
        self.assertTrue(_rel_close(family_a.simple_return(100, 110), 0.1))
        self.assertTrue(_rel_close(family_a.log_return(1.0, math.e), 1.0))
        _assert_series_close(self, family_a.returns([100, 110, 99]), [0.1, -0.1], 1e-12, "returns")
        _assert_series_close(
            self, family_a.log_returns([1.0, 2.0]), [math.log(2.0)], 1e-12, "log_returns"
        )
        self.assertEqual(family_a.roc_series([100, 110, 121], 1), [None, 0.1, 0.1])
        self.assertEqual(family_a.roc_series([100, 110, 121], 2), [None, None, 0.21])
        with self.assertRaises(ValueError):
            family_a.roc_series([1, 2], 0)

    def test_realized_vol(self):
        # 手算：r = [-0.01, 0.02, -0.03] → mean(r²) = 14e-4/3 → rv = 0.01*sqrt(14/3)
        self.assertTrue(
            _rel_close(family_a.realized_vol([-0.01, 0.02, -0.03]), 0.01 * math.sqrt(14.0 / 3.0))
        )
        # 常量流：rv = |c|（与 std 的 0 相区分）
        self.assertTrue(_rel_close(family_a.realized_vol([0.02, 0.02, 0.02]), 0.02))
        self.assertTrue(_rel_close(family_a.realized_vol([-0.05, -0.05]), 0.05))
        # §19.40 批参照交叉验证：恒等式 rv² ≡ mean(r²)（独立重算）；
        # 均值近零大样本上 rv ≈ std()（中心化修正 ~ mean² 可忽略）
        rng = random.Random(13)
        rets = [rng.gauss(0.0, 0.01) for _ in range(2000)]
        self.assertAlmostEqual(
            family_a.realized_vol(rets) ** 2, sum(r * r for r in rets) / len(rets), places=12
        )
        self.assertAlmostEqual(family_a.realized_vol(rets), family_a.std(rets), places=4)

    def test_realized_vol_stability(self):
        with self.assertRaises(ValueError):
            family_a.realized_vol([])
        # NaN 传播
        self.assertTrue(math.isnan(family_a.realized_vol([0.01, float("nan")])))
        # 极大值平方溢出 → inf（IEEE 约定，不崩溃）
        self.assertEqual(family_a.realized_vol([1e200, 1e200]), float("inf"))
        # 极小值平方下溢 → 0（IEEE 约定）
        self.assertEqual(family_a.realized_vol([1e-200, -1e-200]), 0.0)
        # 单点
        self.assertTrue(_rel_close(family_a.realized_vol([0.03]), 0.03))

    def test_ewma_vol(self):
        # 手算（lam=0.5）：r=[0.1, 0.2] → var0=0.01，var1=0.5*0.01+0.5*0.04=0.025
        self.assertEqual(family_a.ewma_vol([0.1], 0.5), [0.1])
        self.assertEqual(family_a.ewma_vol([-0.1], 0.5), [0.1])
        _assert_series_close(
            self, family_a.ewma_vol([0.1, 0.2], 0.5), [0.1, math.sqrt(0.025)], 1e-12, "ewma_vol"
        )
        # §19.40 批参照交叉验证：显式递推独立重算（σ²_t = λσ²_{t-1} + (1-λ)r_t²）
        rng = random.Random(21)
        rets = [rng.gauss(0.0, 0.02) for _ in range(60)]
        lam = 0.94
        var = rets[0] ** 2
        expected = [math.sqrt(var)]
        for r in rets[1:]:
            var = lam * var + (1.0 - lam) * r * r
            expected.append(math.sqrt(var))
        _assert_series_close(self, family_a.ewma_vol(rets, lam), expected, 1e-12, "ewma_vol.cross")
        # 默认 lam=0.94 与显式传参一致；λ→0 极限：估计 ≈ |r_t|（常量幅值流）
        self.assertEqual(family_a.ewma_vol(rets), family_a.ewma_vol(rets, 0.94))
        limit = family_a.ewma_vol([0.02, -0.02] * 30, 1e-9)
        _assert_series_close(self, limit, [0.02] * 60, 1e-8, "ewma_vol.lam0")

    def test_ewma_vol_stability(self):
        # 空序列 / 非法 lam / 单调收敛于常量幅值
        self.assertEqual(family_a.ewma_vol([], 0.9), [])
        with self.assertRaises(ValueError):
            family_a.ewma_vol([0.01], 0.0)
        with self.assertRaises(ValueError):
            family_a.ewma_vol([0.01], 1.0)
        with self.assertRaises(ValueError):
            family_a.ewma_vol([0.01], 1.5)
        const = family_a.ewma_vol([0.01] * 50, 0.94)
        self.assertAlmostEqual(const[-1], 0.01, places=12)
        # NaN 进入方差后永久传播（IEEE 约定）
        nan_out = family_a.ewma_vol([0.01, float("nan"), 0.02], 0.5)
        self.assertEqual(nan_out[0], 0.01)
        self.assertTrue(math.isnan(nan_out[1]))
        self.assertTrue(math.isnan(nan_out[2]))
        # 大幅值不溢出（1e300 < 1.8e308）；平方溢出 → inf 传播，不崩溃
        big = family_a.ewma_vol([1e150, 1e150], 0.94)
        _assert_series_close(self, big, [1e150, 1e150], 1e-9, "ewma_vol.big")
        self.assertEqual(family_a.ewma_vol([1e200], 0.5), [float("inf")])

    def test_garch11_step(self):
        # 手算：σ²_t = ω + α·r²_{t-1} + β·σ²_{t-1}
        # ω=2e-6, α=0.05, β=0.90, r=0.1, prev_var=4e-4:
        # 2e-6 + 0.05*0.01 + 0.9*0.0004 = 2e-6 + 5e-4 + 3.6e-4 = 8.62e-4
        self.assertTrue(
            _rel_close(family_a.garch11_step(0.1, 0.0004, 0.000002, 0.05, 0.90), 8.62e-4)
        )
        # 退化例：α=β=0 → 常数方差 ω（α+β=0<1 成立）
        self.assertEqual(family_a.garch11_step(0.5, 0.0, 1e-4, 0.0, 0.0), 1e-4)
        # §19.40 批参照交叉验证①：随机链逐步独立重算同一公式
        rng = random.Random(33)
        w, a, b = 2e-6, 0.05, 0.90
        r_prev, var_prev = 0.0, 4e-4
        for _ in range(100):
            var_next = family_a.garch11_step(r_prev, var_prev, w, a, b)
            self.assertAlmostEqual(var_next, w + a * r_prev * r_prev + b * var_prev, places=15)
            r_prev = rng.gauss(0.0, 0.02)
            var_prev = var_next
        # §19.40 批参照交叉验证②：r=0 迭代收敛于定点 ω/(1-β) = 2e-5
        var = 0.5
        for _ in range(500):
            var = family_a.garch11_step(0.0, var, w, a, b)
        self.assertTrue(_rel_close(var, 2e-5, 1e-12))

    def test_garch11_step_stability(self):
        # 参数合法性：ω<=0 / α<0 / β<0 / α+β>=1（含边界 IGARCH）/ prev_var<0
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, 0.0, 0.05, 0.90)
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, -1e-6, 0.05, 0.90)
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, 2e-6, -0.01, 0.90)
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, 2e-6, 0.05, -0.10)
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, 2e-6, 0.5, 0.5)  # α+β=1 精确边界
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, 1e-4, 2e-6, 0.5, 0.6)  # α+β>1
        with self.assertRaises(ValueError):
            family_a.garch11_step(0.0, -1e-4, 2e-6, 0.05, 0.90)
        # 合法近边界（α+β=0.99<1）不抛
        self.assertTrue(math.isfinite(family_a.garch11_step(0.0, 1e-4, 2e-6, 0.5, 0.49)))
        # NaN 传播（IEEE，不做静默修复）
        self.assertTrue(math.isnan(family_a.garch11_step(0.01, float("nan"), 2e-6, 0.05, 0.90)))
        self.assertTrue(math.isnan(family_a.garch11_step(float("nan"), 1e-4, 2e-6, 0.05, 0.90)))
        # 极端大幅值不溢出（≈1.4e300 < 1.8e308）
        self.assertTrue(math.isfinite(family_a.garch11_step(1e150, 1e300, 1e-6, 0.05, 0.90)))


class FamilyBIncrementalTests(unittest.TestCase):
    """family_b 增量 vs 批量交叉验证（默认相对误差 <= 1e-9）。"""

    W = 6  # 窗口/周期
    N = 40  # 样本数

    def _batch_window(self, data, w):
        """批量口径参考：第 i 点对应切片 data[i-w+1..i]（未满为 None）。"""
        out = []
        for i in range(len(data)):
            out.append(None if i + 1 < w else data[i - w + 1 : i + 1])
        return out

    def test_rolling_sum_vs_batch(self):
        data = _stream(self.N)
        _, out = _run_step(family_b.rolling_sum_init(self.W), family_b.rolling_sum, data)
        expected = [None if s is None else sum(s) for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out, expected, 1e-9, "rolling_sum")

    def test_rolling_mean_vs_batch(self):
        data = _stream(self.N)
        _, out = _run_step(family_b.rolling_mean_init(self.W), family_b.rolling_mean, data)
        expected = [None if s is None else sum(s) / self.W for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out, expected, 1e-9, "rolling_mean")

    def test_rolling_var_std_vs_batch(self):
        data = _stream(self.N)
        _, out_var = _run_step(family_b.rolling_var_init(self.W), family_b.rolling_var, data)
        expected_var = [None if s is None else family_a.variance(s) for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out_var, expected_var, 1e-9, "rolling_var")
        _, out_std = _run_step(family_b.rolling_std_init(self.W), family_b.rolling_std, data)
        expected_std = [None if s is None else family_a.std(s) for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out_std, expected_std, 1e-9, "rolling_std")

    def test_rolling_zscore_vs_batch(self):
        data = _stream(self.N)
        _, out = _run_step(family_b.rolling_zscore_init(self.W), family_b.rolling_zscore, data)
        expected = []
        for i, s in enumerate(self._batch_window(data, self.W)):
            if s is None:
                expected.append(None)
                continue
            std = family_a.std(s)
            expected.append(0.0 if std <= family_a.EPS else (data[i] - sum(s) / self.W) / std)
        _assert_series_close(self, out, expected, 1e-9, "rolling_zscore")

    def test_rolling_max_min_vs_batch(self):
        data = _stream(self.N)
        _, out_max = _run_step(family_b.rolling_max_init(self.W), family_b.rolling_max, data)
        expected_max = [None if s is None else max(s) for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out_max, expected_max, 1e-12, "rolling_max")
        _, out_min = _run_step(family_b.rolling_min_init(self.W), family_b.rolling_min, data)
        expected_min = [None if s is None else min(s) for s in self._batch_window(data, self.W)]
        _assert_series_close(self, out_min, expected_min, 1e-12, "rolling_min")

    def test_rolling_roc_vs_roc_series(self):
        data = _stream(self.N)
        _, out = _run_step(family_b.rolling_roc_init(self.W), family_b.rolling_roc, data)
        _assert_series_close(self, out, family_a.roc_series(data, self.W - 1), 1e-9, "rolling_roc")

    def test_ema_dema_tema_vs_batch_exact(self):
        data = _stream(self.N)
        _, out_ema = _run_step(family_b.ema_init(self.W), family_b.ema, data)
        self.assertEqual(out_ema, family_a.ema(data, self.W))
        _, out_dema = _run_step(family_b.dema_init(self.W), family_b.dema, data)
        self.assertEqual(out_dema, family_a.dema(data, self.W))
        _, out_tema = _run_step(family_b.tema_init(self.W), family_b.tema, data)
        self.assertEqual(out_tema, family_a.tema(data, self.W))

    def test_rsi_vs_batch(self):
        data = _stream(self.N)
        _, out = _run_step(family_b.rsi_init(self.W), family_b.rsi, data)
        _assert_series_close(self, out, family_a.rsi(data, self.W), 1e-9, "rsi")

    def test_atr_vs_batch(self):
        data = _stream(self.N)
        highs = [x + 2.0 for x in data]
        lows = [x - 2.0 for x in data]
        _, out = _run_step(family_b.atr_init(self.W), family_b.atr, list(zip(highs, lows, data)))
        _assert_series_close(
            self, out, family_a.atr(highs, lows, data, self.W), 1e-9, "atr"
        )

    def test_vwap_hand(self):
        state = family_b.vwap_init()
        state, y1 = family_b.vwap(state, (100.0, 10.0))
        self.assertTrue(_rel_close(y1, 100.0, 1e-12))
        state, y2 = family_b.vwap(state, (110.0, 20.0))
        self.assertTrue(_rel_close(y2, 3200.0 / 30.0, 1e-12))

    def test_p2_first_five_hand(self):
        state = family_b.p2_quantile_init(0.5)
        ys = []
        for x in (3.0, 1.0, 2.0, 10.0, 0.0):
            state, y = family_b.p2_quantile(state, x)
            ys.append(y)
        _assert_series_close(self, ys, [3.0, 2.0, 2.0, 2.5, 2.0], 1e-12, "p2_warmup")
        self.assertEqual(state["markers"], [0.0, 1.0, 2.0, 3.0, 10.0])
        self.assertEqual(state["counts"], [1, 2, 3, 4, 5])
        self.assertEqual(state["points"], [])

    def test_p2_median_large_n(self):
        data = _stream(2000, seed=7, lo=0.0, hi=100.0)
        _, out = _run_step(family_b.p2_quantile_init(0.5), family_b.p2_quantile, data)
        batch = family_a.quantile(data, 0.5)
        self.assertTrue(
            _rel_close(out[-1], batch, 0.05),
            f"P² 中位数 {out[-1]!r} vs 批量 {batch!r} (tol=0.05)",
        )

    def test_p2_p90_large_n(self):
        data = _stream(2000, seed=7, lo=0.0, hi=100.0)
        _, out = _run_step(family_b.p2_quantile_init(0.9), family_b.p2_quantile, data)
        batch = family_a.quantile(data, 0.9)
        self.assertTrue(
            _rel_close(out[-1], batch, 0.15),
            f"P² 0.9 分位 {out[-1]!r} vs 批量 {batch!r} (tol=0.15)",
        )

    def test_p2_ramp_small_n(self):
        state, out = _run_step(family_b.p2_quantile_init(0.5), family_b.p2_quantile, list(range(1, 41)))
        batch = family_a.quantile(list(range(1, 41)), 0.5)
        self.assertTrue(
            _rel_close(out[-1], batch, 0.05),
            f"P² 斜坡末端 {out[-1]!r} vs 批量 {batch!r} (tol=0.05)",
        )
        markers = state["markers"]
        self.assertTrue(all(markers[i] <= markers[i + 1] for i in range(4)), f"标记须非降序: {markers}")


class FamilyBBoundaryTests(unittest.TestCase):
    """family_b 边界：预热 None、全等值、NaN 传播、单调队列、大常数 Welford。"""

    W = 6

    def test_warmup_none_then_first_value(self):
        data = _stream(self.W)
        cases = [
            (family_b.rolling_sum_init(self.W), family_b.rolling_sum),
            (family_b.rolling_mean_init(self.W), family_b.rolling_mean),
            (family_b.rolling_var_init(self.W), family_b.rolling_var),
            (family_b.rolling_std_init(self.W), family_b.rolling_std),
            (family_b.rolling_zscore_init(self.W), family_b.rolling_zscore),
            (family_b.rolling_max_init(self.W), family_b.rolling_max),
            (family_b.rolling_min_init(self.W), family_b.rolling_min),
            (family_b.rolling_roc_init(self.W), family_b.rolling_roc),
        ]
        for init_state, step in cases:
            _, out = _run_step(init_state, step, data)
            for i in range(self.W - 1):
                self.assertIsNone(out[i], f"{step.__name__} 预热期 [{i}] 须为 None")
            self.assertIsInstance(out[self.W - 1], float, f"{step.__name__} 满窗须为 float")

    def test_all_equal_constant_stream(self):
        data = [7.0] * 10
        w = 4
        _, out_sum = _run_step(family_b.rolling_sum_init(w), family_b.rolling_sum, data)
        self.assertEqual(out_sum[-1], 28.0)
        _, out_mean = _run_step(family_b.rolling_mean_init(w), family_b.rolling_mean, data)
        self.assertEqual(out_mean[-1], 7.0)
        _, out_var = _run_step(family_b.rolling_var_init(w), family_b.rolling_var, data)
        self.assertEqual(out_var[-1], 0.0)
        _, out_std = _run_step(family_b.rolling_std_init(w), family_b.rolling_std, data)
        self.assertEqual(out_std[-1], 0.0)
        _, out_z = _run_step(family_b.rolling_zscore_init(w), family_b.rolling_zscore, data)
        self.assertEqual(out_z[-1], 0.0)
        _, out_max = _run_step(family_b.rolling_max_init(w), family_b.rolling_max, data)
        self.assertEqual(out_max[-1], 7.0)
        _, out_min = _run_step(family_b.rolling_min_init(w), family_b.rolling_min, data)
        self.assertEqual(out_min[-1], 7.0)
        _, out_roc = _run_step(family_b.rolling_roc_init(w), family_b.rolling_roc, data)
        self.assertEqual(out_roc[-1], 0.0)

    def test_nan_poisons_cumulative_states(self):
        # NaN 进入累计型状态（和/Welford 矩/EMA 值/Wilder 均值）后永久传播（IEEE 约定）。
        w = 3
        data = [1.0, 2.0, 3.0, 4.0, float("nan"), 6.0, 7.0, 8.0]
        poison_cases = [
            (family_b.rolling_sum_init(w), family_b.rolling_sum),
            (family_b.rolling_mean_init(w), family_b.rolling_mean),
            (family_b.rolling_var_init(w), family_b.rolling_var),
            (family_b.rolling_std_init(w), family_b.rolling_std),
            (family_b.rolling_zscore_init(w), family_b.rolling_zscore),
            (family_b.ema_init(w), family_b.ema),
            (family_b.dema_init(w), family_b.dema),
            (family_b.tema_init(w), family_b.tema),
        ]
        for init_state, step in poison_cases:
            _, out = _run_step(init_state, step, data)
            for i in range(4, len(data)):
                self.assertTrue(
                    math.isnan(out[i]), f"{step.__name__} NaN 须自 [4] 起传播: out[{i}]={out[i]!r}"
                )
        rsi_state, rsi_out = _run_step(family_b.rsi_init(w), family_b.rsi, data)
        # RSI 涨/跌分支对 NaN 变化折算为 (0, 0)（> 0 / < 0 对 NaN 均为 False），
        # 不传播 NaN，且与 family_a.rsi 逐点一致。
        _assert_series_close(self, rsi_out, family_a.rsi(data, w), 1e-12, "rsi_nan")
        self.assertEqual(rsi_out[w:], [100.0] * (len(data) - w))
        bars = [(x + 1.0, x - 1.0, x) for x in data]
        _, atr_out = _run_step(family_b.atr_init(w), family_b.atr, bars)
        self.assertTrue(all(math.isnan(v) for v in atr_out[4:]))
        _, vwap_out = _run_step(family_b.vwap_init(), family_b.vwap, [(x, 10.0) for x in data])
        self.assertTrue(all(math.isnan(v) for v in vwap_out[4:]))

    def test_nan_roc_only_while_in_window(self):
        # roc 只依赖 (x, 最老值)：预热期 None；NaN 进入分子 -> NaN；
        # NaN 成为最老值 -> NaN；NaN 滑出窗口 -> 恢复有限值。
        w = 6
        data = [10.0] * 4 + [float("nan")] + [10.0] * 10  # NaN 在索引 4
        _, out = _run_step(family_b.rolling_roc_init(w), family_b.rolling_roc, data)
        self.assertIsNone(out[4])  # 预热期（第 5 个样本，窗口未满）
        self.assertEqual(out[5], 0.0)  # 首个满窗值（最老值为 data[0]）
        self.assertTrue(math.isnan(out[9]))  # NaN 成为最老值
        self.assertEqual(out[10], 0.0)  # NaN 已滑出，恢复有限值

    def test_monotone_streams(self):
        w = 3
        inc = [1.0, 2.0, 3.0, 4.0, 5.0]
        _, out_max = _run_step(family_b.rolling_max_init(w), family_b.rolling_max, inc)
        self.assertEqual(out_max, [None, None, 3.0, 4.0, 5.0])
        state_min, out_min = _run_step(family_b.rolling_min_init(w), family_b.rolling_min, inc)
        self.assertEqual(out_min, [None, None, 1.0, 2.0, 3.0])
        # 递增流上 max 双端队列只保留最新元素
        state_max, _ = _run_step(family_b.rolling_max_init(w), family_b.rolling_max, inc)
        self.assertEqual(len(state_max["dq"]), 1)

    def test_deque_ties_hand(self):
        w = 3
        _, out_max = _run_step(
            family_b.rolling_max_init(w), family_b.rolling_max, [5.0, 5.0, 3.0, 3.0, 7.0, 7.0]
        )
        self.assertEqual(out_max, [None, None, 5.0, 5.0, 7.0, 7.0])
        _, out_min = _run_step(
            family_b.rolling_min_init(w), family_b.rolling_min, [5.0, 5.0, 7.0, 7.0, 3.0, 3.0]
        )
        self.assertEqual(out_min, [None, None, 5.0, 5.0, 3.0, 3.0])

    def test_welford_large_offset(self):
        # 大常数偏移 + 微小噪声：Welford 不得灾难性消零，与批量两遍法一致。
        w = 8
        noise = _stream(40, seed=7, lo=-1.0, hi=1.0)
        data = [1e9 + u for u in noise]
        _, out = _run_step(family_b.rolling_var_init(w), family_b.rolling_var, data)
        for i in range(len(data)):
            if i + 1 < w:
                self.assertIsNone(out[i])
                continue
            window = data[i - w + 1 : i + 1]
            expected = family_a.variance(window)
            self.assertTrue(
                _rel_close(out[i], expected, 1e-6),
                f"大偏移 rolling_var[{i}]: {out[i]!r} vs {expected!r} (tol=1e-6)",
            )
            self.assertGreater(out[i], 0.0)
            self.assertLess(out[i], 10.0)

    def test_ring_push_evict_values(self):
        state = family_b.ring_init(3)
        self.assertIsNone(family_b.ring_push(state, 1.0)[1])
        self.assertIsNone(family_b.ring_push(state, 2.0)[1])
        self.assertIsNone(family_b.ring_push(state, 3.0)[1])
        self.assertEqual(family_b.ring_values(state), [1.0, 2.0, 3.0])
        state, y = family_b.ring_push(state, 4.0)
        self.assertEqual(y, 1.0)
        self.assertEqual(family_b.ring_values(state), [2.0, 3.0, 4.0])
        state, y = family_b.ring_push(state, 5.0)
        self.assertEqual(y, 2.0)
        self.assertEqual(family_b.ring_values(state), [3.0, 4.0, 5.0])

    def test_window_validation(self):
        with self.assertRaises(ValueError):
            family_b.ring_init(0)
        with self.assertRaises(ValueError):
            family_b.rolling_sum_init(0)
        with self.assertRaises(ValueError):
            family_b.rolling_max_init(0)
        with self.assertRaises(ValueError):
            family_b.rolling_roc_init(0)
        with self.assertRaises(ValueError):
            family_b.ema_init(0)
        with self.assertRaises(ValueError):
            family_b.dema_init(0)
        with self.assertRaises(ValueError):
            family_b.tema_init(0)
        with self.assertRaises(ValueError):
            family_b.rsi_init(0)
        with self.assertRaises(ValueError):
            family_b.atr_init(0)
        with self.assertRaises(ValueError):
            family_b.p2_quantile_init(0.0)
        with self.assertRaises(ValueError):
            family_b.p2_quantile_init(1.0)

    def test_vwap_zero_volume(self):
        state = family_b.vwap_init()
        state, y = family_b.vwap(state, (100.0, 0.0))
        self.assertIsNone(y)
        state, y = family_b.vwap(state, (110.0, 10.0))
        self.assertEqual(y, 110.0)


class FamilyBJsonRoundTripTests(unittest.TestCase):
    """family_b 状态 JSON 快照往返：字节级可持久化、恢复后继续步进。"""

    W = 6

    def _cases(self):
        """返回 (标签, 初始状态, 步函数, 输入序列, 追加输入序列)。"""
        data = _stream(14, seed=11)
        extra = _stream(6, seed=13)
        bars = [(x + 2.0, x - 2.0, x) for x in data]
        extra_bars = [(x + 2.0, x - 2.0, x) for x in extra]
        ticks = [(x, 10.0) for x in data]
        extra_ticks = [(x, 10.0) for x in extra]
        return [
            ("ring", family_b.ring_init(self.W), family_b.ring_push, data, extra),
            ("rolling_sum", family_b.rolling_sum_init(self.W), family_b.rolling_sum, data, extra),
            ("rolling_mean", family_b.rolling_mean_init(self.W), family_b.rolling_mean, data, extra),
            ("rolling_var", family_b.rolling_var_init(self.W), family_b.rolling_var, data, extra),
            ("rolling_std", family_b.rolling_std_init(self.W), family_b.rolling_std, data, extra),
            ("rolling_zscore", family_b.rolling_zscore_init(self.W), family_b.rolling_zscore, data, extra),
            ("rolling_max", family_b.rolling_max_init(self.W), family_b.rolling_max, data, extra),
            ("rolling_min", family_b.rolling_min_init(self.W), family_b.rolling_min, data, extra),
            ("rolling_roc", family_b.rolling_roc_init(self.W), family_b.rolling_roc, data, extra),
            ("ema", family_b.ema_init(self.W), family_b.ema, data, extra),
            ("dema", family_b.dema_init(self.W), family_b.dema, data, extra),
            ("tema", family_b.tema_init(self.W), family_b.tema, data, extra),
            ("rsi", family_b.rsi_init(self.W), family_b.rsi, data, extra),
            ("atr", family_b.atr_init(self.W), family_b.atr, bars, extra_bars),
            ("vwap", family_b.vwap_init(), family_b.vwap, ticks, extra_ticks),
            ("p2", family_b.p2_quantile_init(0.5), family_b.p2_quantile, data, extra),
        ]

    def _assert_json_scalars(self, obj, path="state"):
        if obj is None or isinstance(obj, (bool, int, float, str)):
            return
        if isinstance(obj, list):
            for i, item in enumerate(obj):
                self._assert_json_scalars(item, f"{path}[{i}]")
            return
        if isinstance(obj, dict):
            for key, value in obj.items():
                self.assertIsInstance(key, str)
                self._assert_json_scalars(value, f"{path}.{key}")
            return
        self.fail(f"{path} 含非 JSON 类型: {type(obj)!r}")

    def test_mid_state_roundtrip_and_resume(self):
        for label, init_state, step, xs, extra in self._cases():
            with self.subTest(label=label):
                state, _ = _run_step(init_state, step, xs)
                restored = json.loads(json.dumps(state))
                self.assertEqual(restored, state, f"{label} 快照往返不一致")
                self._assert_json_scalars(restored, label)
                # 恢复态与原状态分别继续步进，输出须逐点一致
                _, out_restored = _run_step(restored, step, extra)
                _, out_original = _run_step(state, step, extra)
                self.assertEqual(
                    out_restored, out_original, f"{label} 恢复后输出不一致"
                )

    def test_p2_long_stream_resume_matches_uninterrupted(self):
        data = _stream(60, seed=17)
        split = 30
        state = family_b.p2_quantile_init(0.5)
        ys_a = []
        for x in data[:split]:
            state, y = family_b.p2_quantile(state, x)
            ys_a.append(y)
        state = json.loads(json.dumps(state))
        for x in data[split:]:
            state, y = family_b.p2_quantile(state, x)
            ys_a.append(y)
        _, ys_b = _run_step(family_b.p2_quantile_init(0.5), family_b.p2_quantile, data)
        self.assertEqual(ys_a, ys_b, "P² 中途快照恢复须与不间断运行逐点一致")


class FamilyCHandTests(unittest.TestCase):
    """family_c 截面变换手算用例。"""

    def test_cross_rank_basic_and_ties(self):
        self.assertEqual(family_c.cross_rank([3.0, 1.0, 2.0]), [2.0, 0.0, 1.0])
        self.assertEqual(family_c.cross_rank([1.0, 1.0, 2.0]), [0.5, 0.5, 2.0])
        self.assertEqual(family_c.cross_rank([]), [])
        self.assertEqual(family_c.cross_rank([7.0]), [0.0])

    def test_cross_rank_matches_family_a(self):
        data = _stream(30, seed=7)
        self.assertEqual(family_c.cross_rank(data), family_a.rank(data))

    def test_cross_zscore_hand(self):
        expected = [-math.sqrt(1.5), 0.0, math.sqrt(1.5)]
        _assert_series_close(self, family_c.cross_zscore([1, 2, 3]), expected, 1e-12, "cross_zscore")
        self.assertEqual(family_c.cross_zscore([5, 5, 5]), [0.0, 0.0, 0.0])
        self.assertEqual(family_c.cross_zscore([]), [])

    def test_cross_zscore_bit_identical_to_business(self):
        # 接线前提：family_c.cross_zscore 与 bodies.business._cross_section 算术逐位一致。
        from bodies import business

        data = _stream(25, seed=7)
        zs = family_c.cross_zscore(data)
        normalized_ref, mean_ref, std_ref = business._cross_section(data)
        self.assertEqual(normalized_ref, [business._round(z, 8) for z in zs])
        self.assertEqual(mean_ref, business._round(sum(data) / len(data), 8))
        self.assertEqual(std_ref, business._round(family_a.std(data), 8))

    def test_industry_neutralize_hand(self):
        out = family_c.industry_neutralize([1.0, 2.0, 3.0, 4.0], ["a", "a", "b", "b"])
        self.assertEqual(out, [-0.5, 0.5, -0.5, 0.5])
        self.assertEqual(family_c.industry_neutralize([1.0], ["x"]), [0.0])
        with self.assertRaises(ValueError):
            family_c.industry_neutralize([1.0, 2.0], ["a"])

    def test_industry_neutralize_group_mean_zero(self):
        data = _stream(30, seed=7)
        groups = ["a", "b", "c"][0:1] * 0 + ["a", "b", "c"]  # 占位保持可读性
        groups = [groups[i % 3] for i in range(30)]
        out = family_c.industry_neutralize(data, groups)
        for g in ("a", "b", "c"):
            members = [v for v, gg in zip(out, groups) if gg == g]
            self.assertLess(abs(sum(members) / len(members)), 1e-12, f"组 {g} 均值须为 0")

    def test_size_neutralize_linear_residuals_zero(self):
        sizes = [1.0, 2.0, 3.0, 4.0]
        values = [2.0 * s + 1.0 for s in sizes]
        out = family_c.size_neutralize(values, sizes)
        for r in out:
            self.assertLess(abs(r), 1e-9, "完全线性关系的残差须为 0")
        with self.assertRaises(ValueError):
            family_c.size_neutralize([1.0, 2.0], [1.0])

    def test_size_neutralize_demean_fallback(self):
        # 尺寸零方差 -> 退化为仅去均值
        out = family_c.size_neutralize([1.0, 3.0], [5.0, 5.0])
        self.assertEqual(out, [-1.0, 1.0])


class FamilyDHandTests(unittest.TestCase):
    """family_d 组合优化手算用例。"""

    def test_risk_parity_diagonal(self):
        out = family_d.risk_parity([[4.0, 0.0], [0.0, 1.0]])
        self.assertEqual(out["status"], "converged")
        self.assertTrue(out["converged"])
        self.assertLessEqual(out["iterations"], 100)
        _assert_series_close(self, out["weights"], [1.0 / 3.0, 2.0 / 3.0], 1e-9, "risk_parity")

    def test_risk_parity_equal_diagonal(self):
        out = family_d.risk_parity([[2.0, 0.0], [0.0, 2.0]])
        _assert_series_close(self, out["weights"], [0.5, 0.5], 1e-12, "risk_parity_eq")
        self.assertTrue(out["converged"])

    def test_risk_parity_degenerate_diagonal(self):
        out = family_d.risk_parity([[0.0, 0.0], [0.0, 1.0]])
        self.assertEqual(out["status"], "degenerate_diagonal")
        self.assertFalse(out["converged"])
        self.assertEqual(out["weights"], [0.5, 0.5])

    def test_risk_parity_budget_normalization_invariance(self):
        w1 = family_d.risk_parity([[1.0, 0.0], [0.0, 1.0]], budget=[2.0, 1.0])["weights"]
        w2 = family_d.risk_parity([[1.0, 0.0], [0.0, 1.0]], budget=[4.0, 2.0])["weights"]
        self.assertEqual(w1, w2)
        _assert_series_close(self, w1, [0.585786437626905, 0.41421356237309503], 1e-12, "rp_budget")

    def test_risk_parity_validation(self):
        with self.assertRaises(ValueError):
            family_d.risk_parity([[1.0, 2.0]])
        with self.assertRaises(ValueError):
            family_d.risk_parity([[1.0, 0.0], [0.0, 1.0]], budget=[1.0])
        with self.assertRaises(ValueError):
            family_d.risk_parity([[1.0, 0.0], [0.0, 1.0]], budget=[1.0, -1.0])

    def test_risk_parity_on_shrunk_cov(self):
        rng = random.Random(7)
        rows = [[rng.gauss(0, 2), rng.gauss(0, 1)] for _ in range(60)]
        lw = family_d.cov_shrinkage(rows)
        out = family_d.risk_parity(lw["cov"])
        self.assertTrue(out["converged"])
        self.assertEqual(sum(out["weights"]), 1.0)
        self.assertGreater(min(out["weights"]), 0.0)

    def test_min_variance_diagonal(self):
        out = family_d.min_variance([[4.0, 0.0], [0.0, 1.0]])
        self.assertEqual(out["status"], "ok")
        _assert_series_close(self, out["weights"], [0.2, 0.8], 1e-12, "min_variance")

    def test_min_variance_singular(self):
        out = family_d.min_variance([[1.0, 1.0], [1.0, 1.0]])
        self.assertEqual(out["status"], "singular")
        self.assertEqual(out["weights"], [0.5, 0.5])

    def test_min_variance_beats_equal_weight(self):
        cov = [[4.0, 0.0], [0.0, 1.0]]

        def port_var(w):
            return sum(w[i] * cov[i][j] * w[j] for i in range(2) for j in range(2))

        w_min = family_d.min_variance(cov)["weights"]
        w_eq = [0.5, 0.5]
        self.assertTrue(_rel_close(port_var(w_min), 0.80, 1e-12))
        self.assertTrue(_rel_close(port_var(w_eq), 1.25, 1e-12))
        self.assertLess(port_var(w_min), port_var(w_eq))

    def test_min_variance_validation(self):
        with self.assertRaises(ValueError):
            family_d.min_variance([[1.0, 2.0]])

    def test_simplex_projection_hand(self):
        self.assertEqual(family_d.simplex_project([2.0, 0.0, 0.0]), [1.0, 0.0, 0.0])
        _assert_series_close(
            self,
            family_d.simplex_project([1.0, 1.0, 1.0]),
            [1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0],
            1e-12,
            "simplex",
        )
        self.assertEqual(family_d.simplex_project([0.5, 0.3, 0.2]), [0.5, 0.3, 0.2])

    def test_simplex_projection_random_property(self):
        rng = random.Random(11)
        for _ in range(20):
            values = [rng.uniform(-1.0, 1.0) for _ in range(5)]
            w = family_d.simplex_project(values)
            self.assertTrue(_rel_close(sum(w), 1.0, 1e-12), f"权重和须为 1: {sum(w)!r}")
            for item in w:
                self.assertGreaterEqual(item, 0.0)

    def test_box_project(self):
        self.assertEqual(family_d.box_project([-1.0, 0.5, 2.0]), [0.0, 0.5, 1.0])
        with self.assertRaises(ValueError):
            family_d.box_project([1.0, 2.0], 1.0, -1.0)

    def test_cov_shrinkage_single_asset(self):
        out = family_d.cov_shrinkage([[1.0], [3.0]])
        self.assertEqual(out["cov"], [[1.0]])
        self.assertEqual(out["rho"], 1.0)
        self.assertEqual(out["mu"], [2.0])
        self.assertEqual((out["n"], out["p"]), (2, 1))

    def test_cov_shrinkage_anti_correlated_full_shrinkage(self):
        out = family_d.cov_shrinkage([[1.0, 0.0], [0.0, 1.0], [1.0, 0.0], [0.0, 1.0]])
        self.assertEqual(out["rho"], 0.0)
        self.assertEqual(out["cov"], [[0.25, -0.25], [-0.25, 0.25]])
        self.assertEqual(out["mu"], [0.5, 0.5])

    def test_cov_shrinkage_spherical_iid_full_shrinkage(self):
        rng = random.Random(7)
        rows = [[rng.gauss(0, 1) for _ in range(3)] for _ in range(60)]
        out = family_d.cov_shrinkage(rows)
        # LW2004 对真球形总体的该样本给出完全收缩（rho 钳制为 1）
        self.assertEqual(out["rho"], 1.0)

    def test_cov_shrinkage_nonspherical_partial_shrinkage(self):
        rng = random.Random(7)
        rows = [[rng.gauss(0, 2), rng.gauss(0, 1)] for _ in range(60)]
        out = family_d.cov_shrinkage(rows)
        self.assertTrue(0.0 < out["rho"] < 0.5, f"rho 应部分收缩: {out['rho']!r}")
        self.assertTrue(_rel_close(out["rho"], 0.09533204662013883, 1e-12))
        self.assertTrue(_rel_close(out["cov"][0][0], 3.7843156768273545, 1e-9))
        self.assertTrue(_rel_close(out["cov"][1][1], 1.006093719189267, 1e-9))

    def test_cov_shrinkage_validation_single_row_and_keys(self):
        out = family_d.cov_shrinkage([[1.0, 2.0]])
        self.assertEqual(set(out.keys()), {"cov", "rho", "mu", "n", "p"})
        # 单行 -> 样本协方差全零，b̄² 与 s̄² 同时为 0 -> rho 钳制为 1
        self.assertEqual(out["cov"], [[0.0, 0.0], [0.0, 0.0]])
        self.assertEqual(out["rho"], 1.0)
        self.assertEqual(out["n"], 1)
        with self.assertRaises(ValueError):
            family_d.cov_shrinkage([])
        with self.assertRaises(ValueError):
            family_d.cov_shrinkage([[1.0, 2.0], [1.0]])

    def test_determinism_double_run(self):
        rng = random.Random(7)
        rows = [[rng.gauss(0, 2), rng.gauss(0, 1)] for _ in range(60)]
        lw1 = family_d.cov_shrinkage(rows)
        lw2 = family_d.cov_shrinkage(rows)
        self.assertEqual(lw1, lw2)
        self.assertEqual(family_d.risk_parity(lw1["cov"]), family_d.risk_parity(lw2["cov"]))


class ModuleConventionTests(unittest.TestCase):
    """模块级约定：无 engine 依赖、无模块级可变全局状态（§13.10.4）。"""

    MODULES = [family_a, family_b, family_c, family_d]

    def test_no_mutable_module_globals(self):
        for module in self.MODULES:
            for name, value in vars(module).items():
                if name.startswith("_"):
                    continue
                if isinstance(value, (types.ModuleType, types.FunctionType, type)):
                    continue
                if name == "__builtins__":
                    continue
                self.assertNotIsInstance(
                    value,
                    (dict, list, set, bytearray),
                    f"{module.__name__}.{name} 是模块级可变全局（§13.10.4 禁止）",
                )

    def test_no_engine_or_numpy_dependency(self):
        script = (
            "import sys\n"
            "import formulas.family_a, formulas.family_b, formulas.family_c, formulas.family_d\n"
            "banned = [name for name in ('engine', 'numpy') if name in sys.modules]\n"
            "assert not banned, banned\n"
            "print('OK')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONUTF8": "1"},
            cwd=str(ROOT),
            timeout=60,
        )
        self.assertEqual(
            proc.returncode, 0, f"独立导入失败: {proc.stderr}\n--- stdout ---\n{proc.stdout}"
        )
        self.assertIn("OK", proc.stdout)

    def test_step_functions_mutate_and_return_same_state(self):
        x = 100.0
        cases = [
            (family_b.ring_init(3), family_b.ring_push, x),
            (family_b.rolling_sum_init(3), family_b.rolling_sum, x),
            (family_b.rolling_mean_init(3), family_b.rolling_mean, x),
            (family_b.rolling_var_init(3), family_b.rolling_var, x),
            (family_b.rolling_std_init(3), family_b.rolling_std, x),
            (family_b.rolling_zscore_init(3), family_b.rolling_zscore, x),
            (family_b.rolling_max_init(3), family_b.rolling_max, x),
            (family_b.rolling_min_init(3), family_b.rolling_min, x),
            (family_b.rolling_roc_init(3), family_b.rolling_roc, x),
            (family_b.ema_init(3), family_b.ema, x),
            (family_b.dema_init(3), family_b.dema, x),
            (family_b.tema_init(3), family_b.tema, x),
            (family_b.rsi_init(3), family_b.rsi, x),
            (family_b.atr_init(3), family_b.atr, (x + 1.0, x - 1.0, x)),
            (family_b.vwap_init(), family_b.vwap, (x, 10.0)),
            (family_b.p2_quantile_init(0.5), family_b.p2_quantile, x),
        ]
        for init_state, step, payload in cases:
            with self.subTest(step=step.__name__):
                before = copy.deepcopy(init_state)
                returned, _ = step(init_state, payload)
                self.assertIs(returned, init_state, f"{step.__name__} 须原地修改并返回同一状态对象")
                self.assertNotEqual(init_state, before, f"{step.__name__} 步进后状态须已更新")

    def test_family_a_purity(self):
        data = _stream(20, seed=7)
        functions = [
            family_a.zscore,
            family_a.rank,
            lambda d: family_a.ma(d, 3),
            lambda d: family_a.ema(d, 3),
            lambda d: family_a.rsi(d, 3),
            lambda d: family_a.bollinger(d, 3),
            lambda d: family_a.tracking_error(d, d),
            family_a.calmar,
            family_a.realized_vol,
            family_a.ewma_vol,
            lambda d: family_a.quantile(d, 0.5),
            family_a.winsorize,
        ]
        for fn in functions:
            original = list(data)
            fn(data)
            self.assertEqual(data, original, f"{getattr(fn, '__name__', 'lambda')} 不得修改输入列表")

    def test_all_exports_exist(self):
        for module in self.MODULES:
            for name in module.__all__:
                self.assertTrue(
                    hasattr(module, name),
                    f"{module.__name__}.__all__ 声明了不存在的导出: {name}",
                )


if __name__ == "__main__":
    unittest.main()
