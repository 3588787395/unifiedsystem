# -*- coding: utf-8 -*-
"""统一体完整测试 B12 批（common 域 1/20）：composite——复合统一体。

§1 真实配置构造（禁 mock，禁 TYPE_FACTORIES 缩减）
- 实例一：DEMO_DSL clean.hotspot（config/demo_graph.py）——折叠复合体，
  children hotspot.scan（hotspot_scan）+ hotspot.score（hotspot_score），
  dispatch kinds 双规则，timers [{child: hotspot.score, kind: score.tick,
  interval: 3.6}]，经 make_graph(dsl=build_demo_dsl()) 全系统装配。
- 实例二：BUSINESS_DSL clean.hotspot（config/business_graph.py）——业务同构版
  （market.hotspot_scan/market.hotspot_score），full_graph 驱动。
- 自建 DSL（本模块 _dsl_* 构造器，走真实 compile_graph＋TYPE_FACTORIES）：
  unmatched 双 kind 流／subjects 分派＋嵌套复合／children=off 叶子／删子体余者。
- 负例直接 compile_graph，断言 ConfigError 原文案（re.escape）。

§2 全系统上下文：make_graph(dsl=…) 走 backtest.runner.build_system——真实
Engine＋EventBus＋StateStore＋TraceRecorder＋BacktestClock＋TimerHeap，
每测试独立装配。折叠态子体不进 engine.body_table（引擎只见父体），
子体活状态＝父体 state["children"][id]。

§5 自由功能（折叠容器机制全集）
构造态（订阅/产出并集、filters、dispatch 归一、folded 标志、timers 代理表）；
kinds/subjects 路由与首条命中；unmatched 计数；同批多事件状态累积；
定时代理（注册挂父名 kind "<child>::<kind>"，到时经 _route_timer 派子体）；
嵌套复合（父 fn→子 fn 链式递归）；local_state 顶层合并；routes()/recent_routes()/
stats()/child_view()/snapshot_parts()；expand=True 拍平（父消失、timer_specs
拆给子体、issues）；children=off 零成本叶子；删任一子体余者编译运行；
四类 ConfigError 负例；双构建 digest 等价。

§7 r_specific 覆盖（62 条全文见 task4/b12-r-digest.md；数据层断言＋处置声明）
- 数据层已测：R-F03-081（引擎只见父体）、R-F01-112/113（父 fn 路由/dispatch 表）、
  R-F05-115/116（折叠态语义）、R-F05-147/148/149（子体调用内聚/批内累积/逐事件）、
  R-F05-117/191（子体快照独立存取）、R-F05-118（定时器侧只见 body_id）、
  R-F02-122（代理 kind 前缀）、R-F05-017/R-F06-070（expand 拍平＝提升）、
  R-F03-083/084（展开编译）、R-F05-196（删子体余者运行）、R-F08-041/054
  （children=off 叶子零成本）、R-F07-048（嵌套复合）。
- 设计如此（实现保证，不另立用例）：R-F05-389（折叠态父禁直读子体 state——
  父仅经 _dispatch_fn 调 child.fn，无旁路）；R-F05-360（展开态父体已消除，
  无从代调子体）。
- UI-R（渲染层责任；本批以数据层形状代测）：R-F01-107/127/224、R-F06-064/065
  （折叠卡片/子体数/标签展示——child_view/snapshot_parts/routes 形状）；
  R-F01-213（6 子提升阈值——提升机制与 expand 同构，见 expand 案）；
  内部子体不画连线（父内 children 声明，非顶层 body，见装配案）。
"""

from __future__ import annotations

import re

import pytest

from config.demo_graph import build_demo_dsl
from config.graph import ConfigError, compile_graph
from sdk.composite import CompositeBody

# ---- 自建 DSL 构造器（§1）----


def _stream(name, schema, semantics="Snapshot", capacity=64):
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


