# -*- coding: utf-8 -*-
"""corporate_action_source（公司行为源）统一体完整测试——B01 data 域 3/9。

r_specific：R-F04-116（公司行为接入：公告/生效两阶段）、R-F04-202
（公司行为→持仓域事件传播）。通用池 GR-DOMAIN-data 由 harness 级断言
承载（真实装配/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 data.corporate_action_source
    （params={"period": 8, "horizon": 2}）。
§2 全系统上下文：真实 94 体图全量运行，链路
    market.session → data.corporate_action_source → data.corporate_action
    → {data.snapshotter, feature.event, position.corporate_action}。
§3 功能面：公告日历（slot 哈希 × period）、action 轮换（dividend/
    split/delisting）、cash/ratio 规则、生效延迟 horizon、同标的不重叠、
    pending/processed 状态、参数校验。
"""
import hashlib

import pytest

from bodies.business import CorporateActionSourceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest

SYMBOLS = ("600000.SH", "000001.SZ", "600519.SH", "000858.SZ")
ACTIONS = ("dividend", "split", "delisting")
# 第二源：sha256 槽位复算（探针标定一致）
EXPECTED_SLOTS = {"600000.SH": 6, "000001.SZ": 2, "600519.SH": 3, "000858.SZ": 0}


def _slot_of(symbol):
    return int(hashlib.sha256(symbol.encode("utf-8")).hexdigest()[:8], 16) % 8


