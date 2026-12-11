# -*- coding: utf-8 -*-
"""performance（绩效指标）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F01-271（净值曲线逐点口径）、R-F01-272（累计收益/净收益口径）、
  R-F04-235（绩效计算引擎锚）、R-F04-239（绩效指标族：曲线/收益/回撤/
  风险指标/换手）、R-F04-251（绩效报告消费者面）、R-F06-175（指标口径
  UI-下游锚：本体为引擎侧业务源，UI 可视化读其产物，§7 声明引擎侧
  功能面）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/273/
  274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、R-F08-044）＋
  R-F04-206/207（F-PERF-1/2 邻锚功能面）。

§1 真实配置：BUSINESS_DSL 节点 metrics.performance（config/business_graph.py
    L1895-1902；无 params 键——工厂默认 initial_equity=1000000.0，
    config/graph.py L2740-2753）经 TYPE_FACTORIES 实例化 PerformanceBody
    （bodies/business.py L9175-9331）。
§2 全系统上下文：full_graph（95 体 BUSINESS_DSL，seed=7，真实 Engine/Bus/
    Trace/StateStore/Clock）40 帧自然流：position.book→position.snapshot
    （9 消费者）→{position.attribution→metrics.update（唯一消费者
    metrics.performance）、metrics.performance 直订 position.snapshot 双
    订阅}→metrics.report（5 消费者：perf.attribution/monitor/health/
    exporter/metrics.report）。
§3 功能面：DSL 实例与 13 键初态装配、40 帧自然流全量第二源镜像（12 点
    曲线、11 报告、双订阅同源去重 2 处、末件悬空 queued）、带日期快照
    DATED 分支槽覆盖（dates/index 不动不去重）、无日期同权益同 ts 去重、
    无 equity 键/非正 equity 跳过、initial_equity 参数变体（500000.0
    基准换轨）、工厂校验（非数值/非正 ConfigError；NaN 通行 E 呈报项）、
    确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（PerformanceBody._run 镜像：
    跳过两条件（无 equity 键 / _round6 后 ≤0）、DATED 槽覆盖（curve[slot]/
    returns[slot]，dates 不动不去重）、UNDATED 去重双条件（|curve[-1]-eq|
    <1e-9 且 |last_ts-ts|<1e-9 → continue 不计更新）、mdd 逐点
    _round(v/peak-1,8) 取 min（peak 每事件重置为 initial 起点）、风险
    指标 family_a 公式内联（sharpe/sortino 总体口径零波动返 0、
    var=-quantile(0.05) 线性插值、cvar=-尾部均值，不足两期收益全 0）、
    turnover 每事件覆盖）独立复算；探针 1/2（task4/b11_probe1.py、
    b11_probe2.py；输出 b11-probe2-out.txt）独立标定双方吻合；
    绝不 import 被测实现求期望。
"""

import math
import re

import pytest

from bodies.business import PerformanceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "metrics.performance"
NODE_TYPE = "performance"

# position.snapshot 共享流全量消费者（探针 2 trace bodies 实测 9 项）
POSITION_SNAPSHOT_CONSUMERS = {
    "portfolio.target_position", "risk.stress_test", "position.margin",
    "position.reconciler", "position.corporate_action",
    "position.multi_account", "risk.drawdown_ctrl", "position.attribution",
    "metrics.performance",
}
# metrics.report 共享流全量消费者（探针 2 trace bodies 实测 5 项，含自订阅）
METRICS_REPORT_CONSUMERS = {
    "perf.attribution", "perf.monitor", "perf.health", "perf.exporter",
    "metrics.report",
}
METRICS_REPORT_CONSUMERS_ORDER = [
    "perf.attribution", "perf.monitor", "perf.health", "perf.exporter",
    "metrics.report",
]

INITIAL_STATE = {
    "equity_curve": [1000000.0],
    "curve_dates": [""],
    "date_index": {},
    "peak": 1000000.0,
    "mdd": 0.0,
    "returns": [0.0],
    "turnover": 0.0,
    "sharpe": 0.0,
    "sortino": 0.0,
    "var_95": 0.0,
    "cvar_95": 0.0,
    "valuation_updates": 0,
    "last_ts": 0.0,
}