def _dsl_unmatched():
    """双 kind 流：a.x 命中 dispatch，a.y 落 unmatched。"""
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("mix", ["a.x", "a.y"]),
            _stream("mid", ["demo.delta"], semantics="Delta"),
        ],
        "bodies": [
            {
                "id": "grp",
                "type": "composite",
                "label": "混合路由",
                "role": "container",
                "children": [
                    {
                        "id": "c.scan",
                        "type": "hotspot_scan",
                        "label": "扫描子体",
                        "subscribe": ["mix"],
                        "produce": ["mid"],
                    }
                ],
                "dispatch": [{"child": "c.scan", "kinds": ["a.x"]}],
            }
        ],
    }


def _dsl_nested():
    """嵌套复合＋subjects 分派：sec.alpha 走 inner，其余 b.evt 走 outer.leaf。"""
    return {
        "version": "v1",
        "streams": [
            _ctl_stream(),
            _stream("in2", ["b.evt"]),
            _stream("mid2", ["demo.delta"], semantics="Delta"),
        ],
        "bodies": [
            {
                "id": "outer",
                "type": "composite",
                "label": "外层容器",
                "role": "container",
                "local_state": {"tier": "outer", "note": "顶层合并"},
                "children": [
                    {
                        "id": "inner",
                        "type": "composite",
                        "label": "内层容器",
                        "role": "container",
                        "local_state": {"tier": "inner"},
                        "children": [
                            {
                                "id": "inner.leaf",
                                "type": "hotspot_scan",
                                "subscribe": ["in2"],
                                "produce": ["mid2"],
                            }
                        ],
                        "dispatch": [{"child": "inner.leaf", "kinds": ["b.evt"]}],
                    },
                    {
                        "id": "outer.leaf",
                        "type": "hotspot_scan",
                        "subscribe": ["in2"],
                        "produce": ["mid2"],
                    },
                ],
                "dispatch": [
                    {"child": "inner", "subjects": ["sec.alpha"]},
                    {"child": "outer.leaf", "kinds": ["b.evt"]},
                ],
            }
        ],
    }


def _dsl_children_off():
    """children=off：children 声明被生效键剔除，编译产零成本叶子。"""
    return {
        "version": "v1",
        "streams": [_ctl_stream(), _stream("s.in", ["s.k"])],
        "bodies": [
            {
                "id": "grp.off",
                "type": "composite",
                "label": "关闭复合",
                "role": "container",
                "modules": {"children": False},
                "children": [
                    {
                        "id": "ghost",
                        "type": "hotspot_scan",
                        "subscribe": ["s.in"],
                        "produce": [],
                    }
                ],
            }
        ],
    }


def _dsl_scan_only():
    """删除 hotspot.score 子体后的 DEMO 图（R-F05-196）。"""
    dsl = build_demo_dsl()
    node = next(n for n in dsl["bodies"] if n["id"] == "clean.hotspot")
    node["children"] = [c for c in node["children"] if c["id"] != "hotspot.score"]
    node["dispatch"] = [r for r in node["dispatch"] if r["child"] != "hotspot.score"]
    node.pop("timers")
    return dsl


# ---- 构造态与装配（§2/§5）----


def test_dsl_instance_and_wiring(make_graph):
    """【composite｜用例｜合｜R-F03-081】DEMO 实例装配：引擎只见父体，子体并集订阅。"""
    graph = make_graph(dsl=build_demo_dsl())
    body = graph.body("clean.hotspot")
    assert isinstance(body, CompositeBody)
    # 折叠态四要素：folded/children/dispatch 归一/timers 代理注册
    assert body.folded is True
    assert body.child_ids == ["hotspot.scan", "hotspot.score"]
    assert body.dispatch == [
        {"child": "hotspot.scan", "kinds": ["demo.in"], "subjects": None},
        {"child": "hotspot.score", "kinds": ["demo.delta"], "subjects": None},
    ]
    assert body.timer_registrations() == [
        {
            "body_id": "clean.hotspot",
            "kind": "hotspot.score::score.tick",
            "interval": 3.6,
            "end_time": None,
        }
    ]
    # 订阅/产出＝子体并集；折叠态带定时器追加 timer.ticks（R-F02-122 代理前缀）
    assert body.subscribe == ["demo.in", "demo.delta", "timer.ticks"]
    assert body.produce == ["demo.delta"]
    assert body.filters == {"timer.ticks": {"subject": ["clean.hotspot"]}}
    # 骨架六项（ensure_skeleton）
    assert body.dsl_type == "composite"
    assert body.dsl_role == "container"
    assert body.out_kinds == []
    # 初始状态：children 段＋routed/unmatched（无 local_state）
    assert body.state == {
        "children": {"hotspot.scan": {"scanned": 0}, "hotspot.score": {"scored": 0}},
        "routed": 0,
        "unmatched": 0,
    }
    # 引擎只见父体（R-F03-081）：子体不进 body_table/订阅表
    assert "hotspot.scan" not in graph.engine.body_table
    assert "hotspot.score" not in graph.engine.body_table
    table = graph.engine.subscription_table
    assert "clean.hotspot" in table["demo.in"]
    assert "clean.hotspot" in table["demo.delta"]
    assert "clean.hotspot" in table["timer.ticks"]
    assert all(
        "hotspot.scan" not in ids and "hotspot.score" not in ids
        for ids in table.values()
    )
    # 定时器侧只见 body_id（R-F05-118）
    entry = next(e for e in graph.timer_entries() if e["body"] == "clean.hotspot")
    assert entry["kind"] == "hotspot.score::score.tick"
    assert entry["interval"] == pytest.approx(3.6)
    assert entry["next"] == pytest.approx(3.6)


