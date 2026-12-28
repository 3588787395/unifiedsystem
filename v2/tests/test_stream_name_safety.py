"""流契约名校验：拒绝路径穿越/非法字符与重复流名，防止校验/写入越出 config 目录。"""
from __future__ import annotations

import copy
import json
import shutil

import yaml

from v2.workbench import Workbench, normalize_stream
from conftest import CONFIG_DIR


def _wb(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    return Workbench(cfg, art), cfg


def _base_body():
    return json.loads(json.dumps(yaml.safe_load((CONFIG_DIR / "bodies" / "delay_feedback" / "body.yaml").read_text(encoding="utf-8"))))


def test_path_traversal_and_illegal_stream_names_rejected(tmp_path):
    wb, cfg = _wb(tmp_path)
    b = _base_body(); b["id"] = "probe.badstream"; b["fn"] = "verify.badstream"
    for i, name in enumerate(["../../escape", "a/b", "a\\b", ".hidden", "bad name", "x" * 80]):
        val = wb.validate_payload({"body": copy.deepcopy(b), "streams": [{"name": name, "schema": "json"}]})
        assert val["ok"] is False and any("name 非法" in str(p.get("detail", "")) for p in val.get("problems", [])), (name, val)
        put = wb.put_body({"body": copy.deepcopy(b), "streams": [{"name": name, "schema": "json"}]})
        assert put["ok"] is False
        assert not (cfg / "bodies" / "probe.badstream").exists()
    for bad in ["../../escape", "a/b", ""]:
        try:
            normalize_stream({"name": bad, "schema": "json"})
        except ValueError as exc:
            assert "name" in str(exc)
        else:
            raise AssertionError(f"应拒绝非法流名: {bad!r}")
    assert not (tmp_path / "escape.yaml").exists()


def test_duplicate_stream_names_in_same_payload_rejected(tmp_path):
    wb, cfg = _wb(tmp_path)
    b = _base_body(); b["id"] = "probe.dupstream"; b["fn"] = "verify.dupstream"
    streams = [{"name": "probe.same", "schema": "json"}, {"name": "probe.same", "schema": "json", "capacity": 8}]
    val = wb.validate_payload({"body": copy.deepcopy(b), "streams": streams})
    assert val["ok"] is False and any("重复" in str(p.get("detail", "")) for p in val.get("problems", [])), val
    put = wb.put_body({"body": copy.deepcopy(b), "streams": streams})
    assert put["ok"] is False
    assert not (cfg / "bodies" / "probe.dupstream").exists()
    assert not (cfg / "streams" / "probe.same.yaml").exists()


def test_valid_stream_name_still_works(tmp_path):
    wb, cfg = _wb(tmp_path)
    b = _base_body(); b["id"] = "probe.goodstream"; b["fn"] = "verify.goodstream"
    b["params"] = {}
    for item in b.get("produce") or []:
        item["stream"] = "probe.good_stream-1"
    item = {"name": "probe.good_stream-1", "schema": "Feedback", "capacity": 16}
    res = wb.validate_payload({"body": copy.deepcopy(b), "streams": [item]})
    assert res["ok"] is True, res
