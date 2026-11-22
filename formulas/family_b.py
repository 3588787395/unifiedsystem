"""形态 B：增量滚动函数（设计规范 v1.4 §13.4.2）。

约定：
- 步进函数统一签名 (window_state, x, params) -> (window_state', y)；
- window_state 为调用方（统一体 L 槽）持有的纯 JSON 字典（仅 dict/list/
  float/int/None），可随快照字节级持久化并在恢复后继续步进；
- 步进函数就地更新并返回同一状态字典；跨事件批次的不可变快照语义由
  统一体的快照/恢复机制保证，本模块不复制、不缓存；
- 除 EMA/DEMA/TEMA/VWAP/P²（自首个样本即有定义）外，窗口未满时 y=None；
- 输入含 NaN 时结果按 IEEE-754 传播，不静默修补（调用方负责清洗）；
- 本模块无模块级可变状态、无全局缓存、不 import engine，仅依赖标准库。
"""

from __future__ import annotations

import math

# 零方差/零分母保护阈值（与业务横截面口径一致）
EPS = 1e-12

__all__ = (
    "EPS",
    "ring_init",
    "ring_push",
    "ring_values",
    "rolling_sum_init",
    "rolling_sum",
    "rolling_mean_init",
    "rolling_mean",
    "rolling_var_init",
    "rolling_var",
    "rolling_std_init",
    "rolling_std",
    "rolling_zscore_init",
    "rolling_zscore",
    "rolling_cov_init",
    "rolling_cov",
    "rolling_corr_init",
    "rolling_corr",
    "rolling_max_init",
    "rolling_max",
    "rolling_min_init",
    "rolling_min",
    "rolling_roc_init",
    "rolling_roc",
    "ema_init",
    "ema",
    "dema_init",
    "dema",
    "tema_init",
    "tema",
    "ewma_cov_init",
    "ewma_cov",
    "ewma_corr_init",
    "ewma_corr",
    "rsi_init",
    "rsi",
    "atr_init",
    "atr",
    "adx_init",
    "adx",
    "vwap_init",
    "vwap",
    "p2_quantile_init",
    "p2_quantile",
)


# ── 环形缓冲核心 ─────────────────────────────────────────────────────────────


def ring_init(window):
    """环形缓冲状态：window=容量，buf=元素，head=下一写槽（满时指向最老值），count=累计推入数。"""
    w = int(window)
    if w < 1:
        raise ValueError("ring_init: window 必须 >= 1")
    return {"window": w, "buf": [], "head": 0, "count": 0}


def _ring_push(state, x):
    """推入 x（就地）；返回被挤出的旧最老值（未满时为 None）。"""
    w = state["window"]
    if state["count"] < w:
        state["buf"].append(x)
        state["count"] += 1
        return None
    evicted = state["buf"][state["head"]]
    state["buf"][state["head"]] = x
    state["head"] = (state["head"] + 1) % w
    state["count"] += 1
    return evicted


def _ring_values(state):
    """按时间顺序返回窗口内容副本（O(window)，供周期性任务物化视图）。"""
    w = state["window"]
    if state["count"] <= w:
        return list(state["buf"])
    head = state["head"]
    buf = state["buf"]
    return buf[head:] + buf[:head]


def ring_push(state, x, params=None):
    """通用环形缓冲步进：y = 被挤出的值（未满时为 None）。"""
    return state, _ring_push(state, float(x))


def ring_values(state):
    """按时间顺序返回窗口内容副本。"""
    return _ring_values(state)


# ── 滚动和 / 滚动均值（环形缓冲 + 滚动和） ──────────────────────────────────


def rolling_sum_init(window):
    state = ring_init(window)
    state["sum"] = 0.0
    return state


def rolling_sum(state, x, params=None):
    """滚动和：环形缓冲 + 滚动和，O(1) 步进；未满窗口 y=None。"""
    x = float(x)
    evicted = _ring_push(state, x)
    if evicted is None:
        state["sum"] += x
    else:
        state["sum"] += x - evicted
    if state["count"] < state["window"]:
        return state, None
    return state, state["sum"]


