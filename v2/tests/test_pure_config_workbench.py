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
    # 纯配置运行期：生成产物是配置体的运行实现，临时配置必须随附产物（不再依赖手写 factory 回落）
    shutil.copytree(ARTIFACTS, art)
    return Workbench(cfg, art), cfg, art


def _template(wb):
    t = wb.templates()["rolling_indicator"]
    return json.loads(json.dumps(t["body"])), json.loads(json.dumps(t["stream"]))


APPROVALS = ["human:reviewer-a", "human:reviewer-b"]


def _publish(wb, bid):
    """发布向导：候选必须通过审批/门禁后原子切入活动配置。"""
    res = wb.publish_body(bid, approvals=APPROVALS, release_notes="test publish")
    assert res["ok"], res
    return res


def test_generated_executable_artifacts_present_and_loader_reads_them():
    rows = sorted(ARTIFACTS.glob("*.generated.py"))
    assert len(rows) == 17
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
    tested = wb.test_body(body, streams=[stream])
    assert tested["ok"] and tested["outputs_count"] == 17
    result = wb.put_body({"body": body, "streams": [stream], "test": True})
    assert result["ok"] and result.get("pending_publish"), result
    assert not (art_dir / "probe.rsi14.generated.py").exists()
    assert result["artifact"]["code_path"].endswith("probe.rsi14.generated.py")
    _publish(wb, "probe.rsi14")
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
    _publish(wb, "probe.rsi14")
    res = wb.delete_body("probe.rsi14")
    assert res["ok"] and res.get("pending_publish"), res
    # 候选阶段绝不删除活动体与产物
    assert (cfg_dir / "bodies" / "probe.rsi14").exists()
    assert list(art_dir.glob("probe.rsi14.generated.*"))
    _publish(wb, "probe.rsi14")
    assert not (cfg_dir / "bodies" / "probe.rsi14").exists()
    assert not list(art_dir.glob("probe.rsi14.generated.*"))


def test_hot_sync_adds_body_and_engine_computes_rsi(tmp_path):
    cfg_dir = tmp_path / "config"
    art_dir = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg_dir)
    shutil.copytree(ARTIFACTS, art_dir)
    wb = Workbench(cfg_dir, art_dir)
    runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
    assert "probe.rsi14" not in runtime["engine"].bodies
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    pub = wb.publish_body("probe.rsi14", approvals=["human:reviewer-a"])
    assert pub["ok"], pub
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
        assert call("/api/workbench/test", {"body": body, "streams": [stream]})["ok"]
        saved = call("/api/workbench/body", {"body": body, "streams": [stream], "apply": True})
        assert saved["ok"] and saved.get("pending_publish") and calls == []
        st2 = call("/api/workbench/state")
        assert "probe.rsi14" not in {b["id"] for b in st2["bodies"]}
        pube = call("/api/workbench/publish", {"id": "probe.rsi14", "approvals": APPROVALS, "release_notes": "api publish"})
        assert pube["ok"] and calls == [1] and pube.get("rollback_point") and pube.get("version")
        st3 = call("/api/workbench/state")
        assert "probe.rsi14" in {b["id"] for b in st3["bodies"]} and "sdk.factor.rsi14" in st3["generated_refs"]
        assert call("/api/workbench/apply", {})["ok"] and len(calls) == 1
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
    put_res = json.loads(out.stdout)
    assert put_res["ok"] is True and put_res.get("pending_publish") is True
    # 候选隔离：config-put 后活动产物尚未写入
    assert not (art_dir / "probe.rsi14.generated.py").exists()
    out = subprocess.run(cmd + ["config-publish", "--id", "probe.rsi14", "--approval", "human:reviewer-a", "--approval", "human:reviewer-b"] + base, capture_output=True, text=True)
    assert json.loads(out.stdout)["ok"] is True, out.stdout + out.stderr
    assert (art_dir / "probe.rsi14.generated.py").exists()
    out = subprocess.run(cmd + ["config-delete", "--id", "probe.rsi14"] + base, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)["ok"] is True and json.loads(out.stdout).get("pending_publish") is True
    # 删除候选阶段活动体保持存在
    assert (cfg_dir / "bodies" / "probe.rsi14").exists()


