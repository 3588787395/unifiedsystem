"""形态 A：无状态纯函数（设计规范 v1.4 §13.4.1）。

约定：
- 全部函数为纯函数：无模块级可变状态、无全局缓存、无运行时分派注册表；
- 输入含 NaN 时结果按 IEEE-754 传播，本库不做静默修补（调用方负责清洗）；
- 仅依赖 Python 标准库；不 import engine；不引入第三方数值库；
- 序列类函数返回新列表，不修改入参。
"""

from __future__ import annotations

import math

# 零方差/零分母保护阈值（与业务横截面口径一致）
EPS = 1e-12

__all__ = (
    "EPS",
    "clip",
    "winsorize",
    "tanh",
    "sigmoid",
    "log1p",
    "sign",
    "quantile",
    "mean",
    "variance",
    "std",
    "zscore",
    "rank",
    "scale",
    "demean",
    "ma",
    "ema",
    "dema",
    "tema",
    "rsi",
    "macd",
    "atr",
    "bollinger",
    "cov",
    "corr",
    "beta",
    "tracking_error",
    "sharpe",
    "sortino",
    "calmar",
    "max_drawdown",
    "var_hist",
    "cvar_hist",
    "simple_return",
    "log_return",
    "returns",
    "log_returns",
    "roc_series",
    "realized_vol",
    "ewma_vol",
    "garch11_step",
)


# ── 变换/激活 ────────────────────────────────────────────────────────────────


def clip(value, lower=0.0, upper=1.0):
    """截断到闭区间 [lower, upper]。"""
    if value < lower:
        return float(lower)
    if value > upper:
        return float(upper)
    return float(value)


def winsorize(values, lower=0.05, upper=0.95):
    """缩尾：把每个值截断到经验分位 [lower, upper] 区间（线性插值分位）。"""
    if not values:
        return []
    lo = quantile(values, float(lower))
    hi = quantile(values, float(upper))
    return [clip(item, lo, hi) for item in values]


def tanh(value):
    """双曲正切。"""
    return math.tanh(float(value))


def sigmoid(value):
    """数值稳定的逻辑函数。"""
    x = float(value)
    if x >= 0.0:
        z = math.exp(-x)
        return 1.0 / (1.0 + z)
    z = math.exp(x)
    return z / (1.0 + z)


def log1p(value):
    """log(1+x)，对接近 0 的 x 保持精度。"""
    return math.log1p(float(value))


def sign(value):
    """符号：正 1.0、负 -1.0、零（含 -0.0）0.0。"""
    x = float(value)
    if x > 0.0:
        return 1.0
    if x < 0.0:
        return -1.0
    return 0.0


# ── 描述统计 ─────────────────────────────────────────────────────────────────


def quantile(values, q):
    """线性插值分位数，q∈[0,1]；空序列抛 ValueError。"""
    data = sorted(float(v) for v in values)
    if not data:
        raise ValueError("quantile: 空序列")
    if len(data) == 1:
        return data[0]
    pos = clip(float(q), 0.0, 1.0) * (len(data) - 1)
    low = int(math.floor(pos))
    high = min(low + 1, len(data) - 1)
    frac = pos - low
    return data[low] * (1.0 - frac) + data[high] * frac


def mean(values):
    """算术平均；空序列抛 ValueError。"""
    data = [float(v) for v in values]
    if not data:
        raise ValueError("mean: 空序列")
    return sum(data) / len(data)


def variance(values):
    """总体方差（除以 n）；空序列抛 ValueError。"""
    data = [float(v) for v in values]
    if not data:
        raise ValueError("variance: 空序列")
    m = sum(data) / len(data)
    return sum((item - m) ** 2 for item in data) / len(data)


def std(values):
    """总体标准差；空序列抛 ValueError。"""
    return math.sqrt(variance(values))


