"""色身验证 C1–C10（v23.0 §2.5）：配置字段 ↔ ui 元素一一对应、继承、缺元素即失败。"""
from __future__ import annotations

import pytest

from v2.seal.body_form import check_derivation, derive


def _body(**overrides):
    base = {
        "id": "probe.body",
        "role": "探针",
        "fn": "probe.fn",
        "state": {"schema": "probe.s", "version": "1.0.0"},
        "subscribe": [{"stream": "s.in"}],
        "produce": [{"stream": "s.out"}],
        "timer": [{"kind": "tick", "interval": 2, "end_time": "inf"}],
        "children": [],
        "ui": {"title": "title", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}, "timer": {"field": "timer"}},
    }
    base.update(overrides)
    return base


def test_c1_subscribe_derives_in_port():
    d = derive(_body())
    assert d["elements"]["in_port"]["present"] and d["elements"]["in_port"]["display"] == "s.in"


def test_c2_produce_derives_out_port():
    d = derive(_body())
    assert d["elements"]["out_port"]["present"] and d["elements"]["out_port"]["display"] == "s.out"


def test_c3_fn_derives_fn_label():
    d = derive(_body())
    assert d["elements"]["fn"]["present"] and d["elements"]["fn"]["display"] == "probe.fn"


def test_c4_state_derives_state_region():
    d = derive(_body())
    assert d["elements"]["state"]["present"] and "probe.s" in d["elements"]["state"]["display"]


def test_c5_timer_derives_badge():
    d = derive(_body())
    assert d["elements"]["timer"]["present"] and "tick" in d["elements"]["timer"]["display"]


def test_c6_children_derive_control():
    child = {"id": "probe.child", "fn": "probe.fn", "ui": {"title": "title", "fn": "fn"}, "state": {"schema": "c.s", "version": "1"}}
    d = derive(_body(children=[child]))
    assert d["elements"]["children"]["present"] and "1" in d["elements"]["children"]["display"]


def test_c7_absent_field_shows_dash_and_grey():
    d = derive(_body(timer=[]))
    assert d["elements"]["timer"]["display"] == "—" and d["elements"]["timer"]["empty"]


def test_c8_inheritance_keeps_template_elements():
    d = derive(_body())
    assert {"title", "role", "fn", "state", "in_port", "out_port", "timer", "children"}.issubset(set(d["elements"]))


def test_c9_ui_extension_is_allowed():
    body = _body()
    body["ui"]["耗时"] = {"field": "fn"}
    d = derive(body)
    assert "耗时" in d["extensions"]
    assert check_derivation(body, d) == []


def test_c10_missing_element_fails_generation():
    """U3：已填功能字段必须有一一对应的 ui 元素，元素指向不存在的字段即失败。"""
    body = _body()
    body["ui"]["耗时"] = {"field": "produce"}   # 扩展元素指向 produce
    body.pop("produce")                          # produce 被删，元素悬空
    d = derive(body)
    problems = check_derivation(body, d)
    assert problems, "produce 被删除后声明指向它的元素 → 必须失败"
    assert any("耗时" in p for p in problems), problems


def test_c10b_configured_field_requires_element_coverage():
    """配了 produce 但 ui 完全没声明 out_port：阵法 R6/R7 必须拦下（色身不会悄悄补）。"""
    from v2.seal.formation import validate

    body = _body()
    body["ui"] = {"title": "title", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}}
    cfg = {"streams": [{"name": "s.in"}, {"name": "s.out"}], "bodies": [body], "external_producers": {}}
    result = validate(cfg, {"s.in", "s.out"}, None, 0.0)
    assert not result["ok"] and "R6" in result["rules"], result


def test_c10b_field_without_declared_element_still_derives_but_is_marked():
    """删除实例里的元素声明不等于删除功能字段：派生器会补出来，但字段与元素不再显式对应。"""
    body = _body()
    body["ui"].pop("out_port")
    d = derive(body)
    assert d["elements"]["out_port"]["present"], "produce 仍存在，派生器仍应画出输出端口"
    assert d["missing"] == [], "默认派生允许省略声明（v23.0 C9）"


def test_extension_pointing_to_missing_field_fails():
    body = _body()
    body["ui"]["幽灵"] = {"field": "nonexistent"}
    d = derive(body)
    assert check_derivation(body, d)


@pytest.mark.parametrize("field", ["subscribe", "produce", "timer", "children"])
def test_every_function_field_has_an_element(field):
    d = derive(_body())
    mapped = {e["field"] for e in d["elements"].values()}
    assert field in mapped
