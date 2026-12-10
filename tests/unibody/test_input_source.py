# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 10/20）：input_source——设计器输入源
（bodies/designer.py InputSourceBody：Cmd user.input（HTTP 编辑信封）→
Evt user.input；seq 体侧单调；payload 原样透传——源角色不做业务判断）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_input_source）：ctl＋sys.designer.bus（schema=DESIGNER_KINDS、
  key id、Bounded、Snapshot、512——run.py:932-939 装配规格镜像）＋
  input_source 平台单例节点。走真实 compile_graph→
  TYPE_FACTORIES._factory_input_source→build_system。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；命令信封经真实总线批处理投递。

§5 自由功能（源角色机制全集）
- Cmd user.input 逐事件转发：received/seq 体侧单调；payload {kind, payload}
  原样透传＋seq；meta {origin: 信封事件 id, source: 信封 meta.source}；
  ts 取信封事件 ts（无墙钟入产物载荷）。
- 自产 Evt user.input 回流总线（subscribe==produce）——cat Evt ≠ Cmd 忽略，
  不构成回环。
- 非 user.input 命令忽略；source 元数据透传；固定 id 双驱动一致；
  单例配置负例。

§7 r_specific 覆盖（5 条全文见 task4/b12-r-digest.md L214-220）
- R-F08-078（装配清单包含 input_source）与
  R-F08-081（装配不包含清单不含 input_source 外的源）与
  R-F10-025（input_source 统一体·源角色）——案例 1-4
  （源角色装配与转发机制全集）。
- R-F10-047（BodyUserInputSource 规约）——案例 2/5
  （seq 单调、origin/source 元数据、payload 透传规约）。
- R-F10-057（user_input ──UserInputEvent──▶ designer）——案例 2/6
  （Evt user.input 事件形状）。
