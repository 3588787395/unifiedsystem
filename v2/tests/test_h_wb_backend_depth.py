"""NC-01/NC-02 / REQ-16：H1–H25 与 WB v2.0 后端深度测试 + 语义映射表校验。"""
from __future__ import annotations
import json
import shutil
from pathlib import Path

from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]
EVID = ROOT / "evidence/h-wb/semantics-mapping.json"


def _wb(tmp_path, audit=True):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art, audit_dir=tmp_path / "audit")


def _template_payload(wb):
    t = wb.templates()["rolling_indicator"]
    return {"body": t["body"], "streams": [t["stream"]], "reason": "backend depth"}


def test_backend_undo_redo_persists_across_sessions(tmp_path):
    wb = _wb(tmp_path)
    assert wb.undo()["ok"] is False and wb.redo()["ok"] is False
    assert wb.put_body(_template_payload(wb))["ok"]
    # 候选阶段不写活动配置，发布后才生效
    assert not any(b["id"] == "probe.rsi14" for b in wb.state()["bodies"])
    assert wb.publish_body("probe.rsi14", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="undo baseline")["ok"]
    assert any(b["id"] == "probe.rsi14" for b in wb.state()["bodies"])
    # 新会话实例只从磁盘恢复历史
    wb2 = Workbench(tmp_path / "config", tmp_path / "artifacts", audit_dir=tmp_path / "audit")
    u = wb2.undo(actor="owner")
    assert u["ok"] and u["stage"] == "undone"
    assert not any(b["id"] == "probe.rsi14" for b in wb2.state()["bodies"])
    assert not (tmp_path / "artifacts/probe.rsi14.generated.py").exists()
    r = wb2.redo(actor="owner")
    assert r["ok"] and r["stage"] == "redone"
    assert any(b["id"] == "probe.rsi14" for b in wb2.state()["bodies"])
    assert (tmp_path / "artifacts/probe.rsi14.generated.py").exists()
    kinds = [e["kind"] for e in wb2.audit_state()["timeline"]]
    assert "undo" in kinds and "redo" in kinds
    assert wb2.audit_state()["chain"]["ok"]


def test_backend_collaboration_multirole_persisted(tmp_path):
    wb = _wb(tmp_path)
    for action, actor, payload in [
        ("add_comment", "alice", {"body_id": "factor_calc", "text": "请解释窗口"}),
        ("add_task", "bob", {"body_id": "factor_calc", "text": "补测试", "assignee": "alice"}),
        ("add_changeset", "carol", {"title": "cs-1", "bodies": ["factor_calc"]}),
        ("set_lock", "dave", {"mode": "design", "body_id": "factor_calc"}),
    ]:
        res = wb.collab(action, {**payload, "actor": actor})
        assert res["ok"]
    wb2 = Workbench(tmp_path / "config", tmp_path / "artifacts", audit_dir=tmp_path / "audit")
    recs = wb2.collab("list")["records"]
    assert [r["data"]["kind"] for r in recs] == ["add_comment", "add_task", "add_changeset", "set_lock"]
    assert [r["data"]["actor"] for r in recs] == ["alice", "bob", "carol", "dave"]
    assert wb2.audit_state()["chain"]["ok"]


def test_ai_assist_reject_and_adopt_only_change_definition(tmp_path):
    wb = _wb(tmp_path)
    propose = wb.ai_propose("sma 交叉")
    assert propose["ok"] and propose["proposal"]["body"]["behavior"]["kind"] == "rolling_indicator"
    digest0 = wb.compile_state()["config_digest"]
    rej = wb.ai_decide("reject", actor="reviewer", reason="不需要")
    assert rej["ok"] and rej["decision"] == "rejected" and rej["mutates_config"] is False and rej["config_unchanged"]
    assert wb.compile_state()["config_digest"] == digest0
    acc = wb.ai_decide("adopt", proposal=propose["proposal"], actor="owner", reason="采纳")
    assert acc["ok"] and acc["decision"] == "adopted" and acc.get("pending_publish")
    assert acc["generated_code"].endswith(".generated.py")
    assert not (tmp_path / "artifacts" / f"{acc['id']}.generated.py").exists()
    assert wb.publish_body(acc["id"], approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="AI adopt")["ok"]
    assert (tmp_path / "artifacts" / f"{acc['id']}.generated.py").exists()
    kinds = [e["kind"] for e in wb.audit_state()["timeline"]]
    assert kinds.count("ai_decision") >= 2 and "change" in kinds


