# -*- coding: utf-8 -*-
"""strategy_health_monitor（策略健康度）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-211（回撤/收益折算健康评分与分级预警：罚分=min(60,|mdd|×400)、
  加分=clamp(net_return×100,−20,+20)、评分=clamp(100−罚分+加分,0,100)
  四舍五入 2 位、70/40 分界 healthy/warning/critical；非 runtime/fault
  HealthLedger——彼为组件故障健康账本，域互斥，bodies/business.py
  L7635-7636 注释）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/
  273/274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、
  R-F08-044）。

§1 真实配置：BUSINESS_DSL 节点 perf.health（config/business_graph.py
    L1769-1777：operator、subscribe [metrics.report]、produce
    [perf.health_report]、params {}）经 TYPE_FACTORIES 实例化
    StrategyHealthMonitorBody（bodies/business.py L7630-7713；工厂
    config/graph.py L2403-2411：无参数无校验——拒绝面不存在，仅正确
    装配）。
§2 全系统上下文：full_graph（98 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：绩效体 11 报告（10 processed＋1
    queued）→ 5 消费者共享；自然健康度全 healthy（评分 99.64-100）。
§3 功能面：DSL 实例与 7 键初态、40 帧自然流 10 份健康报告全量第二源
    （状态＝内联镜像＝探针独立标定；载荷 10 件逐位）、注入评分公式
    全分档（罚分 60 封顶、加分 ±20 钳制、评分 0/100 钳制、70/40 分界
    等值边界、dd_penalty/return_bonus 4dp、net_return/max_drawdown
    原样透传）、history 封顶 20（末 20 条留痕）、stats() 口径（6 键）、G6 破环
    接线与复排落地（perf.health_report→perf.health.delay1→
    perf.health_report.delay→metrics.performance 健康度随卡记录）、
    确定性复跑。

第二源纪律：期望值由本文件内联重实现（StrategyHealthMonitorBody._run
    镜像）独立复算；镜像喂入取自 trace 的 10 件 processed
    metrics.report 载荷（被测输入流的忠实提取，非实现内值）；探针 2
    （task4/b11_probe2.py；输出 b11-probe2-out.txt L74-84 十记录逐位
    ＋L121 状态逐位）＋任务 10 探针（g5g6_probe.py，输出
    g5g6-probe-out.json natural40.health_report_trace=19 复排时序
    逐位）独立标定双方吻合；绝不 import 被测实现求期望。
"""

import pytest

from bodies.business import StrategyHealthMonitorBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "perf.health"
NODE_TYPE = "strategy_health_monitor"

INITIAL_STATE = {
    "score": 100.0,
    "level": "healthy",
    "history": [],
    "reports": 0,
    "events": 0,
    "passed": 0,
}

METRICS_REPORT_CONSUMER_ORDER = [
    "perf.attribution", "perf.monitor", "perf.health", "perf.exporter",
    "metrics.report",
]

