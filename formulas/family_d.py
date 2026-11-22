# -*- coding: utf-8 -*-
"""family_d：形态 D —— 组合优化矩阵运算（portfolio optimization）。

§13.4 口径：仅周期性调用（如每月优化一次权重），绝不进逐事件热路径。
纯函数、只依赖标准库、不 import engine、模块级无可变全局状态。

确定性原则：
- 所有迭代算法带固定迭代预算（tol/max_iter），收敛判据与降级路径均为
  确定性逻辑，不依赖时钟或随机源；
- 奇异/退化输入走确定性降级（等权），绝不抛出墙钟相关的行为。

函数清单（§13.4 权威列表）：
- cov_shrinkage   Ledoit-Wolf (2004) 收缩协方差，目标为缩放单位阵；
- risk_parity     Spinu (2013) 风险平价，循环坐标下降（CCD）；
- simplex_project Duchi et al. (2008) 概率单纯形投影；
- box_project     盒约束逐元素裁剪；
- min_variance    最小方差权重（高斯-约当消元；奇异时降级等权）。
- qp_frontier     QP 有效前沿（等式约束 KKT 解析解；奇异/退化降级等权）。
- max_sharpe      最大夏普切点组合（解析解 w ∝ Σ⁻¹(μ−rf·1)；退化/奇异降级等权）。
- oas_shrinkage   OAS（Chen et al. 2010）收缩协方差，目标为缩放单位阵。
- pca_svd         PCA 因子模型（Ross et al. 2008 增量 SVD；Jacobi 小矩阵 SVD 重正交化）。

NaN 按 IEEE 传播，不做清洗；调用方（WeightsBody）负责上游净化与降级。
"""

from __future__ import annotations

import math

__all__ = (
    "cov_shrinkage",
    "risk_parity",
    "simplex_project",
    "box_project",
    "min_variance",
    "qp_frontier",
    "max_sharpe",
    "oas_shrinkage",
    "pca_svd",
)


def cov_shrinkage(returns):
    """Ledoit-Wolf (2004) 收缩协方差估计，收缩目标为缩放单位阵 m*I。

    参数 returns：n 行 p 列的观测矩阵（行=期，列=资产），纯 list 结构。
    返回 dict：{"cov": p*p 矩阵, "rho": 收缩强度, "mu": p 列均值,
               "n": n, "p": p}。

    数学（与原论文一致，比例因子 p 在比值中抵消）：
      mu_j = 列均值；x_k = 去均值行；
      S = (1/n) Σ_k x_k x_k'；m = tr(S)/p；
      d2 = ||S - m*I||_F^2；b2bar = (1/n^2) Σ_k ||x_k x_k' - S||_F^2；
      b2 = min(b2bar, d2)；rho = b2/d2（d2 == 0 时 rho = 1.0）；
      cov = (1-rho)*S + rho*m*I。
    """
    if not returns:
        raise ValueError("cov_shrinkage: returns 不能为空")
    n = len(returns)
    p = len(returns[0])
    if p == 0:
        raise ValueError("cov_shrinkage: 每行至少 1 个资产")
    rows = []
    for row in returns:
        if len(row) != p:
            raise ValueError("cov_shrinkage: 所有行长度必须一致")
        rows.append([float(v) for v in row])
    mu = [sum(row[j] for row in rows) / n for j in range(p)]
    x = [[row[j] - mu[j] for j in range(p)] for row in rows]
    s = [
        [sum(x[k][i] * x[k][j] for k in range(n)) / n for j in range(p)]
        for i in range(p)
    ]
    m = sum(s[i][i] for i in range(p)) / p
    d2 = sum(
        (s[i][j] - (m if i == j else 0.0)) ** 2
        for i in range(p)
        for j in range(p)
    )
    b2bar = 0.0
    for k in range(n):
        acc = 0.0
        for i in range(p):
            for j in range(p):
                diff = x[k][i] * x[k][j] - s[i][j]
                acc += diff * diff
        b2bar += acc
    b2bar = b2bar / (n * n)
    b2 = min(b2bar, d2)
    rho = 1.0 if d2 <= 0.0 else b2 / d2
    cov = [
        [
            (1.0 - rho) * s[i][j] + (rho * m if i == j else 0.0)
            for j in range(p)
        ]
        for i in range(p)
    ]
    return {"cov": cov, "rho": rho, "mu": mu, "n": n, "p": p}


