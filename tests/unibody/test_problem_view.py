# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 16/20）：problem_view——问题面板体
（bodies/designer.py ProblemViewBody：sys.designer.bus 订阅者，
problem.report → lint 摘要/issues 计数/最近报告镜像；零产出）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_problem_view）：ctl＋sys.designer.bus（schema=
  DESIGNER_KINDS、key id、Bounded、Snapshot、512——run.py:932-939 装配
  规格镜像）＋problem_view 平台单例节点。走真实 compile_graph→
  TYPE_FACTORIES._factory_problem_view→build_system。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；问题报告经真实总线批处理投递。

§5 自由功能（面板机制全集）
- problem.report 逐事件镜像：received/errors/warnings/issues/last 五计数；
- 报告替换语义（面板显示最新一份，非累加）；
- 非 problem.report 忽略（本域外 kind 零触碰）；
- 零产出（produce=[]：无回执、无回流，问题面板是纯汇）；
- validator→problem_view 真实链路（problem.report 经总线到达面板——
  R-F10-060 问题事件消费侧）；
- 固定 ts 双驱动一致；平台单例配置负例。

§7 r_specific 覆盖（2 条全文见 task4/b12-r-digest.md L243-247）
- R-F07-108（linter errors/warnings/hints、定位、修复建议、规则编号）
  ——案例 2/3/6（报告四要素经面板计数镜像；规则细节在 report 全文）。
- R-F09-030（问题实时呈现面板）——案例 2/4/6/8（实时=逐事件镜像＋
  最新报告替换）。
