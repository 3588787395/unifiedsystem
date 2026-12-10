# -*- coding: utf-8 -*-
"""attribution_analyzer（归因分析）统一体完整测试——B11 metrics 域。

r_specific（task1/test-plan/type-coverage-map.json；docs/design-spec.md 唯一依据）：
- R-F04-208（Brinson 三效应归因：配置/选股/交互，基准相对分解）。
- §7 泛化池：GR-DOMAIN-metrics（14 R：R-F01-255、R-F02-170/266/271/
  273/274、R-F04-131/207、R-F06-007/022/196/263、R-F07-112、
  R-F08-044）。与 position.attribution（持仓敞口聚合）共锚 R-F04-208
  但域互斥（bodies/business.py L7264-7265 注释）。

§1 真实配置：BUSINESS_DSL 节点 perf.attribution（config/
    business_graph.py L1676-1693：operator、subscribe [metrics.report]、
    produce [perf.attribution]、params portfolio/benchmark 双板块表）
    经 TYPE_FACTORIES 实例化 AttributionAnalyzerBody（bodies/
    business.py L7258-7378）。
§2 全系统上下文：full_graph（94 体，seed=7，真实 Engine/Bus/Trace/
    StateStore/Clock）40 帧自然流：绩效体 11 报告→本体重配三效应
    （metrics.report 5 消费者共享）；perf.attribution 无消费者——
    10 件全 queued。
§3 功能面：DSL 实例与 11 键初态、40 帧自然流 10 次归因全量第二源
    （Brinson 逐板块逐位、并集板块缺省权重 0、raw 累计后 _round6、
    payload 9 键）、变体并集板块＋三效应恒等式（total_effect ==
    portfolio_return − benchmark_return）、工厂 4 类拒绝
    （非对象/空表/缺 weight/负权重）、stats() 口径（7 键）、确定性
    复跑。

第二源纪律：期望值由本文件内联重实现（AttributionAnalyzerBody._run
    镜像：sectors=sorted(并集)、alloc=(wp−wb)rb、sel=wb(rp−rb)、
    inter=(wp−wb)(rp−rb)、缺失板块权重/收益缺省 0.0、totals 累计后
    _round6、rp/rb_total=Σw·r）独立复算；镜像喂入取自 trace 的 10 件
    processed metrics.report ts（被测输入流的忠实提取，非实现内值）；
    探针 2（task4/b11_probe2.py；输出 b11-probe2-out.txt L61-67/L123
    逐位）独立标定双方吻合；绝不 import 被测实现求期望。
"""

import copy

import pytest

from bodies.business import AttributionAnalyzerBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "perf.attribution"
NODE_TYPE = "attribution_analyzer"

PARAMS = {
    "portfolio": {
        "tech": {"weight": 0.6, "return": 0.012},
        "finance": {"weight": 0.4, "return": 0.004},
    },
    "benchmark": {
        "tech": {"weight": 0.5, "return": 0.008},
        "finance": {"weight": 0.5, "return": 0.006},
    },
}

INITIAL_STATE = {
    "portfolio": copy.deepcopy(PARAMS["portfolio"]),
    "benchmark": copy.deepcopy(PARAMS["benchmark"]),
    "allocation": 0.0,
    "selection": 0.0,
    "interaction": 0.0,
    "total_effect": 0.0,
    "runs": 0,
    "events": 0,
    "passed": 0,
}

