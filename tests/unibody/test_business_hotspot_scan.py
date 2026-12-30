# -*- coding: utf-8 -*-
"""business_hotspot_scan（业务热点扫描）统一体完整测试——B02 12/13。

r_specific：空（通用池类型，tag 用 GR-DOMAIN-clean/R-F10-010（装配）、
    GR-DOMAIN-clean/R-F04-120（跳过门）、GR-STREAM、GR-TELEMETRY、
    GR-PERF/R-F02-406）。

§1 真实配置：BUSINESS_DSL 复合体节点 clean.hotspot（type composite，
    folded）子体 market.hotspot_scan（type business_hotspot_scan：
    订阅 market.bar.clean、产出 field.update.delta）。
§2 全系统上下文：复合体折叠态——引擎只调父体 fn，事件按 dispatch
    表路由子体（每事件一次子体调用）；子体 state 由父体 state 的
    children 段承载；活图 @10 扫描 8 条（clean 批次 1-2）。
§3 功能面：涨跌幅+量比打分（|close-open|/open×100 + volume/5000，
    round4）、hot 表滚动覆盖、open<=0 跳过门（不扫描不产出）、delta
    事件（op put + record score/price、meta.body、ts 透传）、复合体
    路由计数、长跑收口、确定性复放。
"""
import copy

import pytest

from bodies.business import BusinessHotspotScan
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest
from sdk.composite import CompositeBody


def _composite_node():
    for node in BUSINESS_DSL.get("bodies") or []:
        if node.get("id") == "clean.hotspot":
            return node
    raise AssertionError("BUSINESS_DSL 缺少 clean.hotspot 节点")


def _comp(graph):
    return graph.body("clean.hotspot")


def _scan_state(graph):
    return _comp(graph).state["children"]["market.hotspot_scan"]


def _score_of(payload):
    """热点分第二源：|close-open|/open×100 + volume/5000，round4。"""
    open_price = float(payload["open"])
    close = float(payload["close"])
    volume = float(payload["volume"])
    return round(abs(close - open_price) / open_price * 100.0
                 + volume / 5000.0, 4)


def _bar(subject, **overrides):
    payload = {"id": subject, "open": 10.0, "high": 12.0, "low": 9.0,
               "close": 10.5, "volume": 1000.0}
    payload.update(overrides)
    return payload


def test_dsl_instance_and_wiring(full_graph):
    """【business_hotspot_scan｜DSL 实例与装配｜合｜GR-DOMAIN-clean/R-F10-010】

    复合体节点与扫描子体逐字段：children/dispatch/timers、折叠态订阅
    并集、初始 children state、订阅表收口。
    """
    node = _composite_node()
    assert node["type"] == "composite" and node["folded"] is True
    scan_node, score_node = node["children"]
    assert scan_node == {
        "id": "market.hotspot_scan", "type": "business_hotspot_scan",
        "label": "热点扫描", "role": "operator",
        "subscribe": ["market.bar.clean"], "produce": ["field.update.delta"],
    }
    assert score_node["id"] == "market.hotspot_score"
    assert node["dispatch"] == [
        {"child": "market.hotspot_scan", "kinds": ["market.bar.clean"]},
        {"child": "market.hotspot_score", "kinds": ["field.update.delta"]},
    ]
    assert node["timers"] == [
        {"child": "market.hotspot_score", "kind": "score.tick",
         "interval": 3.6}]
    graph = full_graph
    comp = _comp(graph)
    assert isinstance(comp, CompositeBody)
    assert comp.subscribe == ["market.bar.clean", "field.update.delta",
                              "timer.ticks"]
    assert comp.produce == ["field.update.delta", "field.update"]
    assert comp.state == {
        "children": {
            "market.hotspot_scan": {"scanned": 0, "hot": {}},
            "market.hotspot_score": {"scored": 0, "last": {}},
        },
        "routed": 0, "unmatched": 0,
    }
    scan = comp.child_table["market.hotspot_scan"]
    assert isinstance(scan, BusinessHotspotScan)
    assert scan.subscribe == ["market.bar.clean"]
    assert scan.produce == ["field.update.delta"]
    assert scan.out_kinds == ["field.update.delta"]
    assert "clean.hotspot" in graph.engine.subscription_table["market.bar.clean"]
    assert graph.engine.subscription_table["field.update.delta"] == ["clean.hotspot"]


def test_quiet_before_first_bar(full_graph):
    """【business_hotspot_scan｜静默空批｜正｜GR-TELEMETRY】

    无行情输入时零扫描零 delta。
    """
    graph = full_graph
    graph.run(1)
    assert _scan_state(graph) == {"scanned": 0, "hot": {}}
    assert graph.pushed("field.update.delta") == 0


