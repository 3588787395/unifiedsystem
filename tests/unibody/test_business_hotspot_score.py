# -*- coding: utf-8 -*-
"""business_hotspot_score（业务热点打分）统一体完整测试——B02 13/13。

r_specific：空（通用池类型，tag 用 GR-DOMAIN-clean/R-F10-010（装配）、
    GR-STREAM、GR-LIFECYCLE、GR-TELEMETRY、GR-PERF/R-F02-406）。

§1 真实配置：BUSINESS_DSL 复合体 clean.hotspot 子体 market.hotspot_score
    （type business_hotspot_score：订阅 field.update.delta + timer.ticks、
    产出 field.update；filter timer.ticks subject 双白名单；复合体
    timers score.tick interval 3.6 折叠代理
    market.hotspot_score::score.tick）。
§2 全系统上下文：折叠态复合体——引擎只调父体，Tmr 走父体 filter
    （subject clean.hotspot）+ 代理表路由子体；delta 下一帧回投父体后
    按 dispatch 表路由子体；子体 state 由父体 children 段承载。
§3 功能面：delta 打分转发（score round4、price round6、last 覆盖）、
    score.tick 到时重发 last（空 last 跳过）、Tmr 分支 ts=到时时刻、
    fu 九事件序（@10 = 8 转发 + 1 重发）、长跑重发收口（@40 68+11）、
    确定性复放。
"""
import copy

import pytest

from bodies.business import BusinessHotspotScore
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest
from sdk.composite import CompositeBody


def _comp(graph):
    return graph.body("clean.hotspot")


def _score_state(graph):
    return _comp(graph).state["children"]["market.hotspot_score"]


def _score_of(payload):
    """热点分第二源：|close-open|/open×100 + volume/5000，round4。"""
    open_price = float(payload["open"])
    close = float(payload["close"])
    volume = float(payload["volume"])
    return round(abs(close - open_price) / open_price * 100.0
                 + volume / 5000.0, 4)


def _clock(frames, step=1.2):
    """BacktestClock 第二源：step 逐帧累加（非乘法）。"""
    now = 0.0
    for _ in range(int(frames)):
        now += step
    return now


def test_dsl_instance_and_wiring(full_graph):
    """【business_hotspot_score｜DSL 实例与装配｜合｜GR-DOMAIN-clean/R-F10-010】

    打分子体逐字段：双订阅、产出、out_kinds、timer.ticks 双白名单
    filter、折叠代理与父体 timer filter、定时器注册表。
    """
    graph = full_graph
    comp = _comp(graph)
    assert isinstance(comp, CompositeBody)
    score = comp.child_table["market.hotspot_score"]
    assert isinstance(score, BusinessHotspotScore)
    # DSL 子节点 subscribe 声明覆盖类默认（_apply_common L156-157）：
    # 类默认含 timer.ticks，DSL 收窄为仅 field.update.delta——timer.ticks
    # 订阅由折叠态复合体承载（父体 filter+代理路由子体）。
    assert score.subscribe == ["field.update.delta"]
    assert BusinessHotspotScore().subscribe == [
        "field.update.delta", "timer.ticks"]
    assert score.produce == ["field.update"]
    assert score.out_kinds == ["field.update"]
    assert score.filters == {
        "timer.ticks": {
            "subject": ["market.hotspot_score", "clean.hotspot"],
        },
    }
    assert score.state == {"scored": 0, "last": {}}
    assert comp.filters == {"timer.ticks": {"subject": ["clean.hotspot"]}}
    assert comp.timer_proxy == {
        "market.hotspot_score::score.tick": {
            "child": "market.hotspot_score", "kind": "score.tick"},
    }
    entries = graph.timer_entries()
    tick = [e for e in entries
            if e["kind"] == "market.hotspot_score::score.tick"]
    assert len(tick) == 1 and tick[0]["interval"] == 3.6
    assert tick[0]["body"] == "clean.hotspot"


def test_quiet_before_first_delta(full_graph):
    """【business_hotspot_score｜静默空批｜正｜GR-LIFECYCLE】

    无 delta 时零打分零转发；到时也不产出。
    """
    graph = full_graph
    graph.run(1)
    assert _score_state(graph) == {"scored": 0, "last": {}}
    assert graph.pushed("field.update") == 0


