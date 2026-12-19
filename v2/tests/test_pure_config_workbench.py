"""纯配置可延伸门禁：配置工作台 + 可执行生成产物 + 运行期加载 + 端到端新增指标体。"""
from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources import operators
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import Workbench, hot_sync

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "v2" / "config"
ARTIFACTS = ROOT / "v2" / "artifacts"


@pytest.fixture()
def tmp_workbench(tmp_path):
    cfg = tmp_path / "config"
    art = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg)
    art.mkdir()
    return Workbench(cfg, art), cfg, art


def _template(wb):
    t = wb.templates()["rolling_indicator"]
    return json.loads(json.dumps(t["body"])), json.loads(json.dumps(t["stream"]))


def test_generated_executable_artifacts_present_and_loader_reads_them():
    rows = sorted(ARTIFACTS.glob("*.generated.py"))
    assert len(rows) == 15
    for path in rows:
        src = path.read_text(encoding="utf-8")
        compile(src, str(path), "exec")
        assert "def build(params=None):" in src
        assert "# hash: sha256:" in src
    runtime = spawn(clock=lambda: 1.0)
    loader = runtime["loader"]
    assert "sdk.source.tick_bars" in loader.keys()
    impl = loader.lookup("sdk.source.tick_bars")
    assert callable(impl)
    assert "sdk.factor.rsi14" not in operators.RESOURCE_SCHEMAS
    assert "rsi14" not in (ROOT / "v2" / "resources" / "operators.py").read_text(encoding="utf-8")


def test_workbench_validate_test_generate_rsi14_pure_config(tmp_workbench):
    wb, cfg_dir, art_dir = tmp_workbench
    body, stream = _template(wb)
    val = wb.validate_payload({"body": body, "streams": [stream]})
    assert val["ok"], val
    tested = wb.test_body(body)
    assert tested["ok"] and tested["outputs_count"] == 17
    result = wb.put_body({"body": body, "streams": [stream], "test": True})
    assert result["ok"], result
    assert result["artifact"]["code_path"].endswith("probe.rsi14.generated.py")
    code = (art_dir / "probe.rsi14.generated.py").read_text(encoding="utf-8")
    assert "def build(params=None):" in code and "indicator == 'rsi'" in code
    txt = (art_dir / "probe.rsi14.generated.txt").read_text(encoding="utf-8")
    assert txt.startswith("// GENERATED - DO NOT EDIT") and "hash: sha256:" in txt
    cfg = load_config(cfg_dir)
    assert "probe.rsi14" in {b["id"] for b in cfg["bodies"]}
    assert "factor.rsi14" in declared_streams(cfg)
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    defs = {b["id"]: assemble(b, None) for b in cfg["bodies"]}
    assert pipeline.verify_artifacts(cfg, defs, art_dir, meta=meta) == []
    payload_line = next(x for x in (art_dir / "probe.rsi14.generated.txt").read_text(encoding="utf-8").splitlines() if x.startswith("{"))
    assert json.loads(payload_line)["definition"]["id"] == "probe.rsi14"


def test_workbench_validation_rejects_bad_behavior_without_writing(tmp_workbench):
    wb, cfg_dir, _ = tmp_workbench
    body, stream = _template(wb)
    body["behavior"]["indicator"] = "macd"
    res = wb.put_body({"body": body, "streams": [stream]})
    assert not res["ok"]
    assert not (cfg_dir / "bodies" / "probe.rsi14").exists()
    val = wb.validate_payload({"body": body, "streams": [stream]})
    assert not val["ok"] and val["problems"]


def test_workbench_delete_body_tmp(tmp_workbench):
    wb, cfg_dir, art_dir = tmp_workbench
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    res = wb.delete_body("probe.rsi14")
    assert res["ok"], res
    assert not (cfg_dir / "bodies" / "probe.rsi14").exists()
    assert not list(art_dir.glob("probe.rsi14.generated.*"))


