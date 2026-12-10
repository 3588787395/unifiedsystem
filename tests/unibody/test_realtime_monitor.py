# -*- coding: utf-8 -*-
"""realtime_monitor（实时监控）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-210（业务净值回撤/VaR 阈值越限告警：perf.alert 事件＋历史
  封顶留痕；非 run.py 系统级 telemetry——域互斥，bodies/business.py
  L7490-7496 注释）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/
  273/274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、
  R-F08-044）。

§1 真实配置：BUSINESS_DSL 节点 perf.monitor（config/business_graph.py
    L1703-1711：operator、subscribe [metrics.report]、produce
    [perf.alert]、params {max_drawdown_threshold −0.05,
    var_threshold −0.03}）经 TYPE_FACTORIES 实例化
    RealtimeMonitorBody（bodies/business.py L7489-7587；工厂
    config/graph.py L2378-2400：数值类型检查＋负阈值校验包装）。
§2 全系统上下文：full_graph（94 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：绩效体 11 报告（10 processed＋1
    queued）→ 5 消费者共享；自然回撤 −0.00071318 远高于阈值——
    零告警（perf.alert 空流）。
§3 功能面：DSL 实例与 8 键初态、40 帧自然流零告警全量审计、注入
    越限双规则分级（max_drawdown→critical / var_breach→warning）与
    等值边界（<= 含等号）、历史封顶 50＋有界流背压（Bounded 满则拒
    绝计 backpressure，engine/bus.py L51-65；trace 记 dropped 态，
    engine/core.py L145；观测点② stream_stats）、工厂四类拒绝、
    stats() 口径（7 键）、确定性复跑。

第二源纪律：期望值由本文件内联重实现（RealtimeMonitorBody._run
    镜像：mdd/var_95 or-0 缺省、mdd<=dd_limit→max_drawdown/critical/
    value _round8、var_95<=var_limit→var_breach/warning/value
    _round6、history 逐告警 append 后 [-50:] 封顶（history 条目无
    as_of）、载荷 dict(alert, as_of=_round(ts))）独立复算；镜像喂入
    取自 trace 的 10 件 processed metrics.report 载荷（被测输入流的
    忠实提取，非实现内值）；探针 2（task4/b11_probe2.py；输出
    b11-probe2-out.txt L119 逐位）独立标定双方吻合；绝不 import 被
    测实现求期望。
"""

import pytest

from bodies.business import RealtimeMonitorBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "perf.monitor"
NODE_TYPE = "realtime_monitor"

PARAMS = {"max_drawdown_threshold": -0.05, "var_threshold": -0.03}

INITIAL_STATE = {
    "max_drawdown_threshold": -0.05,
    "var_threshold": -0.03,
    "alerts": 0,
    "history": [],
    "reports": 0,
    "events": 0,
    "passed": 0,
}

METRICS_REPORT_CONSUMER_ORDER = [
    "perf.attribution", "perf.monitor", "perf.health", "perf.exporter",
    "metrics.report",
]


