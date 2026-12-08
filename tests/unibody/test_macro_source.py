# -*- coding: utf-8 -*-
"""macro_source（宏观数据源）统一体完整测试——B01 data 域 6/9。

r_specific：R-F04-115（宏观接入：利率/通胀/PMI/汇率发布日历）。通用池
GR-DOMAIN-data 由 harness 级断言承载（真实装配/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 data.macro_source（params 空，工厂
    缺省 INDICATORS 四指标）。
§2 全系统上下文：真实 94 体图全量运行，链路
    market.session → data.macro_source → data.macro
    → {data.snapshotter, feature.event, signal.timing}。
§3 功能面：发布日历轮换（index%4 槽位）、数值确定性合成与取值域、
    latest/calendar 状态、indicators 参数、指标配置校验。
"""
import hashlib

import pytest

from bodies.business import MacroSourceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

INDICATORS = (
    ("rate", 0.02, 0.05, "ratio"),
    ("inflation", 0.0, 0.03, "ratio"),
    ("pmi", 48.0, 52.0, "index"),
    ("fx", 6.0, 7.3, "cny_usd"),
)
# 探针标定（10 帧＝4 会话）：首拍 inflation（槽位 1＝index%4）
EXPECTED_FIRST_CYCLE = ("inflation", "pmi", "fx", "rate")


