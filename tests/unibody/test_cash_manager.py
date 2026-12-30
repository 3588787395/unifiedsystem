# -*- coding: utf-8 -*-
"""现金管理（CashManagerBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-157）：「F-PORT-5 现金管理 CashManager
    输入：目标权重、可用现金
    输出：含现金仓位的权重
    本层 state：现金余额
    用途：组合不能满仓，要留现金应对赎回和保证金。现金管理
    决定现金比例。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.cash_manager（type=cash_manager，
role=operator，params={"cash_ratio": 0.05}，subscribe=["portfolio.target"]，
produce=["portfolio.cash_adjusted"]）；工厂 _factory_cash_manager
（config/graph.py L1720）以 isinstance 数值预检＋ValueError 包装构造
CashManagerBody（bodies/business.py L4097）。

§2 全系统上下文：上游 portfolio.target 由 portfolio.weights 产出（26 帧 6 条：
3 条 Resident 0.2＋3 条 Leaving 0.0）；订阅表 portfolio.target →
[portfolio.constraint_handler, portfolio.rebalance_scheduler,
portfolio.cash_manager, portfolio.target_position, risk.concentration_limit,
risk.industry_limit, risk.stress_test, risk.gate]；本体逐 target 事件按
「投资权重＝目标权重×(1−cash_ratio)、现金腿＝目标权重×cash_ratio」产出
portfolio.cash_adjusted（26 帧 6 条）。

§3 功能面：预留比例乘法缩放；现金腿计算；负权 clamp 到 0；
invested_ratio 派生；cash_ratio 0.0/0.5 参数变体；events/passed 计数；
配置反例（比例越 [0,1) 界 / NaN / 非数值 / 数值字符串拒绝）。

第二源纪律：期望值由独立第二源重算——测试内按 r_specific 重实现
「目标权重×(1−预留比例)」缩放，从 trace 回放 portfolio.target 载荷后
独立算出 6 条 cash_adjusted 的精确载荷与 state 终值，不读被测体内部
实现取值。
"""

import math

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "portfolio.cash_manager"


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


def _targets_delivered(graph, body_id=BODY_ID):
    """trace 只读过滤：实际投递给本体的 portfolio.target 记录（按 seq）。"""
    records = graph.trace_events(kind="portfolio.target", status="processed")
    picked = [
        record for record in records
        if body_id in (record.get("bodies") or [])
    ]
    picked.sort(key=lambda item: int(item.get("seq", 0)))
    return picked


def _expected_adjusted(target_records, cash_ratio):
    """第二源：按投递顺序回放 target，独立重算含现金腿的缩放事件流。"""
    invested = max(0.0, 1.0 - cash_ratio)
    expected = []
    for record in target_records:
        payload = record["envelope"]["payload"]
        symbol = str(payload.get("id") or record["envelope"].get("subject"))
        weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
        ts = float(record["envelope"]["ts"])
        expected.append(
            (
                symbol,
                {
                    "id": symbol,
                    "weight": _r(weight * invested),
                    "original": _r(weight),
                    "cash_ratio": _r(cash_ratio),
                    "cash_weight": _r(weight * cash_ratio),
                    "invested_ratio": _r(invested),
                    "as_of": _r(ts),
                },
                ts,
            )
        )
    return expected


def _actual_adjusted(graph):
    out = []
    for record in graph.events_of_body(BODY_ID, "portfolio.cash_adjusted"):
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
    """【cash_manager｜DSL 实例与接线｜合｜R-F04-157】

    真实 DSL 节点参数、统一体属性、初始 state 与订阅表必须逐字一致。
    """
    node = _node()
    assert node["id"] == BODY_ID
    assert node["type"] == "cash_manager"
    assert node["label"] == "现金管理"
    assert node["role"] == "operator"
    assert node["params"] == {"cash_ratio": 0.05}
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["portfolio.cash_adjusted"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["portfolio.cash_adjusted"]
    assert body.out_kinds == ["portfolio.cash_adjusted"]
    assert body.cash_ratio == 0.05
    assert body.state == {
        "cash_ratio": 0.05,
        "invested_ratio": 0.95,
        "events": 0,
        "passed": 0,
    }
    table = graph.engine.subscription_table
    assert "portfolio.cash_manager" in table["portfolio.target"]


def test_natural_scaling_second_source(make_graph):
    """【cash_manager｜自然流第二源重算｜正｜R-F04-157】

    26 帧自然流：0.2×0.95=0.19 投资腿＋0.01 现金腿；第二源缩放公式独立
    重算必须逐条等于 6 条真实 portfolio.cash_adjusted 载荷与 state 终值。
    """
    graph = make_graph()
    graph.run(26)
    targets = _targets_delivered(graph)
    assert len(targets) == 6
    expected = _expected_adjusted(targets, 0.05)
    assert len(expected) == 6
    actual = _actual_adjusted(graph)
    assert actual == expected

    # 锚点：首条 0.2 → 0.19 投资腿、0.01 现金腿
    first_id, first_payload, _ = expected[0]
    assert first_id == "000001.SZ"
    assert first_payload["weight"] == 0.19
    assert first_payload["original"] == 0.2
    assert first_payload["cash_weight"] == 0.010000000000000002 or first_payload["cash_weight"] == 0.01
    assert first_payload["cash_ratio"] == 0.05
    assert first_payload["invested_ratio"] == 0.95
    assert first_payload["as_of"] == 26.4

    body = graph.body(BODY_ID)
    assert body.state["cash_ratio"] == 0.05
    assert body.state["invested_ratio"] == 0.95
    assert body.state["events"] == 6
    batches = {int(r.get("iteration") or 0) for r in targets}
    assert len(batches) == 2
    assert body.state["passed"] == 2
    assert body.stats() == {
        "cash_ratio": 0.05,
        "invested_ratio": 0.95,
        "events": 6,
        "passed": 2,
    }


def test_injection_negative_weight_clamp(make_graph):
    """【cash_manager｜注入·负权 clamp｜正｜R-F04-157】

    负权注入：original/投资腿/现金腿全部 clamp 到 0 后计算。
    """
    graph = make_graph()
    graph.run(6)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.NEG",
                 {"id": "TEST.NEG", "weight": -0.4})
    graph.run(1)
    actual = _actual_adjusted(graph)
    assert len(actual) == 1
    payload = actual[0][1]
    assert payload["id"] == "TEST.NEG"
    assert payload["weight"] == 0.0
    assert payload["original"] == 0.0
    assert payload["cash_weight"] == 0.0
    body = graph.body(BODY_ID)
    assert body.state["events"] == 1
    assert body.state["passed"] == 1


