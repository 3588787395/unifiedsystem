# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 11/20）：delay——帧批延迟体
（bodies/delay.py DelayBody：L 槽帧批缓冲，frames 帧后整批透传；反馈环
显式延迟，v2.0 §4.5/§11.3）。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL（ctl＋业务流＋delay 节点）走真实 compile_graph→
  TYPE_FACTORIES._factory_delay→build_system；反馈环豁免走
  config.designer.validate_design 真校验管线（画布口径）。

§2 全系统上下文：make_graph(dsl=…)→build_system 真实 Engine/EventBus/
StateStore/TraceRecorder/BacktestClock；帧批延迟经真实总线批处理投递。

§5 自由功能（延迟机制全集）
- L 槽语义：每驱动批（keep_kinds 过滤后）一帧单位入 buf；buf 超过 frames
  弹最旧整批透传——保序、保 cat/kind/subject/payload/meta/ts 业务字段，
  不合并不丢弃；信封重建（新 id/seq 引擎分配）。
- 纯事件驱动：无自建定时、无空批填充——未被驱动的帧不入 buf。
- keep_kinds 过滤（None=全保留）；工厂负例（缺流/frames 三型/keep_kinds
  三型）；管线级真实节流（mapper→delay→sink）；固定 id 双驱动一致。

§7 r_specific 覆盖（3 条全文见 task4/b12-r-digest.md L222-226）
- R-F07-065（反馈环必须经显式延迟统一体）——案例 6/7b
  （真实管线节流＋延迟环豁免）。
- R-F07-072（检测到环提示插入延迟；拒绝直连反馈）——案例 7a/7b
  （直连反馈 error vs 延迟反馈 info 豁免）。
- R-F07-122（直连反馈环（未插入延迟统一体））——案例 7a
  （DS-CYCLE-01 error 定位）。