def test_pure_config_canvas_frame_contains_new_card(tmp_path):
    cfg_dir = tmp_path / "config"
    art_dir = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg_dir)
    shutil.copytree(ARTIFACTS, art_dir)
    wb = Workbench(cfg_dir, art_dir)
    runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    assert wb.publish_body("probe.rsi14", approvals=["human:reviewer-a"])["ok"]
    hs = hot_sync(runtime)
    assert hs["ok"], hs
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


# ============================================================================
# 行为契约 / 自测 / 测试门禁 / 孤儿流回收（R42 修复回归）
# ============================================================================
def _tick_body(wb):
    body, stream = _template(wb)
    body = json.loads(json.dumps(body))
    body["id"] = "probe.tickfix"
    body["fn"] = "verify.tickfix"
    body["params"] = {}
    body["state"] = {"schema": "probe.tickfix.state", "version": "1.0.0", "fields": ["cursor", "emitted", "skipped"]}
    body["subscribe"] = [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"}]
    body["produce"] = [{"stream": "probe.tickfix.out", "payload": "snapshot"}]
    body["timer"] = [{"kind": "pulse", "interval": 1, "end_time": "inf"}]
    body["behavior"] = {"kind": "tick_source", "input_kind": "TimerEvent", "output_kind": "BarEvent"}
    body["ui"] = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}, "timer": {"field": "timer"}}
    return body, [{"name": "probe.tickfix.out", "schema": "Bar", "payloadSemantics": "snapshot", "partitionKey": "symbol", "backpressure": "block", "capacity": 128}]


def _recorder_body(wb):
    body, _ = _template(wb)
    body = json.loads(json.dumps(body))
    body["id"] = "probe.recfix"
    body["fn"] = "verify.recfix"
    body["params"] = {"kind": "FactorEvent"}
    body["state"] = {"schema": "probe.recfix.state", "version": "1.0.0", "fields": ["schema", "version", "frames", "written", "skipped"]}
    body["subscribe"] = [{"stream": "market.bars", "filter": {"kind": "FactorEvent"}, "backpressure": "block"}]
    body["produce"] = []
    body["timer"] = []
    body["behavior"] = {"kind": "recorder"}
    body["ui"] = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}}
    return body, []


def test_behavior_semantics_required_for_all_kinds(tmp_workbench):
    wb, cfg_dir, _ = tmp_workbench
    tick, tick_streams = _tick_body(wb)
    assert wb.validate_payload({"body": tick, "streams": tick_streams})["ok"]
    assert wb.test_body(tick, streams=tick_streams)["ok"] is True
    # tick_source 必须有 timer：无 timer 是永远不触发的空壳，必须被拒
    dead = json.loads(json.dumps(tick))
    dead["id"] = "probe.deadfix"
    dead["timer"] = []
    dead["ui"].pop("timer")
    val = wb.validate_payload({"body": dead, "streams": tick_streams})
    assert val["ok"] is False and any("timer" in str(p.get("detail", "")) or "timer" in str(p.get("rule", "")) for p in val["problems"]) or any("timer" in str(e) for e in (val.get("operator_layer", {}) or {}).get("errors", [])), val
    assert wb.put_body({"body": dead, "streams": tick_streams})["ok"] is False
    assert not (cfg_dir / "bodies" / "probe.deadfix").exists()
    # recorder 是合法行为，自测不得再套 rolling_indicator 的输出条数公式
    rec, rec_streams = _recorder_body(wb)
    assert wb.validate_payload({"body": rec, "streams": rec_streams})["ok"]
    assert wb.test_body(rec, streams=rec_streams)["ok"] is True
    # rolling_indicator 的 behavior.window 有效，params 不写 window 时自测也必须用 behavior.window
    body, stream = _template(wb)
    body["params"] = {}
    assert wb.test_body(body, streams=[stream])["ok"] is True and wb.test_body(body, streams=[stream])["outputs_count"] == 17


