# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 6/20）：view——界面统一体
（bodies/view.py：视图状态即引擎状态；命令模式＋三视图角色模式）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_view/_dsl_three_roles）：ctl＋view.cmd/view.changed（或
  sys.metrics＋a.in＋ui.render）＋view 节点。走真实 compile_graph→
  TYPE_FACTORIES._factory_view（params.command_stream/view_role/layout/
  rotation 透传）→build_system。view 非平台单例——三视图体可共存。
- sys.metrics 不声明（typesystem BUILTIN_STREAMS 豁免），compile 尾部
  恒补注册——与真实业务 DSL 同口径。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；命令/指标事件经真实总线批处理。

§5 自由功能（视图机制全集）
- 命令模式：view.layout（payload.cards 批量/subject 单卡，字段限
  x/y/folded/col）、view.deck（mode/focus/zoom）、view.reset 回种子；
  批修订计账（一批一修订、ops 按事件数）、未知 kind 忽略（状态不动）。
- 无产出流静默记账（M8=off 编译期置空 change_stream 同构）。
- view.changed 是普通事件流：任何统一体可订阅（demo_sink 实证）。
- 角色模式三视图体：dashboard（引擎级 Mtr 白名单投影入账、重复幂等）、
  log（轮转缓冲）、dynamic_graph（粒子位置/动画帧随真实事件递增）。
- 空批原对象返回（不动不复制不产出）；配置负例（缺 command_stream、
  未知 view_role、非法 layout）。
- 固定 id 双驱动确定性（含 digest——视图状态入 store）。

§7 r_specific 覆盖（16 条全文见 task4/b12-r-digest.md L163-180）
- R-F10-086（DashboardBody 规格：视图角色/指标快照+布局配置/订阅
  MetricEvent/产 RenderSnapshotEvent）——案例 6/7。
- R-F10-087（看板不直接读引擎内部，不另建数据通道）与
  R-F08-086（无 UI 脚本产出的事件可被 UI 包看板统一体订阅）——案例 5。
- R-F10-020/021/022/023（看板/日志/动态图/指标采集＝视图角色）与
  R-F10-085/R-F10-109（三视图体）——案例 11。
- R-F10-038（引擎不认识看板/日志/设计器——view 是普通统一体）与
  R-F10-084（不为看板造专用图形——统一体卡片）——案例 1。
- R-F08-020（删 UI/看板/日志/设计器仍能运行）：view 体可摘除可静默
  （案例 4 无产出流仍记账；业务图不含 view 零影响）。
- R-F08-067/R-F08-079/R-F08-081/R-F07-009（适用面与最小包不包含面/
  不是流程审批工具）：视图角色是订阅+物化，非审批流——角色模式全案
  （案例 6-11）代测其数据层原则。
