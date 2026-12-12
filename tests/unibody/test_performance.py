# -*- coding: utf-8 -*-
"""performance（绩效指标）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F01-271（净值曲线逐点口径）、R-F01-272（累计收益/净收益口径）、
  R-F04-235（绩效计算引擎锚）、R-F04-239（绩效指标族：曲线/收益/回撤/
  风险指标/换手）、R-F04-251（绩效报告消费者面）、R-F06-175（指标口径
  UI-下游锚：本体为引擎侧业务源，UI 可视化读其产物，§7 声明引擎侧
  功能面）、R-F04-210/211（F-PERF-5/6：旁路告警徽章与健康度随卡记录
  ——监控/健康双环经帧延迟体破环回流，任务 10 G5/G6 落地）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/273/
  274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、R-F08-044）＋
  R-F04-206/207（F-PERF-1/2 邻锚功能面）。

§1 真实配置：BUSINESS_DSL 节点 metrics.performance（config/business_graph.py
    L1956-1965；无 params 键——工厂默认 initial_equity=1000000.0，
    config/graph.py L2740-2753）经 TYPE_FACTORIES 实例化 PerformanceBody
    （bodies/business.py L9311-9504；类默认 subscribe 4 流）。G5/G6
    双环破环接线：延迟体节点 perf.monitor.delay1/perf.health.delay1
    （L2037-2043/L2047-2053，type delay、frames 1，bodies/delay.py
    DelayBody——事件驱动，后批到达释放前批）＋延迟流
    perf.alert.delay/perf.health_report.delay（流声明 L662-679）。
§2 全系统上下文：full_graph（98 体 BUSINESS_DSL，seed=7，真实 Engine/Bus/
    Trace/StateStore/Clock）40 帧自然流：position.book→position.snapshot
    （9 消费者）→{position.attribution→metrics.update（唯一消费者
    metrics.performance）、metrics.performance 直订 position.snapshot 双
    订阅}→metrics.report（5 消费者：perf.attribution/monitor/health/
    exporter/metrics.report）→G5/G6 闭环：perf.monitor→perf.alert→
    perf.monitor.delay1→perf.alert.delay→performance（告警徽章
    alert_badge/last_alert）；perf.health→perf.health_report→
    perf.health.delay1→perf.health_report.delay→performance（健康度
    health_score/health_level/health_history 随卡记录）。
§3 功能面：DSL 实例与 18 键初态装配、40 帧自然流全量第二源镜像（12 点
    曲线、11 报告、双订阅同源去重 2 处、末件悬空 queued、G6 链 trace
    19 条、健康度落地 8 条 99.68/healthy）、带日期快照 DATED 分支槽覆盖
    （dates/index 不动不去重）、无日期同权益同 ts 去重、无 equity 键/
    非正 equity 跳过、E-1 连带修复回归（equity 非数值 "x" 防护跳过：
    引擎调用形态 body.fn 直调，见 test_nonnumeric_equity_skipped）、
    initial_equity 参数变体（500000.0 基准换轨）、
    G5 越限告警链（mdd≤-0.05 临界告警逐级落地 badge 0→0→1→2＋last_alert
    逐级覆盖、var_95≤-0.03 var_breach 强升曲线双期分位两次告警、浅回撤
    反例零告警、延迟流直注徽章分支）、G6 健康度直注落地（score/level
    记录、history 逐条精确、51 件封顶 50）、工厂校验（非数值/非正
    ConfigError；NaN 通行 E 呈报项）、确定性复跑等价。

第二源纪律：期望值由本文件内联重实现（PerformanceBody._run 镜像：
    跳过两条件（无 equity 键 / _round6 后 ≤0）、DATED 槽覆盖（curve[slot]/
    returns[slot]，dates 不动不去重）、UNDATED 去重双条件（|curve[-1]-eq|
    <1e-9 且 |last_ts-ts|<1e-9 → continue 不计更新）、mdd 逐点
    _round(v/peak-1,8) 取 min（peak 每事件重置为 initial 起点）、风险
    指标 family_a 公式内联（sharpe/sortino 总体口径零波动返 0、
    var=-quantile(0.05) 线性插值、cvar=-尾部均值，不足两期收益全 0）、
    turnover 每事件覆盖；G5/G6 链镜像（报告 f_e+1 投递监控/健康体、
    监控 mdd≤-0.05/var_95≤-0.03 双规则内联、健康评分=clamp(100-罚分+
    加分) 公式内联、延迟体后批到达释放前批、释放件下一帧落地≤horizon）
    独立复算；探针 1/2（task4/b11_probe1.py、b11_probe2.py；输出
    b11-probe2-out.txt）＋任务 10 探针（g5g6_probe.py；输出
    g5g6-probe-out.json natural40/s1/s2/s5/s6 逐位）独立标定双方吻合；
    绝不 import 被测实现求期望。
"""

