# -*- coding: utf-8 -*-
"""clock_source（时间源算子）统一体完整测试——B03 clock 域 3/3。

r_specific：R-F01-086（时钟算子形态：每拍产出 clock.time，payload
mode/now/tick/ts）；R-F01-092（下游真实投递）；R-F01-094（节拍/模式
参数校验）；R-F02-051（backtest 模式 now=事件时间，与 BacktestClock
一致）；R-F02-173（live 模式 now=墙钟，与 LiveClock 一致）；R-F05-216
（长跑统计口径与复跑等价）。

§1 真实配置：BUSINESS_DSL 实例节点 clock.source（params {mode backtest,
    interval 1.2}，ports 声明 TimeSource）。
§2 全系统上下文：真实 95 体图全量运行，链路
    timer.ticks(clock.source) → clock.source → clock.time
    → clean.lookahead_checker。
§3 功能面：每帧一拍、now=_round(ts,6) 口径、backtest/live 双模式、
    模式与节拍校验、下游投递、长跑 60 帧、确定性复跑。
"""
import time

import pytest

from bodies.business import ClockSourceBody
from config.business_graph import BUSINESS_DSL
from config.graph import ConfigError
from conftest import dsl_variant, replay_digest


def _node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clock.source":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clock.source 节点")


def test_dsl_instance_and_wiring(full_graph):
    """【clock_source｜DSL 实例与定时注册｜正｜R-F01-086】

    真实配置实例：params {mode backtest, interval 1.2}、ports out
    TimeSource；初始状态零值；timer_registrations 注册 clock_tick/1.2/
    无限期；t0 注册表条目 {next 1.2, interval 1.2, end_time ENDLESS}。
    """
    node = _node()
    assert node["params"] == {"mode": "backtest", "interval": 1.2}
    assert node["subscribe"] == ["timer.ticks"]
    assert node["produce"] == ["clock.time"]
    assert node["ports"]["out"] == {"clock.time": {"family": "TimeSource"}}
    graph = full_graph
    body = graph.body("clock.source")
    assert isinstance(body, ClockSourceBody)
    assert body.mode == "backtest"
    assert body.interval == 1.2
    assert body.state == {"mode": "backtest", "ticks": 0, "last_now": 0.0}
    assert body.out_kinds == ["clock.time"]
    assert body.timer_registrations() == [
        {"body_id": "clock.source", "kind": "clock_tick",
         "interval": 1.2, "end_time": None},
    ]
    entries = {(e["body"], e["kind"]): e for e in graph.timer_entries()}
    entry = entries[("clock.source", "clock_tick")]
    assert entry["next"] == 1.2
    assert entry["interval"] == 1.2
    assert entry["end_time"] == 1e18  # ENDLESS