"""

from __future__ import annotations

import re

import pytest

from bodies.designer import InputSourceBody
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


def _dsl_input_source():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "input_source",
                "type": "input_source",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }


@pytest.fixture
def source_graph(make_graph):
    return make_graph(dsl=_dsl_input_source())


def _user_inputs(graph):
    """总线上全部 user.input 事件（Cmd 信封＋Evt 转发），按 (seq, id) 序。"""
    return graph.trace_events(kind="user.input", stream=DESIGNER_BUS_STREAM)


def test_wiring_and_source_role(source_graph):
    """【input_source｜用例｜合｜R-F10-025】装配态：源角色——命令信封入口。"""
    graph = source_graph
    body = graph.body("input_source")
    assert isinstance(body, InputSourceBody)
    assert body.id == "input_source"
    assert body.subscribe == [DESIGNER_BUS_STREAM]
    assert body.produce == [DESIGNER_BUS_STREAM]
    assert body.state == {"received": 0, "seq": 0}
    assert body.label == "设计器输入源"
    assert body.dsl_type == "input_source"
    assert body.dsl_role == "源角色"
    assert body.out_kinds == ["user.input"]
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["input_source"]


def test_cmd_to_evt_passthrough(source_graph):
    """【input_source｜用例｜正｜R-F10-057】命令信封→用户输入事件（透传）。"""
    graph = source_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "user.input", "designer",
        {"kind": "set_model", "payload": {"cells": [1, 2]}}, ts=1.0,
    )
    graph.run(1)
    body = graph.body("input_source")
    assert body.state == {"received": 1, "seq": 1}
    events = _user_inputs(graph)
    assert len(events) == 2  # 注入 Cmd＋体产 Evt
    cmd, evt = events
    assert cmd["cat"] == "Cmd"
    assert evt["cat"] == "Evt"
    # Evt 形状：subject designer；payload {kind, payload, seq} 原样透传＋序号
    assert evt["envelope"]["subject"] == "designer"
    assert evt["envelope"]["payload"] == {"kind": "set_model", "payload": {"cells": [1, 2]}, "seq": 1}
    # meta：origin＝信封事件 id；ts 取信封 ts（源角色不造墙钟）
    assert evt["envelope"]["meta"]["origin"] == cmd["envelope"]["id"]
    assert evt["envelope"]["meta"]["source"] == ""
    assert evt["envelope"]["ts"] == 1.0


def test_seq_monotonic_across_batches(source_graph):
    """【input_source｜用例｜正｜R-F10-047】跨批单调：seq 逐事件递增不回卷。"""
    graph = source_graph
    for seq, ts in ((1, 1.0), (2, 2.0), (3, 3.0)):
        graph.submit(
            DESIGNER_BUS_STREAM, "Cmd", "user.input", "designer",
            {"kind": "op.%d" % seq, "payload": {}}, ts=ts,
        )
        graph.run(1)
    body = graph.body("input_source")
    assert body.state == {"received": 3, "seq": 3}
    evts = [e for e in _user_inputs(graph) if e["cat"] == "Evt"]
    assert [e["envelope"]["payload"]["seq"] for e in evts] == [1, 2, 3]
    assert [e["envelope"]["payload"]["kind"] for e in evts] == ["op.1", "op.2", "op.3"]


def test_own_echo_and_foreign_kinds_ignored(source_graph):
    """【input_source｜用例｜反｜R-F08-081】回流与外类忽略：源角色零回环。"""
    graph = source_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "user.input", "designer",
        {"kind": "set_model", "payload": {}}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "console.eval", "designer",
        {"code": "1+1"}, ts=1.5,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "user.input", "designer",
        {"kind": "forged", "payload": {}}, ts=2.0,
    )
    # 自产 Evt user.input 回流总线（subscribe==produce）——cat Evt ≠ Cmd 忽略
    graph.run(4)
    body = graph.body("input_source")
    assert body.state == {"received": 1, "seq": 1}


def test_source_meta_passthrough(source_graph):
    """【input_source｜用例｜正｜R-F10-047】信封 meta.source 透传（溯源链）。"""
    graph = source_graph
    event = event_from_dict(
        {
            "id": "src00001",
            "ts": 1.0,
            "seq": 0,
            "cat": "Cmd",
            "kind": "user.input",
            "subject": "designer",
            "payload": {"kind": "set_selection", "payload": {"ids": ["b1"]}},
            "meta": {"source": "web-client"},
        }
    )
    assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
    graph.run(1)
    evts = [e for e in _user_inputs(graph) if e["cat"] == "Evt"]
    assert len(evts) == 1
    assert evts[0]["envelope"]["meta"] == {"origin": "src00001", "source": "web-client"}
    assert evts[0]["envelope"]["payload"] == {
        "kind": "set_selection",
        "payload": {"ids": ["b1"]},
        "seq": 1,
    }


def _fixed(event_id, kind, subject, payload, ts):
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
    """【input_source｜用例｜合｜R-F08-078】双驱动一致：origin/seq/payload 无墙钟。"""
    def _drive():
        graph = make_graph(dsl=_dsl_input_source())
        for event in (
            _fixed("i0000001", "user.input", "designer",
                   {"kind": "set_model", "payload": {"a": 1}}, ts=1.0),
            _fixed("i0000002", "user.input", "designer",
                   {"kind": "set_selection", "payload": {}}, ts=2.0),
        ):
            assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
        graph.run(3)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("input_source")
    right = second.body("input_source")
    # received/seq 状态与产物事件载荷（含 meta.origin 定值）跨构建全等
    assert left.state == right.state == {"received": 2, "seq": 2}
    left_evts = [e["envelope"]["payload"] for e in _user_inputs(first) if e["cat"] == "Evt"]
    right_evts = [e["envelope"]["payload"] for e in _user_inputs(second) if e["cat"] == "Evt"]
    assert left_evts == right_evts
    assert left_evts[0]["payload"] == {"a": 1}
    left_meta = [e["envelope"]["meta"] for e in _user_inputs(first) if e["cat"] == "Evt"]
    assert left_meta[0]["origin"] == "i0000001"


def test_singleton_config_negative():
    """【input_source｜用例｜反｜R-F10-025】平台单例约束：id≠input_source 拒编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "input_source2",
                "type": "input_source",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=input_source 必须 id=input_source（当前 'input_source2'）"
        ),
    ):
        compile_graph(dsl)