def _square_matrix_ok(matrix):
    """校验为 p*p 方阵，返回 p；不合法返回 0。"""
    if not matrix:
        return 0
    p = len(matrix)
    for row in matrix:
        if len(row) != p:
            return 0
    return p


def risk_parity(cov, budget=None, tol=1e-10, max_iter=1000):
    """Spinu (2013) 风险平价：循环坐标下降解凸问题

        minimize 0.5 * w'Σw - Σ_i b_i*ln(w_i),  w > 0

    坐标更新：x_i = (-c_i + sqrt(c_i^2 + 4*Σ_ii*b_i)) / (2*Σ_ii)，
    其中 c_i = Σ_{j≠i} Σ_ij*x_j；解与正倍数成比例，末尾归一化。

    参数：cov 为 p*p 协方差方阵；budget 为正预算向量（缺省等权 1/p）；
    tol 为相对收敛阈值；max_iter 为最大扫描轮数。
    返回 dict：{"weights": 归一化权重, "iterations": 扫描轮数,
               "converged": bool, "status": "converged"|"max_iter"|
               "degenerate_diagonal"}。
    对角元素 <= 1e-18（零方差资产）时确定性降级为等权。
    """
    p = _square_matrix_ok(cov)
    if p == 0:
        raise ValueError("risk_parity: cov 必须为 p*p 方阵")
    mat = [[float(v) for v in row] for row in cov]
    if budget is None:
        b = [1.0 / p] * p
    else:
        if len(budget) != p:
            raise ValueError("risk_parity: budget 长度必须等于资产数")
        raw = [float(v) for v in budget]
        if any(v <= 0.0 for v in raw):
            raise ValueError("risk_parity: budget 每项必须为正")
        total = sum(raw)
        b = [v / total for v in raw]
    equal = [1.0 / p] * p
    for i in range(p):
        if mat[i][i] <= 1e-18:
            return {
                "weights": equal,
                "iterations": 0,
                "converged": False,
                "status": "degenerate_diagonal",
            }
    x = [b[i] / mat[i][i] for i in range(p)]
    iterations = 0
    converged = False
    for _ in range(int(max_iter)):
        iterations += 1
        max_rel = 0.0
        for i in range(p):
            c_i = 0.0
            for j in range(p):
                if j != i:
                    c_i += mat[i][j] * x[j]
            new_xi = (
                -c_i + math.sqrt(c_i * c_i + 4.0 * mat[i][i] * b[i])
            ) / (2.0 * mat[i][i])
            rel = abs(new_xi - x[i]) / x[i]
            if rel > max_rel:
                max_rel = rel
            x[i] = new_xi
        if max_rel < tol:
            converged = True
            break
    total = sum(x)
    weights = [v / total for v in x]
    return {
        "weights": weights,
        "iterations": iterations,
        "converged": converged,
        "status": "converged" if converged else "max_iter",
    }


def simplex_project(values):
    """投影到概率单纯形 {w >= 0, Σw = 1}（Duchi et al. 2008 排序法）。

    u = 降序排序；rho = 最大 j 使 u_j - (cumsum_j - 1)/j > 0；
    theta = (cumsum_rho - 1)/rho；返回 [max(v - theta, 0)]。
    """
    data = [float(v) for v in values]
    if not data:
        return []
    u = sorted(data, reverse=True)
    css = []
    acc = 0.0
    for v in u:
        acc += v
        css.append(acc)
    rho = 1
    for j in range(1, len(u) + 1):
        if u[j - 1] - (css[j - 1] - 1.0) / j > 0.0:
            rho = j
    theta = (css[rho - 1] - 1.0) / rho
    return [max(v - theta, 0.0) for v in data]