def rolling_mean_init(window):
    return rolling_sum_init(window)


def rolling_mean(state, x, params=None):
    """滚动均值：O(1) 步进；未满窗口 y=None。"""
    state, total = rolling_sum(state, x, params)
    if total is None:
        return state, None
    return state, total / state["window"]


# ── 滚动方差 / 标准差 / z-score（Welford 增删） ─────────────────────────────


def rolling_var_init(window):
    state = ring_init(window)
    state["mean"] = 0.0
    state["m2"] = 0.0
    return state


def _welford_step(state, x):
    """环形缓冲 + Welford 增删，就地维护 (mean, m2, buf, head, count)。"""
    w = state["window"]
    if state["count"] < w:
        # 未满：只增不删
        n = state["count"] + 1
        delta = x - state["mean"]
        state["mean"] += delta / n
        state["m2"] += delta * (x - state["mean"])
        state["buf"].append(x)
        state["count"] = n
        return
    # 已满：先删最老值，再加新值（推导见 Welford 在线算法）
    evicted = state["buf"][state["head"]]
    old_mean = state["mean"]
    new_mean = old_mean - (evicted - old_mean) / (w - 1)
    state["m2"] -= (evicted - old_mean) * (evicted - new_mean)
    state["mean"] = new_mean
    delta = x - state["mean"]
    state["mean"] += delta / w
    state["m2"] += delta * (x - state["mean"])
    state["buf"][state["head"]] = x
    state["head"] = (state["head"] + 1) % w
    state["count"] += 1


def rolling_var(state, x, params=None):
    """滚动总体方差（Welford 增删，数值稳定）；未满窗口 y=None。"""
    _welford_step(state, float(x))
    w = state["window"]
    if state["count"] < w:
        return state, None
    return state, state["m2"] / w


def rolling_std_init(window):
    return rolling_var_init(window)


def rolling_std(state, x, params=None):
    """滚动总体标准差（Welford）；未满窗口 y=None。"""
    state, v = rolling_var(state, x, params)
    if v is None:
        return state, None
    return state, math.sqrt(v)


def rolling_zscore_init(window):
    return rolling_var_init(window)


def rolling_zscore(state, x, params=None):
    """滚动 z-score：y = 新值在含自身的满窗口内的标准化值；零方差（std<=1e-12）时 y=0。"""
    x = float(x)
    _welford_step(state, x)
    w = state["window"]
    if state["count"] < w:
        return state, None
    std_value = math.sqrt(state["m2"] / w)
    if std_value <= EPS:
        return state, 0.0
    return state, (x - state["mean"]) / std_value


# ── 滚动协方差 / 相关系数（成对 Welford 增删） ────────────────────────────────


def rolling_cov_init(window):
    """成对 Welford 状态：环形缓冲存 [x, y] 对，就地维护
    (mean_x, mean_y, c, m2x, m2y)；rolling_corr_init 为其别名。"""
    state = ring_init(window)
    state["mean_x"] = 0.0
    state["mean_y"] = 0.0
    state["c"] = 0.0
    state["m2x"] = 0.0
    state["m2y"] = 0.0
    return state


