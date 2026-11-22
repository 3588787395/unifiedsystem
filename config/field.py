# -*- coding: utf-8 -*-
"""任务 19：场动态数值层（纯表现层）。

翻转目标：F-DYN-04/06/07/08/09/10（设计 L885-891）、V-OP-07（L1010）、
V-DYN-01/02/06/07（L1040/1041/1045/1046）、验收 #8（L1357）。

数据源全部来自 /api/graph 既有字段（stats.hot/stats.last、pool.throughput
admitted/submitted、pool.fill、attention 计数），表现层消费，不改
engine/sdk/formulas，不影响回测确定性（V-NO-17：同一卡片语法，只加
CSS 变量与状态类，禁第二图形语法）。

- 层级惯性 §4.6（L716-721）：建议值 bar 0.35 / factor 0.55 / signal 0.72 /
  order 0.85 / fill 0.92，"外层活跃、内层稳定"。未列出的列按语义就近取值：
  data/clean=0.35（数据接入＝bar 外层）、portfolio=0.72、risk=0.85、
  exec/position=0.92（fill 执行层）、metrics=0.92（监控＝内层）、
  clock=0.95（唯一定时器基础设施，稳定端）。
- 折叠压力 F-DYN-08（L889）/验收 #8：press = pass_weight×(1−通过率) ＋
  capacity_weight×池填充；通过率＝pool.throughput.admitted/submitted
  （真实吞吐涌现，非预设参数；通过率回落自动展开）。
- 参数可调（F-DYN-09）与按策略模式切换（F-DYN-10）都在本文件：改本文件
  即改行为；graph()["field"] 携带 params/mode_params 供 UI 消费。
"""

from __future__ import annotations

# §4.6 惯性建议值的列级落地（外层小→随场漂移快；内层大→稳定）
LAYER_INERTIA = {
    "clock": 0.95,
    "data": 0.35,
    "clean": 0.35,
    "factor": 0.55,
    "signal": 0.72,
    "portfolio": 0.72,
    "risk": 0.85,
    "order": 0.85,
    "exec": 0.92,
    "position": 0.92,
    "metrics": 0.92,
}

# 动态参数全集（backtest 基线；live 模式覆盖其中一部分）
_BASE_PARAMS = {
    "layer_inertia": 0.72,            # 未知列的兜底惯性
    "drift_amp": 6.0,                 # 漂移振幅上限（px，V-OP-07 轻微）
    "drift_period_ms": 4200,          # 基准漂移周期（ms）
    "drift_vertical_ratio": 0.35,     # 垂直分量占比（横向为主的行情感）
    "gravity_gain": 1.0,              # F-DYN-04：引力＝服务数（attentionFrac）增益
    "hot_gain": 0.85,                 # 行情热度在场值中的权重（V-DYN-01）
    "attn_gain": 0.55,                # 注意力在场值中的权重
    "hot_norm": 3.0,                  # 热点分数归一化上限（实测 ~1.4-2.1）
    "halo_gain": 1.0,                 # 光晕强度增益
    "halo_max_alpha": 0.30,           # 光晕最大不透明度（V-DYN-01）
    "gradient_gain": 0.6,             # V-DYN-02：粒子流速随场梯度调制增益
    "outflow_min": 0.35,              # V-DYN-07：最低流出速率比例（通过率→粒子流出减速）
    "collapse_threshold": 0.55,       # F-DYN-08：折叠压力阈值（涌现阈值）
    "collapse_pass_weight": 0.65,     # 通过率负反馈权重
    "collapse_capacity_weight": 0.45, # 池容量负反馈权重
    "fold_transition_ms": 900,        # 折叠/展开过渡时长
}

# 策略模式覆盖（F-DYN-10）：实盘收敛动态幅度（回测探索性视觉 vs 实盘低干扰）
FIELD_MODES = {
    "backtest": {},
    "live": {
        "drift_amp": 3.0,
        "halo_max_alpha": 0.18,
        "gradient_gain": 0.3,
        "drift_period_ms": 5200,
    },
}

ACTIVE_MODE = "backtest"

_KNOWN = set(_BASE_PARAMS)


def field_params(mode: str) -> dict:
    """合并基线与模式覆盖，返回该模式的完整动态参数（含校验）。"""
    if mode not in FIELD_MODES:
        raise KeyError("未知场动态模式: %r（可选 %s）" % (mode, sorted(FIELD_MODES)))
    params = dict(_BASE_PARAMS)
    for key, value in FIELD_MODES[mode].items():
        if key not in _KNOWN:
            raise ValueError("未知动态参数: %r" % key)
        params[key] = value
    for key, value in params.items():
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            raise ValueError("动态参数 %s 必须是数值: %r" % (key, value))
        if value < 0:
            raise ValueError("动态参数 %s 不得为负: %r" % (key, value))
    for key in ("drift_amp", "hot_norm", "drift_period_ms", "fold_transition_ms"):
        if params[key] <= 0:
            raise ValueError("动态参数 %s 必须为正: %r" % (key, params[key]))
    for column, inertia in LAYER_INERTIA.items():
        if not 0.0 <= inertia <= 1.0:
            raise ValueError("层级惯性 %s 必须在 [0,1]: %r" % (column, inertia))
    if not 0.0 <= params["halo_max_alpha"] <= 1.0:
        raise ValueError("halo_max_alpha 必须在 [0,1]")
    return params


def field_view() -> dict:
    """graph()["field"]：场动态配置视图（纯配置，确定性；version 兼容位）。"""
    mode = ACTIVE_MODE
    return {
        "version": 1,
        "mode": mode,
        "modes": sorted(FIELD_MODES),
        "params": field_params(mode),
        "mode_params": {name: field_params(name) for name in FIELD_MODES},
        "layer_inertia": dict(LAYER_INERTIA),
    }
