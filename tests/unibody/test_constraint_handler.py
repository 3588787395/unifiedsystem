# -*- coding: utf-8 -*-
"""约束处理（ConstraintHandlerBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-155）：「F-PORT-3 约束处理 ConstraintHandler
    输入：原始权重、约束条件
    输出：满足约束的权重
    本层 state：约束配置（单票上限、行业上限、换手率上限）
    用途：优化结果可能违反约束（如单票超过 10%），这里做投影
    或重新优化。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.constraint_handler（type=
constraint_handler，role=operator，params={"max_weight": 0.15}，
subscribe=["portfolio.target"]，produce=["portfolio.constrained"]）；
工厂 _factory_constraint_handler（config/graph.py L1678）以 isinstance 数值
预检＋ValueError 包装构造 ConstraintHandlerBody（bodies/business.py L3883）。

§2 全系统上下文：上游 portfolio.target 由 portfolio.weights 产出（26 帧 6 条：
3 条 Resident 0.2＋3 条 Leaving 0.0）；订阅表 portfolio.target →
[portfolio.constraint_handler, portfolio.rebalance_scheduler,
portfolio.cash_manager, portfolio.target_position, risk.concentration_limit,
risk.industry_limit, risk.stress_test, risk.gate]；本体逐 target 事件把滚动
权重表投影回 (0, 0.15] 后全表逐标的重发 portfolio.constrained（26 帧 15 条）。

§3 功能面：单票截顶 max_weight；截下余量按剩余空间比例重分（原零权不承接、
全表触顶后余量丢弃）；负权 clamp 到 0；每事件全表重投影逐标的产出
（id/weight/original/cap/clipped/as_of 六字段）；events/passed 计数；
配置反例（上限 (0,1] 越界 / 非数值 / 数值字符串拒绝）。

第二源纪律：期望值由独立第二源重算——测试内按 r_specific 重实现
「截顶＋按剩余空间比例重分」投影算法，从 trace 回放 portfolio.target 载荷
后独立算出 15 条 constrained 的精确载荷与 state 终值，不读被测体内部实现
取值；注入用例用受控 (symbol, weight) 序列验证投影分派语义。
"""

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "portfolio.constraint_handler"


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


def _project(weights, cap):
    """第二源投影：逐票截顶，余量按剩余空间比例重分；原零权不承接。"""
    items = {
        symbol: max(0.0, min(float(weight), cap))
        for symbol, weight in weights.items()
    }
    excess = sum(max(0.0, float(weight) - cap) for weight in weights.values())
    while excess > 1e-12:
        headroom = {
            symbol: cap - value
            for symbol, value in items.items()
            if cap - value > 1e-12 and float(weights.get(symbol, 0.0)) > 1e-12
        }
        room_total = sum(headroom.values())
        if room_total <= 1e-12:
            break
        allocated = min(excess, room_total)
        for symbol, room in headroom.items():
            items[symbol] += allocated * (room / room_total)
        excess -= allocated
    return items


def _targets_delivered(graph, body_id=BODY_ID):
    """trace 只读过滤：实际投递给本体的 portfolio.target 记录（按 seq）。"""
    records = graph.trace_events(kind="portfolio.target", status="processed")
    picked = [
        record for record in records
        if body_id in (record.get("bodies") or [])
    ]
    picked.sort(key=lambda item: int(item.get("seq", 0)))
    return picked


def _expected_constrained(target_records, cap):
    """第二源：按投递顺序回放 target，独立重算 constrained 事件流与权重终表。"""
    weights = {}
    expected = []
    for record in target_records:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["envelope"].get("subject"))
        weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
        ts = float(record["envelope"]["ts"])
        weights[symbol] = weight
        projected = _project(weights, cap)
        for name in sorted(projected):
            expected.append(
                (
                    name,
                    {
                        "id": name,
                        "weight": _r(projected[name]),
                        "original": _r(weights.get(name, 0.0)),
                        "cap": _r(cap),
                        "clipped": weights.get(name, 0.0) > cap + 1e-12,
                        "as_of": _r(ts),
                    },
                    ts,
                )
            )
    return expected, weights


