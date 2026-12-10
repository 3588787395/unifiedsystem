# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 9/20）：validator——设计校验体
（bodies/designer.py ValidatorBody：model.changed → validate_design/lint
纯函数 → problem.report；生命周期 validate 真校验接线）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_validator）：ctl＋sys.designer.bus（schema=DESIGNER_KINDS、
  key id、Bounded、Snapshot、512——run.py:932-939 装配规格镜像）＋validator
  平台单例节点。走真实 compile_graph→TYPE_FACTORIES._factory_validator→
  build_system。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；模型变更经真实总线批处理投递。

§5 自由功能（校验机制全集）
- model.changed 逐事件校验：evaluate=validate_design 纯函数（类型检查→编译
  →lint→环检测，绝不抛出）→ problem.report 逐请求（含 report 全文）。
- 校验报告四径：合法草稿（ok=True）/破损草稿（compile_error 降级）/
  直连反馈环（DS-CYCLE-01 error）——问题面板数据源（R-F08-071）。
- validate_definition_payload（生命周期 validate 真校验，任务 4 交接点）：
  {schema, errors, lint, safefix} 四分支纯函数（schema 拒/无图/带图）。
- 非 model.changed 忽略（含自身 problem.report 回流不重入）；报告可达
  renderer（R-F10-061）；固定 id 双驱动一致；单例配置负例。

§7 r_specific 覆盖（6 条全文见 task4/b12-r-digest.md L205-212）
- R-F08-071（校验器统一体 M1 M2 M7 M8 问题面板）——案例 2-4/8-10
  （问题面板数据：报告全文、错误降级、环问题、lifecycle 报告形状）。
- R-F10-027（校验角色：订阅模型，产出问题事件）与
  R-F10-099（6. 校验 = validator 订阅 ModelChangedEvent，产出 ProblemEvent）
  ——案例 1/2。
- R-F10-059（designer ──ModelChangedEvent──▶ validator）——案例 2/5。
- R-F10-060（validator ──ProblemEvent──▶ problem_view）与
  R-F10-061（validator ──ProblemEvent──▶ renderer）——案例 7。