def box_project(values, lower=0.0, upper=1.0):
    """盒约束投影：逐元素裁剪到 [lower, upper]。"""
    if lower > upper:
        raise ValueError("box_project: lower 不能大于 upper")
    lo = float(lower)
    hi = float(upper)
    return [min(max(float(v), lo), hi) for v in values]


def _solve_linear(matrix, rhs):
    """高斯-约当消元解 matrix*x = rhs；主元 |v| <= 1e-12 视为奇异返回 None。"""
    dim = len(matrix)
    aug = [list(matrix[i]) + [float(rhs[i])] for i in range(dim)]
    for col in range(dim):
        pivot_row = None
        for row in range(col, dim):
            if abs(aug[row][col]) > 1e-12:
                pivot_row = row
                break
        if pivot_row is None:
            return None
        if pivot_row != col:
            aug[col], aug[pivot_row] = aug[pivot_row], aug[col]
        piv = aug[col][col]
        aug[col] = [v / piv for v in aug[col]]
        for row in range(dim):
            if row != col and aug[row][col] != 0.0:
                factor = aug[row][col]
                aug[row] = [a - factor * b for a, b in zip(aug[row], aug[col])]
    return [aug[i][dim] for i in range(dim)]


def min_variance(cov):
    """最小方差权重：w = Σ⁻¹1 / (1'Σ⁻¹1)，高斯-约当消元实现。

    协方差奇异（或分母 |1'Σ⁻¹1| <= 1e-12）时确定性降级为等权。
    返回 dict：{"weights": list, "status": "ok"|"singular"}。
    """
    p = _square_matrix_ok(cov)
    if p == 0:
        raise ValueError("min_variance: cov 必须为 p*p 方阵")
    mat = [[float(v) for v in row] for row in cov]
    equal = [1.0 / p] * p
    ones = [1.0] * p
    sol = _solve_linear(mat, ones)
    if sol is None:
        return {"weights": equal, "status": "singular"}
    denom = sum(sol)
    if abs(denom) <= 1e-12:
        return {"weights": equal, "status": "singular"}
    return {"weights": [v / denom for v in sol], "status": "ok"}


