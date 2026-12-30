# -*- coding: utf-8 -*-
"""hotspot_scan（热点扫描子体）统一体完整测试——B02 10/13。

r_specific：空（通用池类型，tag 用 GR-UNIBODY/GR-STREAM/GR-TELEMETRY/
    GR-LIFECYCLE/GR-PERF；§7 声明 GR-DOMAIN-demo 落点）。

§1 真实配置：demo 域子体不在 BUSINESS_DSL——装配取 BUSINESS_DSL 深拷贝
    增补 demo.in/demo.delta 两条流与 hotspot.scan/hotspot.score 两体
    （body_table 96→98），热点扫描子体 demo.in→demo.delta。
§2 全系统上下文：真实引擎全图（业务 98 体 + demo 两体）合跑；活跑
    业务侧零扰动；demo.in 无业务生产者，仅测试注入。
§3 功能面：逐事件扫描计数、n→record.score 映射、subject 兜底与载荷
    覆盖、信封默认（meta 空、ts 0.0）、下游 demo.delta→hotspot.score
    下一帧投递、静默、长跑共存、确定性复放。
"""
import copy

import pytest

from bodies.demo import HotspotScan
from config.business_graph import BUSINESS_DSL
from conftest import replay_digest


def _demo_dsl():
    """BUSINESS_DSL 深拷贝 + demo 热点两体两流（模块本地装配）。"""
    dsl = copy.deepcopy(BUSINESS_DSL)
    dsl["streams"].extend([
        {"name": "demo.in", "schema": ["demo.in"], "key": "subject",
         "order": "FIFO", "buffer": "Bounded", "semantics": "Snapshot",
         "capacity": 32},
        {"name": "demo.delta", "schema": ["demo.delta"], "key": "subject",
         "order": "FIFO", "buffer": "Bounded", "semantics": "Delta",
         "capacity": 64},
    ])
    dsl["bodies"].extend([
        {"id": "hotspot.scan", "type": "hotspot_scan", "label": "热点扫描",
         "role": "operator", "subscribe": ["demo.in"],
         "produce": ["demo.delta"]},
        {"id": "hotspot.score", "type": "hotspot_score", "label": "热点打分",
         "role": "operator", "subscribe": ["demo.delta"], "produce": []},
    ])
    return dsl


def test_dsl_instance_and_wiring(make_graph):
    """【hotspot_scan｜DSL 实例与装配｜合｜GR-UNIBODY】

    demo 装配真实编译：body_table 96→98；扫描子体订阅 demo.in、产出
    demo.delta；两流各归其订阅者。
    """
    graph = make_graph(dsl=_demo_dsl())
    assert len(graph.engine.body_table) == 102  # 任务 11 重锚（R1）：pool.resident.delay1 环延迟体并入 101→102（旧值 101＝任务 10 时值，G4/G5/G6 三延迟体 95→98 DSL 体；见 task11/pool-and-259.md）
    body = graph.body("hotspot.scan")
    assert isinstance(body, HotspotScan)
    assert body.subscribe == ["demo.in"]
    assert body.produce == ["demo.delta"]
    assert body.out_kinds == ["demo.delta"]
    assert body.state == {"scanned": 0}
    assert graph.engine.subscription_table["demo.in"] == ["hotspot.scan"]
    assert graph.engine.subscription_table["demo.delta"] == ["hotspot.score"]


