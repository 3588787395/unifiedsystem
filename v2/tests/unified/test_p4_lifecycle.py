"""P4/G6：全生命周期六态 API + 证据门禁 + 不可变审计 + 原子落盘。"""
from __future__ import annotations

import json

import pytest

from v2.meta.lifecycle import LifecycleError, LifecycleStore, STATES


def _evidence():
    return {
        "Validated": {"valid": True, "schema_version": "1.0.0"},
        "Generated": {"artifact_hash": "a" * 64},
        "Tested": {"tests_passed": True, "test_report_digest": "b" * 64},
        "Published": {"rollback_token": "bk-1"},
        "Archived": {"reason": "superseded by v2"},
    }


def test_six_state_sequence_persists_and_audits_each_transition(tmp_path):
    path = tmp_path / "lifecycle.json"
    clock = iter(range(100, 200))
    store = LifecycleStore(path, clock=lambda: next(clock))
    store.draft("sys.window", {"id": "sys.window"}, actor="dev", source="ui")
    ev = _evidence()
    for target in STATES[1:]:
        rec = store.transition("sys.window", target, ev[target], actor="reviewer", source="api")
        assert rec["state"] == target
    assert [a["to"] for a in store.history("sys.window")] == list(STATES)
    assert [a["from"] for a in store.history("sys.window")] == [None, *STATES[:-1]]
    reloaded = LifecycleStore(path)
    assert reloaded.state("sys.window") == "Archived"
    assert len(reloaded.history("sys.window")) == 6
    persisted = json.loads(path.read_text(encoding="utf-8"))
    assert persisted["items"]["sys.window"]["audit"][0]["source"] == "ui"
    assert not list(tmp_path.glob("*.tmp.*"))


def test_skip_and_backward_transitions_rejected_without_state_change(tmp_path):
    store = LifecycleStore(tmp_path / "l.json", clock=lambda: 1.0)
    store.draft("d", {"x": 1}, actor="dev")
    with pytest.raises(LifecycleError, match="非法生命周期转换"):
        store.transition("d", "Generated", _evidence()["Generated"], actor="dev")
    assert store.state("d") == "Draft"
    store.transition("d", "Validated", _evidence()["Validated"], actor="dev")
    with pytest.raises(LifecycleError):
        store.transition("d", "Draft", {}, actor="dev")
    assert store.state("d") == "Validated"
    assert len(store.history("d")) == 2


def test_missing_or_false_evidence_rejected_atomic(tmp_path):
    path = tmp_path / "l.json"
    store = LifecycleStore(path, clock=lambda: 1.0)
    store.draft("d", {"x": 1}, actor="dev")
    before = path.read_bytes()
    for bad in ({"valid": False, "schema_version": "1"}, {}, {"valid": True}):
        with pytest.raises(LifecycleError, match="GOV-LIFE-01"):
            store.transition("d", "Validated", bad, actor="dev")
    assert store.state("d") == "Draft"
    assert path.read_bytes() == before
    # 终点状态不可再转换
    store.transition("d", "Validated", _evidence()["Validated"], actor="dev")
    rec = store.get("d")
    assert rec is not None and len(rec["audit"]) == 2


def test_invalid_source_duplicate_draft_and_unknown_item_rejected(tmp_path):
    store = LifecycleStore(tmp_path / "l.json", clock=lambda: 1.0)
    with pytest.raises(LifecycleError):
        store.transition("missing", "Validated", _evidence()["Validated"], actor="dev")
    with pytest.raises(LifecycleError):
        store.draft("d", {}, actor="dev", source="unknown")
    store.draft("d", {}, actor="dev")
    with pytest.raises(LifecycleError):
        store.draft("d", {}, actor="dev")
    with pytest.raises(LifecycleError):
        store.transition("d", "Validated", _evidence()["Validated"], actor="dev", source="bogus")