def zscore(values):
    """z-score（总体口径）；零方差（std<=1e-12）时全部为 0。空序列返回 []。"""
    data = [float(v) for v in values]
    if not data:
        return []
    m = sum(data) / len(data)
    s = math.sqrt(sum((item - m) ** 2 for item in data) / len(data))
    if s <= EPS:
        return [0.0 for _ in data]
    return [(item - m) / s for item in data]


def rank(values):
    """0 起升序平均秩（并列取平均），返回与输入等长的浮点列表。"""
    data = [float(v) for v in values]
    if not data:
        return []
    order = sorted(range(len(data)), key=lambda i: data[i])
    ranks = [0.0] * len(data)
    start = 0
    while start < len(order):
        stop = start
        while stop + 1 < len(order) and data[order[stop + 1]] == data[order[start]]:
            stop += 1
        average = (start + stop) / 2.0
        for position in range(start, stop + 1):
            ranks[order[position]] = average
        start = stop + 1
    return ranks


def scale(values, target=1.0):
    """L1 缩放：使绝对值之和等于 target；绝对值之和为 0 时原样返回。"""
    data = [float(v) for v in values]
    total = sum(abs(item) for item in data)
    if total <= EPS:
        return list(data)
    factor = float(target) / total
    return [item * factor for item in data]


def demean(values):
    """去均值；空序列返回 []。"""
    data = [float(v) for v in values]
    if not data:
        return []
    m = sum(data) / len(data)
    return [item - m for item in data]


# ── 批量技术指标 ─────────────────────────────────────────────────────────────


def ma(values, window):
    """简单移动平均（尾随窗口，逐点独立重算）；窗口未满处为 None。"""
    w = int(window)
    if w < 1:
        raise ValueError("ma: window 必须 >= 1")
    data = [float(v) for v in values]
    out = [None] * len(data)
    for i in range(w - 1, len(data)):
        out[i] = sum(data[i - w + 1 : i + 1]) / w
    return out


def ema(values, period):
    """指数移动平均（alpha=2/(period+1)），首值种子，全序列有定义。"""
    p = int(period)
    if p < 1:
        raise ValueError("ema: period 必须 >= 1")
    data = [float(v) for v in values]
    if not data:
        return []
    alpha = 2.0 / (p + 1.0)
    out = [data[0]]
    for item in data[1:]:
        out.append(alpha * item + (1.0 - alpha) * out[-1])
    return out


def dema(values, period):
    """双指数移动平均：DEMA = 2*EMA1 - EMA(EMA1)。"""
    first = ema(values, period)
    second = ema(first, period)
    return [2.0 * a - b for a, b in zip(first, second)]


def tema(values, period):
    """三指数移动平均：TEMA = 3*E1 - 3*E2 + E3。"""
    e1 = ema(values, period)
    e2 = ema(e1, period)
    e3 = ema(e2, period)
    return [3.0 * a - 3.0 * b + c for a, b, c in zip(e1, e2, e3)]


def _rsi_value(avg_gain, avg_loss):
    if avg_loss <= 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    if avg_gain <= 0.0:
        return 0.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi(values, period=14):
    """Wilder RSI。

    约定：change[i] = values[i] - values[i-1]（i>=1）；种子 = 前 period 个
    变化的简单均值；RSI 在第 period 个变化（i == period）处首次有值，此前
    为 None。avg_gain 与 avg_loss 同时为 0 时 RSI = 50。
    """
    p = int(period)
    if p < 1:
        raise ValueError("rsi: period 必须 >= 1")
    data = [float(v) for v in values]
    out = [None] * len(data)
    if len(data) < 2:
        return out
    avg_gain = None
    avg_loss = None
    gain_sum = 0.0
    loss_sum = 0.0
    for i in range(1, len(data)):
        change = data[i] - data[i - 1]
        gain = change if change > 0.0 else 0.0
        loss = -change if change < 0.0 else 0.0
        if avg_gain is None:
            gain_sum += gain
            loss_sum += loss
            if i < p:
                continue
            avg_gain = gain_sum / p
            avg_loss = loss_sum / p
        else:
            avg_gain = (avg_gain * (p - 1) + gain) / p
            avg_loss = (avg_loss * (p - 1) + loss) / p
        out[i] = _rsi_value(avg_gain, avg_loss)
    return out


