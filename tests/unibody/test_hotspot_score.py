# -*- coding: utf-8 -*-
"""hotspot_score（热点打分子体）统一体完整测试——B02 11/13。

r_specific：空（通用池类型，tag 用 GR-UNIBODY/GR-STREAM/GR-TELEMETRY/
    GR-LIFECYCLE/GR-PERF；§7 声明 GR-DOMAIN-demo 落点）。

§1 真实配置：demo 域子体不在 BUSINESS_DSL——装配取 BUSINESS_DSL 深拷贝
    增补 demo.in/demo.delta 两条流与 hotspot.scan/hotspot.score 两体
    （body_table 96→98），热点打分子体 demo.delta→无产出（纯终端计数）。
§2 全系统上下文：真实引擎全图合跑；demo.delta 由热点扫描子体产出、
    下一帧投递；打分子体不产生任何下游事件。
§3 功能面：批投递计数累加（scored += len(events)）、下一帧投递相位、
    无产出无副作用、静默、长跑共存、确定性复放。
"""
import copy

from bodies.demo import HotspotScore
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
    """【hotspot_score｜DSL 实例与装配｜合｜GR-UNIBODY】

    demo 装配真实编译：打分子体订阅 demo.delta、零产出（produce 与
    out_kinds 均空——纯终端计数体）；流订阅表单点收口。
    """
    graph = make_graph(dsl=_demo_dsl())
    assert len(graph.engine.body_table) == 102  # 任务 11 重锚（R1）：pool.resident.delay1 环延迟体并入 101→102（旧值 101＝任务 10 时值，G4/G5/G6 三延迟体 95→98 DSL 体；见 task11/pool-and-259.md）
    body = graph.body("hotspot.score")
    assert isinstance(body, HotspotScore)
    assert body.subscribe == ["demo.delta"]
    assert body.produce == []
    assert body.out_kinds == []
    assert body.state == {"scored": 0}
    assert graph.engine.subscription_table["demo.delta"] == ["hotspot.score"]


def test_quiet_before_first_delta(make_graph):
    """【hotspot_score｜静默空批｜正｜GR-LIFECYCLE】

    无 demo.delta 输入时零打分。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    assert graph.body("hotspot.score").state == {"scored": 0}


def test_next_frame_delivery_and_count(make_graph):
    """【hotspot_score｜下一帧批投递计数｜正｜GR-STREAM】

    扫描子体产出的 demo.delta 下一帧整批投递：首帧仅扫描侧计数
    （scored=0），次帧批投递按 len(events) 累加（scored=2）。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    graph.submit("demo.in", "Evt", "demo.in", "E1",
                 {"n": 5, "subject": "E1"}, ts=100.0)
    graph.submit("demo.in", "Evt", "demo.in", "E2", {"n": 7}, ts=101.0)
    graph.run(1)
    assert graph.body("hotspot.scan").state == {"scanned": 2}
    assert graph.pushed("demo.delta") == 2
    assert graph.body("hotspot.score").state == {"scored": 0}  # 下一帧投递
    graph.run(1)
    assert graph.body("hotspot.score").state == {"scored": 2}  # len(events)
    assert graph.pushed("demo.delta") == 2  # 不重复投递


def test_three_event_batch_accumulates(make_graph):
    """【hotspot_score｜三事件批一次累加｜正｜GR-STREAM】

    同帧批三条 demo.in → 单帧 3 条 demo.delta 整批投递一次累加 3。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    for i in range(3):
        graph.submit("demo.in", "Evt", "demo.in", "S%d" % i,
                     {"n": i, "subject": "S%d" % i}, ts=10.0 + i)
    graph.run(2)
    assert graph.body("hotspot.scan").state == {"scanned": 3}
    assert graph.body("hotspot.score").state == {"scored": 3}


def test_no_output_no_side_effect(make_graph):
    """【hotspot_score｜零产出无副作用｜正｜GR-TELEMETRY】

    打分子体处理 Delta 后不产生任何事件：状态只余 scored 计数；
    demo.delta 推送数与扫描侧状态不再变化。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(1)
    graph.submit("demo.in", "Evt", "demo.in", "E1",
                 {"n": 5, "subject": "E1"}, ts=100.0)
    graph.run(2)
    body = graph.body("hotspot.score")
    assert body.state == {"scored": 1}
    assert body.out_kinds == []  # 工厂显式清空产出种类
    assert graph.pushed("demo.delta") == 1
    before = graph.body("hotspot.scan").state
    graph.run(1)
    assert body.state == {"scored": 1}  # 再无输入不再累加
    assert graph.body("hotspot.scan").state == before
    assert graph.pushed("demo.delta") == 1


def test_business_side_unaffected(make_graph):
    """【hotspot_score｜业务侧共存零扰动｜合｜GR-TELEMETRY】

    demo 装配全图活跑 10 帧：demo 侧零输入零打分；业务侧锚点不变
    （热点复合体打分 8、field.update 推送 9）。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(10)
    assert graph.body("hotspot.score").state == {"scored": 0}
    assert graph.body("hotspot.scan").state == {"scanned": 0}
    assert graph.pushed("demo.delta") == 0
    comp = graph.body("clean.hotspot")
    assert comp.state["children"]["market.hotspot_score"]["scored"] == 8
    assert graph.pushed("field.update") == 9


def test_determinism_replay(make_graph):
    """【hotspot_score｜确定性重放｜合｜GR-PERF/R-F02-406】

    同 seed 重放 10 帧 digest 逐字节一致。
    """
    graph = make_graph(dsl=_demo_dsl())
    graph.run(10)
    assert replay_digest(make_graph, _demo_dsl(), 10) == graph.digest()
