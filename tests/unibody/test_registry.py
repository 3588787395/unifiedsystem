# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 4/20）：registry——定义库注册体
（definitions/ 唯一写者体，sys.lifecycle 请求→DefinitionStore→变更事件）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（_dsl_registry）：sys.lifecycle 流按 run.py:833-840 镜像声明
  ＋ctl 流＋registry 平台单例节点。走真实 compile_graph→TYPE_FACTORIES。
- DefinitionStore（config/definition_store.py 真实现）绑定 tmp 目录——
  装配侧同款后绑定（run.py _mount；编译实例 store=None 结构占位，
  行为在装配侧，工厂注释 graph.py:2853 同口径）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；Cmd 事件经真实总线批处理。

§5 自由功能（注册体机制全集）
- 装配态与结构占位（编译实例 store=None；单例 ConfigError）。
- create_definition→definition.changed 三联动（状态/索引/落盘/事件）。
- 乐观锁域错拒绝不抛（ok=False＋error_kind 映射留痕；409 口径）。
- not_found/validation/transition 域错映射（_ERROR_KINDS 表）。
- 全生命周期 Draft→Validated→Generated→Tested（含 test.result 两段式
  写回，任务 10；rev 递进）。
- 测试器拒绝/状态守卫拒绝：定义库零触碰（拒绝同样留痕）。
- 非 Cmd/非本域 kind 忽略（publish 归 gate；received 只计本域 Cmd）。
- 审查四决策留痕不改六态（审查正交）；软删除归档/恢复语义。
- 固定 id 双驱动结构等价（落盘墙钟不入状态比对面）。

§7 r_specific 覆盖（17 条全文见 task4/b12-r-digest.md）
- R-F01-061/R-F02-161/R-F11-030/031：索引总账（count/records/状态/版本/
  校验状态/发布状态——index/record 断言面）；事件字典经 contract/
  schemaVersion/version 字段落 record。
- R-F02-176 配置即图：定义携带 graph DSL，generate 真编译真锁产物
  （execution-plan 产物 sha256，案例 8）。
- R-F05-296/R-F05-383 禁函数注册表+动态分派（运行时机制）：_HANDLERS
  是平台体自身的事件路由表（kind→处理器，本域请求分发），非业务体
  多态机制——业务多态仍走 B 槽绑定（设计如此；两 R 针对业务运行时）。
- R-F05-440/R-F06-092/100/229 端口族注册表：config 层 port_decls＋
  UI 标签页——数据层经 compile 产物可及；本文件以定义库索引代测，
  端口族浏览另见 composite/compiler 用例面。
- R-F08-029 模块注册表：modules 11 键开关随定义落 record（全 on 模板）。
- R-F10-026 编译器产出注册表：generate 产物即编译注册表镜像（案例 8）。
- R-F11-032/033：RegistryBody 规格（注册角色/状态/订阅产出）＋注册表
  是统一体（同引擎同总线，非外挂服务）——装配态断言面。
- R-F11-045/R-F11-069：测试结果写回注册表作发布门禁材料
  （testResults.passed 落 record，案例 8/9）。
