"""P2：配置树递归加载 bodies/<key>/children/<child>/body.yaml（保留父子层级与路径）。"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from v2.meta.config_loader import load_config


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def test_loads_recursive_children_directories_and_keeps_paths(tmp_path):
    _write(tmp_path / "bodies" / "parent.root" / "body.yaml", {
        "id": "parent.root", "fn": "p.fn", "ui": {"title": True},
    })
    _write(tmp_path / "bodies" / "parent.root" / "children" / "mid" / "body.yaml", {
        "id": "child.mid", "fn": "m.fn", "ui": {"title": True},
    })
    _write(tmp_path / "bodies" / "parent.root" / "children" / "mid" / "children" / "leaf" / "body.yaml", {
        "id": "child.leaf", "fn": "l.fn", "ui": {"title": True},
    })
    cfg = load_config(tmp_path)
    assert [b["id"] for b in cfg["bodies"]] == ["parent.root"]
    root = cfg["bodies"][0]
    assert root["source"] == "bodies/parent.root/body.yaml"
    mid = root["children"][0]
    assert mid["id"] == "child.mid"
    assert mid["source"] == "bodies/parent.root/children/mid/body.yaml"
    leaf = mid["children"][0]
    assert leaf["id"] == "child.leaf"
    assert leaf["source"] == "bodies/parent.root/children/mid/children/leaf/body.yaml"
    assert "_declared_fields" in root and "_declared_fields" in leaf


def test_child_id_defaults_to_child_directory_name(tmp_path):
    _write(tmp_path / "bodies" / "parent.root" / "body.yaml", {
        "id": "parent.root", "fn": "p.fn", "ui": {"title": True},
    })
    _write(tmp_path / "bodies" / "parent.root" / "children" / "unnamed" / "body.yaml", {
        "fn": "c.fn", "ui": {"title": True},
    })
    cfg = load_config(tmp_path)
    assert cfg["bodies"][0]["children"][0]["id"] == "unnamed"


def test_inline_children_and_children_dir_conflict_rejected(tmp_path):
    _write(tmp_path / "bodies" / "parent.root" / "body.yaml", {
        "id": "parent.root", "fn": "p.fn", "ui": {"title": True},
        "children": [{"id": "inline.child", "fn": "c.fn", "ui": {"title": True}}],
    })
    _write(tmp_path / "bodies" / "parent.root" / "children" / "dir_child" / "body.yaml", {
        "id": "dir.child", "fn": "c.fn", "ui": {"title": True},
    })
    with pytest.raises(ValueError) as ei:
        load_config(tmp_path)
    assert "同时声明内联 children 与 children/ 子目录" in str(ei.value)