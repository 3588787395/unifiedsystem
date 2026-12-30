# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 17/20）：gate——发布门禁体
（bodies/gate.py：sys.lifecycle 控制角色，Cmd publish → 四门禁裁定 →
通过落发布 releases/<version>.json / 阻断 gate.result decision=block
留痕，任务 4.2）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_gate）：sys.lifecycle 流（run.py 装配规格镜像）＋
  ctl 流＋gate 平台单例节点。走真实 compile_graph→TYPE_FACTORIES.
  _factory_gate→build_system（编译实例 store=None 结构占位）。
- DefinitionStore 真实现绑定 tmp 目录（装配侧同款后绑定）：create→
  validate→generate→run_test_suites→apply_test_results 推进到 Tested，
  再经真实总线 Cmd publish 过四门禁。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；publish 请求经真实总线批处理。

§5 自由功能（门禁机制全集）
- DSL 编译实例（store=None）：占位阻断（error_kind=error，上下文异常
  不吞——门禁上下文异常记为阻断审计留痕）；
- 未知定义（not_found）／Draft 非法跳转（transition 伪查＋四门禁
  全景 reasons 汇总）；
- 全生命周期放行：Tested→四门禁全过→publish_definition 落
  releases/1.0.0.json＋状态 Published（门禁①②③④正查）；
- 测试门禁失败留 Generated（回写 passed=False 阻断发布）；
- 已发布重发阻断（Published 非法跳转）；
- 非 publish 忽略；批次双请求 meta 请求-结果链；固定 ts 双驱动一致；
  平台单例负例。

§7 r_specific 覆盖（2 条全文见 task4/b12-r-digest.md）
- R-F10-029（GateBody 规格：控制角色/sys.lifecycle 订阅产出/publish→
  gate.result）——案例 1/2/3/4/9/10/11。
- R-F11-045（发布四门禁：semver/破坏性变更/生成一致性/测试门禁，
  全过→publish、任一阻断→block）——案例 5/6/7/8。
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from config.definition_store import DefinitionStore
from config.graph import ConfigError, LIFECYCLE_KINDS, compile_graph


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


def _lifecycle_stream():
    """sys.lifecycle 流：镜像 run.py 装配规格（cap 512）。"""
    return _stream(
        "sys.lifecycle",
        sorted(LIFECYCLE_KINDS),
        key="id",
        semantics="Snapshot",
        capacity=512,
    )


def _ctl_stream():
    """定时控制流：装配加入的 sys.timer.control 订阅 ctl，故自建 DSL 必须声明。"""
    return _stream(
        "ctl",
        ["ctrl.timer.register", "ctrl.graph.switch"],
        semantics="Command",
        capacity=32,
    )


def _dsl_gate():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "gate",
                "type": "gate",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            }
        ],
    }


_MINI_GRAPH = {
    "version": "v1",
    "streams": [
        _ctl_stream(),
        _stream("a.in", ["tick"]),
        _stream("a.out", ["tick"]),
    ],
    "bodies": [
        {"id": "f1", "type": "forwarder", "subscribe": ["a.in"], "produce": ["a.out"]},
        {"id": "sink", "type": "demo_sink", "subscribe": ["a.out"], "produce": []},
    ],
}


def _definition(def_id="demo.alpha"):
    """最小合法定义（graph＋targets 全字段；契约端口表非空——contract
    套件三查②要求，tester 批探针实证）。"""
    return {
        "id": def_id,
        "role": "演示角色",
        "version": "1.0.0",
        "schemaVersion": "3.0.0",
        "contract": {
            "signature": {
                "inputs": [{"stream": "a.in", "kind": "tick"}],
                "outputs": [{"stream": "a.out", "kind": "tick"}],
            }
        },
        "modules": {key: "on" for key in (
            "subscribe", "produce", "timers", "children", "snapshot", "migration",
            "observe", "view", "ui", "persist", "control",
        )},
        "graph": _MINI_GRAPH,
        "targets": ["execution-plan"],
    }