def macd(values, fast=12, slow=26, signal=9):
    """MACD，返回 {"macd","signal","hist"}（均与输入等长）。

    macd = EMA(fast) - EMA(slow)，自 i == slow-1 起有值；
    signal = macd 线的 EMA(signal)（首个 macd 值作种子），与 macd 同步有值；
    hist = macd - signal。
    """
    data = [float(v) for v in values]
    if not data:
        return {"macd": [], "signal": [], "hist": []}
    fast_line = ema(data, int(fast))
    slow_line = ema(data, int(slow))
    macd_line = [None] * len(data)
    for i in range(int(slow) - 1, len(data)):
        macd_line[i] = fast_line[i] - slow_line[i]
    known = [v for v in macd_line if v is not None]
    signal_known = ema(known, int(signal)) if known else []
    signal_line = [None] * len(data)
    position = 0
    for i in range(len(data)):
        if macd_line[i] is not None:
            signal_line[i] = signal_known[position]
            position += 1
    hist = [
        (m - s) if (m is not None and s is not None) else None
        for m, s in zip(macd_line, signal_line)
    ]
    return {"macd": macd_line, "signal": signal_line, "hist": hist}


def atr(highs, lows, closes, period=14):
    """Wilder ATR：TR[0] = high-low，此后 TR = max(h-l, |h-pc|, |l-pc|)。

    种子 = 前 period 个 TR 的简单均值（i == period-1 处首次有值），之后
    ATR = (ATR*(period-1) + TR)/period。三个序列长度必须一致。
    """
    p = int(period)
    if p < 1:
        raise ValueError("atr: period 必须 >= 1")
    high_data = [float(v) for v in highs]
    low_data = [float(v) for v in lows]
    close_data = [float(v) for v in closes]
    count = len(close_data)
    if not (len(high_data) == len(low_data) == count):
        raise ValueError("atr: high/low/close 长度必须一致")
    out = [None] * count
    if count == 0:
        return out
    tr_sum = 0.0
    atr_value = None
    for i in range(count):
        tr = high_data[i] - low_data[i]
        if i > 0:
            prev_close = close_data[i - 1]
            tr = max(tr, abs(high_data[i] - prev_close), abs(low_data[i] - prev_close))
        if atr_value is None:
            tr_sum += tr
            if i + 1 < p:
                continue
            atr_value = tr_sum / p
        else:
            atr_value = (atr_value * (p - 1) + tr) / p
        out[i] = atr_value
    return out


def bollinger(values, window=20, k=2.0):
    """布林带：中轨 = 窗口 MA，上/下轨 = 中轨 ± k*窗口 std（总体口径）。

    返回 {"upper","mid","lower"}，与输入等长，窗口未满处为 None；
    窗口 std 与 std() 同口径（除以 n）；NaN 按窗口传播（离开窗口即恢复）。
    """
    w = int(window)
    if w < 1:
        raise ValueError("bollinger: window 必须 >= 1")
    data = [float(v) for v in values]
    mid = ma(data, w)
    upper = [None] * len(data)
    lower = [None] * len(data)
    for i in range(w - 1, len(data)):
        s = std(data[i - w + 1 : i + 1])
        upper[i] = mid[i] + float(k) * s
        lower[i] = mid[i] - float(k) * s
    return {"upper": upper, "mid": mid, "lower": lower}


# ── 关系统计 ─────────────────────────────────────────────────────────────────


def cov(xs, ys):
    """总体协方差；序列为空或长度不一致抛 ValueError。"""
    a = [float(v) for v in xs]
    b = [float(v) for v in ys]
    if not a or len(a) != len(b):
        raise ValueError("cov: 序列为空或长度不一致")
    ma_ = sum(a) / len(a)
    mb_ = sum(b) / len(b)
    return sum((x - ma_) * (y - mb_) for x, y in zip(a, b)) / len(a)