def _actual_constrained(graph):
    out = []
    for record in graph.events_of_body(BODY_ID, "portfolio.constrained"):
        out.append(
            (
                record["envelope"]["subject"],
                dict(record["envelope"]["payload"]),
                float(record["envelope"]["ts"]),
            )
        )
    return out


# ---- 测试 ----

def test_wiring(make_graph):
    """【constraint_handler｜DSL 实例与接线｜合｜R-F04-155】

    真实 DSL 节点参数、统一体属性、初始 state 与订阅表必须逐字一致。
    """
    node = _node()
    assert node["id"] == BODY_ID
    assert node["type"] == "constraint_handler"
    assert node["label"] == "约束处理"
    assert node["role"] == "operator"
    assert node["params"] == {"max_weight": 0.15}
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["portfolio.constrained"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["portfolio.constrained"]
    assert body.out_kinds == ["portfolio.constrained"]
    assert body.max_weight == 0.15
    assert body.state == {
        "max_weight": 0.15,
        "weights": {},
        "events": 0,
        "passed": 0,
    }
    table = graph.engine.subscription_table
    assert table["portfolio.target"] == [
        "portfolio.constraint_handler",
        "portfolio.rebalance_scheduler",
        "portfolio.cash_manager",
        "portfolio.target_position",
        "risk.concentration_limit",
        "risk.industry_limit",
        "risk.stress_test",
        "risk.gate",
    ]


def test_natural_projection_second_source(make_graph):
    """【constraint_handler｜自然流第二源重算｜正｜R-F04-155】

    26 帧自然流：6 条 target（3×0.2→截顶 0.15＋3×0.0）经第二源投影算法
    独立重算，必须逐条等于 15 条真实 portfolio.constrained 载荷与 state 终值。
    """
    graph = make_graph()
    graph.run(26)
    targets = _targets_delivered(graph)
    assert len(targets) == 6
    meta = targets[0]["envelope"]["meta"]
    assert meta.get("body") == "portfolio.weights"
    expected, weights = _expected_constrained(targets, 0.15)
    assert len(expected) == 15
    actual = _actual_constrained(graph)
    assert actual == expected

    # 锚点：第一条截顶事件
    first_id, first_payload, _ = expected[0]
    assert first_id == "000001.SZ"
    assert first_payload["weight"] == 0.15
    assert first_payload["original"] == 0.2
    assert first_payload["cap"] == 0.15
    assert first_payload["clipped"] is True
    assert first_payload["as_of"] == 26.4

    body = graph.body(BODY_ID)
    assert body.state["weights"] == weights
    assert body.state["events"] == 6
    batches = {int(r.get("iteration") or 0) for r in targets}
    assert len(batches) == 2
    assert body.state["passed"] == 2
    assert body.stats() == {
        "max_weight": 0.15,
        "symbols": 3,
        "events": 6,
        "passed": 2,
    }


def test_injection_projection_paths(make_graph):
    """【constraint_handler｜注入·投影语义｜正｜R-F04-155】

    受控注入序列验证四条投影路径：越限截顶；未触顶标的按剩余空间承接
    余量；全表触顶后余量丢弃；负权 clamp 到 0 后按清仓语义不承接余量。
    """
    graph = make_graph()
    graph.run(6)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.2})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.B",
                 {"id": "TEST.B", "weight": 0.05})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.C",
                 {"id": "TEST.C", "weight": 0.4})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.D",
                 {"id": "TEST.D", "weight": -0.5})
    graph.run(1)

    actual = _actual_constrained(graph)
    assert [item[0] for item in actual] == [
        "TEST.A",
        "TEST.A", "TEST.B",
        "TEST.A", "TEST.B", "TEST.C",
        "TEST.A", "TEST.B", "TEST.C", "TEST.D",
    ]
    # A 越限截顶；B 未触顶且承接 A 的余量 0.05 → 0.10
    assert actual[0][1]["weight"] == 0.15
    assert actual[0][1]["original"] == 0.2
    assert actual[0][1]["clipped"] is True
    assert actual[2][1]["id"] == "TEST.B"
    assert actual[2][1]["weight"] == 0.1
    assert actual[2][1]["original"] == 0.05
    assert actual[2][1]["clipped"] is False
    # C 越限 0.4→0.15，余量推给 B 直至全表触顶，剩余余量丢弃
    # （按标的排序后 B 在 C 前）
    assert actual[4][1]["id"] == "TEST.B"
    assert actual[4][1]["weight"] == 0.15
    assert actual[4][1]["original"] == 0.05
    assert actual[4][1]["clipped"] is False
    assert actual[5][1]["id"] == "TEST.C"
    assert actual[5][1]["weight"] == 0.15
    assert actual[5][1]["original"] == 0.4
    assert actual[5][1]["clipped"] is True
    # D 负权 clamp 到 0：清仓目标，不承接余量
    assert actual[9][1]["id"] == "TEST.D"
    assert actual[9][1]["weight"] == 0.0
    assert actual[9][1]["original"] == 0.0
    assert actual[9][1]["clipped"] is False

    body = graph.body(BODY_ID)
    assert body.state["weights"] == {
        "TEST.A": 0.2, "TEST.B": 0.05, "TEST.C": 0.4, "TEST.D": 0.0,
    }
    assert body.state["events"] == 4
    assert body.state["passed"] == 4
    assert body.stats() == {
        "max_weight": 0.15,
        "symbols": 4,
        "events": 4,
        "passed": 4,
    }


