# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 20/20）：tester——测试器体
（bodies/tester.py：sys.lifecycle 测试角色，run_tests 请求 → 只读跑
套件 → test.result 事件；两段式第一段零写——结果写回归 registry 第二段，
任务 10）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_tester）：sys.lifecycle 流（run.py:833-840 镜像）＋
  ctl 流＋tester 平台单例节点。走真实 compile_graph→TYPE_FACTORIES.
  _factory_tester→build_system（编译实例 store=None 结构占位）。
- DefinitionStore 真实现绑定 tmp 目录（装配侧同款后绑定）——只读跑
  套件面 run_test_suites（零写：不落 tests/、不写 testResults）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；Cmd run_tests 经真实总线批处理。

§5 自由功能（测试器机制全集）
- DSL 编译实例（store=None）：结构占位拒绝（error_kind=validation）；
- 装配实例只读跑套件：ok=True＋results 全形状（七套件 suitesRun）；
- 只读性实证：跑后 record.testResults 仍 None、状态不推进、tests/
  零落盘（两段式第一段零写）；
- 状态守卫拒绝（Draft 不可 run_tests——TransitionError→transition）；
- 未知定义拒绝（not_found）；
- 请求-结果链 meta（source/operator/request=请求 id）＋批次完整性；
- 非 run_tests 忽略；固定 ts 双驱动一致；单例负例。

§7 r_specific 覆盖（1 条全文见 task4/b12-r-digest.md L253-257）
- R-F11-047（TesterBody 规格：测试角色/sys.lifecycle 订阅产出/
  run_tests→test.result 两段式）——案例 1/2/4/5（规格接线＋占位拒绝＋
  只读跑＋写回边界）。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from config.definition_store import DefinitionStore
from config.graph import ConfigError, LIFECYCLE_KINDS, compile_graph
from config.testing import TEST_SUITES
from engine.envelope import new_event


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
    """sys.lifecycle 流：镜像 run.py:833-840 装配规格（cap 512）。"""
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


def _dsl_tester():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "tester",
                "type": "tester",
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
    """最小合法定义（graph＋targets 全字段；契约端口表非空——套件探针实证：
    contract 套件三查②要求 signature.inputs/outputs 非空端口列表）。"""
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


@pytest.fixture
def tester_graph(make_graph):
    """测试器图：编译实例（store=None 结构占位——装配前形态）。"""
    return make_graph(dsl=_dsl_tester())


@pytest.fixture
def mounted_tester_graph(make_graph, tmp_path):
    """装配测试器图：绑定真实定义库（定义已推进到 Generated）。"""
    graph = make_graph(dsl=_dsl_tester())
    store = _generated_store(tmp_path)
    graph.body("tester").store = store
    graph.store_root = str(tmp_path)
    return graph