def test_variant_ratio_edges(make_graph):
    """【cash_manager｜参数变体 cash_ratio=0.0/0.5｜正｜R-F04-157】

    预留 0 时恒等缩放（投资腿＝原权重）；预留 0.5 时投资腿与现金腿对半。
    """
    dsl = dsl_variant(BODY_ID, params={"cash_ratio": 0.0})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected = _expected_adjusted(targets, 0.0)
    actual = _actual_adjusted(graph)
    assert actual == expected
    assert all(item[1]["weight"] == item[1]["original"] for item in actual)
    assert all(item[1]["cash_weight"] == 0.0 for item in actual)
    assert graph.body(BODY_ID).state["invested_ratio"] == 1.0

    dsl = dsl_variant(BODY_ID, params={"cash_ratio": 0.5})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected = _expected_adjusted(targets, 0.5)
    actual = _actual_adjusted(graph)
    assert actual == expected
    assert all(item[1]["weight"] == item[1]["cash_weight"] for item in actual)
    assert graph.body(BODY_ID).state["invested_ratio"] == 0.5


@pytest.mark.parametrize(
    "params,match",
    [
        pytest.param(
            {"cash_ratio": 1.0},
            r"现金管理 portfolio.cash_manager 配置非法: "
            r"预留现金比例必须在 \[0,1\): 1.0",
            id="ratio-one",
        ),
        pytest.param(
            {"cash_ratio": -0.1},
            r"现金管理 portfolio.cash_manager 配置非法: "
            r"预留现金比例必须在 \[0,1\): -0.1",
            id="ratio-negative",
        ),
        pytest.param(
            {"cash_ratio": math.nan},
            r"现金管理 portfolio.cash_manager 配置非法: "
            r"预留现金比例必须在 \[0,1\): nan",
            id="ratio-nan",
        ),
        pytest.param(
            {"cash_ratio": "abc"},
            r"预留现金比例必须是数值: portfolio.cash_manager（'abc'）",
            id="ratio-non-numeric",
        ),
        pytest.param(
            {"cash_ratio": "0.5"},
            r"预留现金比例必须是数值: portfolio.cash_manager（'0.5'）",
            id="ratio-numeric-string-rejected",
        ),
    ],
)
def test_config_counterexamples(make_graph, params, match):
    """【cash_manager｜配置反例｜反｜R-F04-157】

    比例越 [0,1) 界 / NaN 走统一体 ValueError 包装；非数值/数值字符串走
    工厂预检，全部 ConfigError 且错误文案逐字一致。
    """
    dsl = dsl_variant(BODY_ID, params=params)
    with pytest.raises(ConfigError, match=match):
        make_graph(dsl=dsl)


def test_config_silent_bool_and_zero(make_graph):
    """【cash_manager｜配置静默收敛与边界｜正｜R-F04-157】

    bool 是 int 子类：cash_ratio=True 静默收敛为 1.0 后在统一体处越 [0,1)
    上界报错；cash_ratio=0 是合法下界——记录该边界，不误报为反例。
    """
    dsl = dsl_variant(BODY_ID, params={"cash_ratio": True})
    with pytest.raises(
        ConfigError,
        match=r"现金管理 portfolio.cash_manager 配置非法: "
              r"预留现金比例必须在 \[0,1\): 1.0",
    ):
        make_graph(dsl=dsl)

    dsl = dsl_variant(BODY_ID, params={"cash_ratio": 0})
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.cash_ratio == 0.0
    assert body.state["cash_ratio"] == 0.0
    assert body.state["invested_ratio"] == 1.0


def test_determinism_replay(make_graph):
    """【cash_manager｜复跑等价｜合｜R-F04-157】

    同一 DSL 从零复跑 40 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
