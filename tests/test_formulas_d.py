# -*- coding: utf-8 -*-
"""family_d（形态 D 组合优化）单元测试 —— D 批。

spec.md L10 契约：形态 D 缺 QP 有效前沿/最大夏普/PCA 增量 SVD/OAS
（4，cov_shrinkage 现仅 LW2004）＋ §19.40 交叉验证/数值稳定性测试按
新函数补齐。本文件自含（ROOT bootstrap + 自有 helpers），冻结文件
（tests/test_formulas*.py 既有三件）不碰。

§19.40（docs/deepseek_text_20261109_27e47a.txt:1591-1592）交叉验证：
- qp_frontier：两资产闭式解（约束唯一确定 w）/ KKT 条件
  （Σw ∈ span{μ, 1}）/ 与 min_variance 交叉（前沿最优点复现其权重）；
- 数值稳定性：奇异/退化降级等权、σ² 半正定保护、NaN IEEE 传播、
  确定性双跑（纯函数无随机源）。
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

from formulas import family_d  # noqa: E402


def _rel_close(actual, expected, tol=1e-9):
    """相对误差 <= tol（期望 0.0 时退化为绝对误差口径）。"""
    if math.isnan(expected):
        return math.isnan(actual)
    diff = abs(actual - expected)
    scale = max(1.0, abs(expected))
    return diff <= tol * scale


def _matvec(mat, vec):
    """矩阵-向量乘（测试本地参考实现）。"""
    return [sum(row[j] * vec[j] for j in range(len(vec))) for row in mat]


def _quad(mat, vec):
    """二次型 w'Σw（测试本地参考实现）。"""
    return sum(
        vec[i] * mat[i][j] * vec[j]
        for i in range(len(mat))
        for j in range(len(mat))
    )


def _det3(r1, r2, r3):
    """3x3 行列式（KKT 共线性检查用）。"""
    return (
        r1[0] * (r2[1] * r3[2] - r2[2] * r3[1])
        - r1[1] * (r2[0] * r3[2] - r2[2] * r3[0])
        + r1[2] * (r2[0] * r3[1] - r2[1] * r3[0])
    )


def _solve_ref(mat, rhs):
    """测试本地全主元高斯消元（与 family_d._solve_linear 独立的参考实现）。"""
    n = len(mat)
    a = [list(map(float, mat[i])) + [float(rhs[i])] for i in range(n)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) <= 1e-300:
            return None
        a[col], a[piv] = a[piv], a[col]
        d = a[col][col]
        a[col] = [v / d for v in a[col]]
        for row in range(n):
            if row != col and a[row][col] != 0.0:
                f = a[row][col]
                a[row] = [x - f * y for x, y in zip(a[row], a[col])]
    return [a[i][n] for i in range(n)]


def _power_eigh_ref(mat, k, iters=500, tol=1e-13):
    """测试本地幂迭代＋收缩（与 Jacobi 独立的参考特征分解）。"""
    n = len(mat)
    m = [list(map(float, row)) for row in mat]
    eigs, vecs = [], []
    for _ in range(k):
        v = [1.0 / math.sqrt(n)] * n
        lam = 0.0
        for _ in range(iters):
            w = [sum(m[i][j] * v[j] for j in range(n)) for i in range(n)]
            nw = math.sqrt(sum(t * t for t in w))
            if nw <= 1e-300:
                break
            v_new = [t / nw for t in w]
            lam = sum(
                v_new[i] * sum(m[i][j] * v_new[j] for j in range(n))
                for i in range(n)
            )
            delta = math.sqrt(sum((a - b) ** 2 for a, b in zip(v_new, v)))
            v = v_new
            if delta <= tol:
                break
        eigs.append(lam)
        vecs.append(v)
        for i in range(n):
            for j in range(n):
                m[i][j] -= lam * v[i] * v[j]
    return eigs, vecs