METRICS_REPORT_CONSUMERS = {
    "metrics.report", "perf.attribution", "perf.exporter", "perf.health",
    "perf.monitor",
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


def _mirror_attribution(portfolio, benchmark, ts_list):
    """第二源：逐位镜像 AttributionAnalyzerBody._run
    （bodies/business.py L7303-7367）。ts_list: 逐次归因的报告事件 ts。"""
    state = {
        "portfolio": copy.deepcopy(portfolio),
        "benchmark": copy.deepcopy(benchmark),
        "allocation": 0.0, "selection": 0.0, "interaction": 0.0,
        "total_effect": 0.0, "runs": 0, "events": 0, "passed": 0,
    }
    out = []
    for ts in ts_list:
        sectors = sorted(set(portfolio) | set(benchmark))
        allocation = selection = interaction = rp_total = rb_total = 0.0
        by_sector = {}
        for sector in sectors:
            p_entry = portfolio.get(sector) or {}
            b_entry = benchmark.get(sector) or {}
            wp = float(p_entry.get("weight", 0.0))
            rp = float(p_entry.get("return", 0.0))
            wb = float(b_entry.get("weight", 0.0))
            rb = float(b_entry.get("return", 0.0))
            alloc = (wp - wb) * rb
            sel = wb * (rp - rb)
            inter = (wp - wb) * (rp - rb)
            allocation += alloc
            selection += sel
            interaction += inter
            rp_total += wp * rp
            rb_total += wb * rb
            by_sector[sector] = {
                "allocation": _r(alloc),
                "selection": _r(sel),
                "interaction": _r(inter),
                "portfolio_weight": wp,
                "benchmark_weight": wb,
            }
        total_effect = allocation + selection + interaction
        state["allocation"] = _r(allocation)
        state["selection"] = _r(selection)
        state["interaction"] = _r(interaction)
        state["total_effect"] = _r(total_effect)
        state["runs"] += 1
        state["events"] += 1
        out.append({
            "allocation": _r(allocation),
            "selection": _r(selection),
            "interaction": _r(interaction),
            "total_effect": _r(total_effect),
            "portfolio_return": _r(rp_total),
            "benchmark_return": _r(rb_total),
            "by_sector": by_sector,
            "as_of": _r(ts),
        })
        state["passed"] += 1
    return state, out


def _processed_report_ts(graph):
    """被测输入流忠实提取：perf.attribution 实收的 10 件 processed
    metrics.report 事件 ts（seq 序）。"""
    return [
        record["envelope"]["ts"]
        for record in graph.trace_events("metrics.report")
        if record["status"] == "processed"
    ]


def test_dsl_instance_and_wiring(full_graph):
    """【attribution_analyzer｜用例｜合｜R-F04-208】DSL 实例、双板块表
    11 键初态与装配（metrics.report 5 消费者共享订阅）。"""
    node = _node()
    assert node == {
        "id": "perf.attribution",
        "type": NODE_TYPE,
        "label": "归因分析",
        "role": "operator",
        "subscribe": ["metrics.report"],
        "produce": ["perf.attribution"],
        "params": copy.deepcopy(PARAMS),
    }
    body = full_graph.body(BODY_ID)
    assert isinstance(body, AttributionAnalyzerBody)
    assert body.id == BODY_ID
    assert body.subscribe == ["metrics.report"]
    assert body.produce == ["perf.attribution"]
    assert body.portfolio == PARAMS["portfolio"]
    assert body.benchmark == PARAMS["benchmark"]
    assert body.state == dict(INITIAL_STATE)

    assert full_graph.engine.subscription_table["metrics.report"] == (
        METRICS_REPORT_CONSUMER_ORDER
    )
    assert set(
        full_graph.engine.subscription_table["metrics.report"]
    ) == METRICS_REPORT_CONSUMERS
    decl = next(
        s for s in BUSINESS_DSL["streams"] if s["name"] == "perf.attribution"
    )
    assert decl == {
        "name": "perf.attribution",
        "schema": ["perf.attribution"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 32,
    }


def test_natural_flow_ten_runs_second_source(full_graph):
    """【attribution_analyzer｜用例｜合｜R-F04-208】40 帧自然流 10 次归因
    全量第二源：状态、10 perf.attribution 载荷逐位＝内联镜像＝探针独立
    标定；perf.attribution 无消费者——10 件全 queued；stats() 7 键。"""
    full_graph.run(40)
    body = full_graph.body(BODY_ID)
    ts_list = _processed_report_ts(full_graph)
    assert len(ts_list) == 10
    mirror_state, mirror_out = _mirror_attribution(
        PARAMS["portfolio"], PARAMS["benchmark"], ts_list
    )
    assert body.state == mirror_state
    assert body.state == {
        "portfolio": copy.deepcopy(PARAMS["portfolio"]),
        "benchmark": copy.deepcopy(PARAMS["benchmark"]),
        "allocation": 0.0002,
        "selection": 0.001,
        "interaction": 0.0006,
        "total_effect": 0.0018,
        "runs": 10,
        "events": 10,
        "passed": 10,
    }
    payloads = full_graph.payloads("perf.attribution")
    assert payloads == mirror_out
    assert len(payloads) == 10
    # 探针独立标定（b11-probe2-out.txt L60/L67 逐位——as_of 序首尾）
    assert payloads[0] == {
        "allocation": 0.0002, "selection": 0.001, "interaction": 0.0006,
        "total_effect": 0.0018, "portfolio_return": 0.0088,
        "benchmark_return": 0.007,
        "by_sector": {
            "finance": {
                "allocation": -0.0006, "selection": -0.001,
                "interaction": 0.0002, "portfolio_weight": 0.4,
                "benchmark_weight": 0.5,
            },
            "tech": {
                "allocation": 0.0008, "selection": 0.002,
                "interaction": 0.0004, "portfolio_weight": 0.6,
                "benchmark_weight": 0.5,
            },
        },
        "as_of": 26.4,
    }
    assert payloads[-1]["as_of"] == 38.4
    assert payloads[-1]["total_effect"] == 0.0018
    assert body.stats() == {
        "allocation": 0.0002,
        "selection": 0.001,
        "interaction": 0.0006,
        "total_effect": 0.0018,
        "runs": 10,
        "events": 10,
        "passed": 10,
    }
    # perf.attribution 无消费者：10 件全 queued、bodies 恒空
    records = full_graph.trace_events("perf.attribution")
    assert len(records) == 10
    assert all(record["status"] == "queued" for record in records)
    assert all(record["bodies"] == [] for record in records)
    assert full_graph.pushed("perf.attribution") == 10


def test_variant_union_sector_and_identity_invariant(make_graph):
    """【attribution_analyzer｜用例｜正｜R-F04-208】变体：benchmark 含
    portfolio 缺失板块 energy（并集缺省 wp=0）；Brinson 恒等式
    total_effect == portfolio_return − benchmark_return（1e-9 内，
    b11-probe2-out.txt L61 口径独立手算交验）。"""
    variant_params = {
        "portfolio": {"tech": {"weight": 0.6, "return": 0.012}},
        "benchmark": {
            "tech": {"weight": 0.5, "return": 0.008},
            "energy": {"weight": 0.5, "return": 0.02},
        },
    }
    dsl = dsl_variant(
        BODY_ID, params=copy.deepcopy(variant_params), replace_params=True
    )
    graph = make_graph(dsl=dsl)
    graph.run(40)
    body = graph.body(BODY_ID)
    ts_list = _processed_report_ts(graph)
    assert len(ts_list) == 10
    mirror_state, mirror_out = _mirror_attribution(
        variant_params["portfolio"], variant_params["benchmark"], ts_list
    )
    assert body.state == mirror_state
    assert body.state["allocation"] == -0.0092
    assert body.state["selection"] == -0.008
    assert body.state["interaction"] == 0.0104
    assert body.state["total_effect"] == -0.0068
    payloads = graph.payloads("perf.attribution")
    assert payloads == mirror_out
    for payload in payloads:
        # 恒等式（raw 累计后 _round6 的舍入界内）
        assert abs(
            payload["total_effect"]
            - (payload["portfolio_return"] - payload["benchmark_return"])
        ) < 1e-9
        assert payload["portfolio_return"] == 0.0072
        assert payload["benchmark_return"] == 0.014
        # 并集板块 energy：portfolio 缺失 → 权重缺省 0.0
        assert payload["by_sector"]["energy"] == {
            "allocation": -0.01, "selection": -0.01, "interaction": 0.01,
            "portfolio_weight": 0.0, "benchmark_weight": 0.5,
        }
        assert payload["by_sector"]["tech"] == {
            "allocation": 0.0008, "selection": 0.002,
            "interaction": 0.0004, "portfolio_weight": 0.6,
            "benchmark_weight": 0.5,
        }
    assert body.stats()["runs"] == 10


def test_factory_rejections(make_graph):
    """【attribution_analyzer｜用例｜反｜R-F04-208】工厂拒绝四类
    （config/graph.py L2346-2361 包装 bodies/business.py L7272-7280
    ValueError）：非对象、空表、缺 weight/return、负权重。"""
    # 1) portfolio/benchmark 非对象（params 空 → None 非 dict）
    dsl = dsl_variant(BODY_ID, params={}, replace_params=True)
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "portfolio/benchmark 必须是对象: perf.attribution" in str(ei.value)

    # 2) 双空表
    dsl = dsl_variant(
        BODY_ID, params={"portfolio": {}, "benchmark": {}},
        replace_params=True,
    )
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "归因分析 perf.attribution 配置非法: 组合与基准板块表都不能为空" in (
        str(ei.value)
    )

    # 3) 条目缺 return
    dsl = dsl_variant(
        BODY_ID,
        params={
            "portfolio": {"tech": {"weight": 0.6}},
            "benchmark": PARAMS["benchmark"],
        },
        replace_params=True,
    )
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "归因分析 perf.attribution 配置非法: portfolio 板块条目须含 weight/return: 'tech'" in (
        str(ei.value)
    )

    # 4) 负权重
    dsl = dsl_variant(
        BODY_ID,
        params={
            "portfolio": {"tech": {"weight": -0.6, "return": 0.012}},
            "benchmark": PARAMS["benchmark"],
        },
        replace_params=True,
    )
    with pytest.raises(ConfigError) as ei:
        make_graph(dsl=dsl)
    assert "归因分析 perf.attribution 配置非法: portfolio 板块权重不能为负: 'tech'" in (
        str(ei.value)
    )


def test_determinism_replay(full_graph, make_graph):
    """【attribution_analyzer｜用例｜合｜R-F01-071 复跑等价泛化】40 帧复跑
    全状态 sha256 摘要等价（GR-DOMAIN-metrics 泛化池）。"""
    full_graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == full_graph.digest()
