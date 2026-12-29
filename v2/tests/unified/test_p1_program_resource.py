"""P1：声明式 Program 资源配置（8 字段 ResourceProtocol）+ 编译执行。"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from v2.core.program_schema import ProgramValidationError
from v2.resources.program_loader import (
    PROTOCOL_FIELDS,
    ProgramLibrary,
    ProgramResourceError,
    compile_program_resource,
    load_program_resource,
)

PROGRAMS = Path(__file__).resolve().parents[3] / "v2" / "resources" / "programs"


def test_library_exposes_resource_protocol_eight_fields_and_compiles():
    lib = ProgramLibrary(PROGRAMS)
    assert "operator.window_guard" in lib.keys()
    res = lib.get("operator.window_guard")
    view = res.protocol_view()
    assert tuple(view) == PROTOCOL_FIELDS
    assert set(view) == set(PROTOCOL_FIELDS)
    assert view["key"] == "operator.window_guard"
    assert view["kind"] == "OperatorResource"
    assert view["version"] == "1.0.0"
    assert view["provides"] == ["out"]
    assert view["requires"] == ["in"]
    assert view["selfTest"] and view["describe"]
    assert view["paramSchema"]["limit"]["required"] is True

    compiled = library_compile = lib.compile(
        "operator.window_guard", params={"limit": 10}, body_id="neutral.window_resource",
        declared_outputs=["out"],
    )
    assert library_compile.body_id == "neutral.window_resource"
    assert compiled.params == {"limit": 10}


def test_resource_compile_rejects_output_not_provided():
    res = load_program_resource(PROGRAMS / "window_guard.yaml")
    with pytest.raises(ProgramValidationError) as ei:
        compile_program_resource(res, params={"limit": 10}, body_id="neutral.bad",
                                 declared_outputs=["not_provided"])
    assert ei.value.code == "RES-PROGRAM-02"


def test_bad_resource_yaml_missing_fields_rejected(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text(yaml.safe_dump({"key": "x", "kind": "OperatorResource", "program": {}}), encoding="utf-8")
    with pytest.raises(ProgramResourceError) as ei:
        load_program_resource(bad)
    assert ei.value.code == "RES-PROGRAM-01"
    assert "缺字段" in str(ei.value)


def test_duplicate_resource_key_rejected(tmp_path):
    src = (PROGRAMS / "window_guard.yaml").read_text(encoding="utf-8")
    (tmp_path / "a.yaml").write_text(src, encoding="utf-8")
    (tmp_path / "b.yaml").write_text(src, encoding="utf-8")
    with pytest.raises(ProgramResourceError) as ei:
        ProgramLibrary(tmp_path)
    assert "重复" in str(ei.value)