def corr(xs, ys):
    """相关系数；任一侧零方差时为 0。"""
    va = variance(xs)
    vb = variance(ys)
    if va <= EPS or vb <= EPS:
        return 0.0
    return cov(xs, ys) / math.sqrt(va * vb)


def beta(xs, ys):
    """beta = cov(xs, ys)/var(ys)，即 xs 对 ys 的敏感度（如 beta(资产, 市场)）；ys 零方差时为 0。"""
    vb = variance(ys)
    if vb <= EPS:
        return 0.0
    return cov(xs, ys) / vb


def tracking_error(xs, ys):
    """跟踪误差：std(xs - ys)（每期、总体口径，不年化——年化由调用方乘 sqrt(周期数)）。

    序列为空或长度不一致抛 ValueError。
    """
    a = [float(v) for v in xs]
    b = [float(v) for v in ys]
    if not a or len(a) != len(b):
        raise ValueError("tracking_error: 序列为空或长度不一致")
    return std([x - y for x, y in zip(a, b)])


# ── 风险指标 ─────────────────────────────────────────────────────────────────


def sharpe(returns, rf=0.0):
    """（每期）夏普：mean(r-rf)/std(r)，总体口径；零波动返回 0。空序列抛 ValueError。"""
    data = [float(v) - float(rf) for v in returns]
    if not data:
        raise ValueError("sharpe: 空序列")
    m = sum(data) / len(data)
    s = math.sqrt(sum((item - m) ** 2 for item in data) / len(data))
    if s <= EPS:
        return 0.0
    return m / s


def sortino(returns, rf=0.0):
    """（每期）索提诺：mean(r-rf)/下行波动（仅对 r<rf 部分计波动）；无下行波动返回 0。"""
    data = [float(v) - float(rf) for v in returns]
    if not data:
        raise ValueError("sortino: 空序列")
    m = sum(data) / len(data)
    downside = math.sqrt(sum(min(item, 0.0) ** 2 for item in data) / len(data))
    if downside <= EPS:
        return 0.0
    return m / downside


def calmar(equity):
    """Calmar 比率：全期收益率 / |最大回撤|（每期口径，不年化——年化由调用方处理）。

    全期收益率 = equity[-1]/equity[0] - 1（需 equity[0] > 0）；回撤口径沿用
    max_drawdown（NaN 语义亦同）；不足两个点、首值非正或零回撤时返回 0
    （与 sharpe 零波动返 0 同约，避免除零）。
    """
    data = [float(v) for v in equity]
    if len(data) < 2 or data[0] <= 0.0:
        return 0.0
    drawdown = max_drawdown(data)
    if drawdown >= -EPS:
        return 0.0
    return (data[-1] / data[0] - 1.0) / abs(drawdown)


def max_drawdown(equity):
    """最大回撤（相对历史高点，<= 0）；不足两个点返回 0。"""
    data = [float(v) for v in equity]
    if len(data) < 2:
        return 0.0
    peak = data[0]
    mdd = 0.0
    for item in data:
        if item > peak:
            peak = item
        if peak > 0.0:
            mdd = min(mdd, item / peak - 1.0)
    return mdd


def var_hist(returns, alpha=0.05):
    """历史 VaR（损失为正数）：-quantile(returns, alpha)。空序列抛 ValueError。"""
    data = [float(v) for v in returns]
    if not data:
        raise ValueError("var_hist: 空序列")
    return -quantile(data, float(alpha))


def cvar_hist(returns, alpha=0.05):
    """历史 CVaR / 期望损失（损失为正数）：尾部（r <= -VaR）均值。空序列抛 ValueError。"""
    data = [float(v) for v in returns]
    if not data:
        raise ValueError("cvar_hist: 空序列")
    var_value = var_hist(data, float(alpha))
    tail = [item for item in data if item <= -var_value]
    if not tail:
        return var_value
    return -sum(tail) / len(tail)


