# -*- coding: utf-8 -*-
"""metrics_exporter（指标导出）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-213（内部绩效指标注册表转 Prometheus gauge 文本导出）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/
  273/274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、
  R-F08-044）。

§1 真实配置：BUSINESS_DSL 节点 perf.exporter（config/business_graph.py
    L1721-1729：operator、subscribe [metrics.report]、produce
    [perf.export]、params {}）经 TYPE_FACTORIES 实例化
    MetricsExporterBody（bodies/business.py L7676-7744）。
§2 全系统上下文：full_graph（94 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：绩效体 11 报告（10 processed＋1
    queued）→ 5 消费者旁路共享（该流零改动）→ 10 份 21 行 gauge 文本
    块；perf.export 无消费者——10 件全 queued。
§3 功能面：DSL 实例与 4 键初态（registry LIST）与 stats() 口径分叉
    （registry INT）、METRICS 七元组契约、40 帧自然流 10 份导出全量
    第二源（首份 21 行全文逐位＝探针）、注入缺键/None 值缺省 0.0、
    确定性复跑。

第二源纪律：期望值由本文件内联重实现（MetricsExporterBody._run 镜像：
    每 metric 三行 "# HELP/TYPE dsh_%s gauge"＋"%s %r"、value=
    float(payload.get(name, 0.0) or 0.0)——缺键与 None 均落 0.0、
    text=\\n.join、payload {format prometheus, text, metrics
    len(registry), as_of _round(ts)}）独立复算；镜像喂入取自 trace
    的 10 件 processed metrics.report 载荷（被测输入流的忠实提取，
    非实现内值）；探针 2（task4/b11_probe2.py；输出
    b11-probe2-out.txt L86-111 逐位）独立标定双方吻合；绝不 import
    被测实现求期望。
"""

import pytest

from bodies.business import MetricsExporterBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

BODY_ID = "perf.exporter"
NODE_TYPE = "metrics_exporter"

# 七元组契约（内联第二源；wiring 用例钉 MetricsExporterBody.METRICS 等价）
_METRICS = (
    "equity", "net_return", "max_drawdown", "sharpe", "sortino",
    "var_95", "cvar_95",
)

INITIAL_STATE = {
    "registry": list(_METRICS),
    "exports": 0,
    "events": 0,
    "passed": 0,
}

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


def _mirror_export(reports):
    """第二源：逐位镜像 MetricsExporterBody._run
    （bodies/business.py L7702-7736）。reports: [(payload, ts)] 输入序。"""
    out = []
    for payload, ts in reports:
        lines = []
        for name in _METRICS:
            value = float(payload.get(name, 0.0) or 0.0)
            metric = "dsh_" + name
            lines.append("# HELP %s %s gauge" % (metric, name))
            lines.append("# TYPE %s gauge" % metric)
            lines.append("%s %r" % (metric, value))
        out.append({
            "format": "prometheus",
            "text": "\n".join(lines),
            "metrics": len(_METRICS),
            "as_of": _r(ts),
        })
    return out


def _processed_reports(graph):
    """被测输入流忠实提取：exporter 实收的 10 件 processed
    metrics.report（seq 序，(payload, ts)）。"""
    return [
        (record["envelope"]["payload"], record["envelope"]["ts"])
        for record in graph.trace_events("metrics.report")
        if record["status"] == "processed"
    ]