def _cmd(graph, kind, payload, operator="alice", ts=1.0):
    """注入生命周期 Cmd（真实总线；meta.operator 全控）。"""
    event = new_event(
        "Cmd", kind, str(payload.get("id") or kind), payload,
        {"operator": operator}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _results(graph):
    return graph.trace_events(kind="test.result", stream="sys.lifecycle")


# ---- §1/§2 接线（真实装配） ----


def test_wiring_and_state_shape(tester_graph):
    """【tester｜用例｜正｜R-F11-047】测试角色接线：六计数零＋store 占位。"""
    graph = tester_graph
    body = graph.body("tester")
    assert body.label == "测试器"
    assert body.dsl_type == "tester"
    assert body.dsl_role == "测试角色"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == ["sys.lifecycle"]
    assert body.out_kinds == ["test.result"]
    assert body.state == {
        "received": 0,
        "run": 0,
        "passed": 0,
        "failed": 0,
        "rejected": 0,
    }
    # 编译实例 store=None 结构占位（装配侧行为在绑定实例）
    assert body.store is None
    assert graph.engine.subscription_table["sys.lifecycle"] == ["tester"]


def test_platform_singleton_config_negative():
    """【tester｜用例｜反｜R-F11-047】单例负例：非 tester id 编译拒绝。"""
    dsl = _dsl_tester()
    dsl["bodies"][0]["id"] = "tester2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert "设计器六体是平台单例体（任务 5）：type=tester 必须 id=tester" in str(err.value)


# ---- §5 结构占位拒绝（编译实例） ----


def test_dsl_placeholder_rejects_run_tests(tester_graph):
    """【tester｜用例｜反｜R-F11-047】编译实例占位拒绝：validation 留痕不抛。"""
    graph = tester_graph
    _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    body = graph.body("tester")
    assert body.state["received"] == 1
    assert body.state["rejected"] == 1
    assert body.state["run"] == 0
    results = _results(graph)
    assert len(results) == 1
    env = results[0]["envelope"]
    assert env["payload"]["ok"] is False
    assert env["payload"]["id"] == "demo.alpha"
    assert env["payload"]["error"] == (
        "测试器未装配定义库（DSL 编译实例为结构占位；"
        "run_tests 请求由装配侧测试器承接）"
    )
    assert env["payload"]["error_kind"] == "validation"
    assert results[0]["subject"] == "demo.alpha"


def test_foreign_kinds_ignored(tester_graph):
    """【tester｜用例｜反｜R-F11-047】非 run_tests 忽略：received 只计本域 Cmd。"""
    graph = tester_graph
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)   # 发布归 gate
    _cmd(graph, "create_definition", {"definition": {}}, ts=1.5)  # 创建归 registry
    echo = new_event("Evt", "test.result", "demo.alpha", {"ok": True}, {}, ts=2.0)
    assert graph.engine.submit("sys.lifecycle", echo) is True
    graph.run(1)
    body = graph.body("tester")
    assert body.state == {
        "received": 0,
        "run": 0,
        "passed": 0,
        "failed": 0,
        "rejected": 0,
    }
    # trace 只含自注入回显（无测试器产出的 test.result）
    results = _results(graph)
    assert len(results) == 1
    assert results[0]["id"] == echo.id
    assert results[0]["envelope"]["meta"] == {}


# ---- §5 装配实例只读跑套件（两段式第一段） ----


def test_store_bound_run_reads_suites(mounted_tester_graph):
    """【tester｜用例｜正｜R-F11-047】装配实例只读跑套件：ok=True＋results 全形状。"""
    graph = mounted_tester_graph
    _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    body = graph.body("tester")
    assert body.state["received"] == 1
    assert body.state["run"] == 1
    assert body.state["rejected"] == 0
    # 七套件全跑（TEST_SUITES 真实默认）
    results = _results(graph)
    assert len(results) == 1
    payload = results[0]["envelope"]["payload"]
    assert payload["ok"] is True
    assert payload["id"] == "demo.alpha"
    suite_results = payload["results"]
    assert sorted(suite_results.keys()) == sorted(
        ["suites", "passed", "counts", "suitesRun", "ranAt"]
    )
    assert list(suite_results["suitesRun"]) == list(TEST_SUITES)
    assert suite_results["passed"] is True
    assert suite_results["counts"] == {"passed": len(TEST_SUITES), "failed": 0}
    assert sorted(suite_results["suites"].keys()) == sorted(TEST_SUITES)
    # 逐套件零失败（七层全绿——契约三查含非空端口表）
    assert all(
        suite["passed"] and not suite["failures"]
        for suite in suite_results["suites"].values()
    )
    # 状态分档：全过轮
    assert body.state["passed"] == 1
    assert body.state["failed"] == 0


def test_readonly_stage_writes_nothing(mounted_tester_graph):
    """【tester｜用例｜反｜R-F11-047】两段式第一段零写：testResults 不落 record。"""
    graph = mounted_tester_graph
    store = graph.body("tester").store
    before = store.get("demo.alpha")
    _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    # 事件侧 ok=True（套件真跑）
    assert _results(graph)[0]["envelope"]["payload"]["ok"] is True
    # 定义库侧零写：状态仍 Generated、testResults 仍 None、rev 不动
    record = store.get("demo.alpha")
    assert record["status"] == "Generated"
    assert record["testResults"] is None
    assert record["rev"] == before["rev"]
    # tests/ 结果零落盘（create 建目录脚手架，但结果双写归第二段
    # apply_test_results——tests/results*.json 不存在）
    assert list(Path(store.root).rglob("results*.json")) == []


