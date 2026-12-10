# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 2/20）：forwarder——纯组织转发统一体。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 自建 DSL 三幅（本模块 _dsl_* 构造器，走真实 compile_graph＋TYPE_FACTORIES）：
  双跳链（f1/f2＋终点 demo_sink）／双转发体共指同一产出流（消除歧义场景）／
  缺流负例。自建流均含 ctl（装配加入的 sys.timer.control 订阅 ctl）。
- 无平台 DSL 实例的说明：DEMO_DSL/BUSINESS_DSL 未声明 forwarder 节点
  （本类型是编排面 SDK 叶子），按模板以工厂缺省构造＋真实 TYPE_FACTORIES
  在整图级 DSL 上实例化。

§2 全系统上下文：make_graph(dsl=…) 走 backtest.runner.build_system——真实
Engine＋EventBus＋StateStore＋TraceRecorder＋BacktestClock＋TimerHeap。
转发链跨帧真实传递（本帧产出下一帧投递），终点 demo_sink 真实计数。

§5 自由功能（纯转发机制全集）
判据四要素（forward_only ∧ S=∅ ∧ 无定时 ∧ 1+1 订阅产出）；信封重建
（cat/kind/subject/payload/meta/ts 保持，id 新生成、seq 引擎重分配）；
双跳链逐帧传递；同批 FIFO 顺序；状态恒空；编译期消除
（eliminate_pure=True：原位改写下游订阅、消除记录七键、issues 通知、
端口等价＝与直连图同行为）；共指产出流的歧义防消除（运行时双份投递实证）；
缺流 ConfigError 负例；引擎装配未注册流 ValueError 负例；
零定时器注册；双构建 digest 等价。

§7 r_specific 覆盖（27 条全文见 task4/b12-r-digest.md；数据层断言＋处置声明）
- 数据层已测：R-F03-052（消除判据逐支路）、R-F04-098（端口等价语义）、
  R-F05-389 等（转发不改信封语义字段）；消除记录/改写/issues 见消除案。
- 设计如此（实现保证，不另立用例）：转发体永不自持业务状态（fn 返回
  dict(state) 副本）；Latest 缓冲覆盖语义属流六元组（bus 层），非转发体行为。
- UI-R（渲染层责任；本批以数据层形状代测）：转发体在渲染层显示为连线段
  （stream_cleared/订阅改写即为连线合并的数据层形状）。
