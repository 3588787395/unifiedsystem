# -*- coding: utf-8 -*-
"""family_c（形态 C 截面函数）单元测试 —— C 批：cross_corr（§13.4.3 第 5 函数）。

spec.md L10 契约：形态 C 缺 cross_corr（1）＋ §19.40 交叉验证/数值稳定性
测试按新函数补齐。本文件自含（ROOT bootstrap + 自有 helpers）：
- 手算锚（方差取 1/4，全二进制精确值）；
- §19.40（docs/deepseek_text_20261109_27e47a.txt:1591-1592）交叉验证：
  与 family_a.corr 两两独立重算逐格对照（1e-12）；
- 数值稳定性：零方差/单点列/长度校验/NaN 行列传播/大幅值不溢出；
- 纯度按形态适配：cross_corr 为无状态批纯函数（形态裁定见
  formulas/family_c.py docstring），无 step 状态可验，purity 适配为
  确定性双跑 + 输入不变性 + 非列表行容器安全。
"""

from __future__ import annotations

import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from formulas import family_a, family_c  # noqa: E402


def _rel_close(actual, expected, tol=1e-9):
    """相对误差 <= tol（期望 0.0 时退化为绝对误差口径）。"""
    if math.isnan(expected):
        return math.isnan(actual)
    diff = abs(actual - expected)
    scale = max(1.0, abs(expected))
    return diff <= tol * scale


class CrossCorrTests(unittest.TestCase):
    def test_cross_corr(self):
        # 手算锚（方差 1/4，全二进制精确）：完全同向 1.0 / 完全反向 -1.0 / 常量列 0.0
        series = [[1.0, 3.0], [2.0, 6.0], [3.0, 1.0], [5.0, 5.0]]
        self.assertEqual(
            family_c.cross_corr(series),
            [
                [1.0, 1.0, -1.0, 0.0],
                [1.0, 1.0, -1.0, 0.0],
                [-1.0, -1.0, 1.0, 0.0],
                [0.0, 0.0, 0.0, 0.0],
            ],
        )
        # 空截面 → 空矩阵；单序列 → [[1.0]]（常量 → [[0.0]]）
        self.assertEqual(family_c.cross_corr([]), [])
        self.assertEqual(family_c.cross_corr([[1.0, 3.0]]), [[1.0]])
        self.assertEqual(family_c.cross_corr([[7.0, 7.0]]), [[0.0]])
        # §19.40（27e47a:1591-1592）交叉验证：family_a.corr 两两独立重算逐格对照（seed=31, n=6, m=40, 1e-12）
        rng = random.Random(31)
        series = [
            [100.0 * (1.0 + rng.gauss(0.0, 0.02)) for _ in range(40)]
            for _ in range(6)
        ]
        out = family_c.cross_corr(series)
        for i in range(6):
            for j in range(6):
                expected = family_a.corr(series[i], series[j])
                self.assertTrue(
                    _rel_close(out[i][j], expected, 1e-12),
                    f"[{i}][{j}] = {out[i][j]} ≠ family_a.corr = {expected}",
                )
                self.assertEqual(out[i][j], out[j][i])  # 精确对称（同积同序累加）
            self.assertTrue(_rel_close(out[i][i], 1.0, 1e-12))

    def test_cross_corr_stability(self):
        # 常量列/单点列（m=1）：方差 0 → 该行/列全 0.0（含对角），无除零
        self.assertEqual(
            family_c.cross_corr([[1.0, 3.0], [4.0, 4.0]]),
            [[1.0, 0.0], [0.0, 0.0]],
        )
        self.assertEqual(
            family_c.cross_corr([[5.0], [6.0]]),
            [[0.0, 0.0], [0.0, 0.0]],
        )
        # 长度不一致 / 空序列（m=0）→ ValueError（family_a.cov 同约）
        with self.assertRaises(ValueError):
            family_c.cross_corr([[1.0, 2.0], [1.0]])
        with self.assertRaises(ValueError):
            family_c.cross_corr([[]])
        # NaN 所在行/列 IEEE 传播为 NaN，未涉配对不受影响
        series = [[1.0, 2.0, 3.0], [float("nan"), 2.0, 4.0], [3.0, 2.0, 1.0]]
        out = family_c.cross_corr(series)
        for i, j in ((0, 1), (1, 0), (1, 1), (1, 2), (2, 1)):
            self.assertTrue(math.isnan(out[i][j]), f"[{i}][{j}] 须为 NaN")
        for i, j in ((0, 0), (2, 2)):
            self.assertTrue(_rel_close(out[i][j], 1.0, 1e-12))
        for i, j in ((0, 2), (2, 0)):
            self.assertTrue(_rel_close(out[i][j], -1.0, 1e-12))
        # 大幅值：1e150 级序列中心化乘积 1e300 不上溢，相关值仍 ≈ ±1
        # （归一用 sqrt(var_i)*sqrt(var_j)，避免 var_i*var_j = 1e600 上溢）
        big = [[1e150, -1e150], [1e150, -1e150], [-1e150, 1e150]]
        out = family_c.cross_corr(big)
        for row in out:
            for value in row:
                self.assertFalse(math.isinf(value))
                self.assertTrue(_rel_close(abs(value), 1.0, 1e-12))


class CrossCorrPurityTests(unittest.TestCase):
    def test_cross_corr_purity(self):
        # 形态适配说明：cross_corr 为无状态批纯函数（形态裁定见
        # family_c.py docstring），无 step 状态可验，purity 适配为
        # 确定性双跑 + 输入不变性 + 行容器无关性。
        rng = random.Random(37)
        series = [[rng.gauss(0.0, 1.0) for _ in range(8)] for _ in range(3)]
        snapshot = [list(row) for row in series]
        first = family_c.cross_corr(series)
        self.assertEqual(first, family_c.cross_corr(series))  # 确定性双跑
        self.assertEqual([list(r) for r in series], snapshot)  # 输入不变
        # 行可为元组等任意可迭代容器（内部复制，不修改输入）
        self.assertEqual(
            family_c.cross_corr([(1.0, 3.0), (2.0, 6.0)]),
            [[1.0, 1.0], [1.0, 1.0]],
        )


if __name__ == "__main__":
    unittest.main()
