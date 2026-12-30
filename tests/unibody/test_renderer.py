# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 7/20）：renderer——设计渲染体
（bodies/designer.py RendererBody：设计快照唯一物化点，只读镜像链路产物）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_renderer）：ctl＋sys.designer.bus（schema=DESIGNER_KINDS、
  key id、Bounded、Snapshot、512——run.py:932-939 装配规格镜像）＋renderer
  平台单例节点。走真实 compile_graph→TYPE_FACTORIES._factory_renderer→
  build_system。sys.designer.bus 不在 BUILTIN_STREAMS，须显式声明
  （graph.py:2767：流契约须在图 streams）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；设计器事件经真实总线批处理投递。

§5 自由功能（物化机制全集）
- 六类输入镜像（model.changed/selection.changed/view.state/problem.report/
  compile.result/execution.plan），批物化一次（version 每批 +1）、
  updated 取批内末事件 ts（无墙钟入 state）。
- RenderSnapshot 八键摘要（version/rev/bodies/streams/selection/issues/
  compiled/planned_streams）——全由 state 派生。
- 只读纪律：不发 Cmd、不回写设计器状态；自产快照回流总线不重入
  （RenderSnapshot 非 _INPUT_KINDS，无环）。
- 非 Evt/未知 kind 忽略（状态原样）；快照事件是普通流事件——任意统一体
  可消费（demo_sink 实证，界面层＝事件消费端）；view 与 renderer 产出
  kind 分离（view.changed ≠ RenderSnapshot）。
- 固定 id 双驱动逐字段一致；单例配置负例。

§7 r_specific 覆盖（10 条全文见 task4/b12-r-digest.md L182-193）
- R-F10-058（designer ──ModelChangedEvent──▶ renderer）——案例 2。
- R-F10-061（validator ──ProblemEvent────▶ renderer）与
  R-F10-063（compiler ──ExecutionPlan────▶ renderer 只读展示）与
  R-F10-064（designer ──ViewStateEvent───▶ renderer）——案例 3。
- R-F10-065（renderer ──RenderSnapshot──▶ 界面层）与
  R-F10-102（观测＝renderer 订阅运行事件产出渲染快照）——案例 2/7。
- R-F10-066（界面层只是 RenderSnapshotEvent 消费端，可换终端/网页/
  远程看板）与 R-F10-074（可远程：快照经流投递远程视图统一体）——
  案例 7。
- R-F10-075（renderer 可降级可替换，designer 不变）与
  R-F08-045（M8 view 不产出渲染快照；不可视化）——案例 8（产出 kind
  分离＝替换面隔离）。