def test_hot_sync_adds_body_and_engine_computes_rsi(tmp_path):
    cfg_dir = tmp_path / "config"
    art_dir = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg_dir)
    art_dir.mkdir()
    wb = Workbench(cfg_dir, art_dir)
    runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
    assert "probe.rsi14" not in runtime["engine"].bodies
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    applied = hot_sync(runtime)
    assert "" == "" and "probe.rsi14" in applied["changed"]
    assert "probe.rsi14" in runtime["engine"].bodies
    for i in range(20):
        runtime["engine"].publish("market.bars", runtime["engine"]._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
    runtime["engine"].deliver()
    state = runtime["engine"].bodies["probe.rsi14"].state
    assert state["count"] == 20 and len(state["window"]) == 14 and state["last"] == 100.0
    produced = [d for d in runtime["engine"].deliveries if d["from"] == "probe.rsi14"]
    assert produced and produced[-1]["stream"] == "factor.rsi14"


def test_workbench_http_api_and_apply_callback(tmp_workbench):
    from v2.terminal.server import ExportSink, TerminalServer

    wb, cfg_dir, art_dir = tmp_workbench
    assert wb.apply_existing()["ok"]
    calls = []
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = TerminalServer(ExportSink(), port=port, workbench=wb, on_apply=lambda: calls.append(1)).start()
    base = f"http://127.0.0.1:{port}"

    def call(path, data=None):
        req = urllib.request.Request(base + path, data=None if data is None else json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read().decode())
        except urllib.error.HTTPError as exc:
            return json.loads(exc.read().decode())

    try:
        st = call("/api/workbench/state")
        assert st["ok"] and st["ui_write_workbench"] and st["pure_config_ready"]
        assert set(["config-put", "config-delete", "config-list", "config-test"]).issubset(set(st["cli_write_commands"]))
        body, stream = _template(wb)
        assert call("/api/workbench/validate", {"body": body, "streams": [stream]})["ok"]
        assert call("/api/workbench/test", {"body": body})["ok"]
        saved = call("/api/workbench/body", {"body": body, "streams": [stream], "apply": True})
        assert saved["ok"] and saved.get("apply_requested") and calls == [1]
        st2 = call("/api/workbench/state")
        assert "probe.rsi14" in {b["id"] for b in st2["bodies"]} and "sdk.factor.rsi14" in st2["generated_refs"]
        assert call("/api/workbench/apply", {})["ok"] and len(calls) == 2
    finally:
        server.stop()


def test_cli_config_write_commands(tmp_workbench):
    wb, cfg_dir, art_dir = tmp_workbench
    body, stream = _template(wb)
    payload = tmp_workbench[1].parent / "payload.json"
    payload.write_text(json.dumps({"body": body, "streams": [stream]}, ensure_ascii=False), encoding="utf-8")
    cmd = [sys.executable, str(ROOT / "v2" / "cli.py")]
    base = ["--config-dir", str(cfg_dir), "--artifacts-dir", str(art_dir)]
    out = subprocess.run(cmd + ["config-list"] + base, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["ui_write_workbench"] is True
    out = subprocess.run(cmd + ["config-test", "--file", str(payload)] + base, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["ok"] is True
    out = subprocess.run(cmd + ["config-put", "--file", str(payload)] + base, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["ok"] is True
    assert (art_dir / "probe.rsi14.generated.py").exists()
    out = subprocess.run(cmd + ["config-delete", "--id", "probe.rsi14"] + base, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["ok"] is True


def test_pure_config_canvas_frame_contains_new_card(tmp_path):
    cfg_dir = tmp_path / "config"
    art_dir = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg_dir)
    art_dir.mkdir()
    wb = Workbench(cfg_dir, art_dir)
    runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    hot_sync(runtime)
    runtime["engine"].publish("meta.config.changes", runtime["engine"]._envelope("Command", "ConfigChange", "meta.self", runtime["config"], 1.0))
    for _ in range(6):
        runtime["engine"].tick()
        runtime["engine"].deliver()
    ids = []
    for frame in runtime["sink"].frames:
        for op in frame.get("ops", []):
            prim = op.get("primitive") or {}
            ids.append(prim.get("id") or op.get("id"))
    assert "card.probe.rsi14.frame" in ids and "card.probe.rsi14.title" in ids
