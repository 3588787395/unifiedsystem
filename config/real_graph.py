"""真实行情回测图：通达信本地日线 + 双均线策略。

在业务图基础上替换两处配置（不修改引擎、不新增节点类型语义）：
1. 行情源 data.market_source → 通达信本地日线（真实标的、真实区间，不循环）；
2. 信号 signal.threshold → 双均线策略算子（fast/slow 可配置）。
其余链路（清洗/因子/池/组合/风控/订单/撮合/持仓/绩效）保持不变。
"""

from __future__ import annotations

import copy
import os

from config.business_graph import build_business_dsl

TDX_DIR = r"H:\GTJA\RichEZ\newVer\vipdoc"
DEFAULT_SYMBOLS = [
    "600000.SH",
    "600036.SH",
    "601318.SH",
    "600519.SH",
    "000001.SZ",
    "000858.SZ",
]
DEFAULT_START = "2026-01-01"
DEFAULT_END = "2026-10-31"


def _find(body_list, body_id):
    for node in body_list:
        if node.get("id") == body_id:
            return node
    raise KeyError("业务图缺少统一体: %s" % body_id)


def default_tdx_dir() -> str:
    """优先使用本机通达信日线目录；可用环境变量 TDX_VIPDOC 覆盖。"""
    return os.environ.get("TDX_VIPDOC") or TDX_DIR


def build_real_dsl(tdx_dir=None, symbols=None, start=None, end=None, fast=5, slow=20,
                   min_spread=0.0, notional=1000000.0, cash=1000000.0,
                   loop_groups=False, csv_path=None, day_interval=24.0) -> dict:
    dsl = copy.deepcopy(build_business_dsl())
    dsl["version"] = "real-tdx-1"
    bodies = dsl["bodies"]

    # 一个交易日 = day_interval 个引擎帧，保证 行情→…→成交 的十余跳流水线
    # 在下一个交易日之前全部结算（否则成交会滞后信号十几天）
    _find(bodies, "clock.calendar")["params"] = {"interval": float(day_interval)}
    _find(bodies, "data.market_source")["params"] = {
        "tdx_dir": str(tdx_dir or default_tdx_dir()),
        "symbols": list(symbols or DEFAULT_SYMBOLS),
        "start": str(start or DEFAULT_START),
        "end": str(end or DEFAULT_END),
        "loop_groups": bool(loop_groups),
    }
    if csv_path:
        _find(bodies, "data.market_source")["params"] = {
            "csv_path": str(csv_path),
            "start": str(start or ""),
            "end": str(end or ""),
            "loop_groups": bool(loop_groups),
        }

    signal = _find(bodies, "signal.threshold")
    signal["type"] = "dual_ma"
    signal["label"] = "双均线信号"
    signal["subscribe"] = ["market.bar.clean", "factor.value"]
    signal["produce"] = ["pool.command"]
    signal["params"] = {
        "fast": int(fast),
        "slow": int(slow),
        "min_spread": float(min_spread),
        "extra_streams": ["factor.value"],
    }

    candidate = _find(bodies, "pool.candidate")
    candidate["params"].update({
        "capacity": 6,
        "expire_seconds": 100000.0,
        "admit_grace": 1.2,
        "reside_grace": 1.2,
        "expire_interval": 1.2,
        # 策略真实回测允许同一标的在终止后重新入池（新一轮信号）
        "allow_reenter": True,
    })
    resident = _find(bodies, "pool.resident")
    resident["params"].update({
        "capacity": 3,
        "expire_seconds": 100000.0,
        "leave_grace": 1.2,
        "admit_grace": 1.2,
        "reside_grace": 1.2,
        "expire_interval": 1.2,
        "allow_reenter": True,
    })

    _find(bodies, "order.intent_gen")["params"] = {"notional": float(notional)}
    _find(bodies, "position.book")["params"] = {"cash": float(cash)}
    _find(bodies, "metrics.performance")["params"] = {"initial_equity": float(cash)}
    _find(bodies, "risk.gate")["params"] = {"max_weight": 0.3}
    return dsl