def _pair_welford_step(state, x, y):
    """环形缓冲（[x, y] 对）+ 成对 Welford 增删，就地维护联合矩，O(1)。

    满窗删除项：c -= (xo-new_mx)*(yo-old_my)；m2x/m2y 与 _welford_step
    同式（乘法交换律变形）。w==1 走快路径（重置单点均值/零矩），避免
    /(w-1) 除零。
    """
    w = state["window"]
    if w == 1:
        if state["count"] < w:
            state["buf"].append([x, y])
        else:
            state["buf"][0] = [x, y]
        state["count"] += 1
        state["mean_x"] = x
        state["mean_y"] = y
        state["c"] = 0.0
        state["m2x"] = 0.0
        state["m2y"] = 0.0
        return
    if state["count"] < w:
        n = state["count"] + 1
        dx = x - state["mean_x"]
        dy = y - state["mean_y"]
        state["mean_x"] += dx / n
        state["mean_y"] += dy / n
        state["c"] += dx * (y - state["mean_y"])
        state["m2x"] += dx * (x - state["mean_x"])
        state["m2y"] += dy * (y - state["mean_y"])
        state["buf"].append([x, y])
        state["count"] = n
        return
    xo, yo = state["buf"][state["head"]]
    old_mx = state["mean_x"]
    old_my = state["mean_y"]
    new_mx = old_mx - (xo - old_mx) / (w - 1)
    new_my = old_my - (yo - old_my) / (w - 1)
    state["c"] -= (xo - new_mx) * (yo - old_my)
    state["m2x"] -= (xo - old_mx) * (xo - new_mx)
    state["m2y"] -= (yo - old_my) * (yo - new_my)
    state["mean_x"] = new_mx
    state["mean_y"] = new_my
    dx = x - state["mean_x"]
    dy = y - state["mean_y"]
    state["mean_x"] += dx / w
    state["mean_y"] += dy / w
    state["c"] += dx * (y - state["mean_y"])
    state["m2x"] += dx * (x - state["mean_x"])
    state["m2y"] += dy * (y - state["mean_y"])
    state["buf"][state["head"]] = [x, y]
    state["head"] = (state["head"] + 1) % w
    state["count"] += 1


def rolling_cov(state, pair, params=None):
    """滚动总体协方差（成对 Welford，数值稳定，O(1)）：pair = (x, y)。

    与 family_a.cov 同口径（除以 n）；未满窗口 y=None；NaN 污染均值/矩后
    永久传播（Welford 状态为全流累计量，窗口滑出后亦不恢复，调用方须
    清洗或重置状态）。
    """
    x = float(pair[0])
    y = float(pair[1])
    _pair_welford_step(state, x, y)
    if state["count"] < state["window"]:
        return state, None
    return state, state["c"] / state["window"]


def rolling_corr_init(window):
    """rolling_corr 状态与 rolling_cov 同构（rolling_min_init 先例别名）。"""
    return rolling_cov_init(window)


def rolling_corr(state, pair, params=None):
    """滚动相关系数（成对 Welford，数值稳定，O(1)）：pair = (x, y)。

    与 family_a.corr 同口径：corr = c/sqrt(m2x*m2y)（总体矩）；m2x 或
    m2y <= 1e-12 时 y=0.0（零方差保护）；未满窗口 y=None；NaN 语义同
    rolling_cov（污染后永久传播）。
    """
    x = float(pair[0])
    y = float(pair[1])
    _pair_welford_step(state, x, y)
    if state["count"] < state["window"]:
        return state, None
    if state["m2x"] <= EPS or state["m2y"] <= EPS:
        return state, 0.0
    return state, state["c"] / math.sqrt(state["m2x"] * state["m2y"])


# ── 滚动最大 / 最小（单调双端队列） ──────────────────────────────────────────


def rolling_max_init(window):
    """单调队列状态：dq = [绝对索引, 值] 对的列表（JSON 安全），count = 累计样本数。"""
    w = int(window)
    if w < 1:
        raise ValueError("rolling_max_init: window 必须 >= 1")
    return {"window": w, "dq": [], "count": 0}


def rolling_max(state, x, params=None):
    """滚动最大值：单调双端队列，均摊 O(1)；未满窗口 y=None。"""
    x = float(x)
    dq = state["dq"]
    index = state["count"]
    w = state["window"]
    while dq and dq[-1][1] <= x:
        dq.pop()
    dq.append([index, x])
    while dq[0][0] <= index - w:
        dq.pop(0)
    state["count"] = index + 1
    if state["count"] < w:
        return state, None
    return state, dq[0][1]


def rolling_min_init(window):
    return rolling_max_init(window)