def test_behavior_output_stream_must_match_produce_stream(tmp_workbench):
    wb, cfg_dir, _ = tmp_workbench
    body, stream = _template(wb)
    stream = json.loads(json.dumps(stream)); stream["name"] = "factor.good"
    body = json.loads(json.dumps(body))
    body["id"] = "probe.badout"; body["fn"] = "sdk.factor.badout"
    body["produce"] = [{"stream": "factor.good", "payload": "snapshot"}]
    body["behavior"]["output_stream"] = "factor.ghost"
    val = wb.validate_payload({"body": body, "streams": [stream]})
    assert val["ok"] is False and val["problems"], val
    assert wb.put_body({"body": body, "streams": [stream]})["ok"] is False
    assert not (cfg_dir / "bodies" / "probe.badout").exists()
    # params.window 是运行期参数覆盖（既有 designer/lifecycle 契约允许修改），不要求等于 behavior.window 默认值；
    # 自测必须按有效参数（params.window 优先）推导期望窗口，不得误报失败。
    mismatch = json.loads(json.dumps(body))
    mismatch["produce"][0]["stream"] = "factor.good"
    mismatch["behavior"]["output_stream"] = "factor.good"
    mismatch["behavior"]["window"] = 14
    mismatch["params"] = {"window": 5}
    val2 = wb.validate_payload({"body": mismatch, "streams": [stream]})
    assert val2["ok"], val2
    assert wb.test_body(mismatch, streams=[stream])["ok"] is True


def test_put_body_test_failure_blocks_commit(tmp_workbench, monkeypatch):
    wb, cfg_dir, art_dir = tmp_workbench
    body, stream = _template(wb)
    body = json.loads(json.dumps(body)); body["id"] = "probe.testgate"; body["fn"] = "sdk.factor.testgate"
    stream = json.loads(json.dumps(stream)); stream["name"] = "factor.testgate"
    body["produce"] = [{"stream": "factor.testgate", "payload": "snapshot"}]
    body["behavior"]["output_stream"] = "factor.testgate"
    monkeypatch.setattr(wb, "test_body", lambda raw, **kw: {"ok": False, "detail": {"diff": ["forced failure"]}})
    res = wb.put_body({"body": body, "streams": [stream], "test": True})
    assert res["ok"] is False and res.get("stage") == "test"
    assert not (cfg_dir / "bodies" / "probe.testgate").exists()
    assert not (art_dir / "probe.testgate.generated.py").exists()
    assert wb.lifecycle.state_of("probe.testgate") in ("", "Draft", None) or wb.lifecycle.state_of("probe.testgate") != "Generated"


def test_delete_body_removes_orphan_stream_contract(tmp_workbench):
    wb, cfg_dir, _ = tmp_workbench
    body, stream = _template(wb)
    body = json.loads(json.dumps(body)); body["id"] = "probe.orphan"; body["fn"] = "sdk.factor.orphan"
    stream = json.loads(json.dumps(stream)); stream["name"] = "factor.orphan"
    body["produce"] = [{"stream": "factor.orphan", "payload": "snapshot"}]
    body["behavior"]["output_stream"] = "factor.orphan"
    assert wb.put_body({"body": body, "streams": [stream]})["ok"]
    _publish(wb, "probe.orphan")
    assert (cfg_dir / "bodies" / "probe.orphan").exists() and (cfg_dir / "streams" / "factor.orphan.yaml").exists()
    dres = wb.delete_body("probe.orphan")
    assert dres["ok"] and dres.get("pending_publish")
    assert (cfg_dir / "streams" / "factor.orphan.yaml").exists()
    _publish(wb, "probe.orphan")
    assert not (cfg_dir / "streams" / "factor.orphan.yaml").exists()
    # 被其他体引用的流不得误删
    assert wb.delete_body("probe.rsi14")["ok"] if (cfg_dir / "bodies/probe.rsi14").exists() else True
    assert (cfg_dir / "streams" / "market.bars.yaml").exists()


