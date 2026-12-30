# -*- coding: utf-8 -*-
"""再平衡调度（RebalanceSchedulerBody）统一体完整测试——B06 portfolio 域。

r_specific（R-F04-156）：「F-PORT-4 再平衡调度 RebalanceScheduler
    输入：目标权重、当前权重、再平衡规则
    输出：再平衡指令
    本层 state：上次再平衡时间、偏离度
    用途：决定何时再平衡。定期、阈值触发、或两者结合。频繁
    再平衡增加成本，太少则偏离目标。」

§1 真实配置：BUSINESS_DSL 节点 portfolio.rebalance_scheduler（type=
rebalance_scheduler，role=operator，params={"interval": 20.0,
"drift_threshold": 0.05}，subscribe=["portfolio.target"]，
produce=["portfolio.rebalance"]）；工厂 _factory_rebalance_scheduler
（config/graph.py L1697）以 isinstance 数值预检（间隔/阈值）＋ValueError 包装
构造 RebalanceSchedulerBody（bodies/business.py L3993）。

§2 全系统上下文：上游 portfolio.target 由 portfolio.weights 产出（26 帧 6 条：
3 条 Resident 0.2＋3 条 Leaving 0.0）；订阅表 portfolio.target →
[portfolio.constraint_handler, portfolio.rebalance_scheduler,
portfolio.cash_manager, portfolio.target_position, risk.concentration_limit,
risk.industry_limit, risk.stress_test, risk.gate]；本体逐 target 事件按
「距上次再平衡 ≥ interval 定期 / 偏离 ≥ drift_threshold 阈值」触发，产出
portfolio.rebalance（26 帧 6 条）。

§3 功能面：定期触发（含首事件 ts ≥ interval 的冷启动）；阈值触发（首见
漂移＝|权重|，后见漂移＝|权重−上次|）；未触发静默；负权 clamp 到 0；
prev_weights 恒更新；events/passed 计数；interval/drift 参数变体；
配置反例（间隔非正/NaN、阈值负/NaN、非数值/数值字符串拒绝）。

第二源纪律：期望值由独立第二源重算——测试内按 r_specific 重实现
「定期＋阈值」触发判据，从 trace 回放 portfolio.target 载荷后独立算出
6 条 rebalance 的精确载荷与 state 终值，不读被测体内部实现取值；
注入用例用受控 (symbol, weight, 帧序) 序列验证触发分派语义。
"""

import math

import pytest

from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

BODY_ID = "portfolio.rebalance_scheduler"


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


def _expected_rebalances(target_records, interval, threshold):
    """第二源：按投递帧分批回放 target，独立重算触发序列与 prev 终表。

    跨批比较基准是上次触发 ts 的 _round 值（state 持久值），批内后续
    事件对同批前一触发用原始 ts 比较——与统一体的批内/跨批语义一致。
    """
    prev = {}
    state_last = 0.0
    expected = []
    batches = []
    for record in target_records:
        key = int(record.get("iteration") or 0)
        if not batches or batches[-1][0] != key:
            batches.append((key, []))
        batches[-1][1].append(record)
    for _, batch in batches:
        last = state_last
        batch_trigger_ts = None
        for record in batch:
            payload = record["envelope"]["payload"]
            symbol = str(payload.get("id") or record["envelope"].get("subject"))
            weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
            ts = float(record["envelope"]["ts"])
            previous = prev.get(symbol)
            drift = abs(weight) if previous is None else abs(weight - float(previous))
            trigger = None
            if ts - last >= interval:
                trigger = "periodic"
            elif drift >= threshold:
                trigger = "threshold"
            if trigger is not None:
                since_last = max(0.0, ts - last)
                expected.append(
                    (
                        symbol,
                        {
                            "id": symbol,
                            "weight": _r(weight),
                            "trigger": trigger,
                            "drift": _r(drift),
                            "since_last": _r(since_last),
                            "as_of": _r(ts),
                        },
                        ts,
                    )
                )
                last = ts
                batch_trigger_ts = ts
            prev[symbol] = weight
        if batch_trigger_ts is not None:
            state_last = _r(batch_trigger_ts)
    return expected, prev, state_last


