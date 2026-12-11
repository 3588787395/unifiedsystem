# -*- coding: utf-8 -*-
"""metrics_report（绩效报告）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json L8003-8015；docs/
design-spec.md 唯一依据）：空——无专属 R（per-type-template.md §7
L92 十二类型之一），溯源走 r_general 泛化池：GR-DOMAIN-metrics
（＋GR-CONTAINER——metrics.report role=container 仅注记）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/
  273/274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、
  R-F08-044）；GR-CONTAINER（DSL role=container 编译不折叠——
  config/graph.py L3162 工厂恒实例化＋L3168-3172 仅 "container" 键
  才 annotate，role 纯标注，普通体实例，b07 risk_drawdown 判例同）。

§1 真实配置：BUSINESS_DSL 节点 metrics.report（config/business_graph.py
    L1903-1910：role container、subscribe [metrics.report]、produce []、
    无 params）经 TYPE_FACTORIES 实例化 MetricsReportBody（bodies/
    business.py L9334-9371）。
§2 全系统上下文：full_graph（95 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：绩效体 11 报告（10 processed＋1
    queued）→ 5 消费者共享；本体内 reports=10、last=末份报告
    （R10，as_of 38.4）。
§3 功能面：DSL 实例与 2 键初态、40 帧自然流末份汇总全量第二源
    （last 9 键逐位＝内联镜像＝探针独立标定）、注入全键载荷的逐字段
    舍入分档（equity/turnover 6dp、net_return/max_drawdown 8dp、
    sharpe/sortino/var/cvar 6dp、points int）与缺键缺省、自订阅
    无环行为证明（produce []——11 件记录全出自绩效体节奏、reports
    不自增）、stats() 口径、确定性复跑。

第二源纪律：期望值由本文件内联重实现（MetricsReportBody._run 镜像：
    last={equity _round6, net_return _round8, max_drawdown _round8,
    sharpe _round6, sortino _round6, var_95 _round6, cvar_95 _round6,
    turnover _round6, points int}——缺键缺省 0.0/0）独立复算；镜像
    喂入取自 trace 的 10 件 processed metrics.report 载荷（被测输入
    流的忠实提取，非实现内值）；探针 2（task4/b11_probe2.py；输出
    b11-probe2-out.txt L120 逐位）独立标定双方吻合；绝不 import 被
    测实现求期望。
"""

import pytest

from bodies.business import MetricsReportBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "metrics.report"
NODE_TYPE = "metrics_report"

INITIAL_STATE = {"reports": 0, "last": {}}

METRICS_REPORT_CONSUMER_ORDER = [
    "perf.attribution", "perf.monitor", "perf.health", "perf.exporter",
    "metrics.report",
]


def _node():
    for node in BUSINESS_DSL["bodies"]:
        if node.get("id") == BODY_ID:
            return node
    raise AssertionError("DSL 缺少节点: %s" % BODY_ID)


def _r(value, digits=6):
    return round(float(value), int(digits))


def _mirror_last(payload):
    """第二源：逐位镜像 MetricsReportBody._run 的 last 变换
    （bodies/business.py L9352-9363）。"""
    return {
        "equity": _r(payload.get("equity", 0.0)),
        "net_return": _r(payload.get("net_return", 0.0), 8),
        "max_drawdown": _r(payload.get("max_drawdown", 0.0), 8),
        "sharpe": _r(payload.get("sharpe", 0.0)),
        "sortino": _r(payload.get("sortino", 0.0)),
        "var_95": _r(payload.get("var_95", 0.0)),
        "cvar_95": _r(payload.get("cvar_95", 0.0)),
        "turnover": _r(payload.get("turnover", 0.0)),
        "points": int(payload.get("points", 0) or 0),
    }


def _processed_reports(graph):
    """被测输入流忠实提取：本 body 实收的 10 件 processed
    metrics.report 载荷（seq 序）。"""
    return [
        record["envelope"]["payload"]
        for record in graph.trace_events("metrics.report")
        if record["status"] == "processed"
    ]


