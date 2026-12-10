# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 3/20）：audit——审计体（audit.jsonl 唯一写者）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（本模块 _dsl_audit）：sys.lifecycle 流按 run.py:833-840 装配规格
  镜像声明（schema=LIFECYCLE_KINDS 全集、key="id"、Bounded、Snapshot、cap 512）
  ＋ctl（装配加入的 sys.timer.control 订阅 ctl）＋audit 体节点
  （type=audit，平台单例）。sys.lifecycle 不进 compile_graph 产物（run.py
  仅注册总线口径）——本批以整图 DSL 显式声明后走真实 TYPE_FACTORIES。
- AuditBody 构造零 I/O；audit_path 由测试绑定 tmp 目录（装配同款后绑定口径）。

§2 全系统上下文：make_graph(dsl=…) 走 build_system——真实 Engine＋EventBus＋
StateStore＋TraceRecorder＋BacktestClock。审计事件经真实总线批处理逐事件落盘。

§5 自由功能（审计机制全集）
入账三联动（state.received/count/tail＋audit.jsonl 行＋audit.record 事件）；
固定 id 重投幂等（_seen 窗口去重）；audit.record 防自激跳过；
tail 上限 200（AUDIT_TAIL_LIMIT）＋recent() 读取口径；
多 kind/多 operator FIFO 落盘序；文件惰性创建；audit.record 下帧回投被
防自激吞掉（received 不增——环路有界）；状态三键纯净（_seen 不入状态）；
单例 ConfigError 负例；固定 id 双构建 digest 等价；链序（trace seq 递增）。

§7 r_specific 覆盖（22 条全文见 task4/b12-r-digest.md；数据层断言＋处置声明）
- 数据层已测：落盘/幂等/防自激/尾部上限/惰性创建/单例约束/初始恒零。
- 设计如此（实现保证，不另立用例）：recordedAt 用墙钟（time.time，文件层
  非确定性，状态/事件层确定性不受影响）；_seen 窗口 maxlen=10000 实例属性
  不入状态（快照确定性，tests/test_m6.py 恢复逐字节一致约束）。
- UI-R（渲染层责任；本批以数据层形状代测）：审计面板读 recent() 尾部摘要
  （完整记录读文件）；卡片渲染是 UI 层命题。