def test_signal_pool_template_uses_body_streams_and_child_ids(tmp_workbench):
    import yaml
    wb, cfg_dir, art_dir = tmp_workbench
    base = yaml.safe_load((CONFIG / "bodies/signal_pool/body.yaml").read_text(encoding="utf-8"))
    b = json.loads(json.dumps(base))
    b["id"] = "probe.poolx"
    b["state"]["schema"] = "probe.poolx.state"
    b["subscribe"] = [
        {"stream": "market.bars", "filter": None, "backpressure": "block"},
        {"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"},
        {"stream": "probe.poolx.commands", "filter": {"kind": "PoolCommand"}, "backpressure": "block"},
    ]
    b["produce"] = [
        {"stream": "probe.poolx.commands", "payload": "command"},
        {"stream": "probe.poolx.events", "payload": "command"},
        {"stream": "probe.poolx.drain", "payload": "snapshot"},
    ]
    ch_feed, ch_drain = b["children"][0], b["children"][1]
    ch_feed["id"] = "probe.poolx.feed"; ch_feed["state"]["schema"] = "probe.poolx.feed.state"
    ch_feed["subscribe"][0]["stream"] = "probe.poolx.commands"; ch_feed["produce"][0]["stream"] = "probe.poolx.events"
    ch_drain["id"] = "probe.poolx.drain"; ch_drain["state"]["schema"] = "probe.poolx.drain.state"
    ch_drain["subscribe"][0]["stream"] = "probe.poolx.events"
    streams = [
        {"name": "probe.poolx.commands", "schema": "PoolCommand", "payloadSemantics": "command", "partitionKey": "poolId", "backpressure": "block", "capacity": 1024},
        {"name": "probe.poolx.events", "schema": "PoolEvent", "payloadSemantics": "command", "partitionKey": "poolId", "backpressure": "block", "capacity": 2048},
        {"name": "probe.poolx.drain", "schema": "PoolEvent", "payloadSemantics": "snapshot", "partitionKey": "poolId", "backpressure": "block", "capacity": 2048},
    ]
    val = wb.validate_payload({"body": b, "streams": streams})
    assert val["ok"], val
    put_pool = wb.put_body({"body": b, "streams": streams})
    assert put_pool["ok"], put_pool
    code = (Path(put_pool["candidate_dir"]) / "artifacts" / "probe.poolx.generated.py").read_text(encoding="utf-8")
    assert "probe.poolx.events" in code and "probe.poolx.drain" in code
    assert "pool.signals" not in code and "pool.command.feed.state" not in code and "pool.drain.state" not in code
    assert "probe.poolx.feed.state" in code and "probe.poolx.drain.state" in code

def test_missing_ui_is_rejected_not_autofilled(tmp_workbench):
    """设计纲要：ui 必填（缺失或为空不生成）；normalize 不得静默补齐 ui。"""
    wb, cfg_dir, _ = tmp_workbench
    body, streams = _tick_body(wb)
    body = json.loads(json.dumps(body)); body["id"] = "probe.no_ui_fix"; body["fn"] = "sdk.fix.no_ui"
    body["produce"] = [{"stream": "probe.no_ui_fix.out", "payload": "snapshot"}]
    streams = [dict(streams[0], name="probe.no_ui_fix.out")]
    body.pop("ui", None)
    val = wb.validate_payload({"body": body, "streams": streams})
    assert val["ok"] is False and any(p.get("rule") == "R7" for p in val.get("problems", [])), val
    put = wb.put_body({"body": body, "streams": streams})
    assert put["ok"] is False
    assert not (cfg_dir / "bodies" / "probe.no_ui_fix").exists()


