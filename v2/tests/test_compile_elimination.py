"""纯组织容器编译期消除（S12 / E19 / M11）—— 行为等价 + E-PORT-10 端口等价。

判据（v0.5 E19 / v11.0 §15.1.5）：
  纯组织容器 ⟺ 显式标注 forward_only ∧ S=∅ ∧ 无定时 ∧ 无产出 ∧ 有子体。
消除：容器行在编译期移除，子体提升到扁平表，父订阅端口重写到子体（`_forwarded_from`）。
E-PORT-10：容器订阅流必须由提升后的子体覆盖，订阅表不等价则不得消除（记录 `_eliminated: False`）。
"""
from __future__ import annotations

from v2.meta.assemble import assemble, compile_eliminate, flatten

UI = {"title": True, "role": True, "fn": True, "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}, "timer": {"field": "timer"}}


def _def(bid, **overrides):
    """最小统一体定义（8 槽 + children + forward_only）。"""
    d = {
        "id": bid,
        "role": "r",
        "version": "1.0.0",
        "contract": {"fnRef": f"{bid}.fn", "effects": ["StateUpdate"]},
        "state": None,
        "subscribe": None,
        "produce": None,
        "timer": None,
        "ui": None,
        "selftest": ["contract"],
        "fn": f"{bid}.fn",
        "children": [],
    }
    d.update(overrides)
    return d


def _child(bid, produced=None, subscribed=None):
    """子体定义用装配后的槽位形状：produce/subscribe = {"streams": [...]}。"""
    return _def(
        bid,
        produce={"streams": [{"stream": s} for s in (produced or [])]},
        subscribe={"streams": [{"stream": s} for s in (subscribed or [])]},
    )


# ================================================================== 识别
def test_pure_container_requires_explicit_marker():
    """未标注 forward_only 的容器不是纯组织容器，不消除。"""
    org = _def("org", subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"])])
    rows, records = compile_eliminate(org)
    assert [r["id"] for r in rows] == ["org", "c1"]
    assert records == []


def test_non_pure_container_with_produce_is_retained():
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "a"}]}, produce={"streams": [{"stream": "b"}]}, children=[_child("c1", produced=["a"])])
    rows, records = compile_eliminate(org)
    assert "org" in [r["id"] for r in rows]
    assert records == []


def test_container_with_state_or_timer_is_retained():
    org = _def("org", forward_only=True, state={"schema": "s", "version": "1.0.0"}, subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"])])
    rows, _ = compile_eliminate(org)
    assert "org" in [r["id"] for r in rows]


# ================================================================== 消除
def test_pure_container_eliminated_and_children_promoted():
    """S12 · 边界语义断言。"""
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"]), _child("c2", produced=["a"])])
    rows, records = compile_eliminate(org)
    assert [r["id"] for r in rows] == ["c1", "c2"]
    assert all(r["_forwarded_from"] == "org" for r in rows)
    rec = records[0]
    assert rec["_eliminated"] is True and rec["equivalent"] is True
    assert rec["forwarded_to"] == ["c1", "c2"]


def test_promoted_rows_keep_identity_and_fn():
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"])])
    rows, _ = compile_eliminate(org)
    row = rows[0]
    for key in ("id", "version", "fn", "contract"):
        assert row[key] == org["children"][0][key]


def test_port_rewrite_merges_parent_subscribe_into_children():
    """父端口重写到子体：容器订阅流并入提升后子体的订阅，订阅表等价。"""
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"], subscribed=["c"])])
    rows, _ = compile_eliminate(org)
    c1 = rows[0]
    assert [s["stream"] for s in c1["subscribe"]["streams"]] == ["c", "a"]
    # 消除前后订阅的流集合一致
    before = {"a", "c"}
    after = {s["stream"] for s in c1["subscribe"]["streams"]}
    assert before == after


# ================================================================== E-PORT-10
def test_port_inequivalent_skips_elimination():
    """E-PORT-10：容器订阅流无人产出 → 订阅表不等价，不得消除，容器行保留。"""
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "x"}]}, children=[_child("c1", produced=["a"])])
    rows, records = compile_eliminate(org)
    assert "org" in [r["id"] for r in rows]
    assert records[0]["_eliminated"] is False and records[0]["equivalent"] is False
    assert "E-PORT-10" in records[0]["reason"]
    assert "_forwarded_from" not in rows[1]


# ================================================================== 端到端
def test_assemble_pure_container_end_to_end():
    """S12 · 配置标注 container.pure → 装配后 flatten 编译期消除。"""
    cfg = {
        "id": "org",
        "role": "组织",
        "fn": "org.fwd",
        "ui": UI,
        "container": {"pure": True},
        "subscribe": [{"stream": "a"}],
        "children": [
            {"id": "c1", "role": "r", "fn": "c1.fn", "ui": UI, "produce": [{"stream": "a"}], "subscribe": []},
        ],
    }
    definition = assemble(cfg)
    rows = flatten(definition)
    assert [r["id"] for r in rows] == ["c1"]
    assert rows[0]["_forwarded_from"] == "org"


def test_compile_eliminate_accepts_list_of_definitions():
    org = _def("org", forward_only=True, subscribe={"streams": [{"stream": "a"}]}, children=[_child("c1", produced=["a"])])
    other = _def("solo")
    rows, records = compile_eliminate([org, other])
    assert [r["id"] for r in rows] == ["c1", "solo"]
    assert len(records) == 1