def _value_of(name, release_index, rows=INDICATORS):
    """第二源重算（R-F04-115：指标/批次哈希→[low,high) 确定值）。"""
    low, high = next((row[1], row[2]) for row in rows if row[0] == name)
    digest = int(
        hashlib.sha256(("%s/%d" % (name, release_index // len(rows))).encode("utf-8")).hexdigest()[:8],
        16,
    )
    return round(low + (digest % 1000) / 1000.0 * (high - low), 6)


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.macro_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.macro_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【macro_source｜DSL 实例与装配｜正｜R-F04-115】

    真实配置实例：params 空（缺省四指标）；初始状态 latest 空、
    calendar 槽位表 {rate:0, inflation:1, pmi:2, fx:3}；订阅
    market.session 产出 data.macro。
    """
    node = _node()
    assert not (node.get("params") or {})
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["data.macro"]
    graph = full_graph
    body = graph.body("data.macro_source")
    assert isinstance(body, MacroSourceBody)
    assert [tuple(row) for row in body.state["indicators"]] == [tuple(row) for row in INDICATORS]
    assert body.state["latest"] == {}
    assert body.state["calendar"] == {row[0]: slot for slot, row in enumerate(INDICATORS)}
    assert body.state["events"] == 0 and body.state["passed"] == 0
    assert body.stats() == {"indicators": 4, "latest": 0, "events": 0, "passed": 0}


def test_release_calendar_and_values(full_graph):
    """【macro_source｜发布日历与数值｜正｜R-F04-115】

    10 帧＝4 会话：每会话恰一条（槽位 index%4，首循环
    inflation→pmi→fx→rate 探针标定）；value 与 sha256 第二源重算一致
    且落取值域；unit/as_of/release_index 齐全；latest 与 calendar
    （下次发布拍＝index+4）推进。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.macro_source", "data.macro")
    assert len(events) == 4
    assert graph.pushed("data.macro") == 4
    for position, record in enumerate(events):
        payload = record["envelope"]["payload"]
        name, low, high, unit = INDICATORS[(position + 1) % 4]
        assert payload["indicator"] == name == EXPECTED_FIRST_CYCLE[position]
        assert payload["value"] == _value_of(name, position + 1)
        assert low <= payload["value"] < high
        assert payload["unit"] == unit
        assert payload["release_index"] == position + 1
        assert payload["as_of"] == pytest.approx(2.4 * (position + 1), abs=1e-6)
        assert record["envelope"]["subject"] == name
        assert record["status"] == "processed"
    body = graph.body("data.macro_source")
    assert body.state["latest"] == {
        "inflation": _value_of("inflation", 1),
        "pmi": _value_of("pmi", 2),
        "fx": _value_of("fx", 3),
        "rate": _value_of("rate", 4),
    }
    assert body.state["calendar"] == {"rate": 8, "inflation": 5, "pmi": 6, "fx": 7}
    assert body.state["events"] == 4 and body.state["passed"] == 4


def test_long_run_latest_values(make_graph):
    """【macro_source｜长程 latest 收敛｜正｜R-F04-115】

    40 帧＝19 会话交付：19 条事件（每会话一条）；各指标 latest 为其
    最近一次发布值（发布槽位 index%4：inflation@17、pmi@18、fx@19、
    rate@16，批次值第二源重算，探针标定锚点核对）。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.macro_source", "data.macro")
    assert len(events) == 19
    body = graph.body("data.macro_source")
    expected_latest = {
        "inflation": _value_of("inflation", 17),  # 17%4=1 槽位
        "pmi": _value_of("pmi", 18),  # 18%4=2
        "fx": _value_of("fx", 19),  # 19%4=3（末会话仍发布 fx）
        "rate": _value_of("rate", 16),  # 16%4=0
    }
    assert body.state["latest"] == expected_latest
    assert body.state["events"] == 19
    # 探针标定锚点
    assert expected_latest["inflation"] == 0.0132
    assert expected_latest["pmi"] == 50.884
    assert expected_latest["fx"] == 6.0728
    assert expected_latest["rate"] == 0.03716


def test_indicators_variant(make_graph):
    """【macro_source｜indicators 参数变体｜正｜R-F04-115】

    DSL 变体仅改被聚焦节点（整图照跑）：单指标每会话发布，value 落
    [low,high) 第二源重算；发布批次按 index//1 递增。
    """
    rows = [["gdp_yoy", 4.0, 6.5, "pct"]]
    dsl = dsl_variant("data.macro_source", params={"indicators": rows})
    graph = make_graph(dsl=dsl)
    graph.run(8)  # 3 会话已交付
    events = graph.events_of_body("data.macro_source", "data.macro")
    assert len(events) == 3
    for position, record in enumerate(events):
        payload = record["envelope"]["payload"]
        digest = int(
            hashlib.sha256(("gdp_yoy/%d" % (position + 1)).encode("utf-8")).hexdigest()[:8],
            16,
        )
        expected = round(4.0 + (digest % 1000) / 1000.0 * 2.5, 6)
        assert payload["indicator"] == "gdp_yoy"
        assert payload["value"] == expected
        assert 4.0 <= payload["value"] < 6.5
        assert payload["unit"] == "pct"
    body = graph.body("data.macro_source")
    assert len(body.state["indicators"]) == 1
    assert body.stats()["indicators"] == 1


@pytest.mark.parametrize("bad_indicators,pattern", [
    ([], "宏观指标列表必须是非空数组"),
    ([["rate"]], r"宏观指标每项必须是 \[名称, 下限, 上限, 单位\]"),
    ([["rate", 0.05, 0.02, "ratio"]], "指标配置非法"),
    ([["", 0.02, 0.05, "ratio"]], "宏观指标每项必须是"),
])
def test_indicators_validation_rejected(make_graph, bad_indicators, pattern):
    """【macro_source｜indicators 非法｜反｜R-F04-115】

    指标列表空/行形状错/上下限倒置/名称空整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.macro_source", params={"indicators": bad_indicators})
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


def test_quiet_before_first_session(full_graph):
    """【macro_source｜首会话前静默｜反｜R-F04-115】

    1 帧（无会话）：零事件、latest 空。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("data.macro_source")
    assert graph.events_of_body("data.macro_source", "data.macro") == []
    assert body.state["latest"] == {}
    assert graph.pushed("data.macro") == 0


def test_downstream_propagation_and_determinism(full_graph, make_graph):
    """【macro_source｜下游传播与确定性复跑｜合｜R-F04-115】

    data.macro 事件真实投递 {data.snapshotter, feature.event,
    signal.timing}（trace bodies＝引擎订阅表）；快照器累计 4；复跑等价
    （R-F01-071 全状态摘要）。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("data.macro_source", "data.macro")
    subscribers = set(graph.engine.subscription_table["data.macro"])
    assert subscribers == {"data.snapshotter", "feature.event", "signal.timing"}
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["sources"]["data.macro"]["count"] == 4
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