def test_status_guard_rejects_draft(make_graph, tmp_path):
    """【tester｜用例｜反｜R-F11-047】状态守卫：Draft 不可 run_tests→transition 拒绝。"""
    graph = make_graph(dsl=_dsl_tester())
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    store.create_definition(_definition())  # 仅创建：Draft
    graph.body("tester").store = store
    _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=1.0)
    graph.run(1)
    body = graph.body("tester")
    assert body.state["rejected"] == 1
    assert body.state["run"] == 0
    payload = _results(graph)[0]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "transition"
    assert "run_tests 仅允许 Generated/Tested（当前 Draft；须先 generate，任务 4.3）" in payload["error"]
    assert payload["error"].startswith("TransitionError: ")
    # 拒绝零触碰：record 仍 Draft/rev 1
    record = store.get("demo.alpha")
    assert record["status"] == "Draft"
    assert record["rev"] == 1


def test_unknown_definition_not_found(mounted_tester_graph):
    """【tester｜用例｜反｜R-F11-047】未知定义：not_found 映射留痕。"""
    graph = mounted_tester_graph
    _cmd(graph, "run_tests", {"id": "nope.missing"}, ts=1.0)
    graph.run(1)
    body = graph.body("tester")
    assert body.state["rejected"] == 1
    payload = _results(graph)[0]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["id"] == "nope.missing"
    assert payload["error_kind"] == "not_found"
    assert payload["error"].startswith("DefinitionNotFound: ")


# ---- §5 批次完整性＋请求-结果链 ----


def test_batch_two_requests_and_meta_chain(mounted_tester_graph):
    """【tester｜用例｜合｜R-F11-047】批次双请求：两结果事件＋meta 请求-结果链。"""
    graph = mounted_tester_graph
    first = _cmd(graph, "run_tests", {"id": "demo.alpha"}, operator="bob", ts=5.0)
    second = _cmd(graph, "run_tests", {"id": "demo.alpha"}, operator="carol", ts=6.0)
    graph.run(1)
    body = graph.body("tester")
    assert body.state["received"] == 2
    assert body.state["run"] == 2
    assert body.state["passed"] == 2
    results = _results(graph)
    assert len(results) == 2
    # meta 请求-结果链：source/operator/request=请求事件 id，ts 逐请求镜像
    first_env = results[0]["envelope"]
    second_env = results[1]["envelope"]
    assert first_env["meta"] == {"source": "tester", "operator": "bob", "request": first.id}
    assert second_env["meta"] == {"source": "tester", "operator": "carol", "request": second.id}
    assert first_env["ts"] == 5.0
    assert second_env["ts"] == 6.0
    assert results[0]["subject"] == "demo.alpha"
    assert results[1]["subject"] == "demo.alpha"


# ---- §5 复跑等价 ----


def _stable_results(results):
    """确定性比对面：剥 ranAt（墙钟）与逐套件 ms（耗时）——探针实证此二面
    为跨跑差异项，其余逐字节一致。"""
    cleaned = {k: v for k, v in results.items() if k != "ranAt"}
    cleaned["suites"] = {
        name: {k: v for k, v in suite.items() if k != "ms"}
        for name, suite in results["suites"].items()
    }
    return cleaned


def test_double_drive_determinism(make_graph, tmp_path):
    """【tester｜用例｜合｜R-F11-047】固定 ts 双驱动：计数与结果（剥耗时面）一致。"""
    states = []
    payloads = []
    for drive in range(2):
        graph = make_graph(dsl=_dsl_tester())
        store = _generated_store(tmp_path / ("drive%d" % drive))
        graph.body("tester").store = store
        _cmd(graph, "run_tests", {"id": "demo.alpha"}, ts=2.0)
        graph.run(1)
        body = graph.body("tester")
        states.append(dict(body.state))
        payload = dict(_results(graph)[0]["envelope"]["payload"])
        payload["results"] = _stable_results(payload["results"])
        payloads.append(payload)
    assert states[0] == states[1]
    assert payloads[0] == payloads[1]
