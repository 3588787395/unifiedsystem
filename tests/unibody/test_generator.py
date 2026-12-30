# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 12/20）：generator——生成器统一体
（bodies/generator.py：ctl 控制流上的生成角色，generate.request/
definition.changed → config.generate.generate_artifact 同一条确定性管线
→ sys.artifacts 流 artifact.generated/artifact.error；同定义同目标 →
同产物字节，doc C §6.1）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_generator）：ctl 流（控制流契约，schema 含
  generate.request/definition.changed）＋sys.artifacts 产物流＋
  generator 平台单例节点。走真实 compile_graph→TYPE_FACTORIES.
  _factory_generator→build_system（非设计器六体单例族——仍单例 id）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；请求经真实控制流批处理。

§5 自由功能（生成器机制全集）
- generate.request→artifact.generated（八键载荷：target/name/version/
  generator/sha256/hash/bytes/source_digest；meta source/request_id；
  subject=target）；
- definition.changed 同管线（定义变更即生成事件）；
- 缺省目标 headless-script（DEFAULT_TARGET 兜底）；
- 缺定义→artifact.error 固定文案（不吞错、不崩引擎）；
- 未知目标→generate_artifact ValueError 透传 error 通道；
- 确定性：同定义同目标双请求＋跨驱动 sha256 相等（doc C §6.1）；
- 混合批次完整性（一成二败）；非本域 kind 忽略；单例负例。

§7 r_specific 覆盖（1 条全文见 task4/b12-r-digest.md L259-262）
- R-F11-051（生成器统一体：订阅控制流/产出产物事件/确定性管线）——
  案例 1/2/8（接线＋生成事件＋确定性）。