class QpFrontierTests(unittest.TestCase):
    def test_qp_frontier(self):
        # 两资产闭式：全投资 + 目标收益两约束唯一确定 w1 = (r−μ2)/(μ1−μ2)
        mu2 = [0.10, 0.02]
        cov2 = [[0.04, 0.01], [0.01, 0.01]]
        out = family_d.qp_frontier(mu2, cov2, targets=[0.02, 0.04, 0.06, 0.10])
        self.assertEqual(out["status"], "ok")
        self.assertEqual(len(out["points"]), 4)
        for pt in out["points"]:
            w = pt["weights"]
            expected_w1 = (pt["target"] - mu2[1]) / (mu2[0] - mu2[1])
            self.assertTrue(_rel_close(w[0], expected_w1, 1e-12), f"w1@{pt['target']}")
            self.assertTrue(_rel_close(sum(w), 1.0, 1e-12), "预算约束")
            self.assertTrue(_rel_close(pt["variance"], _quad(cov2, w), 1e-9), "方差实算一致")
        # 3 资产随机正定 Σ：KKT 平稳性（Σw ∈ span{μ, 1}）＋两约束＋方差实算
        rng = random.Random(41)
        base = [[rng.uniform(-1.0, 1.0) for _ in range(3)] for _ in range(8)]
        cov3 = [
            [sum(row[i] * row[j] for row in base) / 8.0 for j in range(3)]
            for i in range(3)
        ]
        mu3 = [0.08, 0.02, 0.05]
        targets = [0.03, 0.045, 0.055, 0.07]
        out = family_d.qp_frontier(mu3, cov3, targets=targets)
        self.assertEqual(out["status"], "ok")
        ones = [1.0, 1.0, 1.0]
        for pt in out["points"]:
            w = pt["weights"]
            self.assertTrue(_rel_close(sum(w), 1.0, 1e-12), "预算约束")
            self.assertTrue(
                _rel_close(sum(m * x for m, x in zip(mu3, w)), pt["target"], 1e-10),
                "目标收益约束",
            )
            sw = _matvec(cov3, w)
            scale = sum(abs(x) for x in mu3) * sum(abs(x) for x in sw)
            self.assertLessEqual(
                abs(_det3(mu3, ones, sw)), 1e-9 * max(1.0, scale), "KKT 平稳性"
            )
            self.assertTrue(_rel_close(pt["variance"], _quad(cov3, w), 1e-9), "方差实算一致")
        # 与 min_variance 交叉：前沿在 r = μ'w_mv 处复现最小方差权重
        mv = family_d.min_variance(cov3)
        self.assertEqual(mv["status"], "ok")
        r_mv = sum(m * x for m, x in zip(mu3, mv["weights"]))
        out = family_d.qp_frontier(mu3, cov3, targets=[r_mv])
        self.assertEqual(out["status"], "ok")
        for a, b in zip(out["points"][0]["weights"], mv["weights"]):
            self.assertTrue(_rel_close(a, b, 1e-9), "前沿最优点 = min_variance")
        # 缺省 targets：[min μ, max μ] 上等距 20 点
        out = family_d.qp_frontier(mu3, cov3)
        self.assertEqual(len(out["points"]), 20)
        self.assertTrue(_rel_close(out["points"][0]["target"], 0.02, 1e-12))
        self.assertTrue(_rel_close(out["points"][-1]["target"], 0.08, 1e-12))

    def test_qp_frontier_stability(self):
        # 奇异 Σ → "singular"：确定性降级各点等权，方差为等权实算
        cov_sing = [[1.0, 1.0], [1.0, 1.0]]
        out = family_d.qp_frontier([0.10, 0.02], cov_sing, targets=[0.06, 0.08])
        self.assertEqual(out["status"], "singular")
        for pt in out["points"]:
            self.assertEqual(pt["weights"], [0.5, 0.5])
            self.assertTrue(_rel_close(pt["variance"], 1.0, 1e-12))
        # μ 全等（公素）→ D≈0 → "degenerate"：等权降级
        cov_ok = [[0.04, 0.01, 0.0], [0.01, 0.02, 0.005], [0.0, 0.005, 0.01]]
        out = family_d.qp_frontier([0.05, 0.05, 0.05], cov_ok, targets=[0.05])
        self.assertEqual(out["status"], "degenerate")
        self.assertEqual(out["points"][0]["weights"], [1.0 / 3.0] * 3)
        # 单资产 → D=0 → "degenerate"、等权 [1.0]
        out = family_d.qp_frontier([0.05], [[0.02]], targets=[0.05])
        self.assertEqual(out["status"], "degenerate")
        self.assertEqual(out["points"][0]["weights"], [1.0])
        # 空 targets → 空 points
        out = family_d.qp_frontier([0.10, 0.02], [[0.04, 0.0], [0.0, 0.01]], targets=[])
        self.assertEqual(out["points"], [])
        self.assertEqual(out["status"], "ok")
        # 输入校验 → ValueError
        with self.assertRaises(ValueError):
            family_d.qp_frontier([0.1], [[1.0, 0.0], [0.0, 1.0]])
        with self.assertRaises(ValueError):
            family_d.qp_frontier([0.1, 0.2], [[1.0, 2.0]])
        # NaN IEEE 传播：μ 含 NaN → 权重 NaN（不清洗）
        out = family_d.qp_frontier(
            [float("nan"), 0.02], [[0.04, 0.0], [0.0, 0.01]], targets=[0.05]
        )
        self.assertTrue(math.isnan(out["points"][0]["weights"][0]))
        # 确定性双跑（纯函数，无随机源）
        rng = random.Random(43)
        rows6 = [[rng.uniform(-1.0, 1.0) for _ in range(3)] for _ in range(6)]
        cov_r = [
            [sum(r[i] * r[j] for r in rows6) / 6.0 for j in range(3)] for i in range(3)
        ]
        mu_r = [0.06, 0.03, 0.04]
        out1 = family_d.qp_frontier(mu_r, cov_r, targets=[0.04, 0.05])
        out2 = family_d.qp_frontier(mu_r, cov_r, targets=[0.04, 0.05])
        self.assertEqual(out1, out2)