"""

from __future__ import annotations

import re

import pytest

from config.graph import ConfigError, _is_pure_forwarder, compile_graph
from sdk.forwarder import ForwardBody


def _stream(name, schema=("tick",), semantics="Snapshot", capacity=64):
    return {
        "name": name,
        "schema": list(schema),
        "key": "subject",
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


def _dsl_chain():
    """三流两跳纯转发链，终点 demo_sink。"""
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("a.in"),
            _stream("a.mid"),
            _stream("a.out"),
        ],
        "bodies": [
            {
                "id": "f1",
                "type": "forwarder",
                "label": "第一跳",
                "subscribe": ["a.in"],
                "produce": ["a.mid"],
            },
            {
                "id": "f2",
                "type": "forwarder",
                "label": "第二跳",
                "subscribe": ["a.mid"],
                "produce": ["a.out"],
            },
            {"id": "sink", "type": "demo_sink", "subscribe": ["a.out"], "produce": []},
        ],
    }


def _dsl_ambiguous():
    """双转发体共指同一产出流：消除歧义场景（两者互为共生产者）。"""
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _stream("a.in"), _stream("a.mid")],
        "bodies": [
            {
                "id": "f1",
                "type": "forwarder",
                "subscribe": ["a.in"],
                "produce": ["a.mid"],
            },
            {
                "id": "f3",
                "type": "forwarder",
                "subscribe": ["a.in"],
                "produce": ["a.mid"],
            },
            {"id": "sink", "type": "demo_sink", "subscribe": ["a.mid"], "produce": []},
        ],
    }


def _dsl_direct():
    """消除等价的直连图：终点直接订阅 a.in（端口等价对照）。"""
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _stream("a.in")],
        "bodies": [
            {"id": "sink", "type": "demo_sink", "subscribe": ["a.in"], "produce": []}
        ],
    }


def _submit_three(graph):
    """向 a.in 注入三条事件（n=1/2/3，subject 各异）。"""
    for n in (1, 2, 3):
        graph.submit("a.in", "Evt", "tick", "e%d" % n, {"n": n})
    return graph


# ---- 构造态与装配（§2/§5）----


def test_wiring_and_identity(make_graph):
    """【forwarder｜用例｜合｜R-F03-081】双跳链装配：纯转发四要素与真实接线。"""
    graph = make_graph(dsl=_dsl_chain())
    f1 = graph.body("f1")
    f2 = graph.body("f2")
    sink = graph.body("sink")
    assert isinstance(f1, ForwardBody) and isinstance(f2, ForwardBody)
    # 判据四要素：forward_only ∧ S=∅ ∧ 无定时 ∧ 1+1 订阅产出
    assert f1.forward_only is True
    assert f1.state == {}
    assert f1.in_stream == "a.in" and f1.out_stream == "a.mid"
    assert f1.subscribe == ["a.in"] and f1.produce == ["a.mid"]
    assert f1.out_kinds == []
    # 骨架六项（ensure_skeleton）
    assert f1.dsl_type == "forwarder"
    assert f1.dsl_role == ""
    assert f1.label == "第一跳"
    # 引擎订阅表真实接线：三流各一个订阅者
    table = graph.engine.subscription_table
    assert table["a.in"] == ["f1"]
    assert table["a.mid"] == ["f2"]
    assert table["a.out"] == ["sink"]
    assert table["ctl"] == ["sys.timer.control"]
    # 引擎体内注册：f1/f2 与 sink 都在 body_table
    assert set(graph.engine.body_table) >= {"f1", "f2", "sink", "sys.timer.control"}


def test_envelope_rebuild_preserves_fields(make_graph):
    """【forwarder｜用例｜正｜R-F01-071】信封重建：语义字段全保持，id 新生成。"""
    from engine.envelope import new_event

    graph = make_graph(dsl=_dsl_chain())
    event = new_event(
        "Evt", "tick", "subj.x", {"n": 4}, {"tag": "m1"}, ts=2.0
    )
    assert graph.engine.submit("a.in", event) is True
    graph.run(1)
    records = graph.trace_events(kind="tick", stream="a.mid")
    assert len(records) == 1
    envelope = records[0]["envelope"]
    # 转发保持：cat/kind/subject/payload/meta/ts（sdk/forwarder.py 逐参透传）
    assert envelope["cat"] == "Evt"
    assert envelope["kind"] == "tick"
    assert envelope["subject"] == "subj.x"
    assert envelope["payload"] == {"n": 4}
    assert envelope["meta"] == {"tag": "m1"}
    assert envelope["ts"] == pytest.approx(2.0)
    # 重建而非原样：id 换新，seq 由引擎重新分配
    assert envelope["id"] != event.id
    assert int(envelope["seq"]) >= 0
    # 转发体状态恒空
    assert graph.body("f1").state == {}


def test_two_hop_chain_delivers_to_sink(make_graph):
    """【forwarder｜用例｜合｜R-F01-071】双跳链跨帧传递到终点，逐流计数吻合。"""
    graph = _submit_three(make_graph(dsl=_dsl_chain()))
    graph.run(3)  # 帧1 a.in→a.mid；帧2 a.mid→a.out；帧3 a.out→sink
    assert graph.body("sink").state == {"count": 3, "sum": 6}
    # 每跳恰好转发一次：逐流 pushed 3
    assert graph.pushed("a.in") == 3
    assert graph.pushed("a.mid") == 3
    assert graph.pushed("a.out") == 3
    # 逐流无背压无丢弃
    for name in ("a.in", "a.mid", "a.out"):
        stats = graph.stream_stats(name)
        assert stats["backpressure"] == 0
        assert stats["dropped"] == 0


def test_batch_fifo_order_preserved(make_graph):
    """【forwarder｜用例｜正｜R-F01-071】同批多事件按 FIFO 顺序转发不重排。"""
    graph = _submit_three(make_graph(dsl=_dsl_chain()))
    graph.run(3)
    # a.mid 上的转发结果按引擎全局 seq 排序后 n 序列与注入序一致
    mids = graph.trace_events(kind="tick", stream="a.mid")
    assert [r["envelope"]["payload"]["n"] for r in mids] == [1, 2, 3]
    seqs = [int(r["seq"]) for r in mids]
    assert seqs == sorted(seqs)
    # a.out 上的第二跳同样保序
    outs = graph.trace_events(kind="tick", stream="a.out")
    assert [r["envelope"]["payload"]["n"] for r in outs] == [1, 2, 3]


def test_state_stays_empty_and_snapshot_bytes(make_graph):
    """【forwarder｜用例｜正｜R-F05-389】转发体状态恒空：活状态与快照字节皆 {}。"""
    graph = _submit_three(make_graph(dsl=_dsl_chain()))
    graph.run(3)
    f1 = graph.body("f1")
    f2 = graph.body("f2")
    assert f1.state == {}
    assert f2.state == {}
    # 每帧全量快照：store 里转发体分片恒为 "{}"
    assert graph.store.get("f1") == b"{}"
    assert graph.store.get("f2") == b"{}"
    # 转发不改变事件语义：终点计数与直连注入等价
    assert graph.body("sink").state == {"count": 3, "sum": 6}


def test_pure_forwarder_predicate_branches():
    """【forwarder｜用例｜正｜R-F03-052】消除判据逐支路：S≠∅/定时/out_kinds/订阅数。"""
    compiled = compile_graph(_dsl_chain())
    f1 = next(b for b in compiled.bodies if b.id == "f1")
    sink = next(b for b in compiled.bodies if b.id == "sink")
    assert _is_pure_forwarder(f1) is True
    # 非 forward_only 的普通体不入选
    assert _is_pure_forwarder(sink) is False
    # 五个否定支路各自独立破坏判据
    mutations = (
        lambda b: setattr(b, "state", {"k": 1}),  # S≠∅
        lambda b: setattr(b, "timer_specs", [{"kind": "x", "interval": 1.0}]),  # 有定时
        lambda b: setattr(b, "out_kinds", ["x"]),  # 声明产出 kind
        lambda b: b.subscribe.append("ctl"),  # 订阅数≠1
        lambda b: b.produce.append("a.out"),  # 产出数≠1
    )
    for mutate in mutations:
        fresh = compile_graph(_dsl_chain())
        body = next(b for b in fresh.bodies if b.id == "f1")
        mutate(body)
        assert _is_pure_forwarder(body) is False


def test_eliminate_at_compile_and_port_equivalence(make_graph):
    """【forwarder｜用例｜合｜R-F04-098】编译期消除：改写下游订阅、记录七键、端口等价。"""
    # 默认编译不消除：三体全保留
    plain = compile_graph(_dsl_chain())
    assert [b.id for b in plain.bodies] == ["f1", "f2", "sink"]
    assert plain.eliminations == []
    # 消除编译：双转发体移除，终点订阅原位改写到源流
    compiled = compile_graph(_dsl_chain(), eliminate_pure=True)
    assert [b.id for b in compiled.bodies] == ["sink"]
    sink = compiled.bodies[0]
    assert sink.subscribe == ["a.in"]
    assert compiled.expanded is False
    assert compiled.issues == [
        "已消除纯组织容器: f1",
        "已消除纯组织容器: f2",
    ]
    # 消除记录七键逐字段（消除顺序 f1→f2）
    assert compiled.eliminations == [
        {
            "removed": "f1",
            "in_stream": "a.in",
            "out_stream": "a.mid",
            "rewired": [{"body": "f2", "from": "a.mid", "to": "a.in"}],
            "equivalent": True,
            "reason": "S=∅ ∧ f=forward",
            "stream_cleared": True,
        },
        {
            "removed": "f2",
            "in_stream": "a.in",
            "out_stream": "a.out",
            "rewired": [{"body": "sink", "from": "a.out", "to": "a.in"}],
            "equivalent": True,
            "reason": "S=∅ ∧ f=forward",
            "stream_cleared": True,
        },
    ]
    # 端口等价（R-F04-098）：消除后的订阅面＝直连图，且链图与直连图终点行为一致
    direct = compile_graph(_dsl_direct())
    direct_sink = next(b for b in direct.bodies if b.id == "sink")
    assert sink.subscribe == direct_sink.subscribe
    chain_graph = _submit_three(make_graph(dsl=_dsl_chain()))
    chain_graph.run(3)
    direct_graph = _submit_three(make_graph(dsl=_dsl_direct()))
    direct_graph.run(3)
    assert chain_graph.body("sink").state == direct_graph.body("sink").state


def test_elimination_skips_multi_producer_ambiguity(make_graph):
    """【forwarder｜用例｜反｜R-F03-052】共指产出流不消除：运行时双份投递实证歧义。"""
    compiled = compile_graph(_dsl_ambiguous(), eliminate_pure=True)
    # 两转发体互为共生产者 → 均跳过，全保留
    assert [b.id for b in compiled.bodies] == ["f1", "f3", "sink"]
    assert compiled.eliminations == []
    assert compiled.issues == []
    # 运行时同一事件被两路转发：终点收双份（消除任一都会改变行为）
    graph = _submit_three(make_graph(dsl=_dsl_ambiguous()))
    graph.run(3)
    assert graph.pushed("a.mid") == 6
    assert graph.body("sink").state == {"count": 6, "sum": 12}


def test_config_negative_missing_streams():
    """【forwarder｜用例｜反｜R-F03-052】缺 in/out 流声明拒绝编译（类型层 [T3] 先拒）。

    两道防线：assert_types（类型层）先拒——恰 1 订阅流＋1 产出流专属文案；
    工厂层「纯转发体必须声明 in_stream/out_stream」为第二道防线（防御性重复）。
    """
    dsl = {
        "version": "v1",
        "streams": [_stream("s.neg")],
        "bodies": [{"id": "f.nope", "type": "forwarder", "label": "无流"}],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape("纯转发体 f.nope 必须恰好声明 1 个订阅流与 1 个产出流"),
    ):
        compile_graph(dsl)


def test_negative_unregistered_stream_guarded_by_typesystem():
    """【forwarder｜用例｜反｜R-F03-081】引用未声明流拒绝编译（类型层 [T2] 先拒）。

    DSL 路径下未声明流在编译层即被 [T2] 拦截；引擎装配层「统一体 %s 订阅了
    未注册的流 %s」是程序化构造场景的第二道防线（经 compile_graph 不可达）。
    """
    dsl = {
        "version": "v1",
        "streams": [_ctl_stream(), _stream("a.mid")],
        "bodies": [
            {
                "id": "f1",
                "type": "forwarder",
                "subscribe": ["ghost.in"],
                "produce": ["a.mid"],
            },
            {"id": "sink", "type": "demo_sink", "subscribe": ["a.mid"], "produce": []},
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape("统一体 f1 引用了未声明的流 ghost.in"),
    ):
        compile_graph(dsl)


def test_no_timer_registrations(make_graph):
    """【forwarder｜用例｜正｜R-F05-118】转发体零定时：无注册表项、无定时声明属性。"""
    graph = make_graph(dsl=_dsl_chain())
    f1 = graph.body("f1")
    assert getattr(f1, "timer_specs", None) is None
    assert not hasattr(f1, "timer_registrations")
    # 整图（含 sys.timer.control）定时器堆为空
    assert graph.timer_entries() == []
    # 推进数帧仍为空：转发路径不注册任何定时器
    graph.run(3)
    assert graph.timer_entries() == []


def test_determinism_double_drive(make_graph):
    """【forwarder｜用例｜合｜R-F01-071】双构建同注入：逐流计数与全状态 digest 等价。"""
    def _drive():
        graph = _submit_three(make_graph(dsl=_dsl_chain()))
        graph.run(3)
        return graph

    first = _drive()
    second = _drive()
    assert first.body("sink").state == second.body("sink").state
    for name in ("a.in", "a.mid", "a.out"):
        assert first.pushed(name) == second.pushed(name)
    assert first.digest() == second.digest()