def _actual_rebalances(graph):
    out = []
    for record in graph.events_of_body(BODY_ID, "portfolio.rebalance"):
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
    """【rebalance_scheduler｜DSL 实例与接线｜合｜R-F04-156】

    真实 DSL 节点参数、统一体属性、初始 state 与订阅表必须逐字一致。
    """
    node = _node()
    assert node["id"] == BODY_ID
    assert node["type"] == "rebalance_scheduler"
    assert node["label"] == "再平衡调度"
    assert node["role"] == "operator"
    assert node["params"] == {"interval": 20.0, "drift_threshold": 0.05}
    assert node["subscribe"] == ["portfolio.target"]
    assert node["produce"] == ["portfolio.rebalance"]

    graph = make_graph()
    body = graph.body(BODY_ID)
    assert body.id == BODY_ID
    assert body.label
    assert body.subscribe == ["portfolio.target"]
    assert body.produce == ["portfolio.rebalance"]
    assert body.out_kinds == ["portfolio.rebalance"]
    assert body.interval == 20.0
    assert body.drift_threshold == 0.05
    assert body.state == {
        "interval": 20.0,
        "drift_threshold": 0.05,
        "last_rebalance": 0.0,
        "prev_weights": {},
        "rebalances": 0,
        "events": 0,
        "passed": 0,
    }
    table = graph.engine.subscription_table
    assert "portfolio.rebalance_scheduler" in table["portfolio.target"]


def test_natural_trigger_second_source(make_graph):
    """【rebalance_scheduler｜自然流第二源重算｜正｜R-F04-156】

    26 帧自然流：首条 target（ts 26.4 ≥ 20.0）冷启动定期触发，其余 5 条
    按阈值触发（漂移 0.2 ≥ 0.05）；第二源触发判据独立重算必须逐条等于
    6 条真实 portfolio.rebalance 载荷与 state 终值。
    """
    graph = make_graph()
    graph.run(26)
    targets = _targets_delivered(graph)
    assert len(targets) == 6
    expected, prev, last = _expected_rebalances(targets, 20.0, 0.05)
    assert len(expected) == 6
    actual = _actual_rebalances(graph)
    assert actual == expected

    # 锚点：首条冷启动定期触发
    first_id, first_payload, _ = expected[0]
    assert first_id == "000001.SZ"
    assert first_payload["trigger"] == "periodic"
    assert first_payload["weight"] == 0.2
    assert first_payload["drift"] == 0.2
    assert first_payload["since_last"] == 26.4
    assert first_payload["as_of"] == 26.4
    # 第二条起为阈值触发
    assert [item[1]["trigger"] for item in expected] == [
        "periodic", "threshold", "threshold",
        "threshold", "threshold", "threshold",
    ]

    body = graph.body(BODY_ID)
    assert body.state["prev_weights"] == prev
    assert body.state["rebalances"] == 6
    assert body.state["last_rebalance"] == last
    assert body.state["events"] == 6
    batches = {int(r.get("iteration") or 0) for r in targets}
    assert len(batches) == 2
    assert body.state["passed"] == 2
    assert body.stats() == {
        "interval": 20.0,
        "drift_threshold": 0.05,
        "rebalances": 6,
        "last_rebalance": 28.8,
        "tracked": 3,
        "events": 6,
        "passed": 2,
    }


def test_injection_trigger_paths(make_graph):
    """【rebalance_scheduler｜注入·触发语义｜正｜R-F04-156】

    受控注入序列验证四条路径：首见阈值触发；漂移低于阈值静默不触发；
    漂移再次越限阈值触发；负权 clamp 到 0 且首见零漂移不触发。
    """
    graph = make_graph()
    graph.run(6)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.1})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.11})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.A",
                 {"id": "TEST.A", "weight": 0.25})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.B",
                 {"id": "TEST.B", "weight": -0.3})
    graph.run(1)
    graph.submit("portfolio.target", "Evt", "portfolio.target", "TEST.B",
                 {"id": "TEST.B", "weight": 0.06})
    graph.run(1)

    actual = _actual_rebalances(graph)
    assert [item[0] for item in actual] == ["TEST.A", "TEST.A", "TEST.B"]
    # 首见漂移 |0.1| ≥ 0.05 → 阈值触发
    assert actual[0][1]["trigger"] == "threshold"
    assert actual[0][1]["weight"] == 0.1
    assert actual[0][1]["drift"] == 0.1
    assert actual[0][1]["since_last"] == 7.2
    # 漂移 0.01 < 0.05 → 静默；再漂移 0.14 ≥ 0.05 → 阈值触发
    assert actual[1][1]["weight"] == 0.25
    assert actual[1][1]["drift"] == 0.14000000000000012 or actual[1][1]["drift"] == 0.14
    # B 负权 clamp 到 0，首见零漂移不触发；0.06 越限后触发
    assert actual[2][1]["weight"] == 0.06
    assert actual[2][1]["drift"] == 0.06

    body = graph.body(BODY_ID)
    assert body.state["prev_weights"] == {"TEST.A": 0.25, "TEST.B": 0.06}
    assert body.state["rebalances"] == 3
    assert body.state["events"] == 3
    assert body.state["passed"] == 5
    assert body.stats()["tracked"] == 2