def _node(dsl=None):
    for node in (dsl or BUSINESS_DSL)["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _mirror_monitor(reports, dd_limit=-0.05, var_limit=-0.03):
    """第二源：逐位镜像 RealtimeMonitorBody._run
    （bodies/business.py L7526-7576）。reports: [(payload, ts)] 输入序。"""
    state = {
        "max_drawdown_threshold": dd_limit,
        "var_threshold": var_limit,
        "alerts": 0,
        "history": [],
        "reports": 0,
        "events": 0,
        "passed": 0,
    }
    out = []
    for payload, ts in reports:
        fired = []
        mdd = float(payload.get("max_drawdown", 0.0) or 0.0)
        var_95 = float(payload.get("var_95", 0.0) or 0.0)
        if mdd <= dd_limit:
            fired.append({
                "rule": "max_drawdown",
                "value": _r(mdd, 8),
                "threshold": dd_limit,
                "level": "critical",
            })
        if var_95 <= var_limit:
            fired.append({
                "rule": "var_breach",
                "value": _r(var_95, 6),
                "threshold": var_limit,
                "level": "warning",
            })
        state["reports"] += 1
        state["events"] += 1
        for alert in fired:
            state["history"].append(dict(alert))
            state["history"] = state["history"][-50:]
            state["alerts"] += 1
            out.append(dict(alert, as_of=_r(ts)))
        state["passed"] += 1
    return state, out


def _processed_reports(graph):
    """被测输入流忠实提取：本 body 实收的 10 件 processed
    metrics.report（(payload, ts)，seq 序）。"""
    return [
        (record["envelope"]["payload"], record["envelope"]["ts"])
        for record in graph.trace_events("metrics.report")
        if record["status"] == "processed"
    ]


def test_dsl_instance_and_wiring(full_graph):
    """【realtime_monitor｜用例｜合｜R-F04-210】DSL 实例（双阈值参数）与
    装配；8 键初态与 stats() 7 键口径。"""
    node = _node()
    assert node == {
        "id": "perf.monitor",
        "type": NODE_TYPE,
        "label": "实时监控",
        "role": "operator",
        "subscribe": ["metrics.report"],
        "produce": ["perf.alert"],
        "params": dict(PARAMS),
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, RealtimeMonitorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.report"]
    assert body.produce == ["perf.alert"]
    assert body.max_drawdown_threshold == -0.05
    assert body.var_threshold == -0.03
    assert body.state == dict(INITIAL_STATE)
    assert body.stats() == {
        "max_drawdown_threshold": -0.05,
        "var_threshold": -0.03,
        "alerts": 0,
        "reports": 0,
        "history": [],
        "events": 0,
        "passed": 0,
    }

    assert full_graph.engine.subscription_table["metrics.report"] == (
        METRICS_REPORT_CONSUMER_ORDER
    )
    decl = next(s for s in BUSINESS_DSL["streams"] if s["name"] == "perf.alert")
    assert decl == {
        "name": "perf.alert",
        "schema": ["perf.alert"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_no_alerts_full_audit(full_graph):
    """【realtime_monitor｜用例｜合｜R-F04-210】40 帧自然流：回撤
    −0.00071318/VaR 0.000713 均高于阈值——零告警全量审计（状态＝
    内联镜像＝探针独立标定；perf.alert 空流）。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    reports = _processed_reports(full_graph)
    assert len(reports) == 10
    mirror_state, mirror_out = _mirror_monitor(reports)
    assert mirror_out == []
    assert body.state == mirror_state
    # 探针独立标定（b11-probe2-out.txt L119 逐位）
    assert body.state == {
        "max_drawdown_threshold": -0.05,
        "var_threshold": -0.03,
        "alerts": 0,
        "history": [],
        "reports": 10,
        "events": 10,
        "passed": 10,
    }
    assert body.stats() == {
        "max_drawdown_threshold": -0.05,
        "var_threshold": -0.03,
        "alerts": 0,
        "reports": 10,
        "history": [],
        "events": 10,
        "passed": 10,
    }
    assert full_graph.trace_events("perf.alert") == []
    assert full_graph.payloads("perf.alert") == []
    assert full_graph.pushed("perf.alert") == 0


def test_injected_breach_levels_and_equality_boundary(full_graph):
    """【realtime_monitor｜用例｜正｜R-F04-210】注入越限：双规则同报
    （max_drawdown→critical 8dp、var_breach→warning 6dp）、等值边界
    （mdd==−0.05 触发，<= 含等号）、阈上不触发；history 条目无 as_of
    而载荷含 as_of。"""
    full_graph.run(8)
    breach_both = {"max_drawdown": -0.06012, "var_95": -0.035}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", breach_both, ts=9.6)
    full_graph.run(1)  # f9：2 告警
    body = full_graph.body(BODY_ID)
    state, out = _mirror_monitor([(breach_both, 9.6)])
    assert body.state == state
    assert full_graph.payloads("perf.alert") == out
    assert out[0] == {
        "rule": "max_drawdown", "value": -0.06012, "threshold": -0.05,
        "level": "critical", "as_of": 9.6,
    }
    assert out[1] == {
        "rule": "var_breach", "value": -0.035, "threshold": -0.03,
        "level": "warning", "as_of": 9.6,
    }
    # history 条目：无 as_of（bodies/business.py L7560 dict(alert)）
    assert set(body.state["history"][0]) == {"rule", "value", "threshold", "level"}

    # 等值边界：mdd == −0.05 恰触发 critical；var 阈上不触发
    breach_equal = {"max_drawdown": -0.05, "var_95": 0.0}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", breach_equal, ts=10.8)
    full_graph.run(1)  # f10：+1 告警
    state, out = _mirror_monitor([(breach_both, 9.6), (breach_equal, 10.8)])
    assert body.state == state
    assert full_graph.payloads("perf.alert") == out
    assert body.state["alerts"] == 3

    # 阈上双安全：−0.049 > −0.05、−0.029 > −0.03 不触发
    safe = {"max_drawdown": -0.049, "var_95": -0.029}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", safe, ts=12.0)
    full_graph.run(1)  # f11：+0 告警
    state, out = _mirror_monitor([
        (breach_both, 9.6), (breach_equal, 10.8), (safe, 12.0),
    ])
    assert body.state == state
    assert full_graph.payloads("perf.alert") == out
    assert len(out) == 3
    assert body.state["reports"] == 3
    assert body.state["history"][-1] == {
        "rule": "max_drawdown", "value": -0.05, "threshold": -0.05,
        "level": "critical",
    }
    assert body.stats()["alerts"] == 3


def test_history_cap_and_backpressure(full_graph):
    """【realtime_monitor｜用例｜正/反｜R-F04-210】30 报告×双规则=60 告警：
    history 封顶 50（末 50 条）；perf.alert 零消费者不排空——Bounded
    容量 32 满后拒绝：backpressure 28、depth 32、dropped 0（观测点②）；
    trace 60 件（32 queued＋28 dropped），载荷仍全量＝镜像。"""
    full_graph.run(8)
    breach = {"max_drawdown": -0.06, "var_95": -0.035}
    for _ in range(30):
        full_graph.submit("metrics.report", "Evt", "metrics.report",
                          "metrics.performance", dict(breach), ts=9.6)
    full_graph.run(1)  # f9：单帧 30 报告 → 60 告警
    body = full_graph.body(BODY_ID)
    mirror_state, mirror_out = _mirror_monitor([(breach, 9.6)] * 30)
    assert body.state == mirror_state
    assert body.state["alerts"] == 60
    assert len(body.state["history"]) == 50  # 封顶
    # 封顶保留末 50 条：首条为第 6 份报告的 max_drawdown 告警
    assert body.state["history"][0] == {
        "rule": "max_drawdown", "value": -0.06, "threshold": -0.05,
        "level": "critical",
    }
    assert body.state["history"][-1] == {
        "rule": "var_breach", "value": -0.035, "threshold": -0.03,
        "level": "warning",
    }
    assert body.state["reports"] == 30
    # 载荷全量＝镜像（trace 含被拒件的完整载荷）
    payloads = full_graph.payloads("perf.alert")
    assert payloads == mirror_out
    assert len(payloads) == 60
    # 观测点②：Bounded 背压（perf.alert 无消费者不排空）
    stats = full_graph.stream_stats("perf.alert")
    assert stats["pushed"] == 60
    assert stats["backpressure"] == 28  # 60−32 容量拒绝
    assert stats["dropped"] == 0  # Bounded 拒绝不计 Latest 式 dropped
    assert stats["depth"] == 32
    assert stats["capacity"] == 32
    # trace：60 件（32 queued＋28 dropped）
    records = full_graph.trace_events("perf.alert")
    assert len(records) == 60
    assert sum(1 for r in records if r["status"] == "queued") == 32
    assert sum(1 for r in records if r["status"] == "dropped") == 28
    assert full_graph.pushed("perf.alert") == 60
    assert body.stats()["history"] == body.state["history"]


def test_factory_rejections(make_graph):
    """【realtime_monitor｜用例｜反｜R-F04-210】工厂拒绝四类
    （config/graph.py L2378-2397：数值类型检查；包装
    bodies/business.py L7502-7505 负阈值 ValueError）。"""
    # 1) 回撤阈值非负
    dsl = dsl_variant(BODY_ID, params={"max_drawdown_threshold": 0.05})
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "实时监控 perf.monitor 配置非法: 回撤告警阈值必须为负: 0.05" in (
        str(ei.value)
    )

    # 2) VaR 阈值非负
    dsl = dsl_variant(BODY_ID, params={"var_threshold": 0.03})
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "实时监控 perf.monitor 配置非法: VaR 告警阈值必须为负: 0.03" in (
        str(ei.value)
    )

    # 3) 回撤阈值非数值
    dsl = dsl_variant(BODY_ID, params={"max_drawdown_threshold": "bad"})
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "max_drawdown_threshold 必须是数值: perf.monitor（'bad'）" in (
        str(ei.value)
    )

    # 4) VaR 阈值 None
    dsl = dsl_variant(BODY_ID, params={"var_threshold": None})
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "var_threshold 必须是数值: perf.monitor（None）" in str(ei.value)


def test_determinism_replay(full_graph, make_graph):
    """【realtime_monitor｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑
    全状态 sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
