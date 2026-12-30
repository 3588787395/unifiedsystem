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
    # AI 入口真实白名单：越界字段被拒绝且不泄漏写事务
    bad_wd = tmp_path / "ai_bad"; bad_cfg = bad_wd / "cfg"; _cfg(bad_cfg)
    bad_pf = bad_wd / "payload.json"; bad_pf.parent.mkdir(parents=True, exist_ok=True)
    bad_pf.write_text(json.dumps({"body_id": "g1", "patch": {"artifact": "x"}}), encoding="utf-8")
    bad_cp = subprocess.run([sys.executable, str(WORKER), "--entry", "ai", "--config-dir", str(bad_cfg),
                             "--payload-file", str(bad_pf)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    bad_out = json.loads(bad_cp.stdout.strip().splitlines()[-1])
    assert bad_cp.returncode != 0 and bad_out["ok"] is False and any("AI 白名单" in x for x in (bad_out.get("issues") or []))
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


def test_definition_api_optimistic_lock_soft_delete_and_ai_read_diff_propose(tmp_path):
    from pathlib import Path
    from v2.meta.definition_api import DefinitionAPI
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    api = DefinitionAPI(s, source="api", actor="api-user")
    # 乐观锁：expectedVersion 命中才允许修改，过期版本拒绝且不改配置
    ok = api.updateDefinition("g1", {"params": {"limit": 9}}, reason="bump", expected_version=1)
    assert ok["ok"] is True and ok["lifecycle"]["version"] == 1
    stale = api.updateDefinition("g1", {"params": {"limit": 99}}, reason="stale", expected_version=2)
    assert stale["ok"] is False and any("GOV-VERSION-01" in x for x in stale["issues"])
    assert s._safe_cfg()["bodies"][0]["params"]["limit"] == 9
    # read/search/diff 只读不写配置
    rd = api.call("readDefinition", {"id": "g1"})
    assert rd["ok"] is True and rd["body"]["params"]["limit"] == 9
    sr = api.call("searchDefinitions", {"query": "g1"})
    assert sr["ok"] is True and any(x["id"] == "g1" for x in sr["results"])
    df = api.call("diffDefinitions", {"id": "g1", "patch": {"params": {"limit": 10}}})
    assert df["ok"] is True and any(d["field"] == "params" for d in df["diff"])
    assert s._safe_cfg()["bodies"][0]["params"]["limit"] == 9
    # AI 提议只读、输出 diff+摘要并写审计；AI 禁止字段被白名单拒绝
    ai = DefinitionAPI(s, source="ai", actor="ai-user")
    prop = ai.call("proposeDefinition", {"id": "g1", "patch": {"params": {"limit": 11}}, "reason": "tune"})
    assert prop["ok"] is True and prop["proposed"] is True and prop["proposal"]["applied"] is False
    assert prop["proposal"]["diff"] and s._safe_cfg()["bodies"][0]["params"]["limit"] == 9
    assert any(a["action"] == "definition_propose" for a in s.audit("definition_propose")["rows"])
    bad_prop = ai.call("proposeDefinition", {"id": "g1", "patch": {"core": "x"}})
    assert bad_prop["ok"] is False and any("白名单" in x for x in bad_prop["issues"])
    # 发布 v1 后 expectedVersion=1 修改新开 v2 Draft；未归档状态禁止删除
    for step in (api.validateDefinition, api.generateArtifacts, api.testDefinition, api.publishDefinition):
        assert step("g1")["ok"] is True
    r2 = api.updateDefinition("g1", {"params": {"limit": 12}}, reason="v2", expected_version=1)
    assert r2["ok"] is True and r2["lifecycle"]["version"] == 2
    stale2 = api.updateDefinition("g1", {"params": {"limit": 13}}, reason="stale-v2", expected_version=1)
    assert stale2["ok"] is False and any("GOV-VERSION-01" in x for x in stale2["issues"])
    early_del = api.deleteDefinition("g1", "too early", expected_version=2)
    assert early_del["ok"] is False and early_del["deleted"] is False
    assert s._safe_cfg()["bodies"][0]["params"]["limit"] == 12
    # 发布 v2 后软删除：先 Archived，再归档快照落盘并从活动配置移除
    for step in (api.validateDefinition, api.generateArtifacts, api.testDefinition, api.publishDefinition):
        assert step("g1")["ok"] is True
    d = api.deleteDefinition("g1", "retire v2", expected_version=2)
    assert d["deleted"] is True and d["lifecycle"]["state"] == "Archived"
    ap = Path(d["change"]["archive_path"])
    assert ap.is_file() and json.loads(ap.read_text(encoding="utf-8"))["body"]["params"]["limit"] == 12
    assert not any(b.get("id") == "g1" for b in s._safe_cfg().get("bodies") or [])


def test_audit_timeline_persists_across_sessions_and_replays(tmp_path):
    """N4：AI/人工操作审计落盘 JSONL，新会话只读回放且 seq 连续。"""
    from v2.meta.definition_api import DefinitionAPI
    from v2.tools.program_workbench_app import WorkbenchSession
    cfg = tmp_path / "cfg"; _cfg(cfg)
    s1 = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    api1 = DefinitionAPI(s1, source="api", actor="api-user")
    r = api1.updateDefinition("g1", {"params": {"limit": 6}}, reason="audit persist")
    assert r["ok"] is True
    ai = DefinitionAPI(s1, source="ai", actor="ai-user")
    assert ai.updateDefinition("g1", {"core": "x"})["ok"] is False
    audit_file = cfg.parent / ".workbench" / "audit-timeline.jsonl"
    assert audit_file.is_file() and audit_file.read_text(encoding="utf-8").strip()
    # 新会话（模拟进程重启）从落盘文件回放，不依赖旧内存
    s2 = WorkbenchSession(cfg, programs_dir=ROOT / "v2/resources/programs")
    rep = s2.audit("definition_update")
    assert rep["replayed_from"] == str(audit_file)
    assert rep["rows"] and rep["rows"][-1]["detail"].get("reason") == "audit persist"
    all_rows = s2._load_persisted_audit()
    assert len(all_rows) >= 2 and [x["seq"] for x in all_rows] == sorted(x["seq"] for x in all_rows)
    assert s2.audit()["actions"] and "definition_update" in s2.audit()["actions"]