"""

from __future__ import annotations

import pytest

from bodies.delay import DelayBody
from config.designer import validate_design
from config.graph import ConfigError, compile_graph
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


def _dsl_delay(streams, frames=1, keep_kinds=None):
    params = {"frames": frames}
    if keep_kinds is not None:
        params["keep_kinds"] = keep_kinds
    in_name = streams[0]["name"]
    out_name = streams[1]["name"]
    return {
        "version": "v1",
        "streams": [_ctl_stream()] + streams,
        "bodies": [
            {
                "id": "d1",
                "type": "delay",
                "subscribe": [in_name],
                "produce": [out_name],
                "params": params,
            }
        ],
    }


def _dsl_pipeline():
    """真实管线：demo.mapper → delay（demo.out→demo.delayed，frames=1）→ sink。"""
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("demo.in", ["demo.start"]),
            _stream("demo.out", ["demo.mapped"]),
            _stream("demo.delayed", ["demo.mapped"]),
        ],
        "bodies": [
            {
                "id": "demo.mapper",
                "type": "demo_mapper",
                "subscribe": ["demo.in"],
                "produce": ["demo.out"],
            },
            {
                "id": "d1",
                "type": "delay",
                "subscribe": ["demo.out"],
                "produce": ["demo.delayed"],
                "params": {"frames": 1},
            },
            {
                "id": "sink",
                "type": "demo_sink",
                "subscribe": ["demo.delayed"],
                "produce": [],
            },
        ],
    }


# 直连反馈环（画布口径：未插入延迟统一体的自环）
_SELF_LOOP = {
    "version": "v1",
    "streams": [_stream("s1", ["tick"])],
    "bodies": [
        {"id": "f1", "type": "forwarder", "subscribe": ["s1"], "produce": ["s1"]},
    ],
}

# 延迟反馈环（经显式延迟统一体）
_DELAY_LOOP = {
    "version": "v1",
    "streams": [_stream("s1", ["tick"])],
    "bodies": [
        {
            "id": "d1",
            "type": "delay",
            "subscribe": ["s1"],
            "produce": ["s1"],
            "params": {"frames": 1},
        }
    ],
}


@pytest.fixture
def delay_graph(make_graph):
    streams = [_stream("a.in", ["tick"]), _stream("a.out", ["tick"])]
    return make_graph(dsl=_dsl_delay(streams, frames=1))


def _emitted(graph, stream="a.out"):
    return graph.trace_events(kind="tick", stream=stream)


def test_wiring_and_buffer_state(delay_graph):
    """【delay｜用例｜合｜R-F07-065】装配态：L 槽空缓冲，纯事件驱动。"""
    graph = delay_graph
    body = graph.body("d1")
    assert isinstance(body, DelayBody)
    assert body.id == "d1"
    assert body.in_stream == "a.in"
    assert body.out_stream == "a.out"
    assert body.frames == 1
    assert body.keep_kinds is None
    assert body.subscribe == ["a.in"]
    assert body.produce == ["a.out"]
    assert body.state == {"buf": []}
    assert body.label == "帧批延迟"
    assert body.dsl_type == "delay"
    # 透传 kind 由 DSL 流 schema 约束，不在体上静态声明
    assert body.out_kinds == []
    assert graph.engine.subscription_table["a.in"] == ["d1"]


def test_batch_delayed_by_frames(make_graph):
    """【delay｜用例｜正｜R-F07-065】frames=2：第三驱动批弹出最旧帧批。"""
    streams = [_stream("a.in", ["tick"]), _stream("a.out", ["tick"])]
    graph = make_graph(dsl=_dsl_delay(streams, frames=2))
    # 批 1：入缓冲（1 ≤ 2 不发）
    graph.submit("a.in", "Evt", "tick", "demo", {"n": 1}, ts=1.0)
    graph.run(1)
    assert graph.body("d1").state["buf"] != []
    assert _emitted(graph) == []
    # 批 2：入缓冲（2 ≤ 2 不发）
    graph.submit("a.in", "Evt", "tick", "demo", {"n": 2}, ts=2.0)
    graph.run(1)
    assert _emitted(graph) == []
    # 批 3：超龄弹最旧（整批透传 n=1）
    graph.submit("a.in", "Evt", "tick", "demo", {"n": 3}, ts=3.0)
    graph.run(1)
    emitted = _emitted(graph)
    assert len(emitted) == 1
    record = emitted[0]["envelope"]
    assert record["payload"] == {"n": 1}
    assert record["subject"] == "demo"
    assert record["meta"] == {"body": "test.inject"}
    assert record["ts"] == 1.0
    # 缓冲余量：帧批 2、3 仍在槽内
    buf = graph.body("d1").state["buf"]
    assert len(buf) == 2
    assert [item["payload"]["n"] for batch in buf for item in batch] == [2, 3]


def test_multi_event_batch_integrity(delay_graph):
    """【delay｜用例｜正｜R-F07-065】多事件帧批：整批保序透传不合并不丢弃。"""
    graph = delay_graph
    for n, ts in ((1, 1.0), (2, 2.0), (3, 3.0)):
        graph.submit("a.in", "Evt", "tick", "demo.%d" % n, {"n": n}, ts=ts)
    graph.run(1)  # 批 [1,2,3] 入槽（1 ≤ 1 不发）
    assert _emitted(graph) == []
    graph.submit("a.in", "Evt", "tick", "demo.4", {"n": 4}, ts=4.0)
    graph.run(1)  # 批 [4] 入槽 → 超龄弹 [1,2,3]
    emitted = _emitted(graph)
    assert [e["envelope"]["payload"]["n"] for e in emitted] == [1, 2, 3]
    assert [e["envelope"]["subject"] for e in emitted] == ["demo.1", "demo.2", "demo.3"]
    assert [e["envelope"]["ts"] for e in emitted] == [1.0, 2.0, 3.0]


def test_gap_frames_do_not_advance(delay_graph):
    """【delay｜用例｜反｜R-F07-065】纯事件驱动：未驱动的帧不入槽不弹批。"""
    graph = delay_graph
    graph.submit("a.in", "Evt", "tick", "demo", {"n": 1}, ts=1.0)
    graph.run(1)
    buf_len = len(graph.body("d1").state["buf"])
    # 空转两帧：无事件到达 a.in——延迟体不被驱动，L 槽不前进
    graph.run(2)
    assert len(graph.body("d1").state["buf"]) == buf_len
    assert _emitted(graph) == []
    # 下一驱动批才触发弹批
    graph.submit("a.in", "Evt", "tick", "demo", {"n": 2}, ts=2.0)
    graph.run(1)
    emitted = _emitted(graph)
    assert len(emitted) == 1
    assert emitted[0]["envelope"]["payload"] == {"n": 1}


def test_keep_kinds_filtering(make_graph):
    """【delay｜用例｜正｜R-F07-065】keep_kinds 过滤：非保留 kind 槽前丢弃。"""
    streams = [
        _stream("a.in", ["keep", "drop"]),
        _stream("a.out", ["keep", "drop"]),
    ]
    graph = make_graph(dsl=_dsl_delay(streams, frames=1, keep_kinds=["keep"]))
    body = graph.body("d1")
    assert body.keep_kinds == frozenset({"keep"})
    # 批 1：keep 入槽，drop 槽前过滤（不入缓冲）
    graph.submit("a.in", "Evt", "drop", "demo", {"n": 0}, ts=1.0)
    graph.submit("a.in", "Evt", "keep", "demo", {"n": 1}, ts=1.5)
    graph.run(1)
    buf = graph.body("d1").state["buf"]
    assert len(buf) == 1
    assert [item["kind"] for item in buf[0]] == ["keep"]
    # 批 2：keep 再入槽 → 弹出批 1 的 keep
    graph.submit("a.in", "Evt", "keep", "demo", {"n": 2}, ts=2.0)
    graph.run(1)
    kept = graph.trace_events(kind="keep", stream="a.out")
    assert [e["envelope"]["payload"]["n"] for e in kept] == [1]
    # drop 全程零透传
    assert graph.trace_events(kind="drop", stream="a.out") == []


def test_live_pipeline_lag_and_integrity(make_graph):
    """【delay｜用例｜合｜R-F07-065】真实管线节流：mapper→delay→sink 稳定。"""
    graph = make_graph(dsl=_dsl_pipeline())
    graph.submit("demo.in", "Evt", "demo.start", "demo", {"n": 3}, ts=1.0)
    graph.run(1)  # mapper → demo.out（n=4）
    graph.run(1)  # delay 收批入槽（frames=1 不发）
    assert graph.body("sink").state == {"count": 0, "sum": 0}
    graph.submit("demo.in", "Evt", "demo.start", "demo", {"n": 5}, ts=2.0)
    graph.run(1)  # mapper → demo.out（n=6）
    graph.run(1)  # delay 第二批 → 弹第一批（n=4）→ demo.delayed
    graph.run(1)  # sink 消费
    assert graph.body("sink").state == {"count": 1, "sum": 4}
    # 持续驱动：滞后一拍恒定，事件不丢失
    graph.submit("demo.in", "Evt", "demo.start", "demo", {"n": 7}, ts=3.0)
    graph.run(1)  # mapper（n=8）
    graph.run(1)  # delay 弹批 2（n=6）
    graph.run(1)  # sink 消费
    assert graph.body("sink").state == {"count": 2, "sum": 10}
    delayed = graph.trace_events(kind="demo.mapped", stream="demo.delayed")
    assert [e["envelope"]["payload"]["n"] for e in delayed] == [4, 6]
    # 缓冲余量：最新批（n=8）仍在槽内
    buf = graph.body("d1").state["buf"]
    assert [item["payload"]["n"] for batch in buf for item in batch] == [8]


def test_direct_feedback_rejected():
    """【delay｜用例｜反｜R-F07-122】直连反馈环：DS-CYCLE-01 error（拒直连）。"""
    report = validate_design(_SELF_LOOP)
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


def test_delayed_feedback_exempted():
    """【delay｜用例｜正｜R-F07-072】延迟反馈环：info 豁免（提示插入延迟）。"""
    report = validate_design(_DELAY_LOOP)
    assert report["ok"] is True
    assert report["cycles"] == [
        {
            "bodies": ["d1"],
            "edges": [{"from": "d1", "to": "d1", "stream": "s1"}],
            "delayed": True,
        }
    ]
    assert report["issues"] == [
        {
            "code": "DS-CYCLE-01",
            "level": "info",
            "body_ids": ["d1"],
            "message": "反馈环已含延迟统一体（豁免）: d1 → d1",
        }
    ]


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
    """【delay｜用例｜合｜R-F07-065】双驱动一致：缓冲与透传无墙钟。"""
    streams = [_stream("a.in", ["tick"]), _stream("a.out", ["tick"])]

    def _drive():
        graph = make_graph(dsl=_dsl_delay(streams, frames=1))
        assert graph.engine.submit(
            "a.in", _fixed("t0000001", "tick", "demo", {"n": 1}, ts=1.0)
        )
        graph.run(1)
        assert graph.engine.submit(
            "a.in", _fixed("t0000002", "tick", "demo", {"n": 2}, ts=2.0)
        )
        graph.run(1)
        return graph

    first = _drive()
    second = _drive()
    left = first.body("d1")
    right = second.body("d1")
    # L 槽缓冲（仅六业务字段；引擎 id/seq 死数据不入状态——快照确定性
    # R-F01-071，任务 7 修复）跨构建逐字段一致
    assert left.state == right.state
    assert len(left.state["buf"]) == 1
    # 透传事件：业务字段全等（id/seq 引擎重建，不比）
    left_out = _emitted(first)[0]["envelope"]
    right_out = _emitted(second)[0]["envelope"]
    for field in ("cat", "kind", "subject", "payload", "meta", "ts"):
        assert left_out[field] == right_out[field]
    assert left_out["payload"] == {"n": 1}
    assert left_out["ts"] == 1.0
    # 重建信封：新 id（非原 id），由引擎分配 seq
    assert left_out["id"] != "t0000001"


def test_factory_missing_streams_negative():
    """【delay｜用例｜反｜R-F07-065】缺流声明：in/out 任一缺失拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream()],
        "bodies": [{"id": "d1", "type": "delay"}],
    }
    with pytest.raises(ConfigError, match=r"延迟统一体必须声明 in_stream/out_stream: d1"):
        compile_graph(dsl)