def test_dashboard_view_requires_filter_kind(tmp_workbench):
    """dashboard_view 需按事件 kind 映射到视图格；订阅项无 filter.kind 会永不渲染，必须拒绝。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    dash = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/dashboard_view/body.yaml").read_text(encoding="utf-8"))))
    dash["id"] = "probe.dash_nofilter"
    dash["subscribe"] = [{"stream": "market.bars", "filter": None, "backpressure": "block"}]
    dash["produce"] = [{"stream": "probe.dash_nofilter.frames", "payload": "snapshot"}]
    streams = [{"name": "probe.dash_nofilter.frames", "schema": "RenderFrame", "payloadSemantics": "snapshot",
                "partitionKey": "none", "backpressure": "block", "capacity": 64}]
    val = wb.validate_payload({"body": dash, "streams": streams})
    assert val["ok"] is False and any("filter.kind" in str(p.get("detail", "")) for p in val.get("problems", []) + (val.get("operator_layer") or {}).get("errors", [])), val
    put = wb.put_body({"body": dash, "streams": streams})
    assert put["ok"] is False
    assert not (cfg_dir / "bodies" / "probe.dash_nofilter").exists()

def test_same_fn_multiple_bodies_bind_own_generated_artifact(tmp_workbench):
    """设计 v21 同位素：同 fn 引用可多体存在；运行期每个体必须绑定自己的生成物与参数。"""
    wb, cfg_dir, art_dir = tmp_workbench
    b1, st = _tick_body(wb)
    b1 = json.loads(json.dumps(b1)); b1["id"] = "probe.same1"; b1["fn"] = "verify.shared_fn"
    b1["produce"] = [{"stream": "probe.same1.out", "payload": "snapshot"}]
    s1 = [dict(st[0], name="probe.same1.out")]
    b2 = json.loads(json.dumps(b1)); b2["id"] = "probe.same2"
    b2["produce"] = [{"stream": "probe.same2.out", "payload": "snapshot"}]
    s2 = [dict(st[0], name="probe.same2.out")]
    r1 = wb.put_body({"body": b1, "streams": s1})
    assert r1["ok"], r1
    assert wb.publish_body("probe.same1", approvals=["human:reviewer-a"])["ok"]
    r2 = wb.put_body({"body": b2, "streams": s2})
    assert r2["ok"], r2
    assert wb.publish_body("probe.same2", approvals=["human:reviewer-a"])["ok"]
    now = [1000.0]
    rt = spawn(clock=lambda: now[0], config_dir=cfg_dir, artifacts_dir=art_dir)
    for _ in range(2):
        now[0] += 1.0
        rt["engine"].tick()
        for _ in range(4):
            rt["engine"].deliver()
    pairs = {(d.get("from"), d.get("stream")) for d in rt["engine"].deliveries}
    assert ("probe.same1", "probe.same1.out") in pairs, pairs
    assert ("probe.same2", "probe.same2.out") in pairs, pairs

def test_stream_contract_invalid_fields_rejected(tmp_workbench):
    """流契约非法背压策略/容量必须在 Workbench 校验阶段拒绝，不得落盘后才在 spawn declare 崩溃。"""
    wb, cfg_dir, _ = tmp_workbench
    body, streams = _tick_body(wb)
    for key, bad in (("backpressure", "bogus"), ("capacity", 0), ("capacity", -1), ("pendingCapacity", 0)):
        b = json.loads(json.dumps(body)); b["id"] = f"probe.badstream.{key}"; b["fn"] = f"verify.badstream.{key}"
        st = dict(streams[0], name=f"probe.badstream.{key}.out")
        b["produce"] = [{"stream": st["name"], "payload": "snapshot"}]
        st[key] = bad
        val = wb.validate_payload({"body": b, "streams": [st]})
        assert val["ok"] is False and val.get("problems"), (key, bad, val)
        put = wb.put_body({"body": b, "streams": [st]})
        assert put["ok"] is False
        assert not (cfg_dir / "streams" / f"{st['name']}.yaml").exists()


def test_subscribe_backpressure_mismatch_rejected(tmp_workbench):
    """订阅项声明的背压必须与流契约一致；不一致或非法策略必须在 Workbench 校验阶段拒绝。"""
    wb, cfg_dir, _ = tmp_workbench
    body, _ = _tick_body(wb)
    for idx, bad in enumerate(("drop", "bogus")):
        b = json.loads(json.dumps(body)); b["id"] = f"probe.subbad{idx}"; b["fn"] = f"verify.subbad{idx}"
        for it in b["subscribe"]:
            if it["stream"] == "engine.to_bus":
                it["backpressure"] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(p.get("rule") == "WB-BP" for p in val.get("problems", [])), val
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.subbad{idx}").exists()


def test_dashboard_requires_pad_mapping_for_subscribed_kinds(tmp_workbench):
    """dashboard_view 自定义 pad_map 必须覆盖全部已订阅事件 kind，否则 validate 不得放行永不渲染的配置。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    dash = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/dashboard_view/body.yaml").read_text(encoding="utf-8"))))
    dash["id"] = "probe.dash_padmiss"; dash["produce"] = [{"stream": "probe.dash_padmiss.frames", "payload": "snapshot"}]
    dash["behavior"] = {"kind": "dashboard_view", "output_kind": "RenderFrame", "pad_map": {"FactorEvent": "ma20"}}
    streams = [{"name": "probe.dash_padmiss.frames", "schema": "RenderFrame", "payloadSemantics": "snapshot",
                "partitionKey": "none", "backpressure": "block", "capacity": 64}]
    val = wb.validate_payload({"body": dash, "streams": streams})
    assert val["ok"] is False and any("pad_map" in str(p.get("detail", "")) or "映射" in str(p.get("detail", "")) for p in val.get("problems", [])), val
    assert wb.put_body({"body": dash, "streams": streams})["ok"] is False
    assert not (cfg_dir / "bodies" / "probe.dash_padmiss").exists()

