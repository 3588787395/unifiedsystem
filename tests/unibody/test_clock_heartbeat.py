# -*- coding: utf-8 -*-
"""clock_heartbeat（心跳时钟体）统一体完整测试——B03 clock 域 2/3。

r_specific：空（domain-batch-plan B03：本类型无专属需求，由通用池
GR-DOMAIN-clock/GR-LIFECYCLE/GR-STREAM 覆盖——harness 级断言承载真实
装配/定时注入/事件溯源/流统计/确定性复跑）。

§1 真实配置：BUSINESS_DSL 实例节点 clock.heartbeat（type clock_heartbeat，
    role container，params 空）；类体 bodies.demo.DemoClock。
§2 全系统上下文：真实 95 体图全量运行；心跳定时不由统一体自身注册
    （DemoClock 无 timer_registrations），由 backtest.runner
    register_system_timers 的 CLOCK_BODY 分支注入（kind clock.tick、
    interval 1.2、end_time CLOCK_SPAN=120.0）。
§3 功能面：每帧一拍、注入注册表形态、零产出纯消费、end_time 停续订
    封顶（105 帧饱和 99 拍）、确定性复跑。
"""
import pytest

from bodies.demo import DemoClock
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clock.heartbeat":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clock.heartbeat 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【clock_heartbeat｜DSL 实例与装配｜正｜GR-DOMAIN-clock】

    真实配置实例：type clock_heartbeat、role container、subscribe
    timer.ticks、produce 空、params 空；类体 DemoClock；初始 state
    {"ticks": 0}；订阅过滤 subject 自身。
    """
    node = _node()
    assert node["type"] == "clock_heartbeat"
    assert node["role"] == "container"
    assert node["subscribe"] == ["timer.ticks"]
    assert node["produce"] == []
    assert not (node.get("params") or {})
    graph = full_graph
    body = graph.body("clock.heartbeat")
    assert isinstance(body, DemoClock)
    assert body.state == {"ticks": 0}
    assert body.produce == []
    assert body.filters == {"timer.ticks": {"subject": ["clock.heartbeat"]}}
    assert "clock.heartbeat" in graph.engine.subscription_table["timer.ticks"]


def test_heartbeat_timer_injected_by_runner(full_graph):
    """【clock_heartbeat｜心跳定时由 runner 注入｜合｜GR-DOMAIN-clock】

    DemoClock 自身无 timer_registrations（定时全靠 register_system_timers
    的 CLOCK_BODY 分支）；t0 注册表除 pool/clean 等业务定时外，存在注入
    条目 {kind clock.tick, next 1.2, interval 1.2, end_time 120.0}，与
    日历（market_tick/2.4/ENDLESS）、时间源（clock_tick/1.2/ENDLESS）并存。
    """
    graph = full_graph
    body = graph.body("clock.heartbeat")
    assert not hasattr(body, "timer_registrations")
    entries = {(e["body"], e["kind"]): e for e in graph.timer_entries()}
    heartbeat = entries[("clock.heartbeat", "clock.tick")]
    assert heartbeat["next"] == 1.2
    assert heartbeat["interval"] == 1.2
    assert heartbeat["end_time"] == 120.0  # CLOCK_SPAN（区别于 ENDLESS）
    calendar = entries[("clock.calendar", "market_tick")]
    assert calendar["interval"] == 2.4
    assert calendar["end_time"] == 1e18
    source = entries[("clock.source", "clock_tick")]
    assert source["interval"] == 1.2
    assert source["end_time"] == 1e18


def test_ticks_follow_frames(full_graph):
    """【clock_heartbeat｜每帧心跳计数｜正｜GR-DOMAIN-clock】

    34 帧＝34 拍：Tmr 事件（kind timer.tick、subject clock.heartbeat）
    定时相产出当帧分派相消费；state.ticks 与 Tmr 事件数一致、全部
    processed 且投递 timer.ticks 全部订阅者（clock.heartbeat 与
    view.dynamic_graph——business_graph.py L1934-1939 订阅表）。
    """
    graph = full_graph
    graph.run(34)
    ticks = graph.trace_events(kind="timer.tick")
    heartbeat = [r for r in ticks if r["subject"] == "clock.heartbeat"]
    assert len(heartbeat) == 34
    body = graph.body("clock.heartbeat")
    assert body.state == {"ticks": 34}
    for record in heartbeat:
        assert record["status"] == "processed"
        assert record["bodies"] == ["clock.heartbeat", "view.dynamic_graph"]


def test_zero_produce_pure_consumer(full_graph):
    """【clock_heartbeat｜零产出纯消费｜反｜GR-STREAM】

    心跳体不产出任何事件（produce 空、_count 返回 []）：全 trace 无
    meta.body=clock.heartbeat 的产出事件；作为纯消费者只订阅 timer.ticks
    （自身 subject 过滤）。
    """
    graph = full_graph
    graph.run(12)
    produced = 0
    for record in graph.trace_events():
        meta = record["envelope"].get("meta") or {}
        if meta.get("body") == "clock.heartbeat":
            produced += 1
    assert produced == 0
    body = graph.body("clock.heartbeat")
    assert body.state == {"ticks": 12}
    assert body.produce == []
    assert "clock.heartbeat" in graph.engine.subscription_table["timer.ticks"]


def test_end_time_gate_saturation(full_graph):
    """【clock_heartbeat｜end_time 停续订封顶｜正｜GR-DOMAIN-clock】

    105 帧：第 100 拍续订后 next_ts=120.00000000000001 > end_time 120.0
    不再续订——心跳饱和 99 拍；对照时钟源（ENDLESS 无限）105 拍、日历
    52 会话照常推进。
    """
    graph = full_graph
    graph.run(105)
    body = graph.body("clock.heartbeat")
    assert body.state == {"ticks": 99}
    heartbeat = [r for r in graph.trace_events(kind="timer.tick")
                 if r["subject"] == "clock.heartbeat"]
    assert len(heartbeat) == 99
    source = graph.body("clock.source")
    assert source.state["ticks"] == 105
    calendar = graph.body("clock.calendar")
    assert calendar.state["sessions"] == 52
    assert source.state["ticks"] > body.state["ticks"]  # 封顶语义


def test_determinism_replay(full_graph, make_graph):
    """【clock_heartbeat｜确定性复跑｜合｜GR-LIFECYCLE】

    同 DSL/seed 从零复跑 20 帧全状态摘要一致（R-F01-071 快照复放等价）。
    """
    graph = full_graph
    graph.run(20)
    assert graph.body("clock.heartbeat").state == {"ticks": 20}
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == graph.digest()