def test_variant_drift_0p5_periodic_only(make_graph):
    """【rebalance_scheduler｜参数变体 drift_threshold=0.5｜正｜R-F04-156】

    阈值抬到 0.5 后自然漂移 0.2 全部低于阈值：仅剩首条冷启动定期触发。
    """
    dsl = dsl_variant(BODY_ID, params={"drift_threshold": 0.5})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected, _, _ = _expected_rebalances(targets, 20.0, 0.5)
    actual = _actual_rebalances(graph)
    assert len(actual) == 1
    assert actual == expected
    body = graph.body(BODY_ID)
    assert body.state["drift_threshold"] == 0.5
    assert body.state["rebalances"] == 1
    assert actual[0][1]["trigger"] == "periodic"


def test_variant_interval_variants(make_graph):
    """【rebalance_scheduler｜参数变体 interval=100/1.0｜正｜R-F04-156】

    interval=100 时定期永不满足、全部阈值触发；interval=1.0 时第一/第四条
    事件按帧距 ≥1.0 定期触发，其余阈值触发。
    """
    dsl = dsl_variant(BODY_ID, params={"interval": 100.0})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected, _, _ = _expected_rebalances(targets, 100.0, 0.05)
    actual = _actual_rebalances(graph)
    assert len(actual) == 6
    assert actual == expected
    assert [item[1]["trigger"] for item in actual] == ["threshold"] * 6

    dsl = dsl_variant(BODY_ID, params={"interval": 1.0})
    graph = make_graph(dsl=dsl)
    graph.run(26)
    targets = _targets_delivered(graph)
    expected, _, _ = _expected_rebalances(targets, 1.0, 0.05)
    actual = _actual_rebalances(graph)
    assert len(actual) == 6
    assert actual == expected
    assert [item[1]["trigger"] for item in actual] == [
        "periodic", "threshold", "threshold",
        "periodic", "threshold", "threshold",
    ]


@pytest.mark.parametrize(
    "params,match",
    [
        pytest.param(
            {"interval": 0},
            r"再平衡调度 portfolio.rebalance_scheduler 配置非法: "
            r"再平衡间隔必须为正数: 0.0",
            id="interval-zero",
        ),
        pytest.param(
            {"interval": -5.0},
            r"再平衡调度 portfolio.rebalance_scheduler 配置非法: "
            r"再平衡间隔必须为正数: -5.0",
            id="interval-negative",
        ),
        pytest.param(
            {"interval": math.nan},
            r"再平衡调度 portfolio.rebalance_scheduler 配置非法: "
            r"再平衡间隔必须为正数: nan",
            id="interval-nan",
        ),
        pytest.param(
            {"interval": "abc"},
            r"再平衡间隔必须是数值: portfolio.rebalance_scheduler（'abc'）",
            id="interval-non-numeric",
        ),
        pytest.param(
            {"interval": "20.0"},
            r"再平衡间隔必须是数值: portfolio.rebalance_scheduler（'20.0'）",
            id="interval-numeric-string-rejected",
        ),
        pytest.param(
            {"drift_threshold": -0.1},
            r"再平衡调度 portfolio.rebalance_scheduler 配置非法: "
            r"偏离阈值必须为非负数: -0.1",
            id="drift-negative",
        ),
        pytest.param(
            {"drift_threshold": math.nan},
            r"再平衡调度 portfolio.rebalance_scheduler 配置非法: "
            r"偏离阈值必须为非负数: nan",
            id="drift-nan",
        ),
        pytest.param(
            {"drift_threshold": "abc"},
            r"偏离阈值必须是数值: portfolio.rebalance_scheduler（'abc'）",
            id="drift-non-numeric",
        ),
    ],
)
def test_config_counterexamples(make_graph, params, match):
    """【rebalance_scheduler｜配置反例｜反｜R-F04-156】

    间隔非正/NaN 与阈值负/NaN 走统一体 ValueError 包装；非数值/数值字符串
    走工厂预检，全部 ConfigError 且错误文案逐字一致。
    """
    dsl = dsl_variant(BODY_ID, params=params)
    with pytest.raises(ConfigError, match=match):
        make_graph(dsl=dsl)


def test_config_silent_bool_coercion(make_graph):
    """【rebalance_scheduler｜配置静默收敛｜正｜R-F04-156】

    bool 是 int 子类：interval=True / drift_threshold=True 通过 isinstance
    数值预检并静默收敛为 1.0——记录该静默路径，不误报为反例。
    """
    dsl = dsl_variant(BODY_ID, params={"interval": True})
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.interval == 1.0
    assert body.state["interval"] == 1.0

    dsl = dsl_variant(BODY_ID, params={"drift_threshold": True})
    graph = make_graph(dsl=dsl)
    body = graph.body(BODY_ID)
    assert body.drift_threshold == 1.0
    assert body.state["drift_threshold"] == 1.0


def test_determinism_replay(make_graph):
    """【rebalance_scheduler｜复跑等价｜合｜R-F04-156】

    同一 DSL 从零复跑 40 帧，全状态摘要必须与首跑一致。
    """
    graph = make_graph()
    graph.run(40)
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