# 40 帧自然流输入事件（探针 2 逐位标定，按 (投递帧, seq) 处理序）：
# s1..s7=position.snapshot（f30,31,33,34,36,38,40）；mu1..mu7=metrics.update
# （f31,32,34,35,37,39,40末件queued）；mu5/mu6 与前件同权益同 ts → 去重。
_NATURAL_EVENTS = [
    {"ts": 26.39999999999999, "payload": {"equity": 999999.681827, "turnover": 1060.575544, "date": ""}},  # s1 f30
    {"ts": 29.99999999999999, "payload": {"equity": 999286.815239, "turnover": 1060.575544, "date": ""}},  # s2 f31
    {"ts": 26.39999999999999, "payload": {"equity": 999999.681827, "turnover": 1060.575544, "date": ""}},  # mu1 f31（批内 snapshot 先投递）
    {"ts": 29.99999999999999, "payload": {"equity": 999286.815239, "turnover": 1060.575544, "date": ""}},  # mu2 f32
    {"ts": 32.39999999999999, "payload": {"equity": 1000177.932639, "turnover": 1060.575544, "date": ""}},  # s3 f33
    {"ts": 33.599999999999994, "payload": {"equity": 999686.188011, "turnover": 1060.575544, "date": ""}},  # s4 f34
    {"ts": 32.39999999999999, "payload": {"equity": 1000177.932639, "turnover": 1060.575544, "date": ""}},  # mu3 f34
    {"ts": 33.599999999999994, "payload": {"equity": 999686.188011, "turnover": 1060.575544, "date": ""}},  # mu4 f35
    {"ts": 36.0, "payload": {"equity": 999491.512887, "turnover": 1060.575544, "date": ""}},  # s5 f36
    {"ts": 36.0, "payload": {"equity": 999491.512887, "turnover": 1060.575544, "date": ""}},  # mu5 f37 → 去重
    {"ts": 38.400000000000006, "payload": {"equity": 999944.897103, "turnover": 1060.575544, "date": ""}},  # s6 f38
    {"ts": 38.400000000000006, "payload": {"equity": 999944.897103, "turnover": 1060.575544, "date": ""}},  # mu6 f39 → 去重
    {"ts": 40.80000000000001, "payload": {"equity": 999863.037759, "turnover": 1060.575544, "date": ""}},  # s7 f40
]

