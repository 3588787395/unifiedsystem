"""R42 流拓扑闭合：全部声明流都必须有配置内生产者/消费者，或显式登记例外并附理由。"""
from __future__ import annotations

import copy
import shutil

from v2.meta.config_loader import load_config
from v2.tools.stream_topology import analyze
from conftest import CONFIG_DIR


def test_default_config_all_streams_classified_no_dangling():
    cfg = load_config(CONFIG_DIR)
    rep = analyze(cfg)
    assert rep["ok"] is True and rep["total"] == 24 and rep["dangling"] == [], rep
    by = {row["stream"]: row for row in rep["streams"]}
    assert by["dashboard.frames"]["status"] == "bypass_observer" and by["dashboard.frames"]["reason"]
    for _n in ("designer.render.frames", "registry.results"):
        assert by[_n]["status"] == "bypass_observer" and by[_n]["reason"], _n
    assert by["test.requests"]["status"] == "external_entry" and by["test.requests"]["reason"]
    for name in ("engine.to_bus", "engine.runtime", "meta.config.changes"):
        assert by[name]["status"] == "external_input" and by[name]["external_producer"]
    assert all(row["status"] in {"internal", "external_input", "bypass_observer", "external_entry"} for row in rep["streams"])
    assert rep["counts"]["internal"] >= 14


def test_orphan_stream_is_reported_as_dangling():
    cfg = copy.deepcopy(load_config(CONFIG_DIR))
    cfg["streams"].append({"name": "orphan.stream", "schema": "X", "payloadSemantics": "snapshot"})
    rep = analyze(cfg)
    assert rep["ok"] is False
    row = next(r for r in rep["streams"] if r["stream"] == "orphan.stream")
    assert row["status"] == "dangling" and "missing_producer" in row["problems"]
    assert "missing_consumer" in row["problems"]


def test_unobserved_producer_requires_observer_exception_or_consumer():
    cfg = copy.deepcopy(load_config(CONFIG_DIR))
    stream = next(s for s in cfg["streams"] if s["name"] == "dashboard.frames")
    stream.pop("topologyRole", None); stream.pop("topologyReason", None)
    rep = analyze(cfg)
    assert rep["ok"] is False
    row = next(r for r in rep["streams"] if r["stream"] == "dashboard.frames")
    assert row["status"] == "dangling" and "missing_consumer" in row["problems"]


def test_exception_without_reason_or_unknown_role_is_rejected():
    cfg = copy.deepcopy(load_config(CONFIG_DIR))
    stream = next(s for s in cfg["streams"] if s["name"] == "test.requests")
    stream["topologyReason"] = "   "
    rep = analyze(cfg)
    assert rep["ok"] is False and rep["dangling"]
    row = next(r for r in rep["streams"] if r["stream"] == "test.requests")
    assert row["status"] == "dangling" and "missing_reason" in row["problems"]

    cfg2 = copy.deepcopy(load_config(CONFIG_DIR))
    s2 = next(s for s in cfg2["streams"] if s["name"] == "test.requests")
    s2["topologyRole"] = "weird_role"
    rep2 = analyze(cfg2)
    assert rep2["ok"] is False
    row2 = next(r for r in rep2["streams"] if r["stream"] == "test.requests")
    assert "unknown_topology_role" in row2["problems"]


def test_topology_metadata_survives_workbench_normalize_stream(tmp_path):
    from v2.workbench import Workbench
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    checked = wb._validate_dir(cfg)
    assert checked["ok"] is True
    streams = {s["name"]: s for s in checked["config"]["streams"]}
    assert streams["dashboard.frames"].get("topologyRole") == "bypass_observer"
    assert streams["test.requests"].get("topologyRole") == "external_entry"
