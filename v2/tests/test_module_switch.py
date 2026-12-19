"""模块开关（M1–M11）编译期消除 —— S14 / SC9 / T2-6 / v4.0 §3.1–§3.3。

证据口径：
  * 开关是**配置面元数据**（modules 块），不新增运行字段（v4.0 §2.1 六项恒存）。
  * 关闭 = **编译期不生成**该模块的配置与数据（subscribe/produce/timer/children/ui → None 或 []，
    snapshot/view/persist → markers，migration → state.migration=None，observe/control → 从 effects 剔除）。
  * 7 条硬依赖（view→produce、ui→view、observe→produce、control→subscribe、
    snapshot→state.schema、migration→state.version、children→子体声明）违反报 R18；
    两条"允许"组合（produce 关→无下游；subscribe 关+timer 关→仅父 fn 调用）不得报。
"""
from __future__ import annotations

import pytest

from v2.meta.assemble import AssemblyError, assemble, flatten
from v2.seal.formation import MODULE_KEYS, normalize_modules, validate

UI = {"title": True, "role": True, "fn": True, "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}, "timer": {"field": "timer"}}
STREAMS = {"a", "b", "c"}


def _body(**overrides):
    """最小合法 8 字段统一体（id/fn/ui 必填，其余 5 字段齐）。"""
    body = {
        "id": "probe",
        "role": "探针",
        "fn": "probe.fn",
        "state": {"schema": "s", "version": "1.0.0"},
        "subscribe": [{"stream": "a"}],
        "produce": [{"stream": "b"}],
        "timer": [{"kind": "pull", "interval": 1, "end_time": "inf"}],
        "children": [],
        "ui": UI,
    }
    body.update(overrides)
    return body


def _rules(body, modules=None):
    cfg = body if "modules" in body else {**body, "modules": modules}
    return validate({"bodies": [cfg]}, STREAMS, None, 0.0)


# ================================================================== 缺省全开
def test_default_all_modules_on_and_fields_preserved():
    """无 modules 块 → 11 键全开，8 字段原样保留（向后兼容）。"""
    d = assemble(_body())
    assert d["modules"] == {key: True for key in MODULE_KEYS}
    for key in ("subscribe", "produce", "timer", "ui"):
        assert d[key] is not None, key
    assert d["children"] == []


def test_modules_is_metadata_not_ninth_runtime_field():
    """modules 进入 _META_KEYS，装配不报第 9 字段。"""
    d = assemble(_body(modules={"M2": False}))
    assert "modules" in d and d["modules"]["produce"] is False


# ================================================================== S14 零成本
def test_s14_all_off_removes_module_data_at_compile_time():
    """S14：关闭的模块在定义里不留数据（None/[]，而非运行期 if）。"""
    off = {key: False for key in MODULE_KEYS}
    d = assemble(_body(modules=off))
    assert d["subscribe"] is None and d["produce"] is None and d["timer"] is None
    assert d["children"] == [] and d["ui"] is None
    assert d["modules"] == off


def test_s14_snapshot_view_persist_off_record_markers():
    """S14：snapshot/view/persist 关 → markers 标记，定义仍保留身份六项。"""
    d = assemble(_body(modules={"snapshot": False, "view": False, "persist": False}))
    assert d["markers"] == {"snapshot": False, "view": False, "persist": False}
    for key in ("id", "role", "version", "contract", "state", "modules"):
        assert key in d


def test_s14_migration_off_pins_state_migration_none():
    """S14：migration 关 → state.migration=None（schema 版本固定）。"""
    body = _body(state={"schema": "s", "version": "1.0.0", "migration": "m1"})
    d = assemble(body, )
    assert d["state"]["migration"] == "m1"  # 缺省全开，保留迁移
    d2 = assemble(_body(state={"schema": "s", "version": "1.0.0", "migration": "m1"}, modules={"migration": False}))
    assert d2["state"]["migration"] is None


def test_s14_observe_control_off_strip_effect_tokens():
    """SC9：observe/control 关 → 从 contract.effects 剔除对应 token（若存在）。"""
    body = _body(effects=["StateUpdate", "Observe", "Control"])
    d = assemble(body)
    assert d["contract"]["effects"] == ["StateUpdate", "Observe", "Control"]
    d2 = assemble(_body(effects=["StateUpdate", "Observe", "Control"], modules={"observe": False, "control": False}))
    assert d2["contract"]["effects"] == ["StateUpdate"]


def test_t2_6_zero_cost_off_module_leaves_no_trace_in_flat_table():
    """T2-6：关闭的模块不出现在编译期固化的扁平表里。"""
    d = assemble(_body(modules={"subscribe": False, "timer": False}))
    row = flatten(d)[0]
    assert row["subscribe"] is None and row["timer"] is None
    assert row["produce"] is not None  # 未关的模块原样保留


# ================================================================== SC9 产物
def test_sc9_view_off_marker_absent_from_artifact_payload():
    """SC9：关 view 的模块代码不进产物载荷（artifact_source 只取 8 字段，无 modules/markers）。"""
    from v2.pipeline import artifact_source

    d = assemble(_body(modules={"view": False}))
    text = artifact_source(_body(), d)
    assert "modules" not in text and "markers" not in text
    assert d["markers"]["view"] is False


# ================================================================== 冲突
def test_children_off_with_declared_children_raises_assembly_error():
    """children=off 却声明子体 → 装配期冲突（AssemblyError）。"""
    body = _body(children=[{"id": "c1", "fn": "c1.fn", "ui": UI}], modules={"children": False})
    with pytest.raises(AssemblyError):
        assemble(body)


# ================================================================== 依赖规则
@pytest.mark.parametrize(
    "modules, detail",
    [
        ({"view": True, "produce": False}, "view"),
        ({"ui": True, "view": False}, "ui"),
        ({"observe": True, "produce": False}, "observe"),
        ({"control": True, "subscribe": False}, "control"),
        ({"snapshot": True}, "snapshot"),          # 无 state.schema
        ({"migration": True}, "migration"),        # 无 state.version
        ({"children": True}, "children"),          # 无子体声明
    ],
)
def test_seven_hard_dependencies_fire_r18(modules, detail):
    """v4.0 §3.3 七条硬依赖：违反即 R18。"""
    body = _body(modules=modules)
    if detail == "snapshot":
        body["state"] = {"version": "1.0.0"}
    elif detail == "migration":
        body["state"] = {"schema": "s"}
    report = _rules(body, modules)
    assert "R18" in report["rules"], report


def test_allowed_produce_off_without_downstream_does_not_fail():
    """允许：produce 关且无下游订阅，不报 R18。"""
    report = _rules(_body(), {"produce": False})
    assert "R18" not in report["rules"]


def test_allowed_subscribe_and_timer_off_only_parent_call_does_not_fail():
    """允许：subscribe 关 + timer 关 → 只能被父 fn 内直接调用，不报 R18。"""
    report = _rules(_body(), {"subscribe": False, "timer": False})
    assert "R18" not in report["rules"]


def test_r17_unknown_module_key():
    """R17：modules 出现非法键 → 报。"""
    report = _rules(_body(), {"subscribe": True, "bogus": True})
    assert "R17" in report["rules"]


# ================================================================== 归一化
def test_normalize_modules_accepts_codes_words_and_list():
    """键可写 M1–M11 或英文；列表形式"仅列出的为开"。"""
    assert normalize_modules({"M1": True})["subscribe"] is True
    assert normalize_modules({"timers": False})["timer"] is False
    listed = normalize_modules(["M2"])
    assert listed["produce"] is True and listed["subscribe"] is False
    assert set(normalize_modules(None)) == set(MODULE_KEYS)


def test_normalize_modules_bad_shape_raises():
    with pytest.raises(ValueError):
        normalize_modules({"subscribe": "yes"})
    with pytest.raises(ValueError):
        normalize_modules({"nope": True})