def test_command_palette_and_global_search_backend(tmp_path):
    wb = _wb(tmp_path)
    pal = wb.command_palette()
    ids = {c["id"] for c in pal["commands"]}
    assert {"create", "validate", "test", "apply", "publish", "rollback", "undo", "redo",
            "search", "compile", "views", "audit", "collab", "ai", "layout", "refactor"} <= ids
    assert pal["covers_all_definition_api"]
    hits = wb.search("factor_calc")["results"]
    kinds = {h["kind"] for h in hits}
    assert "body" in kinds and "artifact" in kinds
    assert any(h["id"] == "market.bars" for h in wb.search("market.bars")["results"])
    assert any(h["kind"] == "event" for h in wb.search("BarEvent")["results"])
    assert wb.search("no-such-zzz")["count"] == 0


def test_compile_time_compiler_vs_runtime_readonly_mirror(tmp_path):
    wb = _wb(tmp_path)
    d0 = wb.compile_state()["config_digest"]; n0 = len(wb.state()["bodies"])
    comp = wb.compile_state()
    assert comp["ok"] and comp["mode"] == "compile_time_compiler" and comp["readonly"] is False
    assert comp["mutates_config"] is False and comp["config_unchanged"]
    assert {"flat_bodies", "subscriptions", "timers", "stream_contracts", "execution_plan"} <= set(comp["plan"])
    views = wb.runtime_views()
    assert views["ok"] and views["mode"] == "runtime_readonly_mirror" and views["readonly"] is True and views["mutates_config"] is False
    assert wb.compile_state()["config_digest"] == d0 and len(wb.state()["bodies"]) == n0


def test_h25_wb14_semantics_mapping_table_complete():
    data = json.loads(EVID.read_text(encoding="utf-8"))
    h_ids = {r["id"] for r in data["H"]}
    wb_ids = {r["id"] for r in data["WB"]}
    assert h_ids == {f"H{i}" for i in range(1, 26)}
    assert wb_ids == {f"WB{i}" for i in range(1, 15)}
    for row in data["H"] + data["WB"]:
        assert row["source_quote"] and row["status"] in ("backend_test", "exempt_with_basis", "partial")
        if row["status"] == "backend_test":
            assert row["backend_tests"], row["id"]
        elif row["status"] == "partial":
            assert row["remaining_gap"] and row["backend_tests"], row["id"]
        else:
            assert row["exemption_basis"], row["id"]


def test_audit_diff_backend(tmp_path):
    wb = _wb(tmp_path)
    body = _template_payload(wb)["body"]; body["id"] = "diff.demo"; body["fn"] = "sdk.factor.diff_demo"
    body["behavior"]["output_stream"] = "factor.diff_demo"; body["produce"] = [{"stream": "factor.diff_demo", "payload": "snapshot"}]
    payload = {"body": body, "streams": [{"name": "factor.diff_demo", "schema": "Factor", "capacity": 64}], "reason": "新增 diff 演示"}
    assert wb.put_body(payload)["ok"]
    assert wb.publish_body("diff.demo", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="新增 diff")["ok"]
    body2 = json.loads(json.dumps(body)); body2["params"]["window"] = 9; body2["behavior"]["window"] = 9
    assert wb.put_body({"body": body2, "reason": "调窗"})["ok"]
    assert wb.publish_body("diff.demo", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="调窗")["ok"]
    changes = wb.lifecycle.chain.entries("change")
    assert len(changes) >= 2
    rec = changes[-1]["data"]
    assert rec["body_id"] == "diff.demo" and rec["diff"] and "window" in rec["diff"] and rec["reason"] == "调窗"
    timeline = [r for r in wb.audit_timeline("diff.demo")] if hasattr(wb, "audit_timeline") else [r for r in wb.audit_state()["timeline"] if r["data"].get("body_id") == "diff.demo"]
    assert len(timeline) >= 2