"""

from __future__ import annotations

import json
import os
import re

import pytest

from bodies.audit import AUDIT_TAIL_LIMIT, AuditBody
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


def _dsl_audit():
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "audit",
                "type": "audit",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            }
        ],
    }


def _fixed_event(event_id, kind, subject, ts, operator="", payload=None):
    """固定 id 事件（event_from_dict）：跨构建 digest 等价与幂等重投的基础。"""
    return event_from_dict(
        {
            "id": event_id,
            "ts": float(ts),
            "seq": 0,
            "cat": "Evt",
            "kind": kind,
            "subject": subject,
            "payload": {} if payload is None else payload,
            "meta": {"operator": operator} if operator else {},
        }
    )


@pytest.fixture
def audit_graph(make_graph, tmp_path):
    """装配审计图并把 audit_path 绑到 tmp 目录（装配侧同款后绑定）。"""
    graph = make_graph(dsl=_dsl_audit())
    body = graph.body("audit")
    body.audit_path = str(tmp_path / "audit.jsonl")
    return graph


def _read_lines(graph):
    """读 audit.jsonl 全部行（JSON 解析）。"""
    path = graph.body("audit").audit_path
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


# ---- 构造态与装配（§2/§5）----


def test_wiring_and_initial_state(audit_graph, tmp_path):
    """【audit｜用例｜合｜R-F03-081】审计体装配：单例 id、初始恒零、无 I/O。"""
    graph = audit_graph
    body = graph.body("audit")
    assert isinstance(body, AuditBody)
    assert body.id == "audit"
    assert body.subscribe == ["sys.lifecycle"]
    assert body.produce == ["sys.lifecycle"]
    assert body.label == "审计体"
    assert body.dsl_type == "audit"
    assert body.dsl_role == "视图角色，订阅所有变更事件"
    assert body.out_kinds == ["audit.record"]
    # 初始状态恒零（构造零 I/O、无墙钟）
    assert body.state == {"received": 0, "count": 0, "tail": []}
    # 接线：审计体独占 sys.lifecycle 订阅
    assert graph.engine.subscription_table["sys.lifecycle"] == ["audit"]
    assert "audit" in graph.engine.body_table
    # audit_path 已绑定 tmp，文件惰性未建
    assert body.audit_path == str(tmp_path / "audit.jsonl")
    assert not os.path.isfile(body.audit_path)
    assert body.line_count() == 0
    assert body.recent() == []


def test_record_lifecycle_event_end_to_end(audit_graph):
    """【audit｜用例｜正｜R-F01-071】入账三联动：状态＋文件行＋audit.record 事件。"""
    graph = audit_graph
    event = new_event(
        "Evt", "create_definition", "def-1", {"x": 1}, {"operator": "alice"}, ts=1.5
    )
    assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(1)
    body = graph.body("audit")
    assert body.state["received"] == 1
    assert body.state["count"] == 1
    # tail 摘要六键
    tail = body.state["tail"]
    assert len(tail) == 1
    assert set(tail[0]) == {"id", "cat", "kind", "subject", "operator", "ts"}
    assert tail[0]["id"] == event.id
    assert tail[0]["cat"] == "Evt"
    assert tail[0]["kind"] == "create_definition"
    assert tail[0]["subject"] == "def-1"
    assert tail[0]["operator"] == "alice"
    assert tail[0]["ts"] == pytest.approx(1.5)
    # audit.jsonl 恰一行：{recordedAt, operator, event 八字段}
    lines = _read_lines(graph)
    assert len(lines) == 1
    assert set(lines[0]) == {"recordedAt", "operator", "event"}
    assert lines[0]["operator"] == "alice"
    assert lines[0]["event"]["id"] == event.id
    assert lines[0]["event"]["kind"] == "create_definition"
    assert body.line_count() == 1
    # audit.record 事件：载荷四键＋meta 三键，subject 透传
    records = graph.trace_events(kind="audit.record", stream="sys.lifecycle")
    assert len(records) == 1
    envelope = records[0]["envelope"]
    assert envelope["subject"] == "def-1"
    assert envelope["payload"]["target"] == body.audit_path
    assert envelope["payload"]["recordedId"] == event.id
    assert envelope["payload"]["kind"] == "create_definition"
    assert envelope["payload"]["ts"] == pytest.approx(1.5)
    assert envelope["meta"] == {
        "source": "audit",
        "operator": "alice",
        "request": event.id,
    }


def test_idempotent_replay_same_event_id(audit_graph):
    """【audit｜用例｜正｜R-F01-071】同 id 重投不重复落盘（幂等）。"""
    graph = audit_graph
    event = _fixed_event("fixed-a", "validate", "def-2", ts=1.0)
    assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(1)
    assert graph.body("audit").state["count"] == 1
    # 重投同一事件（重放/重投场景）：_seen 窗口去重
    assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(1)
    body = graph.body("audit")
    assert body.state["received"] == 1
    assert body.state["count"] == 1
    assert len(body.state["tail"]) == 1
    assert body.line_count() == 1
    assert _read_lines(graph)[0]["event"]["id"] == "fixed-a"


def test_self_excitation_guard_skips_audit_record(audit_graph):
    """【audit｜用例｜反｜R-F01-071】audit.record 不再入账（防自激级联）。"""
    graph = audit_graph
    event = new_event("Evt", "audit.record", "self", {"target": "x"}, {}, ts=0.5)
    assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(2)  # 两帧充分排空：即使误入账，回投也会在第二帧放大
    body = graph.body("audit")
    assert body.state["received"] == 0
    assert body.state["count"] == 0
    assert body.state["tail"] == []
    assert not os.path.isfile(body.audit_path)
    assert body.line_count() == 0


def test_tail_limit_and_recent_semantics(audit_graph):
    """【audit｜用例｜正｜R-F01-071】tail 上限 200：超出留尾，recent 读取口径。"""
    graph = audit_graph
    total = AUDIT_TAIL_LIMIT + 5  # 205 条入账
    for i in range(total):
        event = _fixed_event("e%03d" % i, "create_definition", "def-%d" % i, ts=0.1 * i)
        assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(2)
    body = graph.body("audit")
    assert body.state["received"] == total
    assert body.state["count"] == total
    # 完整记录在文件（205 行），状态尾部只留最近 200 条
    assert body.line_count() == total
    assert len(body.state["tail"]) == AUDIT_TAIL_LIMIT
    assert body.state["tail"][0]["id"] == "e005"
    assert body.state["tail"][-1]["id"] == "e204"
    # recent：缺省 50 条；显式 1 条
    assert len(body.recent()) == 50
    assert body.recent(1) == [body.state["tail"][-1]]
    assert body.recent(AUDIT_TAIL_LIMIT + 100) == body.state["tail"]


def test_multiple_kinds_and_operators_fifo(audit_graph):
    """【audit｜用例｜正｜R-F01-071】多 kind 多 operator 逐事件 FIFO 落盘有序。"""
    graph = audit_graph
    events = [
        _fixed_event("f001", "create_definition", "def-a", ts=1.0, operator="alice"),
        _fixed_event("f002", "validate", "def-a", ts=2.0, operator="bob"),
        _fixed_event("f003", "test.result", "def-a", ts=3.0),  # 无 operator
    ]
    for event in events:
        assert graph.engine.submit("sys.lifecycle", event) is True
    graph.run(2)
    body = graph.body("audit")
    assert body.state["received"] == 3
    lines = _read_lines(graph)
    assert [line["event"]["id"] for line in lines] == ["f001", "f002", "f003"]
    assert [line["event"]["kind"] for line in lines] == [
        "create_definition",
        "validate",
        "test.result",
    ]
    assert [line["operator"] for line in lines] == ["alice", "bob", ""]
    assert [entry["operator"] for entry in body.state["tail"]] == ["alice", "bob", ""]


def test_lazy_file_creation(audit_graph):
    """【audit｜用例｜正｜R-F01-071】文件惰性创建：首条记录时才建目录与文件。"""
    graph = audit_graph
    body = graph.body("audit")
    # 空跑两帧：无事件不入账，文件不建
    graph.run(2)
    assert body.state == {"received": 0, "count": 0, "tail": []}
    assert not os.path.isfile(body.audit_path)
    # 首条记录建文件
    event = _fixed_event("lazy-1", "generate", "def-x", ts=0.0)
    graph.engine.submit("sys.lifecycle", event)
    graph.run(1)
    assert os.path.isfile(body.audit_path)
    assert body.line_count() == 1
    # 嵌套目录惰性创建（重新绑定到不存在的子目录）
    nested = os.path.join(os.path.dirname(body.audit_path), "sub", "audit.jsonl")
    body.audit_path = nested
    event2 = _fixed_event("lazy-2", "generate", "def-y", ts=0.0)
    graph.engine.submit("sys.lifecycle", event2)
    graph.run(1)
    assert os.path.isfile(nested)
    assert body.line_count() == 1  # 新文件重新计数


def test_audit_record_loop_bounded(audit_graph):
    """【audit｜用例｜合｜R-F01-071】audit.record 下帧回投被吞：环路有界不放大。"""
    graph = audit_graph
    event = _fixed_event("loop-1", "create_definition", "def-l", ts=1.0)
    graph.engine.submit("sys.lifecycle", event)
    graph.run(3)
    body = graph.body("audit")
    # 注入 1 条 → 恰 1 条入账；audit.record 回投不增计数
    assert body.state["received"] == 1
    assert body.state["count"] == 1
    # 流上恰两条：注入 1＋audit.record 1（回投不再产新事件）
    assert graph.pushed("sys.lifecycle") == 2
    assert len(graph.trace_events(kind="audit.record", stream="sys.lifecycle")) == 1


def test_state_purity_three_keys(audit_graph):
    """【audit｜用例｜正｜R-F05-389】状态恰三键：_seen 窗口不入状态不入快照。"""
    graph = audit_graph
    for i in range(3):
        event = _fixed_event("p%03d" % i, "validate", "def-p", ts=float(i))
        graph.engine.submit("sys.lifecycle", event)
    graph.run(2)
    body = graph.body("audit")
    assert set(body.state) == {"received", "count", "tail"}
    # 去重窗口是实例属性（maxlen=10000），不在序列化口径
    assert "_seen" not in body.state
    assert len(body._seen) == 3
    # 快照分片与状态逐键一致（JSON 往返）
    snapshot = json.loads(graph.store.get("audit").decode("utf-8"))
    assert snapshot == body.state


def test_singleton_config_negative():
    """【audit｜用例｜反｜R-F05-386】平台单例约束：id≠audit 拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _lifecycle_stream()],
        "bodies": [
            {
                "id": "audit2",
                "type": "audit",
                "subscribe": ["sys.lifecycle"],
                "produce": ["sys.lifecycle"],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape(
            "设计器六体是平台单例体（任务 5）：type=audit 必须 id=audit（当前 'audit2'）"
        ),
    ):
        compile_graph(dsl)


def test_chain_order_via_trace(audit_graph):
    """【audit｜用例｜合｜R-F01-071】链序：注入序→落盘序→audit.record 序一致。"""
    graph = audit_graph
    kinds = ["create_definition", "validate", "publish"]
    for i, kind in enumerate(kinds):
        event = _fixed_event("c%03d" % i, kind, "def-c", ts=float(i))
        graph.engine.submit("sys.lifecycle", event)
    graph.run(3)
    # 注入三条＋audit.record 三条：流上共六事件
    assert graph.pushed("sys.lifecycle") == 6
    lines = _read_lines(graph)
    assert [line["event"]["kind"] for line in lines] == kinds
    records = graph.trace_events(kind="audit.record", stream="sys.lifecycle")
    assert [r["envelope"]["payload"]["kind"] for r in records] == kinds
    assert [r["envelope"]["payload"]["recordedId"] for r in records] == [
        "c000",
        "c001",
        "c002",
    ]


def test_determinism_fixed_id_double_drive(make_graph, tmp_path):
    """【audit｜用例｜合｜R-F01-071】固定 id 双构建：全状态 digest 等价。"""
    def _drive(tmp):
        graph = make_graph(dsl=_dsl_audit())
        graph.body("audit").audit_path = str(tmp / "audit.jsonl")
        for i, kind in enumerate(("create_definition", "validate")):
            event = _fixed_event("d%03d" % i, kind, "def-d", ts=float(i))
            graph.engine.submit("sys.lifecycle", event)
        graph.run(2)
        return graph

    first = _drive(tmp_path / "a")
    second = _drive(tmp_path / "b")
    assert first.body("audit").state == second.body("audit").state
    assert first.digest() == second.digest()
    assert first.body("audit").line_count() == second.body("audit").line_count()
