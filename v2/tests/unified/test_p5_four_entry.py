"""P5/G6：UI/CLI/AI/API 四入口独立进程经同一 Definition API/事务/生命周期产出同 plan/artifact/config 哈希。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
WORKER = ROOT / "v2/tools/unified_entry.py"


def _write(p: Path, d):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(yaml.safe_dump(d, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path):
    _write(root / "streams/in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams/out.yaml", {"name": "out", "schema": "Out", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "bodies/g1/body.yaml", {
        "id": "g1", "role": "算子", "version": "1.0.0", "fn": "operator.window_guard", "params": {"limit": 4},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}],
        "ui": {"title": "G1"}, "pos": {"x": 100, "y": 100},
    })


def test_four_entries_independent_processes_same_hashes_and_lifecycle_source(tmp_path):
    results = {}
    payload = {"body_id": "g1", "patch": {"params": {"limit": 11}}}
    for entry in ("cli", "api", "ai", "ui"):
        wd = tmp_path / entry; cfg = wd / "cfg"; _cfg(cfg)
        pf = wd / "payload.json"; pf.parent.mkdir(parents=True, exist_ok=True)
        pf.write_text(json.dumps(payload), encoding="utf-8")
        cp = subprocess.run([sys.executable, str(WORKER), "--entry", entry, "--config-dir", str(cfg),
                             "--payload-file", str(pf)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        assert cp.returncode == 0, (entry, cp.stdout[-500:], cp.stderr[-500:])
        out = json.loads(cp.stdout.strip().splitlines()[-1])
        assert out["ok"] is True, out
        results[entry] = out
    # 四入口同配置 → 同 plan_hash / artifact_hash / 最终配置摘要
    for field in ("plan_hash", "artifact_hash", "config_digest"):
        vals = {e: results[e][field] for e in results}
        assert len(set(vals.values())) == 1, (field, vals)
        assert all(vals.values()), vals
    # 生命周期六态顺序到 Published，入口来源真实记录；未跳级
    src_map = {"cli": "cli", "api": "api", "ai": "agent", "ui": "ui"}
    for entry, out in results.items():
        lc = out["lifecycle"]
        assert lc["state"] == "Published", (entry, lc)
        assert [a["to"] for a in lc["history"]] == ["Draft", "Validated", "Generated", "Tested", "Published"], lc
        assert all(a["source"] == src_map[entry] for a in lc["history"]), lc
        assert out["source"] == src_map[entry]
        assert [s["method"] for s in out["steps"]] == ["updateDefinition", "validateDefinition", "generateArtifacts", "testDefinition", "publishDefinition"]
    # 独立进程 pid 互不相同
    assert len({out["pid"] for out in results.values()}) == 4


def test_definition_api_rejects_skip_ai_forbidden_and_direct_publish(tmp_path):
    from v2.meta.definition_api import DefinitionAPI
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    api = DefinitionAPI(s, source="api", actor="api-user")
    # 跳级：未 Validated 直接 Generated / 未 Tested 直接 Published 被拒绝且不推进生命周期
    g = api.generateArtifacts("g1")
    assert g["ok"] is False and g["lifecycle"]["state"] is None
    p = api.publishDefinition("g1")
    assert p["ok"] is False
    assert api.validateDefinition("g1")["ok"] is True
    assert api.getLifecycle("g1")["lifecycle"]["state"] == "Validated"
    # AI 白名单：不能触及 core/engine/artifact/exec 等旁路字段
    ai = DefinitionAPI(s, source="ai", actor="ai-user")
    bad = ai.updateDefinition("g1", {"core": "x"})
    assert bad["ok"] is False and any("白名单" in i or "不在白名单" in i for i in (bad.get("issues") or []))
    # 正常顺序后发布并归档
    assert api.generateArtifacts("g1")["ok"] is True
    assert api.testDefinition("g1")["ok"] is True
    assert api.publishDefinition("g1")["ok"] is True
    assert api.archiveDefinition("g1", "superseded")["ok"] is True
    lc = api.getLifecycle("g1")["lifecycle"]
    assert lc["state"] == "Archived"
    assert [a["to"] for a in lc["history"]] == ["Draft", "Validated", "Generated", "Tested", "Published", "Archived"]


def test_definition_change_reports_diff_impact_risks_and_post_publish_edit_opens_new_draft(tmp_path):
    from v2.meta.definition_api import DefinitionAPI
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    api = DefinitionAPI(s, source="api", actor="api-user")
    r = api.updateDefinition("g1", {"params": {"limit": 8}}, reason="tune window")
    assert r["ok"] is True
    assert r["lifecycle"]["state"] == "Draft"
    ch = r["change"]
    assert ch["action"] == "update" and ch["reason"] == "tune window"
    assert any(d["field"] == "params" and d["before"]["limit"] == 4 and d["after"]["limit"] == 8 for d in ch["diff"])
    assert ch["impact"]["plan_hash_before"] != ch["impact"]["plan_hash_after"]
    assert any("参数" in x for x in ch["risks"])
    assert any(a["action"] == "definition_update" for a in s.audit("definition_update")["rows"])
    for step in (api.validateDefinition, api.generateArtifacts, api.testDefinition, api.publishDefinition):
        assert step("g1")["ok"] is True
    # 已发布定义修改：新开 Draft 版本，旧版本的校验/测试/发布证据不可复用
    r2 = api.updateDefinition("g1", {"params": {"limit": 12}}, reason="post publish adjust")
    assert r2["ok"] is True
    lc = r2["lifecycle"]
    assert lc["state"] == "Draft" and lc["version"] == 2 and lc["item_id"] == "g1@v2"
    assert [a["to"] for a in lc["history"]] == ["Draft"]
    assert any("已发布版本变更" in x for x in r2["change"]["risks"])
    stale = api.publishDefinition("g1")
    assert stale["ok"] is False and any("必须先 Tested" in x for x in stale["issues"])
    for step in (api.validateDefinition, api.generateArtifacts, api.testDefinition, api.publishDefinition):
        assert step("g1")["ok"] is True
    assert api.getLifecycle("g1")["lifecycle"]["version"] == 2
    # 删除：diff/影响/风险/理由入审计，发布版本转 Archived
    d = api.deleteDefinition("g1", "retired by owner")
    assert d["deleted"] is True and d["change"]["action"] == "delete" and d["change"]["reason"] == "retired by owner"
    assert d["ok"] is False and d.get("issues")
    assert any(x["field"] == "id" and x["after"] is None for x in d["change"]["diff"])
    assert "affected_subscriptions" in d["change"]["impact"]
    assert any("删除定义" in x for x in d["change"]["risks"])
    assert d["lifecycle"]["state"] == "Archived"
    assert any(a["action"] == "definition_delete" for a in s.audit("definition_delete")["rows"])


def _free_port_pair():
    import socket
    for port in range(22000, 26000):
        socks = []
        try:
            for p in (port, port + 1):
                s = socket.socket(); s.bind(("127.0.0.1", p)); socks.append(s)
            return port
        except OSError:
            continue
        finally:
            for s in socks:
                s.close()
    raise RuntimeError("no free port pair")


def test_cli_terminal_and_legacy_worker_all_route_through_definition_api(tmp_path):
    import types
    import urllib.request
    from v2.terminal.server import ExportSink, TerminalServer
    payload = {"body_id": "g1", "patch": {"params": {"limit": 7}}}
    pf = tmp_path / "payload.json"; pf.write_text(json.dumps(payload), encoding="utf-8")
    # 1) v2/cli.py definition
    cfg1 = tmp_path / "cfg-cli"; _cfg(cfg1)
    cp = subprocess.run([sys.executable, str(ROOT / "v2/cli.py"), "definition", "--config-dir", str(cfg1),
                         "--payload-file", str(pf)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert cp.returncode == 0, cp.stdout[-400:] + cp.stderr[-400:]
    out1 = json.loads(cp.stdout.strip().splitlines()[-1])
    assert out1["ok"] is True and out1["source"] == "cli"
    assert out1["lifecycle"]["state"] == "Published"
    assert all(a["source"] == "cli" for a in out1["lifecycle"]["history"])
    # 2) terminal/server.py /api/definition
    cfg2 = tmp_path / "cfg-http"; _cfg(cfg2)
    port = _free_port_pair()
    srv = TerminalServer(ExportSink(), port=port, workbench=types.SimpleNamespace(config_dir=cfg2)).start()
    try:
        url = f"http://127.0.0.1:{port}/api/definition"
        req = urllib.request.Request(url, data=json.dumps({**payload, "method": "runPipeline", "source": "api",
                                                           "actor": "http-user"}).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=60) as resp:
            out2 = json.loads(resp.read().decode("utf-8"))
        assert out2["ok"] is True and out2["source"] == "api"
        assert out2["lifecycle"]["state"] == "Published"
        assert all(a["source"] == "api" for a in out2["lifecycle"]["history"])
    finally:
        srv.stop()
    # 3) legacy tools/four_entry_worker.py now delegates to unified Definition API pipeline
    cfg3 = tmp_path / "cfg-worker"; _cfg(cfg3)
    cp2 = subprocess.run([sys.executable, str(ROOT / "v2/tools/four_entry_worker.py"), "--entry", "cli",
                          "--config-dir", str(cfg3), "--payload-file", str(pf)],
                         cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert cp2.returncode == 0, cp2.stdout[-400:] + cp2.stderr[-400:]
    out3 = json.loads(cp2.stdout.strip().splitlines()[-1])
    assert out3["ok"] is True and out3["lifecycle"]["state"] == "Published"