class MaxSharpeTests(unittest.TestCase):
    def test_max_sharpe(self):
        # 解析切点：w ∝ Σ⁻¹(μ − rf·1)（测试本地全主元高斯消元独立重算）
        mu = [0.10, 0.04, 0.07]
        cov = [[0.04, 0.01, 0.005], [0.01, 0.02, 0.004], [0.005, 0.004, 0.01]]
        rf = 0.02
        out = family_d.max_sharpe(mu, cov, risk_free=rf)
        self.assertEqual(out["status"], "ok")
        ref = _solve_ref(cov, [m - rf for m in mu])
        self.assertIsNotNone(ref)
        denom = sum(ref)
        expected = [v / denom for v in ref]
        for a, b in zip(out["weights"], expected):
            self.assertTrue(_rel_close(a, b, 1e-12), "切点权重独立重算")
        # 全投资约束 + sharpe 字段与实算一致
        w = out["weights"]
        self.assertTrue(_rel_close(sum(w), 1.0, 1e-12), "全投资约束")
        var = _quad(cov, w)
        self.assertTrue(
            _rel_close(
                out["sharpe"],
                (sum(m * x for m, x in zip(mu, w)) - rf) / math.sqrt(var),
                1e-12,
            ),
            "sharpe 字段实算一致",
        )
        # 切点在前沿上：qp_frontier 在目标 μ'w* 处复现切点权重（跨函数交叉）
        r_star = sum(m * x for m, x in zip(mu, w))
        fr = family_d.qp_frontier(mu, cov, targets=[r_star])
        self.assertEqual(fr["status"], "ok")
        for a, b in zip(fr["points"][0]["weights"], w):
            self.assertTrue(_rel_close(a, b, 1e-9), "切点位于有效前沿")
        # 一阶最优性：朝等权方向小幅扰动必降低夏普
        eq = [1.0 / 3.0] * 3
        for eps in (0.02, 0.05):
            w_eps = [(1.0 - eps) * x + eps * y for x, y in zip(w, eq)]
            s_eps = (sum(m * x for m, x in zip(mu, w_eps)) - rf) / math.sqrt(
                _quad(cov, w_eps)
            )
            self.assertLess(s_eps, out["sharpe"], f"扰动 eps={eps} 应降低夏普")
        # risk_free 缺省 0.0：与显式传 0.0 一致
        self.assertEqual(
            family_d.max_sharpe(mu, cov),
            family_d.max_sharpe(mu, cov, risk_free=0.0),
        )

    def test_max_sharpe_stability(self):
        mu = [0.10, 0.04]
        cov_ok = [[0.04, 0.01], [0.01, 0.02]]
        # 奇异 Σ → "singular" 降级等权
        out = family_d.max_sharpe(mu, [[1.0, 1.0], [1.0, 1.0]])
        self.assertEqual(out["status"], "singular")
        self.assertEqual(out["weights"], [0.5, 0.5])
        # μ = rf·1（超额全零）→ "degenerate" 降级等权
        out = family_d.max_sharpe([0.02, 0.02], cov_ok, risk_free=0.02)
        self.assertEqual(out["status"], "degenerate")
        self.assertEqual(out["weights"], [0.5, 0.5])
        # 输入校验 → ValueError
        with self.assertRaises(ValueError):
            family_d.max_sharpe([0.1], [[1.0, 0.0], [0.0, 1.0]])
        with self.assertRaises(ValueError):
            family_d.max_sharpe([0.1, 0.2], [[1.0, 2.0]])
        # NaN IEEE 传播：μ 含 NaN → 权重 NaN（不清洗）
        out = family_d.max_sharpe([float("nan"), 0.02], cov_ok)
        self.assertTrue(math.isnan(out["weights"][0]))
        # 确定性双跑（纯函数，无随机源）
        rng = random.Random(51)
        rows5 = [[rng.uniform(-1.0, 1.0) for _ in range(3)] for _ in range(5)]
        cov_r = [
            [sum(r[i] * r[j] for r in rows5) / 5.0 for j in range(3)]
            for i in range(3)
        ]
        mu_r = [0.08, 0.05, 0.03]
        self.assertEqual(
            family_d.max_sharpe(mu_r, cov_r, risk_free=0.01),
            family_d.max_sharpe(mu_r, cov_r, risk_free=0.01),
        )


