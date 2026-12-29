"""P4/P5：ConfigTransaction 候选隔离、校验/编译失败不发布、原子发布与回滚。"""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from v2.meta.config_loader import load_config
from v2.meta.config_transaction import ConfigTransaction, ConfigTransactionError
from v2.runtime.program_spawn import spawn_program


def _write(path: Path, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _seed(tmp_path):
    root = tmp_path / "config"
    _write(root / "project.yaml", {"name": "txn-demo"})
    _write(root / "streams" / "in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot"})
    _write(root / "streams" / "out.yaml", {"name": "out", "schema": "SampleOut", "payloadSemantics": "snapshot"})
    _write(root / "bodies" / "guard" / "body.yaml", {
        "id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
        "params": {"limit": 10}, "subscribe": [{"stream": "in"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Guard"}})
    return root


def test_candidate_isolation_validation_atomic_publish_and_rollback(tmp_path):
    root = _seed(tmp_path)
    txn = ConfigTransaction(root)
    cand = txn.begin()
    # 候选中修改参数，活动配置在发布前不变
    cand.write_body({"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
                     "params": {"limit": 5}, "subscribe": [{"stream": "in"}],
                     "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Guard"}})
    assert load_config(root)["bodies"][0]["params"]["limit"] == 10
    report = cand.validate()
    assert report["ok"] is True and report["plan_hash"]
    pub = cand.publish()
    assert pub["ok"] is True and pub["token"]
    assert load_config(root)["bodies"][0]["params"]["limit"] == 5
    rt = spawn_program(config_dir=root, clock=lambda: 0.0)
    assert rt["plan"].plan_hash == pub["plan_hash"]
    # 回滚恢复旧配置
    rb = txn.rollback(pub["token"])
    assert rb["ok"] is True
    assert load_config(root)["bodies"][0]["params"]["limit"] == 10


def test_invalid_candidate_rejected_without_touching_active_config(tmp_path):
    root = _seed(tmp_path)
    txn = ConfigTransaction(root)
    before = (root / "bodies" / "guard" / "body.yaml").read_text(encoding="utf-8")
    cand = txn.begin()
    # 非法程序参数（limit < min 1）在 validate 阶段失败
    cand.write_body({"id": "guard", "fn": "operator.window_guard", "version": "1.0.0",
                     "params": {"limit": 0}, "subscribe": [{"stream": "in"}],
                     "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Guard"}})
    report = cand.validate()
    assert report["ok"] is False and report["issues"]
    pub = cand.publish()
    assert pub["ok"] is False and pub["issues"]
    assert (root / "bodies" / "guard" / "body.yaml").read_text(encoding="utf-8") == before
    # 旧 behavior.kind 残留拒绝写入候选
    cand2 = txn.begin()
    with pytest.raises(ConfigTransactionError, match="behavior.kind"):
        cand2.write_body({"id": "legacy", "fn": "x", "behavior": {"kind": "factor_calc"}})
    with pytest.raises(ConfigTransactionError):
        txn.rollback("no-such-token")
