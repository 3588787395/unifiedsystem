# -*- coding: utf-8 -*-
"""index_constituent_source（指数成分源）统一体完整测试——B01 data 域 5/9。

r_specific：R-F04-118（指数成分接入：初始成分＋调整轮换）。通用池
GR-DOMAIN-data 由 harness 级断言承载（真实装配/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 data.index_constituent_source
    （params={"period": 16}）。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.session → data.index_constituent_source → data.index_membership
    → {data.snapshotter, factor.turnover}。
§3 功能面：首拍初始成分 add、period 拍调整轮换（移除轮/加回轮交替）、
    current/history 状态、members 口径、period/symbols 参数校验。
"""
import pytest

from bodies.business import IndexConstituentSourceBody, SYMBOLS
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest


def _rotation_symbol(index, period, symbols=SYMBOLS):
    """第二源复算调整拍操作的标的（移除轮/加回轮两轮一组）。"""
    return symbols[((index // period - 1) // 2) % len(symbols)]


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.index_constituent_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.index_constituent_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【index_constituent_source｜DSL 实例与装配｜正｜R-F04-118】

    真实配置实例：params period=16；初始状态未初始化、current/history
    空、零事件；订阅 market.session 产出 data.index_membership。
    """
    node = _node()
    assert node["params"] == {"period": 16}
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["data.index_membership"]
    graph = full_graph
    body = graph.body("data.index_constituent_source")
    assert isinstance(body, IndexConstituentSourceBody)
    assert body.state["period"] == 16
    assert body.state["initialized"] is False
    assert body.state["current"] == {} and body.state["history"] == {}
    assert body.state["events"] == 0 and body.state["passed"] == 0
    assert body.stats()["symbols"] == 4


def test_initial_members(full_graph):
    """【index_constituent_source｜首拍初始成分｜正｜R-F04-118】

    10 帧＝4 会话：仅首会话产 4 条 add（members 1..4 递增）；此后无
    调整拍（16 拍一轮）零新增；current 全体、history 全体各 4。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.index_constituent_source", "data.index_membership")
    assert len(events) == 4
    assert graph.pushed("data.index_membership") == 4
    for position, record in enumerate(events):
        payload = record["envelope"]["payload"]
        assert payload["symbol"] == SYMBOLS[position]
        assert payload["action"] == "add"
        assert payload["index"] == 1
        assert payload["members"] == position + 1
        assert record["envelope"]["subject"] == payload["symbol"]
    body = graph.body("data.index_constituent_source")
    assert body.state["initialized"] is True
    assert set(body.state["current"]) == set(SYMBOLS)
    assert {symbol: entries for symbol, entries in body.state["history"].items()} == {
        symbol: [{"index": 1, "action": "add"}] for symbol in SYMBOLS
    }
    assert body.state["events"] == 4 and body.state["passed"] == 4


def test_rotation_default_period16(make_graph):
    """【index_constituent_source｜默认 16 拍轮换｜正｜R-F04-118】

    40 帧：第 16 会话触发移除轮——symbols[0]（600000.SH）移出，members 3；
    events=5（4 add＋1 remove，探针标定）；history 两笔；current 3。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.index_constituent_source", "data.index_membership")
    assert len(events) == 5
    rotation = events[-1]["envelope"]["payload"]
    assert rotation["symbol"] == _rotation_symbol(16, 16) == "600000.SH"
    assert rotation["action"] == "remove"
    assert rotation["index"] == 16
    assert rotation["members"] == 3
    body = graph.body("data.index_constituent_source")
    assert set(body.state["current"]) == {"000001.SZ", "600519.SH", "000858.SZ"}
    assert body.state["history"]["600000.SH"] == [
        {"index": 1, "action": "add"},
        {"index": 16, "action": "remove"},
    ]
    assert body.state["events"] == 5


def test_rotation_alternation_period4(make_graph):
    """【index_constituent_source｜period=4 移除/加回交替｜正｜R-F04-118】

    DSL 变体仅改被聚焦节点（整图照跑）：34 帧确保会话 1-16 全部交付，
    调整拍 4/8/12/16——移除 600000.SH、加回 600000.SH、移除 000001.SZ、
    加回 000001.SZ（两轮一组同标的）；events=8；current 恢复全体 4。
    """
    dsl = dsl_variant("data.index_constituent_source", params={"period": 4})
    graph = make_graph(dsl=dsl)
    graph.run(34)
    events = graph.events_of_body("data.index_constituent_source", "data.index_membership")
    assert len(events) == 8  # 4 add + 4 轮换（探针推导）
    expected_rotations = [
        (4, "600000.SH", "remove"),
        (8, "600000.SH", "add"),
        (12, "000001.SZ", "remove"),
        (16, "000001.SZ", "add"),
    ]
    for record, (index, symbol, action) in zip(events[4:], expected_rotations):
        payload = record["envelope"]["payload"]
        assert payload["index"] == index
        assert payload["symbol"] == _rotation_symbol(index, 4) == symbol
        assert payload["action"] == action
    body = graph.body("data.index_constituent_source")
    assert set(body.state["current"]) == set(SYMBOLS)  # 加回轮恢复全体
    assert body.state["history"]["600000.SH"] == [
        {"index": 1, "action": "add"},
        {"index": 4, "action": "remove"},
        {"index": 8, "action": "add"},
    ]


@pytest.mark.parametrize("params,pattern", [
    ({"period": 0}, "调整周期必须是正整数"),
    ({"period": -1}, "调整周期必须是正整数"),
    ({"period": True}, "调整周期必须是正整数"),
    ({"period": "16"}, "调整周期必须是正整数"),
])
def test_period_validation_rejected(make_graph, params, pattern):
    """【index_constituent_source｜period 非法｜反｜R-F04-118】

    period 非正整数（0/负数/布尔/字符串）整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.index_constituent_source", params=params)
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_symbols,pattern", [
    ([], "指数成分候选必须是非空数组"),
    ([" "], "指数成分候选每项必须是非空字符串"),
    ([123], "指数成分候选每项必须是非空字符串"),
])
def test_symbols_validation_rejected(make_graph, bad_symbols, pattern):
    """【index_constituent_source｜symbols 非法｜反｜R-F04-118】

    成分候选空/空白项/非字符串整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.index_constituent_source", params={"symbols": bad_symbols})
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


def test_quiet_before_first_session(full_graph):
    """【index_constituent_source｜首会话前静默｜反｜R-F04-118】

    1 帧（无会话）：零事件、未初始化、current/history 空。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("data.index_constituent_source")
    assert graph.events_of_body("data.index_constituent_source", "data.index_membership") == []
    assert body.state["initialized"] is False
    assert graph.pushed("data.index_membership") == 0


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【index_constituent_source｜下游传播与确定性复跑｜合｜R-F04-118】

    data.index_membership 事件真实投递 {data.snapshotter, factor.turnover}
    （trace bodies＝引擎订阅表）；快照器累计 4；复跑等价（R-F01-071）。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.index_constituent_source", "data.index_membership")
    subscribers = set(graph.engine.subscription_table["data.index_membership"])
    assert subscribers == {"data.snapshotter", "factor.turnover"}
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["sources"]["data.index_membership"]["count"] == 4
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