class OasShrinkageTests(unittest.TestCase):
    def test_oas_shrinkage(self):
        # 公式独立重算：4 行 2 列手算全流程对照
        rows = [[1.0, 2.0], [3.0, 4.0], [5.0, 0.0], [1.0, 6.0]]
        out = family_d.oas_shrinkage(rows)
        n, p = 4, 2
        mu = [sum(r[j] for r in rows) / n for j in range(p)]
        xs = [[r[j] - mu[j] for j in range(p)] for r in rows]
        s = [
            [sum(a[i] * a[j] for a in xs) / n for j in range(p)]
            for i in range(p)
        ]
        tr = s[0][0] + s[1][1]
        tr2 = sum(v * v for row in s for v in row)
        rho = ((1.0 - 2.0 / p) * tr2 + tr * tr) / (
            (n + 1.0 - 2.0 / p) * (tr2 - tr * tr / p)
        )
        m = tr / p
        expected_cov = [
            [(1.0 - rho) * s[i][j] + (rho * m if i == j else 0.0) for j in range(p)]
            for i in range(p)
        ]
        self.assertTrue(_rel_close(out["rho"], rho, 1e-12), "OAS 强度公式独立重算")
        for i in range(p):
            for j in range(p):
                self.assertTrue(
                    _rel_close(out["cov"][i][j], expected_cov[i][j], 1e-12),
                    f"cov[{i}][{j}]",
                )
        self.assertEqual(out["n"], 4)
        self.assertEqual(out["p"], 2)
        for a, b in zip(out["mu"], mu):
            self.assertTrue(_rel_close(a, b, 1e-12), "列均值")
        # 收缩强度 ∈ [0, 1] 性质（多种子随机数据）
        for seed in (11, 23, 37):
            rng = random.Random(seed)
            rws = [[rng.gauss(0.0, 1.0) for _ in range(4)] for _ in range(9)]
            o = family_d.oas_shrinkage(rws)
            self.assertGreaterEqual(o["rho"], 0.0, f"rho>=0 seed={seed}")
            self.assertLessEqual(o["rho"], 1.0, f"rho<=1 seed={seed}")
        # p=1：tr2 = tr² → 分母 (tr2 − tr²/p) 恒为 0 → rho = 1.0；
        # 此时 m·I = S（m = tr/1 = S[0][0]），cov 仍为 S
        o = family_d.oas_shrinkage([[1.0], [3.0]])
        self.assertEqual(o["rho"], 1.0)
        self.assertTrue(_rel_close(o["cov"][0][0], 1.0, 1e-12), "p=1 时 cov=S")
        # 样本量增大 → OAS 强度趋降（一致性，固定种子）
        rng = random.Random(77)
        big = [[rng.gauss(0.0, 1.0) for _ in range(3)] for _ in range(600)]
        rho_small = family_d.oas_shrinkage(big[:6])["rho"]
        rho_big = family_d.oas_shrinkage(big[:600])["rho"]
        self.assertLess(rho_big, rho_small, "n 增大收缩强度应趋降")

    def test_oas_shrinkage_stability(self):
        # n=1：去心全零 → S=0 → rho=1.0（退化约定同 cov_shrinkage）、cov=0
        out = family_d.oas_shrinkage([[2.0, 3.0]])
        self.assertEqual(out["rho"], 1.0)
        self.assertEqual(out["cov"], [[0.0, 0.0], [0.0, 0.0]])
        # 全同行 → 同退化
        out = family_d.oas_shrinkage([[1.0, 2.0]] * 5)
        self.assertEqual(out["rho"], 1.0)
        self.assertEqual(out["cov"], [[0.0, 0.0], [0.0, 0.0]])
        # 输入校验 → ValueError（与 cov_shrinkage 同口径）
        with self.assertRaises(ValueError):
            family_d.oas_shrinkage([])
        with self.assertRaises(ValueError):
            family_d.oas_shrinkage([[1.0, 2.0], [1.0]])
        with self.assertRaises(ValueError):
            family_d.oas_shrinkage([[]])
        # NaN IEEE 传播：单点 NaN → rho/cov NaN（不清洗）
        out = family_d.oas_shrinkage([[float("nan"), 1.0], [2.0, 1.0]])
        self.assertTrue(math.isnan(out["rho"]))
        self.assertTrue(math.isnan(out["cov"][0][0]))
        # 确定性双跑（纯函数，无随机源）
        rng = random.Random(83)
        rows = [[rng.uniform(-1.0, 1.0) for _ in range(3)] for _ in range(8)]
        self.assertEqual(family_d.oas_shrinkage(rows), family_d.oas_shrinkage(rows))


