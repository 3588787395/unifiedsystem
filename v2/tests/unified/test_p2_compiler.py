"""P2：Compiler 严格语义（嵌套/折叠/展开/纯组织消除全维等价/层容量/确定性 plan_hash）。"""
from __future__ import annotations

import pytest

from v2.core.compiler import CompileError, compile_plan

STREAMS = {
    "in": {"schema": "Tick", "payloadSemantics": "snapshot", "version": "1.0.0",
           "partitionKey": "symbol", "backpressure": "block"},
    "out": {"schema": "Result", "payloadSemantics": "snapshot", "version": "1.0.0",
            "partitionKey": "symbol", "backpressure": "block"},
}

SUB = {"stream": "in", "filter": {"kind": "Tick"}, "backpressure": "block"}


def _child(cid="child.a", *, sub=None, produce=None, timer=None, children=None, fn="c.fn"):
    body = {"id": cid, "fn": fn, "ui": {"title": True}}
    if sub is not None:
        body["subscribe"] = sub
    if produce is not None:
        body["produce"] = produce
    if timer is not None:
        body["timer"] = timer
    if children is not None:
        body["children"] = children
    return body


def _pure_parent(forward_map, children, *, sub=None, extra=None):
    body = {"id": "group.root", "container": {"pure": True},
            "subscribe": sub if sub is not None else [SUB],
            "forward_map": forward_map, "children": children, "ui": {"title": True}}
    if extra:
        body.update(extra)
    return body


def test_pure_container_eliminated_with_explicit_full_contract_map():
    child = _child(sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    plan = compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]), streams=STREAMS)
    assert [u["id"] for u in plan.units] == ["child.a"]
    assert plan.units[0]["parent"] is None, "消除后子体提升为顶层执行单元"
    row = next(h for h in plan.hierarchy if h["id"] == "group.root")
    assert row["eliminated"] is True and row["children"] == ["child.a"]
    elim = plan.eliminations[0]
    assert elim["equivalent"] is True and elim["port_map"][0]["to_child"] == "child.a"
    assert elim["children_promoted"] == ["child.a"]
    assert plan.port_maps[0]["container"] == "group.root"
    # 消除后订阅表只剩子体的等价订阅
    assert [(s["body_id"], s["stream"], s["filter"], s["backpressure"]) for s in plan.subscriptions] == [
        ("child.a", "in", {"kind": "Tick"}, "block")
    ]


def test_pure_container_without_forward_map_rejected_not_silently_retained():
    child = _child(sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    parent = {"id": "group.root", "container": {"pure": True}, "subscribe": [SUB],
              "children": [child], "ui": {"title": True}}
    with pytest.raises(CompileError) as ei:
        compile_plan(parent, streams=STREAMS)
    assert ei.value.code == "CMP-PURE-01"
    assert "forward_map" in str(ei.value)


def test_pure_container_filter_or_backpressure_difference_rejected():
    # 子体过滤条件不同：不等价，必须拒绝
    child = _child(sub=[{"stream": "in", "filter": {"kind": "Other"}, "backpressure": "block"}],
                   produce=[{"stream": "out", "payload": "snapshot"}])
    with pytest.raises(CompileError) as ei:
        compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]), streams=STREAMS)
    assert ei.value.code == "CMP-PURE-01" and "不等价" in str(ei.value)

    # 子体背压不同：不等价，必须拒绝
    child2 = _child(sub=[{"stream": "in", "filter": {"kind": "Tick"}, "backpressure": "drop"}],
                    produce=[{"stream": "out", "payload": "snapshot"}])
    with pytest.raises(CompileError) as ei:
        compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child2]), streams=STREAMS)
    assert ei.value.code == "CMP-PURE-01" and "不等价" in str(ei.value)


def test_pure_container_uncovered_parent_subscription_rejected():
    child = _child(sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    parent = _pure_parent([{"from": "in", "to_child": "child.a"}], [child],
                          sub=[SUB, {"stream": "out", "backpressure": "block"}])
    with pytest.raises(CompileError) as ei:
        compile_plan(parent, streams=STREAMS)
    assert ei.value.code == "CMP-PURE-01" and "未被 forward_map 覆盖" in str(ei.value)


def test_pure_container_with_state_timer_or_produce_rejected():
    child = _child(sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    base = _pure_parent([{"from": "in", "to_child": "child.a"}], [child])
    for extra in (
        {"state": {"schema": "S", "version": "1.0.0"}},
        {"timer": [{"kind": "t", "interval": 1, "end_time": "inf"}]},
        {"produce": [{"stream": "out", "payload": "snapshot"}]},
    ):
        bad = dict(base); bad.update(extra)
        with pytest.raises(CompileError) as ei:
            compile_plan(bad, streams=STREAMS)
        assert ei.value.code == "CMP-PURE-02"


def test_forward_map_to_unsubscribed_child_rejected():
    child = _child(sub=[], produce=[{"stream": "out", "payload": "snapshot"}])
    with pytest.raises(CompileError) as ei:
        compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]), streams=STREAMS)
    assert ei.value.code in ("CMP-PURE-01", "CMP-PURE-02")