def qp_frontier(mu, cov, targets=None, n_points=20):
    """QP 有效前沿（§13.4.4）：给定目标收益网格的最小方差组合序列。

    形态：批纯函数（等式约束 QP 的 KKT 解析解，非迭代求解器）。
    对每个目标收益 r 求解

        minimize w'Σw   s.t.  w'μ = r,  w'1 = 1

    两基金解析解：w(r) = ((C·r − A)·a + (B − A·r)·b)/D，其中
    a = Σ⁻¹μ、b = Σ⁻¹1、A = 1'a、B = μ'a、C = 1'b、D = B·C − A²；
    方差 σ²(r) = (C·r² − 2A·r + B)/D。与 min_variance 同口径：
    权重不设长多约束（可为负），Σ 奇异或退化走确定性降级。

    参数：mu 长度 p 的期望收益；cov p*p 协方差方阵；targets 目标
    收益列表（缺省 None 时取 [min(μ), max(μ)] 上 n_points 个等距
    点，n_points < 2 时按 2 处理）。
    返回 dict：{"points": [{"target", "weights", "variance"}, ...],
               "status": "ok"|"singular"|"degenerate"}。Σ 奇异
    （_solve_linear 失败）→ "singular"；μ 公素（|D| 相对阈内）
    → "degenerate"：两者均确定性降级各点等权（方差取等权组合
    实算值）。σ² 数值下探 0 以下截为 0.0（半正定保护；NaN 不截）。
    """
    p = _square_matrix_ok(cov)
    if p == 0:
        raise ValueError("qp_frontier: cov 必须为 p*p 方阵")
    if len(mu) != p:
        raise ValueError("qp_frontier: mu 长度必须与 cov 维度一致")
    mat = [[float(v) for v in row] for row in cov]
    mu_v = [float(v) for v in mu]
    if targets is None:
        lo = min(mu_v)
        hi = max(mu_v)
        count = n_points if n_points >= 2 else 2
        if hi <= lo:
            tgt = [lo] * count
        else:
            tgt = [lo + (hi - lo) * i / (count - 1) for i in range(count)]
    else:
        tgt = [float(v) for v in targets]
    equal = [1.0 / p] * p
    var_equal = sum(
        equal[i] * mat[i][j] * equal[j] for i in range(p) for j in range(p)
    )
    var_equal = var_equal if (math.isnan(var_equal) or var_equal > 0.0) else 0.0
    sol_mu = _solve_linear(mat, mu_v)
    sol_one = _solve_linear(mat, [1.0] * p)
    if sol_mu is None or sol_one is None:
        points = [
            {"target": r, "weights": list(equal), "variance": var_equal}
            for r in tgt
        ]
        return {"points": points, "status": "singular"}
    a_coef = sum(sol_mu)
    b_coef = sum(m * s for m, s in zip(mu_v, sol_mu))
    c_coef = sum(sol_one)
    det = b_coef * c_coef - a_coef * a_coef
    if abs(det) <= 1e-12 * max(1.0, abs(b_coef * c_coef)):
        points = [
            {"target": r, "weights": list(equal), "variance": var_equal}
            for r in tgt
        ]
        return {"points": points, "status": "degenerate"}
    points = []
    for r in tgt:
        lam = (c_coef * r - a_coef) / det
        nu = (b_coef - a_coef * r) / det
        weights = [
            lam * sm + nu * so for sm, so in zip(sol_mu, sol_one)
        ]
        variance = (c_coef * r * r - 2.0 * a_coef * r + b_coef) / det
        variance = variance if (math.isnan(variance) or variance > 0.0) else 0.0
        points.append({"target": r, "weights": weights, "variance": variance})
    return {"points": points, "status": "ok"}


def _portfolio_sharpe(weights, mu, mat, rf):
    """组合夏普：(μ'w − rf)/sqrt(w'Σw)；方差 <= 0 时 0.0（NaN 照传）。"""
    var = sum(
        weights[i] * mat[i][j] * weights[j]
        for i in range(len(mat))
        for j in range(len(mat))
    )
    if var <= 0.0:
        return 0.0
    ret = sum(m * w for m, w in zip(mu, weights)) - rf
    return ret / math.sqrt(var)


def max_sharpe(mu, cov, risk_free=0.0):
    """最大夏普（切点）组合（§13.4.4）：解析解 w ∝ Σ⁻¹(μ − rf·1)。

    形态：批纯函数（解析切点解，非迭代求解器）。归一化
    w = Σ⁻¹(μ − rf·1) / (1'Σ⁻¹(μ − rf·1)) 满足全投资约束
    （权重可为负，与 min_variance/qp_frontier 同口径）。

    参数：mu 长度 p 的期望收益；cov p*p 协方差方阵；risk_free
    无风险收益（缺省 0.0）。
    返回 dict：{"weights": list, "status": "ok"|"singular"|
    "degenerate", "sharpe": float}。Σ 奇异（_solve_linear 失败）
    → "singular"；1'Σ⁻¹(μ − rf·1) 绝对值 <= 1e-12（含 μ = rf·1
    的零超额）→ "degenerate"：两者均确定性降级等权（sharpe 取
    等权组合实算值）。方差 <= 0 时 sharpe = 0.0（半正定保护）；
    NaN 按 IEEE 传播不清洗。
    """
    p = _square_matrix_ok(cov)
    if p == 0:
        raise ValueError("max_sharpe: cov 必须为 p*p 方阵")
    if len(mu) != p:
        raise ValueError("max_sharpe: mu 长度必须与 cov 维度一致")
    mat = [[float(v) for v in row] for row in cov]
    mu_v = [float(v) for v in mu]
    rf = float(risk_free)
    excess = [m - rf for m in mu_v]
    equal = [1.0 / p] * p
    sol = _solve_linear(mat, excess)
    if sol is None:
        return {
            "weights": equal,
            "status": "singular",
            "sharpe": _portfolio_sharpe(equal, mu_v, mat, rf),
        }
    denom = sum(sol)
    if abs(denom) <= 1e-12:
        return {
            "weights": equal,
            "status": "degenerate",
            "sharpe": _portfolio_sharpe(equal, mu_v, mat, rf),
        }
    weights = [v / denom for v in sol]
    return {
        "weights": weights,
        "status": "ok",
        "sharpe": _portfolio_sharpe(weights, mu_v, mat, rf),
    }


