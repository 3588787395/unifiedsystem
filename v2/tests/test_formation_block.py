"""结界有效性：故意违规用例必须全部被阵法拦下，且规则号正确（任务书 §四 退出判据 ≥7，本文件 18 个）。"""
from __future__ import annotations

import pytest

from conftest import run_validate


def test_legal_config_passes(cfg_factory):
    result = run_validate(cfg_factory())
    assert result["ok"], result["problems"]


def test_missing_id(cfg_factory):
    result = run_validate(cfg_factory(drop=("id",)))
    assert not result["ok"] and "R13" in result["rules"], result


def test_duplicate_id(cfg_factory):
    """两个顶层统一体同 id → R1。"""

    def mutate(body, index):
        body["id"] = "probe.dup"

    cfg = cfg_factory(drop=("state",))
    second = cfg_factory(drop=("state",))["bodies"][0]
    second["id"] = "probe.dup"
    cfg["bodies"][0]["id"] = "probe.dup"
    cfg["bodies"].append(second)
    result = run_validate(cfg)
    assert not result["ok"] and "R1" in result["rules"], result


def test_child_duplicate_of_parent_id(cfg_factory):
    """子体与父体同 id → R15（泡利不相容，父子体间亦然）。"""

    def mutate(body):
        body["children"] = [{"id": body["id"], "fn": "probe.x", "ui": {"title": True, "fn": True}, "state": {"schema": "cs", "version": "1"}}]

    result = run_validate(cfg_factory(mutate))
    assert not result["ok"] and "R15" in result["rules"], result


def test_missing_fn(cfg_factory):
    result = run_validate(cfg_factory(drop=("fn",)))
    assert not result["ok"] and "R2" in result["rules"], result


def test_missing_ui(cfg_factory):
    result = run_validate(cfg_factory(drop=("ui",)))
    assert not result["ok"] and "R7" in result["rules"], result


def test_empty_ui(cfg_factory):
    result = run_validate(cfg_factory(lambda b: b.update(ui={})))
    assert not result["ok"] and "R7" in result["rules"], result


def test_ui_missing_field_coverage(cfg_factory):
    def mutate(body):
        body["ui"].pop("out_port")

    result = run_validate(cfg_factory(mutate))
    assert not result["ok"] and "R6" in result["rules"], result


def test_undeclared_stream(cfg_factory):
    result = run_validate(cfg_factory(lambda b: b["subscribe"].append({"stream": "bar.ghost"})))
    assert not result["ok"] and "R3" in result["rules"], result


def test_timer_interval_zero(cfg_factory):
    result = run_validate(cfg_factory(lambda b: b["timer"].__setitem__(0, {"kind": "pull", "interval": 0, "end_time": "inf"})))
    assert not result["ok"] and "R4" in result["rules"], result


def test_timer_end_time_past(cfg_factory):
    """end_time 已过（run_validate 用 now=0，故负值在过去）→ R4。"""
    t = {"kind": "pull", "interval": 1, "end_time": -5}
    result = run_validate(cfg_factory(lambda b: b.update(timer=[t])))
    assert not result["ok"] and "R4" in result["rules"], result


def test_children_over_capacity(cfg_factory):
    def mutate(body):
        body["children"] = [
            {"id": f"probe.child{i}", "fn": "probe.x", "ui": {"title": "t"}, "state": {"schema": f"s{i}", "version": "1"}}
            for i in range(3)
        ]

    result = run_validate(cfg_factory(mutate))
    assert not result["ok"] and "R11" in result["rules"], result


def test_form_f00(cfg_factory):
    """F00：可变 5 字段全空（无能力）→ R13。"""
    cfg = cfg_factory()
    body = dict(cfg["bodies"][0])
    for field in ("state", "subscribe", "produce", "timer", "children"):
        body.pop(field, None)
    body["ui"] = {"title": "title", "fn": "fn"}
    result = run_validate({**cfg, "bodies": [body]})
    assert not result["ok"] and "R13" in result["rules"], result


def test_form_f16(cfg_factory):
    """F16：只有 state、无任何端口/定时/子体（无能力）→ R13。"""
    cfg = cfg_factory()
    body = dict(cfg["bodies"][0])
    for field in ("subscribe", "produce"):
        body[field] = []
    body.pop("timer", None)
    body.pop("children", None)
    body["ui"] = {"title": "title", "fn": "fn", "state": {"field": "state"}}
    result = run_validate({**cfg, "bodies": [body]})
    assert not result["ok"] and "R13" in result["rules"], result


def test_boolean_as_field_is_illegal(cfg_factory):
    """真实事故回归：ui/字段里混入布尔值会被 Python 的 True == 1 误读成 F01。"""
    cfg = cfg_factory(lambda b: b.update(subscribe=True))
    result = run_validate(cfg)
    assert not result["ok"] and "R13" in result["rules"], result


def test_depth_over_4(cfg_factory):
    def nest(depth):
        node = {"id": f"probe.n{depth}", "fn": "probe.x", "ui": {"title": True, "fn": True}}
        if depth < 5:
            node["children"] = [nest(depth + 1)]
        return node

    result = run_validate(cfg_factory(lambda b: b.update(children=[nest(2)])))
    assert not result["ok"] and "R10" in result["rules"], result


def test_bonding_no_upstream(cfg_factory):
    result = run_validate(cfg_factory(lambda b: b["subscribe"].append({"stream": "probe.nobody"})) | {"streams": cfg_factory()["streams"] + [{"name": "probe.nobody"}]})
    assert not result["ok"] and "R14" in result["rules"], result


def test_child_duplicate_id(cfg_factory):
    def mutate(body):
        body["children"] = [
            {"id": "probe.child", "fn": "probe.x", "ui": {"title": True, "fn": True}, "state": {"schema": "cs", "version": "1"}},
            {"id": "probe.child", "fn": "probe.y", "ui": {"title": True, "fn": True}, "state": {"schema": "cs2", "version": "1"}},
        ]

    result = run_validate(cfg_factory(mutate))
    assert not result["ok"] and "R15" in result["rules"], result


def test_hund_slot_overlap(cfg_factory):
    def mutate(body):
        body["children"] = [
            {"id": "probe.a", "fn": "probe.x", "ui": {"title": True, "fn": True}, "state": {"schema": "sa", "version": "1"}, "pos": {"slot": 0}},
            {"id": "probe.b", "fn": "probe.y", "ui": {"title": True, "fn": True}, "state": {"schema": "sb", "version": "1"}, "pos": {"slot": 0}},
        ]

    result = run_validate(cfg_factory(mutate))
    assert not result["ok"] and "R16" in result["rules"], result


def test_state_without_schema(cfg_factory):
    result = run_validate(cfg_factory(lambda b: b.update(state={"version": "1.0.0"})))
    assert not result["ok"] and "R8" in result["rules"], result


def test_ninth_field_is_impossible():
    from v2.meta.assemble import AssemblyError, assemble

    body = {"id": "probe.extra", "fn": "probe.x", "ui": {"title": True, "fn": True}, "payload9": 1}
    with pytest.raises(AssemblyError):
        assemble(body, None)


@pytest.mark.parametrize("rule", ["R1", "R2", "R3", "R4", "R5", "R6", "R7", "R8", "R9", "R10", "R11", "R12", "R13", "R14", "R15", "R16"])
def test_all_sixteen_rules_registered(rule):
    from v2.core.protocol import RULE_IDS

    assert rule in RULE_IDS