def test_dsl_instance_and_wiring(full_graph):
    """【metrics_exporter｜用例｜合｜R-F04-213】DSL 实例、七元组契约与
    装配；state.registry LIST 与 stats().registry INT 口径分叉钉版。"""
    node = _node()
    assert node == {
        "id": "perf.exporter",
        "type": NODE_TYPE,
        "label": "指标导出",
        "role": "operator",
        "subscribe": ["metrics.report"],
        "produce": ["perf.export"],
        "params": {},
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, MetricsExporterBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.report"]
    assert body.produce == ["perf.export"]
    assert body.METRICS == _METRICS
    assert body.state == dict(INITIAL_STATE)
    # 口径分叉：state 为 LIST，stats() 为 INT 长度
    assert isinstance(body.state["registry"], list)
    assert body.stats() == {
        "registry": 7,
        "exports": 0,
        "events": 0,
        "passed": 0,
    }

    assert full_graph.engine.subscription_table["metrics.report"] == (
        METRICS_REPORT_CONSUMER_ORDER
    )
    decl = next(s for s in BUSINESS_DSL["streams"] if s["name"] == "perf.export")
    assert decl == {
        "name": "perf.export",
        "schema": ["perf.export"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_ten_exports_second_source(full_graph):
    """【metrics_exporter｜用例｜合｜R-F04-213】40 帧自然流 10 份导出全量
    第二源：状态、10 perf.export 载荷逐位＝内联镜像＝探针独立标定
    （首份 21 行全文逐位）；perf.export 无消费者——10 件全 queued。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    reports = _processed_reports(full_graph)
    assert len(reports) == 10
    mirror_out = _mirror_export(reports)
    assert body.state == {
        "registry": list(_METRICS),
        "exports": 10,
        "events": 10,
        "passed": 10,
    }
    payloads = full_graph.payloads("perf.export")
    assert payloads == mirror_out
    assert len(payloads) == 10
    # 探针独立标定（b11-probe2-out.txt L88-110 逐位——首份全文）
    assert payloads[0]["format"] == "prometheus"
    assert payloads[0]["metrics"] == 7
    assert payloads[0]["as_of"] == 26.4
    assert payloads[0]["text"] == "\n".join([
        "# HELP dsh_equity equity gauge",
        "# TYPE dsh_equity gauge",
        "dsh_equity 999999.681827",
        "# HELP dsh_net_return net_return gauge",
        "# TYPE dsh_net_return gauge",
        "dsh_net_return -3.2e-07",
        "# HELP dsh_max_drawdown max_drawdown gauge",
        "# TYPE dsh_max_drawdown gauge",
        "dsh_max_drawdown -3.2e-07",
        "# HELP dsh_sharpe sharpe gauge",
        "# TYPE dsh_sharpe gauge",
        "dsh_sharpe 0.0",
        "# HELP dsh_sortino sortino gauge",
        "# TYPE dsh_sortino gauge",
        "dsh_sortino 0.0",
        "# HELP dsh_var_95 var_95 gauge",
        "# TYPE dsh_var_95 gauge",
        "dsh_var_95 0.0",
        "# HELP dsh_cvar_95 cvar_95 gauge",
        "# TYPE dsh_cvar_95 gauge",
        "dsh_cvar_95 0.0",
    ])
    assert payloads[-1]["as_of"] == 38.4
    assert body.stats() == {
        "registry": 7,
        "exports": 10,
        "events": 10,
        "passed": 10,
    }
    # perf.export 无消费者：10 件全 queued、bodies 恒空
    records = full_graph.trace_events("perf.export")
    assert len(records) == 10
    assert all(record["status"] == "queued" for record in records)
    assert all(record["bodies"] == [] for record in records)
    assert full_graph.pushed("perf.export") == 10


def test_injected_missing_metrics_default_zero(full_graph):
    """【metrics_exporter｜用例｜正｜R-F04-213】注入缺键：value=
    float(payload.get(name, 0.0) or 0.0)——注册表内缺键落 0.0；注册表
    外键（turnover/points）不渲染；metrics 恒 7。

    E-观察：payload 显式 None 值违反 metrics.report 生产契约
    （PerformanceBody 仅产 float）——共享流上兄弟 MetricsReportBody
    L9357 float(None) 先行 TypeError fail-fast（严格契约），导出体的
    or-0 容忍不可经共享流触达，故以缺键（而非 None）测缺省路径。
    """
    full_graph.run(8)
    payload = {
        "equity": 123.456,
        "turnover": 42.0,  # 注册表外：不渲染
        "points": 99,  # 注册表外：不渲染
    }
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", payload, ts=9.6)
    full_graph.run(1)  # f9：5 消费者旁路，exporter 导出 1 份
    body = full_graph.body(BODY_ID)
    assert body.state["exports"] == 1
    assert body.state["events"] == 1
    assert body.state["passed"] == 1
    expected = _mirror_export([(payload, 9.6)])
    payloads = full_graph.payloads("perf.export")
    assert payloads == expected
    text = payloads[0]["text"]
    lines = text.split("\n")
    assert len(lines) == 21
    assert lines[0] == "# HELP dsh_equity equity gauge"
    assert lines[2] == "dsh_equity 123.456"
    # 缺键 net_return/max_drawdown/sharpe/sortino/var_95/cvar_95 → 0.0
    assert lines[5] == "dsh_net_return 0.0"
    assert lines[8] == "dsh_max_drawdown 0.0"
    assert lines[11] == "dsh_sharpe 0.0"
    assert lines[14] == "dsh_sortino 0.0"
    assert lines[17] == "dsh_var_95 0.0"
    assert lines[20] == "dsh_cvar_95 0.0"
    assert payloads[0]["metrics"] == 7
    assert payloads[0]["as_of"] == 9.6



def test_injected_batch_renders_each_report_separately(full_graph):
    """【metrics_exporter｜用例｜正｜R-F04-213】同帧批内多份报告逐份独立
    渲染（批序=seq 序）；exports/events 计数逐份 +1。"""
    full_graph.run(8)
    first = {"equity": 100.0}
    second = {"equity": 200.0, "net_return": 0.05}
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", first, ts=9.6)
    full_graph.submit("metrics.report", "Evt", "metrics.report",
                      "metrics.performance", second, ts=9.6)
    full_graph.run(1)  # f9：同批两份
    body = full_graph.body(BODY_ID)
    assert body.state["exports"] == 2
    assert body.state["events"] == 2
    assert body.state["passed"] == 2
    payloads = full_graph.payloads("perf.export")
    assert payloads == _mirror_export([(first, 9.6), (second, 9.6)])
    assert payloads[0]["text"].split("\n")[2] == "dsh_equity 100.0"
    assert payloads[1]["text"].split("\n")[2] == "dsh_equity 200.0"
    assert payloads[1]["text"].split("\n")[5] == "dsh_net_return 0.05"
    assert [p["as_of"] for p in payloads] == [9.6, 9.6]


def test_determinism_replay(full_graph, make_graph):
    """【metrics_exporter｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑
    全状态 sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
