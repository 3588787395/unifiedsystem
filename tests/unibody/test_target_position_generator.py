# -*- coding: utf-8 -*-
"""目标持仓生成（TargetPositionGeneratorBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-159）：「F-PORT-7 目标持仓生成 TargetPositionGenerator
    输入：目标权重、当前价格、组合净值
    输出：目标持仓（股数）
    本层 state：组合净值
    用途：权重是比例，实际交易需要股数。这个算子做换算，
    考虑最小交易单位、整手限制。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.target_position（type=
target_position_generator，role=operator，params={"board_lot": 100}，
subscribe=["portfolio.target", "position.snapshot"]，
produce=["portfolio.target_position"]）；工厂
_factory_target_position_generator（config/graph.py L1766）以 isinstance
整数预检（排除 bool）＋ValueError 包装构造 TargetPositionGeneratorBody
（bodies/business.py L4322）。

§2 全系统上下文：上游 portfolio.target 由 portfolio.weights 产出（26 帧 6 条）、
position.snapshot 由 position.book 产出（60 帧起 21 条，G4 落账环后
book 随调整落地增发快照）；订阅表
portfolio.target → […, portfolio.target_position, …]、position.snapshot →
[portfolio.target_position, risk.stress_test, position.margin,
position.reconciler, position.corporate_action, position.multi_account,
risk.drawdown_ctrl, position.attribution, metrics.performance]；本体用快照
equity 维护组合净值 nav，逐 target 换算「目标市值＝nav×权重、股数＝目标市值/
价格后按 board_lot 向下取整」产出 portfolio.target_position。

§3 功能面：nav 快照派生（equity>0 才更新）；nav/价格未就绪静默跳过；
整手向下取整；权重 0 → 0 股事件；board_lot 1000 参数变体；events/passed
计数；配置反例（整手非正 / 非整数 / bool / 浮点 / 数值字符串拒绝）。

第二源纪律：期望值由独立第二源重算——测试内按 r_specific 重实现
「净值×权重→整手股数」换算，从 trace 回放 target 与 snapshot 载荷后
独立算出事件数与 state 终值，不读被测体内部实现取值；注入用例用受控
(nav, weight, price, lot) 组合验证换算与整手语义。
"""

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "portfolio.target_position"


# ---- 助手 ----

def _node(node_id=BODY_ID, dsl=None):
    for item in (dsl or BUSINESS_DSL).get("bodies") or []:
        if item.get("id") == node_id:
            return item
    raise AssertionError("默认图缺少 %s 节点" % node_id)


def _r(value, digits=6):
    return round(float(value), digits)


# ---- 测试 ----

def test_wiring(make_graph):
    """【target_position_generator｜DSL 实例与接线｜合｜R-F04-159】

    真实 DSL 节点参数、统一体属性、初始 state 与订阅表必须逐字一致。
    """
    node = _node()
    assert node["id"] == BODY_ID
    assert node["type"] == "target_position_generator"
    assert node["label"] == "目标持仓生成"
    assert node["role"] == "operator"
    assert node["params"] == {"board_lot": 100}
    assert node["subscribe"] == ["portfolio.target", "position.snapshot"]
    assert node["produce"] == ["portfolio.target_position"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label
    assert body.subscribe == ["portfolio.target", "position.snapshot"]
    assert body.produce == ["portfolio.target_position"]
    assert body.out_kinds == ["portfolio.target_position"]
    assert body.board_lot == 100
    assert body.state == {
        "board_lot": 100,
        "nav": 0.0,
        "events": 0,
        "passed": 0,
    }
    table = graph.engine.subscription_table
    assert "portfolio.target_position" in table["portfolio.target"]
    assert "portfolio.target_position" in table["position.snapshot"]


def test_natural_nav_and_skip_second_source(make_graph):
    """【target_position_generator｜自然流第二源重算｜正｜R-F04-159】

    60 帧自然流：6 条 target 全部落在首个 position.snapshot（f30）之前，
    nav 未就绪全部静默跳过；第二源从 trace 回放 21 条快照独立重算 nav 终值
    （G4 落账环退市清仓后 equity 收敛 998939.106283）与 passed 批次数，
    必须与真实 state 一致。
    """
    graph = make_graph()
    graph.run(60)

    snapshots = [
        record for record in graph.trace_events(
            kind="position.snapshot", status="processed")
        if BODY_ID in (record.get("bodies") or [])
    ]
    targets = [
        record for record in graph.trace_events(
            kind="portfolio.target", status="processed")
        if BODY_ID in (record.get("bodies") or [])
    ]
    assert len(snapshots) == 21
    assert len(targets) == 6

    # 第二源：nav 只被 equity>0 的快照更新，取最后一个
    nav = 0.0
    for record in snapshots:
        equity = float(record["envelope"]["payload"].get("equity", 0.0) or 0.0)
        if equity > 0.0:
            nav = _r(equity)
    events = graph.events_of_body(BODY_ID, "portfolio.target_position")
    # 所有 target 在 nav 就绪前到达 → 无换算事件
    assert events == []
    assert nav == 998939.106283

    body = graph.body(BODY_ID)
    assert body.state["board_lot"] == 100
    assert body.state["nav"] == nav
    assert body.state["events"] == 0
    batches = {
        int(r.get("iteration") or 0)
        for r in snapshots + targets
    }
    assert body.state["passed"] == len(batches) == 23
    assert body.stats() == {
        "board_lot": 100,
        "nav": 998939.106283,
        "events": 0,
        "passed": 23,
    }


def test_injection_conversion_matrix(make_graph):
    """【target_position_generator｜注入·换算与整手语义｜正｜R-F04-159】

    受控注入验证换算链：快照 equity→nav；权重×nav→目标市值；÷价格→
    整手向下取整股数；权重 0 → 0 股事件；价格未就绪静默跳过；
    nav 未就绪静默跳过。
    """
    graph = make_graph()
    graph.run(6)
    # f7 之前无任何快照与 target：先验证 nav 未就绪时 target 静默
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.EARLY",
                 {"id": "TEST.EARLY", "weight": 0.5, "price": 10.0})
    graph.run(1)
    assert graph.events_of_body(BODY_ID, "portfolio.target_position") == []

    # 注入快照净值 → nav 就绪
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": 1000000.0})
    graph.run(1)
    assert graph.body(BODY_ID).state["nav"] == 1000000.0

    # 123000.0 / 7.0 = 17571.428… → 175 手 → 17500 股
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.123, "price": 7.0})
    graph.run(1)
    # 权重 0 → 0 股事件（nav/价格已就绪仍产出）
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.B",
                 {"id": "TEST.B", "weight": 0.0, "price": 7.0})
    graph.run(1)
    # 价格 0 → 静默跳过
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.C",
                 {"id": "TEST.C", "weight": 0.1, "price": 0.0})
    graph.run(1)
    # 负权 clamp → 0 股事件
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.D",
                 {"id": "TEST.D", "weight": -0.5, "price": 7.0})
    graph.run(1)

    records = graph.events_of_body(BODY_ID, "portfolio.target_position")
    payloads = [record["envelope"]["payload"] for record in records]
    assert [item["id"] for item in payloads] == ["TEST.A", "TEST.B", "TEST.D"]

    first = payloads[0]
    assert first["weight"] == 0.123
    assert first["price"] == 7.0
    assert first["nav"] == 1000000.0
    assert first["target_value"] == 123000.0
    assert first["shares"] == 17500
    assert first["board_lot"] == 100
    assert payloads[1]["shares"] == 0
    assert payloads[1]["target_value"] == 0.0
    assert payloads[2]["shares"] == 0
    assert payloads[2]["weight"] == 0.0

    body = graph.body(BODY_ID)
    assert body.state["nav"] == 1000000.0
    assert body.state["events"] == 3
    assert body.stats()["events"] == 3