"""

from __future__ import annotations

import json
import os
import re

import pytest

from bodies.registry import RegistryBody
from config.definition_store import DefinitionStore
from config.graph import ConfigError, LIFECYCLE_KINDS, compile_graph
from engine.envelope import event_from_dict, new_event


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


def _dsl_registry():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "registry",
                "type": "registry",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            }
        ],
    }


# ---- 定义模板（探针 _probe_w2_registry.py 实证：过 validator 全字段＋图 linter）----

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

_MODULES = {
    key: "on"
    for key in (
        "subscribe", "produce", "timers", "children", "snapshot", "migration",
        "observe", "view", "ui", "persist", "control",
    )
}


def _definition(def_id="demo.alpha", graph=None):
    """最小合法定义（version/contract/modules/graph/targets 全字段模板）。"""
    payload = {
        "id": def_id,
        "role": "演示角色",
        "version": "1.0.0",
        "schemaVersion": "3.0.0",
        "contract": {"signature": {"inputs": [], "outputs": []}},
        "modules": dict(_MODULES),
    }
    if graph is not None:
        payload["graph"] = graph
        payload["targets"] = ["execution-plan"]
    return payload


@pytest.fixture
def registry_graph(make_graph, tmp_path):
    """装配注册图：编译实例结构占位→绑定真实 DefinitionStore（装配侧同款）。"""
    graph = make_graph(dsl=_dsl_registry())
    store = DefinitionStore(
        root=str(tmp_path / "definitions"),
        artifacts_dir=str(tmp_path / "artifacts"),
    )
    graph.body("registry").store = store
    return graph


def _cmd(graph, kind, payload, operator="alice", ts=1.0):
    """注入生命周期 Cmd（真实总线；meta.operator 全控）。"""
    event = new_event(
        "Cmd", kind, str(payload.get("id") or kind), payload,
        {"operator": operator}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _evt(graph, kind, payload, operator="tester", ts=1.0):
    """注入生命周期 Evt（test.result 两段式第二段口径）。"""
    event = new_event(
        "Evt", kind, str(payload.get("id") or kind), payload,
        {"operator": operator}, ts=ts,
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    return event


def _changes(graph):
    return graph.trace_events(kind="definition.changed", stream="sys.lifecycle")


# ---- 装配态（§2/§5）----


def test_wiring_and_state_shape(registry_graph, tmp_path):
    """【registry｜用例｜合｜R-F11-033】注册表是统一体：装配态＋状态零＋store 绑定。"""
    graph = registry_graph
    body = graph.body("registry")
    assert isinstance(body, RegistryBody)
    assert body.id == "registry"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == ["sys.lifecycle"]
    assert body.state == {"received": 0, "mutations": 0, "index": {}, "last_change": None}
    assert body.dsl_type == "registry"
    assert body.dsl_role == "注册角色"
    assert body.label == "定义注册体"
    assert body.out_kinds == ["definition.changed"]
    # store 已绑定真实 DefinitionStore（装配侧同款；root 指 tmp）
    assert isinstance(body.store, DefinitionStore)
    assert body.store.root == str(tmp_path / "definitions")
    # 接线：注册体独占 sys.lifecycle 订阅
    assert graph.engine.subscription_table["sys.lifecycle"] == ["registry"]
    assert "registry" in graph.engine.body_table


def test_compile_instance_store_is_none(make_graph):
    """【registry｜用例｜正｜R-F11-033】编译实例 store=None 结构占位（行为在装配侧）。"""
    graph = make_graph(dsl=_dsl_registry())
    body = graph.body("registry")
    # 工厂 RegistryBody(None)：编译口径注册/骨架/角色可见，store 装配侧后绑定
    assert body.store is None
    assert body.id == "registry"
    assert body.out_kinds == ["definition.changed"]
    assert graph.engine.subscription_table["sys.lifecycle"] == ["registry"]


def test_singleton_config_negative():
    """【registry｜用例｜反｜R-F11-033】平台单例约束：id≠registry 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "registry2",
                "type": "registry",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=registry 必须 id=registry（当前 'registry2'）"
        ),
    ):
        compile_graph(dsl)


# ---- 请求→变更事件→落盘三联动（§5）----


def test_create_emits_change_and_updates_index(registry_graph):
    """【registry｜用例｜正｜R-F01-061】create_definition 三联动：状态/索引/落盘/事件。"""
    graph = registry_graph
    event = _cmd(graph, "create_definition", {"definition": _definition()}, ts=1.5)
    graph.run(1)
    body = graph.body("registry")
    # 状态：received/mutations/index/last_change
    assert body.state["received"] == 1
    assert body.state["mutations"] == 1
    index = body.state["index"]
    assert index["count"] == 1
    assert index["records"][0]["id"] == "demo.alpha"
    assert index["records"][0]["status"] == "Draft"
    assert body.state["last_change"] == {
        "id": "demo.alpha",
        "change": "create_definition",
        "version": "1.0.0",
        "ts": 1.5,
    }
    # definition.changed 事件：载荷/meta 关联
    changes = _changes(graph)
    assert len(changes) == 1
    envelope = changes[0]["envelope"]
    assert envelope["kind"] == "definition.changed"
    assert envelope["subject"] == "demo.alpha"
    assert envelope["ts"] == pytest.approx(1.5)
    assert envelope["meta"] == {
        "source": "registry",
        "operator": "alice",
        "request": event.id,
    }
    payload = envelope["payload"]
    assert payload["change"] == "create_definition"
    assert payload["ok"] is True
    assert payload["id"] == "demo.alpha"
    assert payload["version"] == "1.0.0"
    assert payload["status"] == "Draft"
    assert payload["rev"] == 1
    assert payload["record"]["schemaVersion"] == "3.0.0"
    # 落盘：definitions/demo/alpha/definition.json 真实存在且可读回
    record = body.store.get("demo.alpha")
    assert record["id"] == "demo.alpha"
    assert record["status"] == "Draft"
    assert os.path.isfile(
        os.path.join(body.store.root, "demo", "alpha", "definition.json")
    )