# 12 点净值曲线（探针 1/2 逐位一致；首点为 initial_equity）
_NATURAL_CURVE = [
    1000000.0, 999999.681827, 999286.815239, 999999.681827,
    999286.815239, 1000177.932639, 999686.188011, 1000177.932639,
    999686.188011, 999491.512887, 999944.897103, 999863.037759,
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _stream_decl(name):
    for item in BUSINESS_DSL["streams"]:
        if item.get("name") == name:
            return item
    raise AssertionError("DSL 缺少流声明: %s" % name)


def _r(value, digits=6):
    return round(float(value), int(digits))


# ---- family_a 公式内联镜像（formulas/family_a.py L116-127/424-445/479-496）----

def _mirror_sharpe(values):
    """总体口径夏普：mean/std；零波动（≤EPS=1e-12）返 0（L424-433）。"""
    data = [float(v) for v in values]
    m = sum(data) / len(data)
    s = math.sqrt(sum((item - m) ** 2 for item in data) / len(data))
    if s <= 1e-12:
        return 0.0
    return m / s


def _mirror_sortino(values):
    """索提诺：mean/下行波动；无下行返 0（L436-445）。"""
    data = [float(v) for v in values]
    m = sum(data) / len(data)
    downside = math.sqrt(sum(min(item, 0.0) ** 2 for item in data) / len(data))
    if downside <= 1e-12:
        return 0.0
    return m / downside


def _mirror_var(values):
    """历史 VaR：-quantile(0.05)，quantile 线性插值（L116-127/479-484）。"""
    data = sorted(float(v) for v in values)
    pos = min(max(0.05, 0.0), 1.0) * (len(data) - 1)
    low = int(math.floor(pos))
    high = min(low + 1, len(data) - 1)
    frac = pos - low
    return -(data[low] * (1.0 - frac) + data[high] * frac)


def _mirror_cvar(values):
    """历史 CVaR：尾部（r <= -VaR）均值的负值；空尾返 VaR（L487-496）。"""
    var_value = _mirror_var(values)
    tail = [item for item in values if item <= -var_value]
    if not tail:
        return var_value
    return -sum(tail) / len(tail)


def _mirror_risk(curve):
    """净值曲线 → (sharpe, sortino, var_95, cvar_95)（L9212-9231 镜像）。"""
    data = [float(v) for v in curve]
    period = [
        data[index] / data[index - 1] - 1.0
        for index in range(1, len(data))
        if data[index - 1] > 0.0
    ]
    if len(period) < 2:
        return 0.0, 0.0, 0.0, 0.0
    return (
        _r(_mirror_sharpe(period)),
        _r(_mirror_sortino(period)),
        _r(_mirror_var(period)),
        _r(_mirror_cvar(period)),
    )


def _mirror_performance(initial_equity, events):
    """第二源：逐位镜像 PerformanceBody._run（bodies/business.py L9233-9313）。

    events: [{"ts": float, "payload": {...} }]（投递序）。返回 (state, reports)。
    """
    initial = float(initial_equity)
    state = {
        "equity_curve": [initial],
        "curve_dates": [""],
        "date_index": {},
        "peak": initial,
        "mdd": 0.0,
        "returns": [0.0],
        "turnover": 0.0,
        "sharpe": 0.0,
        "sortino": 0.0,
        "var_95": 0.0,
        "cvar_95": 0.0,
        "valuation_updates": 0,
        "last_ts": 0.0,
    }
    curve = state["equity_curve"]
    dates = state["curve_dates"]
    index = state["date_index"]
    returns = state["returns"]
    reports = []
    for event in events:
        payload = event["payload"]
        if "equity" not in payload:
            continue
        equity = _r(payload.get("equity", 0.0))
        if equity <= 0.0:
            continue
        date = str(payload.get("date") or "")
        if date:
            slot = index.get(date)
            if slot is None:
                slot = len(curve)
                index[date] = slot
                curve.append(equity)
                dates.append(date)
                returns.append(_r(equity / initial - 1.0, 8))
            else:
                curve[slot] = equity
                returns[slot] = _r(equity / initial - 1.0, 8)
        else:
            ts = float(event["ts"])
            if (
                curve
                and abs(curve[-1] - equity) < 1e-9
                and abs(float(state["last_ts"]) - ts) < 1e-9
            ):
                continue
            curve.append(equity)
            dates.append("")
            returns.append(_r(equity / initial - 1.0, 8))
            state["last_ts"] = ts
        peak = initial
        mdd = 0.0
        for value in curve:
            peak = max(peak, float(value))
            mdd = min(mdd, _r(float(value) / peak - 1.0, 8) if peak > 0.0 else 0.0)
        sharpe, sortino, var_95, cvar_95 = _mirror_risk(curve)
        state["peak"] = peak
        state["mdd"] = _r(mdd, 8)
        state["sharpe"] = sharpe
        state["sortino"] = sortino
        state["var_95"] = var_95
        state["cvar_95"] = cvar_95
        state["turnover"] = _r(payload.get("turnover", state["turnover"]))
        state["valuation_updates"] += 1
        reports.append({
            "equity": equity,
            "net_return": _r(equity / initial - 1.0, 8),
            "max_drawdown": mdd,
            "sharpe": sharpe,
            "sortino": sortino,
            "var_95": var_95,
            "cvar_95": cvar_95,
            "turnover": state["turnover"],
            "points": len(curve),
        })
    return state, reports


def _snap(equity, date="", turnover=50.0):
    """position.snapshot 自然形状（探针 2 实测 6 键镜像）。"""
    return {
        "cash": 900000.0,
        "positions": {},
        "equity": equity,
        "realized": 0.0,
        "turnover": turnover,
        "date": date,
    }


def test_dsl_instance_and_wiring(full_graph):
    """【performance｜用例｜合｜R-F04-235】DSL 实例、初态与装配。"""
    node = _node()
    assert node == {
        "id": "metrics.performance",
        "type": NODE_TYPE,
        "label": "绩效指标",
        "role": "operator",
        "subscribe": ["metrics.update", "position.snapshot"],
        "produce": ["metrics.report"],
    }
    assert "params" not in node  # 工厂默认 initial_equity=1000000.0

    body = full_graph.body(BODY_ID)
    assert isinstance(body, PerformanceBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.update", "position.snapshot"]
    assert body.produce == ["metrics.report"]
    assert body.initial_equity == 1000000.0
    assert body.state == dict(INITIAL_STATE)

    # 装配：metrics.update 唯一消费者；position.snapshot 9 消费者共享；
    # metrics.report 5 消费者（含 metrics.report 自订阅）
    assert full_graph.engine.subscription_table["metrics.update"] == [BODY_ID]
    assert set(full_graph.engine.subscription_table["position.snapshot"]) == (
        POSITION_SNAPSHOT_CONSUMERS
    )
    assert set(full_graph.engine.subscription_table["metrics.report"]) == (
        METRICS_REPORT_CONSUMERS
    )
    assert _stream_decl("metrics.report") == {
        "name": "metrics.report",
        "schema": ["metrics.report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("metrics.update") == {
        "name": "metrics.update",
        "schema": ["metrics.update"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert _stream_decl("position.snapshot") == {
        "name": "position.snapshot",
        "schema": ["position.snapshot"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }


def test_natural_flow_40_frames_second_source(full_graph):
    """【performance｜用例｜合｜R-F01-271/272＋R-F04-239/251＋R-F06-175】
    40 帧自然流全量第二源：12 点曲线、11 报告、双订阅同源去重 2 处、
    末件悬空 queued；探针独立标定交叉验证。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    mirror_state, mirror_reports = _mirror_performance(1000000.0, _NATURAL_EVENTS)
    assert body.state == mirror_state

    # 探针 1/2 独立标定锚点（task4/b11-probe2-out.txt L128-129）
    assert body.state["equity_curve"] == _NATURAL_CURVE
    assert body.state["valuation_updates"] == 11  # 13 事件 - 2 去重
    assert body.state["mdd"] == -0.00071318
    assert body.state["peak"] == 1000177.932639
    assert body.state["sharpe"] == -0.022479
    assert body.state["sortino"] == -0.032832
    assert body.state["var_95"] == 0.000713
    assert body.state["cvar_95"] == 0.000713
    assert body.state["turnover"] == 1060.575544
    assert body.state["last_ts"] == 40.80000000000001

    reports = full_graph.payloads("metrics.report")
    assert reports == mirror_reports
    assert len(reports) == 11
    # 首件（探针 L45 逐位）：1 期收益 → 风险指标全 0
    assert reports[0] == {
        "equity": 999999.681827,
        "net_return": -3.2e-07,
        "max_drawdown": -3.2e-07,
        "sharpe": 0.0,
        "sortino": 0.0,
        "var_95": 0.0,
        "cvar_95": 0.0,
        "turnover": 1060.575544,
        "points": 2,
    }
    # 末件（探针 L55 逐位）：12 点满曲线
    assert reports[-1] == {
        "equity": 999863.037759,
        "net_return": -0.00013696,
        "max_drawdown": -0.00071318,
        "sharpe": -0.022479,
        "sortino": -0.032832,
        "var_95": 0.000713,
        "cvar_95": 0.000713,
        "turnover": 1060.575544,
        "points": 12,
    }
    # stats() 全量第二源（探针 L128 逐位；net_return 二次 _round6）
    assert body.stats() == {
        "points": 12,
        "equity": 999863.037759,
        "net_return": -0.000137,
        "max_drawdown": -0.00071318,
        "sharpe": -0.022479,
        "sortino": -0.032832,
        "var_95": 0.000713,
        "cvar_95": 0.000713,
        "turnover": 1060.575544,
        "valuation_updates": 11,
        "equity_curve": _NATURAL_CURVE,
        "equity_dates": [""] * 12,
    }

    # trace：11 件（10 processed 5 消费者批 + 1 queued 悬空末件）
    records = full_graph.trace_events("metrics.report")
    assert len(records) == 11
    processed = [r for r in records if r["status"] == "processed"]
    assert len(processed) == 10
    assert all(r["bodies"] == METRICS_REPORT_CONSUMERS_ORDER for r in processed)
    assert records[-1]["status"] == "queued"  # R11 f40 产出未及投递
    assert records[-1]["bodies"] == []
    assert full_graph.pushed("metrics.report") == 11


def test_dated_snapshot_overwrites_slot(full_graph):
    """【performance｜用例｜合｜R-F04-239】DATED 分支（L9247-9259）：带日期
    快照同日槽覆盖（curve[slot]/returns[slot]，dates/index 不动不去重）；
    批内 position.snapshot 先于 metrics.update 投递（注册序）。自然流无
    日期（探针缺口），注入带 date 的快照走日期分支。"""
    full_graph.run(8)
    # s_a：日期 D1，权益 1100000（f9 直收 + attribution 派生 mu_a 下帧）
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", _snap(1100000.0, date="2026-01-05"),
                      ts=9.6)
    full_graph.run(1)  # f9：s_a → DATED 追加槽 1，R1
    # s_b：同日期 D1，权益 1050000（f10 批内 snapshot 先于 mu_a）
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", _snap(1050000.0, date="2026-01-05"),
                      ts=10.8)
    full_graph.run(1)  # f10：s_b → 覆盖槽 1 为 1050000（R2）；mu_a → 覆盖回 1100000（R3）
    full_graph.run(1)  # f11：mu_b → 覆盖槽 1 为 1050000（R4）

    body = full_graph.body(BODY_ID)
    events = [
        {"ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"ts": 10.8, "payload": {"equity": 1050000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"ts": 10.8, "payload": {"equity": 1050000.0, "turnover": 50.0, "date": "2026-01-05"}},
    ]
    mirror_state, mirror_reports = _mirror_performance(1000000.0, events)
    assert body.state == mirror_state
    reports = full_graph.payloads("metrics.report")
    assert reports == mirror_reports
    # 同日覆盖不增点：4 次更新恒 2 点；dates/index 稳定；last_ts 不被日期分支触碰
    assert body.state["equity_curve"] == [1000000.0, 1050000.0]
    assert body.state["curve_dates"] == ["", "2026-01-05"]
    assert body.state["date_index"] == {"2026-01-05": 1}
    assert body.state["returns"] == [0.0, 0.05]
    assert body.state["valuation_updates"] == 4
    assert body.state["last_ts"] == 0.0
    assert [r["points"] for r in reports] == [2, 2, 2, 2]
    assert full_graph.pushed("metrics.report") == 4


def test_undated_dedupe_same_equity_same_ts(full_graph):
    """【performance｜用例｜合｜R-F04-251】UNDATED 去重契约（L9261-9272）：
    |curve[-1]-equity|<1e-9 且 |last_ts-ts|<1e-9 → continue（双订阅同帧
    残余只记一次）；同权益异 ts 破坏去重 → 追加点。"""
    full_graph.run(8)
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", _snap(1100000.0), ts=9.6)
    full_graph.run(1)  # f9：s_a → 追加点 2（last_ts=9.6），R1
    full_graph.run(1)  # f10：mu_a（attribution 派生，同权益同 ts 9.6）→ 去重
    body = full_graph.body(BODY_ID)
    assert body.state["equity_curve"] == [1000000.0, 1100000.0]
    assert body.state["valuation_updates"] == 1
    assert body.state["last_ts"] == 9.6
    assert len(full_graph.payloads("metrics.report")) == 1

    # 同权益、不同 ts → 追加点 3（ts 条件破坏去重）
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", _snap(1100000.0), ts=10.8)
    full_graph.run(1)  # f11：s_b → 追加点 3（last_ts=10.8），R2
    full_graph.run(1)  # f12：mu_b（同权益同 ts 10.8）→ 去重
    body = full_graph.body(BODY_ID)
    events = [
        {"ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"ts": 10.8, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"ts": 10.8, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
    ]
    mirror_state, mirror_reports = _mirror_performance(1000000.0, events)
    assert body.state == mirror_state
    assert full_graph.payloads("metrics.report") == mirror_reports
    assert body.state["equity_curve"] == [1000000.0, 1100000.0, 1100000.0]
    assert body.state["valuation_updates"] == 2
    assert body.state["last_ts"] == 10.8
    assert body.state["curve_dates"] == ["", "", ""]
    assert [r["points"] for r in mirror_reports] == [2, 3]
    assert full_graph.pushed("metrics.report") == 2


def test_skips_events_without_equity_or_nonpositive(full_graph):
    """【performance｜用例｜反｜R-F04-235】跳过契约（L9242-9246）：载荷无
    equity 键 → continue；equity _round6 后 ≤0 → continue。四类反例均
    不加点、不产报告、不计 valuation_updates（attribution 派生的
    equity=0 更新同样跳过）。"""
    full_graph.run(8)
    full_graph.submit("metrics.update", "Evt", "metrics.update",
                      "position.attribution", {"cash": 900000.0}, ts=9.6)
    full_graph.submit("metrics.update", "Evt", "metrics.update",
                      "position.attribution", {"equity": 0, "cash": 0.0}, ts=9.6)
    full_graph.submit("metrics.update", "Evt", "metrics.update",
                      "position.attribution", {"equity": -5.0, "cash": 0.0}, ts=9.6)
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", {"cash": 1.0}, ts=9.6)
    full_graph.run(2)  # f9 处理 4 件；f10 处理 attribution 派生 equity=0 更新
    body = full_graph.body(BODY_ID)
    assert body.state == dict(INITIAL_STATE)
    assert full_graph.payloads("metrics.report") == []
    assert full_graph.pushed("metrics.report") == 0
    assert full_graph.trace_events("metrics.report") == []


def test_initial_equity_variant_rebased_returns(full_graph, make_graph):
    """【performance｜用例｜合｜R-F04-239】initial_equity=500000.0 参数变体：
    净收益/回报序列换轨（/500000 基准）：曲线首点为 initial、追加点不变；
    首期收益含重基跳变（999999.681827/500000-1≈1.0）→ 风险指标随首期
    跳变重算；回撤口径亦变——initial 低于首值时滚动峰值先行抬升，
    最深回撤对 999999.681827（-0.00071287），而默认基准对 initial=1e6
    （-0.00071318）。全部由镜像独立复算。"""
    dsl = dsl_variant(BODY_ID, params={"initial_equity": 500000.0})
    graph = make_graph(dsl=dsl)
    graph.run(40)
    body = graph.body(BODY_ID)
    assert body.initial_equity == 500000.0
    mirror_state, mirror_reports = _mirror_performance(500000.0, _NATURAL_EVENTS)
    assert body.state == mirror_state
    assert graph.payloads("metrics.report") == mirror_reports
    # 曲线首点为 initial，其余 11 个追加点与默认基准一致（探针锚点）
    assert body.state["equity_curve"] == [500000.0] + _NATURAL_CURVE[1:]
    # 峰值先于最深谷抬升：最深回撤对 999999.681827（非 initial）
    assert body.state["mdd"] == -0.00071287
    assert body.state["mdd"] == mirror_state["mdd"]
    assert body.state["peak"] == 1000177.932639
    assert body.state["valuation_updates"] == 11
    # 净收益换轨：999863.037759/500000-1 → 0.99972608
    assert body.state["returns"][-1] == 0.99972608
    assert mirror_reports[-1]["net_return"] == 0.99972608
    assert mirror_reports[-1]["points"] == 12
    # 首期重基跳变入风险窗口：夏普为正（镜像独立复算）
    assert body.state["sharpe"] == mirror_state["sharpe"]
    assert body.state["sharpe"] > 0.0


def test_initial_equity_factory_rejections(make_graph):
    """【performance｜用例｜反｜R-F04-239】工厂校验（config/graph.py
    L2740-2753）：initial_equity 非数值/非正 → ConfigError。"""
    with pytest.raises(ConfigError, match=re.escape(
            "统一体 metrics.performance 的 initial_equity 必须是数值: 'abc'")):
        make_graph(dsl=dsl_variant(BODY_ID, params={"initial_equity": "abc"}))
    with pytest.raises(ConfigError, match=re.escape(
            "绩效指标初始净值必须为正: metrics.performance")):
        make_graph(dsl=dsl_variant(BODY_ID, params={"initial_equity": 0}))
    with pytest.raises(ConfigError, match=re.escape(
            "绩效指标初始净值必须为正: metrics.performance")):
        make_graph(dsl=dsl_variant(BODY_ID, params={"initial_equity": -100.0}))


def test_initial_equity_nan_passes_factory(make_graph):
    """【performance｜用例｜反｜R-F04-239】NaN 通行呈报项：_require_float
    （config/graph.py L926-932）float("nan") 不抛、nan<=0.0 比较为 False
    → 工厂放行；体实例化 initial_equity=nan（无守卫 float，E 观察
    见 task4/b11-verdicts.md）。"""
    dsl = dsl_variant(BODY_ID, params={"initial_equity": float("nan")})
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert math.isnan(body.initial_equity)
    assert math.isnan(body.state["equity_curve"][0])
    assert math.isnan(body.state["peak"])


def test_determinism_replay(full_graph, make_graph):
    """【performance｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑全状态
    sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
