# -*- coding: utf-8 -*-
"""family_c：形态 C —— 截面变换（cross-sectional transforms）。

§13.4/§13.5 口径：
- 纯函数、无状态：输入同一时刻的一组值（截面），输出等长列表；
- 只依赖标准库，不 import engine；
- 模块级无可变全局状态（EPS 浮点常量、__all__ 元组除外）；
- NaN 按 IEEE 传播，不做清洗（上游 bar_validator 负责净化）。

与 family_a 的关系：cross_rank/cross_zscore 与 family_a.rank/zscore 语义一致
（0 基升序平均并列、总体口径），此处独立实现以保持四族互不依赖。

cross_zscore 的算术（两遍法 + math.sqrt）与 bodies/business.py 的
_cross_section 逐位一致：接线时 business 侧委托本函数后再自行取整，
保证既有 digest 级行为可复现。
"""

from __future__ import annotations

import math

EPS = 1e-12

__all__ = (
    "cross_rank",
    "cross_zscore",
    "cross_minmax",
    "industry_neutralize",
    "size_neutralize",
    "cross_corr",
)


def cross_rank(values):
    """截面排名：升序 0 基，并列取平均名次（与 family_a.rank 同语义）。

    例：[3.0, 1.0, 2.0] -> [2.0, 0.0, 1.0]；[1.0, 1.0, 2.0] -> [0.5, 0.5, 2.0]。
    """
    data = [float(v) for v in values]
    order = sorted(data)
    positions = {}
    for idx, v in enumerate(order):
        positions.setdefault(v, []).append(float(idx))
    averages = {v: sum(ps) / len(ps) for v, ps in positions.items()}
    return [averages[v] for v in data]


def cross_zscore(values):
    """截面标准化：总体口径 z-score（与 bodies._cross_section 数学逐位一致）。

    全组标准差 <= 1e-12（含全等值、全 0）时返回全 0.0；
    否则返回 (x - mean)/std，全精度不取整——调用方按需自行取整。
    """
    data = [float(v) for v in values]
    count = len(data)
    if count == 0:
        return []
    mean = sum(data) / count
    variance = sum((item - mean) ** 2 for item in data) / count
    std = math.sqrt(variance)
    if std <= EPS:
        return [0.0 for _ in data]
    return [(item - mean) / std for item in data]


def cross_minmax(values):
    """截面极差归一（增补）：y = (x - min)/(max - min)。

    极差 <= 1e-12（含全等值、单元素）时返回全 0.0；
    全精度不取整——调用方按需自行取整。
    """
    data = [float(v) for v in values]
    if not data:
        return []
    low = min(data)
    span = max(data) - low
    if span <= EPS:
        return [0.0 for _ in data]
    return [(item - low) / span for item in data]


def industry_neutralize(values, groups):
    """行业中性化：按组减去组均值（组内去均值）。

    values 与 groups 等长，组标签可为任意可哈希对象；
    某组含 NaN 时组均值按 IEEE 传播为 NaN，该组结果随之 NaN。
    """
    data = [float(v) for v in values]
    if len(groups) != len(data):
        raise ValueError("industry_neutralize: values/groups 长度必须一致")
    sums = {}
    counts = {}
    for v, g in zip(data, groups):
        sums[g] = sums.get(g, 0.0) + v
        counts[g] = counts.get(g, 0) + 1
    means = {g: sums[g] / counts[g] for g in sums}
    return [v - means[g] for v, g in zip(data, groups)]


def size_neutralize(values, sizes):
    """市值中性化：对 sizes 做 OLS 回归（含截距），返回残差。

    b = cov(s, v) / var(s)，a = mean(v) - b * mean(s)，残差 = v - (a + b * s)；
    var(s) <= 1e-12（市值无区分度）时退化为去均值（b = 0）。
    """
    data = [float(v) for v in values]
    size_data = [float(s) for s in sizes]
    if len(data) != len(size_data):
        raise ValueError("size_neutralize: values/sizes 长度必须一致")
    count = len(data)
    if count == 0:
        return []
    mean_v = sum(data) / count
    mean_s = sum(size_data) / count
    var_s = sum((s - mean_s) ** 2 for s in size_data) / count
    if var_s <= EPS:
        return [v - mean_v for v in data]
    cov_sv = sum(
        (s - mean_s) * (v - mean_v) for s, v in zip(size_data, data)
    ) / count
    b = cov_sv / var_s
    a = mean_v - b * mean_s
    return [v - (a + b * s) for v, s in zip(data, size_data)]


def cross_corr(series):
    """截面相关矩阵（§13.4.3 第 5 函数）：全截面价量序列 -> n×n 相关矩阵。

    形态裁定（依 §13.4.3 原文）：批纯函数、无状态——输入为全截面价量
    序列（n 条等长序列，每条一个标的，长度 m>=1），输出 n×n Pearson
    相关矩阵；表内"增量协方差矩阵 + 向量化"落为沿时间轴单遍增量累积
    协方差矩阵、再向量化归一的加速手段，而非 L 槽增量状态机（状态机
    形态属 family_b；family_c 模块契约为无状态纯函数）。

    口径：总体 Pearson，out[i][j] 与 family_a.corr(series[i], series[j])
    两两独立计算一致（1e-12 内）；任一侧方差 <= 1e-12（含常量列/单点
    列）该格为 0.0（family_a.corr 同约）；NaN 所在行/列经 IEEE 传播为
    NaN，未涉配对不受影响；归一取 cov/(sqrt(var_i)*sqrt(var_j))（数值
    稳定性：分母拆开避免 var_i*var_j 上溢/下溢）。序列长度不一致或某
    条为空抛 ValueError；输入 [] 返回 []。O(n^2*m) 时间，O(n^2) 空间。
    """
    data = [[float(v) for v in row] for row in series]
    n = len(data)
    if n == 0:
        return []
    m = len(data[0])
    if any(len(row) != m for row in data):
        raise ValueError("cross_corr: 序列长度必须一致")
    if m == 0:
        raise ValueError("cross_corr: 序列不能为空")
    means = [sum(row) / m for row in data]
    # 增量协方差矩阵：沿时间轴单遍增量累积中心化乘积（未除 m，总体口径）
    acc = [[0.0] * n for _ in range(n)]
    for t in range(m):
        centered = [data[i][t] - means[i] for i in range(n)]
        for i in range(n):
            ci = centered[i]
            row_acc = acc[i]
            for j in range(n):
                row_acc[j] += ci * centered[j]
    # 向量化归一：协方差 / (sqrt(var_i)*sqrt(var_j))（分母拆开避免上溢）
    out = []
    for i in range(n):
        var_i = acc[i][i] / m
        row = []
        for j in range(n):
            var_j = acc[j][j] / m
            if var_i <= EPS or var_j <= EPS:
                row.append(0.0)
            else:
                row.append(
                    (acc[i][j] / m) / (math.sqrt(var_i) * math.sqrt(var_j))
                )
        out.append(row)
    return out
