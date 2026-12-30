# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 17/20）：demo_mapper——示例映射体
（bodies/demo.py DemoMapper：demo.in → n+1 映射 → demo.out；processed
计数；subject 载荷优先、事件 subject 兜底）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_demo）：ctl＋demo.in/demo.out＋demo_mapper 工厂节点
  （type=demo_mapper）。走真实 compile_graph→TYPE_FACTORIES.
  _factory_demo_mapper→build_system。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；映射事件经真实总线批处理投递。

§5 自由功能（映射机制全集）
- 逐事件 n+1 映射＋processed 计数；
- subject 兜底链（payload.subject 优先，事件 subject 兜底；n 缺省 0）；
- 批次完整性（一批多事件逐个映射，FIFO 序保持）；
- mapper→sink 画布示例链（示例映射/汇，R-F01-064）；
- 固定 ts 双驱动一致。

§7 r_specific 覆盖（1 条全文见 task4/b12-r-digest.md L259-261）
- R-F01-064（画布卡片示例映射/汇）——案例 1/2/3/5（映射体接线、
  n+1 语义、批次、映射→汇链路）。
"""

from __future__ import annotations

from config.graph import ConfigError, compile_graph


def _stream(name, schema, key="subject", semantics="Snapshot", capacity=64):
    return {
        "name": name,
        "schema": list(schema),
        "key": key,
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": semantics,
        "capacity": capacity,
    }


def _ctl_stream():
    """定时控制流：装配加入的 sys.timer.control 订阅 ctl，故自建 DSL 必须声明。"""
    return _stream(
        "ctl",
        ["ctrl.timer.register", "ctrl.graph.switch"],
        semantics="Command",
        capacity=32,
    )


def _mapper_node():
    return {
        "id": "demo.mapper",
        "type": "demo_mapper",
        "subscribe": ["demo.in"],
        "produce": ["demo.out"],
    }


def _sink_node(with_lifecycle=False):
    node = {
        "id": "demo.sink",
        "type": "demo_sink",
        "subscribe": ["demo.out"],
        "produce": [],
    }
    if with_lifecycle:
        node["contract"] = {"lifecycle": {"init": True, "destroy": True}}
    return node


def _dsl_demo(with_sink=False, with_lifecycle=False):
    bodies = [_mapper_node()]
    if with_sink:
        bodies.append(_sink_node(with_lifecycle=with_lifecycle))
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("demo.in", ["demo.input"]),
            _stream("demo.out", ["demo.mapped"]),
        ],
        "bodies": bodies,
    }


# ---- §1/§2 接线（真实装配） ----


def test_wiring(make_graph):
    """【demo_mapper｜用例｜正｜R-F01-064】示例映射体接线：in→out＋processed 计数零。"""
    graph = make_graph(dsl=_dsl_demo())
    body = graph.body("demo.mapper")
    assert body.label == "示例映射体"
    assert body.dsl_type == "demo_mapper"
    assert body.subscribe == ["demo.in"]
    assert body.produce == ["demo.out"]
    assert body.state == {"processed": 0}
    assert graph.engine.subscription_table["demo.in"] == ["demo.mapper"]


# ---- §5 映射机制 ----


def test_map_adds_one(make_graph):
    """【demo_mapper｜用例｜正｜R-F01-064】n+1 映射：载荷透传 subject，计数+1。"""
    graph = make_graph(dsl=_dsl_demo())
    graph.submit("demo.in", "Evt", "demo.input", "card-1", {"n": 4, "subject": "card-1"}, ts=1.0)
    graph.run(1)
    body = graph.body("demo.mapper")
    assert body.state["processed"] == 1
    mapped = graph.trace_events(kind="demo.mapped", stream="demo.out")
    assert len(mapped) == 1
    assert mapped[0]["envelope"]["payload"] == {"n": 5, "subject": "card-1"}


def test_subject_and_n_fallbacks(make_graph):
    """【demo_mapper｜用例｜合｜R-F01-064】兜底链：n 缺省 0，subject 缺省用事件 subject。"""
    graph = make_graph(dsl=_dsl_demo())
    graph.submit("demo.in", "Evt", "demo.input", "fallback-src", {}, ts=1.0)
    graph.run(1)
    mapped = graph.trace_events(kind="demo.mapped", stream="demo.out")
    assert len(mapped) == 1
    # n 缺省 0 → 映射为 1；payload 无 subject → 输出 subject 用事件 subject
    assert mapped[0]["envelope"]["payload"] == {"n": 1, "subject": "fallback-src"}
    assert mapped[0]["subject"] == "fallback-src"


def test_batch_integrity_fifo(make_graph):
    """【demo_mapper｜用例｜正｜R-F01-064】批次完整性：一批多事件逐个映射 FIFO 保序。"""
    graph = make_graph(dsl=_dsl_demo())
    for i in range(3):
        graph.submit("demo.in", "Evt", "demo.input", "e%d" % i, {"n": i, "subject": "e%d" % i}, ts=1.0)
    graph.run(1)
    body = graph.body("demo.mapper")
    assert body.state["processed"] == 3
    mapped = graph.trace_events(kind="demo.mapped", stream="demo.out")
    assert len(mapped) == 3
    assert [m["envelope"]["payload"]["n"] for m in mapped] == [1, 2, 3]
    assert [m["envelope"]["payload"]["subject"] for m in mapped] == ["e0", "e1", "e2"]


# ---- §5 画布示例链（映射→汇） ----


def test_mapper_to_sink_chain(make_graph):
    """【demo_mapper｜用例｜合｜R-F01-064】示例链：映射 n+1 事件到汇，count/sum 落账。"""
    graph = make_graph(dsl=_dsl_demo(with_sink=True))
    graph.submit("demo.in", "Evt", "demo.input", "c1", {"n": 2, "subject": "c1"}, ts=1.0)
    graph.run(2)
    mapper = graph.body("demo.mapper")
    sink = graph.body("demo.sink")
    assert mapper.state["processed"] == 1
    # 汇收到映射产物：count=1、sum=n+1=3
    assert sink.state == {"count": 1, "sum": 3}


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph):
    """【demo_mapper｜用例｜合｜R-F01-064】固定 ts 双驱动：processed 与映射载荷一致。"""
    states = []
    payloads = []
    for _ in range(2):
        graph = make_graph(dsl=_dsl_demo())
        graph.submit("demo.in", "Evt", "demo.input", "d1", {"n": 7, "subject": "d1"}, ts=2.0)
        graph.run(1)
        states.append(dict(graph.body("demo.mapper").state))
        payloads.append(
            [m["envelope"]["payload"] for m in graph.trace_events(kind="demo.mapped", stream="demo.out")]
        )
    assert states[0] == states[1]
    assert payloads[0] == payloads[1]
