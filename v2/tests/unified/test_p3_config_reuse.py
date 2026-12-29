"""P3/G1：配置复用机制 include/extends/mixin/macro/template/fragment（数据展开，无代码）。"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from v2.meta.config_loader import load_config
from v2.meta.config_reuse import ConfigReuseError


def _w(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_extends_mixin_include_and_fragment_merge_with_override(tmp_path):
    _w(tmp_path / "fragments" / "base_timer.yaml", {"timer": [{"kind": "scan", "interval": 1}]})
    _w(tmp_path / "fragments" / "base_ui.yaml", {"ui": {"title": "base", "role": True}})
    _w(tmp_path / "bodies" / "parent.base" / "body.yaml", {
        "id": "parent.base", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 5}, "ui": {"title": "parent"},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
    })
    _w(tmp_path / "bodies" / "child.body" / "body.yaml", {
        "id": "child.body", "extends": "parent.base", "fragment": "base_ui", "include": ["fragments/base_timer.yaml"],
        "params": {"limit": 7},
    })
    cfg = load_config(tmp_path)
    body = cfg["bodies"][0]
    assert body["id"] == "child.body" and body["fn"] == "operator.window_guard"
    assert body["params"] == {"limit": 7}
    assert body["timer"] == [{"kind": "scan", "interval": 1}]
    assert body["ui"] == {"title": "parent", "role": True}  # 当前/继承值覆盖片段，片段补缺
    assert body["subscribe"][0]["stream"] == "in"


def test_template_macro_substitution_and_nested_children(tmp_path):
    _w(tmp_path / "templates" / "leaf.yaml", {"version": "1.0.0", "params": {"limit": 3}, "ui": {"title": "${title}"}})
    _w(tmp_path / "macros" / "windowed.yaml", {"__macro__": {"params": {"limit": 4, "stream": "in"}, "body": {
        "params": {"limit": "${limit}"}, "subscribe": [{"stream": "${stream}", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}]}}})
    _w(tmp_path / "bodies" / "m" / "body.yaml", {
        "id": "m", "fn": "operator.window_guard", "template": "leaf", "params": {"limit": 9, "title": "Macro"},
        "macro": {"windowed": {"limit": 6, "stream": "in"}},
    })
    _w(tmp_path / "bodies" / "m" / "children" / "c" / "body.yaml", {
        "id": "c", "fn": "operator.window_guard", "template": "leaf", "params": {"title": "Child"}})
    cfg = load_config(tmp_path)
    root = cfg["bodies"][0]
    assert root["params"]["limit"] == 9 and root["ui"]["title"] == "Macro"
    assert root["subscribe"] == [{"stream": "in", "backpressure": "block"}]
    assert root["produce"] == [{"stream": "out", "payload": "snapshot"}]
    child = root["children"][0]
    assert child["ui"]["title"] == "Child"


def test_missing_reference_cycle_and_missing_param_rejected(tmp_path):
    _w(tmp_path / "bodies" / "a" / "body.yaml", {"id": "a", "fn": "operator.window_guard", "extends": "missing"})
    with pytest.raises(ConfigReuseError, match="extends 目标不存在"):
        load_config(tmp_path)
    (tmp_path / "bodies" / "a" / "body.yaml").unlink()
    _w(tmp_path / "bodies" / "a" / "body.yaml", {"id": "a", "fn": "operator.window_guard", "extends": "b"})
    _w(tmp_path / "bodies" / "b" / "body.yaml", {"id": "b", "fn": "operator.window_guard", "extends": "a"})
    with pytest.raises(ConfigReuseError, match="成环"):
        load_config(tmp_path)
    (tmp_path / "bodies" / "b" / "body.yaml").unlink()
    _w(tmp_path / "templates" / "t.yaml", {"ui": {"title": "${missing}"}})
    (tmp_path / "bodies" / "a" / "body.yaml").parent.mkdir(parents=True, exist_ok=True)
    _w(tmp_path / "bodies" / "a" / "body.yaml", {"id": "a", "fn": "operator.window_guard", "template": "t"})
    with pytest.raises(ConfigReuseError, match="缺少参数"):
        load_config(tmp_path)


def test_path_traversal_and_unknown_macro_param_rejected(tmp_path):
    _w(tmp_path / "bodies" / "a" / "body.yaml", {"id": "a", "fn": "operator.window_guard", "include": "../../outside.yaml"})
    with pytest.raises(ConfigReuseError, match="不存在|越出"):
        load_config(tmp_path)
    _w(tmp_path / "bodies" / "a" / "body.yaml", {"id": "a", "fn": "operator.window_guard", "macro": {"m": {"x": 1}}})
    _w(tmp_path / "macros" / "m.yaml", {"__macro__": {"params": {"y": 2}, "body": {"ui": {"title": "${y}"}}}})
    with pytest.raises(ConfigReuseError, match="未声明参数"):
        load_config(tmp_path)