def test_dispatch_by_kind_and_route_observability(make_graph):
    """【composite｜用例｜正｜R-F01-113】dispatch kinds 命中：事件路由进子体并留观测。"""
    graph = make_graph(dsl=build_demo_dsl())
    graph.submit("demo.in", "Evt", "demo.in", "eq.A", {"n": 3, "subject": "eq.A"})
    graph.run(1)  # 单帧：只投递 demo.in，子体产出尚未回灌
    body = graph.body("clean.hotspot")
    # 子体活状态＝父 state["children"][id]（R-F05-115）
    assert body.state["children"]["hotspot.scan"] == {"scanned": 1}
    assert body.state["children"]["hotspot.score"] == {"scored": 0}
    assert body.state["routed"] == 1
    assert body.state["unmatched"] == 0
    # 路由观测：汇总与最近记录（R-F01-109）
    assert body.routes() == [
        {"parent": "clean.hotspot", "child": "hotspot.scan", "kind": "demo.in", "count": 1}
    ]
    assert body.recent_routes() == [
        {"parent": "clean.hotspot", "child": "hotspot.scan", "kind": "demo.in"}
    ]
    # 子体产出经父产出流投出（demo.delta），HotspotScan 口径逐字段
    assert graph.payloads("demo.delta") == [
        {"op": "put", "id": "eq.A", "record": {"score": 3}}
    ]
    assert graph.pushed("demo.delta") == 1
    # 单帧后产出事件仍在流内排队（下一帧才投递）
    records = graph.trace_events(kind="demo.delta")
    assert len(records) == 1
    assert records[0]["status"] == "queued"


def test_child_output_chained_within_composite(make_graph):
    """【composite｜用例｜合｜R-F01-112】子体产出回灌父体再派兄弟子体（两帧真链）。"""
    graph = make_graph(dsl=build_demo_dsl())
    graph.submit("demo.in", "Evt", "demo.in", "eq.A", {"n": 3, "subject": "eq.A"})
    graph.run(2)  # 帧2：demo.delta 回灌 → dispatch 派 hotspot.score
    body = graph.body("clean.hotspot")
    assert body.state["children"]["hotspot.scan"] == {"scanned": 1}
    assert body.state["children"]["hotspot.score"] == {"scored": 1}
    assert body.state["routed"] == 2
    assert body.state["unmatched"] == 0
    # routes 按 (child, kind) 排序；recent 按发生序
    assert body.routes() == [
        {"parent": "clean.hotspot", "child": "hotspot.scan", "kind": "demo.in", "count": 1},
        {"parent": "clean.hotspot", "child": "hotspot.score", "kind": "demo.delta", "count": 1},
    ]
    assert body.recent_routes() == [
        {"parent": "clean.hotspot", "child": "hotspot.scan", "kind": "demo.in"},
        {"parent": "clean.hotspot", "child": "hotspot.score", "kind": "demo.delta"},
    ]


