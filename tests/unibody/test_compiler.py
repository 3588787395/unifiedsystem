# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 8/20）：compiler——设计编译体
（bodies/designer.py CompilerBody：compile.request → compile_graph 纯函数
→ compile.result + execution.plan）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_compiler）：ctl＋sys.designer.bus（schema=DESIGNER_KINDS、
  key id、Bounded、Snapshot、512——run.py:932-939 装配规格镜像）＋compiler
  平台单例节点。走真实 compile_graph→TYPE_FACTORIES._factory_compiler→
  build_system。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；编译请求经真实总线批处理投递。

§5 自由功能（编译机制全集）
- compile.request 逐事件处理（非批聚）：compile_model 纯函数（compile_graph
  expand=False eliminate_pure=True）→ compile.result 逐请求；ok 时追加
  execution.plan。
- 降级三径：空草稿（「草稿为空」）/编译异常（ok=False error 降级绝不抛出）/
  非 compile.request 忽略（含自身 compile.result 回流不重入）。
- compile_graph 尾部自动补 sys.metrics 流（graph.py:3442-3450）——result
  .streams 含之（探针实证 ['demo.in','demo.out','sys.metrics']）。
- 编译产物可被 renderer 消费（compile.result/execution.plan 链路，
  R-F10-063）；固定 id 双驱动一致；单例配置负例。

§7 r_specific 覆盖（7 条全文见 task4/b12-r-digest.md L195-203）
- R-F07-001（配置期编译器·运行态只读镜像）与
  R-F07-005（产出统一体注册表、流契约、定时注册、快照版本、执行计划）
  与 R-F08-072（编译器统一体 M1 M2 M7 编译产物）与
  R-F10-026（编译器统一体编译角色（订阅模型，产出注册表））——案例 1-4
  （编译角色＋产物事件）。
- R-F10-062（designer ──CompileRequest──▶ compiler）——案例 2/5。
- R-F10-063（compiler ──ExecutionPlan──▶ renderer 只读展示）——案例 6。
- R-F10-100（7. 编译 = compiler 统一体订阅 CompileRequest，产出执行计划
  事件）——案例 2/7。