def test_live_scan_scores_and_delta(full_graph):
    """【business_hotspot_scan｜活数据打分与 delta 产出｜正｜GR-TELEMETRY】

    @10 扫描 8 条（clean 批次 1-2）：hot 滚动覆盖为批次 2 四标的分；
    delta 逐条 op put + record（score=公式第二源、price=close round6）、
    meta.body、ts 透传。
    """
    graph = full_graph
    graph.run(10)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    assert len(clean) >= 8
    scan_state = _scan_state(graph)
    assert scan_state["scanned"] == 8
    expected_hot = {}
    for record in clean[:8]:
        payload = record["envelope"]["payload"]
        expected_hot[payload["id"]] = _score_of(payload)
    assert scan_state["hot"] == expected_hot
    deltas = graph.events_of_body("market.hotspot_scan",
                                  "field.update.delta")
    assert len(deltas) == 8
    for delta, source in zip(deltas, clean[:8]):
        payload = source["envelope"]["payload"]
        assert delta["envelope"]["payload"] == {
            "op": "put", "id": payload["id"],
            "record": {"score": _score_of(payload),
                       "price": round(float(payload["close"]), 6)},
        }
        assert delta["envelope"]["ts"] == source["envelope"]["ts"]
        assert delta["envelope"]["subject"] == payload["id"]
    assert graph.pushed("field.update.delta") == 8


def test_composite_routing_counters(full_graph):
    """【business_hotspot_scan｜复合体路由计数｜合｜GR-STREAM】

    @10 父体 routed=19（8 clean→扫描 + 8 delta→打分 + 3 到时→打分）、
    unmatched=0；stats() 与 children 段一致。
    """
    graph = full_graph
    graph.run(10)
    comp = _comp(graph)
    assert comp.state["routed"] == 19 and comp.state["unmatched"] == 0
    stats = comp.stats()
    assert stats["routed"] == 19 and stats["unmatched"] == 0
    assert stats["children"]["market.hotspot_scan"] == _scan_state(graph)
    assert stats["children"]["market.hotspot_score"]["scored"] == 8


def test_skip_open_zero_and_none(full_graph):
    """【business_hotspot_scan｜open 非法跳过门｜反｜GR-DOMAIN-clean/R-F04-120】

    open=0.0 与 open=None 的 Bar 不扫描不产出：scanned 不增、hot 无
    SKIP 键、delta 不新增；批次 3 正常四条照扫。
    """
    graph = full_graph
    graph.run(10)
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "SKIP1",
                 _bar("SKIP1", open=0.0, close=50.0, volume=100.0))
    graph.submit("market.bar.clean", "Evt", "market.bar.clean", "SKIP2",
                 _bar("SKIP2", open=None, close=50.0, volume=100.0))
    graph.run(1)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    batch3 = clean[-4:]  # 最近一批（环形窗内）
    assert len(batch3) == 4
    scan_state = _scan_state(graph)
    assert scan_state["scanned"] == 12  # 8 + 批次 3 四条，跳过不计
    expected_hot = {}
    for record in batch3:
        payload = record["envelope"]["payload"]
        expected_hot[payload["id"]] = _score_of(payload)
    assert scan_state["hot"] == expected_hot
    assert "SKIP1" not in scan_state["hot"] and "SKIP2" not in scan_state["hot"]
    assert graph.pushed("field.update.delta") == 12  # 8 + 4，跳过无产出


def test_long_run_40_frames(full_graph):
    """【business_hotspot_scan｜长跑稳定性｜正｜GR-TELEMETRY】

    @40 扫描 68 条（17 批全投递）：hot 为批次 17 四标的分；delta 68。
    """
    graph = full_graph
    graph.run(40)
    clean = graph.events_of_body("clean.bar_validator", "market.bar.clean")
    batch17 = clean[-8:-4]  # 第 17 批（第 18 批未投递复合体）
    assert len(batch17) == 4
    scan_state = _scan_state(graph)
    assert scan_state["scanned"] == 68
    expected_hot = {}
    for record in batch17:
        payload = record["envelope"]["payload"]
        expected_hot[payload["id"]] = _score_of(payload)
    assert scan_state["hot"] == expected_hot
    assert graph.pushed("field.update.delta") == 68


def test_determinism_replay(make_graph, full_graph):
    """【business_hotspot_scan｜确定性重放｜合｜GR-PERF/R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = full_graph
    graph.run(10)
    assert replay_digest(make_graph, BUSINESS_DSL, 10) == graph.digest()