def test_same_batch_multiple_calls_accumulate(make_graph):
    """【composite｜用例｜正｜R-F05-148】同批多事件逐个调子体，子体状态批内累积。"""
    graph = make_graph(dsl=build_demo_dsl())
    for n in (1, 2, 3):
        graph.submit(
            "demo.in", "Evt", "demo.in", "eq.%d" % n, {"n": n, "subject": "eq.%d" % n}
        )
    graph.run(2)  # 帧1：三事件一批逐个路由；帧2：三条 delta 回灌
    body = graph.body("clean.hotspot")
    assert body.state["children"]["hotspot.scan"] == {"scanned": 3}
    assert body.state["children"]["hotspot.score"] == {"scored": 3}
    assert body.state["routed"] == 6
    assert body.state["unmatched"] == 0
    # 批内三次路由同键合并计数
    assert body.routes() == [
        {"parent": "clean.hotspot", "child": "hotspot.scan", "kind": "demo.in", "count": 3},
        {"parent": "clean.hotspot", "child": "hotspot.score", "kind": "demo.delta", "count": 3},
    ]
    assert graph.pushed("demo.delta") == 3


def test_unmatched_events_counted(make_graph):
    """【composite｜用例｜正｜R-F05-149】dispatch 不匹配的事件落 unmatched，不进子体。"""
    graph = make_graph(dsl=_dsl_unmatched())
    graph.submit("mix", "Evt", "a.x", "e1", {"n": 7, "subject": "e1"})
    graph.submit("mix", "Evt", "a.y", "e2", {"n": 9, "subject": "e2"})
    graph.run(2)
    body = graph.body("grp")
    assert isinstance(body, CompositeBody)
    assert body.state["children"]["c.scan"] == {"scanned": 1}
    assert body.state["routed"] == 1
    assert body.state["unmatched"] == 1
    # 只有 a.x 留下路由记录；a.y 未触子体
    assert body.routes() == [
        {"parent": "grp", "child": "c.scan", "kind": "a.x", "count": 1}
    ]
    assert [r["kind"] for r in body.recent_routes()] == ["a.x"]
    # 两事件都真实投递到父体（processed），a.y 只是不匹配 dispatch
    assert len(graph.trace_events(kind="a.x", status="processed")) == 1
    assert len(graph.trace_events(kind="a.y", status="processed")) == 1


def test_nested_composite_and_subject_dispatch(make_graph):
    """【composite｜用例｜合｜R-F07-048】嵌套复合：父 fn→内层父 fn→叶子，subjects 分派。"""
    graph = make_graph(dsl=_dsl_nested())
    graph.submit("in2", "Evt", "b.evt", "sec.alpha", {"n": 5, "subject": "sec.alpha"})
    graph.submit("in2", "Evt", "b.evt", "sec.beta", {"n": 6, "subject": "sec.beta"})
    graph.run(1)
    body = graph.body("outer")
    assert isinstance(body, CompositeBody)
    # sec.alpha → inner（首条 subjects 规则）→ 内层再派 inner.leaf
    # sec.beta → 首条 subject 不中 → 次条 kinds 命中 → outer.leaf
    assert body.state["children"]["inner"]["children"]["inner.leaf"] == {"scanned": 1}
    assert body.state["children"]["outer.leaf"] == {"scanned": 1}
    assert body.state["routed"] == 2
    assert body.state["unmatched"] == 0
    # 两级路由观测各自记录
    assert body.routes() == [
        {"parent": "outer", "child": "inner", "kind": "b.evt", "count": 1},
        {"parent": "outer", "child": "outer.leaf", "kind": "b.evt", "count": 1},
    ]
    inner = body.child_table["inner"]
    assert isinstance(inner, CompositeBody)
    assert inner.routes() == [
        {"parent": "inner", "child": "inner.leaf", "kind": "b.evt", "count": 1}
    ]
    # 内层 unmatched/unrouted 独立记账：beta 不进内层
    assert body.state["children"]["inner"]["routed"] == 1
    assert body.state["children"]["inner"]["unmatched"] == 0
    # 双叶子各出一条 delta（mid2 无订阅者，产出后排队）
    assert graph.pushed("mid2") == 2


