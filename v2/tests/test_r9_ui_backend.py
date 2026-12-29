"""R9 后端交互验收：Definition API、拓扑/层/重构/协作/DSL/表达式/autofix/视图。"""
import json, shutil
from pathlib import Path
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]

def _wb(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg); shutil.copytree(ROOT / "artifacts", art)
    return Workbench(cfg, art, audit_dir=tmp_path / "audit"), cfg, art

def _body(bid="t.op", window=5):
    out = f"factor.{bid.replace('.', '_')}"
    b = {"id": bid, "role": "测试体", "fn": f"sdk.factor.{bid.replace('.', '_')}", "params": {"window": window},
         "state": {"schema": f"factor.{bid.replace('.', '_')}", "version": "1.0.0", "fields": ["window", "last", "count"]},
         "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
         "produce": [{"stream": out, "payload": "snapshot"}],
         "behavior": {"kind": "rolling_indicator", "indicator": "sma", "window": window, "trigger_kind": "BarEvent", "input_field": "price",
                      "output_stream": out, "output_kind": "FactorEvent", "output_field": "v"},
         "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
                "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}}
    return b, {"name": out, "schema": "Factor", "capacity": 64}

def test_definition_api_autofix_rollback(tmp_path):
    wb, cfg, art = _wb(tmp_path)
    b, s = _body("api.one", 4)
    assert wb.definitions_api("validateDefinition", {"body": b, "streams": [s]})["ok"]
    assert wb.definitions_api("testDefinition", {"body": b, "streams": [s]})["outputs_count"] == 27
    assert wb.definitions_api("createDefinition", {"body": b, "streams": [s], "reason": "create"})["ok"]
    assert wb.definitions_api("publishDefinition", {"id": "api.one", "reason": "publish v1", "approvals": ["human:reviewer-a", "human:reviewer-b"]})["ok"]
    b["params"]["window"] = 8; b["behavior"]["window"] = 8
    assert wb.definitions_api("updateDefinition", {"body": b, "reason": "update"})["ok"]
    assert wb.definitions_api("publishDefinition", {"id": "api.one", "reason": "publish", "approvals": ["human:reviewer-a", "human:reviewer-b"], "release_notes": "api.one update"})["state"] == "Published"
    assert wb.rollback_body("api.one", "rollback", approvals=["human:reviewer-a", "human:reviewer-b"])["ok"]
    assert next(x for x in wb.state()["bodies"] if x["id"] == "api.one")["params"]["window"] == 4
    assert wb.definitions_api("deleteDefinition", {"id": "api.one"})["ok"]
    # 删除是候选，活动体仍在；发布后活动体才移除
    assert any(x["id"] == "api.one" for x in wb.state()["bodies"])
    assert wb.definitions_api("publishDefinition", {"id": "api.one", "approvals": ["human:reviewer-a", "human:reviewer-b"]})["ok"]
    assert not any(x["id"] == "api.one" for x in wb.state()["bodies"])
    bad, sb = _body("api.bad", 3); bad["produce"] = [{"stream": "missing.flow", "payload": "snapshot"}]; bad["behavior"]["output_stream"] = "missing.flow"
    r_fix = wb.autofix({"body": bad, "streams": [sb]})
    assert r_fix["ok"] and "missing.flow" in r_fix["fixed_streams"]

def test_topology_layers_refactor_collab_audit(tmp_path):
    wb, cfg, art = _wb(tmp_path)
    topo0 = wb.designer_state()["topology"]
    wb.add_layer("清算层"); wb.add_layer("执行层"); wb.add_layer("执行层", "delete")
    assert [l["name"] for l in wb.layout_state()["layers"]] == ["清算层"]
    assert wb.designer_state()["topology"] == topo0
    assert wb.connect("factor_calc", "factor_calc")["ok"] is False
    assert wb.connect("factor_calc", "tick_source")["ok"] is False  # 反馈环缺 delay_feedback
    assert wb.connect("factor_calc", "dashboard_view")["ok"] is True
    assert wb.refactor("factor_calc", "promote", "")["ok"] is False
    for op in ("fold", "expand", "promote", "demote"):
        assert wb.refactor("factor_calc", op, f"reason {op}")["ok"]
    assert wb.collab("add_comment", {"body_id": "factor_calc", "text": "看这里"})["ok"]
    assert wb.collab("add_task", {"body_id": "factor_calc", "text": "任务"})["ok"]
    assert wb.collab("set_lock", {"mode": "design", "body_id": "factor_calc"})["ok"]
    assert len(wb.collab("list")["records"]) >= 3
    d = wb.designer_state(); assert d["next_triggers"] and all(x["readonly"] for x in d["next_triggers"])
    assert wb.audit_state()["chain"]["ok"]

def test_dsl_expr_artifact_views(tmp_path):
    wb, cfg, art = _wb(tmp_path)
    exp = wb.dsl("export"); assert exp["ok"] and "bodies:" in exp["yaml"]
    assert wb.expr_eval("(3+5)*2")["value"] == 16
    assert wb.expr_eval("__import__('os')")["ok"] is False
    assert wb.expr_eval("(1).__class__")["ok"] is False
    a = wb.artifact_code("factor_calc")
    assert a["ok"] and a["readonly"] and a["head"].startswith("# GENERATED") and len(a["hash"]) == 64 and "def fn" in a["code"]
    v = wb.runtime_views(); assert v["ok"] and "dashboard_view" in v["view_bodies"]
    b, s = _body("view.two", 5); b["params"] = {}; b["behavior"] = {"kind": "dashboard_view", "output_kind": "RenderFrame", "pad_map": {"FactorEvent": "ma20"}}; s["name"] = "view.two"; b["produce"] = [{"stream": "view.two", "payload": "snapshot"}]
    b["subscribe"] = [{"stream": "market.bars", "filter": {"kind": "FactorEvent"}, "backpressure": "block"}]
    b["state"] = {"schema": "view.two", "version": "1.0.0", "fields": ["ledger", "frames", "seen", "skipped", "pads", "last_frame"]}
    pv = wb.put_body({"body": b, "streams": [s], "reason": "view"})
    assert pv["ok"] and pv.get("pending_publish")
    assert not (art / "view.two.generated.py").exists()
    assert (Path(pv["candidate_dir"]) / "artifacts" / "view.two.generated.py").exists()
    assert wb.publish_body("view.two", approvals=["human:reviewer-a", "human:reviewer-b"], release_notes="view publish")["ok"]
    assert (art / "view.two.generated.py").exists()

def test_blank_template_has_explicit_ui_slot():
    js = (ROOT / "terminal/static/design_workbench/workbench.js").read_text(encoding="utf-8")
    marker = "side.querySelector('#wb-new-blank').onclick"
    assert marker in js
    block = js.split(marker, 1)[1].split("fillForm(", 1)[1].split("); print(", 1)[0]
    for slot in ("ui: { title: 'title'", "state: { field: 'state' }", "in_port: { field: 'subscribe' }", "out_port: { field: 'produce' }"):
        assert slot in block, slot