def rolling_min(state, x, params=None):
    """滚动最小值：单调双端队列（降序尾），均摊 O(1)；未满窗口 y=None。"""
    x = float(x)
    dq = state["dq"]
    index = state["count"]
    w = state["window"]
    while dq and dq[-1][1] >= x:
        dq.pop()
    dq.append([index, x])
    while dq[0][0] <= index - w:
        dq.pop(0)
    state["count"] = index + 1
    if state["count"] < w:
        return state, None
    return state, dq[0][1]


# ── 滚动变化率（增补：动量因子 O(1) 接线） ──────────────────────────────────


def rolling_roc_init(window):
    """window = 观测数（= 滞后 + 1），如 6 点动量对应 window=6。"""
    return ring_init(window)


def rolling_roc(state, x, params=None):
    """尾随变化率：y = (x - 窗口最老值)/窗口最老值；未满窗口 y=None。

    （增补函数，与 family_a.roc_series 同口径：window=6 等价 lag=5。
    本环形设计推入后 buf[head] 恒指向窗口最老值；最老值为 0 时抛
    ZeroDivisionError，调用方保证价格为正。）
    """
    x = float(x)
    w = state["window"]
    _ring_push(state, x)
    if state["count"] < w:
        return state, None
    oldest = state["buf"][state["head"]]
    return state, (x - oldest) / oldest


# ── EMA / DEMA / TEMA 递推 ───────────────────────────────────────────────────


def ema_init(period):
    p = int(period)
    if p < 1:
        raise ValueError("ema_init: period 必须 >= 1")
    return {"period": p, "alpha": 2.0 / (p + 1.0), "value": None, "count": 0}


def ema(state, x, params=None):
    """EMA 递推：首值种子，之后 value = alpha*x + (1-alpha)*value；y 自首个样本有定义。"""
    x = float(x)
    if state["value"] is None:
        state["value"] = x
    else:
        state["value"] = state["alpha"] * x + (1.0 - state["alpha"]) * state["value"]
    state["count"] += 1
    return state, state["value"]


def dema_init(period):
    return {"e1": ema_init(period), "e2": ema_init(period)}


def dema(state, x, params=None):
    """DEMA 递推：DEMA = 2*EMA(EMA) ；y 自首个样本有定义（与 family_a.dema 同口径）。"""
    _, y1 = ema(state["e1"], x)
    _, y2 = ema(state["e2"], y1)
    return state, 2.0 * y1 - y2


def tema_init(period):
    return {
        "e1": ema_init(period),
        "e2": ema_init(period),
        "e3": ema_init(period),
    }


def tema(state, x, params=None):
    """TEMA 递推：TEMA = 3*E1 - 3*E2 + E3；y 自首个样本有定义（与 family_a.tema 同口径）。"""
    _, y1 = ema(state["e1"], x)
    _, y2 = ema(state["e2"], y1)
    _, y3 = ema(state["e3"], y2)
    return state, 3.0 * y1 - 3.0 * y2 + y3


# ── EWMA 协方差 / 相关系数（RiskMetrics 指数加权累加器） ──────────────────────


def ewma_cov_init(lam=0.94):
    """指数加权协方差累加器状态：lam 为衰减因子（(0,1) 开区间）。"""
    decay = float(lam)
    if not 0.0 < decay < 1.0:
        raise ValueError("ewma_cov_init: lam 须在 (0,1) 开区间")
    return {"lam": decay, "s_xy": None, "s_xx": None, "s_yy": None, "count": 0}


def ewma_cov(state, pair, params=None):
    """EWMA 协方差（RiskMetrics 不中心化递推，O(1)）：pair = (x, y)。

    S_xy = lam*S_xy + (1-lam)*x*y；首样本种子 S_xy=x*y、S_xx=x*x、
    S_yy=y*y（自首个样本即有定义，同 EMA 族；对角线 S_xx 递推与
    family_a.ewma_vol 的方差同式）。NaN 污染累加器后永久传播。
    """
    x = float(pair[0])
    y = float(pair[1])
    if state["s_xy"] is None:
        state["s_xy"] = x * y
        state["s_xx"] = x * x
        state["s_yy"] = y * y
    else:
        lam = state["lam"]
        state["s_xy"] = lam * state["s_xy"] + (1.0 - lam) * x * y
        state["s_xx"] = lam * state["s_xx"] + (1.0 - lam) * x * x
        state["s_yy"] = lam * state["s_yy"] + (1.0 - lam) * y * y
    state["count"] += 1
    return state, state["s_xy"]