def test_local_state_merge_and_stats_and_child_view(make_graph):
    """【composite｜用例｜正｜R-F05-115】local_state 顶层合并＋stats/child_view 只读摘要。"""
    graph = make_graph(dsl=_dsl_nested())
    graph.submit("in2", "Evt", "b.evt", "sec.alpha", {"n": 5, "subject": "sec.alpha"})
    graph.run(1)
    body = graph.body("outer")
    # local_state 并入父 state 顶层（不进 children 段）
    assert body.state["tier"] == "outer"
    assert body.state["note"] == "顶层合并"
    assert body.state["children"]["inner"]["tier"] == "inner"
    # stats：routed/unmatched＋各子体当前状态快照（内层含孙代）
    stats = body.stats()
    assert stats["routed"] == 1
    assert stats["unmatched"] == 0
    assert stats["children"]["inner"] == {
        "children": {"inner.leaf": {"scanned": 1}},
        "routed": 1,
        "unmatched": 0,
        "tier": "inner",
    }
    assert stats["children"]["outer.leaf"] == {"scanned": 0}
    # child_view：id/标签/订阅/产出/state 字节（UI-R 数据层形状）
    rows = {r["id"]: r for r in body.child_view()}
    assert set(rows) == {"inner", "outer.leaf"}
    assert rows["inner"]["label"] == "内层容器"
    assert rows["inner"]["subscribe"] == ["in2"]
    assert rows["inner"]["produce"] == ["mid2"]
    assert rows["outer.leaf"]["state_bytes"] > 0


def test_snapshot_parts_tree(make_graph):
    """【composite｜用例｜正｜R-F05-117】快照分片：父与各子体独立字节，多层递归互不覆盖。"""
    graph = make_graph(dsl=_dsl_nested())
    graph.submit("in2", "Evt", "b.evt", "sec.alpha", {"n": 5, "subject": "sec.alpha"})
    graph.run(1)
    body = graph.body("outer")
    parts = body.snapshot_parts(body.state)
    assert set(parts) == {"outer", "inner", "inner.leaf", "outer.leaf"}
    assert all(isinstance(v, (bytes, bytearray)) for v in parts.values())
    # 父分片＝父整体状态序列化；子分片＝各自活状态（含内层容器自身段）
    assert parts["outer"] == body.serialize(body.state)
    inner_state = body.state["children"]["inner"]
    assert parts["inner"] == body.child_table["inner"].serialize(inner_state)
    assert parts["inner.leaf"] == body.child_table["inner"].child_table["inner.leaf"].serialize(
        inner_state["children"]["inner.leaf"]
    )
    # run 逐帧全量快照后 StateStore 逐片落库（分片 id 可读回）
    assert set(graph.store.ids()) >= {"outer", "inner", "inner.leaf", "outer.leaf"}
    assert graph.store.get("inner.leaf") is not None


def test_timer_proxied_to_child(make_graph):
    """【composite｜用例｜合｜R-F02-122】定时代理：到时事件经 _route_timer 派子体，filters 隔离他体 tick。"""
    graph = make_graph(dsl=build_demo_dsl())
    graph.run(4)  # 4 帧＝4.8s ≥ 3.6s：score.tick 触发一次（下次 7.2s）
    body = graph.body("clean.hotspot")
    # 代理路由命中打分子体（HotspotScore 对任何事件 scored+1），扫描子体零扰动
    assert body.state["children"]["hotspot.score"] == {"scored": 1}
    assert body.state["children"]["hotspot.scan"] == {"scanned": 0}
    assert body.state["routed"] == 1
    # clock.heartbeat 的 tick 被 filters 拦在父体之前（否则会进 unmatched）
    assert body.state["unmatched"] == 0
    # 路由记录以事件 kind（timer.tick）记在代理子体名下
    assert body.routes() == [
        {
            "parent": "clean.hotspot",
            "child": "hotspot.score",
            "kind": "timer.tick",
            "count": 1,
        }
    ]
    # 续订后的下一次时刻
    entry = next(e for e in graph.timer_entries() if e["body"] == "clean.hotspot")
    assert entry["next"] == pytest.approx(7.2)
    # 引擎侧到时事件真实存在且 subject=父体（filters 放行的证据）
    ticks = [
        r
        for r in graph.trace_events(kind="timer.tick")
        if r["envelope"]["subject"] == "clean.hotspot"
    ]
    assert len(ticks) == 1
    assert ticks[0]["envelope"]["payload"]["kind"] == "hotspot.score::score.tick"