def test_rolling_trigger_kind_and_params_validation(tmp_workbench):
    """第1轮：rolling_indicator 自定义 trigger_kind/input_field 自测应适配；params.window 必须为 >=2 整数；过滤 kind 与 trigger_kind 冲突必须拒绝。"""
    wb, cfg_dir, _ = tmp_workbench
    b, stream = _template(wb)
    b = json.loads(json.dumps(b)); b["id"] = "probe.roll_custom"; b["fn"] = "verify.roll_custom"
    b["params"]["window"] = 5
    b["behavior"]["window"] = 5
    b["behavior"]["trigger_kind"] = "CustomTickEvent"
    b["behavior"]["input_field"] = "close"
    st = dict(stream, name=b["behavior"]["output_stream"])
    assert wb.validate_payload({"body": b, "streams": [st]})["ok"] is True
    tb = wb.test_body(b, streams=[st])
    assert tb["ok"] is True and tb.get("outputs_count") == tb.get("expected_outputs") == 26, tb
    for bad in (0, 1, -3, "abc", True):
        badb = json.loads(json.dumps(b)); badb["id"] = f"probe.roll_bad_{str(bad).replace('-', 'n')}"
        badb["params"]["window"] = bad
        val = wb.validate_payload({"body": badb, "streams": [st]})
        assert val["ok"] is False and val.get("problems"), (bad, val)
    mismatch = json.loads(json.dumps(b)); mismatch["id"] = "probe.roll_mismatch"
    mismatch["subscribe"] = [{"stream": "market.bars", "filter": {"kind": "BarEvent"}, "backpressure": "block"}]
    val = wb.validate_payload({"body": mismatch, "streams": [st]})
    assert val["ok"] is False and any("trigger_kind" in str(p.get("detail", "")) for p in val.get("problems", [])), val