def ewma_corr_init(lam=0.94):
    """与 ewma_cov 共用累加器状态的同构别名。"""
    return ewma_cov_init(lam)


def ewma_corr(state, pair, params=None):
    """EWMA 相关系数（RiskMetrics，O(1)）：pair = (x, y)。

    corr = S_xy/sqrt(S_xx*S_yy)；S_xx 或 S_yy <= 1e-12 时 y=0.0（零方差
    保护，family_a.corr 同约）；自首个样本即有定义（同 EMA 族）；NaN
    语义同 ewma_cov（污染后永久传播）。
    """
    state, _ = ewma_cov(state, pair, params)
    if state["s_xx"] <= EPS or state["s_yy"] <= EPS:
        return state, 0.0
    return state, state["s_xy"] / math.sqrt(state["s_xx"] * state["s_yy"])


# ── RSI / ATR 递推（Wilder） ─────────────────────────────────────────────────


def _rsi_value(avg_gain, avg_loss):
    if avg_loss <= 0.0:
        return 100.0 if avg_gain > 0.0 else 50.0
    if avg_gain <= 0.0:
        return 0.0
    rs = avg_gain / avg_loss
    return 100.0 - 100.0 / (1.0 + rs)


def rsi_init(period):
    p = int(period)
    if p < 1:
        raise ValueError("rsi_init: period 必须 >= 1")
    return {
        "period": p,
        "prev": None,
        "avg_gain": None,
        "avg_loss": None,
        "gain_sum": 0.0,
        "loss_sum": 0.0,
        "count": 0,
    }


def rsi(state, close, params=None):
    """Wilder RSI 递推（约定同 family_a.rsi）：

    change = close - prev；首个 period 个变化的简单均值为种子，
    此后 avg = (avg*(period-1)+change)/period；不足 period 个变化时 y=None。
    """
    close = float(close)
    if state["prev"] is None:
        state["prev"] = close
        state["count"] = 1
        return state, None
    change = close - state["prev"]
    state["prev"] = close
    state["count"] += 1
    p = state["period"]
    gain = change if change > 0.0 else 0.0
    loss = -change if change < 0.0 else 0.0
    if state["avg_gain"] is None:
        state["gain_sum"] += gain
        state["loss_sum"] += loss
        if state["count"] - 1 < p:
            return state, None
        state["avg_gain"] = state["gain_sum"] / p
        state["avg_loss"] = state["loss_sum"] / p
    else:
        state["avg_gain"] = (state["avg_gain"] * (p - 1) + gain) / p
        state["avg_loss"] = (state["avg_loss"] * (p - 1) + loss) / p
    return state, _rsi_value(state["avg_gain"], state["avg_loss"])


def atr_init(period):
    p = int(period)
    if p < 1:
        raise ValueError("atr_init: period 必须 >= 1")
    return {"period": p, "prev_close": None, "tr_sum": 0.0, "atr": None, "count": 0}


def atr(state, bar, params=None):
    """Wilder ATR 递推（约定同 family_a.atr）：bar = (high, low, close)。

    TR = max(high-low, |high-prev_close|, |low-prev_close|)（首根无前收时
    取 high-low）；前 period 个 TR 的简单均值为种子（第 period 根 K 线首发），
    此后 ATR = (ATR*(period-1)+TR)/period；不足 period 根时 y=None。
    """
    high = float(bar[0])
    low = float(bar[1])
    close = float(bar[2])
    prev_close = state["prev_close"]
    tr = high - low
    if prev_close is not None:
        tr = max(tr, abs(high - prev_close), abs(low - prev_close))
    state["prev_close"] = close
    state["count"] += 1
    p = state["period"]
    if state["atr"] is None:
        state["tr_sum"] += tr
        if state["count"] < p:
            return state, None
        state["atr"] = state["tr_sum"] / p
    else:
        state["atr"] = (state["atr"] * (p - 1) + tr) / p
    return state, state["atr"]