"""

from __future__ import annotations

import re

import pytest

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
    """控制流：定时控制（sys.timer.control）＋生成请求（generator）共流。"""
    return _stream(
        "ctl",
        [
            "ctrl.timer.register",
            "ctrl.graph.switch",
            "generate.request",
            "definition.changed",
        ],
        semantics="Command",
        capacity=32,
    )


def _artifacts_stream():
    return _stream(
        "sys.artifacts",
        ["artifact.generated", "artifact.error"],
        key="subject",
        semantics="Snapshot",
        capacity=64,
    )


def _dsl_generator():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _artifacts_stream()],
        "bodies": [
            {
                "id": "generator",
                "type": "generator",
                "subscribe": ["ctl"],
                "produce": ["sys.artifacts"],
            }
        ],
    }


_DESIGN = {
    "name": "demo",
    "version": "1.0.0",
    "streams": [
        _stream("a.in", ["tick"]),
        _stream("a.out", ["tick"]),
    ],
    "bodies": [
        {"id": "f1", "type": "forwarder", "subscribe": ["a.in"], "produce": ["a.out"]},
        {"id": "sink", "type": "demo_sink", "subscribe": ["a.out"], "produce": []},
    ],
}


_HEX64 = re.compile(r"^[0-9a-f]{64}$")


@pytest.fixture
def generator_graph(make_graph):
    return make_graph(dsl=_dsl_generator())


def _cmd(graph, kind, payload, ts=1.0):
    """注入控制流请求（真实总线）。"""
    from engine.envelope import new_event

    event = new_event(
        "Cmd", kind, str(payload.get("target") or kind), payload, {}, ts=ts,
    )
    assert graph.engine.submit("ctl", event) is True
    return event


def _generated(graph):
    return graph.trace_events(kind="artifact.generated", stream="sys.artifacts")


def _errors(graph):
    return graph.trace_events(kind="artifact.error", stream="sys.artifacts")


# ---- §1/§2 接线（真实装配） ----


def test_wiring_modules_and_role(generator_graph):
    """【generator｜用例｜正｜R-F11-051】生成角色接线：三模块开关＋双计数零。"""
    graph = generator_graph
    body = graph.body("generator")
    assert body.id == "generator"
    assert body.label == "生成器体（生成角色）"
    assert body.dsl_type == "generator"
    assert body.dsl_role == "生成角色"
    assert body.role == "生成角色"
    assert body.subscribe == ["ctl"]
    assert body.produce == ["sys.artifacts"]
    assert body.out_kinds == ["artifact.generated", "artifact.error"]
    # modules 恰三键（doc C §6.3:246——订阅/产出/快照）
    assert body.modules == {"subscribe": True, "produce": True, "snapshot": True}
    assert body.state == {"generated": 0, "failed": 0}
    # 接线：生成器与定时控制体共订控制流
    subscribers = graph.engine.subscription_table["ctl"]
    assert "generator" in subscribers
    assert "sys.timer.control" in subscribers


def test_platform_singleton_config_negative():
    """【generator｜用例｜反｜R-F11-051】单例负例：非 generator id 编译拒绝。"""
    dsl = _dsl_generator()
    dsl["bodies"][0]["id"] = "generator2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert "设计器六体是平台单例体（任务 5）：type=generator 必须 id=generator" in str(err.value)


# ---- §5 生成事件 ----


def test_generate_request_emits_artifact(generator_graph):
    """【generator｜用例｜正｜R-F11-051】生成请求→产物事件：八键载荷＋请求链。"""
    graph = generator_graph
    event = _cmd(
        graph,
        "generate.request",
        {"definition": _DESIGN, "target": "execution-plan"},
        ts=5.0,
    )
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 1, "failed": 0}
    generated = _generated(graph)
    assert len(generated) == 1
    art = generated[0]
    assert art["subject"] == "execution-plan"
    env = art["envelope"]
    payload = env["payload"]
    # 八键产物载荷（text/files 留装配落盘面——事件面只带摘要）
    assert sorted(payload.keys()) == sorted(
        [
            "target", "name", "version", "generator",
            "sha256", "hash", "bytes", "source_digest",
        ]
    )
    assert payload["target"] == "execution-plan"
    assert payload["name"] == "demo"
    assert payload["version"] == "1.0.0"
    assert payload["generator"] == "generator v1"
    assert _HEX64.match(payload["sha256"])
    assert _HEX64.match(payload["hash"])
    assert _HEX64.match(payload["source_digest"])
    assert payload["bytes"] > 0
    # sha256（全文摘要）与 hash（头后内容摘要）两摘要并存且相异
    assert payload["sha256"] != payload["hash"]
    # meta 请求链 + ts 镜像
    assert env["meta"] == {"source": "generator", "request_id": event.id}
    assert env["ts"] == 5.0
    assert _errors(graph) == []


def test_definition_changed_same_pipeline(generator_graph):
    """【generator｜用例｜正｜R-F11-051】定义变更同管线：definition.changed 生成。"""
    graph = generator_graph
    _cmd(
        graph,
        "definition.changed",
        {"definition": _DESIGN, "target": "execution-plan"},
        ts=2.0,
    )
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 1, "failed": 0}
    generated = _generated(graph)
    assert len(generated) == 1
    assert generated[0]["envelope"]["payload"]["target"] == "execution-plan"


def test_default_target_headless_script(generator_graph):
    """【generator｜用例｜正｜R-F11-051】缺省目标：headless-script 兜底生成。"""
    graph = generator_graph
    _cmd(graph, "generate.request", {"definition": _DESIGN}, ts=1.0)
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 1, "failed": 0}
    generated = _generated(graph)
    assert generated[0]["subject"] == "headless-script"
    assert generated[0]["envelope"]["payload"]["target"] == "headless-script"


# ---- §5 错误通道（不吞错、不崩引擎） ----


def test_missing_definition_error_channel(generator_graph):
    """【generator｜用例｜反｜R-F11-051】缺定义：artifact.error 固定文案留痕。"""
    graph = generator_graph
    event = _cmd(graph, "generate.request", {}, ts=1.0)
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 0, "failed": 1}
    errors = _errors(graph)
    assert len(errors) == 1
    env = errors[0]["envelope"]
    assert env["payload"] == {
        "target": "headless-script",
        "error": "生成请求缺少定义（payload.definition 必须是 JSON 对象）",
        "request_id": event.id,
    }
    # 无 subject 兜底：沿用请求 subject（_cmd 无 target → kind 名）
    assert errors[0]["subject"] == "generate.request"
    assert env["meta"] == {"source": "generator"}
    assert _generated(graph) == []


def test_unknown_target_error_channel(generator_graph):
    """【generator｜用例｜反｜R-F11-051】未知目标：ValueError 经 error 通道透传。"""
    graph = generator_graph
    event = _cmd(
        graph,
        "generate.request",
        {"definition": _DESIGN, "target": "nope"},
        ts=1.0,
    )
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 0, "failed": 1}
    errors = _errors(graph)
    assert len(errors) == 1
    payload = errors[0]["envelope"]["payload"]
    assert payload["target"] == "nope"
    assert payload["request_id"] == event.id
    assert payload["error"] == (
        "未知生成目标 'nope'（可用: sdk-skeleton, library, headless-script, "
        "ui-package, execution-plan, test-stub, docs）"
    )
    assert errors[0]["subject"] == "nope"


# ---- §5 确定性（doc C §6.1：同定义＋同目标 → 同产物字节） ----


def test_determinism_same_definition(make_graph):
    """【generator｜用例｜合｜R-F11-051】同定义双请求＋跨驱动：sha256/摘要全等。"""
    graph = make_graph(dsl=_dsl_generator())
    _cmd(
        graph, "generate.request",
        {"definition": _DESIGN, "target": "execution-plan"}, ts=1.0,
    )
    _cmd(
        graph, "generate.request",
        {"definition": _DESIGN, "target": "execution-plan"}, ts=2.0,
    )
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 2, "failed": 0}
    generated = _generated(graph)
    assert len(generated) == 2
    first = generated[0]["envelope"]["payload"]
    second = generated[1]["envelope"]["payload"]
    for key in ("sha256", "hash", "source_digest", "bytes"):
        assert first[key] == second[key], key
    # 跨驱动：新图同定义同目标 → 同一 sha256（同管线确定性）
    graph2 = make_graph(dsl=_dsl_generator())
    _cmd(
        graph2, "generate.request",
        {"definition": _DESIGN, "target": "execution-plan"}, ts=9.0,
    )
    graph2.run(1)
    third = _generated(graph2)[0]["envelope"]["payload"]
    assert third["sha256"] == first["sha256"]
    assert third["source_digest"] == first["source_digest"]


# ---- §5 批次完整性 ----


def test_mixed_batch_integrity(generator_graph):
    """【generator｜用例｜合｜R-F11-051】混合批次：一成二败逐请求留痕。"""
    graph = generator_graph
    _cmd(
        graph, "generate.request",
        {"definition": _DESIGN, "target": "execution-plan"}, ts=1.0,
    )
    _cmd(graph, "generate.request", {}, ts=1.5)  # 缺定义
    _cmd(
        graph, "generate.request",
        {"definition": _DESIGN, "target": "nope"}, ts=2.0,
    )  # 未知目标
    graph.run(1)
    body = graph.body("generator")
    assert body.state == {"generated": 1, "failed": 2}
    assert len(_generated(graph)) == 1
    errors = _errors(graph)
    assert len(errors) == 2
    assert errors[0]["envelope"]["payload"]["target"] == "headless-script"
    assert errors[1]["envelope"]["payload"]["target"] == "nope"
    # 产物流仅此三事件（控制流其余 kind 不产出）
    assert len(graph.trace_events(stream="sys.artifacts")) == 3


def test_foreign_kinds_ignored(generator_graph):
    """【generator｜用例｜反｜R-F11-051】非本域 kind：零生成零失败零产出。"""
    graph = generator_graph
    from engine.envelope import new_event

    switch = new_event(
        "Evt", "ctrl.graph.switch", "engine",
        {"graph_version": "v2"}, {}, ts=1.0,
    )
    assert graph.engine.submit("ctl", switch) is True
    # 控制流上的定时注册 kind 回显：无 op 载荷（sys.timer.control 只认
    # register/update/cancel 三 op——空载荷两体均忽略，不注册真定时器）
    timer_evt = new_event(
        "Evt", "ctrl.timer.register", "sys.timer.control", {}, {}, ts=1.5,
    )
    assert graph.engine.submit("ctl", timer_evt) is True
    graph.run(2)
    body = graph.body("generator")
    assert body.state == {"generated": 0, "failed": 0}
    assert graph.trace_events(stream="sys.artifacts") == []
    # 定时控制体同样未承接（无合法 op）
    assert graph.body("sys.timer.control").state == {"applied": 0}