"""

from __future__ import annotations

import re

import pytest

from bodies.view import ViewBody
from config.graph import ConfigError, compile_graph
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


_SEED_LAYOUT = {
    "card.a": {"x": 1, "y": 2, "folded": True, "col": 3},
    "card.b": {"x": 9},
}


def _dsl_view():
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream(
                "view.cmd",
                ["view.layout", "view.deck", "view.reset", "noise.kind"],
            ),
            _stream("view.changed", ["view.changed"]),
        ],
        "bodies": [
            {
                "id": "view.boards",
                "type": "view",
                "subscribe": ["view.cmd"],
                "produce": ["view.changed"],
                "params": {"layout": _SEED_LAYOUT},
            }
        ],
    }


def _dsl_view_with_sink():
    """view.changed 可被任意统一体订阅（demo_sink 实证——不另建数据通道）。"""
    dsl = _dsl_view()
    dsl["bodies"].append(
        {"id": "sink", "type": "demo_sink", "subscribe": ["view.changed"], "produce": []}
    )
    return dsl


@pytest.fixture
def view_graph(make_graph):
    return make_graph(dsl=_dsl_view())


def _changed(graph):
    return graph.trace_events(kind="view.changed", stream="view.changed")


# ---- 命令模式（§5）----


def test_wiring_command_mode_and_seed_layout(view_graph):
    """【view｜用例｜合｜R-F10-038】装配态：普通统一体卡片＋种子布局字段子集。"""
    graph = view_graph
    body = graph.body("view.boards")
    assert isinstance(body, ViewBody)
    # 引擎口径：view 是普通统一体（不认识看板/日志语义）
    assert graph.engine.body_table["view.boards"] is body
    assert body.subscribe == ["view.cmd"]
    assert body.produce == ["view.changed"]
    assert body.command_stream == "view.cmd"
    assert body.change_stream == "view.changed"
    assert body.view_role == ""
    assert body.label == "界面视图"
    assert body.dsl_type == "view"
    assert body.out_kinds == ["view.changed"]
    assert graph.engine.subscription_table["view.cmd"] == ["view.boards"]
    # 种子布局：DSL 即种子（字段限 x/y/folded/col 子集，未知字段丢弃）
    assert body.state == {
        "revisions": 0,
        "ops": 0,
        "cards": {"card.a": {"x": 1, "y": 2, "folded": True, "col": 3},
                  "card.b": {"x": 9}},
        "deck": {"mode": "columns", "focus": "", "zoom": 1.0},
    }


def test_layout_batch_revision_and_unknown_ignored(view_graph):
    """【view｜用例｜正｜R-F10-084】view.layout 批量/单卡入账：一批一修订。"""
    graph = view_graph
    # 未知 kind 先行（不计账）；payload.cards 批量；subject 单卡
    graph.submit("view.cmd", "Cmd", "noise.kind", "card.z", {"x": 1}, ts=0.5)
    graph.submit(
        "view.cmd", "Cmd", "view.layout", "boards",
        {"cards": {"card.b": {"y": 4}, "card.c": {"x": 7, "bogus": 99}}}, ts=1.5,
    )
    graph.submit("view.cmd", "Cmd", "view.layout", "card.d", {"y": 8}, ts=2.5)
    graph.run(1)
    body = graph.body("view.boards")
    cards = body.state["cards"]
    # 种子保留 + 批量合并（字段子集纪律：bogus 丢弃）+ subject 单卡
    assert cards["card.a"] == {"x": 1, "y": 2, "folded": True, "col": 3}
    assert cards["card.b"] == {"x": 9, "y": 4}
    assert cards["card.c"] == {"x": 7}
    assert cards["card.d"] == {"y": 8}
    # 一批一修订；ops 按应用事件数（noise 不计）
    assert body.state["revisions"] == 1
    assert body.state["ops"] == 2
    # view.changed 事件：ts 取本批最后应用事件
    changes = _changed(graph)
    assert len(changes) == 1
    envelope = changes[0]["envelope"]
    assert envelope["subject"] == "view.boards"
    assert envelope["ts"] == pytest.approx(2.5)
    assert envelope["meta"] == {"source": "view"}
    assert envelope["payload"] == {"revisions": 1, "ops": 2, "card_count": 4}


def test_deck_and_reset_rebuild_seed(view_graph):
    """【view｜用例｜合｜R-F10-084】view.deck 字段子集＋view.reset 回种子布局。"""
    graph = view_graph
    graph.submit(
        "view.cmd", "Cmd", "view.deck", "boards",
        {"mode": "grid", "focus": "card.a", "zoom": 2.0, "bogus": 1}, ts=1.0,
    )
    graph.run(1)
    body = graph.body("view.boards")
    assert body.state["deck"] == {"mode": "grid", "focus": "card.a", "zoom": 2.0}
    # 布局漂移后 reset：回编译期种子深拷贝，deck 回缺省
    graph.submit(
        "view.cmd", "Cmd", "view.layout", "card.a",
        {"x": 100, "y": 200, "folded": False}, ts=2.0,
    )
    graph.submit("view.cmd", "Cmd", "view.reset", "boards", {}, ts=3.0)
    graph.run(1)
    assert body.state["revisions"] == 2
    assert body.state["ops"] == 3
    assert body.state["cards"] == {
        "card.a": {"x": 1, "y": 2, "folded": True, "col": 3},
        "card.b": {"x": 9},
    }
    assert body.state["deck"] == {"mode": "columns", "focus": "", "zoom": 1.0}


def test_unknown_only_batch_state_unchanged(view_graph):
    """【view｜用例｜反｜R-F10-038】全未知 kind 批：状态原对象返回、零产出。"""
    graph = view_graph
    graph.submit("view.cmd", "Cmd", "noise.kind", "x", {"x": 1}, ts=1.0)
    graph.submit("view.cmd", "Cmd", "other.kind", "y", {"y": 2}, ts=2.0)
    graph.run(1)
    body = graph.body("view.boards")
    assert body.state == {
        "revisions": 0,
        "ops": 0,
        "cards": {"card.a": {"x": 1, "y": 2, "folded": True, "col": 3},
                  "card.b": {"x": 9}},
        "deck": {"mode": "columns", "focus": "", "zoom": 1.0},
    }
    assert _changed(graph) == []
    assert graph.pushed("view.changed") == 0


def test_silent_accounting_without_change_stream(make_graph):
    """【view｜用例｜正｜R-F08-020】无产出静默记账：M8=off 置空 change_stream 同构。"""
    graph = make_graph(dsl=_dsl_view())
    body = graph.body("view.boards")
    # M8=off 装配机制（bodies/view.py:27-28：编译期把 change_stream 置空）：
    # DSL 级 produce [] 不可达（out_kinds 恒含 view.changed，须落在产出流
    # schema），静默是装配期动作——post-compile 置空同构复刻。
    body.change_stream = ""
    graph.submit("view.cmd", "Cmd", "view.layout", "card.b", {"y": 4}, ts=1.0)
    graph.run(1)
    # 记账照常（revisions/ops/cards），产出为零
    assert body.state["revisions"] == 1
    assert body.state["ops"] == 1
    assert body.state["cards"]["card.b"] == {"x": 9, "y": 4}
    assert graph.trace_events(kind="view.changed") == []
    assert graph.pushed("view.changed") == 0


def test_view_changed_subscribable_by_any_body(make_graph):
    """【view｜用例｜正｜R-F10-087】view.changed 是普通事件流：demo_sink 可订阅。"""
    graph = make_graph(dsl=_dsl_view_with_sink())
    graph.submit("view.cmd", "Cmd", "view.layout", "card.b", {"y": 4}, ts=1.0)
    # view.changed 于帧内产出、下一帧投递（批边界纪律）
    graph.run(2)
    # 界面变更与业务事件同构：sink 经真实总线收到 view.changed
    sink = graph.body("sink")
    assert sink.state["count"] == 1
    assert graph.pushed("view.changed") == 1


# ---- 角色模式三视图体（§5）----


def _dsl_three_roles():
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("a.in", ["market.bar", "market.tick", "noise.kind"]),
            _stream("ui.render", ["RenderSnapshotEvent", "LogRecordEvent"]),
        ],
        "bodies": [
            {
                "id": "view.dash",
                "type": "view",
                "subscribe": ["sys.metrics"],
                "produce": ["ui.render"],
                "params": {
                    "view_role": "dashboard",
                    "layout": {"cols": 2, "title": "指标看板"},
                },
            },
            {
                "id": "view.log",
                "type": "view",
                "subscribe": ["a.in"],
                "produce": ["ui.render"],
                "params": {"view_role": "log", "rotation": 3},
            },
            {
                "id": "view.graph",
                "type": "view",
                "subscribe": ["a.in"],
                "produce": ["ui.render"],
                "params": {
                    "view_role": "dynamic_graph",
                    "layout": {"axis": "time"},
                },
            },
        ],
    }


def _engine_metric(graph, iteration, ts, **extra):
    """引擎级 MetricEvent（source=engine；含运行时自省字段——白名单过滤面）。"""
    from engine.envelope import new_event

    payload = {
        "source": "engine",
        "iteration": iteration,
        "graph_version": "v1",
        "now": 12.0 + iteration,
        "backpressure": 0,
        "watermarks": [
            {
                "stream": "a.in", "buffer": "Bounded", "capacity": 64,
                "depth": 0, "order": "FIFO", "semantics": "Snapshot",
                "backpressure": 0,
                "pushed": 999, "dropped": 8,  # 累计统计（应剔除）
            }
        ],
        "timer_entries": 2,
        "events_in": 1,
        "deliveries": 1,
        "timer_fired": 0,
        # 运行时自省字段（不入账面）
        "fn_ms": 0.123,
        "digest": "abc",
        "store_bytes": 456,
        "snapshot_bytes": 789,
        "stream_pushed": {"a.in": 999},
    }
    payload.update(extra)
    event = new_event("Evt", "Mtr", "engine", payload, ts=ts)
    assert graph.engine.submit("sys.metrics", event) is True


@pytest.fixture
def roles_graph(make_graph):
    return make_graph(dsl=_dsl_three_roles())


def test_dashboard_role_engine_metric_whitelist(roles_graph):
    """【view｜用例｜正｜R-F10-086】看板角色：引擎级 Mtr 白名单投影入账。"""
    graph = roles_graph
    dash = graph.body("view.dash")
    # 角色装配态：DashboardBody 规格（视图角色/指标快照+布局配置/产出字面）
    assert dash.view_role == "dashboard"
    assert dash.label == "指标看板"
    assert dash.out_kinds == ["RenderSnapshotEvent"]
    assert dash.state["layout_config"] == {"cols": 2, "title": "指标看板"}
    # 非引擎级 Mtr 不入账（体级 stats 含恢复边界瞬态）
    from engine.envelope import new_event

    graph.engine.submit(
        "sys.metrics",
        new_event("Evt", "Mtr", "some.body", {"source": "some.body", "x": 1}),
    )
    _engine_metric(graph, 1, ts=1.0)
    graph.run(1)
    snapshot = dash.state["metric_snapshot"]
    assert list(snapshot) == ["Mtr|engine"]
    entry = snapshot["Mtr|engine"]
    # 白名单口径：运行时自省字段（fn_ms/digest/store_bytes/snapshot_bytes/
    # stream_pushed）不入账
    assert sorted(entry) == [
        "backpressure", "deliveries", "events_in", "graph_version",
        "iteration", "now", "source", "timer_entries", "timer_fired",
        "watermarks",
    ]
    assert entry["iteration"] == 1
    # 水位行保留白名单：累计统计（pushed/dropped）剔除
    assert entry["watermarks"] == [
        {
            "stream": "a.in", "buffer": "Bounded", "capacity": 64,
            "depth": 0, "order": "FIFO", "semantics": "Snapshot",
            "backpressure": 0,
        }
    ]
    assert dash.state["revisions"] == 1
    # RenderSnapshotEvent：指标快照与布局配置投影
    renders = graph.trace_events(kind="RenderSnapshotEvent", stream="ui.render")
    assert len(renders) == 1
    envelope = renders[0]["envelope"]
    assert envelope["subject"] == "view.dash"
    assert envelope["meta"] == {"source": "view", "view_role": "dashboard"}
    assert envelope["payload"]["metric_snapshot"] == snapshot
    assert envelope["payload"]["layout_config"] == {"cols": 2, "title": "指标看板"}
    assert envelope["payload"]["revisions"] == 1


def test_dashboard_repeat_idempotent_revision(roles_graph):
    """【view｜用例｜合｜R-F10-086】重复指标幂等：同内容不计修订（残留重放安全）。"""
    graph = roles_graph
    dash = graph.body("view.dash")
    _engine_metric(graph, 1, ts=1.0)
    graph.run(1)
    assert dash.state["revisions"] == 1
    assert dash.state["ops"] == 1
    # 同内容重放（不同事件 id）：核心内容不变——不计修订不加 ops
    _engine_metric(graph, 1, ts=2.0)
    graph.run(1)
    assert dash.state["revisions"] == 1
    assert dash.state["ops"] == 1
    # 批事件仍产角色事件（渲染快照照发，修订计数稳定）
    renders = graph.trace_events(kind="RenderSnapshotEvent", stream="ui.render")
    assert len(renders) == 2
    assert renders[-1]["envelope"]["payload"]["revisions"] == 1
    # 内容变化才计修订
    _engine_metric(graph, 2, ts=3.0)
    graph.run(1)
    assert dash.state["revisions"] == 2
    assert dash.state["ops"] == 2
    assert dash.state["metric_snapshot"]["Mtr|engine"]["iteration"] == 2


def test_log_role_rotation_buffer(roles_graph):
    """【view｜用例｜正｜R-F10-021】日志角色：轮转缓冲＋本批新增记录事件。"""
    graph = roles_graph
    log = graph.body("view.log")
    assert log.view_role == "log"
    assert log.label == "审计日志"
    assert log.out_kinds == ["LogRecordEvent"]
    assert log.state["rotation"] == 3
    for index in range(5):
        graph.submit(
            "a.in", "Evt", "market.bar", "sym.%d" % index, {"p": index}, ts=1.0 + index,
        )
    graph.run(1)
    buffer = log.state["log_buffer"]
    # 轮转：仅留最新 3 行（ts/kind/subject/event 四键行）
    assert len(buffer) == 3
    assert [row["subject"] for row in buffer] == ["sym.2", "sym.3", "sym.4"]
    assert buffer[-1] == {
        "ts": 5.0, "kind": "market.bar", "subject": "sym.4", "event": {"p": 4},
    }
    # LogRecordEvent：含本批全部新增记录＋缓冲水位
    records = graph.trace_events(kind="LogRecordEvent", stream="ui.render")
    assert len(records) == 1
    payload = records[0]["envelope"]["payload"]
    assert payload["buffer_size"] == 3
    assert [row["subject"] for row in payload["records"]] == [
        "sym.0", "sym.1", "sym.2", "sym.3", "sym.4",
    ]
    assert records[0]["envelope"]["meta"] == {"source": "view", "view_role": "log"}


def test_dynamic_graph_role_particles_and_frames(roles_graph):
    """【view｜用例｜正｜R-F10-022】动态图角色：粒子位置入账、动画帧随事件。"""
    graph = roles_graph
    dyn = graph.body("view.graph")
    assert dyn.view_role == "dynamic_graph"
    assert dyn.label == "行情动态图"
    assert dyn.out_kinds == ["RenderSnapshotEvent"]
    assert dyn.state["graph_layout"] == {"axis": "time"}
    graph.submit("a.in", "Evt", "market.bar", "AAPL", {"p": 1}, ts=1.0)
    graph.submit("a.in", "Evt", "market.tick", "MSFT", {"p": 2}, ts=2.0)
    graph.run(1)
    # 粒子位置按 subject 键入账；动画状态随真实事件（不随机动画）
    assert dyn.state["particle_positions"] == {
        "AAPL": {"kind": "market.bar", "ts": 1.0, "event": {"p": 1}},
        "MSFT": {"kind": "market.tick", "ts": 2.0, "event": {"p": 2}},
    }
    assert dyn.state["animation_state"]["frames"] == 1
    assert dyn.state["animation_state"]["last_kind"] == "market.tick"
    assert dyn.state["animation_state"]["last_ts"] == 2.0
    assert dyn.state["revisions"] == 1
    assert dyn.state["ops"] == 2
    # 内容变化才计帧：新事件 → frames=修订数
    graph.submit("a.in", "Evt", "market.bar", "AAPL", {"p": 3}, ts=3.0)
    graph.run(1)
    assert dyn.state["revisions"] == 2
    assert dyn.state["animation_state"]["frames"] == 2
    assert dyn.state["particle_positions"]["AAPL"]["event"] == {"p": 3}


def test_role_mode_empty_batch_identity(roles_graph):
    """【view｜用例｜正｜R-F10-085】空批原对象返回：不动、不复制、不产出。"""
    dyn = roles_graph.body("view.graph")
    state = dyn.state
    result_state, out = dyn._view(state, [])
    assert result_state is state
    assert out == []


def test_three_role_bodies_coexist(roles_graph):
    """【view｜用例｜合｜R-F10-020】三视图体共存：同一图内看板/日志/动态图。"""
    graph = roles_graph
    # view 非平台单例：三视图体（订阅+物化）同图并存
    assert sorted(
        name for name in graph.engine.body_table if name.startswith("view.")
    ) == ["view.dash", "view.graph", "view.log"]
    assert graph.engine.subscription_table["a.in"] == ["view.log", "view.graph"]
    assert graph.engine.subscription_table["sys.metrics"] == ["view.dash"]
    _engine_metric(graph, 1, ts=1.0)
    graph.submit("a.in", "Evt", "market.bar", "AAPL", {"p": 1}, ts=1.5)
    graph.run(1)
    # 三体各按角色产事件：dashboard/graph→RenderSnapshotEvent，log→LogRecordEvent
    renders = graph.trace_events(kind="RenderSnapshotEvent", stream="ui.render")
    logs = graph.trace_events(kind="LogRecordEvent", stream="ui.render")
    assert {r["envelope"]["subject"] for r in renders} == {"view.dash", "view.graph"}
    assert [r["envelope"]["subject"] for r in logs] == ["view.log"]
    assert graph.body("view.log").state["revisions"] == 1
    assert graph.body("view.graph").state["revisions"] == 1


# ---- 确定性与配置负例（§5）----


def _fixed_cmd(event_id, kind, subject, payload, ts):
    return event_from_dict(
        {
            "id": event_id,
            "ts": float(ts),
            "seq": 0,
            "cat": "Cmd",
            "kind": kind,
            "subject": subject,
            "payload": payload,
            "meta": {},
        }
    )


def test_determinism_double_drive(make_graph):
    """【view｜用例｜合｜R-F10-109】双驱动确定性：视图状态入 store，digest 全等。"""
    def _drive():
        graph = make_graph(dsl=_dsl_view())
        for event in (
            _fixed_cmd("v001", "view.layout", "boards",
                       {"cards": {"card.b": {"y": 4}}}, ts=1.0),
            _fixed_cmd("v002", "view.deck", "boards",
                       {"mode": "grid", "zoom": 2.0}, ts=2.0),
            _fixed_cmd("v003", "view.reset", "boards", {}, ts=3.0),
        ):
            assert graph.engine.submit("view.cmd", event) is True
        graph.run(1)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("view.boards")
    right = second.body("view.boards")
    assert left.state == right.state
    # 命令模式批修订：一批一修订（三令同批），ops 按应用事件数
    assert left.state["revisions"] == 1
    assert left.state["ops"] == 3
    # 视图状态即引擎状态：入 store，digest 跨构建全等
    assert first.store.get("view.boards") == second.store.get("view.boards")
    assert first.digest() == second.digest()
    for change_left, change_right in zip(_changed(first), _changed(second)):
        assert change_left["envelope"]["payload"] == change_right["envelope"]["payload"]


def test_config_negative_missing_command_stream():
    """【view｜用例｜反｜R-F10-038】缺 command_stream/subscribe：工厂拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream()],
        "bodies": [
            {"id": "view.bare", "type": "view", "subscribe": [], "produce": []}
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape("界面统一体必须声明 command_stream 或 subscribe: view.bare"),
    ):
        compile_graph(dsl)


def test_config_negative_role_and_layout():
    """【view｜用例｜反｜R-F10-085】未知视图角色/非法布局：工厂包装 ConfigError。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _stream("view.cmd", ["view.layout"])],
        "bodies": [
            {
                "id": "view.bad",
                "type": "view",
                "subscribe": ["view.cmd"],
                "produce": [],
                "params": {"view_role": "bogus"},
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "界面统一体 view.bad 配置非法: 未知视图角色 view_role: 'bogus'"
        ),
    ):
        compile_graph(dsl)
    dsl["bodies"][0]["params"] = {"layout": "oops"}
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "界面统一体 view.bad 配置非法: layout 必须是 {卡片id: {x/y/folded/col}} 字典: 'oops'"
        ),
    ):
        compile_graph(dsl)
