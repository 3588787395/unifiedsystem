"""R49 严厉独立审核 P0-2/P0-3/P1-8 回归：代码生成器无业务默认、追踪组治理、低风险规则一致。"""
from __future__ import annotations

import json
from pathlib import Path

from v2.resources.codegen_templates import render_code
from v2.tools import independence_check as ic
from v2.tools import lock

ROOT = Path(__file__).resolve().parents[2]


class _Body(dict):
    pass


def _render(body, definition=None):
    definition = definition or {"id": body.get("id", "probe"), "version": "1.0.0", "contract": {"fnRef": "sdk.probe"}}
    return render_code(body, definition, "gen", "1.0.0", lambda b: __import__("hashlib").sha256(b).hexdigest())


def test_codegen_templates_have_no_business_stream_defaults():
    tpl = (ROOT / "v2/resources/codegen_templates.py").read_text(encoding="utf-8")
    for banned in ("factor.ma20", "factor_ma20", "src.signal", "exec.order", "ma20"):
        assert banned not in tpl, banned
    import re
    assert re.findall(r"\b[A-Z][A-Za-z0-9_]*Event\b", tpl) == [], "codegen_templates 仍硬编码事件类型"


def test_dashboard_template_fails_closed_without_pad_map():
    body = {
        "id": "probe.view", "fn": "sdk.probe", "behavior": {"kind": "dashboard_view"},
        "subscribe": [{"stream": "x.stream", "filter": {"kind": "ProbeEvent"}}],
        "produce": [{"stream": "x.frames", "payload": "snapshot"}],
    }
    try:
        _render(body)
        raise AssertionError("缺少 pad_map 必须失败关闭")
    except ValueError as exc:
        assert "pad_map" in str(exc)


def test_factor_sink_template_fails_closed_without_path_or_subscribe_kind():
    body = {"id": "probe.sink", "fn": "sdk.probe", "behavior": {"kind": "factor_sink"}, "params": {},
            "subscribe": [{"stream": "x.events", "filter": {"kind": "ProbeEvent"}}],
            "produce": []}
    try:
        _render(body)
        raise AssertionError("缺少 params.path 必须失败关闭")
    except ValueError as exc:
        assert "path" in str(exc)


def test_lock_tracks_out_of_seven_group_production_files():
    tracked = lock.scan().get(lock.TRACKED_GROUP, {})
    for rel in ("workbench.py", "resources/codegen_templates.py", "runtime/spawn.py",
                "config/bodies/dashboard_view/body.yaml", "growth.py", "tools/test_layers_report.py",
                "tools/lock.py", "tools/independence_check.py", "cli.py", "pipeline.py", "evolution.py"):
        assert rel in tracked, rel
    assert len(lock.SEALED) == 7 and len(lock.FROZEN) == 7


def test_seal_refuses_tracked_change_without_approval(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "LOCK", tmp_path / "seal.lock.json")
    monkeypatch.setattr(lock, "PENDING", tmp_path / "PENDING.json")
    monkeypatch.setattr(lock, "DECISIONS", tmp_path / "decisions")
    lock.DECISIONS.mkdir()
    baseline = lock.scan()
    lock.LOCK.write_text(json.dumps(baseline), encoding="utf-8")
    tampered = json.loads(json.dumps(baseline))
    tampered[lock.TRACKED_GROUP]["workbench.py"] = "0" * 64
    monkeypatch.setattr(lock, "scan", lambda: tampered)
    assert lock.seal(None) == 1
    assert json.loads(lock.LOCK.read_text(encoding="utf-8")) == baseline


def test_independence_low_risk_auto_record_without_approvers_is_consistent():
    refs = ic.load_refs()
    doc = {"id": "TEST-low-auto", "status": "approved", "author": "lead",
           "changed_files": ["v2/config/bodies/x/body.yaml"], "approvers": []}
    assert ic.check_decision(doc, refs) == []


def test_lock_and_independence_approval_rules_are_unified():
    refs = ic.load_refs()
    def dec(files, approvers):
        return {"id": "TEST-align", "title": "t", "author": "alice", "status": "approved",
                "changed_files": files, "sha256_before": {}, "sha256_after": {},
                "evidence": "e", "document_basis": "d", "rollback": "r", "approvers": approvers}
    for files in (["v2/meta/meta_body.py"], ["v2/config/bodies/x/body.yaml"]):
        one = dec(files, ["bob"])
        assert lock._decision_problems(one), files
        assert ic.check_decision(one, refs), files
        two = dec(files, ["bob", "carol"])
        assert lock._decision_problems(two) == [], files
        assert ic.check_decision(two, refs) == [], files
    three = dec(["v2/config/bodies/x/body.yaml"], ["bob", "carol", "dave"])
    assert lock._decision_problems(three), three
    assert ic.check_decision(three, refs), three
    low_auto = dec(["v2/config/bodies/x/body.yaml"], [])
    assert lock._decision_problems(low_auto) == []
    assert ic.check_decision(low_auto, refs) == []