"""

from __future__ import annotations

import re

import pytest

from bodies.designer import RendererBody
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


_INITIAL_STATE = {
    "version": 0,
    "model": None,
    "selection": [],
    "view": {},
    "problems": None,
    "compile": None,
    "plan": None,
    "rev": 0,
    "updated": 0.0,
}


def _dsl_renderer():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "renderer",
                "type": "renderer",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }


def _dsl_renderer_with_sink():
    """快照消费端实证：任意统一体可订阅总线消费 RenderSnapshot。"""
    dsl = _dsl_renderer()
    dsl["bodies"].append(
        {
            "id": "sink",
            "type": "demo_sink",
            "subscribe": [DESIGNER_BUS_STREAM],
            "produce": [],
        }
    )
    return dsl


def _dsl_view_and_renderer():
    """view 与 renderer 同图：产出 kind 分离（view.changed ≠ RenderSnapshot）。"""
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _bus_stream(),
            _stream("view.cmd", ["view.layout", "view.deck", "view.reset"]),
            _stream("view.changed", ["view.changed"]),
        ],
        "bodies": [
            {
                "id": "view.boards",
                "type": "view",
                "subscribe": ["view.cmd"],
                "produce": ["view.changed"],
            },
            {
                "id": "renderer",
                "type": "renderer",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            },
        ],
    }


@pytest.fixture
def renderer_graph(make_graph):
    return make_graph(dsl=_dsl_renderer())


def _snapshots(graph):
    return graph.trace_events(kind="RenderSnapshot", stream=DESIGNER_BUS_STREAM)


# ---- 装配与物化（§5）----


def test_wiring_and_materialize_role(renderer_graph):
    """【renderer｜用例｜合｜R-F10-102】装配态：视图角色(物化)——只读镜像点。"""
    graph = renderer_graph
    body = graph.body("renderer")
    assert isinstance(body, RendererBody)
    assert body.id == "renderer"
    assert body.subscribe == [DESIGNER_BUS_STREAM]
    assert body.produce == [DESIGNER_BUS_STREAM]
    assert body.state == dict(_INITIAL_STATE)
    assert body.label == "设计渲染体"
    assert body.dsl_type == "renderer"
    assert body.dsl_role == "视图角色(物化)"
    assert body.out_kinds == ["RenderSnapshot"]
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["renderer"]


def test_model_changed_mirror_and_snapshot_summary(renderer_graph):
    """【renderer｜用例｜正｜R-F10-058】模型变更镜像＋RenderSnapshot 八键摘要。"""
    graph = renderer_graph
    model = {
        "bodies": [{"id": "b1"}, {"id": "b2"}, {"id": "b3"}],
        "streams": [{"name": "s1"}, {"name": "s2"}],
    }
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": model, "rev": 5}, ts=3.0,
    )
    graph.run(1)
    body = graph.body("renderer")
    # 模型镜像（深拷贝）＋rev 承接＋批物化版本递增（updated 取事件 ts，无墙钟）
    assert body.state["model"] == model
    assert body.state["model"] is not model
    assert body.state["rev"] == 5
    assert body.state["version"] == 1
    assert body.state["updated"] == 3.0
    # RenderSnapshot 八键摘要：全由 state 派生
    snapshots = _snapshots(graph)
    assert len(snapshots) == 1
    envelope = snapshots[0]["envelope"]
    assert envelope["subject"] == "designer"
    assert envelope["meta"] == {"body": "renderer"}
    assert envelope["payload"] == {
        "version": 1,
        "rev": 5,
        "bodies": 3,
        "streams": 2,
        "selection": 0,
        "issues": 0,
        "compiled": False,
        "planned_streams": 0,
    }


def test_full_chain_inputs_materialize(renderer_graph):
    """【renderer｜用例｜正｜R-F10-061】链路产物全镜像：问题/编译/计划/选择/视口。"""
    graph = renderer_graph
    # validator ──ProblemEvent────▶ renderer（问题面板数据）
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "problem.report", "validator",
        {"report": {"issues": [{"id": "i1"}, {"id": "i2"}]}}, ts=1.0,
    )
    # designer ──ViewStateEvent───▶ renderer（视口镜像）
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "view.state", "designer",
        {"view": {"zoom": 2.0, "pan": [1, 2]}}, ts=2.0,
    )
    # designer ──SelectionChanged──▶ renderer
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "selection.changed", "designer",
        {"ids": ["n1", "n2"]}, ts=3.0,
    )
    # compiler ──CompileResult────▶ renderer
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.result", "compiler",
        {"result": {"ok": True, "issues": []}}, ts=4.0,
    )
    # compiler ──ExecutionPlan────▶ renderer（只读展示）
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "execution.plan", "compiler",
        {"streams": ["s1", "s2", "s3"]}, ts=5.0,
    )
    graph.run(1)
    body = graph.body("renderer")
    # 五类输入一批物化：一次版本递增、updated 取批内末事件 ts
    assert body.state["version"] == 1
    assert body.state["updated"] == 5.0
    assert body.state["problems"] == {"issues": [{"id": "i1"}, {"id": "i2"}]}
    assert body.state["view"] == {"zoom": 2.0, "pan": [1, 2]}
    assert body.state["selection"] == ["n1", "n2"]
    assert body.state["compile"] == {"ok": True, "issues": []}
    assert body.state["plan"] == {"streams": ["s1", "s2", "s3"]}
    # 八键摘要：issues/compiled/planned_streams/selection 全派生
    payload = _snapshots(graph)[-1]["envelope"]["payload"]
    assert payload == {
        "version": 1,
        "rev": 0,
        "bodies": 0,
        "streams": 0,
        "selection": 2,
        "issues": 2,
        "compiled": True,
        "planned_streams": 3,
    }
    # 次批再物化：版本逐批递增
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "compile.result", "compiler",
        {"result": {"ok": False}}, ts=6.0,
    )
    graph.run(1)
    assert body.state["version"] == 2
    assert _snapshots(graph)[-1]["envelope"]["payload"]["compiled"] is False


def test_non_evt_and_unknown_kinds_ignored(renderer_graph):
    """【renderer｜用例｜反｜R-F10-102】非 Evt/未知 kind 忽略：零物化零产出。"""
    graph = renderer_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "model.changed", "designer",
        {"model": {"bodies": [1]}, "rev": 9}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "designer.output", "designer",
        {"anything": True}, ts=2.0,
    )
    graph.run(1)
    body = graph.body("renderer")
    assert body.state == dict(_INITIAL_STATE)
    assert _snapshots(graph) == []


def test_readonly_no_cmd_no_writeback(renderer_graph):
    """【renderer｜用例｜正｜R-F10-065】只读物化点：不发 Cmd、不回写设计器状态。"""
    graph = renderer_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": {"bodies": [{"id": "b1"}]}, "rev": 2}, ts=1.0,
    )
    graph.run(2)
    # 总线 kind 全集恰＝注入输入＋快照：renderer 产出只有 RenderSnapshot
    # （无 Cmd、无模型回写、无设计器状态变更事件）；模型真相仍在 designer，
    # renderer 只持镜像
    kinds = [
        record["envelope"]["kind"]
        for record in graph.trace_events(stream=DESIGNER_BUS_STREAM)
    ]
    assert kinds == ["model.changed", "RenderSnapshot"]
    body = graph.body("renderer")
    assert body.state["model"] == {"bodies": [{"id": "b1"}]}
    assert body.state["version"] == 1


def test_no_reentrancy_on_own_snapshot(renderer_graph):
    """【renderer｜用例｜合｜R-F10-102】自产快照回流总线不重入：无物化环。"""
    graph = renderer_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "selection.changed", "designer",
        {"ids": ["n1"]}, ts=1.0,
    )
    # run(2)：帧 1 物化产快照回流总线；帧 2 快照投递回 renderer——
    # RenderSnapshot 非 _INPUT_KINDS，忽略（无二次物化、无环）
    graph.run(2)
    body = graph.body("renderer")
    assert body.state["version"] == 1
    assert body.state["selection"] == ["n1"]
    assert len(_snapshots(graph)) == 1


# ---- 消费端与分离（§5）----


def test_snapshot_consumable_by_any_body(make_graph):
    """【renderer｜用例｜正｜R-F10-066】快照是普通流事件：任意统一体可消费。"""
    graph = make_graph(dsl=_dsl_renderer_with_sink())
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": {"bodies": [{"id": "b1"}]}, "rev": 1}, ts=1.0,
    )
    graph.run(2)
    sink = graph.body("sink")
    # 界面层＝事件消费端：sink 收到总线上的 model.changed 与 RenderSnapshot
    # （快照经流投递——终端/网页/远程看板可替换，系统不变）
    assert sink.state["count"] == 2
    assert sink.state["sum"] == 0
    assert len(_snapshots(graph)) == 1


def test_view_renderer_output_kind_separation(make_graph):
    """【renderer｜用例｜合｜R-F08-045】view 不产渲染快照：产出 kind 分离。"""
    graph = make_graph(dsl=_dsl_view_and_renderer())
    view = graph.body("view.boards")
    renderer = graph.body("renderer")
    # M8 view 产 view.changed（界面状态变更），不产 RenderSnapshot
    assert view.out_kinds == ["view.changed"]
    assert "RenderSnapshot" not in view.out_kinds
    # renderer 产 RenderSnapshot（快照物化），不产 view.changed
    assert renderer.out_kinds == ["RenderSnapshot"]
    assert "view.changed" not in renderer.out_kinds
    # 产出流分离：view.changed 不上设计器总线；RenderSnapshot 不上 view.changed
    assert graph.engine.subscription_table["view.changed"] == []
    assert graph.pushed("view.changed") == 0
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": {"bodies": [{"id": "b1"}]}, "rev": 1}, ts=1.0,
    )
    graph.submit("view.cmd", "Cmd", "view.layout", "card.a", {"x": 1}, ts=1.5)
    graph.run(2)
    assert len(_snapshots(graph)) == 1
    assert graph.pushed("view.changed") == 1


# ---- 确定性与配置负例（§5）----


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
    """【renderer｜用例｜合｜R-F10-074】双驱动逐字段一致：快照摘要无墙钟。"""
    def _drive():
        graph = make_graph(dsl=_dsl_renderer())
        for event in (
            _fixed("d001", "model.changed", "designer",
                   {"model": {"bodies": [{"id": "b1"}, {"id": "b2"}],
                              "streams": [{"name": "s1"}]},
                    "rev": 7}, ts=1.0),
            _fixed("d002", "problem.report", "validator",
                   {"report": {"issues": [{"id": "i1"}]}}, ts=2.0),
            _fixed("d003", "execution.plan", "compiler",
                   {"streams": ["s1", "s2"]}, ts=3.0),
        ):
            assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
        graph.run(2)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("renderer")
    right = second.body("renderer")
    # state 无墙钟（updated 取事件 ts）：逐字段一致
    assert left.state == right.state
    assert left.state["version"] == 1
    assert left.state["rev"] == 7
    assert left.state["updated"] == 3.0
    # RenderSnapshot 载荷跨构建全等（信封 ts 不属载荷，不入比对面）
    payload_left = _snapshots(first)[-1]["envelope"]["payload"]
    payload_right = _snapshots(second)[-1]["envelope"]["payload"]
    assert payload_left == payload_right == {
        "version": 1,
        "rev": 7,
        "bodies": 2,
        "streams": 1,
        "selection": 0,
        "issues": 1,
        "compiled": False,
        "planned_streams": 2,
    }


def test_singleton_config_negative():
    """【renderer｜用例｜反｜R-F10-075】平台单例约束：id≠renderer 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "renderer2",
                "type": "renderer",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=renderer 必须 id=renderer（当前 'renderer2'）"
        ),
    ):
        compile_graph(dsl)