def test_quiet_before_first_input(make_graph):
    """【hotspot_scan｜静默空批｜正｜GR-LIFECYCLE】

    无 demo.in 输入时零扫描零产出。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    assert graph.body("hotspot.scan").state == {"scanned": 0}
    assert graph.body("hotspot.score").state == {"scored": 0}
    assert graph.pushed("demo.delta") == 0


def test_scan_maps_n_to_delta(make_graph):
    """【hotspot_scan｜逐事件映射产出 Delta｜正｜GR-STREAM】

    每条 demo.in 产一条 demo.delta：op put、record.score=n、id=subject
    （载荷 subject 缺省时取信封 subject）；信封默认 meta 空、ts 0.0
    （不透传输入 ts）；demo.delta 下一帧投递给热点打分子体。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    graph.submit("demo.in", "Evt", "demo.in", "E1",
                 {"n": 5, "subject": "E1"}, ts=100.0)
    graph.submit("demo.in", "Evt", "demo.in", "E2", {"n": 0}, ts=101.0)
    graph.run(1)
    body = graph.body("hotspot.scan")
    score = graph.body("hotspot.score")
    assert body.state == {"scanned": 2}
    assert graph.pushed("demo.delta") == 2
    deltas = graph.trace_events(kind="demo.delta", status="queued")
    assert len(deltas) == 2
    first, second = deltas
    assert first["envelope"]["payload"] == {
        "op": "put", "id": "E1", "record": {"score": 5}}
    assert second["envelope"]["payload"] == {
        "op": "put", "id": "E2", "record": {"score": 0}}  # n 缺省 0
    assert second["envelope"]["subject"] == "E2"  # 信封 subject 兜底
    for record in deltas:
        assert record["envelope"]["meta"] == {}  # new_event 默认元数据
        assert record["envelope"]["ts"] == 0.0  # 不透传输入 ts
    assert score.state == {"scored": 0}  # 下一帧才投递
    graph.run(1)
    assert score.state == {"scored": 2}


def test_subject_override_in_payload(make_graph):
    """【hotspot_scan｜载荷 subject 覆盖信封｜正｜GR-UNIBODY】

    载荷 subject 键优先于信封 subject；空载荷 n 兜底 0。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    graph.submit("demo.in", "Evt", "demo.in", "A",
                 {"n": 3, "subject": "B"}, ts=50.0)
    graph.submit("demo.in", "Evt", "demo.in", "X.Y", {}, ts=51.0)
    graph.run(1)
    deltas = graph.trace_events(kind="demo.delta", status="queued")
    assert len(deltas) == 2
    by_subject = {r["envelope"]["subject"]: r["envelope"]["payload"]
                  for r in deltas}
    assert "B" in by_subject and "X.Y" in by_subject
    assert by_subject["B"] == {"op": "put", "id": "B", "record": {"score": 3}}
    assert by_subject["X.Y"] == {
        "op": "put", "id": "X.Y", "record": {"score": 0}}
    assert graph.body("hotspot.scan").state == {"scanned": 2}


def test_batch_of_three_one_frame(make_graph):
    """【hotspot_scan｜同帧三事件批量扫描｜正｜GR-STREAM】

    同帧批三条输入：计数与产出逐条对应（3/3）。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    for i in range(3):
        graph.submit("demo.in", "Evt", "demo.in", "S%d" % i,
                     {"n": i, "subject": "S%d" % i}, ts=10.0 + i)
    graph.run(1)
    assert graph.body("hotspot.scan").state == {"scanned": 3}
    assert graph.pushed("demo.delta") == 3
    scores = [r["envelope"]["payload"]["record"]["score"]
              for r in graph.trace_events(kind="demo.delta", status="queued")]
    assert scores == [0, 1, 2]


def test_business_side_unaffected(make_graph):
    """【hotspot_scan｜业务侧共存零扰动｜合｜GR-TELEMETRY】

    demo 装配全图活跑 10 帧：demo 侧零输入零扫描；业务侧锚点不变
    （热点复合体扫描 8/打分 8、行情路由 16）。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(10)
    assert graph.body("hotspot.scan").state == {"scanned": 0}
    assert graph.body("hotspot.score").state == {"scored": 0}
    assert graph.pushed("demo.delta") == 0
    comp = graph.body("clean.hotspot")
    assert comp.state["children"]["market.hotspot_scan"]["scanned"] == 8
    assert comp.state["children"]["market.hotspot_score"]["scored"] == 8
    assert comp.state["routed"] == 19 and comp.state["unmatched"] == 0
    assert graph.pushed("market.bar.routed") == 16


def test_determinism_replay(make_graph):
    """【hotspot_scan｜确定性重放｜合｜GR-PERF/R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(10)
    assert replay_digest(make_graph, _demo_dsl(), 10) == graph.digest()