def test_factory_frames_negatives():
    """【delay｜用例｜反｜R-F07-065】frames 三型负例：类型/解析/值域。"""
    streams = [_stream("a.in", ["tick"]), _stream("a.out", ["tick"])]
    # 类型错（bool）与解析错（非数字串）：第一文案
    for raw in (True, "abc"):
        dsl = _dsl_delay(streams, frames=raw)
        with pytest.raises(
            ConfigError,
            match="延迟统一体 frames 必须是正整数: d1（%r）" % (raw,),
        ):
            compile_graph(dsl)
    # 值域错（0 与非整浮点 1.5）：第二文案
    for raw in (0, 1.5):
        dsl = _dsl_delay(streams, frames=raw)
        with pytest.raises(
            ConfigError,
            match="延迟统一体 frames 必须为正整数: d1（%r）" % (raw,),
        ):
            compile_graph(dsl)


def test_factory_keep_kinds_negatives():
    """【delay｜用例｜反｜R-F07-065】keep_kinds 三型负例：裸串/空列表/空 kind。"""
    streams = [_stream("a.in", ["tick"]), _stream("a.out", ["tick"])]
    # 裸字符串（会被逐字符迭代，必须显式拒绝）：工厂第一文案
    dsl = _dsl_delay(streams, keep_kinds="tick")
    with pytest.raises(
        ConfigError, match="延迟统一体 keep_kinds 必须是 kind 字符串列表: d1（'tick'）"
    ):
        compile_graph(dsl)
    # 空列表与空 kind 串：ctor ValueError → 工厂包裹文案
    for keep in ([], [""]):
        dsl = _dsl_delay(streams, keep_kinds=keep)
        with pytest.raises(
            ConfigError,
            match="延迟统一体 d1 配置非法: keep_kinds 必须是非空 kind 列表（不过滤请传 None）",
        ):
            compile_graph(dsl)
