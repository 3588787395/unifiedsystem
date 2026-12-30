# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 18/20）：demo_sink——示例汇
（bodies/demo.py DemoSink：demo.out → count/sum 累计、零产出；B-2 生命
周期钩子正例载具：可选 init/destroy，contract.lifecycle 声明门控）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_demo_sink）：ctl＋demo.out＋demo_sink 工厂节点
  （type=demo_sink；B-2 案例配 contract.lifecycle 声明变体）。走真实
  compile_graph→TYPE_FACTORIES._factory_demo_sink→build_system→
  _complete_body_skeleton（装配期钩子触发点）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；汇计数经真实总线批处理落账。

§5 自由功能（汇机制全集）
- count/sum 累计（逐事件 int(n)）；
- 批次累计（一批多事件一次落账）；
- n 缺省 0 兜底；
- 零产出（纯汇，produce=[]：处理后无任何事件）；
- B-2 生命周期钩子：声明 init → 装配期恰一次；未声明零触发；
- 固定 ts 双驱动一致。

§7 r_specific 覆盖：0 条——GR 通用池承接（批次计划 B12 GR 追溯行）。
本文件以真实配置＋全系统上下文＋正反合三性覆盖 GR 池要求
（计数语义、批次、零产出、装配钩子、复跑等价）。
"""

from __future__ import annotations

from config.graph import compile_graph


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


def _dsl_demo_sink(with_lifecycle=False):
    node = {
        "id": "demo.sink",
        "type": "demo_sink",
        "subscribe": ["demo.out"],
        "produce": [],
    }
    if with_lifecycle:
        # B-2 声明门控：contract.lifecycle 真值 → 装配期/关闭期钩子（doc B:73）
        node["contract"] = {"lifecycle": {"init": True, "destroy": True}}
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("demo.out", ["demo.mapped", "demo.ticked"]),
        ],
        "bodies": [node],
    }


# ---- §1/§2 接线（真实装配） ----


def test_wiring(make_graph):
    """【demo_sink｜用例｜正｜GR】示例汇接线：demo.out 订阅＋零产出＋计数零。"""
    graph = make_graph(dsl=_dsl_demo_sink())
    body = graph.body("demo.sink")
    assert body.label == "示例汇"
    assert body.dsl_type == "demo_sink"
    assert body.subscribe == ["demo.out"]
    assert body.produce == []
    assert body.state == {"count": 0, "sum": 0}
    assert graph.engine.subscription_table["demo.out"] == ["demo.sink"]


# ---- §5 汇计数机制 ----


def test_sink_accumulates_count_and_sum(make_graph):
    """【demo_sink｜用例｜正｜GR】逐事件累计：count+1、sum+=n。"""
    graph = make_graph(dsl=_dsl_demo_sink())
    graph.submit("demo.out", "Evt", "demo.mapped", "a", {"n": 3}, ts=1.0)
    graph.run(1)
    graph.submit("demo.out", "Evt", "demo.mapped", "b", {"n": 4}, ts=2.0)
    graph.run(1)
    body = graph.body("demo.sink")
    assert body.state == {"count": 2, "sum": 7}


def test_sink_batch_accumulation(make_graph):
    """【demo_sink｜用例｜正｜GR】批次累计：一批多事件一次 fn 落账。"""
    graph = make_graph(dsl=_dsl_demo_sink())
    graph.submit("demo.out", "Evt", "demo.mapped", "a", {"n": 2}, ts=1.0)
    graph.submit("demo.out", "Evt", "demo.mapped", "b", {"n": 5}, ts=1.0)
    graph.submit("demo.out", "Evt", "demo.ticked", "c", {"n": 10}, ts=1.0)
    graph.run(1)
    body = graph.body("demo.sink")
    assert body.state == {"count": 3, "sum": 17}


def test_sink_n_fallback_zero(make_graph):
    """【demo_sink｜用例｜反｜GR】n 缺省兜底：计 count 不计 sum。"""
    graph = make_graph(dsl=_dsl_demo_sink())
    graph.submit("demo.out", "Evt", "demo.mapped", "a", {}, ts=1.0)
    graph.run(1)
    body = graph.body("demo.sink")
    assert body.state == {"count": 1, "sum": 0}


def test_zero_output_pure_sink(make_graph):
    """【demo_sink｜用例｜反｜GR】纯汇零产出：处理后无任何新事件入总线。"""
    graph = make_graph(dsl=_dsl_demo_sink())
    graph.submit("demo.out", "Evt", "demo.mapped", "a", {"n": 1}, ts=1.0)
    graph.run(2)
    # 注入那条事件已 processed；总线无新增（pushed 不增、无其他 kind）
    assert graph.pushed("demo.out") == 1
    records = graph.trace_events(stream="demo.out")
    assert len(records) == 1
    assert records[0]["status"] == "processed"
    assert [r["kind"] for r in records] == ["demo.mapped"]


# ---- §5 B-2 生命周期钩子（声明门控，doc B:73） ----


def test_lifecycle_init_hook_declared(make_graph):
    """【demo_sink｜用例｜合｜GR】B-2 声明钩子：装配期 init 恰一次、destroy 校验在位。"""
    graph = make_graph(dsl=_dsl_demo_sink(with_lifecycle=True))
    body = graph.body("demo.sink")
    assert body.init_calls == 1
    assert body.lifecycle_order == ["init"]
    # 关闭期钩子仅装配期校验可调用（destroy 调用点在 System.shutdown）
    assert callable(body.destroy)
    assert getattr(body, "destroy_calls", 0) == 0
    # 钩子计数是实例属性（不进 state/快照）
    assert "init_calls" not in body.state


def test_lifecycle_hooks_absent_without_declaration(make_graph):
    """【demo_sink｜用例｜反｜GR】B-2 未声明零触发：无 init_calls 实例属性。"""
    graph = make_graph(dsl=_dsl_demo_sink(with_lifecycle=False))
    body = graph.body("demo.sink")
    assert not hasattr(body, "init_calls")
    assert not hasattr(body, "lifecycle_order")
    assert body.state == {"count": 0, "sum": 0}


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph):
    """【demo_sink｜用例｜合｜GR】固定 ts 双驱动：count/sum 一致。"""
    states = []
    for _ in range(2):
        graph = make_graph(dsl=_dsl_demo_sink())
        graph.submit("demo.out", "Evt", "demo.mapped", "a", {"n": 6}, ts=2.0)
        graph.run(1)
        states.append(dict(graph.body("demo.sink").state))
    assert states[0] == states[1]