def test_expand_flattens_children():
    """【composite｜用例｜合｜R-F03-083】expand=True 拍平：父消失、子体提升、定时拆给子体。"""
    compiled = compile_graph(build_demo_dsl(), expand=True)
    ids = [b.id for b in compiled.bodies]
    assert "clean.hotspot" not in ids  # 父容器消除（R-F05-017 提升）
    assert "hotspot.scan" in ids
    assert "hotspot.score" in ids
    assert compiled.expanded is True
    assert "已展开复合统一体: clean.hotspot" in compiled.issues
    scan = next(b for b in compiled.bodies if b.id == "hotspot.scan")
    score = next(b for b in compiled.bodies if b.id == "hotspot.score")
    # 提升后的子体自带订阅/产出（原折叠声明落到顶层）
    assert scan.subscribe == ["demo.in"]
    assert scan.produce == ["demo.delta"]
    assert score.subscribe == ["demo.delta"]
    assert score.produce == []
    # 父 timers 拆给指定子体 timer_specs（child 键消解）
    assert score.timer_specs == [
        {"kind": "score.tick", "interval": 3.6, "end_time": None}
    ]
    # 对照：默认编译不拍平，父体保留为 CompositeBody
    folded = compile_graph(build_demo_dsl())
    assert any(b.id == "clean.hotspot" for b in folded.bodies)
    assert folded.expanded is False
    assert "已展开复合统一体: clean.hotspot" not in folded.issues


def test_child_deletion_leaves_rest_runnable(make_graph):
    """【composite｜用例｜合｜R-F05-196】删除任一子体（含其 dispatch/定时声明）余者照常编译运行。"""
    graph = make_graph(dsl=_dsl_scan_only())
    body = graph.body("clean.hotspot")
    assert isinstance(body, CompositeBody)
    assert body.child_ids == ["hotspot.scan"]
    # 定时随子体一并删除：不再订阅 timer.ticks，也无流契约过滤
    assert body.subscribe == ["demo.in"]
    assert "timer.ticks" not in body.filters
    graph.submit("demo.in", "Evt", "demo.in", "eq.A", {"n": 3, "subject": "eq.A"})
    graph.run(2)
    assert body.state["children"]["hotspot.scan"] == {"scanned": 1}
    # 父体已不订阅 demo.delta（并集随子体删除收缩）：只有 demo.in 一条路由
    assert body.state["routed"] == 1
    assert body.state["unmatched"] == 0
    assert graph.pushed("demo.delta") == 1
    # 下游兄弟链不受影响：物化器照常消费 demo.delta
    assert graph.pushed("demo.snapshot") == 1


def test_children_off_zero_cost_leaf(make_graph):
    """【composite｜用例｜合｜R-F08-041】children=off：children 声明剔除，编译产零成本叶子。"""
    graph = make_graph(dsl=_dsl_children_off())
    body = graph.body("grp.off")
    # 不是 CompositeBody：无子体、无订阅产出、状态无子体引用
    assert not isinstance(body, CompositeBody)
    assert body.dsl_type == "composite"  # 来源镜像保留
    assert body.dsl_role == "container"
    assert body.label == "关闭复合"
    assert body.subscribe == []
    assert body.produce == []
    assert body.state == {}
    assert body.out_kinds == []
    graph.run(3)
    assert body.state == {}  # fn 恒空转，状态原样
    assert graph.pushed("s.in") == 0  # 子体声明（含订阅）一并不装配
    # 双构建 digest 等价（零成本确定性）
    other = make_graph(dsl=_dsl_children_off())
    other.run(3)
    assert graph.digest() == other.digest()


# ---- 配置负例（§5 禁断言降级，ConfigError 原文案）----