"""

from __future__ import annotations

import re

import pytest

from bodies.designer import CompilerBody
from config.graph import (
    DESIGNER_BUS_STREAM,
    DESIGNER_KINDS,
    ConfigError,
    compile_graph,
)
from engine.envelope import event_from_dict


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


def _bus_stream():
    """设计器总线：run.py:932-939 装配规格镜像（schema=DESIGNER_KINDS）。"""
    return _stream(
        DESIGNER_BUS_STREAM,
        sorted(DESIGNER_KINDS),
        key="id",
        semantics="Snapshot",
        capacity=512,
    )


def _dsl_compiler():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "compiler",
                "type": "compiler",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }


def _dsl_compiler_with_renderer():
    """编译产物链路：compiler ──compile.result/execution.plan──▶ renderer。"""
    dsl = _dsl_compiler()
    dsl["bodies"].append(
        {
            "id": "renderer",
            "type": "renderer",
            "subscribe": [DESIGNER_BUS_STREAM],
            "produce": [DESIGNER_BUS_STREAM],
        }
    )
    return dsl


def _dsl_stream(name, schema):
    return _stream(name, schema)


# 合法草稿（探针实证：validate_design ok、compile ok；compile_graph 尾部自动
# 补 sys.metrics → result.streams 三流）
_TINY_MODEL = {
    "version": "v1",
    "streams": [
        _dsl_stream("demo.in", ["demo.mapped"]),
        _dsl_stream("demo.out", ["demo.mapped"]),
    ],
    "bodies": [
        {
            "id": "demo.mapper",
            "type": "demo_mapper",
            "subscribe": ["demo.in"],
            "produce": ["demo.out"],
        }
    ],
}

# 破损草稿：体引用未声明流（类型层 [T2] 拒 → compile_model 降级）
_BROKEN_MODEL = {
    "version": "v1",
    "streams": [],
    "bodies": [
        {
            "id": "x",
            "type": "forwarder",
            "subscribe": ["ghost.in"],
            "produce": ["ghost.out"],
        }
    ],
}


@pytest.fixture
def compiler_graph(make_graph):
    return make_graph(dsl=_dsl_compiler())


def _requests(graph):
    return graph.trace_events(kind="compile.result", stream=DESIGNER_BUS_STREAM)


def test_wiring_and_compile_role(compiler_graph):
    """【compiler｜用例｜合｜R-F10-026】装配态：编译角色——订阅请求产注册表。"""
    graph = compiler_graph
    body = graph.body("compiler")
    assert isinstance(body, CompilerBody)
    assert body.id == "compiler"
    assert body.subscribe == [DESIGNER_BUS_STREAM]
    assert body.produce == [DESIGNER_BUS_STREAM]
    assert body.state == {"compiles": 0, "last": None}
    assert body.label == "设计编译体"
    assert body.dsl_type == "compiler"
    assert body.dsl_role == "编译角色"
    assert body.out_kinds == ["compile.result", "execution.plan"]
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["compiler"]


def test_compile_request_emits_result_and_plan(compiler_graph):
    """【compiler｜用例｜正｜R-F10-100】编译请求→结果+执行计划（产物注册表）。"""
    graph = compiler_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": _TINY_MODEL, "rev": 3, "reason": "user"}, ts=1.0,
    )
    graph.run(1)
    body = graph.body("compiler")
    # 逐请求：compiles 计数与 last 镜像（ts 取请求事件 ts，无墙钟入 state）
    assert body.state["compiles"] == 1
    assert body.state["last"]["rev"] == 3
    assert body.state["last"]["reason"] == "user"
    assert body.state["last"]["ts"] == 1.0
    assert body.state["last"]["result"]["ok"] is True
    # compile.result 事件（含完整结果注册表；sys.metrics 由 compile_graph
    # 尾部自动补流——编译产物含引擎标准指标流）
    results = _requests(graph)
    assert len(results) == 1
    record = results[0]["envelope"]["payload"]
    assert record["rev"] == 3
    assert record["result"] == {
        "ok": True,
        "error": None,
        "streams": ["demo.in", "demo.out", "sys.metrics"],
        "bodies": ["demo.mapper"],
    }
    # execution.plan：编译 ok 才产计划（流/体清单）
    plans = graph.trace_events(kind="execution.plan", stream=DESIGNER_BUS_STREAM)
    assert len(plans) == 1
    assert plans[0]["envelope"]["payload"] == {
        "rev": 3,
        "streams": ["demo.in", "demo.out", "sys.metrics"],
        "bodies": ["demo.mapper"],
    }


def test_empty_model_rejected_no_plan(compiler_graph):
    """【compiler｜用例｜反｜R-F07-001】空草稿拒绝：结果 ok=False，无计划。"""
    graph = compiler_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": {}, "rev": 1}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": "junk-not-dict", "rev": 2}, ts=1.5,
    )
    graph.run(1)
    body = graph.body("compiler")
    assert body.state["compiles"] == 2
    results = _requests(graph)
    assert len(results) == 2
    for record in (r["envelope"]["payload"] for r in results):
        assert record["result"]["ok"] is False
        assert record["result"]["error"] == "草稿为空"
        assert record["result"]["streams"] == []
        assert record["result"]["bodies"] == []
    # 编译失败不产执行计划
    assert graph.trace_events(kind="execution.plan") == []


def test_broken_model_degrades_never_raises(compiler_graph):
    """【compiler｜用例｜反｜R-F08-072】编译异常降级：ok=False 不抛出。"""
    graph = compiler_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": _BROKEN_MODEL, "rev": 4}, ts=1.0,
    )
    graph.run(1)
    body = graph.body("compiler")
    assert body.state["compiles"] == 1
    record = _requests(graph)[-1]["envelope"]["payload"]
    assert record["result"]["ok"] is False
    # 异常一律降级为 error 字符串（ConfigError 前缀），产物三空
    assert record["result"]["error"].startswith("ConfigError: ")
    assert "ghost.in" in record["result"]["error"]
    assert record["result"]["streams"] == []
    assert record["result"]["bodies"] == []
    assert graph.trace_events(kind="execution.plan") == []


def test_foreign_kinds_and_own_echo_ignored(compiler_graph):
    """【compiler｜用例｜反｜R-F10-062】只认 compile.request；自身回流不重入。"""
    graph = compiler_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _TINY_MODEL, "rev": 1}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "compile.request", "designer",
        {"model": _TINY_MODEL, "rev": 2}, ts=1.5,
    )
    # 自产 compile.result 回流总线（subscribe==produce）——非请求 kind 忽略
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": _TINY_MODEL, "rev": 5}, ts=2.0,
    )
    graph.run(2)
    body = graph.body("compiler")
    # 仅 rev=5 一案编译：Cmd cat 与 model.changed 均忽略；自身产物重入零效
    assert body.state["compiles"] == 1
    assert body.state["last"]["rev"] == 5
    assert len(_requests(graph)) == 1
    assert len(graph.trace_events(kind="execution.plan")) == 1


def test_result_and_plan_reach_renderer(make_graph):
    """【compiler｜用例｜正｜R-F10-063】编译产物→renderer：只读展示链路。"""
    graph = make_graph(dsl=_dsl_compiler_with_renderer())
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": _TINY_MODEL, "rev": 9}, ts=1.0,
    )
    graph.run(2)
    renderer = graph.body("renderer")
    # renderer 镜像 compile.result 载荷的 result 键与 execution.plan 全载荷
    # （下一帧投递）
    assert renderer.state["compile"] == {
        "ok": True,
        "error": None,
        "streams": ["demo.in", "demo.out", "sys.metrics"],
        "bodies": ["demo.mapper"],
    }
    assert renderer.state["plan"]["rev"] == 9
    assert renderer.state["version"] == 1
    # RenderSnapshot：compiled=True、planned_streams 含自动补流的 sys.metrics
    snapshots = graph.trace_events(kind="RenderSnapshot", stream=DESIGNER_BUS_STREAM)
    assert len(snapshots) == 1
    payload = snapshots[0]["envelope"]["payload"]
    assert payload["compiled"] is True
    assert payload["planned_streams"] == 3


def test_per_event_results_in_batch(compiler_graph):
    """【compiler｜用例｜正｜R-F10-100】同批两请求：逐事件两结果两计划。"""
    graph = compiler_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": _TINY_MODEL, "rev": 1}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer",
        {"model": {}, "rev": 2}, ts=2.0,
    )
    graph.run(1)
    body = graph.body("compiler")
    assert body.state["compiles"] == 2
    assert body.state["last"]["rev"] == 2
    # 逐事件非批聚：两 result；plan 只属 ok 的 rev=1
    revs = [r["envelope"]["payload"]["rev"] for r in _requests(graph)]
    assert revs == [1, 2]
    assert [
        p["envelope"]["payload"]["rev"]
        for p in graph.trace_events(kind="execution.plan")
    ] == [1]


def _fixed(event_id, kind, subject, payload, ts):
    return event_from_dict(
        {
            "id": event_id,
            "ts": float(ts),
            "seq": 0,
            "cat": "Evt",
            "kind": kind,
            "subject": subject,
            "payload": payload,
            "meta": {},
        }
    )


def test_determinism_double_drive(make_graph):
    """【compiler｜用例｜合｜R-F08-072】双驱动一致：编译产物与 state 无墙钟。"""
    def _drive():
        graph = make_graph(dsl=_dsl_compiler())
        for event in (
            _fixed("c001", "compile.request", "designer",
                   {"model": _TINY_MODEL, "rev": 3}, ts=1.0),
            _fixed("c002", "compile.request", "designer",
                   {"model": {}, "rev": 4}, ts=2.0),
        ):
            assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
        graph.run(2)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("compiler")
    right = second.body("compiler")
    # last.ts 取请求事件 ts——state 全键逐字段一致；last 为 rev=4 空草稿案
    assert left.state == right.state
    assert left.state["compiles"] == 2
    assert left.state["last"]["rev"] == 4
    assert left.state["last"]["ts"] == 2.0
    assert left.state["last"]["result"]["ok"] is False
    assert left.state["last"]["result"]["error"] == "草稿为空"
    # 产物事件载荷跨构建全等（信封 ts 墙钟不入载荷比对面）
    left_results = [r["envelope"]["payload"] for r in _requests(first)]
    right_results = [r["envelope"]["payload"] for r in _requests(second)]
    assert left_results == right_results


def test_singleton_config_negative():
    """【compiler｜用例｜反｜R-F10-026】平台单例约束：id≠compiler 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "compiler2",
                "type": "compiler",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=compiler 必须 id=compiler（当前 'compiler2'）"
        ),
    ):
        compile_graph(dsl)