# ── 收益率 ───────────────────────────────────────────────────────────────────


def simple_return(base, latest):
    """简单收益率 (latest-base)/base；base 为 0 抛 ZeroDivisionError（调用方保证非零）。"""
    return (float(latest) - float(base)) / float(base)


def log_return(base, latest):
    """对数收益率 log(latest/base)；base 为 0 或比值为负抛 ValueError。"""
    return math.log(float(latest) / float(base))


def returns(prices):
    """逐点简单收益率：r[i] = (p[i+1]-p[i])/p[i]；长度 = len(prices)-1。"""
    data = [float(v) for v in prices]
    return [simple_return(data[i], data[i + 1]) for i in range(len(data) - 1)]


def log_returns(prices):
    """逐点对数收益率；长度 = len(prices)-1。"""
    data = [float(v) for v in prices]
    return [log_return(data[i], data[i + 1]) for i in range(len(data) - 1)]


def roc_series(values, lag=5):
    """尾随变化率序列：roc[i] = (v[i]-v[i-lag])/v[i-lag]；i<lag 处为 None。

    （增补函数：动量因子 O(1) 增量接线所需，family_b.rolling_roc 的批量对照。）
    """
    lag_ = int(lag)
    if lag_ < 1:
        raise ValueError("roc_series: lag 必须 >= 1")
    data = [float(v) for v in values]
    out = [None] * len(data)
    for i in range(lag_, len(data)):
        out[i] = simple_return(data[i - lag_], data[i])
    return out


# ── 波动率 ───────────────────────────────────────────────────────────────────


def realized_vol(returns):
    """已实现波动率（每期口径）：sqrt(mean(r²))，不中心化——Σr² 实现方差按期归一。

    与 std()（中心化）相区分：均值近零时两者近似相等；空序列抛 ValueError。
    """
    data = [float(v) for v in returns]
    if not data:
        raise ValueError("realized_vol: 空序列")
    return math.sqrt(sum(item * item for item in data) / len(data))


def ewma_vol(returns, lam=0.94):
    """EWMA 波动率序列（RiskMetrics 递推）：σ²_t = λ·σ²_{t-1} + (1-λ)·r_t²。

    种子 σ²_0 = r_0²（t 期估计含 t 期收益）；返回与输入等长的每期波动率
    （标准差，非方差）序列；lam 须在 (0,1) 开区间；空序列返回 []；
    NaN 进入方差后永久传播（IEEE 约定）。
    """
    decay = float(lam)
    if not 0.0 < decay < 1.0:
        raise ValueError("ewma_vol: lam 须在 (0,1) 开区间")
    data = [float(v) for v in returns]
    if not data:
        return []
    variance = data[0] * data[0]
    out = [math.sqrt(variance)]
    for item in data[1:]:
        variance = decay * variance + (1.0 - decay) * item * item
        out.append(math.sqrt(variance))
    return out


def garch11_step(prev_return, prev_var, omega, alpha, beta):
    """GARCH(1,1) 条件方差单步更新：σ²_t = ω + α·r²_{t-1} + β·σ²_{t-1}。

    返回条件方差（非波动率，开方由调用方决定）；无状态标量函数。
    参数须满足 ω > 0、α >= 0、β >= 0、α+β < 1（协方差平稳约束，
    边界 α+β=1 即 IGARCH/EWMA 不在 GARCH(1,1) 定义内）、prev_var >= 0，
    违者抛 ValueError；NaN 按传播处理（IEEE 约定）。
    """
    w = float(omega)
    a = float(alpha)
    b = float(beta)
    v = float(prev_var)
    r = float(prev_return)
    if w <= 0.0 or a < 0.0 or b < 0.0 or a + b >= 1.0:
        raise ValueError("garch11_step: 须满足 omega>0, alpha>=0, beta>=0, alpha+beta<1")
    if v < 0.0:
        raise ValueError("garch11_step: prev_var 须 >= 0")
    return w + a * r * r + b * v