"""

from __future__ import annotations

import pytest

from config.graph import (
    DESIGNER_BUS_STREAM,
    DESIGNER_KINDS,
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


def _dsl_problem_view():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _bus_stream()],
        "bodies": [
            {
                "id": "problem_view",
                "type": "problem_view",
                "subscribe": [DESIGNER_BUS_STREAM],
                "produce": [],
            }
        ],
    }


def _dsl_validator_chain():
    """validator＋problem_view 同总线：问题事件真实消费链。"""
    dsl = _dsl_problem_view()
    dsl["bodies"] = [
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


def _report(errors=0, warnings=0, issues=None):
    """问题报告载荷：lint 摘要＋issues 清单（报告全文口径）。"""
    issues = list(issues or [])
    return {
        "report": {
            "lint": {
                "summary": {"errors": errors, "warnings": warnings},
                "issues": issues,
            },
            "issues": issues,
        }
    }


# ---- §1/§2 接线（真实装配） ----


def test_singleton_wiring(make_graph):
    """【problem_view｜用例｜正｜R-F09-030】平台单例接线：总线订阅＋零产出＋五计数零。"""
    graph = make_graph(dsl=_dsl_problem_view())
    body = graph.body("problem_view")
    assert body.label == "问题面板体"
    assert body.dsl_type == "problem_view"
    assert body.dsl_role == "视图角色"
    assert body.subscribe == [DESIGNER_BUS_STREAM]
    assert body.produce == []
    assert body.state == {
        "received": 0,
        "errors": 0,
        "warnings": 0,
        "issues": 0,
        "last": None,
    }
    # 订阅表：面板挂接设计器总线（真实 EventBus subscription_table）
    assert graph.engine.subscription_table[DESIGNER_BUS_STREAM] == ["problem_view"]


def test_platform_singleton_config_negative():
    """【problem_view｜用例｜反｜R-F09-030】单例负例：非 problem_view id 编译拒绝。"""
    dsl = _dsl_problem_view()
    dsl["bodies"][0]["id"] = "problem_view2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert "设计器六体是平台单例体（任务 5）：type=problem_view 必须 id=problem_view" in str(err.value)


# ---- §5 报告镜像（面板机制） ----


def test_report_mirror_counts(make_graph):
    """【problem_view｜用例｜正｜R-F07-108】problem.report 镜像：errors/warnings/issues/last。"""
    graph = make_graph(dsl=_dsl_problem_view())
    payload = _report(
        errors=2,
        warnings=1,
        issues=[{"rule": "L1", "level": "error"}, {"rule": "L2", "level": "warning"}],
    )
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "problem.report", "designer", payload, ts=1.0)
    graph.run(1)
    body = graph.body("problem_view")
    assert body.state["received"] == 1
    assert body.state["errors"] == 2
    assert body.state["warnings"] == 1
    assert body.state["issues"] == 2
    # last＝最近报告全文（定位/修复建议/规则编号经报告原文携带，R-F07-108）
    assert body.state["last"] == payload
    assert body.state["last"]["report"]["lint"]["summary"] == {"errors": 2, "warnings": 1}


def test_report_replacement_not_accumulation(make_graph):
    """【problem_view｜用例｜合｜R-F09-030】面板显示最新一份：计数替换而非累加。"""
    graph = make_graph(dsl=_dsl_problem_view())
    first = _report(errors=3, warnings=2, issues=[{"rule": "L1"}])
    second = _report(errors=1, warnings=0, issues=[])
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "problem.report", "designer", first, ts=1.0)
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "problem.report", "designer", second, ts=2.0)
    graph.run(1)
    body = graph.body("problem_view")
    assert body.state["received"] == 2
    assert body.state["errors"] == 1
    assert body.state["warnings"] == 0
    assert body.state["issues"] == 0
    assert body.state["last"] == second


def test_foreign_kinds_ignored(make_graph):
    """【problem_view｜用例｜反｜R-F09-030】非 problem.report 忽略：面板计数零触碰。"""
    graph = make_graph(dsl=_dsl_problem_view())
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer", {"rev": 1}, ts=1.0)
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "compile.request", "designer", {"rev": 1}, ts=1.5)
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "view.state", "designer", {"view": {}}, ts=2.0)
    graph.run(1)
    body = graph.body("problem_view")
    assert body.state == {
        "received": 0,
        "errors": 0,
        "warnings": 0,
        "issues": 0,
        "last": None,
    }


def test_zero_output_pure_sink(make_graph):
    """【problem_view｜用例｜反｜R-F09-030】纯汇零产出：处理后总线无新增事件。"""
    graph = make_graph(dsl=_dsl_problem_view())
    graph.submit(
        DESIGNER_BUS_STREAM, "Evt", "problem.report", "designer", _report(errors=1), ts=1.0
    )
    graph.run(2)
    # 总线上 problem.report 仍只有注入那一条（面板不回执、不回流）
    records = graph.trace_events(kind="problem.report", stream=DESIGNER_BUS_STREAM)
    assert len(records) == 1
    assert graph.pushed(DESIGNER_BUS_STREAM) == 1
    # 交付闭环：该报告已 delivered→processed（面板真实消费）
    assert records[0]["status"] == "processed"


# ---- §5 validator→problem_view 真实链路 ----


def test_validator_chain_feeds_panel(make_graph):
    """【problem_view｜用例｜合｜R-F07-108】validator 链路：环问题报告实时到面板。"""
    graph = make_graph(dsl=_dsl_validator_chain())
    # 直连反馈环模型：环问题入 report.issues（DS-CYCLE-01 error），
    # lint.summary 保持 0/0（环检测独立于规则 linter——报告分层事实）
    cyclic = {
        "name": "m",
        "streams": [
            {
                "name": "s",
                "schema": ["k"],
                "key": "subject",
                "order": "FIFO",
                "buffer": "Bounded",
                "semantics": "Snapshot",
                "capacity": 8,
            }
        ],
        "bodies": [
            {"id": "a", "type": "forwarder", "subscribe": ["s"], "produce": ["s"]}
        ],
    }
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer", {"model": cyclic}, ts=1.0)
    graph.run(2)
    body = graph.body("problem_view")
    assert body.state["received"] == 1
    # 面板镜像口径：errors/warnings 来自 lint.summary（0/0），issues 来自
    # report.issues（环问题 1 条）
    assert body.state["errors"] == 0
    assert body.state["warnings"] == 0
    assert body.state["issues"] == 1
    # 报告全文到达面板：环问题带规则编号（DS-CYCLE-01）
    last = body.state["last"]["report"]
    assert last["issues"][0]["code"] == "DS-CYCLE-01"
    assert last["issues"][0]["level"] == "error"
    assert last["cycles"] == [
        {"bodies": ["a"], "edges": [{"from": "a", "to": "a", "stream": "s"}], "delayed": False}
    ]
    # 链路事件留痕：problem.report 由 validator 产出（真实总线批次投递）
    reports = graph.trace_events(kind="problem.report", stream=DESIGNER_BUS_STREAM)
    assert len(reports) == 1
    assert reports[0]["envelope"]["meta"].get("body") == "validator"


def test_validator_chain_clean_model_zero_errors(make_graph):
    """【problem_view｜用例｜合｜R-F07-108】合法草稿链路：面板镜像零错误零问题。"""
    graph = make_graph(dsl=_dsl_validator_chain())
    # 可编译合法模型（streams/bodies 非空——空表不过类型校验 T1/T2）
    clean = {
        "name": "m",
        "streams": [
            {
                "name": "a.in",
                "schema": ["k"],
                "key": "subject",
                "order": "FIFO",
                "buffer": "Bounded",
                "semantics": "Snapshot",
                "capacity": 8,
            },
            {
                "name": "a.out",
                "schema": ["k"],
                "key": "subject",
                "order": "FIFO",
                "buffer": "Bounded",
                "semantics": "Snapshot",
                "capacity": 8,
            },
        ],
        "bodies": [
            {"id": "fwd", "type": "forwarder", "subscribe": ["a.in"], "produce": ["a.out"]},
            {"id": "sink", "type": "demo_sink", "subscribe": ["a.out"], "produce": []},
        ],
    }
    graph.submit(DESIGNER_BUS_STREAM, "Evt", "model.changed", "designer", {"model": clean}, ts=1.0)
    graph.run(2)
    body = graph.body("problem_view")
    assert body.state["received"] == 1
    assert body.state["errors"] == 0
    assert body.state["issues"] == 0
    assert body.state["last"]["report"]["ok"] is True


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph):
    """【problem_view｜用例｜合｜R-F09-030】固定 ts 双驱动：五计数与最近报告一致。"""
    states = []
    for _ in range(2):
        graph = make_graph(dsl=_dsl_problem_view())
        graph.submit(
            DESIGNER_BUS_STREAM, "Evt", "problem.report", "designer",
            _report(errors=2, warnings=1, issues=[{"rule": "L1"}]),
            ts=3.0,
        )
        graph.run(1)
        states.append(dict(graph.body("problem_view").state))
    assert states[0] == states[1]