# ── ADX（Wilder 趋势强度，组合 ATR 子状态） ──────────────────────────────────


def adx_init(period=14):
    """ADX 状态：内嵌 ATR 子状态（复用 atr/atr_init），Wilder 平滑 DM/DX。

    period 必须 >= 1；ADX 于第 2*period-1 根首发（前 p 根 DM 累积种子 +
    首 p 个 DX 的均值）。
    """
    p = int(period)
    if p < 1:
        raise ValueError("adx_init: period 必须 >= 1")
    return {
        "period": p,
        "count": 0,
        "prev_high": None,
        "prev_low": None,
        "atr": atr_init(p),
        "pdm": None,
        "mdm": None,
        "pdm_sum": 0.0,
        "mdm_sum": 0.0,
        "dx_sum": 0.0,
        "adx": None,
    }


def adx(state, bar, params=None):
    """ADX 平均趋向指数（Wilder，O(1)）：bar = (high, low, close)。

    +DM/-DM 取价幅比较（rsi 比较门限先例：NaN 经比较记 0）；TR 复用
    atr 子状态；DI = 100*DM/ATR（ATR<=1e-12 → DI=0）；DX = 100*|DI+−DI−|
    /(DI++DI−)（分母<=1e-12 → 0）；ADX 为 DX 的 Wilder 平滑。未满
    2p-1 根 y=None；NaN high/low 经 TR 算术路径传播。
    """
    high = float(bar[0])
    low = float(bar[1])
    close = float(bar[2])
    if state["prev_high"] is None:
        up_move = down_move = 0.0
    else:
        up_move = high - state["prev_high"]
        down_move = state["prev_low"] - low
    if up_move > down_move and up_move > 0.0:
        up = up_move
        down = 0.0
    elif down_move > up_move and down_move > 0.0:
        down = down_move
        up = 0.0
    else:
        up = down = 0.0
    state["prev_high"] = high
    state["prev_low"] = low
    state["count"] += 1
    p = state["period"]
    _, atr_value = atr(state["atr"], (high, low, close))
    if state["pdm"] is None:
        state["pdm_sum"] += up
        state["mdm_sum"] += down
        if state["atr"]["atr"] is None:
            return state, None
        state["pdm"] = state["pdm_sum"] / p
        state["mdm"] = state["mdm_sum"] / p
    else:
        state["pdm"] = (state["pdm"] * (p - 1) + up) / p
        state["mdm"] = (state["mdm"] * (p - 1) + down) / p
    if atr_value <= EPS:
        di_plus = di_minus = 0.0
    else:
        di_plus = 100.0 * state["pdm"] / atr_value
        di_minus = 100.0 * state["mdm"] / atr_value
    denom = di_plus + di_minus
    if denom <= EPS:
        dx = 0.0
    else:
        dx = 100.0 * abs(di_plus - di_minus) / denom
    if state["adx"] is None:
        state["dx_sum"] += dx
        if state["count"] < 2 * p - 1:
            return state, None
        state["adx"] = state["dx_sum"] / p
    else:
        state["adx"] = (state["adx"] * (p - 1) + dx) / p
    return state, state["adx"]


# ── VWAP（双累加器） ─────────────────────────────────────────────────────────


def vwap_init():
    return {"sum_pv": 0.0, "sum_v": 0.0, "count": 0}