def test_per_frame_time_events(full_graph):
    """【clock_source｜每帧时间事件与四舍五入口径｜正｜R-F01-086】

    10 帧＝10 拍：每拍一条 clock.time（subject clock.source）；
    tick 1..10 连续；now=_round(ts,6)（探针标定前 6 值
    [1.2, 2.4, 3.6, 4.8, 6.0, 7.2]）；产出事件下一帧才投递（引擎
    _deliver 语义）——前 9 条 processed、第 10 条仍 queued。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("clock.source", "clock.time")
    assert len(events) == 10
    assert graph.pushed("clock.time") == 10
    now_values = []
    for k, record in enumerate(events, start=1):
        payload = record["envelope"]["payload"]
        assert record["subject"] == "clock.source"
        assert payload["mode"] == "backtest"
        assert payload["tick"] == k
        assert payload["ts"] == record["envelope"]["ts"]
        assert payload["now"] == round(payload["ts"], 6)  # _round 口径
        if k < 10:
            assert record["status"] == "processed"
        else:
            assert record["status"] == "queued"  # 本帧产出下一帧投递
        now_values.append(payload["now"])
    assert now_values[:6] == [1.2, 2.4, 3.6, 4.8, 6.0, 7.2]  # 探针标定
    body = graph.body("clock.source")
    assert body.state == {"mode": "backtest", "ticks": 10, "last_now": 12.0}
    assert body.stats() == {"mode": "backtest", "ticks": 10, "last_now": 12.0}


def test_backtest_now_equals_event_ts(full_graph):
    """【clock_source｜backtest now=事件时间｜正｜R-F02-051】

    backtest 模式 now 取 Tmr 事件 ts（与 BacktestClock 语义一致）：
    clock.time 逐帧与 Tmr（kind timer.tick、subject clock.source）一一
    对应、ts 序列一致；ts 单调且 ≈1.2k。
    """
    graph = full_graph
    graph.run(8)
    times = graph.events_of_body("clock.source", "clock.time")
    ticks = [r for r in graph.trace_events(kind="timer.tick")
             if r["subject"] == "clock.source"]
    assert len(times) == len(ticks) == 8
    assert [r["envelope"]["ts"] for r in times] == [
        r["envelope"]["ts"] for r in ticks]
    for k, record in enumerate(times, start=1):
        ts = record["envelope"]["ts"]
        assert abs(ts - 1.2 * k) <= 1e-9  # 单调节拍（容浮点累进漂移）
        payload = record["envelope"]["payload"]
        assert payload["ts"] == ts
        assert payload["now"] == round(ts, 6)


def test_live_mode_wallclock_now(make_graph):
    """【clock_source｜live 模式墙钟 now｜正｜R-F02-173】

    DSL 变体仅改 mode=live（整图照跑）：now 取墙钟（与 LiveClock 语义
    一致）且 _round(6)；ts/tick 仍随事件时间确定性推进。
    """
    dsl = dsl_variant("clock.source", params={"mode": "live"})
    graph = make_graph(dsl=dsl)
    before = time.time()
    graph.run(6)
    after = time.time()
    events = graph.events_of_body("clock.source", "clock.time")
    assert len(events) == 6
    for k, record in enumerate(events, start=1):
        payload = record["envelope"]["payload"]
        assert payload["mode"] == "live"
        assert payload["tick"] == k
        assert payload["ts"] == record["envelope"]["ts"]  # 事件时间不变
        assert before - 1.0 <= payload["now"] <= after + 1.0  # 墙钟
        assert payload["now"] > 1e9  # epoch 秒（非仿真时间）
    body = graph.body("clock.source")
    assert body.state["mode"] == "live"
    assert body.state["ticks"] == 6
    assert body.stats()["mode"] == "live"


def test_mode_and_interval_validation(make_graph):
    """【clock_source｜模式与节拍校验｜反｜R-F01-094】

    类体直构：模式非 backtest/live、节拍非正各抛 ValueError；
    DSL 变体整图编译：同一错误包装为 ConfigError（时间源配置非法）。
    """
    with pytest.raises(ValueError, match="时钟模式必须是 backtest/live"):
        ClockSourceBody(mode="bogus")
    with pytest.raises(ValueError, match="时钟节拍必须为正"):
        ClockSourceBody(interval=0.0)
    with pytest.raises(ValueError, match="时钟节拍必须为正"):
        ClockSourceBody(interval=-1.2)
    bad_mode = dsl_variant("clock.source", params={"mode": "bogus"})
    with pytest.raises(ConfigError, match="配置非法: 时钟模式必须是"):
        make_graph(dsl=bad_mode)
    bad_interval = dsl_variant("clock.source", params={"interval": 0.0})
    with pytest.raises(ConfigError, match="配置非法: 时钟节拍必须为正"):
        make_graph(dsl=bad_interval)


def test_downstream_delivery(full_graph):
    """【clock_source｜下游投递 lookahead_checker｜合｜R-F01-092】

    clock.time 唯一消费者 clean.lookahead_checker（引擎订阅表＝trace
    bodies）；前 9 条 processed；第 10 条（本帧产出）bodies 空且 queued
    ——引擎产出事件下一帧投递的当帧可见性。
    """
    graph = full_graph
    graph.run(10)
    events = graph.events_of_body("clock.source", "clock.time")
    subscribers = graph.engine.subscription_table["clock.time"]
    assert subscribers == ["clean.lookahead_checker"]
    for k, record in enumerate(events, start=1):
        if k < 10:
            assert record["bodies"] == ["clean.lookahead_checker"]
            assert record["status"] == "processed"
        else:
            assert record["bodies"] == []
            assert record["status"] == "queued"


def test_long_run_and_determinism(full_graph, make_graph):
    """【clock_source｜长跑统计与确定性复跑｜合｜R-F05-216】

    60 帧＝60 拍：state/stats {ticks 60, last_now 72.0}（探针标定）；
    复跑 20 帧全状态摘要一致（R-F01-071 快照复放等价）。
    """
    graph = full_graph
    graph.run(60)
    body = graph.body("clock.source")
    assert len(graph.events_of_body("clock.source", "clock.time")) == 60
    assert graph.pushed("clock.time") == 60
    assert body.state == {"mode": "backtest", "ticks": 60, "last_now": 72.0}
    assert body.stats() == {"mode": "backtest", "ticks": 60, "last_now": 72.0}
    other = make_graph()
    other.run(20)
    assert replay_digest(make_graph, BUSINESS_DSL, 20) == other.digest()