def _generated_store(tmp_path):
    """真实 DefinitionStore：定义推进到 Generated（create→validate→generate）。"""
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    store.create_definition(_definition())
    store.validate_definition("demo.alpha")
    store.generate_artifacts("demo.alpha")
    return store


def _tested_store(tmp_path):
    """真实 DefinitionStore：定义推进到 Tested（两段式测试真实回写全过）。"""
    store = _generated_store(tmp_path)
    results = store.run_test_suites("demo.alpha")
    assert results["passed"] is True  # 七套件真跑全绿（契约三查含非空端口表）
    store.apply_test_results("demo.alpha", results)
    return store


@pytest.fixture
def gate_graph(make_graph):
    """门禁图：编译实例（store=None 结构占位——装配前形态）。"""
    return make_graph(dsl=_dsl_gate())


@pytest.fixture
def mounted_gate_graph(make_graph, tmp_path):
    """装配门禁图：绑定真实定义库（定义已推进到 Tested）。"""
    graph = make_graph(dsl=_dsl_gate())
    store = _tested_store(tmp_path)
    graph.body("gate").store = store
    return graph


def _cmd(graph, kind, payload, operator="alice", ts=1.0):
    """注入生命周期 Cmd（真实总线；meta.operator 全控）。"""
    from engine.envelope import new_event

    event = new_event(
        "Cmd", kind, str(payload.get("id") or kind), payload,
        {"operator": operator}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _gate_results(graph):
    return graph.trace_events(kind="gate.result", stream="sys.lifecycle")


# ---- §1/§2 接线（真实装配） ----


def test_wiring_and_state_shape(gate_graph):
    """【gate｜用例｜正｜R-F10-029】控制角色接线：五计数零＋store 占位。"""
    graph = gate_graph
    body = graph.body("gate")
    assert body.label == "发布门禁体"
    assert body.dsl_type == "gate"
    assert body.dsl_role == "控制角色"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == ["sys.lifecycle"]
    assert body.out_kinds == ["gate.result"]
    assert body.state == {
        "received": 0,
        "decisions": 0,
        "passed": 0,
        "blocked": 0,
        "last": None,
    }
    # 编译实例 store=None 结构占位（装配侧行为在绑定实例）
    assert body.store is None
    assert graph.engine.subscription_table["sys.lifecycle"] == ["gate"]


def test_platform_singleton_config_negative():
    """【gate｜用例｜反｜R-F10-029】单例负例：非 gate id 编译拒绝。"""
    dsl = _dsl_gate()
    dsl["bodies"][0]["id"] = "gate2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert "设计器六体是平台单例体（任务 5）：type=gate 必须 id=gate" in str(err.value)


# ---- §5 占位与拒绝（编译实例/未装配面） ----


def test_dsl_placeholder_store_none_blocks(gate_graph):
    """【gate｜用例｜反｜R-F10-029】编译实例占位：上下文异常不吞记为阻断。"""
    graph = gate_graph
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["received"] == 1
    assert body.state["decisions"] == 1
    assert body.state["blocked"] == 1
    assert body.state["passed"] == 0
    results = _gate_results(graph)
    assert len(results) == 1
    payload = results[0]["envelope"]["payload"]
    # store=None → gate_context 属性错误：门禁上下文异常记为阻断（审计留痕）
    assert payload["decision"] == "block"
    assert payload["ok"] is False
    assert payload["id"] == "demo.alpha"
    assert payload["checks"] == [{
        "name": "context",
        "passed": False,
        "detail": "AttributeError: 'NoneType' object has no attribute 'gate_context'",
    }]
    assert payload["reasons"] == [
        "AttributeError: 'NoneType' object has no attribute 'gate_context'"
    ]
    assert payload["error_kind"] == "error"
    assert body.state["last"]["decision"] == "block"


def test_unknown_definition_not_found(mounted_gate_graph):
    """【gate｜用例｜反｜R-F10-029】未知定义：not_found 映射留痕不落盘。"""
    graph = mounted_gate_graph
    _cmd(graph, "publish", {"id": "nope.missing"}, ts=1.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["blocked"] == 1
    assert body.state["passed"] == 0
    payload = _gate_results(graph)[0]["envelope"]["payload"]
    assert payload["decision"] == "block"
    assert payload["ok"] is False
    assert payload["id"] == "nope.missing"
    assert payload["error_kind"] == "not_found"
    assert payload["reasons"][0].startswith("DefinitionNotFound: ")
    # 发布库不落盘：无发布清单（阻断不产生 releases/）
    store = graph.body("gate").store
    assert list(Path(store.root).rglob("1.0.0.json")) == []


def test_draft_blocks_with_full_check_panel(make_graph, tmp_path):
    """【gate｜用例｜反｜R-F11-045】Draft 非法跳转：四门禁全景 reasons 汇总。"""
    graph = make_graph(dsl=_dsl_gate())
    store = DefinitionStore(
        root=str(tmp_path / "draft" / "definitions"),
        artifacts_dir=str(tmp_path / "draft" / "artifacts"),
    )
    store.create_definition(_definition())  # 仅创建：Draft
    graph.body("gate").store = store
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    payload = _gate_results(graph)[0]["envelope"]["payload"]
    assert payload["decision"] == "block"
    assert payload["ok"] is False
    assert payload["error_kind"] == "gate"
    assert payload["version"] == "1.0.0"
    # 四门禁全景（含 transition 前置伪查）：仅 semver/breaking 过
    checks = {check["name"]: check for check in payload["checks"]}
    assert sorted(checks) == ["artifacts", "breaking", "semver", "tests", "transition"]
    assert checks["transition"]["passed"] is False
    assert checks["transition"]["detail"] == (
        "publish 仅允许 Tested（当前 Draft，非法跳转拒绝，任务 4.3）"
    )
    assert checks["semver"]["passed"] is True
    assert checks["breaking"]["passed"] is True
    assert checks["artifacts"]["passed"] is False
    assert checks["artifacts"]["detail"] == (
        "产物未锁定（须先 generate 锁定 sha256，任务 4.2 门禁③）"
    )
    assert checks["tests"]["passed"] is False
    assert checks["tests"]["detail"] == (
        "测试门禁未过：testResults 未回写或未全通过（doc C §5.2:206 回写要求）"
    )
    # reasons＝未过门禁 detail 汇总（3 条：transition/artifacts/tests）
    assert payload["reasons"] == [
        checks["transition"]["detail"],
        checks["artifacts"]["detail"],
        checks["tests"]["detail"],
    ]
    # 拒绝零触碰：record 仍 Draft/rev 1
    record = store.get("demo.alpha")
    assert record["status"] == "Draft"
    assert record["rev"] == 1


# ---- §5 全生命周期放行（四门禁正查） ----


def test_full_lifecycle_publish_pass(mounted_gate_graph):
    """【gate｜用例｜正｜R-F11-045】Tested 四门禁全过：落发布＋状态 Published。"""
    graph = mounted_gate_graph
    store = graph.body("gate").store
    before = store.get("demo.alpha")
    assert before["status"] == "Tested"
    request = _cmd(graph, "publish", {"id": "demo.alpha"}, operator="alice", ts=1.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["received"] == 1
    assert body.state["decisions"] == 1
    assert body.state["passed"] == 1
    assert body.state["blocked"] == 0
    results = _gate_results(graph)
    assert len(results) == 1
    env = results[0]["envelope"]
    payload = env["payload"]
    assert payload["decision"] == "pass"
    assert payload["ok"] is True
    assert payload["id"] == "demo.alpha"
    assert payload["version"] == "1.0.0"
    # 四门禁全过（transition 前置伪查＋①②③④）
    names = [check["name"] for check in payload["checks"]]
    assert names == ["transition", "semver", "breaking", "artifacts", "tests"]
    assert all(check["passed"] is True for check in payload["checks"])
    checks = {check["name"]: check for check in payload["checks"]}
    assert checks["semver"]["detail"] == "版本语义化：1.0.0"
    assert checks["breaking"]["detail"] == (
        "无破坏性变更标记（流契约/state schema/定时均未变）"
    )
    assert "锁定产物 1 目标重生成摘要一致" in checks["artifacts"]["detail"]
    assert "测试结果已回写且全通过" in checks["tests"]["detail"]
    # 放行落发布：record Published＋releases/1.0.0.json 真实存在
    published = payload["record"]
    assert published["status"] == "Published"
    assert published["version"] == "1.0.0"
    assert published["rev"] == before["rev"] + 1
    record = store.get("demo.alpha")
    assert record["status"] == "Published"
    assert record["publish"]["version"] == "1.0.0"
    release_path = next(Path(store.root).rglob("1.0.0.json"))
    release = json.loads(release_path.read_text(encoding="utf-8"))
    assert release["version"] == "1.0.0"
    assert release["record"]["status"] == "Published"
    assert release["definition"]["id"] == "demo.alpha"
    assert store.last_release("demo.alpha")["version"] == "1.0.0"
    # meta 请求-结果链＋ts 镜像＋last 摘要
    assert env["meta"] == {"source": "gate", "operator": "alice", "request": request.id}
    assert env["ts"] == 1.0
    assert results[0]["subject"] == "demo.alpha"
    assert body.state["last"] == {
        "id": "demo.alpha",
        "decision": "pass",
        "version": "1.0.0",
        "ts": 1.0,
    }


def test_failed_tests_stay_generated_and_block(make_graph, tmp_path):
    """【gate｜用例｜反｜R-F11-045】测试门禁：回写未全过留 Generated 阻断。"""
    graph = make_graph(dsl=_dsl_gate())
    store = _generated_store(tmp_path)
    store.apply_test_results("demo.alpha", {"passed": False, "suitesRun": ["contract"]})
    assert store.get("demo.alpha")["status"] == "Generated"  # 失败阻断推进
    graph.body("gate").store = store
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["blocked"] == 1
    assert body.state["passed"] == 0
    payload = _gate_results(graph)[0]["envelope"]["payload"]
    assert payload["decision"] == "block"
    assert payload["error_kind"] == "gate"
    checks = {check["name"]: check for check in payload["checks"]}
    # Generated 非法跳转＋测试门禁未过（semver/breaking/artifacts 均过）
    assert checks["transition"]["passed"] is False
    assert "publish 仅允许 Tested（当前 Generated" in checks["transition"]["detail"]
    assert checks["semver"]["passed"] is True
    assert checks["breaking"]["passed"] is True
    assert checks["artifacts"]["passed"] is True
    assert checks["tests"]["passed"] is False
    assert checks["tests"]["detail"] == (
        "测试门禁未过：testResults 未回写或未全通过（doc C §5.2:206 回写要求）"
    )
    assert payload["reasons"] == [
        checks["transition"]["detail"], checks["tests"]["detail"]
    ]
    # 阻断零发布：无 release 文件、record 仍 Generated
    assert list(Path(store.root).rglob("1.0.0.json")) == []
    assert store.get("demo.alpha")["status"] == "Generated"


def test_republish_after_published_blocks(mounted_gate_graph):
    """【gate｜用例｜反｜R-F11-045】已发布重发：Published 非法跳转阻断。"""
    graph = mounted_gate_graph
    store = graph.body("gate").store
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    assert store.get("demo.alpha")["status"] == "Published"
    published_rev = store.get("demo.alpha")["rev"]
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=2.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["received"] == 2
    assert body.state["passed"] == 1
    assert body.state["blocked"] == 1
    payload = _gate_results(graph)[1]["envelope"]["payload"]
    assert payload["decision"] == "block"
    assert payload["error_kind"] == "gate"
    checks = {check["name"]: check for check in payload["checks"]}
    assert checks["transition"]["passed"] is False
    assert checks["transition"]["detail"] == (
        "publish 仅允许 Tested（当前 Published，非法跳转拒绝，任务 4.3）"
    )
    # 阻断零触碰：rev 不动、发布清单仍一份
    assert store.get("demo.alpha")["rev"] == published_rev
    assert len(list(Path(store.root).rglob("1.0.0.json"))) == 1
    assert body.state["last"]["decision"] == "block"
    assert body.state["last"]["ts"] == 2.0


# ---- §5 批次完整性＋复跑等价 ----


def test_foreign_kinds_ignored(gate_graph):
    """【gate｜用例｜反｜R-F10-029】非 publish 忽略：五计数零触碰。"""
    graph = gate_graph
    from engine.envelope import new_event

    _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=1.0)      # 测试归 tester
    _cmd(graph, "create_definition", {"definition": {}}, ts=1.5)  # 创建归 registry
    echo = new_event("Evt", "gate.result", "demo.alpha", {"decision": "pass"}, {}, ts=2.0)
    assert graph.engine.submit("sys.lifecycle", echo) is True
    graph.run(1)
    body = graph.body("gate")
    assert body.state == {
        "received": 0,
        "decisions": 0,
        "passed": 0,
        "blocked": 0,
        "last": None,
    }
    # trace 只含自注入回显（无门禁产出的 gate.result）
    results = _gate_results(graph)
    assert len(results) == 1
    assert results[0]["id"] == echo.id
    assert results[0]["envelope"]["meta"] == {}


def test_batch_two_publishes_meta_chain(make_graph, tmp_path):
    """【gate｜用例｜合｜R-F10-029】批次双请求：两裁定事件＋meta 请求-结果链。"""
    graph = make_graph(dsl=_dsl_gate())
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    store.create_definition(_definition())  # Draft：走阻断路径（确定性面）
    graph.body("gate").store = store
    first = _cmd(graph, "publish", {"id": "demo.alpha"}, operator="bob", ts=5.0)
    second = _cmd(graph, "publish", {"id": "nope.missing"}, operator="carol", ts=6.0)
    graph.run(1)
    body = graph.body("gate")
    assert body.state["received"] == 2
    assert body.state["decisions"] == 2
    assert body.state["blocked"] == 2
    assert body.state["passed"] == 0
    results = _gate_results(graph)
    assert len(results) == 2
    # meta 请求-结果链：source/operator/request=请求事件 id，ts 逐请求镜像
    first_env = results[0]["envelope"]
    second_env = results[1]["envelope"]
    assert first_env["meta"] == {"source": "gate", "operator": "bob", "request": first.id}
    assert second_env["meta"] == {"source": "gate", "operator": "carol", "request": second.id}
    assert first_env["ts"] == 5.0
    assert second_env["ts"] == 6.0
    assert first_env["payload"]["id"] == "demo.alpha"
    assert second_env["payload"]["id"] == "nope.missing"
    # last＝最近一次裁定摘要（第二条）
    assert body.state["last"] == {
        "id": "nope.missing",
        "decision": "block",
        "version": "",
        "ts": 6.0,
    }


def test_double_drive_determinism(make_graph, tmp_path):
    """【gate｜用例｜合｜R-F10-029】固定 ts 双驱动：计数/last/阻断载荷一致。"""
    states = []
    payloads = []
    for drive in range(2):
        graph = make_graph(dsl=_dsl_gate())
        store = DefinitionStore(
            root=str(tmp_path / ("drive%d" % drive) / "definitions"),
            artifacts_dir=str(tmp_path / ("drive%d" % drive) / "artifacts"),
        )
        store.create_definition(_definition())  # Draft 阻断路径（零墙钟面）
        graph.body("gate").store = store
        _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.5)
        graph.run(1)
        states.append(dict(graph.body("gate").state))
        payloads.append(dict(_gate_results(graph)[0]["envelope"]["payload"]))
    assert states[0] == states[1]
    assert payloads[0] == payloads[1]
