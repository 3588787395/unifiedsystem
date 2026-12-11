# -*- coding: utf-8 -*-
"""calendar（交易日历）统一体完整测试——B03 clock 域 1/3。

r_specific：R-F04-117（交易日历节拍：interval 2.4 定时发布 market.session，
会话索引权威连续）；R-F04-218（会话时间戳可溯源：state/stats 的 _round(6)
口径与快照复跑等价）。通用池 GR-DOMAIN-clock 由 harness 级断言承载（真实
装配/定时注册/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 clock.calendar（params 空，工厂缺省
    interval 2.4）。
§2 全系统上下文：真实 95 体图全量运行，链路
    timer.ticks(clock.calendar) → clock.calendar → market.session
    → 6 个数据源 → 全图流水线。
§3 功能面：会话节拍（step=1.2 下每 2 帧一会话）、前四会话 ts 精确、
    浮点漂移下 index/计数权威、payload {open/index/ts} 形态、
    下游六源投递、长跑 30 会话、确定性复跑。
"""
import pytest

from bodies.business import CalendarBody
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest

# 探针标定的会话 ts 序列（step=1.2 累进、interval=2.4；k>4 后浮点漂移，
# 禁用 2.4*k 直算）
SESSION_TS = [
    2.4, 4.8, 7.2, 9.6,
    13.199999999999998, 15.599999999999996, 17.999999999999996,
    20.399999999999995, 22.799999999999994, 25.199999999999992,
    27.59999999999999, 29.99999999999999, 32.39999999999999,
    33.599999999999994,
    36.0, 38.400000000000006, 40.80000000000001,
    43.20000000000002, 45.60000000000002, 48.00000000000003,
    50.400000000000034, 52.80000000000004, 55.200000000000045,
    57.60000000000005, 60.00000000000006, 62.40000000000006,
    64.80000000000007, 67.20000000000007, 69.60000000000008,
    72.00000000000009,
]

SESSION_SUBSCRIBERS = {
    "data.alt_source", "data.corporate_action_source",
    "data.fundamental_source", "data.index_constituent_source",
    "data.macro_source", "data.market_source",
}


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clock.calendar":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clock.calendar 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【calendar｜DSL 实例与定时注册｜正｜R-F04-117】

    真实配置实例：params 空（工厂缺省 interval 2.4）；初始状态零值；
    timer_registrations 注册 market_tick/2.4/无限期；t0 定时注册表即有
    条目（next=2.4，end_time=ENDLESS）。
    """
    node = _node()
    assert not (node.get("params") or {})
    assert node["subscribe"] == ["timer.ticks"]
    assert node["produce"] == ["market.session"]
    graph = full_graph
    body = graph.body("clock.calendar")
    assert isinstance(body, CalendarBody)
    assert body.interval == 2.4
    assert body.state == {"ticks": 0, "sessions": 0, "last_ts": 0.0}
    assert body.out_kinds == ["market.session"]
    assert body.filters == {"timer.ticks": {"subject": ["clock.calendar"]}}
    assert body.timer_registrations() == [
        {"body_id": "clock.calendar", "kind": "market_tick",
         "interval": 2.4, "end_time": None},
    ]
    entries = {(e["body"], e["kind"]): e for e in graph.timer_entries()}
    assert ("clock.calendar", "market_tick") in entries
    entry = entries[("clock.calendar", "market_tick")]
    assert entry["next"] == 2.4
    assert entry["interval"] == 2.4
    assert entry["end_time"] == 1e18  # ENDLESS


def test_session_cadence_first_four_exact(full_graph):
    """【calendar｜前四会话节拍精确｜正｜R-F04-117】

    10 帧＝4 会话（每 2 帧一会话）：ts 与探针标定序列完全一致（前 4 项
    2.4/4.8/7.2/9.6——注意 2.4*3 在浮点下为 7.199999999999999，禁直算）；
    payload {open: True, index: k, ts}；subject 固定 "CN"；state 与 stats
    完全一致（last_ts 9.6）。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("clock.calendar", "market.session")
    assert len(events) == 4
    assert graph.pushed("market.session") == 4
    for k, record in enumerate(events, start=1):
        payload = record["envelope"]["payload"]
        assert record["envelope"]["ts"] == SESSION_TS[k - 1]
        assert record["subject"] == "CN"
        assert payload == {"open": True, "index": k, "ts": SESSION_TS[k - 1]}
        assert record["status"] == "processed"
    body = graph.body("clock.calendar")
    assert body.state == {"ticks": 4, "sessions": 4, "last_ts": 9.6}
    assert body.stats() == {"ticks": 4, "sessions": 4, "last_ts": 9.6}