def test_config_negative_missing_children():
    """【composite｜用例｜反｜R-F05-386】composite 缺 children 声明拒绝编译。

    两道防线：assert_types（类型层）先拒——[T3] 非空 children 专属文案；
    工厂层「复合统一体必须声明 children」为第二道防线（类型层放行的路径
    不可达，防御性重复）。
    """
    dsl = {
        "version": "v1",
        "streams": [_stream("s.neg", ["s.k"])],
        "bodies": [{"id": "grp", "type": "composite", "label": "无子体"}],
    }
    with pytest.raises(
        ConfigError, match=re.escape("复合统一体 grp 必须声明非空 children")
    ):
        compile_graph(dsl)


def test_config_negative_dispatch_rule_missing_child():
    """【composite｜用例｜反｜R-F01-113】dispatch 规则缺 child 字段拒绝编译。"""
    dsl = {
        "version": "v1",
        "streams": [],
        "bodies": [
            {
                "id": "grp",
                "type": "composite",
                "children": [
                    {"id": "a.leaf", "type": "hotspot_scan", "subscribe": [], "produce": []}
                ],
                "dispatch": [{"kinds": ["demo.in"]}],
            }
        ],
    }
    with pytest.raises(ConfigError, match=re.escape("dispatch 规则必须含 child")):
        compile_graph(dsl)


def test_config_negative_dispatch_unknown_child():
    """【composite｜用例｜反｜R-F01-113】dispatch 指向不存在的子体拒绝编译。

    类型层 [T3] 先拒（dispatch 指向不存在子体的专属文案）；工厂层
    「dispatch 指向不存在的子体」为第二道防线。
    """
    dsl = {
        "version": "v1",
        "streams": [_stream("s.neg", ["s.k"])],
        "bodies": [
            {
                "id": "grp",
                "type": "composite",
                "children": [
                    {"id": "a.leaf", "type": "hotspot_scan", "subscribe": [], "produce": []}
                ],
                "dispatch": [{"child": "nope", "kinds": ["demo.in"]}],
            }
        ],
    }
    with pytest.raises(
        ConfigError,
        match=re.escape("复合统一体 grp 的 dispatch 指向不存在的子体 nope"),
    ):
        compile_graph(dsl)


def test_config_negative_duplicate_child_id():
    """【composite｜用例｜反｜R-F05-386】子体 id 重复拒绝编译。

    类型层 [T2] 先拒（全树统一体 id 唯一）；工厂层「复合统一体子体 id 重复」
    为第二道防线。
    """
    dsl = {
        "version": "v1",
        "streams": [_stream("s.neg", ["s.k"])],
        "bodies": [
            {
                "id": "grp",
                "type": "composite",
                "children": [
                    {"id": "a.leaf", "type": "hotspot_scan", "subscribe": [], "produce": []},
                    {"id": "a.leaf", "type": "hotspot_score", "subscribe": [], "produce": []},
                ],
                "dispatch": [{"child": "a.leaf"}],
            }
        ],
    }
    with pytest.raises(ConfigError, match=re.escape("统一体 id 重复: a.leaf")):
        compile_graph(dsl)


# ---- 全图合成与确定性（§2/§5）----