def vwap(state, tick, params=None):
    """累计 VWAP：tick = (price, volume)，双累加器 O(1)；累计量为 0 时 y=None。

    累计口径（会话内使用；调用方如需滚动口径须自行重置状态）。
    """
    price = float(tick[0])
    volume = float(tick[1])
    state["sum_pv"] += price * volume
    state["sum_v"] += volume
    state["count"] += 1
    if state["sum_v"] <= 0.0:
        return state, None
    return state, state["sum_pv"] / state["sum_v"]


# ── P² 流式分位数（5 标记点） ────────────────────────────────────────────────


def p2_quantile_init(p):
    q = float(p)
    if not 0.0 < q < 1.0:
        raise ValueError("p2_quantile_init: p 必须在开区间 (0, 1)")
    return {
        "p": q,
        "points": [],
        "markers": [0.0] * 5,
        "counts": [0, 0, 0, 0, 0],
        "count": 0,
    }


def p2_quantile(state, x, params=None):
    """P² 流式分位数（Jain & Chlamtac 1985，5 标记点）。

    前 5 个观测直接维护有序表，y 为当前样本集的线性插值分位；此后按
    标记高度/计数更新，y = markers[2]。期望分位与 family_a.quantile 同
    口径（内标记目标位置 n'_i = 1 + (N-1)*p_i，p_1=p/2、p_2=p、p_3=(1+p)/2）。
    P² 为近似算法，精度随样本数收敛，测试容差宽松（见 tests/test_formulas.py）。
    """
    x = float(x)
    if state["count"] < 5:
        points = state["points"]
        points.append(x)
        points.sort()
        state["count"] += 1
        if state["count"] < 5:
            n = len(points)
            pos = state["p"] * (n - 1)
            low = int(math.floor(pos))
            high = min(low + 1, n - 1)
            frac = pos - low
            return state, points[low] * (1.0 - frac) + points[high] * frac
        # 恰好 5 个观测：标准 P² 初始化（标记=前 5 个有序观测，计数=1..5）
        state["markers"] = list(points)
        state["counts"] = [1, 2, 3, 4, 5]
        state["points"] = []
        return state, state["markers"][2]

    markers = state["markers"]
    counts = state["counts"]
    p = state["p"]
    n = state["count"] + 1  # 含当前观测的样本总数
    # 1) 定位小区间 k，并更新两端极值
    if x < markers[0]:
        markers[0] = x
        k = 0
    elif x >= markers[4]:
        markers[4] = x
        k = 3
    else:
        k = 0
        for j in range(1, 4):
            if x >= markers[j]:
                k = j
            else:
                break
    # 2) 高于 k 的标记计数 +1
    for i in range(k + 1, 5):
        counts[i] += 1
    # 3) 调整内标记 i = 1,2,3（期望位置与 family_a.quantile 同口径，
    #    p_1 = p/2、p_2 = p、p_3 = (1+p)/2；抛物线优先，保序失败回退线性）
    inner_targets = [
        1.0 + (n - 1) * (p / 2.0),
        1.0 + (n - 1) * p,
        1.0 + (n - 1) * ((1.0 + p) / 2.0),
    ]
    for i in range(1, 4):
        d = inner_targets[i - 1] - counts[i]
        if (d >= 1.0 and counts[i + 1] - counts[i] > 1) or (
            d <= -1.0 and counts[i] - counts[i - 1] > 1
        ):
            d = 1.0 if d >= 1.0 else -1.0
            denom = counts[i + 1] - counts[i - 1]
            candidate = markers[i] + (d / denom) * (
                (counts[i] - counts[i - 1] + d)
                * (markers[i + 1] - markers[i])
                / (counts[i + 1] - counts[i])
                + (counts[i + 1] - counts[i] - d)
                * (markers[i] - markers[i - 1])
                / (counts[i] - counts[i - 1])
            )
            if markers[i - 1] < candidate < markers[i + 1]:
                markers[i] = candidate
            else:
                markers[i] = markers[i] + d * (markers[i + int(d)] - markers[i]) / (
                    counts[i + int(d)] - counts[i]
                )
            counts[i] = int(counts[i] + d)
    state["count"] = n
    return state, markers[2]