def test_injection_zero_equity_keeps_nav(make_graph):
    """【target_position_generator｜注入·非正净值不更新｜正｜R-F04-159】

    equity=0/负值快照不得回退 nav；equity>0 快照覆盖旧 nav。
    """
    graph = make_graph()
    graph.run(6)
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": 500000.0})
    graph.run(1)
    assert graph.body(BODY_ID).state["nav"] == 500000.0
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": 0.0})
    graph.run(1)
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": -1.0})
    graph.run(1)
    assert graph.body(BODY_ID).state["nav"] == 500000.0
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": 800000.0})
    graph.run(1)
    assert graph.body(BODY_ID).state["nav"] == 800000.0


def test_variant_board_lot_1000(make_graph):
    """【target_position_generator｜参数变体 board_lot=1000｜正｜R-F04-159】

    整手单位放大 10 倍：17571.428… → 17 手 → 17000 股。
    """
    dsl = dsl_variant(BODY_ID, params={"board_lot": 1000})
    graph = make_graph(dsl=dsl)
    graph.run(6)
    graph.submit("position.snapshot", "Evt", "position.snapshot", "position.book",
                 {"equity": 1000000.0})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.123, "price": 7.0})
    graph.run(1)
    records = graph.events_of_body(BODY_ID, "portfolio.target_position")
    assert len(records) == 1
    payload = records[0]["envelope"]["payload"]
    assert payload["shares"] == 17000
    assert payload["board_lot"] == 1000
    body = graph.body(BODY_ID)
    assert body.board_lot == 1000
    assert body.state["board_lot"] == 1000


@pytest.mark.parametrize(
    "params,match",
    [
        pytest.param(
            {"board_lot": 0},
            r"目标持仓生成 portfolio.target_position 配置非法: "
            r"整手单位必须为正整数: 0",
            id="lot-zero",
        ),
        pytest.param(
            {"board_lot": -5},
            r"目标持仓生成 portfolio.target_position 配置非法: "
            r"整手单位必须为正整数: -5",
            id="lot-negative",
        ),
        pytest.param(
            {"board_lot": "100"},
            r"整手单位必须是整数: portfolio.target_position（'100'）",
            id="lot-numeric-string-rejected",
        ),
        pytest.param(
            {"board_lot": True},
            r"整手单位必须是整数: portfolio.target_position（True）",
            id="lot-bool-rejected",
        ),
        pytest.param(
            {"board_lot": 100.0},
            r"整手单位必须是整数: portfolio.target_position（100.0）",
            id="lot-float-rejected",
        ),
    ],
)
def test_config_counterexamples(make_graph, params, match):
    """【target_position_generator｜配置反例｜反｜R-F04-159】

    整手非正走统一体 ValueError 包装；非整数（字符串/bool/浮点）走工厂
    isinstance 预检，全部 ConfigError 且错误文案逐字一致。
    """
    dsl = dsl_variant(BODY_ID, params=params)
    with pytest.raises(ConfigError, match=match):
        make_graph(dsl=dsl)


def test_determinism_replay(make_graph):
    """【target_position_generator｜复跑等价｜合｜R-F04-159】

    同一 DSL 从零复跑 40 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