def test_variant_cap_025_no_clip(make_graph):
    """【constraint_handler｜参数变体 max_weight=0.25｜正｜R-F04-155】

    上限抬高到 0.25 后自然权重 0.2 全部不触顶：投影恒等，clipped 全 False。
    """
    dsl = dsl_variant(BODY_ID, params={"max_weight": 0.25})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected, weights = _expected_constrained(targets, 0.25)
    actual = _actual_constrained(graph)
    assert len(actual) == 15
    assert actual == expected
    assert all(item[1]["clipped"] is False for item in actual)
    assert all(item[1]["weight"] == item[1]["original"] for item in actual)
    body = graph.body(BODY_ID)
    assert body.state["max_weight"] == 0.25
    assert body.state["weights"] == weights
    assert body.stats()["max_weight"] == 0.25


@pytest.mark.parametrize(
    "params,match",
    [
        pytest.param(
            {"max_weight": 0},
            r"约束处理 portfolio.constraint_handler 配置非法: "
            r"单票权重上限必须在 \(0,1\]: 0.0",
            id="cap-zero",
        ),
        pytest.param(
            {"max_weight": 1.5},
            r"约束处理 portfolio.constraint_handler 配置非法: "
            r"单票权重上限必须在 \(0,1\]: 1.5",
            id="cap-above-one",
        ),
        pytest.param(
            {"max_weight": -0.1},
            r"约束处理 portfolio.constraint_handler 配置非法: "
            r"单票权重上限必须在 \(0,1\]: -0.1",
            id="cap-negative",
        ),
        pytest.param(
            {"max_weight": "abc"},
            r"单票上限必须是数值: portfolio.constraint_handler（'abc'）",
            id="cap-non-numeric",
        ),
        pytest.param(
            {"max_weight": "0.15"},
            r"单票上限必须是数值: portfolio.constraint_handler（'0.15'）",
            id="cap-numeric-string-rejected",
        ),
    ],
)
def test_config_counterexamples(make_graph, params, match):
    """【constraint_handler｜配置反例｜反｜R-F04-155】

    上限越界走统一体 ValueError 包装；非数值/数值字符串走工厂预检，
    全部 ConfigError 且错误文案逐字一致。
    """
    dsl = dsl_variant(BODY_ID, params=params)
    with pytest.raises(ConfigError, match=match):
        make_graph(dsl=dsl)


def test_config_silent_bool_coercion(make_graph):
    """【constraint_handler｜配置静默收敛｜正｜R-F04-155】

    bool 是 int 子类：max_weight=True 通过 isinstance 数值预检并静默收敛为
    1.0（仍在 (0,1] 合法域内）——记录该静默路径，不误报为反例。
    """
    dsl = dsl_variant(BODY_ID, params={"max_weight": True})
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.max_weight == 1.0
    assert body.state["max_weight"] == 1.0


def test_determinism_replay(make_graph):
    """【constraint_handler｜复跑等价｜合｜R-F04-155】

    同一 DSL 从零复跑 40 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
