# -*- coding: utf-8 -*-
"""fundamental_source（基本面数据源）统一体完整测试——B01 data 域 4/9。

r_specific：R-F04-113（基本面数据接入：point-in-time 财报/股本）。通用池
GR-DOMAIN-data 由 harness 级断言承载（真实装配/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 data.fundamental_source（params 空，
    工厂缺省 SYMBOLS 四标的）。
§2 全系统上下文：真实 95 体图全量运行，链路
    market.session → data.fundamental_source → data.fundamental
    → {data.snapshotter, factor.turnover, factor.liquidity}。
§3 功能面：as_of point-in-time、report_period 滚动、float_shares/eps/pe
    确定性合成与取值域、latest_period/missing 生命周期、symbols 参数。
"""
import hashlib

import pytest

from bodies.business import FundamentalSourceBody, SYMBOLS
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest


def _stable(key, low, high):
    """第二源重算（R-F04-113 标的哈希→[low,high) 确定值）。"""
    digest = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16)
    return low + (digest % 1000) / 1000.0 * (high - low)


def _expected_payload(symbol):
    return {
        "float_shares": round(_stable(symbol, 8.0e7, 12.0e8), 6),
        "eps": round(_stable(symbol + "/eps", 0.2, 5.0), 6),
        "pe": round(_stable(symbol + "/pe", 8.0, 60.0), 6),
    }


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.fundamental_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.fundamental_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【fundamental_source｜DSL 实例与装配｜正｜R-F04-113】

    真实配置实例：params 空（缺省四标的）；初始状态 latest_period 空、
    missing 全 True、passed 0；订阅 market.session 产出 data.fundamental。
    """
    node = _node()
    assert not (node.get("params") or {})
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["data.fundamental"]
    graph = full_graph
    body = graph.body("data.fundamental_source")
    assert isinstance(body, FundamentalSourceBody)
    assert body.state["symbols"] == list(SYMBOLS)
    assert body.state["latest_period"] == {}
    assert body.state["missing"] == {symbol: True for symbol in SYMBOLS}
    assert body.state["passed"] == 0
    assert body.stats() == {
        "symbols": 4, "latest_period": 0, "missing": 4, "passed": 0,
    }


def test_point_in_time_values(full_graph):
    """【fundamental_source｜point-in-time 数值与生命周期｜正｜R-F04-113】

    10 帧＝4 会话：每会话每标的一条（16 条）；as_of＝会话 ts（防前视）；
    report_period 2024Q1（index 1-4）；float_shares/eps/pe 与 sha256
    第二源重算一致且落声明的取值域；latest_period 补齐、missing 清零、
    passed 16。
    """
    graph = full_graph
    graph.run(10)
    sessions = {r["envelope"]["payload"]["index"]: r["envelope"]["ts"]
                for r in graph.trace_events(kind="market.session")}
    assert sorted(sessions) == [1, 2, 3, 4]
    events = graph.events_of_body("data.fundamental_source", "data.fundamental")
    assert len(events) == 16
    assert graph.pushed("data.fundamental") == 16
    for position, record in enumerate(events):
        payload = record["envelope"]["payload"]
        symbol = payload["id"]
        session_index = position // 4 + 1  # 事件序：每会话 4 条
        expected = _expected_payload(symbol)
        assert payload["report_period"] == "2024Q1"
        assert payload["as_of"] == round(sessions[session_index], 6)  # point-in-time
        assert payload["float_shares"] == expected["float_shares"]
        assert payload["eps"] == expected["eps"]
        assert payload["pe"] == expected["pe"]
        assert 8.0e7 <= payload["float_shares"] < 12.0e8
        assert 0.2 <= payload["eps"] < 5.0
        assert 8.0 <= payload["pe"] < 60.0
        assert record["status"] == "processed"
    body = graph.body("data.fundamental_source")
    assert body.state["latest_period"] == {symbol: "2024Q1" for symbol in SYMBOLS}
    assert body.state["missing"] == {symbol: False for symbol in SYMBOLS}
    assert body.state["passed"] == 16
    assert body.stats() == {
        "symbols": 4, "latest_period": 4, "missing": 0, "passed": 16,
    }


def test_report_period_rollover(make_graph):
    """【fundamental_source｜报告期滚动｜正｜R-F04-113】

    40 帧：报告期＝2024Q{index//12%4+1}——会话 1-11 为 2024Q1（44 条），
    index≥12 滚到 2024Q2（12//12=1），Q2 事件 8 会话×4 标的＝32 条；
    latest_period 全体 Q2（末会话 19）。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.fundamental_source", "data.fundamental")
    assert len(events) == 76  # 19 会话×4（探针标定）
    q1 = [r["envelope"]["payload"] for r in events
          if r["envelope"]["payload"]["report_period"] == "2024Q1"]
    q2 = [r["envelope"]["payload"] for r in events
          if r["envelope"]["payload"]["report_period"] == "2024Q2"]
    assert len(q1) == 44  # 会话 1-11
    assert len(q2) == 32  # 会话 12-19
    as_of_seq = [r["envelope"]["payload"]["as_of"] for r in events]
    assert as_of_seq == sorted(as_of_seq)  # point-in-time 单调
    assert q2[0]["as_of"] > q1[-1]["as_of"]  # Q2 首事件＝会话 12
    body = graph.body("data.fundamental_source")
    assert body.state["latest_period"] == {symbol: "2024Q2" for symbol in SYMBOLS}
    assert body.state["passed"] == 76


def test_symbols_variant(make_graph):
    """【fundamental_source｜symbols 参数变体｜正｜R-F04-113】

    DSL 变体仅改被聚焦节点（整图照跑）：单标的每会话一条。
    """
    dsl = dsl_variant("data.fundamental_source", params={"symbols": ["600000.SH"]})
    graph = make_graph(dsl=dsl)
    graph.run(8)  # 3 会话已交付
    events = graph.events_of_body("data.fundamental_source", "data.fundamental")
    assert len(events) == 3
    assert all(r["envelope"]["payload"]["id"] == "600000.SH" for r in events)
    body = graph.body("data.fundamental_source")
    assert body.stats()["symbols"] == 1
    assert body.state["missing"] == {"600000.SH": False}


@pytest.mark.parametrize("bad_symbols,pattern", [
    ([], "基本面标的列表必须是非空数组"),
    ([" "], "基本面标的列表每项必须是非空字符串"),
    ([123], "基本面标的列表每项必须是非空字符串"),
])
def test_symbols_validation_rejected(make_graph, bad_symbols, pattern):
    """【fundamental_source｜symbols 非法｜反｜R-F04-113】

    标的列表空/空白项/非字符串整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.fundamental_source", params={"symbols": bad_symbols})
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


def test_quiet_before_first_session(full_graph):
    """【fundamental_source｜首会话前静默｜反｜R-F04-113】

    1 帧（无会话）：零事件、latest_period 空、missing 全 True。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("data.fundamental_source")
    assert graph.events_of_body("data.fundamental_source", "data.fundamental") == []
    assert body.state["passed"] == 0
    assert graph.pushed("data.fundamental") == 0
    assert body.state["missing"] == {symbol: True for symbol in SYMBOLS}


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【fundamental_source｜下游传播与确定性复跑｜合｜R-F04-113】

    data.fundamental 事件真实投递 {data.snapshotter, factor.turnover,
    factor.liquidity}（trace bodies＝引擎订阅表）；快照器累计 16；复跑
    等价（R-F01-071 全状态摘要）。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.fundamental_source", "data.fundamental")
    subscribers = set(graph.engine.subscription_table["data.fundamental"])
    assert subscribers == {"data.snapshotter", "factor.turnover", "factor.liquidity"}
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["sources"]["data.fundamental"]["count"] == 16
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