"""

from __future__ import annotations

import re

import pytest

from bodies.designer import ValidatorBody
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


def _dsl_validator():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "validator",
                "type": "validator",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }


def _dsl_validator_with_renderer():
    """问题报告链路：validator ──problem.report──▶ renderer。"""
    dsl = _dsl_validator()
    dsl["bodies"].append(
        {
            "id": "renderer",
            "type": "renderer",
            "subscribe": [DESIGNER_BUS_STREAM],
            "produce": [DESIGNER_BUS_STREAM],
        }
    )
    return dsl


# 合法草稿（探针实证：validate_design ok=True、无环、lint 1 警告 33 规则）
_TINY_MODEL = {
    "version": "v1",
    "streams": [
        _stream("demo.in", ["demo.mapped"]),
        _stream("demo.out", ["demo.mapped"]),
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

# 破损草稿：体引用未声明流（类型层 [T2] 拒 → validate_design 降级）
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

# 直连反馈环草稿（R-F07-122：未插入延迟统一体的自环——画布口径）
_SELF_LOOP_MODEL = {
    "version": "v1",
    "streams": [_stream("s1", ["tick"])],
    "bodies": [
        {
            "id": "f1",
            "type": "forwarder",
            "subscribe": ["s1"],
            "produce": ["s1"],
        }
    ],
}


@pytest.fixture
def validator_graph(make_graph):
    return make_graph(dsl=_dsl_validator())


def _reports(graph):
    return graph.trace_events(kind="problem.report", stream=DESIGNER_BUS_STREAM)


def test_wiring_and_validate_role(validator_graph):
    """【validator｜用例｜合｜R-F10-027】装配态：校验角色——订阅模型产问题。"""
    graph = validator_graph
    body = graph.body("validator")
    assert isinstance(body, ValidatorBody)
    assert body.id == "validator"
    assert body.subscribe == [DESIGNER_BUS_STREAM]
    assert body.produce == [DESIGNER_BUS_STREAM]
    assert body.state == {"reports": 0, "last": None}
    assert body.label == "设计校验体"
    assert body.dsl_type == "validator"
    assert body.dsl_role == "校验角色"
    assert body.out_kinds == ["problem.report"]
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["validator"]


def test_model_changed_emits_problem_report(validator_graph):
    """【validator｜用例｜正｜R-F10-099】模型变更→问题事件（报告全文入载荷）。"""
    graph = validator_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _TINY_MODEL, "rev": 6, "reason": "user"}, ts=1.0,
    )
    graph.run(1)
    body = graph.body("validator")
    # 逐事件校验：reports 计数与 last 镜像（ts 取变更事件 ts，无墙钟入 state）
    assert body.state["reports"] == 1
    assert body.state["last"]["rev"] == 6
    assert body.state["last"]["reason"] == "user"
    assert body.state["last"]["ts"] == 1.0
    # problem.report 载荷＝记录四键，report 为 validate_design 纯函数产物
    reports = _reports(graph)
    assert len(reports) == 1
    record = reports[0]["envelope"]["payload"]
    assert record["rev"] == 6
    assert record["reason"] == "user"
    assert record["ts"] == 1.0
    assert record["report"]["ok"] is True
    assert record["report"]["compile_error"] is None
    assert record["report"]["cycles"] == []
    assert record["report"]["issues"] == []


def test_broken_model_report_degrades_never_raises(validator_graph):
    """【validator｜用例｜反｜R-F08-071】破损草稿：报告降级 ok=False 不抛出。"""
    graph = validator_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _BROKEN_MODEL, "rev": 2}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": "junk-not-dict", "rev": 3}, ts=1.5,
    )
    graph.run(1)
    body = graph.body("validator")
    assert body.state["reports"] == 2
    reports = _reports(graph)
    # 破损草稿：compile_error 降级（类型层 [T2] 拒）
    first = reports[0]["envelope"]["payload"]["report"]
    assert first["ok"] is False
    assert first["compile_error"].startswith("ConfigError: ")
    assert first["cycles"] == []
    assert first["issues"] == [
        {
            "code": "DS-COMPILE-01",
            "level": "error",
            "body_ids": [],
            "message": "编译失败: %s" % first["compile_error"],
        }
    ]
    # 非字典草稿：evaluate({}) 同径降级（绝不抛出）
    second = reports[1]["envelope"]["payload"]["report"]
    assert second["ok"] is False
    assert second["compile_error"].startswith("ConfigError: ")


def test_cycle_model_report_problem_panel(validator_graph):
    """【validator｜用例｜反｜R-F08-071】直连反馈环：DS-CYCLE-01 error 入面板。"""
    graph = validator_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _SELF_LOOP_MODEL, "rev": 8}, ts=1.0,
    )
    graph.run(1)
    record = _reports(graph)[-1]["envelope"]["payload"]
    report = record["report"]
    # 环检测：非延迟环 error（body_ids 定位 + 修复指向显式延迟统一体）
    assert report["ok"] is False
    assert report["cycles"] == [
        {
            "bodies": ["f1"],
            "edges": [{"from": "f1", "to": "f1", "stream": "s1"}],
            "delayed": False,
        }
    ]
    assert report["issues"] == [
        {
            "code": "DS-CYCLE-01",
            "level": "error",
            "body_ids": ["f1"],
            "message": "反馈环未插入延迟统一体: f1 → f1",
        }
    ]


def test_per_event_reports_in_batch(validator_graph):
    """【validator｜用例｜正｜R-F10-059】同批两变更：逐事件两报告。"""
    graph = validator_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _TINY_MODEL, "rev": 1}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _BROKEN_MODEL, "rev": 2}, ts=2.0,
    )
    graph.run(1)
    body = graph.body("validator")
    assert body.state["reports"] == 2
    assert body.state["last"]["rev"] == 2
    revs = [r["envelope"]["payload"]["rev"] for r in _reports(graph)]
    assert revs == [1, 2]


def test_foreign_kinds_and_own_echo_ignored(validator_graph):
    """【validator｜用例｜反｜R-F10-027】只认 Evt model.changed；回流不重入。"""
    graph = validator_graph
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "user.input", "designer", {"kind": "set_model"}, ts=1.0,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Cmd", "model.changed", "designer",
        {"model": _TINY_MODEL, "rev": 1}, ts=1.5,
    )
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _TINY_MODEL, "rev": 4}, ts=2.0,
    )
    graph.run(2)
    body = graph.body("validator")
    # 仅 rev=4 一案：Cmd cat 与 user.input 忽略；自身 problem.report 回流零效
    assert body.state["reports"] == 1
    assert body.state["last"]["rev"] == 4
    assert len(_reports(graph)) == 1


def test_problem_report_reaches_renderer(make_graph):
    """【validator｜用例｜正｜R-F10-061】问题事件→renderer：问题面板链路。"""
    graph = make_graph(dsl=_dsl_validator_with_renderer())
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer",
        {"model": _SELF_LOOP_MODEL, "rev": 5}, ts=1.0,
    )
    graph.run(2)
    renderer = graph.body("renderer")
    # renderer 是总线全订户：帧 1 镜像 model.changed（model 入 state），帧 2
    # 镜像 validator 的 problem.report（report 全文入 problems）——两次物化
    assert renderer.state["version"] == 2
    assert renderer.state["problems"]["ok"] is False
    assert renderer.state["problems"]["issues"][0]["code"] == "DS-CYCLE-01"
    assert renderer.state["rev"] == 5
    # RenderSnapshot 每次物化一帧：帧 1（model.changed，problems 未定 issues=0）
    # 与帧 2（problem.report，issues=1）
    snapshots = graph.trace_events(kind="RenderSnapshot", stream=DESIGNER_BUS_STREAM)
    assert len(snapshots) == 2
    assert snapshots[0]["envelope"]["payload"]["issues"] == 0
    assert snapshots[1]["envelope"]["payload"]["issues"] == 1
    assert snapshots[1]["envelope"]["payload"]["version"] == 2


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
    """【validator｜用例｜合｜R-F08-071】双驱动一致：报告与 state 无墙钟。"""
    def _drive():
        graph = make_graph(dsl=_dsl_validator())
        for event in (
            _fixed("v001", "model.changed", "designer",
                   {"model": _TINY_MODEL, "rev": 1}, ts=1.0),
            _fixed("v002", "model.changed", "designer",
                   {"model": _SELF_LOOP_MODEL, "rev": 2}, ts=2.0),
        ):
            assert graph.engine.submit(DESIGNER_BUS_STREAM, event) is True
        graph.run(2)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("validator")
    right = second.body("validator")
    # last.ts 取变更事件 ts、report 为纯函数产物——state 全键逐字段一致
    assert left.state == right.state
    assert left.state["reports"] == 2
    assert left.state["last"]["ts"] == 2.0
    assert left.state["last"]["report"]["issues"][0]["code"] == "DS-CYCLE-01"
    # 报告事件载荷跨构建全等（信封 ts 墙钟不入载荷比对面）
    left_reports = [r["envelope"]["payload"] for r in _reports(first)]
    right_reports = [r["envelope"]["payload"] for r in _reports(second)]
    assert left_reports == right_reports


def test_validate_definition_payload_schema_gate():
    """【validator｜用例｜反｜R-F08-071】lifecycle 真校验：schema 拒（lint 短路）。"""
    payload = ValidatorBody.validate_definition_payload({})
    assert payload["schema"] is False
    assert payload["errors"] == [
        "id 必须是非空字符串（doc C §2.1 必填）",
        "role 必须是非空字符串（doc C §2.1 必填）",
    ]
    assert payload["lint"] is None
    # safefix 各分支都给：schema 失败态的 version/modules 补全正是修复候选
    assert isinstance(payload["safefix"], list)


def test_validate_definition_payload_without_graph():
    """【validator｜用例｜正｜R-F08-071】lifecycle 真校验：无图定义 lint=None。"""
    payload = ValidatorBody.validate_definition_payload(
        {"id": "demo.body", "role": "示例角色"}
    )
    assert payload == {
        "schema": True,
        "errors": [],
        "lint": None,
        "safefix": payload["safefix"],
    }
    assert isinstance(payload["safefix"], list)


def test_validate_definition_payload_with_graph():
    """【validator｜用例｜合｜R-F08-071】lifecycle 真校验：带图走 compile+lint。"""
    payload = ValidatorBody.validate_definition_payload(
        {"id": "demo.body", "role": "示例角色", "graph": _TINY_MODEL}
    )
    assert payload["schema"] is True
    assert payload["errors"] == []
    lint = payload["lint"]
    assert lint["ok"] is True
    assert lint["error"] is None
    assert lint["summary"]["errors"] == 0
    assert isinstance(lint["issues"], list)
    assert isinstance(payload["safefix"], list)


def test_singleton_config_negative():
    """【validator｜用例｜反｜R-F10-027】平台单例约束：id≠validator 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "validator2",
                "type": "validator",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [DESIGNER_BUS_STREAM],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=validator 必须 id=validator（当前 'validator2'）"
        ),
    ):
        compile_graph(dsl)