import math
import re

import pytest

from bodies.business import PerformanceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest
from engine.envelope import new_event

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
    # G5/G6 旁路徽章与健康度（任务 10；经延迟流回流）
    "alert_badge": 0,
    "last_alert": {},
    "health_score": 100.0,
    "health_level": "healthy",
    "health_history": [],
}

# 40 帧自然流输入事件（探针 2 逐位标定，按 (投递帧, seq) 处理序；
# frame=事件被 performance 处理的帧，任务 10 探针 perf_events 逐位）：
# s1..s7=position.snapshot（f30,31,33,34,36,38,40）；mu1..mu7=metrics.update
# （f31,32,34,35,37,39,40末件queued）；mu5/mu6 与前件同权益同 ts → 去重。
_NATURAL_EVENTS = [
    {"frame": 30, "ts": 26.39999999999999, "payload": {"equity": 999999.681827, "turnover": 1060.575544, "date": ""}},  # s1
    {"frame": 31, "ts": 29.99999999999999, "payload": {"equity": 999286.815239, "turnover": 1060.575544, "date": ""}},  # s2
    {"frame": 31, "ts": 26.39999999999999, "payload": {"equity": 999999.681827, "turnover": 1060.575544, "date": ""}},  # mu1（批内 snapshot 先投递）
    {"frame": 32, "ts": 29.99999999999999, "payload": {"equity": 999286.815239, "turnover": 1060.575544, "date": ""}},  # mu2
    {"frame": 33, "ts": 32.39999999999999, "payload": {"equity": 1000177.932639, "turnover": 1060.575544, "date": ""}},  # s3
    {"frame": 34, "ts": 33.599999999999994, "payload": {"equity": 999686.188011, "turnover": 1060.575544, "date": ""}},  # s4
    {"frame": 34, "ts": 32.39999999999999, "payload": {"equity": 1000177.932639, "turnover": 1060.575544, "date": ""}},  # mu3
    {"frame": 35, "ts": 33.599999999999994, "payload": {"equity": 999686.188011, "turnover": 1060.575544, "date": ""}},  # mu4
    {"frame": 36, "ts": 36.0, "payload": {"equity": 999491.512887, "turnover": 1060.575544, "date": ""}},  # s5
    {"frame": 37, "ts": 36.0, "payload": {"equity": 999491.512887, "turnover": 1060.575544, "date": ""}},  # mu5 → 去重
    {"frame": 38, "ts": 38.400000000000006, "payload": {"equity": 999944.897103, "turnover": 1060.575544, "date": ""}},  # s6
    {"frame": 39, "ts": 38.400000000000006, "payload": {"equity": 999944.897103, "turnover": 1060.575544, "date": ""}},  # mu6 → 去重
    {"frame": 40, "ts": 40.80000000000001, "payload": {"equity": 999863.037759, "turnover": 1060.575544, "date": ""}},  # s7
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


def _body_node(node_id):
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == node_id:
            return node
    raise AssertionError("DSL 缺少节点: %s" % node_id)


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
    """净值曲线 → (sharpe, sortino, var_95, cvar_95)（L9361-9380 镜像）。"""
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


def _mirror_monitor_mdd(mdd):
    """G5 监控回撤告警内联（RealtimeMonitorBody._run L7566-7616 镜像）。"""
    return {
        "rule": "max_drawdown",
        "value": _r(mdd, 8),
        "threshold": -0.05,
        "level": "critical",
    }


def _mirror_monitor_var(var_95):
    """G5 监控 VaR 告警内联（同上；var_breach=warning）。"""
    return {
        "rule": "var_breach",
        "value": _r(var_95, 6),
        "threshold": -0.03,
        "level": "warning",
    }


def _mirror_health_score(mdd, net_return):
    """G6 健康评分内联（StrategyHealthMonitorBody._run L7657-7703 镜像）：
    罚分=min(60,|mdd|*400)、加分=clamp(nr*100,-20,+20)、
    评分=clamp(100-罚分+加分,0,100) _round2；70/40 分界
    healthy/warning/critical。返回 (score, level)。"""
    penalty = min(60.0, abs(float(mdd)) * 400.0)
    bonus = max(-20.0, min(20.0, float(net_return) * 100.0))
    score = _r(max(0.0, min(100.0, 100.0 - penalty + bonus)), 2)
    if score >= 70.0:
        level = "healthy"
    elif score >= 40.0:
        level = "warning"
    else:
        level = "critical"
    return score, level


def _land_released(arrivals, horizon):
    """G5/G6 延迟体落地镜像（bodies/delay.py DelayBody，事件驱动）：
    到达帧批按帧聚合；后批到达帧释放前批，释放件下一帧落回
    performance（≤horizon 才落地；末批无后批滞留缓冲）。"""
    frames = sorted(arrivals)
    landed = []
    for i in range(1, len(frames)):
        if frames[i] + 1 > horizon:
            break
        landed.extend(arrivals[frames[i - 1]])
    return landed


def _mirror_performance(initial_equity, events, horizon=40):
    """第二源：逐位镜像 PerformanceBody._run（bodies/business.py
    L9382-9483）＋G5/G6 链（任务 10；监控/健康体镜像见上）。

    events: [{"ts": float, "frame": int, "payload": {...} }]（投递序；
    frame=事件被 performance 处理的帧）。返回 (state, reports)。
    链时序（探针 g5g6-probe-out.json 标定）：报告 f_e 产出 → f_e+1
    投递监控/健康体（>horizon 不进链）→ 告警/评分同帧产出 → f_e+2
    到达延迟体（同帧到达并批）→ 后批到达帧释放前批 → 释放件下一帧
    落回 performance（>horizon 不落地）：告警 badge 递增/last_alert
    浅拷贝覆盖，健康度 score/level 记录、history 逐条留痕封顶 50。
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
        "alert_badge": 0,
        "last_alert": {},
        "health_score": 100.0,
        "health_level": "healthy",
        "health_history": [],
    }
    curve = state["equity_curve"]
    dates = state["curve_dates"]
    index = state["date_index"]
    returns = state["returns"]
    alert_arrivals = {}   # 延迟体到达帧 -> [perf.alert 载荷, ...]
    health_arrivals = {}  # 延迟体到达帧 -> [{score, level, as_of}, ...]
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
        net_return = _r(equity / initial - 1.0, 8)
        reports.append({
            "equity": equity,
            "net_return": net_return,
            "max_drawdown": mdd,
            "sharpe": sharpe,
            "sortino": sortino,
            "var_95": var_95,
            "cvar_95": cvar_95,
            "turnover": state["turnover"],
            "points": len(curve),
        })
        # G5/G6 链：报告 f_e 产出 → f_e+1 投递监控/健康体（>horizon 不进链）
        report_frame = int(event.get("frame", 0)) + 1
        if report_frame > horizon:
            continue
        as_of = _r(event["ts"])
        alert_batch = []
        if mdd <= -0.05:
            alert_batch.append(dict(_mirror_monitor_mdd(mdd), as_of=as_of))
        if var_95 <= -0.03:
            alert_batch.append(dict(_mirror_monitor_var(var_95), as_of=as_of))
        if alert_batch and report_frame + 1 <= horizon:
            alert_arrivals.setdefault(report_frame + 1, []).extend(alert_batch)
        score, level = _mirror_health_score(mdd, net_return)
        if report_frame + 1 <= horizon:
            health_arrivals.setdefault(report_frame + 1, []).append(
                {"score": score, "level": level, "as_of": as_of}
            )
    # G5/G6 链落地：延迟体后批到达释放前批，释放件下一帧落回（≤horizon）
    for alert in _land_released(alert_arrivals, horizon):
        state["alert_badge"] += 1
        state["last_alert"] = dict(alert)
    for entry in _land_released(health_arrivals, horizon):
        state["health_history"].append(dict(entry))
        state["health_score"] = entry["score"]
        state["health_level"] = entry["level"]
    state["health_history"] = state["health_history"][-50:]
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
    """【performance｜用例｜合｜R-F04-235/210/211】DSL 实例、18 键初态
    与装配（含 G5/G6 双环延迟体接线）。"""
    node = _node()
    assert node == {
        "id": "metrics.performance",
        "type": NODE_TYPE,
        "label": "绩效指标",
        "role": "operator",
        "subscribe": [
            "metrics.update", "position.snapshot",
            "perf.alert.delay", "perf.health_report.delay",
        ],
        "produce": ["metrics.report"],
    }
    assert "params" not in node  # 工厂默认 initial_equity=1000000.0

    body = full_graph.body(BODY_ID)
    assert isinstance(body, PerformanceBody)
    assert body.id == BODY_ID
    assert body.subscribe == [
        "metrics.update", "position.snapshot",
        "perf.alert.delay", "perf.health_report.delay",
    ]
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
    # G5/G6 双环破环接线（任务 10）：旁路告警/健康报告流唯一消费者为
    # 对应延迟体；延迟流唯一消费者为本体（环闭合落点）
    assert full_graph.engine.subscription_table["perf.alert"] == [
        "perf.monitor.delay1"
    ]
    assert full_graph.engine.subscription_table["perf.health_report"] == [
        "perf.health.delay1"
    ]
    assert full_graph.engine.subscription_table["perf.alert.delay"] == [BODY_ID]
    assert full_graph.engine.subscription_table["perf.health_report.delay"] == [
        BODY_ID
    ]
    assert _stream_decl("perf.alert") == {
        "name": "perf.alert",
        "schema": ["perf.alert"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("perf.health_report") == {
        "name": "perf.health_report",
        "schema": ["perf.health_report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("perf.alert.delay") == {
        "name": "perf.alert.delay",
        "schema": ["perf.alert"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    assert _stream_decl("perf.health_report.delay") == {
        "name": "perf.health_report.delay",
        "schema": ["perf.health_report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    # 延迟体节点：事件驱动 1 帧（bodies/delay.py DelayBody）
    assert _body_node("perf.monitor.delay1") == {
        "id": "perf.monitor.delay1",
        "type": "delay",
        "label": "环延迟",
        "subscribe": ["perf.alert"],
        "produce": ["perf.alert.delay"],
        "params": {"frames": 1},
    }
    assert _body_node("perf.health.delay1") == {
        "id": "perf.health.delay1",
        "type": "delay",
        "label": "环延迟",
        "subscribe": ["perf.health_report"],
        "produce": ["perf.health_report.delay"],
        "params": {"frames": 1},
    }
    # 延迟体初态（bodies/delay.py：state={"buf": []}，未运行空批）
    assert full_graph.body("perf.monitor.delay1").state == {"buf": []}
    assert full_graph.body("perf.health.delay1").state == {"buf": []}


def test_natural_flow_40_frames_second_source(full_graph):
    """【performance｜用例｜合｜R-F01-271/272＋R-F04-239/251/210/211＋
    R-F06-175】40 帧自然流全量第二源：12 点曲线、11 报告、双订阅同源
    去重 2 处、末件悬空 queued、G6 链 trace 19 条、健康度落地 8 条；
    探针独立标定交叉验证。"""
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

    # G5/G6 新键（任务 10 探针 g5g6-probe-out.json natural40.chain 逐位）：
    # 自然流零告警；健康度落地止于 hr8（r8 的健康报告 99.68），hr9 复排
    # 在途（f41）、hr10 滞留延迟缓冲——延迟批滞留差
    assert body.state["alert_badge"] == 0
    assert body.state["last_alert"] == {}
    assert body.state["health_score"] == 99.68
    assert body.state["health_level"] == "healthy"
    assert body.state["health_history"] == [
        {"score": 100.0, "level": "healthy", "as_of": 26.4},
        {"score": 99.64, "level": "healthy", "as_of": 30.0},
        {"score": 99.71, "level": "healthy", "as_of": 26.4},
        {"score": 99.64, "level": "healthy", "as_of": 30.0},
        {"score": 99.73, "level": "healthy", "as_of": 32.4},
        {"score": 99.68, "level": "healthy", "as_of": 33.6},
        {"score": 99.73, "level": "healthy", "as_of": 32.4},
        {"score": 99.68, "level": "healthy", "as_of": 33.6},
    ]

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
    # stats() 全量第二源（探针 natural40.stats 逐位；net_return 二次 _round6）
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
        "alert_badge": 0,
        "health_score": 99.68,
        "health_level": "healthy",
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

    # G6 链 trace（任务 10 探针 natural40.health_report_trace=19）：
    # kind=perf.health_report 19 条＝健康体原发 10（全 processed 投
    # perf.health.delay1）＋延迟体复排 9（8 落回 performance processed＋
    # hr9 f41 途中 queued；hr10 滞留延迟缓冲未复排）
    hr_records = full_graph.trace_events("perf.health_report")
    assert len(hr_records) == 19
    emitted = [r for r in hr_records if r["stream"] == "perf.health_report"]
    assert len(emitted) == 10
    assert all(r["status"] == "processed" for r in emitted)
    assert all(r["bodies"] == ["perf.health.delay1"] for r in emitted)
    rere = [r for r in hr_records if r["stream"] == "perf.health_report.delay"]
    assert len(rere) == 9
    landed = [r for r in rere if r["status"] == "processed"]
    assert len(landed) == 8
    assert all(r["bodies"] == [BODY_ID] for r in landed)
    in_flight = [r for r in rere if r["status"] == "queued"]
    assert len(in_flight) == 1
    assert in_flight[0]["bodies"] == []
    # G5 链自然静默：无告警
    assert full_graph.trace_events("perf.alert") == []
    assert full_graph.pushed("perf.alert") == 0
    # 链上下文（探针 natural40.monitor_stats/health_stats）：监控/健康体
    # 各处理 10 份报告；健康体止于 r10（99.71），落地止于 hr8（99.68）
    assert full_graph.body("perf.monitor").stats()["reports"] == 10
    assert full_graph.body("perf.monitor").stats()["alerts"] == 0
    assert full_graph.body("perf.health").stats()["score"] == 99.71
    assert full_graph.body("perf.health").stats()["level"] == "healthy"


def test_dated_snapshot_overwrites_slot(full_graph):
    """【performance｜用例｜合｜R-F04-239】DATED 分支（L9418-9429）：带日期
    快照同日槽覆盖（curve[slot]/returns[slot]，dates 不动不去重）；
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
        {"frame": 9, "ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"frame": 10, "ts": 10.8, "payload": {"equity": 1050000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"frame": 10, "ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": "2026-01-05"}},
        {"frame": 11, "ts": 10.8, "payload": {"equity": 1050000.0, "turnover": 50.0, "date": "2026-01-05"}},
    ]
    mirror_state, mirror_reports = _mirror_performance(1000000.0, events, horizon=11)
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
    # G5/G6 链（帧窗口 11）：升权益滚动峰值同步抬升 → mdd=0.0 未越限
    # （>-0.05）→ 监控零告警、告警延迟体零批；hr1（R1 健康报告 100.0）
    # f11 到达健康延迟体批滞留（后批 f12+ 越窗）——badge/健康度保持
    # 初值；监控体处理 R1/R2/R3（R4 f12 越窗未及）
    assert body.state["alert_badge"] == 0
    assert body.state["last_alert"] == {}
    assert body.state["health_score"] == 100.0
    assert body.state["health_level"] == "healthy"
    assert body.state["health_history"] == []
    assert len(full_graph.body("perf.monitor.delay1").state["buf"]) == 0
    assert len(full_graph.body("perf.health.delay1").state["buf"]) == 1
    assert full_graph.body("perf.monitor").stats()["alerts"] == 0
    assert full_graph.body("perf.monitor").stats()["reports"] == 3
    assert full_graph.body("perf.health").stats()["score"] == 100.0


def test_undated_dedupe_same_equity_same_ts(full_graph):
    """【performance｜用例｜合｜R-F04-251】UNDATED 去重契约（L9430-9442）：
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
        {"frame": 9, "ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"frame": 10, "ts": 9.6, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"frame": 11, "ts": 10.8, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
        {"frame": 12, "ts": 10.8, "payload": {"equity": 1100000.0, "turnover": 50.0, "date": ""}},
    ]
    mirror_state, mirror_reports = _mirror_performance(1000000.0, events, horizon=12)
    assert body.state == mirror_state
    assert full_graph.payloads("metrics.report") == mirror_reports
    assert body.state["equity_curve"] == [1000000.0, 1100000.0, 1100000.0]
    assert body.state["valuation_updates"] == 2
    assert body.state["last_ts"] == 10.8
    assert body.state["curve_dates"] == ["", "", ""]
    assert [r["points"] for r in mirror_reports] == [2, 3]
    assert full_graph.pushed("metrics.report") == 2
    # G5/G6 链（帧窗口 12）：升权益滚动峰值同步抬升 → mdd=0.0 未越限
    # → 监控零告警零批；hr1（R1 健康报告 100.0）f11 到达健康延迟体批
    # 滞留（hr2 f13 越窗），badge/健康度保持初值；监控体处理 R1/R2
    assert body.state["alert_badge"] == 0
    assert body.state["last_alert"] == {}
    assert body.state["health_score"] == 100.0
    assert body.state["health_level"] == "healthy"
    assert body.state["health_history"] == []
    assert len(full_graph.body("perf.monitor.delay1").state["buf"]) == 0
    assert len(full_graph.body("perf.health.delay1").state["buf"]) == 1
    assert full_graph.body("perf.monitor").stats()["alerts"] == 0
    assert full_graph.body("perf.monitor").stats()["reports"] == 2
    assert full_graph.body("perf.health").stats()["score"] == 100.0


def test_skips_events_without_equity_or_nonpositive(full_graph):
    """【performance｜用例｜反｜R-F04-235】跳过契约（L9412-9416）：载荷无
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


def test_nonnumeric_equity_skipped(full_graph):
    """【performance｜用例｜反｜R-F04-235】E-1 连带修复回归（任务11 R4
    批准，同流防护对称）：equity 非数值（"x"）快照经引擎调用形态
    body.fn(body.state, [evt])（engine/core.py L278）直调——修复前
    _round→float 抛 ValueError 崩整帧（探针实证 business.py L32）；
    修复后跳过该事件：不抛异常、18 键全初值零增量、不产报告；正常
    数值快照路径回归逐位不变。

    语义边界对照（跳过契约）：无 equity 键/数值 ≤0 照旧跳过（默认
    语义），仅不可解析（"x"）新增防护跳过。
    """
    full_graph.run(8)
    body = full_graph.body(BODY_ID)
    assert body.state == dict(INITIAL_STATE)
    bad = new_event(
        "Evt", "position.snapshot", "position.book",
        _snap("x"), {"body": "test.inject"}, ts=9.6,
    )
    new_state, out_events = body.fn(body.state, [bad])  # 修复前此处 ValueError
    assert new_state == dict(INITIAL_STATE)  # 跳过：18 键全初值零增量
    assert out_events == []  # 不产 metrics.report
    assert body.state == dict(INITIAL_STATE)  # 直调不回写真图状态（deepcopy 语义）
    # 正常路径回归：数值快照照常加点产报告（attribution 派生件去重）
    full_graph.submit("position.snapshot", "Evt", "position.snapshot",
                      "position.book", _snap(1100000.0), ts=10.8)
    full_graph.run(2)  # f10 s_a 加点；f11 mu_a 同权益同 ts 去重
    body = full_graph.body(BODY_ID)
    assert body.state["equity_curve"] == [1000000.0, 1100000.0]
    assert body.state["valuation_updates"] == 1
    assert body.state["last_ts"] == 10.8
    assert len(full_graph.payloads("metrics.report")) == 1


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
    # G5/G6 链随变体基准：健康评分加分 clamp(±20) → 落地 8 条全 100.0
    assert body.state["health_score"] == 100.0
    assert body.state["health_level"] == "healthy"
    assert body.state["health_history"] == [
        {"score": 100.0, "level": "healthy", "as_of": 26.4},
        {"score": 100.0, "level": "healthy", "as_of": 30.0},
        {"score": 100.0, "level": "healthy", "as_of": 26.4},
        {"score": 100.0, "level": "healthy", "as_of": 30.0},
        {"score": 100.0, "level": "healthy", "as_of": 32.4},
        {"score": 100.0, "level": "healthy", "as_of": 33.6},
        {"score": 100.0, "level": "healthy", "as_of": 32.4},
        {"score": 100.0, "level": "healthy", "as_of": 33.6},
    ]
    assert body.state["alert_badge"] == 0


def test_g5_drawdown_breach_chain_lands_badge_and_last_alert(full_graph):
    """【performance｜用例｜合｜R-F04-210（F-PERF-5）】越限告警环落地：
    metrics.report→perf.monitor（mdd≤-0.05 critical）→perf.alert→
    perf.monitor.delay1→perf.alert.delay→performance——延迟体事件驱动
    1 帧（后批到达释放前批，释放件下一帧落地）：逐级注入 900000/880000/
    850000/840000 同日快照（DATED 槽覆盖，mdd -0.1→-0.16），badge
    0→0→1→2，last_alert 逐级覆盖，健康链同步落地（score/level/history
    逐级精确）；监控体告警计数逐级 1→4，告警载荷逐位（as_of 由监控体
    注入）。探针 s1/s5 逐位标定。"""
    full_graph.run(8)
    body = full_graph.body(BODY_ID)
    date = "2026-01-05"
    stages = [
        # (equity, ts, mdd, badge, last_alert, hs, hlevel, hist, monitor_alerts)
        (900000.0, 2.4, -0.1, 0, {}, 100.0, "healthy", [], 1),
        (880000.0, 3.6, -0.12, 0, {}, 100.0, "healthy", [], 2),
        (850000.0, 4.8, -0.15, 1, {
            "rule": "max_drawdown", "value": -0.1, "threshold": -0.05,
            "level": "critical", "as_of": 2.4,
        }, 50.0, "warning", [
            {"score": 50.0, "level": "warning", "as_of": 2.4},
        ], 3),
        (840000.0, 6.0, -0.16, 2, {
            "rule": "max_drawdown", "value": -0.12, "threshold": -0.05,
            "level": "critical", "as_of": 3.6,
        }, 40.0, "warning", [
            {"score": 50.0, "level": "warning", "as_of": 2.4},
            {"score": 40.0, "level": "warning", "as_of": 3.6},
        ], 4),
    ]
    for equity, ts, mdd, badge, last_alert, hs, hlevel, hist, mon_alerts in stages:
        full_graph.submit("metrics.update", "Evt", "metrics.update",
                          "position.attribution",
                          {"equity": equity, "turnover": 0.0, "date": date},
                          ts=ts)
        full_graph.run(3)  # f_e 结算 → f_e+1 监控/健康产出 → f_e+2 延迟缓冲
        assert body.state["mdd"] == mdd
        assert body.state["alert_badge"] == badge
        assert body.state["last_alert"] == last_alert
        assert body.state["health_score"] == hs
        assert body.state["health_level"] == hlevel
        assert body.state["health_history"] == hist
        assert full_graph.body("perf.monitor").stats()["alerts"] == mon_alerts
        assert len(full_graph.body("perf.monitor.delay1").state["buf"]) == 1
        assert len(full_graph.body("perf.health.delay1").state["buf"]) == 1
    # 监控体产出告警载荷逐位（生产者视角提取；复排件 stream=perf.alert.delay）
    produced = [
        r["envelope"]["payload"]
        for r in full_graph.events_of_body("perf.monitor", "perf.alert")
        if r["stream"] == "perf.alert"
    ]
    assert produced == [
        {"rule": "max_drawdown", "value": -0.1, "threshold": -0.05,
         "level": "critical", "as_of": 2.4},
        {"rule": "max_drawdown", "value": -0.12, "threshold": -0.05,
         "level": "critical", "as_of": 3.6},
        {"rule": "max_drawdown", "value": -0.15, "threshold": -0.05,
         "level": "critical", "as_of": 4.8},
        {"rule": "max_drawdown", "value": -0.16, "threshold": -0.05,
         "level": "critical", "as_of": 6.0},
    ]
    # stats() 暴露徽章/健康度（15 键口径）
    assert body.stats()["alert_badge"] == 2
    assert body.stats()["health_score"] == 40.0
    assert body.stats()["health_level"] == "warning"
    # 同日槽覆盖：4 次更新恒 2 点（DATED 契约）
    assert body.state["equity_curve"] == [1000000.0, 840000.0]
    assert body.state["curve_dates"] == ["", date]
    assert body.state["date_index"] == {date: 1}
    assert body.state["valuation_updates"] == 4


def test_g5_shallow_drawdown_no_alert(full_graph):
    """【performance｜用例｜反｜R-F04-210（F-PERF-5）】浅回撤反例：
    mdd=-0.01>-0.05 且 var_95=0.0>-0.03 → 监控零告警、G5 链全程静默
    （perf.alert 零记录），badge/last_alert 保持初值；健康链仍产出
    hr1（95.0 healthy）滞留延迟缓冲（无后批不释放），health_score
    保持初值 100.0。探针 s2 逐位标定。"""
    full_graph.run(8)
    full_graph.submit("metrics.update", "Evt", "metrics.update",
                      "position.attribution",
                      {"equity": 990000.0, "turnover": 0.0, "date": "2026-01-05"},
                      ts=2.4)
    full_graph.run(3)
    body = full_graph.body(BODY_ID)
    assert body.state["mdd"] == -0.01
    assert body.state["alert_badge"] == 0
    assert body.state["last_alert"] == {}
    assert full_graph.trace_events("perf.alert") == []
    assert full_graph.pushed("perf.alert") == 0
    assert full_graph.body("perf.monitor").stats()["alerts"] == 0
    assert len(full_graph.body("perf.monitor.delay1").state["buf"]) == 0
    # 健康链：hr1 产出滞留（95.0 healthy 在健康体），落地侧保持初值
    assert body.state["health_score"] == 100.0
    assert body.state["health_level"] == "healthy"
    assert body.state["health_history"] == []
    assert len(full_graph.body("perf.health.delay1").state["buf"]) == 1
    assert full_graph.body("perf.health").stats()["score"] == 95.0
    assert full_graph.body("perf.health").stats()["level"] == "healthy"


def test_g5_var_breach_rule_fires_on_rising_curve(full_graph):
    """【performance｜用例｜合｜R-F04-210（F-PERF-5）】var_breach 规则：
    var=-quantile(0.05)——曲线持续强升时分位 5% 的期收益为深负 →
    var_95≤-0.03 触发 warning 告警（同日快照会槽覆盖致单期曲线，须
    三异日期升权益 1050000/1100000/1150000）：双期 var 两次告警
    （-0.047738/-0.045671）；首件经延迟释放落地 badge=1、last_alert
    精确，健康链同步落地 2 条（100.0 healthy）。探针 s6 逐位标定。"""
    full_graph.run(8)
    dates = ["2026-02-02", "2026-02-03", "2026-02-04"]
    for equity, ts, date in zip((1050000.0, 1100000.0, 1150000.0),
                                (2.4, 3.6, 4.8), dates):
        full_graph.submit("metrics.update", "Evt", "metrics.update",
                          "position.attribution",
                          {"equity": equity, "turnover": 0.0, "date": date},
                          ts=ts)
        full_graph.run(3)
    body = full_graph.body(BODY_ID)
    assert body.state["mdd"] == 0.0
    produced = [
        r["envelope"]["payload"]
        for r in full_graph.events_of_body("perf.monitor", "perf.alert")
        if r["stream"] == "perf.alert"
    ]
    assert produced == [
        {"rule": "var_breach", "value": -0.047738, "threshold": -0.03,
         "level": "warning", "as_of": 3.6},
        {"rule": "var_breach", "value": -0.045671, "threshold": -0.03,
         "level": "warning", "as_of": 4.8},
    ]
    # a1 复排件在 perf.alert.delay 途中（释放帧=后批到达帧，落地再 +1）
    assert body.state["alert_badge"] == 0
    in_flight = [
        r for r in full_graph.trace_events("perf.alert")
        if r["stream"] == "perf.alert.delay"
    ]
    assert len(in_flight) == 1
    assert in_flight[0]["status"] == "queued"
    assert in_flight[0]["bodies"] == []
    assert in_flight[0]["envelope"]["payload"] == produced[0]
    full_graph.run(1)  # a1 落地
    assert body.state["alert_badge"] == 1
    assert body.state["last_alert"] == produced[0]
    assert body.state["health_history"] == [
        {"score": 100.0, "level": "healthy", "as_of": 2.4},
        {"score": 100.0, "level": "healthy", "as_of": 3.6},
    ]


def test_g5_direct_alert_on_delay_stream_lands_badge(full_graph):
    """【performance｜用例｜合｜R-F04-210（F-PERF-5）】告警徽章分支直测：
    直注 perf.alert.delay（旁路上游替身，绕过监控体）两件监控形状告警
    （as_of 由监控体注入载荷，本体浅拷贝不加工）→ badge 逐件递增、
    last_alert 覆盖为末件；监控体零报告零告警（不回流 metrics.report）。
    探针 s4 逐位标定。"""
    full_graph.run(8)
    full_graph.submit("perf.alert.delay", "Evt", "perf.alert", "perf.monitor",
                      {"rule": "max_drawdown", "value": -0.06,
                       "threshold": -0.05, "level": "critical", "as_of": 2.4},
                      ts=2.4)
    full_graph.run(1)
    body = full_graph.body(BODY_ID)
    assert body.state["alert_badge"] == 1
    assert body.state["last_alert"] == {
        "rule": "max_drawdown", "value": -0.06, "threshold": -0.05,
        "level": "critical", "as_of": 2.4,
    }
    full_graph.submit("perf.alert.delay", "Evt", "perf.alert", "perf.monitor",
                      {"rule": "var_breach", "value": -0.03,
                       "threshold": -0.03, "level": "warning", "as_of": 3.6},
                      ts=3.6)
    full_graph.run(1)
    assert body.state["alert_badge"] == 2
    assert body.state["last_alert"] == {
        "rule": "var_breach", "value": -0.03, "threshold": -0.03,
        "level": "warning", "as_of": 3.6,
    }
    # 旁路注入：监控体零报告零告警；stats() 同口径暴露徽章
    assert full_graph.body("perf.monitor").stats()["alerts"] == 0
    assert full_graph.body("perf.monitor").stats()["reports"] == 0
    assert body.stats()["alert_badge"] == 2


def test_g6_health_report_lands_score_level_history(full_graph):
    """【performance｜用例｜合｜R-F04-211（F-PERF-6）】健康度随卡记录：
    直注 perf.health_report.delay（旁路上游替身，绕过健康体，订阅面
    不回流）三件 72.0 healthy/45.0 warning/20.0 critical → health_score/
    health_level 记录、history 逐条留痕（{score,level,as_of} 精确）；
    再注 48 件 30.0 critical（背压 8 件一帧分块）→ history 封顶 50
    （末 50 条，首条 45.0 顶出 72.0），stats() 同口径暴露。探针 s4
    逐位标定。"""
    full_graph.run(8)
    full_graph.submit("perf.health_report.delay", "Evt", "perf.health_report",
                      "perf.health", {"score": 72.0, "level": "healthy"}, ts=2.4)
    full_graph.submit("perf.health_report.delay", "Evt", "perf.health_report",
                      "perf.health", {"score": 45.0, "level": "warning"}, ts=3.6)
    full_graph.submit("perf.health_report.delay", "Evt", "perf.health_report",
                      "perf.health", {"score": 20.0, "level": "critical"}, ts=4.8)
    full_graph.run(2)
    body = full_graph.body(BODY_ID)
    assert body.state["health_score"] == 20.0
    assert body.state["health_level"] == "critical"
    assert body.state["health_history"] == [
        {"score": 72.0, "level": "healthy", "as_of": 2.4},
        {"score": 45.0, "level": "warning", "as_of": 3.6},
        {"score": 20.0, "level": "critical", "as_of": 4.8},
    ]
    assert body.state["alert_badge"] == 0
    assert body.state["last_alert"] == {}
    # 封顶 50：再注 48 件 → history 末 50 条（72.0 被顶出）
    for i in range(48):
        full_graph.submit("perf.health_report.delay", "Evt",
                          "perf.health_report", "perf.health",
                          {"score": 30.0, "level": "critical"},
                          ts=5.0 + 0.1 * i)
        if (i + 1) % 8 == 0:  # 背压分块：8 件一帧
            full_graph.run(1)
    assert len(body.state["health_history"]) == 50
    assert body.state["health_history"][0] == {
        "score": 45.0, "level": "warning", "as_of": 3.6,
    }
    assert body.state["health_history"][-1] == {
        "score": 30.0, "level": "critical", "as_of": 9.7,
    }
    assert body.state["health_score"] == 30.0
    assert body.state["health_level"] == "critical"
    assert body.stats()["health_score"] == 30.0
    assert body.stats()["health_level"] == "critical"
    # 旁路注入：健康体零报告（不回流 metrics.report）
    assert full_graph.body("perf.health").stats()["reports"] == 0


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