def test_dsl_instance_and_wiring(full_graph):
    """【metrics_report｜用例｜合｜GR-DOMAIN-metrics】DSL 实例（6 键、无
    params、produce []）与装配；自订阅共享流而零产出。"""
    node = _node()
    assert node == {
        "id": "metrics.report",
        "type": NODE_TYPE,
        "label": "绩效报告",
        "role": "container",
        "subscribe": ["metrics.report"],
        "produce": [],
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, MetricsReportBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.report"]
    assert body.produce == []
    assert body.out_kinds == []
    assert body.state == dict(INITIAL_STATE)
    assert body.stats() == {"reports": 0, "last": {}}

    assert full_graph.engine.subscription_table["metrics.report"] == (
        METRICS_REPORT_CONSUMER_ORDER
    )
    # 5 消费者集合口径
    assert set(
        full_graph.engine.subscription_table["metrics.report"]
    ) == {"perf.attribution", "perf.monitor", "perf.health",
          "perf.exporter", "metrics.report"}


def test_natural_flow_last_report_second_source(full_graph):
    """【metrics_report｜用例｜合｜GR-DOMAIN-metrics】40 帧自然流：reports=10、
    last=R10 逐位＝内联镜像＝探针独立标定；第 11 份 queued 未处理
    （f41 不运行）不计入 reports。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    reports = _processed_reports(full_graph)
    assert len(reports) == 10
    assert body.state["reports"] == 10
    assert body.state["last"] == _mirror_last(reports[-1])
    # 探针独立标定（b11-probe2-out.txt L120 逐位）
    assert body.state == {
        "reports": 10,
        "last": {
            "equity": 999944.897103,
            "net_return": -5.51e-05,
            "max_drawdown": -0.00071318,
            "sharpe": -0.009321,
            "sortino": -0.013633,
            "var_95": 0.000713,
            "cvar_95": 0.000713,
            "turnover": 1060.575544,
            "points": 11,
        },
    }
    assert body.stats() == body.state
    # 11 件记录：10 processed + R11 queued（f41 不运行）
    records = full_graph.trace_events("metrics.report")
    assert len(records) == 11
    assert sum(1 for r in records if r["status"] == "processed") == 10
    queued = [r for r in records if r["status"] == "queued"]
    assert len(queued) == 1
    assert queued[0]["bodies"] == []
    assert full_graph.pushed("metrics.report") == 11


def test_injected_rounding_levels_and_missing_keys(full_graph):
    """【metrics_report｜用例｜正｜GR-DOMAIN-metrics】注入全键载荷：逐字段舍入
    分档（equity/turnover/sharpe/sortino/var/cvar 6dp、net_return/
    max_drawdown 8dp、points int）；再注入缺键载荷——缺省 0.0/0 且
    last 整体覆盖。"""
    full_graph.run(8)
    full_payload = {
        "equity": 1234567.891234,
        "net_return": 0.012345678,
        "max_drawdown": -0.023456789,
        "sharpe": 1.2345678,
        "sortino": 2.3456789,
        "var_95": 0.00345678,
        "cvar_95": 0.00456789,
        "turnover": 9876.543219,
        "points": 42,
    }
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", full_payload, ts=9.6)
    full_graph.run(1)  # f9
    body = full_graph.body(BODY_ID)
    assert body.state["reports"] == 1  # 前 8 帧自然报告未到（R1 在 f27+）
    assert body.state["last"] == {
        "equity": 1234567.891234,
        "net_return": 0.01234568,
        "max_drawdown": -0.02345679,
        "sharpe": 1.234568,
        "sortino": 2.345679,
        "var_95": 0.003457,
        "cvar_95": 0.004568,
        "turnover": 9876.543219,
        "points": 42,
    }
    # 缺键：equity 覆盖，其余缺省 0.0/0
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", {"equity": 999.0}, ts=10.8)
    full_graph.run(1)  # f10
    assert body.state["reports"] == 2
    assert body.state["last"] == {
        "equity": 999.0,
        "net_return": 0.0,
        "max_drawdown": 0.0,
        "sharpe": 0.0,
        "sortino": 0.0,
        "var_95": 0.0,
        "cvar_95": 0.0,
        "turnover": 0.0,
        "points": 0,
    }
    assert body.stats()["reports"] == 2


def test_no_self_emission_behavior(full_graph):
    """【metrics_report｜用例｜反｜GR-DOMAIN-metrics】自订阅无环行为证明：
    produce []（工厂 out_kinds []）——自然流 11 件记录全出自绩效体
    节奏（R1..R11），reports 与记录数不自增殖；每份 processed 记录
    恰投 5 消费者。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    records = full_graph.trace_events("metrics.report")
    # 无自产出：40 帧仅绩效节奏 11 件（10+1），无第 12 件
    assert len(records) == 11
    assert [r["seq"] for r in records] == sorted(r["seq"] for r in records)
    # 每份 processed 记录恰好投递 5 消费者（5 共享旁路）
    for record in records:
        if record["status"] == "processed":
            assert record["bodies"] == METRICS_REPORT_CONSUMER_ORDER
    # reports 停在 10（queued R11 未处理不计数）——无自环增殖
    assert body.state["reports"] == 10
    assert body.stats() == body.state


def test_determinism_replay(full_graph, make_graph):
    """【metrics_report｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑
    全状态 sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