def test_signal_source_params_validation(tmp_workbench):
    """第2轮：signal_source 的 arm_at/angle/gain 类型与范围必须在 validate 阶段校验。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/src.signal/body.yaml").read_text(encoding="utf-8"))))
    for idx, (key, bad) in enumerate((("arm_at", -1), ("arm_at", "x"), ("arm_at", True), ("angle", "x"), ("gain", "x"), ("angle", True))):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.sigbad{idx}"; b["fn"] = f"verify.sigbad{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.sigbad{idx}").exists()

def test_delay_feedback_params_validation(tmp_workbench):
    """第3轮：delay_feedback 的 delay/capacity 必须是正整数，非法类型或非正值不得过校验。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/delay_feedback/body.yaml").read_text(encoding="utf-8"))))
    for idx, (key, bad) in enumerate((("delay", -1), ("delay", 0), ("delay", "x"), ("delay", True), ("capacity", 0), ("capacity", -2), ("capacity", "x"))):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.delaybad{idx}"; b["fn"] = f"verify.delaybad{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.delaybad{idx}").exists()

def test_materializer_params_validation(tmp_workbench):
    """第4轮：materializer 的 snapshot_every 必须是 >=1 整数，include_meta 必须是布尔值。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/materializer/body.yaml").read_text(encoding="utf-8"))))
    for idx, (key, bad) in enumerate((("snapshot_every", 0), ("snapshot_every", -2), ("snapshot_every", "x"), ("snapshot_every", True), ("include_meta", "yes"), ("include_meta", 1))):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.matbad{idx}"; b["fn"] = f"verify.matbad{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.matbad{idx}").exists()

def test_dashboard_params_validation(tmp_workbench):
    """第5轮：dashboard_view 的 ma_window/capacity 参数类型范围与 pads 映射容器类型必须校验。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/dashboard_view/body.yaml").read_text(encoding="utf-8"))))
    cases = [("params", "ma_window", 0), ("params", "ma_window", "x"), ("params", "capacity", 0), ("params", "capacity", "x"),
             ("behavior", "pads_order", "ma20,pool"), ("behavior", "pad_map", ["FactorEvent"]), ("behavior", "pad_sources", "x")]
    for idx, (where, key, bad) in enumerate(cases):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.dashbad{idx}"; b["fn"] = f"verify.dashbad{idx}"
        if where == "params": b["params"][key] = bad
        else: b["behavior"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (where, key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.dashbad{idx}").exists()

def test_recorder_kind_consistency_validation(tmp_workbench):
    """第6轮：recorder 的 params.kind 必须非空字符串，且不得与订阅 filter.kind 冲突（否则永不记录）。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/materializer.record/body.yaml").read_text(encoding="utf-8"))))
    cases = [("params", "kind", "BogusEvent"), ("params", "kind", ""), ("params", "kind", 3)]
    for idx, (where, key, bad) in enumerate(cases):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.recbad{idx}"; b["fn"] = f"verify.recbad{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) or "filter.kind" in str(p.get("detail", "")) for p in val.get("problems", [])), (key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.recbad{idx}").exists()

def test_factor_sink_path_validation(tmp_workbench):
    """第7轮：factor_sink 的 params.path 必须是非空字符串且不能指向目录。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/sink.factor/body.yaml").read_text(encoding="utf-8"))))
    for idx, bad in enumerate(("", "   ", 123, str(cfg_dir))):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.sinkbad{idx}"; b["fn"] = f"verify.sinkbad{idx}"
        b["params"]["path"] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any("path" in str(p.get("detail", "")) for p in val.get("problems", [])), (bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.sinkbad{idx}").exists()

def test_tick_and_delta_source_params_validation(tmp_workbench):
    """第8轮：tick_source 的 base/drift/wave 必须为数字、symbol 非空；delta_source 的 symbol 非空字符串。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    tick = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/tick_source/body.yaml").read_text(encoding="utf-8"))))
    delta = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/delta.gen/body.yaml").read_text(encoding="utf-8"))))
    cases = [(tick, "probe.tickbad", k, bad) for k, bad in (("base", "x"), ("drift", "x"), ("wave", None), ("base", True), ("symbol", ""), ("symbol", 7))]
    cases += [(delta, "probe.deltabad", k, bad) for k, bad in (("symbol", ""), ("symbol", 7))]
    for idx, (base, prefix, key, bad) in enumerate(cases):
        b = json.loads(json.dumps(base)); b["id"] = f"{prefix}{idx}"; b["fn"] = f"verify.{prefix}{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (prefix, key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"{prefix}{idx}").exists()

def test_signal_pool_params_validation(tmp_workbench):
    """第9轮：signal_pool 的 capacity/stay 必须是 >=1 整数（类型错误与 0 必须在 validate 拒绝）。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    base = json.loads(json.dumps(yaml.safe_load((CONFIG / "bodies/signal_pool/body.yaml").read_text(encoding="utf-8"))))
    for idx, (key, bad) in enumerate((("capacity", 0), ("capacity", -1), ("capacity", "x"), ("capacity", True), ("stay", 0), ("stay", "x"))):
        b = json.loads(json.dumps(base)); b["id"] = f"probe.poolbad{idx}"; b["fn"] = f"verify.poolbad{idx}"
        b["params"][key] = bad
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (key, bad, val)
        assert wb.put_body({"body": b})["ok"] is False
        assert not (cfg_dir / "bodies" / f"probe.poolbad{idx}").exists()

def test_fixed_consumer_filter_and_params_type_validation(tmp_workbench):
    """第10轮：exec_order/factor_perf/test_runner 必须订阅各自消费的事件类型；params 必须是映射。"""
    import yaml
    wb, cfg_dir, _ = tmp_workbench
    cases = [("exec.order", "SignalEvent"), ("factor.perf", "OrderEvent"), ("test.runner", "TestRequest")]
    for idx, (name, expect) in enumerate(cases):
        base = json.loads(json.dumps(yaml.safe_load((CONFIG / f"bodies/{name}/body.yaml").read_text(encoding="utf-8"))))
        # 1) 过滤 kind 错误 -> 拒绝
        for j, bad_kind in enumerate((None, "TimerEvent")):
            b = json.loads(json.dumps(base)); b["id"] = f"probe.fixedbad{idx}_{j}"; b["fn"] = f"verify.fixedbad{idx}_{j}"
            if b.get("subscribe"):
                b["subscribe"][0]["filter"] = None if bad_kind is None else {"kind": bad_kind}
            val = wb.validate_payload({"body": b})
            assert val["ok"] is False and any(expect in str(p.get("detail", "")) for p in val.get("problems", [])), (name, bad_kind, val)
        # 2) params 非映射 -> 拒绝
        b = json.loads(json.dumps(base)); b["id"] = f"probe.fixedbad{idx}_p"; b["fn"] = f"verify.fixedbad{idx}_p"
        b["params"] = ["bad"]
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any("params" in str(p.get("detail", "")) for p in val.get("problems", [])), (name, val)

def test_g5_current_publish_gate_snapshot_and_delete_flow(tmp_path):
    """ARCH-07 回归：G5 现行流程必须是 put→publish→hot_sync；含真实快照恢复与删除后它体继续跑。"""
    cfg_dir = tmp_path / "config"
    art_dir = tmp_path / "artifacts"
    shutil.copytree(CONFIG, cfg_dir)
    shutil.copytree(ARTIFACTS, art_dir)
    wb = Workbench(cfg_dir, art_dir)
    runtime = spawn(clock=lambda: 1.0, config_dir=cfg_dir, artifacts_dir=art_dir)
    body, stream = _template(wb)
    assert wb.put_body({"body": body, "streams": [stream], "test": True})["ok"]
    assert not (art_dir / "probe.rsi14.generated.py").exists()
    # 候选未发布：hot_sync 不得静默应用；发布后才能进入活动配置
    pre = hot_sync(runtime)
    assert "probe.rsi14" not in runtime["engine"].bodies and "probe.rsi14" not in pre.get("changed", [])
    assert wb.publish_body("probe.rsi14", approvals=APPROVALS)["ok"]
    hot = hot_sync(runtime)
    assert hot.get("ok") and "probe.rsi14" in hot.get("changed", [])
    eng = runtime["engine"]
    for i in range(20):
        eng.publish("market.bars", eng._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
    eng.deliver()
    assert eng.bodies["probe.rsi14"].state["count"] == 20
    # 真实快照/恢复：推进到 25 后恢复回 20
    eng.snapshot()
    for i in range(20, 25):
        eng.publish("market.bars", eng._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
    eng.deliver()
    assert eng.bodies["probe.rsi14"].state["count"] == 25
    eng.restore()
    assert eng.bodies["probe.rsi14"].state["count"] == 20
    # 删除它别的还能跑：delete→publish→hot_sync 后 probe 移除，factor_calc 继续消费真实数据
    before_other = eng.bodies["factor_calc"].state.get("count")
    assert wb.delete_body("probe.rsi14")["ok"]
    assert wb.publish_body("probe.rsi14", approvals=APPROVALS)["ok"]
    assert hot_sync(runtime).get("ok")
    assert "probe.rsi14" not in eng.bodies and "factor_calc" in eng.bodies
    for i in range(25, 30):
        eng.publish("market.bars", eng._envelope("Event", "BarEvent", "tick_source", {"symbol": "X", "seq": i, "price": 100 + i}, 1.0))
    eng.deliver()
    assert eng.bodies["factor_calc"].state.get("count") >= before_other



def test_g5_probe_g2_uses_three_layer_static_paths_and_result_matches_current_tree():
    """VERDICT-103 N1 / M59-03 防漂移：G5 探针必须读 R59 三层新路径、递归 JS、结果件与当前树一致。"""
    import importlib.util
    probe_path = ROOT / "v2/evidence/pure-config-g5-20261228/probe_pure_config_g5.py"
    src = probe_path.read_text(encoding="utf-8")
    assert 'terminal/static/index.html' not in src and 'static/workbench.js' not in src
    spec = importlib.util.spec_from_file_location("probe_pure_config_g5_under_test", probe_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    current = mod.collect_g2_ui(ROOT)
    assert current["entry_html"] == "v2/terminal/static/design_workbench/index.html"
    assert current["entry_workbench_js"] == "v2/terminal/static/design_workbench/workbench.js"
    assert current["button"] is True and current["overlay"] is True and current["ui_api_route_parity"] is True
    expected_js = [
        "v2/terminal/static/design_workbench/design-view.js",
        "v2/terminal/static/design_workbench/design-workbench.js",
        "v2/terminal/static/design_workbench/workbench.js",
        "v2/terminal/static/living_manual/living-system.js",
        "v2/terminal/static/renderer/terminal.js",
    ]
    assert current["js_files_scanned"] == expected_js
    ev = json.loads((probe_path.parent / "probe-result-g5.json").read_text(encoding="utf-8"))
    assert ev["pure_config_ready"] is True and ev["blockers"] == []
    assert ev["g2_ui"] == current