def test_folded_child_is_in_parent_c_slot_while_expanded_child_is_unit():
    folded = _child("child.folded", produce=[{"stream": "out", "payload": "snapshot"}])
    expanded = _child("child.expanded", sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}],
                      timer=[{"kind": "tick", "interval": 2, "end_time": "inf"}])
    parent = {"id": "parent.root", "fn": "p.fn", "ui": {"title": True},
              "subscribe": [SUB], "children": [folded, expanded]}
    plan = compile_plan(parent, streams=STREAMS)
    assert sorted(u["id"] for u in plan.units) == ["child.expanded", "parent.root"]
    parent_unit = next(u for u in plan.units if u["id"] == "parent.root")
    assert "child.folded" in parent_unit["folded_children"]
    assert parent_unit["folded_children"]["child.folded"]["state_slot"] == "C.child.folded"
    assert parent_unit["expanded_children"] == ["child.expanded"]
    h = {row["id"]: row for row in plan.hierarchy}
    assert h["child.folded"]["folded"] is True and h["child.folded"]["parent"] == "parent.root"
    assert h["child.expanded"]["folded"] is False
    assert [t["body_id"] for t in plan.timers] == ["child.expanded"]


def test_depth_and_layer_capacity_rejected():
    # 深度 5（K/L/M/N 四层之外）
    node = {"id": "n5", "fn": "f", "ui": {"title": True}, "subscribe": [{"stream": "s"}]}
    for depth in range(4, 0, -1):
        node = {"id": f"n{depth}", "fn": "f", "ui": {"title": True},
                "subscribe": [{"stream": "s"}], "children": [node]}
    with pytest.raises(CompileError) as ei:
        compile_plan(node)
    assert ei.value.code == "CMP-NEST-02"

    # 顶层容量 K:2，3 个子体拒绝
    root = {"id": "root", "fn": "f", "ui": {"title": True}, "children": [
        {"id": f"c{i}", "fn": "f", "ui": {"title": True}} for i in range(3)]}
    with pytest.raises(CompileError) as ei:
        compile_plan(root)
    assert ei.value.code == "CMP-NEST-03"


def test_duplicate_global_id_rejected():
    dup = _child("dup", sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    root = {"id": "root", "fn": "f", "ui": {"title": True}, "ui2": None, "children": [dup]}
    root2 = {"id": "root2", "fn": "f", "ui": {"title": True}, "children": [dup]}
    with pytest.raises(CompileError) as ei:
        compile_plan([root, root2], streams=STREAMS)
    assert ei.value.code == "CMP-ID-01"


def test_compile_is_deterministic_and_plan_immutable():
    child = _child(sub=[SUB], produce=[{"stream": "out", "payload": "snapshot"}])
    plan1 = compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]), streams=STREAMS)
    plan2 = compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]), streams=STREAMS)
    assert plan1.plan_hash == plan2.plan_hash
    assert plan1.to_dict() == plan2.to_dict()
    plan3 = compile_plan(_pure_parent([{"from": "in", "to_child": "child.a"}], [child]),
                         streams=STREAMS, graph_version=2)
    assert plan3.graph_version == 2

def test_bidirectional_subscription_cycle_without_delay_rejected():
    a = {"id": "a", "fn": "f", "ui": {"title": True}, "produce": [{"stream": "sa"}],
         "subscribe": [{"stream": "sb"}]}
    b = {"id": "b", "fn": "f", "ui": {"title": True}, "produce": [{"stream": "sb"}],
         "subscribe": [{"stream": "sa"}]}
    streams = {"sa": {"schema": "X", "payloadSemantics": "snapshot"},
               "sb": {"schema": "X", "payloadSemantics": "snapshot"}}
    with pytest.raises(CompileError) as ei:
        compile_plan([a, b], streams=streams)
    assert ei.value.code == "CMP-CYCLE-01"
    # 任一侧有 timer 延迟统一体即允许
    b["timer"] = [{"kind": "delay", "interval": 1, "end_time": "inf"}]
    plan = compile_plan([a, b], streams=streams)
    assert sorted(u["id"] for u in plan.units) == ["a", "b"]