# 探针独立标定（b11-probe2-out.txt L74-84 十记录逐位）
PROBE_NATURAL_RECORDS = [
    {"score": 100.0, "level": "healthy", "dd_penalty": 0.0001,
     "return_bonus": -0.0, "net_return": -3.2e-07,
     "max_drawdown": -3.2e-07, "as_of": 26.4},
    {"score": 99.64, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0713, "net_return": -0.00071318,
     "max_drawdown": -0.00071318, "as_of": 30.0},
    {"score": 99.71, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0, "net_return": -3.2e-07,
     "max_drawdown": -0.00071318, "as_of": 26.4},
    {"score": 99.64, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0713, "net_return": -0.00071318,
     "max_drawdown": -0.00071318, "as_of": 30.0},
    {"score": 99.73, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": 0.0178, "net_return": 0.00017793,
     "max_drawdown": -0.00071318, "as_of": 32.4},
    {"score": 99.68, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0314, "net_return": -0.00031381,
     "max_drawdown": -0.00071318, "as_of": 33.6},
    {"score": 99.73, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": 0.0178, "net_return": 0.00017793,
     "max_drawdown": -0.00071318, "as_of": 32.4},
    {"score": 99.68, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0314, "net_return": -0.00031381,
     "max_drawdown": -0.00071318, "as_of": 33.6},
    {"score": 99.66, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0508, "net_return": -0.00050849,
     "max_drawdown": -0.00071318, "as_of": 36.0},
    {"score": 99.71, "level": "healthy", "dd_penalty": 0.2853,
     "return_bonus": -0.0055, "net_return": -5.51e-05,
     "max_drawdown": -0.00071318, "as_of": 38.4},
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _mirror_health(reports):
    """第二源：逐位镜像 StrategyHealthMonitorBody._run
    （bodies/business.py L7657-7703）。reports: [(payload, ts)] 输入序。"""
    state = {"score": 100.0, "level": "healthy", "history": [],
             "reports": 0, "events": 0, "passed": 0}
    out = []
    for payload, ts in reports:
        mdd = float(payload.get("max_drawdown", 0.0) or 0.0)
        net_return = float(payload.get("net_return", 0.0) or 0.0)
        dd_penalty = min(60.0, abs(mdd) * 400.0)
        return_bonus = max(-20.0, min(20.0, net_return * 100.0))
        score = _r(max(0.0, min(100.0, 100.0 - dd_penalty + return_bonus)), 2)
        if score >= 70.0:
            level = "healthy"
        elif score >= 40.0:
            level = "warning"
        else:
            level = "critical"
        state["history"].append(score)
        state["history"] = state["history"][-20:]
        state["score"] = score
        state["level"] = level
        state["reports"] += 1
        state["events"] += 1
        out.append({
            "score": score,
            "level": level,
            "dd_penalty": _r(dd_penalty, 4),
            "return_bonus": _r(return_bonus, 4),
            "net_return": net_return,
            "max_drawdown": mdd,
            "as_of": _r(ts),
        })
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


def _health_emitted_payloads(graph):
    """被测输出流忠实提取：健康体原发 perf.health_report（生产者＝本体
    且 stream=perf.health_report；剔除 G6 复排件 stream=
    perf.health_report.delay——复排新事件 id 同 kind 同载荷同生产者）。"""
    return [
        dict(record["envelope"]["payload"])
        for record in graph.events_of_body(BODY_ID, "perf.health_report")
        if record["stream"] == "perf.health_report"
    ]


def test_dsl_instance_and_wiring(full_graph):
    """【strategy_health_monitor｜用例｜合｜R-F04-211】DSL 实例与装配
    （工厂无参数无校验——拒绝面不存在）；7 键初态与 stats() 6 键口径；G6 破环接线（perf.health_report
    唯一消费者 perf.health.delay1，复排流回环
    metrics.performance）。"""
    node = _node()
    assert node == {
        "id": "perf.health",
        "type": NODE_TYPE,
        "label": "策略健康度",
        "role": "operator",
        "subscribe": ["metrics.report"],
        "produce": ["perf.health_report"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, StrategyHealthMonitorBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.report"]
    assert body.produce == ["perf.health_report"]
    assert body.out_kinds == ["perf.health_report"]
    assert body.state == dict(INITIAL_STATE)
    assert body.stats() == {
        "score": 100.0,
        "level": "healthy",
        "reports": 0,
        "history": [],
        "events": 0,
        "passed": 0,
    }

    assert full_graph.engine.subscription_table["metrics.report"] == (
        METRICS_REPORT_CONSUMER_ORDER
    )
    decl = next(
        s for s in BUSINESS_DSL["streams"] if s["name"] == "perf.health_report"
    )
    assert decl == {
        "name": "perf.health_report",
        "schema": ["perf.health_report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }
    # G6 破环接线（任务 10）：perf.health_report 唯一消费者为延迟体；
    # 复排流回环 performance
    assert full_graph.engine.subscription_table["perf.health_report"] == [
        "perf.health.delay1"
    ]
    assert full_graph.engine.subscription_table["perf.health_report.delay"] == [
        "metrics.performance"
    ]
    delay_node = next(
        node for node in BUSINESS_DSL["bodies"]
        if node.get("id") == "perf.health.delay1"
    )
    assert delay_node == {
        "id": "perf.health.delay1",
        "type": "delay",
        "label": "环延迟",
        "subscribe": ["perf.health_report"],
        "produce": ["perf.health_report.delay"],
        "params": {"frames": 1},
    }
    delay_decl = next(
        item for item in BUSINESS_DSL["streams"]
        if item["name"] == "perf.health_report.delay"
    )
    assert delay_decl == {
        "name": "perf.health_report.delay",
        "schema": ["perf.health_report"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_scores_full_audit(full_graph):
    """【strategy_health_monitor｜用例｜合｜R-F04-211】40 帧自然流 10 份
    健康报告：状态＝内联镜像＝探针独立标定逐位（评分全 healthy
    99.64-100）；载荷 10 件逐位；history 10 分全量；G6 链 trace 19 条（10 原发
    ＋9 复排）、健康度落地 8 条（99.68 healthy）。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    reports = _processed_reports(full_graph)
    assert len(reports) == 10
    mirror_state, mirror_out = _mirror_health(reports)
    assert body.state == mirror_state
    # 探针独立标定（b11-probe2-out.txt L121 状态逐位）
    assert body.state == {
        "score": 99.71,
        "level": "healthy",
        "history": [100.0, 99.64, 99.71, 99.64, 99.73, 99.68, 99.73,
                    99.68, 99.66, 99.71],
        "reports": 10,
        "events": 10,
        "passed": 10,
    }
    assert body.stats() == {
        "score": 99.71,
        "level": "healthy",
        "reports": 10,
        "history": [100.0, 99.64, 99.71, 99.64, 99.73, 99.68, 99.73,
                    99.68, 99.66, 99.71],
        "events": 10,
        "passed": 10,
    }
    payloads = _health_emitted_payloads(full_graph)
    assert payloads == mirror_out
    assert payloads == PROBE_NATURAL_RECORDS  # 探针十记录逐位
    assert full_graph.pushed("perf.health_report") == 10
    # G6 破环后 perf.health_report 有消费者（perf.health.delay1）：
    # 原发 10 件全数投递延迟体（processed），无滞留无背压
    stats = full_graph.stream_stats("perf.health_report")
    assert stats["depth"] == 0
    assert stats["backpressure"] == 0
    # kind 全量 trace 19 条（任务 10 探针 health_report_trace=19）＝
    # 健康体原发 10 ＋延迟体复排 9（新事件 id 同载荷同生产者，stream=
    # perf.health_report.delay）
    records = full_graph.trace_events("perf.health_report")
    assert len(records) == 19
    emitted = [r for r in records if r["stream"] == "perf.health_report"]
    assert len(emitted) == 10
    assert all(r["status"] == "processed" for r in emitted)
    assert all(r["bodies"] == ["perf.health.delay1"] for r in emitted)
    # G6 复排件：8 件落回 performance（止于 hr8）、hr9 f41 途中
    # queued、hr10 滞留延迟缓冲（未复排）
    rere = [
        r for r in records if r["stream"] == "perf.health_report.delay"
    ]
    assert len(rere) == 9
    landed = [r for r in rere if r["status"] == "processed"]
    assert len(landed) == 8
    assert all(r["bodies"] == ["metrics.performance"] for r in landed)
    in_flight = [r for r in rere if r["status"] == "queued"]
    assert len(in_flight) == 1
    assert in_flight[0]["bodies"] == []
    # 落地序列＝performance.health_history 的 8 条（跨体交叉验证；
    # 探针 natural40.chain 逐位）
    assert [r["envelope"]["payload"]["score"] for r in landed] == [
        100.0, 99.64, 99.71, 99.64, 99.73, 99.68, 99.73, 99.68,
    ]
    perf_body = full_graph.body("metrics.performance")
    assert perf_body.state["health_score"] == 99.68
    assert perf_body.state["health_level"] == "healthy"
    assert [entry["score"] for entry in perf_body.state["health_history"]] == [
        100.0, 99.64, 99.71, 99.64, 99.73, 99.68, 99.73, 99.68,
    ]


def test_injected_score_formula_all_levels(full_graph):
    """【strategy_health_monitor｜用例｜正｜R-F04-211】注入评分公式全分档：
    罚分 60 封顶（|mdd|×400）、加分 ±20 钳制、评分 100 钳制、70/40 分界
    等值边界（critical→warning→healthy）；4dp 舍入与原样透传；G6 复排落地跨体交叉验证（hr1/hr2 经延迟
    环落回 performance）。"""
    full_graph.run(8)
    body = full_graph.body(BODY_ID)

    # f9：双封顶 critical（罚分 60 封顶＋加分 −20 钳制→评分 20）
    critical = {"max_drawdown": -0.3, "net_return": -0.5}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", critical, ts=9.6)
    full_graph.run(1)
    assert body.state["score"] == 20.0
    assert body.state["level"] == "critical"

    # f10：warning（40 ≤ 65 < 70）
    warning = {"max_drawdown": -0.1, "net_return": 0.05}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", warning, ts=10.8)
    full_graph.run(1)
    assert body.state["score"] == 65.0
    assert body.state["level"] == "warning"

    # f11：70 等值边界→healthy
    boundary_healthy = {"max_drawdown": -0.075, "net_return": 0.0}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", boundary_healthy, ts=12.0)
    full_graph.run(1)
    assert body.state["score"] == 70.0
    assert body.state["level"] == "healthy"

    # f12：40 等值边界→warning
    boundary_warning = {"max_drawdown": -0.1, "net_return": -0.6}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", boundary_warning, ts=13.2)
    full_graph.run(1)
    assert body.state["score"] == 40.0
    assert body.state["level"] == "warning"

    # f13：评分 100 钳制（加分 +20 封顶→120→100）
    clamp_high = {"max_drawdown": 0.0, "net_return": 0.5}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", clamp_high, ts=14.4)
    full_graph.run(1)
    assert body.state["score"] == 100.0
    assert body.state["level"] == "healthy"

    # 全量镜像第二源（状态与 5 件载荷逐位）
    reports = [
        (critical, 9.6), (warning, 10.8), (boundary_healthy, 12.0),
        (boundary_warning, 13.2), (clamp_high, 14.4),
    ]
    mirror_state, mirror_out = _mirror_health(reports)
    assert body.state == mirror_state
    assert _health_emitted_payloads(full_graph) == mirror_out
    # 分档载荷抽查：4dp 舍入与原样透传
    assert mirror_out[0] == {
        "score": 20.0, "level": "critical", "dd_penalty": 60.0,
        "return_bonus": -20.0, "net_return": -0.5,
        "max_drawdown": -0.3, "as_of": 9.6,
    }
    assert mirror_out[2] == {
        "score": 70.0, "level": "healthy", "dd_penalty": 30.0,
        "return_bonus": 0.0, "net_return": 0.0,
        "max_drawdown": -0.075, "as_of": 12.0,
    }
    assert body.state["reports"] == 5
    assert body.stats()["history"] == [20.0, 65.0, 70.0, 40.0, 100.0]
    # G6 复排落地跨体交叉验证（任务 10）：hr1/hr2 经延迟环落回
    # performance——健康度随卡记录（hr3 f14 越窗未及）
    perf_body = full_graph.body("metrics.performance")
    assert perf_body.state["health_history"] == [
        {"score": 20.0, "level": "critical", "as_of": 9.6},
        {"score": 65.0, "level": "warning", "as_of": 10.8},
    ]
    assert perf_body.state["health_score"] == 65.0
    assert perf_body.state["health_level"] == "warning"


def test_history_cap_20(full_graph):
    """【strategy_health_monitor｜用例｜正｜R-F04-211】25 报告变分值注入：
    history 封顶 20 保留末 20 条（首条＝第 6 份 97.6，末条＝第 25 份
    90.0）；状态＝镜像逐位。"""
    full_graph.run(8)
    reports = []
    for i in range(1, 26):
        payload = {"max_drawdown": -0.001 * i, "net_return": 0.0}
        reports.append((payload, 9.6))
        full_graph.submit("metrics.report", "Evt", "metrics.report",
                          "metrics.performance", payload, ts=9.6)
    full_graph.run(1)  # f9：单帧 25 报告
    body = full_graph.body(BODY_ID)
    mirror_state, mirror_out = _mirror_health(reports)
    assert body.state == mirror_state
    assert len(body.state["history"]) == 20  # 封顶
    # 末 20 条留痕：i=6..25 → 评分 97.6..90.0（每份 −0.4）
    assert body.state["history"][0] == 97.6
    assert body.state["history"][-1] == 90.0
    assert body.state["history"] == [
        round(100.0 - 0.4 * i, 2) for i in range(6, 26)
    ]
    assert body.state["reports"] == 25
    assert full_graph.payloads("perf.health_report") == mirror_out
    assert len(mirror_out) == 25
    # perf.health_report 容量 32：25 ≤ 32 无背压
    stats = full_graph.stream_stats("perf.health_report")
    assert stats["depth"] == 25
    assert stats["backpressure"] == 0
    assert stats["pushed"] == 25
    assert body.stats()["history"] == body.state["history"]


def test_determinism_replay(full_graph, make_graph):
    """【strategy_health_monitor｜用例｜合｜R-F01-071 复跑等价泛化】40 帧
    复跑全状态 sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