def oas_shrinkage(returns):
    """OAS（Oracle Approximating Shrinkage，Chen et al. 2010）收缩协方差。

    与 cov_shrinkage（Ledoit-Wolf 2004）同目标（缩放单位阵 m·I）、
    同口径（S = (1/n)·Σxx'，纯标准库）的替代估计量。ρ 为 OAS
    近似最优收缩强度：

        μ_j = 列均值；x_k = 去均值行；S = (1/n)·Σ_k x_k x_k'；
        tr = tr(S)；tr2 = tr(S²) = Σ_ij S_ij²；m = tr/p；
        ρ = [(1 − 2/p)·tr2 + tr²] / [(n + 1 − 2/p)·(tr2 − tr²/p)]，
        截断到 [0, 1]（论文 Thm 3 注 [0,1] 为天然界，截断仅数值防护）；
        cov = (1 − ρ)·S + ρ·m·I。

    返回 dict（与 cov_shrinkage 同构）：{"cov": p*p 矩阵, "rho": ρ,
    "mu": p 列均值, "n": n, "p": p}。分母为 0 → ρ 取 1.0：S 为零
    （去心后全零，含 n=1 与全同行，此时 cov 为零矩阵）或 p=1
    （tr2 = tr² → tr2 − tr²/p 恒为 0，此时 m·I = S，cov 仍为 S）；
    ρ 公式数值越界时截回 [0, 1]（半
    正定保护：S 半正定且 m ≥ 0 时收缩结果保持半正定）；NaN 按
    IEEE 传播不清洗（NaN 不参与截断）。
    """
    if not returns:
        raise ValueError("oas_shrinkage: returns 不能为空")
    n = len(returns)
    p = len(returns[0])
    if p == 0:
        raise ValueError("oas_shrinkage: 每行至少 1 个资产")
    rows = []
    for row in returns:
        if len(row) != p:
            raise ValueError("oas_shrinkage: 所有行长度必须一致")
        rows.append([float(v) for v in row])
    mu = [sum(row[j] for row in rows) / n for j in range(p)]
    x = [[row[j] - mu[j] for j in range(p)] for row in rows]
    s = [
        [sum(x[k][i] * x[k][j] for k in range(n)) / n for j in range(p)]
        for i in range(p)
    ]
    tr = sum(s[i][i] for i in range(p))
    tr2 = sum(s[i][j] * s[i][j] for i in range(p) for j in range(p))
    m = tr / p
    numer = (1.0 - 2.0 / p) * tr2 + tr * tr
    denom = (n + 1.0 - 2.0 / p) * (tr2 - tr * tr / p)
    if denom == 0.0:
        rho = 1.0
    else:
        rho = numer / denom
    if rho != rho:
        pass
    elif rho < 0.0:
        rho = 0.0
    elif rho > 1.0:
        rho = 1.0
    cov = [
        [
            (1.0 - rho) * s[i][j] + (rho * m if i == j else 0.0)
            for j in range(p)
        ]
        for i in range(p)
    ]
    return {"cov": cov, "rho": rho, "mu": mu, "n": n, "p": p}