def test_business_instance_full_graph(make_graph):
    """【composite｜用例｜合｜R-F01-113】BUSINESS 实例全图：业务子体路由＋定时代理＋第二源重算。"""
    graph = make_graph()  # full_graph：BUSINESS_DSL seed=7
    body = graph.body("clean.hotspot")
    assert isinstance(body, CompositeBody)
    assert body.child_ids == ["market.hotspot_scan", "market.hotspot_score"]
    assert body.dispatch == [
        {
            "child": "market.hotspot_scan",
            "kinds": ["market.bar.clean"],
            "subjects": None,
        },
        {
            "child": "market.hotspot_score",
            "kinds": ["field.update.delta"],
            "subjects": None,
        },
    ]
    assert body.subscribe == [
        "market.bar.clean",
        "field.update.delta",
        "timer.ticks",
    ]
    assert body.produce == ["field.update.delta", "field.update"]
    assert body.filters == {"timer.ticks": {"subject": ["clean.hotspot"]}}
    assert body.state["children"] == {
        "market.hotspot_scan": {"scanned": 0, "hot": {}},
        "market.hotspot_score": {"scored": 0, "last": {}},
    }
    graph.run(13)  # 15.6s：score.tick（3.6s 周期）至少 3 次有余量
    stats = body.stats()
    # 第二源一：已投递的 market.bar.clean（引擎 trace 终态 processed）
    cleans = graph.trace_events(
        kind="market.bar.clean", stream="market.bar.clean", status="processed"
    )
    assert len(cleans) > 0
    # 扫描体跳过 open<=0 的棒；hot 表按 open>0 逐条第二源重算（business.py 公式）
    expected_scanned = 0
    expected_hot = {}
    for record in cleans:
        payload = record["envelope"]["payload"]
        open_price = float(payload.get("open") or 0.0)
        if open_price <= 0:
            continue
        expected_scanned += 1
        entity = str(payload.get("id") or record["envelope"]["subject"])
        close = float(payload.get("close") or 0.0)
        volume = float(payload.get("volume") or 0.0)
        score = round(
            abs(close - open_price) / open_price * 100.0 + volume / 5000.0, 4
        )
        expected_hot[entity] = score
    scan_state = stats["children"]["market.hotspot_scan"]
    assert scan_state["scanned"] == expected_scanned
    assert scan_state["hot"] == pytest.approx(expected_hot)
    # 第二源二：扫描体独占生产 field.update.delta，复合体独占订阅 → scored＝已投递 delta 数
    produced = graph.events_of_body("market.hotspot_scan", "field.update.delta")
    assert len(produced) == expected_scanned
    delivered = graph.trace_events(
        kind="field.update.delta", status="processed"
    )
    assert stats["children"]["market.hotspot_score"]["scored"] == len(delivered)
    # 第二源三：定时代理到时事件（引擎侧实数），routed＝clean＋delta＋tick
    ticks = [
        r
        for r in graph.trace_events(kind="timer.tick")
        if r["envelope"]["subject"] == "clean.hotspot"
    ]
    assert len(ticks) >= 3
    assert stats["routed"] == len(cleans) + len(delivered) + len(ticks)
    assert stats["unmatched"] == 0
    # 打分子体 last＝最后一条已投递 delta 的实体口径（payload.id）
    if delivered:
        last_payload = delivered[-1]["envelope"]["payload"]
        score_state = stats["children"]["market.hotspot_score"]
        assert score_state["last"]["id"] == last_payload["id"]


def _drive_demo(make_graph):
    """双构建确定性驱动：固定注入（DEMO 状态不存事件 uuid id）。"""
    graph = make_graph(dsl=build_demo_dsl())
    graph.submit("demo.in", "Evt", "demo.in", "eq.A", {"n": 3, "subject": "eq.A"})
    graph.submit("demo.in", "Evt", "demo.in", "eq.B", {"n": 1, "subject": "eq.B"})
    graph.run(5)  # 6.0s：score.tick（3.6s）恰好一次，下次 7.2s
    return graph


def test_downstream_propagation_and_determinism(make_graph):
    """【composite｜用例｜合｜R-F01-112】子体产出驱动全图下游＋双构建 digest 等价。"""
    graph = _drive_demo(make_graph)
    body = graph.body("clean.hotspot")
    # 复合体内部：2 条扫描；2 条回灌＋1 次定时代理（HotspotScore 计所有事件）
    assert body.state["children"]["hotspot.scan"] == {"scanned": 2}
    assert body.state["children"]["hotspot.score"] == {"scored": 3}
    assert body.state["routed"] == 5
    assert body.state["unmatched"] == 0
    # 复合体与兄弟订阅者共存：demo.mapper 同流各取所需
    assert graph.body("demo.mapper").state == {"processed": 2}
    assert graph.body("demo.sink").state == {"count": 2, "sum": 6}
    # 下游真链：物化器按批出快照（两 delta 同帧一批 → 1 条快照事件），
    # 阈值体只放行 score≥2（eq.A 一条）
    assert graph.pushed("demo.delta") == 2
    assert graph.pushed("demo.snapshot") == 1
    assert graph.pushed("pool.command") == 1
    assert graph.body("signal.threshold").state == {"signals": 1}
    # 双构建 digest 等价（同注入同帧数）
    other = _drive_demo(make_graph)
    assert graph.digest() == other.digest()
