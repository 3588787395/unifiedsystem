"""Workbench 自测必须走真实引擎：候选统一体与测试统一体同引擎、同批事件，TestResultEvent 可订阅。"""
from __future__ import annotations

import json
import shutil

import yaml

from v2.workbench import Workbench
from conftest import CONFIG_DIR


def _wb(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    return Workbench(cfg, art)


def _body(name):
    return json.loads(json.dumps(yaml.safe_load((CONFIG_DIR / "bodies" / name / "body.yaml").read_text(encoding="utf-8"))))


def test_workbench_test_body_runs_on_real_engine_with_test_runner(tmp_path):
    wb = _wb(tmp_path)
    body = _body("delay_feedback"); body["id"] = "probe.engine_tb"; body["fn"] = "verify.engine_tb"; body["params"] = {}
    res = wb.test_body(body)
    assert res["ok"] is True, res
    assert res["same_engine"] is True
    assert res["test_result_event"]["all_ok"] is True
    assert res["test_result_event"]["total"] >= 1
    assert res["runner"]["state"]["requests"] == 1
    assert res["runner"]["state"]["last_all_ok"] is True
    # 引擎真实投递：候选体与测试统一体都收到过事件
    counters = res["engine_counters"]
    assert counters.get("probe.engine_tb", {}).get("in", 0) > 0
    assert counters.get("test.probe.contract", {}).get("in", 0) > 0
    assert res["engine_stats"]["delivered"] > 0


def test_workbench_test_body_uses_engine_for_rolling_and_tick(tmp_path):
    wb = _wb(tmp_path)
    for name in ("factor_calc", "tick_source", "materializer", "dashboard_view"):
        body = _body(name); body["id"] = f"probe.tb_{name}"; body["fn"] = f"verify.tb_{name}"
        body["params"] = {}
        res = wb.test_body(body)
        assert res["ok"] is True, (name, res)
        assert res["same_engine"] is True and res["test_result_event"]["all_ok"] is True


def test_put_body_runs_life_environment_test_before_commit_even_without_test_flag(tmp_path, monkeypatch):
    wb = _wb(tmp_path)
    body = _body("delay_feedback"); body["id"] = "probe.gate_life"; body["fn"] = "verify.gate_life"; body["params"] = {}
    monkeypatch.setattr(wb, "test_body", lambda raw, **kw: {"ok": False, "detail": {"diff": ["forced life-gate failure"]}})
    res = wb.put_body({"body": body, "reason": "no test flag"})
    assert res["ok"] is False and res.get("stage") == "test", res
    assert not (tmp_path / "config" / "bodies" / "probe.gate_life").exists()
    assert not (tmp_path / "artifacts" / "probe.gate_life.generated.py").exists()
