# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 19/20）：definition_browser——定义
浏览器体（bodies/definition_browser.py：sys.lifecycle 视图角色，
definition.changed → 索引镜像＋index.updated；ok=False 跳过；其余
kind 忽略；零写零 I/O——镜像只来自事件流）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_browser）：sys.lifecycle 流（run.py:833-840 镜像）＋
  ctl 流＋definition_browser 平台单例节点。走真实 compile_graph→
  TYPE_FACTORIES._factory_definition_browser→build_system。
- 纯事件镜像无 store 注入面：DSL 工厂实例与装配实例行为一致
  （graph.py:2871 口径）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；镜像事件经真实总线批处理投递。

§5 自由功能（浏览器机制全集）
- definition.changed ok=True → 镜像条目＋index.updated（请求-结果链
  meta.request；任务 12.7 ⑤ 端到端链终点）；
- ok=False → 跳过留痕（skipped；拒绝不改镜像）；
- 同定义更新在位（单键替换、计数递增）；
- 多定义计数＋index_view def_id 升序视图；
- registry→browser 真实链（创建→变更→镜像）＋拒绝不索引；
- 非 definition.changed 忽略；固定 ts 双驱动一致；单例负例。

§7 r_specific 覆盖：0 条——GR 通用池承接（批次计划 B12 GR 追溯行）。
本文件以真实配置＋全系统上下文＋正反合三性覆盖 GR 池要求
（镜像语义、请求链、跳过、排序视图、复跑等价）。
"""

from __future__ import annotations

import pytest

from config.definition_store import DefinitionStore
from config.graph import (
    ConfigError,
    LIFECYCLE_KINDS,
    compile_graph,
)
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


def _dsl_browser(with_registry=False):
    bodies = [
        {
            "id": "definition_browser",
            "type": "definition_browser",
            "subscribe": ["sys.lifecycle"],
            "produce": ["sys.lifecycle"],
        }
    ]
    if with_registry:
        bodies.insert(
            0,
            {
                "id": "registry",
                "type": "registry",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            },
        )
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": bodies,
    }


def _definition(def_id="demo.alpha", graph=None):
    """最小合法定义（registry 探针实证模板；contract/modules 全字段）。"""
    payload = {
        "id": def_id,
        "role": "演示角色",
        "version": "1.0.0",
        "schemaVersion": "3.0.0",
        "contract": {"signature": {"inputs": [], "outputs": []}},
        "modules": {key: "on" for key in (
            "subscribe", "produce", "timers", "children", "snapshot", "migration",
            "observe", "view", "ui", "persist", "control",
        )},
    }
    if graph is not None:
        payload["graph"] = graph
        payload["targets"] = ["execution-plan"]
    return payload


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


@pytest.fixture
def browser_graph(make_graph):
    """浏览器图（纯事件镜像，无 store 注入面）。"""
    return make_graph(dsl=_dsl_browser())


@pytest.fixture
def chain_graph(make_graph, tmp_path):
    """registry＋browser 链图：注册体绑定真实 DefinitionStore（装配侧同款）。"""
    graph = make_graph(dsl=_dsl_browser(with_registry=True))
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    graph.body("registry").store = store
    return graph


def _evt(graph, kind, payload, operator="alice", ts=1.0):
    """注入生命周期 Evt（真实总线；meta.operator/request 全控）。"""
    event = new_event(
        "Evt", kind, str(payload.get("id") or kind), payload,
        {"operator": operator, "request": "req-%s" % kind}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _cmd(graph, kind, payload, operator="alice", ts=1.0):
    """注入生命周期 Cmd（registry 链用；真实总线）。"""
    event = new_event(
        "Cmd", kind, str(payload.get("id") or kind), payload,
        {"operator": operator}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _change(def_id, change="create_definition", status="Draft",
            version="1.0.0", rev=1, ok=True):
    return {
        "ok": ok,
        "id": def_id,
        "change": change,
        "status": status,
        "version": version,
        "rev": rev,
    }


# ---- §1/§2 接线（真实装配） ----


def test_wiring_and_initial_view(browser_graph):
    """【definition_browser｜用例｜正｜GR】视图角色接线：六计数零＋空索引视图。"""
    graph = browser_graph
    body = graph.body("definition_browser")
    assert body.label == "定义浏览器"
    assert body.dsl_type == "definition_browser"
    assert body.dsl_role == "视图角色"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == ["sys.lifecycle"]
    assert body.out_kinds == ["index.updated"]
    assert body.state == {
        "received": 0,
        "indexed": 0,
        "skipped": 0,
        "index": {},
        "last": None,
    }
    # 只读视图出口：空镜像
    assert body.index_view() == {"count": 0, "records": []}
    # 接线：浏览器独占 sys.lifecycle 订阅
    assert graph.engine.subscription_table["sys.lifecycle"] == ["definition_browser"]


def test_platform_singleton_config_negative():
    """【definition_browser｜用例｜反｜GR】单例负例：非 definition_browser id 编译拒绝。"""
    dsl = _dsl_browser()
    dsl["bodies"][0]["id"] = "definition_browser2"
    with pytest.raises(ConfigError) as err:
        compile_graph(dsl)
    assert (
        "设计器六体是平台单例体（任务 5）：type=definition_browser 必须 id=definition_browser"
        in str(err.value)
    )


# ---- §5 镜像机制 ----


def test_ok_change_mirrors_and_emits(browser_graph):
    """【definition_browser｜用例｜正｜GR】ok=True：镜像条目＋index.updated 请求链。"""
    graph = browser_graph
    _evt(graph, "definition.changed", _change("demo.alpha"), ts=5.0)
    graph.run(1)
    body = graph.body("definition_browser")
    assert body.state["received"] == 1
    assert body.state["indexed"] == 1
    assert body.state["skipped"] == 0
    entry = {
        "id": "demo.alpha",
        "change": "create_definition",
        "status": "Draft",
        "version": "1.0.0",
        "rev": 1,
        "ts": 5.0,
    }
    assert body.state["index"] == {"demo.alpha": entry}
    assert body.state["last"] == entry
    # index.updated 事件：载荷六键＋meta 请求-结果链（source/operator/request）
    updated = graph.trace_events(kind="index.updated", stream="sys.lifecycle")
    assert len(updated) == 1
    env = updated[0]["envelope"]
    assert env["payload"] == {
        "id": "demo.alpha",
        "change": "create_definition",
        "status": "Draft",
        "version": "1.0.0",
        "rev": 1,
        "count": 1,
    }
    assert updated[0]["subject"] == "demo.alpha"
    assert env["meta"] == {
        "source": "definition_browser",
        "operator": "alice",
        "request": "req-definition.changed",
    }
    assert env["ts"] == 5.0
    assert body.index_view() == {"count": 1, "records": [entry]}


def test_not_ok_change_skipped(browser_graph):
    """【definition_browser｜用例｜反｜GR】ok=False：跳过留痕，镜像零触碰。"""
    graph = browser_graph
    _evt(graph, "definition.changed", _change("demo.alpha", ok=False), ts=1.0)
    graph.run(1)
    body = graph.body("definition_browser")
    assert body.state["received"] == 1
    assert body.state["skipped"] == 1
    assert body.state["indexed"] == 0
    assert body.state["index"] == {}
    assert body.state["last"] is None
    # 拒绝不产生索引变更（无 index.updated）
    assert graph.trace_events(kind="index.updated", stream="sys.lifecycle") == []


def test_foreign_kinds_ignored(browser_graph):
    """【definition_browser｜用例｜反｜GR】非 definition.changed 忽略：计数零。"""
    graph = browser_graph
    _evt(graph, "test.result", {"ok": True, "id": "demo.alpha"}, ts=1.0)
    _evt(graph, "audit.record", {"action": "create_definition"}, ts=1.5)
    _evt(graph, "gate.result", {"decision": "pass", "id": "demo.alpha"}, ts=2.0)
    graph.run(1)
    body = graph.body("definition_browser")
    assert body.state == {
        "received": 0,
        "indexed": 0,
        "skipped": 0,
        "index": {},
        "last": None,
    }


def test_same_definition_updates_in_place(browser_graph):
    """【definition_browser｜用例｜合｜GR】同定义更新在位：单键替换、indexed 递增。"""
    graph = browser_graph
    _evt(graph, "definition.changed", _change("demo.alpha", rev=1, status="Draft"), ts=1.0)
    _evt(
        graph, "definition.changed",
        _change("demo.alpha", change="validate_definition", rev=2, status="Validated"),
        ts=2.0,
    )
    graph.run(1)
    body = graph.body("definition_browser")
    assert body.state["received"] == 2
    assert body.state["indexed"] == 2
    assert body.state["skipped"] == 0
    # 在位替换：索引单键，最新 rev/状态
    assert list(body.state["index"].keys()) == ["demo.alpha"]
    assert body.state["last"]["rev"] == 2
    assert body.state["last"]["status"] == "Validated"
    assert body.state["last"]["change"] == "validate_definition"
    # 两次 index.updated（count 均为镜像尺寸 1）
    updated = graph.trace_events(kind="index.updated", stream="sys.lifecycle")
    assert [u["envelope"]["payload"]["count"] for u in updated] == [1, 1]
    assert [u["envelope"]["payload"]["rev"] for u in updated] == [1, 2]


def test_multi_definition_sorted_view(browser_graph):
    """【definition_browser｜用例｜合｜GR】多定义计数递增＋index_view def_id 升序。"""
    graph = browser_graph
    _evt(graph, "definition.changed", _change("demo.beta"), ts=1.0)
    _evt(graph, "definition.changed", _change("demo.alpha"), ts=2.0)
    graph.run(1)
    body = graph.body("definition_browser")
    assert body.state["indexed"] == 2
    # index.updated 计数递增：beta=1、alpha=2
    updated = graph.trace_events(kind="index.updated", stream="sys.lifecycle")
    assert [u["envelope"]["payload"]["count"] for u in updated] == [1, 2]
    # 视图出口：def_id 升序（beta 先到，视图仍按 alpha→beta 排）
    view = body.index_view()
    assert view["count"] == 2
    assert [r["id"] for r in view["records"]] == ["demo.alpha", "demo.beta"]


# ---- §5 registry→browser 真实链（任务 12.7 ⑤ 端到端链） ----


def test_registry_chain_mirrors_creation(chain_graph):
    """【definition_browser｜用例｜合｜GR】注册链：创建定义→变更→镜像实时更新。"""
    graph = chain_graph
    _cmd(
        graph, "create_definition",
        {"definition": _definition("demo.alpha", graph=_MINI_GRAPH)},
    )
    graph.run(2)  # 帧 1：registry 出变更；帧 2：浏览器承接镜像
    body = graph.body("definition_browser")
    assert body.state["received"] == 1
    assert body.state["indexed"] == 1
    assert body.state["skipped"] == 0
    entry = body.state["index"]["demo.alpha"]
    assert entry["id"] == "demo.alpha"
    assert entry["change"] == "create_definition"
    assert entry["status"] == "Draft"
    assert entry["version"] == "1.0.0"
    assert entry["rev"] == 1
    assert body.index_view()["count"] == 1


def test_registry_chain_rejection_not_indexed(chain_graph):
    """【definition_browser｜用例｜反｜GR】注册链拒绝：重复创建 ok=False 不入索引。"""
    graph = chain_graph
    definition = {"definition": _definition("demo.alpha", graph=_MINI_GRAPH)}
    _cmd(graph, "create_definition", definition)
    graph.run(2)
    _cmd(graph, "create_definition", definition)  # 重复 id：409 冲突
    graph.run(2)
    body = graph.body("definition_browser")
    assert body.state["received"] == 2
    assert body.state["indexed"] == 1
    assert body.state["skipped"] == 1  # 拒绝同样承接留痕，但不改镜像
    assert body.index_view()["count"] == 1
    assert body.state["last"]["id"] == "demo.alpha"


# ---- §5 复跑等价 ----


def test_double_drive_determinism(make_graph):
    """【definition_browser｜用例｜合｜GR】固定 ts 双驱动：镜像状态与视图一致。"""
    states = []
    views = []
    for _ in range(2):
        graph = make_graph(dsl=_dsl_browser())
        _evt(graph, "definition.changed", _change("demo.alpha"), ts=3.0)
        _evt(graph, "definition.changed", _change("demo.beta"), ts=3.5)
        graph.run(1)
        body = graph.body("definition_browser")
        states.append(dict(body.state))
        views.append(body.index_view())
    assert states[0] == states[1]
    assert views[0] == views[1]