def test_h24_ui_components_on_same_engine(tmp_path):
    from v2.runtime.spawn import spawn
    rt = spawn(clock=lambda: 1.0, config_dir=tmp_path / "config", artifacts_dir=tmp_path / "artifacts") if False else None
    wb = _wb(tmp_path)
    from v2.runtime.spawn import spawn as spawn_rt
    rt = spawn_rt(clock=lambda: 1.0, config_dir=tmp_path / "config", artifacts_dir=tmp_path / "artifacts")
    engine = rt["engine"]
    # 元统一体、终端、全部业务体都在同一引擎实例与同一条总线上
    assert "meta.self" in engine.bodies and "term.display" in engine.bodies
    assert "factor_calc" in engine.bodies
    assert "meta.render.frames" in engine.bus.subscriptions
    assert "term.display" in engine.bus.subscriptions["meta.render.frames"]
    # 新增界面的方式只是配置新增体（不改引擎）：通过工作台纯配置新增 dashboard_view
    body = {"id": "h24.view", "role": "视图", "version": "1.0.0", "category": "view", "fn": "sdk.view.h24", "params": {},
            "state": {"schema": "h24.view", "version": "1.0.0", "fields": ["ledger", "frames", "seen", "skipped", "pads", "last_frame"]},
            "subscribe": [{"stream": "market.bars", "filter": {"kind": "BarEvent"}, "backpressure": "block"}],
            "produce": [{"stream": "h24.frames", "payload": "snapshot"}],
            "behavior": {"kind": "dashboard_view", "output_kind": "RenderFrame", "ma_window": 5, "capacity": 4, "pad_map": {"BarEvent": "ma20"}},
            "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}}
    res = wb.put_body({"body": body, "streams": [{"name": "h24.frames", "schema": "RenderFrame", "capacity": 64}], "reason": "H24 只新增统一体"})
    assert res["ok"], res
    pub = wb.publish_body("h24.view", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="H24 view")
    assert pub["ok"], pub
    from v2.workbench import hot_sync
    hs = hot_sync(rt)
    assert hs["ok"] and "h24.view" in hs.get("changed", []) and engine.bodies["h24.view"].definition["fn"] is not None


def test_r29_test_layers_failure_detail_and_wb14_migration_validate(tmp_path):
    wb = _wb(tmp_path)
    payload = _template_payload(wb)
    body = payload["body"]; body["id"] = "r29.probe"; body["fn"] = "sdk.factor.r29_probe"; body["params"]["window"] = 5
    body["behavior"]["output_stream"] = "factor.r29_probe"; body["behavior"]["window"] = 5
    body["produce"] = [{"stream": "factor.r29_probe", "payload": "snapshot"}]
    payload["body"] = body; payload["streams"] = [{"name": "factor.r29_probe", "schema": "Factor", "capacity": 64}]
    ok_test = wb.test_body(body, streams=payload["streams"])
    assert ok_test["ok"] is True and len(ok_test["layers"]) == 3 and all(x["ok"] for x in ok_test["layers"])
    bad = json.loads(json.dumps(body)); bad["behavior"]["kind"] = "does_not_exist"
    ft = wb.test_body(bad, streams=payload["streams"])
    # 测试入口不再提供 skip_static 绕过参数；行为层失败仍返回四元差异
    assert ft["ok"] is False and isinstance(ft["detail"], dict)
    assert all(k in ft["detail"] for k in ("input", "expected", "actual", "diff")) and ft["detail"]["diff"]
    assert wb.put_body(payload)["ok"]
    assert wb.publish_body("r29.probe", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="r29 baseline")["ok"]
    mig = json.loads(json.dumps(body)); mig["state"] = {"schema": body["state"]["schema"], "version": "1.0.0", "fields": ["window"]}
    r1 = wb.validate_payload({"body": mig, "streams": []})
    assert r1["ok"] is False and any(p.get("rule") == "WB14" for p in r1["problems"])
    mig["state"]["version"] = "2.0.0"; mig["state"]["migration"] = "drop-fields"
    r2 = wb.validate_payload({"body": mig, "streams": []})
    assert r2["ok"] is True