def test_live_score_and_last(full_graph):
    """【business_hotspot_score｜活数据打分与 last 覆盖｜正｜GR-TELEMETRY】

    @10 打分 8 条（delta 批次 1-2）：last 覆盖为批次 2 末条记录
    （score/price 第二源）；fu 9 条。
    """
    graph = full_graph
    graph.run(10)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    assert len(clean) >= 8
    last_src = clean[7]["envelope"]["payload"]
    state = _score_state(graph)
    assert state["scored"] == 8
    assert state["last"] == {
        "id": last_src["id"],
        "score": _score_of(last_src),
        "price": round(float(last_src["close"]), 6),
    }
    assert graph.pushed("field.update") == 9


def test_fu_event_sequence(full_graph):
    """【business_hotspot_score｜转发九事件序与到时重发｜正｜GR-STREAM】

    @10 fu = 4 转发（ts=clean 批次 1 ts）+ 1 重发（ts=时钟 10 帧累加值、
    负载=批次 1 末条）+ 4 转发（批次 2）：逐条负载/subject/ts 第二源。
    """
    graph = full_graph
    graph.run(10)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    fu = graph.events_of_body("market.hotspot_score", "field.update")
    assert len(fu) == 9
    expected = []
    for record in clean[:8]:
        payload = record["envelope"]["payload"]
        expected.append({
            "id": payload["id"], "score": _score_of(payload),
            "price": round(float(payload["close"]), 6),
        })
    resend_src = clean[3]["envelope"]["payload"]
    expected_order = (
        [(expected[i], clean[i]["envelope"]["ts"]) for i in range(4)]
        + [({"id": resend_src["id"], "score": _score_of(resend_src),
             "price": round(float(resend_src["close"]), 6)},
           _clock(10))]
        + [(expected[i], clean[i]["envelope"]["ts"]) for i in range(4, 8)]
    )
    assert len(expected_order) == 9
    for event, (payload, ts) in zip(fu, expected_order):
        assert event["envelope"]["payload"] == payload
        assert event["envelope"]["ts"] == ts
        assert event["envelope"]["subject"] == payload["id"]
        assert event["envelope"]["meta"] == {"body": "market.hotspot_score"}


def test_resend_gate_empty_last(full_graph):
    """【business_hotspot_score｜空 last 重发门｜反｜GR-LIFECYCLE】

    score.tick 帧序 4/7/10：前两次到时 last 为空跳过（fu 0），第三次
    起有 last 才重发——@7 fu 仍 0，@10 fu 9。
    """
    graph = full_graph
    graph.run(7)
    assert _score_state(graph) == {"scored": 0, "last": {}}
    assert graph.pushed("field.update") == 0  # 帧序 4/7 两次到时空转
    graph.run(3)
    assert _score_state(graph)["scored"] == 8
    assert graph.pushed("field.update") == 9  # 帧序 10 到时重发 1 条


def test_timer_entry_advance(full_graph):
    """【business_hotspot_score｜定时器 next 推进｜合｜GR-TELEMETRY】

    到时注册 next=3.6；@10（3 次到时 4/7/10 后）next=14.4。
    """
    graph = full_graph
    tick = [e for e in graph.timer_entries()
            if e["kind"] == "market.hotspot_score::score.tick"]
    assert tick[0]["next"] == 3.6
    graph.run(10)
    tick = [e for e in graph.timer_entries()
            if e["kind"] == "market.hotspot_score::score.tick"]
    assert tick[0]["next"] == 14.4


def test_long_run_40_frames(full_graph):
    """【business_hotspot_score｜长跑重发收口｜正｜GR-TELEMETRY】

    @40 打分 68、fu = 68 转发 + 11 次到时重发 = 79；last 为第 17 批
    末条（第二源）。
    """
    graph = full_graph
    graph.run(40)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    batch17 = clean[-8:-4]
    assert len(batch17) == 4
    state = _score_state(graph)
    assert state["scored"] == 68
    last_src = batch17[3]["envelope"]["payload"]
    assert state["last"] == {
        "id": last_src["id"], "score": _score_of(last_src),
        "price": round(float(last_src["close"]), 6),
    }
    assert graph.pushed("field.update") == 79  # 68 + 11 次重发


def test_determinism_replay(make_graph, full_graph):
    """【business_hotspot_score｜确定性重放｜合｜GR-PERF/R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
