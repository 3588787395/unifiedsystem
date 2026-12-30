# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 19/20）：designer——设计器状态真值体
（bodies/designer.py DesignerBody：sys.designer.bus＋timer.ticks 设计
角色，13 键状态后端化——模型/历史/选择/视口＋双定时节拍；UI 十二 kind
纯渲染化，幂等咽喉不增修订号）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_designer）：ctl＋sys.designer.bus（schema=
  DESIGNER_KINDS、key id、Bounded、Snapshot、512——run.py:932-939 装
  配规格镜像）＋timer.ticks（timer.tick、key subject、64）＋designer
  平台单例节点。走真实 compile_graph→TYPE_FACTORIES._factory_designer
  →build_system→register_system_timers（双定时节拍入唯一堆）。
- 链路 DSL（_dsl_chain）：designer＋validator＋problem_view 三体同总
  线（六体平台真实子集）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；user.input 经真实总线批处理，
TimerEvent 经真实定时器堆泵帧。

§5 自由功能（设计器机制全集）
- 接线：13 键零态＋双定时节拍声明（autosave 30s/autovalidate 2s）；
- select/set_view 镜像（str/int 保留、float/None 裁剪；视口合并）；
- add_node 空模型种子起步（坐标表 design.nodes）＋重复/缺名拒绝；
- move_node 落点重放幂等（规范化文本未变不增修订号——任务 5.5）；
- connect/disconnect wire 流挂接（幂等重连不增修订）；
- set_property/delete_property 点路径深写深删；
- undo/redo 栈（历史快照弹压、新变更清重做栈、空栈拒绝）；
- delete_node 选择集随删裁剪；
- 未知 kind 拒绝（seq 计数不回退）；
- run(30) 双节拍可观察（autosave 1/autovalidate 18——pop_due 追帧补发，
  整点对齐 12.0/24.0/36.0 双拍；静默泵帧零事件）；
- autovalidate emit-if-dirty（rev 落后补发 model.changed）；
- designer→validator→problem_view 真实链路（环问题报告到面板）；
- 平台自举（designer 设计含 designer 的图——R-F10-078）；
- 固定 ts 双驱动一致；平台单例负例。

§7 r_specific 覆盖（2 条全文见 task4/b12-r-digest.md）
- R-F10-041（DesignerBody 规格：13 键状态/十二 kind/历史栈≤100/双节
  拍）——案例 1-12、15。
- R-F10-078（平台自举：设计器六体本身是统一体图上的 DSL 体，设计器
  可设计含自身的图）——案例 14。