def _jacobi_eigh(matrix, tol=1e-12, max_sweeps=50):
    """对称矩阵 Jacobi 特征分解（循环扫描，确定性迭代预算）。

    返回 (eigvals, eigvecs)：eigvals 降序；eigvecs 第 i 个为对应
    eigvals[i] 的特征列向量。收敛阈与扫描上限固定（tol/max_sweeps
    有界预算）；NaN 输入按 IEEE 传播（比较永假 → 迭代至预算上限，
    结果确定性）。
    """
    dim = len(matrix)
    mat = [list(map(float, row)) for row in matrix]
    vecs = [
        [1.0 if i == j else 0.0 for j in range(dim)] for i in range(dim)
    ]
    fro = math.sqrt(sum(v * v for row in mat for v in row))
    for _ in range(int(max_sweeps)):
        off = math.sqrt(
            sum(
                mat[i][j] ** 2
                for i in range(dim)
                for j in range(dim)
                if i != j
            )
        )
        if off <= tol * max(1.0, fro):
            break
        for i in range(dim - 1):
            for j in range(i + 1, dim):
                if abs(mat[i][j]) <= tol * max(1.0, fro) * 1e-3:
                    continue
                theta = (mat[j][j] - mat[i][i]) / (2.0 * mat[i][j])
                sign = 1.0 if theta >= 0.0 else -1.0
                t = sign / (abs(theta) + math.sqrt(theta * theta + 1.0))
                c = 1.0 / math.sqrt(t * t + 1.0)
                s = t * c
                for k in range(dim):
                    mik, mjk = mat[i][k], mat[j][k]
                    mat[i][k] = c * mik - s * mjk
                    mat[j][k] = s * mik + c * mjk
                for k in range(dim):
                    mki, mkj = mat[k][i], mat[k][j]
                    mat[k][i] = c * mki - s * mkj
                    mat[k][j] = s * mki + c * mkj
                for k in range(dim):
                    vki, vkj = vecs[k][i], vecs[k][j]
                    vecs[k][i] = c * vki - s * vkj
                    vecs[k][j] = s * vki + c * vkj
    order = sorted(range(dim), key=lambda idx: -mat[idx][idx])
    eigvals = [mat[i][i] for i in order]
    eigvecs = [[vecs[r][i] for r in range(dim)] for i in order]
    return eigvals, eigvecs


