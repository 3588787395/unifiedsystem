"""NC-04 M8：五类资源统一 ResourceProtocol 八字段 + selfTest/describe。"""
from pathlib import Path
from v2.resources.loader import ResourceLoader
from v2.resources.operators import RESOURCE_SCHEMAS

ART = Path(__file__).resolve().parents[1] / "artifacts"


def _loader():
    return ResourceLoader({"meta": type("M", (), {"fn": lambda *a, **k: None})(),
                           "terminal": type("T", (), {"fn": lambda *a, **k: None})()}, artifacts_dir=ART)


def test_eight_fields_on_operator_generated_and_runtime_resources():
    loader = _loader()
    refs = ["meta.generator", "terminal.display", "sdk.factor.ma20"]
    gen = loader._generated_refs()
    if gen:
        refs.append(sorted(gen)[0])
    for ref in refs:
        row = loader.resource_protocol(ref)
        assert tuple(row) == ResourceLoader.PROTOCOL_FIELDS, ref
        assert row["key"] == ref and row["kind"] and row["version"]
        assert isinstance(row["paramSchema"], dict) and isinstance(row["provides"], list)
        assert isinstance(row["requires"], list) and isinstance(row["describe"], str)
        assert row["selfTest"] is True
        assert loader.self_test(ref)["ok"] is True


def test_every_registered_operator_schema_is_describable():
    loader = _loader()
    for ref in sorted(RESOURCE_SCHEMAS):
        row = loader.resource_protocol(ref)
        assert row["key"] == ref and row["kind"] == "operator"
        assert row["selfTest"] is True


def test_unknown_resource_raises_keyerror_and_selftest_false():
    loader = _loader()
    assert loader.self_test("no.such.resource")["ok"] is False
    try:
        loader.describe("no.such.resource")
    except KeyError:
        pass
    else:
        raise AssertionError("expected KeyError")