"""

from __future__ import annotations

import json

import pytest

from config.graph import (
    DESIGNER_BUS_STREAM,
    DESIGNER_KINDS,
    TIMER_TICKS_STREAM,
    ConfigError,
    compile_graph,
)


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


def _timer_stream():
    """定时流：run.py:943-949 装配规格镜像（timer.tick、key subject）。"""
    return _stream(TIMER_TICKS_STREAM, ["timer.tick"], key="subject", capacity=64)


def _dsl_designer():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream(), _timer_stream()],
        "bodies": [
            {
                "id": "designer",
                "type": "designer",
                "subscribe": [DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }


def _dsl_chain():
    """六体平台真实子集：designer＋validator＋problem_view 同总线。"""
    dsl = _dsl_designer()
    dsl["bodies"] = [
        {
            "id": "designer",
            "type": "designer",
            "subscribe": [DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM],
            "produce": [DESIGNER_BUS_STREAM],
        },
        {
            "id": "validator",
            "type": "validator",
            "subscribe": [DESIGNER_BUS_STREAM],
            "produce": [DESIGNER_BUS_STREAM],
        },
        {
            "id": "problem_view",
            "type": "problem_view",
            "subscribe": [DESIGNER_BUS_STREAM],
            "produce": [],
        },
    ]
    return dsl


def _text(model):
    """规范化草稿文本（canonical_model_text 同式：排序＋紧凑分隔）。"""
    return json.dumps(
        model,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _ui(graph, kind, payload, ts=1.0):
    """注入 Evt user.input（真实总线入队；ts 固定——updated 字段确定性）。"""
    from engine.envelope import new_event

    event = new_event(
        "Evt", "user.input", kind,
        {"kind": kind, "payload": payload},
        {}, ts=ts,
    )
    assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
    return event


def _add(graph, name, type_="forwarder", ts=2.0, **coords):
    _ui(graph, "add_node", {"name": name, "type": type_, **coords}, ts=ts)


def _cyclic_model():
    """直连反馈环模型：环问题入 report.issues（DS-CYCLE-01 error）。"""
    return {
        "name": "m",
        "streams": [_stream("s", ["k"], capacity=8)],
        "bodies": [
            {"id": "a", "type": "forwarder", "subscribe": ["s"], "produce": ["s"]}
        ],
    }


# ---- §1/§2 接线（真实装配） ----


def test_wiring_and_timer_registrations(make_graph):
    """【designer｜用例｜正｜R-F10-041】设计角色接线：13 键零态＋双定时节拍。"""
    graph = make_graph(dsl=_dsl_designer())
    body = graph.body("designer")
    assert body.label == "设计器"
    assert body.dsl_type == "designer"
    assert body.dsl_role == "设计角色"
    assert body.subscribe == [DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM]
    assert body.produce == [DESIGNER_BUS_STREAM]
    assert body.out_kinds == [
        "model.changed", "selection.changed", "view.state", "compile.request",
    ]
    assert body.state == {
        "model": {},
        "text": "",
        "history": [],
        "future": [],
        "selection": [],
        "view": {},
        "seq": 0,
        "rev": 0,
        "validated_rev": 0,
        "saved_rev": 0,
        "beats": {"autosave": 0, "autovalidate": 0},
        "last_error": None,
        "updated": 0.0,
    }
    # 双定时节拍声明（唯一堆注册——autosave 30s/autovalidate 2s 无限）
    assert body.timer_registrations() == [
        {"body_id": "designer", "kind": "autosave", "interval": 30.0, "end_time": None},
        {"body_id": "designer", "kind": "autovalidate", "interval": 2.0, "end_time": None},
    ]
    entries = graph.timer_entries()
    assert sorted(entry["kind"] for entry in entries) == ["autosave", "autovalidate"]
    assert all(entry["body"] == "designer" for entry in entries)
    # 订阅表：总线＋定时流双挂接
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["designer"]
    assert graph.engine.subscription_table[TIMER_TICKS_STREAM] == ["designer"]


def test_platform_singleton_config_negative():
    """【designer｜用例｜反｜R-F10-041】单例负例：非 designer id 编译拒绝。"""
    dsl = _dsl_designer()
    dsl["bodies"][0]["id"] = "designer2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert (
        "设计器六体是平台单例体（任务 5）：type=designer 必须 id=designer"
        in str(err.value)
    )


# ---- §5 选择与视口镜像 ----


def test_select_and_view_mirror(make_graph):
    """【designer｜用例｜正｜R-F10-041】select/set_view：选择集类型过滤＋视口合并镜像。"""
    graph = make_graph(dsl=_dsl_designer())
    _ui(graph, "select", {"ids": ["a", 1, 2.5, None]}, ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    # str/int 保留、float/None 裁剪（体侧不猜 UI 语义）
    assert body.state["selection"] == ["a", "1"]
    assert body.state["seq"] == 1
    assert body.state["rev"] == 0  # 选择不改模型
    selection_events = graph.trace_events(kind="selection.changed", stream=DESIGNER_BUS_STREAM)
    assert len(selection_events) == 1
    assert selection_events[0]["envelope"]["payload"] == {"ids": ["a", "1"]}
    assert selection_events[0]["envelope"]["meta"] == {"body": "designer"}
    # set_view：视口字典合并（既有键保留）
    _ui(graph, "set_view", {"view": {"zoom": 2, "pan": {"x": 1}}}, ts=2.0)
    graph.run(1)
    assert body.state["view"] == {"zoom": 2, "pan": {"x": 1}}
    view_events = graph.trace_events(kind="view.state", stream=DESIGNER_BUS_STREAM)
    assert len(view_events) == 1
    assert view_events[0]["envelope"]["payload"] == {"view": {"zoom": 2, "pan": {"x": 1}}}
    _ui(graph, "set_view", {"view": {"zoom": 3}}, ts=3.0)
    graph.run(1)
    assert body.state["view"] == {"zoom": 3, "pan": {"x": 1}}
    # 反：set_view 缺 view 对象拒绝（seq 照计——输入已受理）
    _ui(graph, "set_view", {}, ts=4.0)
    graph.run(1)
    assert body.state["last_error"] == "set_view 需要 view 对象"
    assert body.state["seq"] == 4
    assert body.state["view"] == {"zoom": 3, "pan": {"x": 1}}


# ---- §5 模型变更（九 kind 共用提交咽喉） ----


def test_add_node_from_seed_and_negatives(make_graph):
    """【designer｜用例｜合｜R-F10-041】add_node 空模型种子起步＋重复/缺名拒绝。"""
    graph = make_graph(dsl=_dsl_designer())
    _ui(graph, "add_node", {"name": "n1", "type": "forwarder", "x": 10, "y": 20}, ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    node = {
        "id": "n1",
        "type": "forwarder",
        "label": "n1",
        "subscribe": [],
        "produce": [],
    }
    assert body.state["model"] == {
        "name": "design",  # seed_model 最小可渲染草稿
        "streams": [],
        "bodies": [node],
        "design": {"nodes": {"n1": {"x": 10.0, "y": 20.0}}},
    }
    assert body.state["rev"] == 1
    assert body.state["history"] == []  # 首次提交无前序文本
    assert body.state["text"] == _text(body.state["model"])
    # 产出双事件：model.changed＋compile.request（reason 同 kind）
    model_events = graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)
    assert len(model_events) == 1
    assert model_events[0]["envelope"]["payload"]["reason"] == "add_node"
    assert model_events[0]["envelope"]["payload"]["rev"] == 1
    assert model_events[0]["envelope"]["payload"]["seq"] == 1
    compile_events = graph.trace_events(kind="compile.request", stream=DESIGNER_BUS_STREAM)
    assert len(compile_events) == 1
    assert compile_events[0]["envelope"]["payload"]["reason"] == "add_node"
    # 反：重复体 id 拒绝（不增修订号、不产出事件）
    _ui(graph, "add_node", {"name": "n1", "type": "forwarder"}, ts=2.0)
    graph.run(1)
    assert body.state["last_error"] == "add_node 体 id 重复: n1"
    assert body.state["rev"] == 1
    assert body.state["seq"] == 2
    assert len(graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)) == 1
    # 反：缺 name 拒绝
    _ui(graph, "add_node", {"type": "forwarder"}, ts=3.0)
    graph.run(1)
    assert body.state["last_error"] == "add_node 需要 name"
    assert body.state["seq"] == 3
    assert body.state["rev"] == 1


def test_move_node_idempotent_replay(make_graph):
    """【designer｜用例｜合｜R-F10-041】move_node 落点重放幂等（任务 5.5 幂等咽喉）。"""
    graph = make_graph(dsl=_dsl_designer())
    _ui(graph, "add_node", {"name": "n1", "type": "forwarder", "x": 10, "y": 20}, ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    assert body.state["rev"] == 1
    assert body.state["history"] == []
    # 真实移动：坐标更新＋前序文本入历史
    _ui(graph, "move_node", {"id": "n1", "x": 5, "y": 6}, ts=2.0)
    graph.run(1)
    assert body.state["model"]["design"]["nodes"]["n1"] == {"x": 5.0, "y": 6.0}
    assert body.state["rev"] == 2
    assert len(body.state["history"]) == 1
    # 落点未动的重放：规范化文本未变→不增修订、不入历史、零事件
    _ui(graph, "move_node", {"id": "n1", "x": 5, "y": 6}, ts=3.0)
    graph.run(1)
    assert body.state["rev"] == 2
    assert len(body.state["history"]) == 1
    assert body.state["last_error"] is None
    assert len(graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)) == 2
    # 反：未知体拒绝
    _ui(graph, "move_node", {"id": "zzz", "x": 1, "y": 1}, ts=4.0)
    graph.run(1)
    assert body.state["last_error"] == "move_node 未找到体: 'zzz'"
    assert body.state["rev"] == 2


def test_connect_disconnect_wiring(make_graph):
    """【designer｜用例｜合｜R-F10-041】connect/disconnect：wire 流挂接＋幂等重连。"""
    graph = make_graph(dsl=_dsl_designer())
    _add(graph, "n1", ts=1.0)
    _add(graph, "n2", type_="demo_sink", ts=1.5)
    graph.run(1)
    body = graph.body("designer")
    assert body.state["rev"] == 2
    # 连线：wire.<src>.<dst> 流＋双方端口挂接
    _ui(graph, "connect", {"src": "n1", "dst": "n2"}, ts=2.0)
    graph.run(1)
    model = body.state["model"]
    wire = {
        "name": "wire.n1.n2",
        "schema": ["wire.tick"],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }
    assert model["streams"] == [wire]
    assert model["bodies"][0]["produce"] == ["wire.n1.n2"]
    assert model["bodies"][1]["subscribe"] == ["wire.n1.n2"]
    assert body.state["rev"] == 3
    # 重连幂等：流已存在→规范化文本未变→不增修订号零事件
    _ui(graph, "connect", {"src": "n1", "dst": "n2"}, ts=3.0)
    graph.run(1)
    assert body.state["rev"] == 3
    assert body.state["last_error"] is None
    # 拆线：流与端口挂接全清
    _ui(graph, "disconnect", {"src": "n1", "dst": "n2"}, ts=4.0)
    graph.run(1)
    model = body.state["model"]
    assert model["streams"] == []
    assert model["bodies"][0]["produce"] == []
    assert model["bodies"][1]["subscribe"] == []
    # 反：再拆报连线不存在；未知端点拒绝
    _ui(graph, "disconnect", {"src": "n1", "dst": "n2"}, ts=5.0)
    graph.run(1)
    assert body.state["last_error"] == "disconnect 连线不存在: wire.n1.n2"
    _ui(graph, "connect", {"src": "n1", "dst": "zzz"}, ts=6.0)
    graph.run(1)
    assert body.state["last_error"] == (
        "connect 需要已存在的 src/dst 体（'n1'→'zzz'）"
    )


def test_set_delete_property_and_template(make_graph):
    """【designer｜用例｜合｜R-F10-041】set/delete_property 点路径＋apply_template 负例。"""
    graph = make_graph(dsl=_dsl_designer())
    _add(graph, "n1", ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    # 点路径深设置（params 中间层自动建）
    _ui(graph, "set_property", {"id": "n1", "path": "params.threshold", "value": 5}, ts=2.0)
    graph.run(1)
    node = body.state["model"]["bodies"][0]
    assert node["params"] == {"threshold": 5}
    assert body.state["rev"] == 2
    # 点路径深删除
    _ui(graph, "delete_property", {"id": "n1", "path": "params.threshold"}, ts=3.0)
    graph.run(1)
    assert body.state["model"]["bodies"][0]["params"] == {}
    assert body.state["rev"] == 3
    # 反：删除不存在路径；空路径设置；未知体
    _ui(graph, "delete_property", {"id": "n1", "path": "params.threshold"}, ts=4.0)
    graph.run(1)
    assert body.state["last_error"] == "delete_property 路径不存在: 'params.threshold'"
    _ui(graph, "set_property", {"id": "n1", "path": "", "value": 1}, ts=5.0)
    graph.run(1)
    assert body.state["last_error"] == "set_property 路径为空: ''"
    _ui(graph, "set_property", {"id": "zzz", "path": "p", "value": 1}, ts=6.0)
    graph.run(1)
    assert body.state["last_error"] == "set_property 未找到体: 'zzz'"
    # 反：未知模板拒绝（apply_template 失败前缀统一）
    _ui(graph, "apply_template", {"name": "no.such.template"}, ts=7.0)
    graph.run(1)
    assert body.state["last_error"].startswith("apply_template 失败: ")
    assert "未知模板" in body.state["last_error"]
    assert body.state["rev"] == 3  # 全部拒绝零修订


def test_undo_redo_history(make_graph):
    """【designer｜用例｜正｜R-F10-041】undo/redo 栈：快照弹压＋新变更清重做栈。"""
    graph = make_graph(dsl=_dsl_designer())
    body = graph.body("designer")
    m1 = {"name": "m1", "streams": [], "bodies": []}
    m2 = {
        "name": "m2",
        "streams": [],
        "bodies": [{"id": "a", "type": "forwarder", "subscribe": ["x"], "produce": ["y"]}],
    }
    _ui(graph, "set_model", {"text": _text(m1)}, ts=1.0)
    graph.run(1)
    assert body.state["rev"] == 1
    assert body.state["history"] == []
    _ui(graph, "set_model", {"text": _text(m2)}, ts=2.0)
    graph.run(1)
    assert body.state["rev"] == 2
    assert body.state["history"] == [_text(m1)]  # 前序快照入撤销栈
    assert body.state["model"] == m2
    # undo：撤销栈弹出回 m1，当前文本压重做栈
    _ui(graph, "undo", {}, ts=3.0)
    graph.run(1)
    assert body.state["model"] == m1
    assert body.state["text"] == _text(m1)
    assert body.state["future"] == [_text(m2)]
    assert body.state["history"] == []
    assert body.state["rev"] == 3
    # redo：重做栈弹回 m2
    _ui(graph, "redo", {}, ts=4.0)
    graph.run(1)
    assert body.state["model"] == m2
    assert body.state["future"] == []
    assert body.state["history"] == [_text(m1)]
    assert body.state["rev"] == 4
    # 反：重做栈为空拒绝（不增修订）
    _ui(graph, "redo", {}, ts=5.0)
    graph.run(1)
    assert body.state["last_error"] == "重做栈为空"
    assert body.state["rev"] == 4
    # 反：初始 undo（历史有值但撤销到底后）——再 undo 一次回 m1 后栈空
    _ui(graph, "undo", {}, ts=6.0)
    graph.run(1)
    assert body.state["model"] == m1
    _ui(graph, "undo", {}, ts=7.0)
    graph.run(1)
    assert body.state["last_error"] == "撤销栈为空"
    # 产出事件 reason 序列（4 次真实模型变更）
    reasons = [
        record["envelope"]["payload"]["reason"]
        for record in graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)
    ]
    assert reasons == ["set_model", "set_model", "undo", "redo", "undo"]
    revs = [
        record["envelope"]["payload"]["rev"]
        for record in graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)
    ]
    assert revs == [1, 2, 3, 4, 5]


def test_delete_node_prunes_selection(make_graph):
    """【designer｜用例｜正｜R-F10-041】delete_node：节点/坐标表删＋选择集随删裁剪。"""
    graph = make_graph(dsl=_dsl_designer())
    _add(graph, "n1", ts=1.0)
    _ui(graph, "select", {"ids": ["n1", "keep"]}, ts=1.5)
    graph.run(1)
    body = graph.body("designer")
    assert body.state["selection"] == ["n1", "keep"]
    # 删除：bodies/design.nodes 移除，选择集裁剪被删 id
    _ui(graph, "delete_node", {"id": "n1"}, ts=2.0)
    graph.run(1)
    assert body.state["model"]["bodies"] == []
    assert body.state["model"]["design"]["nodes"] == {}
    assert body.state["selection"] == ["keep"]
    assert body.state["rev"] == 2
    # 反：未知体拒绝
    _ui(graph, "delete_node", {"id": "zzz"}, ts=3.0)
    graph.run(1)
    assert body.state["last_error"] == "delete_node 未找到体: 'zzz'"


def test_unknown_ui_kind_rejected(make_graph):
    """【designer｜用例｜反｜R-F10-041】未知 kind 拒绝：seq 计数不回退零修订。"""
    graph = make_graph(dsl=_dsl_designer())
    _ui(graph, "rename_node", {"id": "n1"}, ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    assert body.state["last_error"] == "未知设计器动作: 'rename_node'"
    assert body.state["seq"] == 1  # 输入已受理计数
    assert body.state["rev"] == 0
    assert graph.pushed(DESIGNER_BUS_STREAM) == 1  # 仅注入，零产出
    # 非 user.input 事件忽略（域外 kind 零触碰）
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "problem.report", "validator", {}, ts=2.0)
    graph.run(1)
    assert body.state["seq"] == 1
    assert body.state["rev"] == 0


# ---- §5 双定时节拍（TimerEvent 泵帧） ----


def test_timer_double_beats_run_30(make_graph):
    """【designer｜用例｜正｜R-F10-041】run(30)：autosave 1 拍＋autovalidate 18 拍，静默泵帧零事件。"""
    graph = make_graph(dsl=_dsl_designer())
    graph.run(30)  # BacktestClock step=1.2：t∈{1.2..36.0}
    body = graph.body("designer")
    # 双节拍可观察：pop_due（timer.py:209）while 弹出全部到期条目且按到期
    # 时刻续订（next_ts+interval，timer.py:224）——autovalidate 截止 2.0..36.0
    # 共 18 个，其中 f10/f20/f30（t=12.0/24.0/36.0）整点对齐双拍；autosave
    # 30.0 恰 f25（t=30.0）1 拍
    assert body.state["beats"] == {"autosave": 1, "autovalidate": 18}
    # 静默泵帧：rev 0==validated_rev 0→emit-if-dirty 不补发
    assert body.state["rev"] == 0
    assert body.state["validated_rev"] == 0
    assert graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM) == []
    assert graph.pushed(DESIGNER_BUS_STREAM) == 0


def test_autovalidate_emit_if_dirty(make_graph):
    """【designer｜用例｜合｜R-F10-041】emit-if-dirty：rev 落后 autovalidate 补发 model.changed。"""
    graph = make_graph(dsl=_dsl_designer())
    body = graph.body("designer")
    # 白盒置脏：rev 落后 validated_rev（模拟校验链未同步的修订）
    body.state["rev"] = 5
    graph.run(2)  # f2（t=2.4）首拍 autovalidate
    assert body.state["beats"]["autovalidate"] == 1
    assert body.state["beats"]["autosave"] == 0
    model_events = graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)
    assert len(model_events) == 1
    payload = model_events[0]["envelope"]["payload"]
    assert payload["reason"] == "autovalidate"
    assert payload["rev"] == 5
    assert payload["seq"] == 0
    assert payload["model"] == {}
    assert body.state["validated_rev"] == 5
    # 追帧不再补发（rev==validated_rev）：f4/f6 两拍静默
    graph.run(4)
    assert body.state["beats"]["autovalidate"] == 3
    assert len(graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)) == 1
    assert body.state["validated_rev"] == 5


# ---- §5 真实链路（六体平台子集） ----


def test_full_chain_validator_problem_view(make_graph):
    """【designer｜用例｜合｜R-F10-041】三体链：set_model 环模型→validator→problem_view 面板。"""
    graph = make_graph(dsl=_dsl_chain())
    cyclic = _cyclic_model()
    _ui(graph, "set_model", {"text": _text(cyclic)}, ts=1.0)
    graph.run(3)  # f1 designer 提交→f2 validator 校验→f3 面板镜像
    designer = graph.body("designer")
    validator = graph.body("validator")
    panel = graph.body("problem_view")
    # designer：模型提交完成（rev 1、文本规范化）
    assert designer.state["rev"] == 1
    assert designer.state["model"] == cyclic
    assert designer.state["text"] == _text(cyclic)
    # validator：真实校验一轮（环问题报告产出）
    assert validator.state["reports"] == 1
    # problem_view：面板镜像环问题（issues 1，lint 0/0——环检测独立于规则 linter）
    assert panel.state["received"] == 1
    assert panel.state["errors"] == 0
    assert panel.state["warnings"] == 0
    assert panel.state["issues"] == 1
    last = panel.state["last"]["report"]
    assert last["issues"][0]["code"] == "DS-CYCLE-01"
    assert last["cycles"] == [
        {"bodies": ["a"], "edges": [{"from": "a", "to": "a", "stream": "s"}], "delayed": False}
    ]
    # 链路留痕：problem.report 由 validator 产出（真实总线批次投递）
    reports = graph.trace_events(kind="problem.report", stream=DESIGNER_BUS_STREAM)
    assert len(reports) == 1
    assert reports[0]["envelope"]["meta"].get("body") == "validator"
    # 提交即同步走校验链：autovalidate 不再补发（rev==validated_rev）
    assert designer.state["validated_rev"] == 1
    assert len(graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)) == 1


def test_bootstrap_designer_designs_designer(make_graph):
    """【designer｜用例｜正｜R-F10-078】平台自举：designer 设计含 designer 的图并规范化回放。"""
    graph = make_graph(dsl=_dsl_designer())
    platform = _dsl_designer()  # 平台自身 DSL（含 designer 体）
    _ui(graph, "set_model", {"text": _text(platform)}, ts=1.0)
    graph.run(1)
    body = graph.body("designer")
    # 统一体设计统一体：草稿即平台图，规范化文本双射回放
    assert body.state["model"] == platform
    assert body.state["text"] == _text(platform)
    assert body.state["rev"] == 1
    assert body.state["last_error"] is None
    # 平台图回放事实：bus/timer 流与 designer 体节点在草稿中可寻址
    model = body.state["model"]
    assert model["bodies"][0]["id"] == "designer"
    assert model["bodies"][0]["subscribe"] == [DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM]
    assert [spec["name"] for spec in model["streams"]] == [
        "ctl", DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM,
    ]
    # 产出事件携带平台图全文（model.changed.model 即草稿真值）
    model_events = graph.trace_events(kind="model.changed", stream=DESIGNER_BUS_STREAM)
    assert model_events[0]["envelope"]["payload"]["model"] == platform


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph):
    """【designer｜用例｜合｜R-F10-041】固定 ts 双驱动：13 键状态与产出事件载荷一致。"""
    states = []
    model_events = []
    for _ in range(2):
        graph = make_graph(dsl=_dsl_designer())
        _ui(graph, "set_model", {"text": _text(_cyclic_model())}, ts=1.0)
        graph.run(1)
        _ui(graph, "add_node", {"name": "n1", "type": "forwarder"}, ts=2.0)
        graph.run(1)
        _ui(graph, "undo", {}, ts=3.0)
        graph.run(1)
        states.append(dict(graph.body("designer").state))
        model_events.append([
            dict(record["envelope"]["payload"])
            for record in graph.trace_events(
                kind="model.changed", stream=DESIGNER_BUS_STREAM)
        ])
    assert states[0] == states[1]
    assert model_events[0] == model_events[1]
    reasons = [payload["reason"] for payload in model_events[0]]
    assert reasons == ["set_model", "add_node", "undo"]
    revs = [payload["rev"] for payload in model_events[0]]
    assert revs == [1, 2, 3]