class PcaSvdTests(unittest.TestCase):
    def test_pca_svd(self):
        # 手算锚：8x8 Hadamard 平衡列（均值精确 0、两两正交）缩放构造
        # 三因子正交且范数分离 → 谱与主轴解析已知（X = F·U'，U 正交）
        u1 = [0.8, 0.6, 0.0]
        u2 = [0.6, -0.8, 0.0]
        u3 = [0.0, 0.0, 1.0]
        f1 = [2.0, -2.0, 2.0, -2.0, 2.0, -2.0, 2.0, -2.0]
        f2 = [1.0, 1.0, -1.0, -1.0, 1.0, 1.0, -1.0, -1.0]
        f3 = [0.5, 0.5, 0.5, 0.5, -0.5, -0.5, -0.5, -0.5]
        rows = [
            [f1[r] * u1[j] + f2[r] * u2[j] + f3[r] * u3[j] for j in range(3)]
            for r in range(8)
        ]
        out = family_d.pca_svd(rows, n_components=3)
        s_expect = [
            math.sqrt(sum(v * v for v in f1)),
            math.sqrt(sum(v * v for v in f2)),
            math.sqrt(sum(v * v for v in f3)),
        ]
        for a, b in zip(out["singular_values"], s_expect):
            self.assertTrue(_rel_close(a, b, 1e-9), "奇异值解析锚")
        for comp, u in zip(out["components"], (u1, u2, u3)):
            dot = sum(a * b for a, b in zip(comp, u))
            self.assertTrue(_rel_close(abs(dot), 1.0, 1e-9), "主轴解析锚（符号无关）")
        total = (
            sum(v * v for v in f1)
            + sum(v * v for v in f2)
            + sum(v * v for v in f3)
        )
        for i, ev in enumerate(out["explained_variance"]):
            self.assertTrue(_rel_close(ev, s_expect[i] ** 2 / 7.0, 1e-9), "特征值")
        for i, ra in enumerate(out["explained_ratio"]):
            self.assertTrue(_rel_close(ra, s_expect[i] ** 2 / total, 1e-9), "占比")
        self.assertTrue(_rel_close(out["total_variance"], total / 7.0, 1e-9), "总方差")
        self.assertEqual(out["mean"], [0.0, 0.0, 0.0])
        self.assertEqual(out["n"], 8)
        self.assertEqual(out["p"], 3)
        # 正交性漂移：Gram ≈ I（增量更新每步重正交化）
        comps = out["components"]
        for i in range(3):
            for j in range(3):
                g = sum(a * b for a, b in zip(comps[i], comps[j]))
                want = 1.0 if i == j else 0.0
                self.assertTrue(_rel_close(g, want, 1e-10), f"Gram[{i}][{j}]")
        # 重建：k=3 全秩重建残差 ≈ 0；k=1 残差能量 = total − s1²
        centered = [[row[j] - out["mean"][j] for j in range(3)] for row in rows]
        for xr in centered:
            proj = [0.0, 0.0, 0.0]
            for comp in comps:
                d = sum(a * b for a, b in zip(xr, comp))
                for j in range(3):
                    proj[j] += d * comp[j]
            for j in range(3):
                self.assertLess(abs(xr[j] - proj[j]), 1e-9, "全秩重建残差")
        # k=1 输出截断：精确 top-1（内部基全保真、仅输出时截断）
        # → 残差能量 = total − s1² = 42 − 32 = 10.0（精确值）
        out1 = family_d.pca_svd(rows, n_components=1)
        comp0 = out1["components"][0]
        res_sq = 0.0
        for xr in centered:
            d = sum(a * b for a, b in zip(xr, comp0))
            proj = [d * c for c in comp0]
            res_sq += sum((a - b) ** 2 for a, b in zip(xr, proj))
        self.assertTrue(
            _rel_close(res_sq, total - s_expect[0] ** 2, 1e-9), "k=1 残差能量精确"
        )
        # 缺省 k = min(n, p)
        self.assertEqual(len(family_d.pca_svd(rows)["components"]), 3)
        # 批特征分解参考（幂迭代＋收缩，独立算法）：共因子数据首主成分对照
        rng = random.Random(63)
        n2, p2 = 30, 5
        rows_r = []
        for _ in range(n2):
            f = rng.gauss(0.0, 1.0)
            rows_r.append([f + 0.05 * rng.gauss(0.0, 1.0) for _ in range(p2)])
        out_r = family_d.pca_svd(rows_r)
        mu_r = [sum(r[j] for r in rows_r) / n2 for j in range(p2)]
        cen_r = [[r[j] - mu_r[j] for j in range(p2)] for r in rows_r]
        cov_r = [
            [sum(r[i] * r[j] for r in cen_r) / (n2 - 1) for j in range(p2)]
            for i in range(p2)
        ]
        eigs, vecs = _power_eigh_ref(cov_r, 1)
        self.assertTrue(
            _rel_close(eigs[0], out_r["explained_variance"][0], 1e-8),
            "幂迭代特征值对照",
        )
        dot = sum(a * b for a, b in zip(out_r["components"][0], vecs[0]))
        self.assertTrue(_rel_close(abs(dot), 1.0, 1e-8), "幂迭代主轴对照（符号无关）")
        # 方差守恒（全 k）：Σs² ≈ ||去心数据||²
        keep = sum(s * s for s in out_r["singular_values"])
        full = sum(v * v for r in cen_r for v in r)
        self.assertTrue(_rel_close(keep, full, 1e-9), "方差守恒")

    def test_pca_svd_stability(self):
        # 秩一数据：首奇异值主导，次级奇异值/特征值层面 ≈ 0
        rows = [[2.0 * v, 4.0 * v, -2.0 * v] for v in (1.0, 2.0, 3.0, 5.0)]
        out = family_d.pca_svd(rows, n_components=3)
        self.assertGreater(out["singular_values"][0], 1.0)
        self.assertLess(out["singular_values"][1], 1e-5)
        self.assertLess(out["singular_values"][2], 1e-5)
        self.assertLess(out["explained_variance"][1], 1e-12)
        self.assertLess(out["explained_variance"][2], 1e-12)
        u = out["components"][0]
        uu = math.sqrt(sum(v * v for v in u))
        self.assertTrue(_rel_close(uu, 1.0, 1e-9), "首主轴单位化")
        unit = [
            2.0 / math.sqrt(24.0),
            4.0 / math.sqrt(24.0),
            -2.0 / math.sqrt(24.0),
        ]
        dot = sum(a * b for a, b in zip(u, unit))
        self.assertTrue(_rel_close(abs(dot), 1.0, 1e-9), "秩一方向锚")
        # 秩一数据 k=1：秩不超 k → 序贯无截断损失，残差能量 ≈ 0、s1 精确
        # s1² = Σ(v−2.75)²·24 = (3.0625+0.5625+0.0625+5.0625)·24 = 8.75·24 = 210
        mean_r = [sum(r[j] for r in rows) / 4 for j in range(3)]
        cen = [[r[j] - mean_r[j] for j in range(3)] for r in rows]
        out_k1 = family_d.pca_svd(rows, n_components=1)
        c0 = out_k1["components"][0]
        res = 0.0
        for xr in cen:
            d = sum(a * b for a, b in zip(xr, c0))
            proj = [d * c for c in c0]
            res += sum((a - b) ** 2 for a, b in zip(xr, proj))
        self.assertLess(res, 1e-9, "秩一数据 k=1 无截断损失")
        self.assertTrue(
            _rel_close(out_k1["singular_values"][0], math.sqrt(210.0), 1e-9),
            "秩一数据 k=1 奇异值精确",
        )
        # n=1：去心零行 → 全零分解（确定性退化）
        out = family_d.pca_svd([[3.0, 4.0, 5.0]])
        self.assertEqual(out["singular_values"], [0.0])
        self.assertEqual(out["components"], [[0.0, 0.0, 0.0]])
        self.assertEqual(out["mean"], [3.0, 4.0, 5.0])
        self.assertEqual(out["total_variance"], 0.0)
        self.assertEqual(out["explained_ratio"], [0.0])
        # 全同行 → 同退化
        out = family_d.pca_svd([[1.0, 2.0]] * 5, n_components=2)
        self.assertEqual(out["singular_values"], [0.0, 0.0])
        self.assertEqual(out["explained_ratio"], [0.0, 0.0])
        # 输入校验 → ValueError
        with self.assertRaises(ValueError):
            family_d.pca_svd([])
        with self.assertRaises(ValueError):
            family_d.pca_svd([[1.0, 2.0], [1.0]])
        with self.assertRaises(ValueError):
            family_d.pca_svd([[]])
        with self.assertRaises(ValueError):
            family_d.pca_svd([[1.0, 2.0]], n_components=0)
        with self.assertRaises(ValueError):
            family_d.pca_svd([[1.0, 2.0]], n_components=3)
        # NaN IEEE 传播：单点 NaN → 奇异值 NaN（不清洗）
        out = family_d.pca_svd([[1.0, 2.0], [float("nan"), 1.0]])
        self.assertTrue(math.isnan(out["singular_values"][0]))
        # 确定性双跑（纯函数，无随机源）
        rng = random.Random(65)
        rows_r = [[rng.uniform(-1.0, 1.0) for _ in range(4)] for _ in range(7)]
        self.assertEqual(
            family_d.pca_svd(rows_r, n_components=3),
            family_d.pca_svd(rows_r, n_components=3),
        )


if __name__ == "__main__":
    unittest.main()