def pca_svd(returns, n_components=None):
    """PCA 因子模型：增量 SVD（§13.4.4「增量 SVD / 在线 PCA」）。

    形态裁定：批纯函数——「增量」指 SVD 按行序贯更新（Ross et al.
    2008 序贯 Karhunen-Loève：每行作秩一更新，小矩阵 SVD 后截断
    回 k 维），非 L/V 槽状态机（family_d 契约纯函数、按周期重算，
    31e20d 函数代表清单「PCA 因子模型」行槽即周期重算口径）。小
    矩阵 SVD 经对称 Jacobi（_jacobi_eigh 于 M'M）实现，每步重正
    交化，分量正交性漂移受 Jacobi 容差（相对 1e-12）控制。

    算法（对每行去心后的 x）：y = U'x；h = x − U·y（残差）；
    ρ = ||h||；M = [[diag(sv), y], [0…0, ρ]]；对 M'M 作 Jacobi 特
    征分解 → 新奇异值 s = sqrt(λ)；新 U = [U | h/ρ]·Û（ρ 近 0 时
    末列取零向量；s 近 0 时对应零分量）。内部基维持
    min(已见行数, p) 维全保真（不逐步截断真信号，内存 O(p²) 有
    界），仅在返回时截断至 n_components。

    参数：returns n 行 p 列观测矩阵（行=期，列=资产）；n_components
    主成分数 k（缺省 min(n, p)；须 1 ≤ k ≤ min(n, p)，int 收敛）。
    返回 dict：{"components": k 个主轴（各长 p，第 i 行为第 i 主
    轴）, "singular_values": k, "explained_variance": k（λ_i =
    s_i²/(n−1)，n=1 时 0.0）, "explained_ratio": k（对全数据总方
    差的占比）, "mean": p 列均值, "total_variance": 全数据总方差,
    "n": n, "p": p}。输出截断：任意 k 均为精确 top-k（内部全保
    真序贯更新、输出时截断）。秩不足（k 内零奇异值）→ 对应分量
    为零向量（确定性）；NaN 按 IEEE 传播不清洗。
    """
    if not returns:
        raise ValueError("pca_svd: returns 不能为空")
    n = len(returns)
    p = len(returns[0])
    if p == 0:
        raise ValueError("pca_svd: 每行至少 1 个资产")
    for row in returns:
        if len(row) != p:
            raise ValueError("pca_svd: 所有行长度必须一致")
    rows = [[float(v) for v in row] for row in returns]
    k_max = min(n, p)
    if n_components is None:
        k = k_max
    else:
        k = int(n_components)
        if k < 1 or k > k_max:
            raise ValueError(f"pca_svd: n_components 须在 1 与 {k_max} 之间")
    mean = [sum(row[j] for row in rows) / n for j in range(p)]
    centered = [[row[j] - mean[j] for j in range(p)] for row in rows]
    total_sq = sum(v * v for row in centered for v in row)
    tiny = 1e-12
    u_cols = []
    sv = []
    for x in centered:
        m = len(sv)
        y = [sum(u[i] * x[i] for i in range(p)) for u in u_cols]
        h = list(x)
        for c in range(m):
            yc = y[c]
            u = u_cols[c]
            for i in range(p):
                h[i] -= yc * u[i]
        nrm = math.sqrt(sum(v * v for v in h))
        if nrm > tiny:
            last_col = [v / nrm for v in h]
        else:
            last_col = [0.0] * p
        m1 = m + 1
        mtm = [[0.0] * m1 for _ in range(m1)]
        for a in range(m):
            mtm[a][a] = sv[a] * sv[a]
            mtm[a][m] = sv[a] * y[a]
            mtm[m][a] = mtm[a][m]
        mtm[m][m] = sum(v * v for v in y) + nrm * nrm
        eigvals, eigvecs = _jacobi_eigh(mtm)
        keep = min(m1, p)
        new_cols = []
        new_sv = []
        for j in range(keep):
            lam = eigvals[j]
            if lam != lam:
                sj = float("nan")
            elif lam > 0.0:
                sj = math.sqrt(lam)
            else:
                sj = 0.0
            if sj != sj:
                col = [float("nan")] * p
            elif sj > tiny:
                vj = eigvecs[j]
                mv = [sv[l] * vj[l] + y[l] * vj[m] for l in range(m)]
                mv.append(nrm * vj[m])
                q_cols = u_cols + [last_col]
                col = [
                    sum(q_cols[l][i] * mv[l] for l in range(m1)) / sj
                    for i in range(p)
                ]
            else:
                col = [0.0] * p
            new_cols.append(col)
            new_sv.append(sj)
        u_cols = new_cols
        sv = new_sv
    u_cols = u_cols[:k]
    sv = sv[:k]
    if n > 1:
        one_over = 1.0 / (n - 1)
        explained_variance = [s * s * one_over for s in sv]
        total_var = total_sq * one_over
    else:
        explained_variance = [s * s * 0.0 for s in sv]
        total_var = total_sq * 0.0
    if total_var != 0.0:
        explained_ratio = [ev / total_var for ev in explained_variance]
    else:
        explained_ratio = [ev * 0.0 for ev in explained_variance]
    return {
        "components": [list(col) for col in u_cols],
        "singular_values": list(sv),
        "explained_variance": explained_variance,
        "explained_ratio": explained_ratio,
        "mean": mean,
        "total_variance": total_var,
        "n": n,
        "p": p,
    }
