"""P1：声明式 Program 编译拒绝、参数边界、副作用隔离与六槽字节编解码。"""
from __future__ import annotations

import pytest

from v2.core.interpreter import ProgramExecutionError, compile_program, execute
from v2.core.program_schema import ProgramValidationError
from v2.core.six_slot import SixSlotState
from v2.core.snapshot_codec import StateCodecError, decode_state, encode_state, state_hash


def _base(**overrides):
    prog = {
        "version": 1,
        "paramSchema": {},
        "stateSchema": {"L": {"x": {"type": "int", "default": 0}}},
        "handlers": [
            {"when": {"stream": "in", "kind": "k"},
             "do": [{"op": "inc", "path": "L.x", "expr": 1},
                    {"op": "emit", "stream": "out", "kind": "k", "payload": {"dict": {}}}]}
        ],
        "timers": [],
    }
    prog.update(overrides)
    return prog


def test_unknown_expression_operator_rejected():
    prog = _base(handlers=[{"when": {"stream": "in"},
                            "do": [{"op": "guard", "expr": {"op": "eval_python", "args": []}}]}])
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, declared_outputs=["out"])
    assert ei.value.code == "PRG-003"


def test_undelared_output_port_rejected_at_compile_time():
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(_base(), declared_outputs=["other"])
    assert ei.value.code == "PRG-005"
    assert "未声明输出端口" in str(ei.value)


def test_unfolded_child_call_rejected():
    prog = _base(handlers=[{"when": {"stream": "in"}, "do": [
        {"op": "call_child", "child": "child.a", "event": {"dict": {"kind": "x"}}}]}])
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, declared_outputs=["out"], folded_children=[])
    assert ei.value.code == "PRG-006"


def test_undeclared_state_field_rejected():
    prog = _base(handlers=[{"when": {"stream": "in"}, "do": [
        {"op": "set", "path": "L.not_declared", "expr": 1}]}])
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, declared_outputs=["out"])
    assert ei.value.code == "PRG-004"


def test_params_schema_type_required_and_range():
    schema = {"limit": {"type": "int", "required": True, "min": 1, "max": 10},
              "tag": {"type": "string", "default": "a"}}
    prog = _base(paramSchema=schema)
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, declared_outputs=["out"])
    assert ei.value.code == "PRG-002" and "缺失" in str(ei.value)
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, params={"limit": 11}, declared_outputs=["out"])
    assert ei.value.code == "PRG-002" and "max" in str(ei.value)
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, params={"limit": True}, declared_outputs=["out"])
    assert ei.value.code == "PRG-002"
    with pytest.raises(ProgramValidationError) as ei:
        compile_program(prog, params={"limit": 5, "extra": 1}, declared_outputs=["out"])
    assert ei.value.code == "PRG-002" and "未声明" in str(ei.value)
    compiled = compile_program(prog, params={"limit": 5}, declared_outputs=["out"])
    assert compiled.params == {"limit": 5, "tag": "a"}


def test_execute_does_not_mutate_input_state_and_write_is_owner_checked():
    prog = compile_program(_base(), declared_outputs=["out"], body_id="neutral.effect")
    initial = SixSlotState({"L": {"x": 2}}, owner="neutral.effect")
    state, out = execute(prog, initial, [{"kind": "k", "meta": {"stream": "in"}}])
    assert initial.raw_slot("L")["x"] == 2
    assert state.raw_slot("L")["x"] == 3
    assert len(out) == 1

    foreign = SixSlotState({"L": {"x": 2}}, owner="other.body")
    with pytest.raises(Exception) as ei:
        execute(prog, foreign, [{"kind": "k", "meta": {"stream": "in"}}])
    assert "owner" in str(ei.value)


def test_for_each_bound_rejects_oversized_list():
    prog = _base(handlers=[{"when": {"stream": "in"}, "do": [
        {"op": "for_each", "list": {"event": "payload.items"}, "do": [
            {"op": "inc", "path": "L.x", "expr": 1}], "max_iterations": 2}]}],
        stateSchema={"L": {"x": {"type": "int", "default": 0}}})
    compiled = compile_program(prog, declared_outputs=["out"])
    with pytest.raises(ProgramExecutionError) as ei:
        execute(compiled, None, [{"kind": "k", "payload": {"items": [1, 2, 3]}, "meta": {"stream": "in"}}])
    assert "DYN-PRIM-05" in str(ei.value)


def test_six_slot_codec_deterministic_and_strict():
    state = SixSlotState({"L": {"a": 1, "b": [2, 3]},
                          "E": {}, "C": {"child.counter": {"L": {"count": 4}}},
                          "B": {}, "S": {"emitted": 2}, "V": {}}, owner="neutral.codec")
    raw1 = encode_state(state)
    raw2 = encode_state(state)
    assert raw1 == raw2
    assert state_hash(state) == state_hash(decode_state(raw1))
    decoded = decode_state(raw1, body_id="neutral.codec")
    assert decoded.raw_slot("C")["child.counter"]["L"]["count"] == 4
    with pytest.raises(StateCodecError):
        decode_state(b'{"L":{}}')
    with pytest.raises(StateCodecError):
        decode_state(b"not json")