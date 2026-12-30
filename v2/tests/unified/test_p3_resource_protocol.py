"""P3：Resolver/ResourceLoader 8 方法、key@version 版本锁定、声明式 program 资源接入。"""
from __future__ import annotations

from pathlib import Path

import pytest

from v2.meta.resolver import ResolutionError, Resolver, split_resource_ref
from v2.resources.loader import ResourceLoader


def _loader(tmp_path=None):
    art = Path(__file__).resolve().parents[2] / "artifacts"
    return ResourceLoader({"meta": type("M", (), {"fn": lambda *a, **k: None})(),
                           "terminal": type("T", (), {"fn": lambda *a, **k: None})()},
                          artifacts_dir=art, programs_dir=tmp_path)


def test_program_resource_exposed_via_eight_methods_and_version_lock():
    loader = _loader()
    assert "operator.window_guard" in loader.program_keys()
    row = loader.resource_protocol("operator.window_guard")
    assert tuple(row) == ResourceLoader.PROTOCOL_FIELDS
    assert row["kind"] == "OperatorResource" and row["version"] == "1.0.0"
    assert row["provides"] == ["out"] and row["requires"] == ["in"]
    resolver = Resolver(loader)
    assert resolver.key("operator.window_guard") == "operator.window_guard"
    assert resolver.version("operator.window_guard") == "1.0.0"
    assert resolver.paramSchema("operator.window_guard")["limit"]["required"] is True
    assert resolver.provides("operator.window_guard") == ["out"]
    assert resolver.requires("operator.window_guard") == ["in"]
    assert resolver.selfTest("operator.window_guard") is True
    assert resolver.describe("operator.window_guard@1.0.0")["version"] == "1.0.0"
    with pytest.raises(ResolutionError, match="版本不符"):
        resolver.describe("operator.window_guard@2.0.0")
    with pytest.raises(ResolutionError, match="版本不符"):
        resolver.resolve("operator.window_guard@9.9.9")


def test_bad_ref_and_missing_resource_rejected():
    with pytest.raises(ResolutionError):
        split_resource_ref("")
    with pytest.raises(ResolutionError):
        split_resource_ref("@1.0.0")
    with pytest.raises(ResolutionError):
        split_resource_ref("key@")
    r = Resolver(_loader())
    with pytest.raises(ResolutionError):
        r.resolve("no.such.resource")


def test_compile_program_body_from_config_without_generating_python():
    loader = _loader()
    body = {"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
            "params": {"limit": 3}, "produce": [{"stream": "out", "payload": "snapshot"}]}
    pb = loader.compile_program_body(body)
    assert pb.id == "guard" and pb.resource.key == "operator.window_guard"
    state, out = pb.fn(pb.state, [{"kind": "sample", "meta": {"stream": "in"}, "payload": {"value": 2}}])
    assert state["L"]["count"] == 2 and out[0]["stream"] == "out"
    # 缺必填参数在编译期拒绝
    with pytest.raises(Exception):
        loader.compile_program_body({**body, "params": {}})