def _announced_indices(symbol, period=8, horizon=2, upto=19):
    """第二源复算：index≤upto 内该标的的公告拍（不重叠窗口下逐笔累进）。"""
    out = []
    index = 1
    while index <= upto:
        if index % period == _slot_of(symbol) % period:
            out.append(index)
            index += period  # 公告后 horizon 生效期内不重复公告（period>horizon）
            continue
        index += 1
    return out


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "data.corporate_action_source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 data.corporate_action_source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【corporate_action_source｜DSL 实例与装配｜正｜R-F04-116】

    真实配置实例：params period=8/horizon=2；初始状态 pending 空、
    processed 空、零事件；订阅 market.session 产出 data.corporate_action。
    """
    node = _node()
    assert node["params"] == {"period": 8, "horizon": 2}
    assert node["subscribe"] == ["market.session"]
    assert node["produce"] == ["data.corporate_action"]
    graph = full_graph
    body = graph.body("data.corporate_action_source")
    assert isinstance(body, CorporateActionSourceBody)
    assert body.state["period"] == 8 and body.state["horizon"] == 2
    assert body.state["pending"] == {} and body.state["processed"] == []
    assert body.state["events"] == 0 and body.state["passed"] == 0
    for symbol in SYMBOLS:  # 第二源槽位
        assert _slot_of(symbol) == EXPECTED_SLOTS[symbol]


def test_announcement_calendar_and_action_rules(make_graph):
    """【corporate_action_source｜公告日历与行为规则｜正｜R-F04-116】

    40 帧＝19 会话：每标的公告拍＝slot 哈希日历（i%8==slot%8）第二源
    复算；action 按 (i//8)%3 轮换；dividend→cash 0.05/ratio 1.0、
    split→cash 0.0/ratio 2.0、delisting→cash 0.0/ratio 0.0；
    effective_index=i+horizon；as_of=公告拍 ts。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.corporate_action_source", "data.corporate_action")
    announced = [r["envelope"]["payload"] for r in events
                 if r["envelope"]["payload"]["status"] == "announced"]
    # 探针标定：19 会话内共 10 笔公告
    expected_announced = []
    for symbol in SYMBOLS:
        for index in _announced_indices(symbol, upto=19):
            expected_announced.append((symbol, index))
    assert len(announced) == len(expected_announced) == 10
    seen = {(p["id"], p["effective_index"] - 2) for p in announced}
    assert seen == set(expected_announced)
    for payload in announced:
        index = payload["effective_index"] - 2
        action = ACTIONS[(index // 8) % 3]
        assert payload["action"] == action
        assert payload["cash"] == (0.05 if action == "dividend" else 0.0)
        assert payload["ratio"] == {"dividend": 1.0, "split": 2.0, "delisting": 0.0}[action]
        assert payload["effective_index"] == index + 2
    body = graph.body("data.corporate_action_source")
    assert body.state["events"] == 18  # 10 公告 + 8 生效（探针标定）


def test_effective_transition_and_pending(make_graph):
    """【corporate_action_source｜生效转移与待生效表｜正｜R-F04-116/R-F04-202】

    40 帧：生效拍（i+2 ≤ 19）逐笔记入 processed 并产 effective 事件
    （payload 同 id/action/as_of，status 翻转）；未到生效拍留 pending。
    探针标定：processed=8、pending=2（000001.SZ 退市 eff20、
    600519.SH 退市 eff21）。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.corporate_action_source", "data.corporate_action")
    effective = [r for r in events if r["envelope"]["payload"]["status"] == "effective"]
    assert len(effective) == 8  # 探针标定
    body = graph.body("data.corporate_action_source")
    assert len(body.state["processed"]) == 8
    assert set(body.state["pending"]) == {"000001.SZ", "600519.SH"}
    for record in body.state["pending"].values():
        assert record["action"] == "delisting"
    for record in body.state["processed"]:
        assert record["status"] == "effective"
    # 每笔生效事件与公告事件同 id/action/effective_index 配对
    announced_by_key = {(p["id"], p["effective_index"]): p
                        for p in (r["envelope"]["payload"] for r in events)
                        if p["status"] == "announced"}
    for record in effective:
        payload = record["envelope"]["payload"]
        source = announced_by_key[(payload["id"], payload["effective_index"])]
        assert payload["action"] == source["action"]
        assert payload["as_of"] == source["as_of"]
        assert payload["cash"] == source["cash"] and payload["ratio"] == source["ratio"]


def test_non_overlap_per_symbol(make_graph):
    """【corporate_action_source｜同标的不重叠｜正｜R-F04-116】

    同标的上笔未生效不公告新笔：每标的公告拍序列相邻间隔恰为 period
    （8），且不存在两笔 pending 同标的。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.corporate_action_source", "data.corporate_action")
    per_symbol = {}
    for record in events:
        payload = record["envelope"]["payload"]
        per_symbol.setdefault(payload["id"], set()).add(payload["effective_index"])
    for symbol, eff_indices in per_symbol.items():
        ordered = sorted(eff_indices)
        gaps = [b - a for a, b in zip(ordered, ordered[1:])]
        assert all(gap == 8 for gap in gaps), (symbol, ordered)
    body = graph.body("data.corporate_action_source")
    assert len(set(body.state["pending"])) == len(body.state["pending"])


@pytest.mark.parametrize("params,pattern", [
    ({"period": 0}, "公告周期必须是正整数"),
    ({"horizon": 0}, "生效延迟必须是正整数"),
    ({"period": "8"}, "公告周期必须是正整数"),
    ({"horizon": True}, "生效延迟必须是正整数"),
])
def test_params_validation_rejected(make_graph, params, pattern):
    """【corporate_action_source｜period/horizon 非法｜反｜R-F04-116】

    period/horizon 非正整数（0/字符串/布尔）整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.corporate_action_source", params=params)
    with pytest.raises(ConfigError, match=pattern):
        make_graph(dsl=dsl)


@pytest.mark.parametrize("bad_symbols", [[], [" "], [123]])
def test_symbols_validation_rejected(make_graph, bad_symbols):
    """【corporate_action_source｜symbols 非法｜反｜R-F04-116】

    标的列表空/空白项/非字符串整图编译即拒（ConfigError）。
    """
    dsl = dsl_variant("data.corporate_action_source", params={"symbols": bad_symbols})
    with pytest.raises(ConfigError, match="公司行为标的列表"):
        make_graph(dsl=dsl)


def test_variant_period_horizon(make_graph):
    """【corporate_action_source｜参数变体 period=4/horizon=1｜正｜R-F04-116】

    DSL 变体仅改被聚焦节点（整图照跑）：公告日历按 period=4、生效拍
    i+1 推进；20 帧＝9 会话内公告集合第二源复算命中。
    """
    dsl = dsl_variant("data.corporate_action_source",
                      params={"period": 4, "horizon": 1})
    graph = make_graph(dsl=dsl)
    graph.run(20)  # 会话 1-9 已交付
    events = graph.events_of_body("data.corporate_action_source", "data.corporate_action")
    announced = [r["envelope"]["payload"] for r in events
                 if r["envelope"]["payload"]["status"] == "announced"]
    expected = {(symbol, index) for symbol in SYMBOLS
                for index in _announced_indices(symbol, period=4, horizon=1, upto=9)}
    got = {(p["id"], p["effective_index"] - 1) for p in announced}
    assert got == expected
    for payload in announced:
        index = payload["effective_index"] - 1
        assert payload["action"] == ACTIONS[(index // 4) % 3]


def test_quiet_before_first_session(full_graph):
    """【corporate_action_source｜首会话前静默｜反｜R-F04-116】

    1 帧（无会话）：零事件、pending/processed 均空。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("data.corporate_action_source")
    assert graph.events_of_body("data.corporate_action_source", "data.corporate_action") == []
    assert body.state["events"] == 0 and body.state["passed"] == 0
    assert graph.pushed("data.corporate_action") == 0


def test_downstream_propagation_and_determinism(make_graph):
    """【corporate_action_source｜下游传播与确定性复跑｜合｜R-F04-202/R-F04-116】

    data.corporate_action 事件真实投递 {data.snapshotter, feature.event,
    position.corporate_action}（trace bodies＝引擎订阅表）；持仓域
    position.corporate_action 体状态随事件推进；复跑等价（R-F01-071）。
    """
    graph = make_graph()
    graph.run(40)
    events = graph.events_of_body("data.corporate_action_source", "data.corporate_action")
    subscribers = set(graph.engine.subscription_table["data.corporate_action"])
    assert subscribers == {"data.snapshotter", "feature.event", "position.corporate_action"}
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"
    # 下游状态推进：快照器累计公司行为流 18（探针标定）；持仓域体的
    # 深度行为属 position 域批次，此处以 trace 投递为传播证据。
    snapshotter = graph.body("data.snapshotter")
    assert snapshotter.state["sources"]["data.corporate_action"]["count"] == 18
    assert replay_digest(make_graph, BUSINESS_DSL, 40) == graph.digest()