def test_optimistic_lock_rejection_traced_not_raised(registry_graph):
    """【registry｜用例｜反｜R-F02-128】乐观锁域错拒绝不抛：ok=False 留痕，库不动。"""
    graph = registry_graph
    _cmd(graph, "create_definition", {"definition": _definition()}, ts=1.0)
    graph.run(1)
    # 乐观锁错版本（409 口径）
    event = _cmd(
        graph, "patch_definition",
        {"id": "demo.alpha", "patch": {"role": "新角色"}, "expectedVersion": 999},
        ts=2.0,
    )
    graph.run(1)
    changes = _changes(graph)
    assert len(changes) == 2
    payload = changes[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "conflict"
    assert "expectedVersion=999 与当前 rev=1 不符" in payload["error"]
    assert changes[-1]["envelope"]["meta"]["request"] == event.id
    # 缺 expectedVersion 同口径
    _cmd(graph, "patch_definition", {"id": "demo.alpha", "patch": {"role": "x"}}, ts=3.0)
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "conflict"
    assert "缺少 expectedVersion" in payload["error"]
    # 状态与库未被拒绝写污染
    body = graph.body("registry")
    assert body.state["received"] == 3
    assert body.state["mutations"] == 1
    assert body.state["last_change"]["change"] == "create_definition"
    record = body.store.get("demo.alpha")
    assert record["rev"] == 1
    assert record["definition"]["role"] == "演示角色"


def test_domain_error_kinds_mapped(registry_graph):
    """【registry｜用例｜反｜R-F11-031】域错→error_kind 映射：not_found/validation。"""
    graph = registry_graph
    # 未知定义（404 口径）
    _cmd(graph, "validate", {"id": "nope.missing"}, ts=1.0)
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "not_found"
    assert "DefinitionNotFound" in payload["error"]
    # 校验失败（400 口径）：携带非法图（streams 空）——linter 编译错阻断
    bad_graph = {"version": "v1", "streams": [], "bodies": []}
    _cmd(
        graph, "create_definition",
        {"definition": _definition("demo.bad", graph=bad_graph)}, ts=2.0,
    )
    _cmd(graph, "validate", {"id": "demo.bad"}, ts=3.0)
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "validation"
    assert "校验失败" in payload["error"]
    # validation 结论已回写记录（schema/lint 分相；审计留痕）
    record = graph.body("registry").store.get("demo.bad")
    assert record["validation"]["schema"] is True
    assert record["validation"]["lint"]["ok"] is False
    assert body_received(graph) == 3
    assert graph.body("registry").state["mutations"] == 1


def body_received(graph):
    return graph.body("registry").state["received"]


def test_foreign_kinds_and_non_cmd_ignored(registry_graph):
    """【registry｜用例｜反｜R-F11-033】非本域 kind/非 Cmd 忽略：received 只计本域。"""
    graph = registry_graph
    # publish 归 GateBody（本域无处理器）
    _cmd(graph, "publish", {"id": "demo.alpha"}, ts=1.0)
    # 完全未知 kind
    _cmd(graph, "totally.unknown", {"id": "demo.alpha"}, ts=2.0)
    # Evt 冒充 Cmd（create_definition 但 cat 非 Cmd）
    _evt(graph, "create_definition", {"definition": _definition()}, ts=3.0)
    graph.run(2)
    body = graph.body("registry")
    assert body.state == {"received": 0, "mutations": 0, "index": {}, "last_change": None}
    assert _changes(graph) == []
    # 流上仅注入的 3 条（无变更事件产出）
    assert graph.pushed("sys.lifecycle") == 3


def test_full_lifecycle_to_tested_via_test_result_writeback(registry_graph):
    """【registry｜用例｜合｜R-F11-045】全生命周期：Draft→Validated→Generated→Tested。"""
    graph = registry_graph
    _cmd(graph, "create_definition", {"definition": _definition(graph=_MINI_GRAPH)}, ts=1.0)
    _cmd(graph, "validate", {"id": "demo.alpha"}, ts=2.0)
    _cmd(graph, "generate", {"id": "demo.alpha"}, ts=3.0)
    _evt(
        graph, "test.result",
        {"ok": True, "id": "demo.alpha", "results": {"passed": True, "cases": 1}},
        ts=4.0,
    )
    graph.run(3)
    body = graph.body("registry")
    # received 只计 Cmd（create/validate/generate）；test.result 走 Evt 分支
    assert body.state["received"] == 3
    assert body.state["mutations"] == 4
    changes = _changes(graph)
    assert [c["envelope"]["payload"]["change"] for c in changes] == [
        "create_definition", "validate", "generate", "run_tests",
    ]
    assert all(c["envelope"]["payload"]["ok"] for c in changes)
    assert [c["envelope"]["payload"]["status"] for c in changes] == [
        "Draft", "Validated", "Generated", "Tested",
    ]
    assert [c["envelope"]["payload"]["rev"] for c in changes] == [1, 2, 3, 4]
    # 产物锁（execution-plan 真编译真锁；配置即图）
    record = body.store.get("demo.alpha")
    assert sorted(record["artifacts"]["targets"]) == ["execution-plan"]
    assert record["artifacts"]["targets"]["execution-plan"]["sha256"]
    # 测试结果写回：results.json 双写＋testResults 回写（发布门禁材料）
    assert record["testResults"]["passed"] is True
    rdir = os.path.join(body.store.root, "demo", "alpha")
    with open(os.path.join(rdir, "tests", "results.json"), encoding="utf-8") as handle:
        assert json.load(handle)["passed"] is True
    # 索引/最近变更收口
    assert body.state["index"]["records"][0]["status"] == "Tested"
    assert body.state["last_change"]["change"] == "run_tests"


def test_test_result_rejection_leaves_store_untouched(registry_graph):
    """【registry｜用例｜反｜R-F11-045】测试器拒绝/状态守卫拒绝：零触碰定义库。"""
    graph = registry_graph
    _cmd(graph, "create_definition", {"definition": _definition()}, ts=1.0)
    graph.run(1)
    # 测试器拒绝（ok=False）：不触碰定义库，错误经 definition.changed 留痕
    _evt(
        graph, "test.result",
        {"ok": False, "id": "demo.alpha", "error": "状态守卫拒绝", "error_kind": "conflict"},
        ts=2.0,
    )
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["change"] == "run_tests"
    assert payload["ok"] is False
    assert payload["error"] == "状态守卫拒绝"
    assert payload["error_kind"] == "conflict"
    # ok=True 但状态守卫拒绝（Draft 非 Generated/Tested）→ TransitionError 映射
    _evt(
        graph, "test.result",
        {"ok": True, "id": "demo.alpha", "results": {"passed": True}},
        ts=3.0,
    )
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "transition"
    assert "run_tests 仅允许 Generated/Tested" in payload["error"]
    # 定义库零触碰：状态/rev/测试结果均原样
    body = graph.body("registry")
    record = body.store.get("demo.alpha")
    assert record["status"] == "Draft"
    assert record["rev"] == 1
    assert record["testResults"] is None
    assert body.state["mutations"] == 1
    assert body.state["last_change"]["change"] == "create_definition"


def test_review_records_without_status_change(registry_graph):
    """【registry｜用例｜正｜R-F11-030】审查四决策留痕：reviews 史＋不改六态。"""
    graph = registry_graph
    _cmd(graph, "create_definition", {"definition": _definition()}, ts=1.0)
    graph.run(1)
    _cmd(
        graph, "review",
        {"id": "demo.alpha", "decision": "approve", "comment": "通过"},
        operator="bob", ts=2.0,
    )
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["change"] == "review"
    assert payload["ok"] is True
    record = graph.body("registry").store.get("demo.alpha")
    # 审查正交于六态机：批准≠发布，status 仍 Draft
    assert record["status"] == "Draft"
    assert record["review"]["decision"] == "approve"
    assert record["review"]["operator"] == "bob"
    assert record["reviews"][0]["comment"] == "通过"
    # CHANGELOG 留痕（rev 递进）
    rdir = os.path.join(graph.body("registry").store.root, "demo", "alpha")
    with open(os.path.join(rdir, "CHANGELOG.md"), encoding="utf-8") as handle:
        changelog = handle.read()
    assert "action=review" in changelog
    assert record["rev"] == 2
    assert graph.body("registry").state["mutations"] == 2


def test_archive_restore_soft_delete_semantics(registry_graph):
    """【registry｜用例｜合｜R-F11-031】软删除：归档可恢复（preArchiveStatus/transition 守卫）。"""
    graph = registry_graph
    _cmd(graph, "create_definition", {"definition": _definition()}, ts=1.0)
    _cmd(graph, "archive_definition", {"id": "demo.alpha", "expectedVersion": 1}, ts=2.0)
    graph.run(1)
    record = graph.body("registry").store.get("demo.alpha")
    assert record["status"] == "Archived"
    assert record["preArchiveStatus"] == "Draft"
    assert record["archivedAt"] is not None
    assert record["rev"] == 2
    # Archived 禁校验（transition 映射；409 口径）
    _cmd(graph, "validate", {"id": "demo.alpha"}, ts=3.0)
    graph.run(1)
    payload = _changes(graph)[-1]["envelope"]["payload"]
    assert payload["ok"] is False
    assert payload["error_kind"] == "transition"
    assert "validate 仅允许 Draft/Validated（当前 Archived" in payload["error"]
    # 恢复：Archived→preArchiveStatus，archivedAt 清空
    _cmd(graph, "restore_definition", {"id": "demo.alpha", "expectedVersion": 2}, ts=4.0)
    graph.run(1)
    record = graph.body("registry").store.get("demo.alpha")
    assert record["status"] == "Draft"
    assert record["archivedAt"] is None
    assert record["rev"] == 3
    assert graph.body("registry").state["mutations"] == 3
    assert graph.body("registry").state["index"]["records"][0]["status"] == "Draft"


def _fixed_cmd(event_id, kind, payload, operator="alice", ts=1.0):
    """固定 id Cmd（双驱动结构等价用）。"""
    return event_from_dict(
        {
            "id": event_id,
            "ts": float(ts),
            "seq": 0,
            "cat": "Cmd",
            "kind": kind,
            "subject": str(payload.get("id") or kind),
            "payload": payload,
            "meta": {"operator": operator},
        }
    )


def test_determinism_structural_double_drive(make_graph, tmp_path):
    """【registry｜用例｜合｜R-F02-176】双驱动结构等价：落盘墙钟不入状态比对面。"""
    def _drive(base):
        graph = make_graph(dsl=_dsl_registry())
        store = DefinitionStore(
            root=str(base / "definitions"), artifacts_dir=str(base / "artifacts")
        )
        graph.body("registry").store = store
        for event in (
            _fixed_cmd("d001", "create_definition", {"definition": _definition(graph=_MINI_GRAPH)}, ts=1.0),
            _fixed_cmd("d002", "validate", {"id": "demo.alpha"}, ts=2.0),
            _fixed_cmd(
                "d003", "generate", {"id": "demo.alpha"}, ts=3.0,
            ),
        ):
            assert graph.engine.submit("sys.lifecycle", event) is True
        graph.run(3)
        return graph

    first = _drive(tmp_path / "a")
    second = _drive(tmp_path / "b")
    left = first.body("registry")
    right = second.body("registry")
    # 状态层确定性（received/mutations/last_change 全等）
    assert left.state["received"] == right.state["received"]
    assert left.state["mutations"] == right.state["mutations"]
    assert left.state["last_change"] == right.state["last_change"]
    # 索引结构等价（墙钟 updatedAt 不入比对面——审计语义）
    assert left.state["index"]["count"] == right.state["index"]["count"]
    for row_left, row_right in zip(
        left.state["index"]["records"], right.state["index"]["records"]
    ):
        for key in ("id", "version", "status", "rev", "namespace", "name"):
            assert row_left[key] == row_right[key]
    # 变更事件序列结构等价（change/ok/id/version/status/rev）
    for change_left, change_right in zip(_changes(first), _changes(second)):
        payload_left = change_left["envelope"]["payload"]
        payload_right = change_right["envelope"]["payload"]
        for key in ("change", "ok", "id", "version", "status", "rev"):
            assert payload_left[key] == payload_right[key]