def test_session_drift_index_authority(full_graph):
    """【calendar｜浮点漂移下索引权威｜正｜R-F04-117】

    60 帧＝30 会话：ts 序列与探针标定完全一致（k>4 后 2.4k 不可直算）；
    index 恒 1..30 连续权威；stats.last_ts 为 _round(6) 口径（72.0）而
    state.last_ts 保留原始漂移值（72.00000000000009）。
    """
    graph = full_graph
    graph.run(60)
    events = graph.events_of_body("clock.calendar", "market.session")
    assert len(events) == 30
    assert graph.pushed("market.session") == 30
    for k, record in enumerate(events, start=1):
        payload = record["envelope"]["payload"]
        assert record["envelope"]["ts"] == SESSION_TS[k - 1]
        assert payload["index"] == k
        assert payload["open"] is True
        assert payload["ts"] == SESSION_TS[k - 1]
    body = graph.body("clock.calendar")
    assert body.state == {
        "ticks": 30, "sessions": 30, "last_ts": SESSION_TS[-1],
    }
    assert body.stats() == {"ticks": 30, "sessions": 30, "last_ts": 72.0}


def test_mid_run_snapshot_consistency(full_graph):
    """【calendar｜中途快照口径一致｜正｜R-F04-218】

    28 帧＝14 会话：ts 序列前 14 项与标定一致；stats.last_ts 33.6
    （_round(6)）对 state.last_ts 33.599999999999994（原始漂移）。
    """
    graph = full_graph
    graph.run(28)
    events = graph.events_of_body("clock.calendar", "market.session")
    assert len(events) == 14
    assert [r["envelope"]["ts"] for r in events] == SESSION_TS[:14]
    body = graph.body("clock.calendar")
    assert body.state["sessions"] == 14
    assert body.state["last_ts"] == SESSION_TS[13]
    assert body.stats()["last_ts"] == 33.6


def test_market_session_downstream_delivery(full_graph):
    """【calendar｜下游投递六源｜合｜R-F04-117】

    market.session 真实投递 6 个数据源（trace bodies＝引擎订阅表）；
    每条事件 status processed。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("clock.calendar", "market.session")
    subscribers = set(graph.engine.subscription_table["market.session"])
    assert subscribers == SESSION_SUBSCRIBERS
    for record in events:
        assert set(record["bodies"]) == subscribers
        assert record["status"] == "processed"


def test_quiet_before_first_beat(full_graph):
    """【calendar｜首拍前静默｜反｜R-F04-117】

    1 帧（无定时触发）：零事件、零会话、last_ts 0.0。
    """
    graph = full_graph
    graph.run(1)
    body = graph.body("clock.calendar")
    assert graph.events_of_body("clock.calendar", "market.session") == []
    assert graph.pushed("market.session") == 0
    assert body.state == {"ticks": 0, "sessions": 0, "last_ts": 0.0}
    assert body.stats() == {"ticks": 0, "sessions": 0, "last_ts": 0.0}


def test_determinism_replay(full_graph, make_graph):
    """【calendar｜确定性复跑｜合｜R-F04-218】

    同 DSL/seed 从零复跑 20 帧全状态摘要一致（R-F01-071 快照复放等价）。
    """
    graph = full_graph
    graph.run(20)
    assert graph.events_of_body("clock.calendar", "market.session")
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == graph.digest()
