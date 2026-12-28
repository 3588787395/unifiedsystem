"""行为参数闭合：每个 behavior 只接受生成模板实际消费的 params 键，未知键必须拒绝（防空壳配置）。"""
from __future__ import annotations

import copy
import json
import shutil

import yaml

from v2.workbench import Workbench
from conftest import CONFIG_DIR


def _config_body(name: str) -> dict:
    return json.loads(json.dumps(yaml.safe_load((CONFIG_DIR / "bodies" / name / "body.yaml").read_text(encoding="utf-8"))))


def test_unknown_params_rejected_for_all_13_behavior_kinds(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    names = ["factor_calc", "tick_source", "sink.factor", "delta.gen", "materializer.record", "src.signal",
             "delay_feedback", "materializer", "dashboard_view", "signal_pool", "exec.order", "factor.perf", "test.runner"]
    kinds = set()
    for i, name in enumerate(names):
        base = _config_body(name)
        kind = base["behavior"]["kind"]; kinds.add(kind)
        ok = wb.validate_payload({"body": copy.deepcopy(base)})
        assert ok["ok"] is True, (name, ok)
        bad = copy.deepcopy(base); bad["id"] = f"probe.pbad{i}"; bad["fn"] = f"verify.pbad{i}"
        bad.setdefault("params", {})["__unused_key__"] = 1
        val = wb.validate_payload({"body": bad})
        assert val["ok"] is False and any("__unused_key__" in str(p.get("detail", "")) for p in val.get("problems", [])), (kind, val)
        assert wb.put_body({"body": bad})["ok"] is False
        assert not (cfg / "bodies" / f"probe.pbad{i}").exists()
    assert len(kinds) == 13


def test_previously_silent_ignored_params_are_rejected(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    cases = [("exec.order", "qty"), ("factor.perf", "latency"), ("test.runner", "retries"), ("dashboard_view", "extra")]
    for i, (name, key) in enumerate(cases):
        b = _config_body(name); b["id"] = f"probe.silent{i}"; b["fn"] = f"verify.silent{i}"
        b["params"][key] = "x"
        val = wb.validate_payload({"body": b})
        assert val["ok"] is False and any(key in str(p.get("detail", "")) for p in val.get("problems", [])), (name, key, val)


def test_allowed_params_still_pass(tmp_path):
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(CONFIG_DIR, cfg); shutil.copytree(CONFIG_DIR.parent / "artifacts", art)
    wb = Workbench(cfg, art)
    b = _config_body("delay_feedback"); b["id"] = "probe.delay_ok"; b["fn"] = "verify.delay_ok"
    b["params"] = {"delay": 3, "capacity": 6}
    assert wb.validate_payload({"body": b})["ok"] is True
    b2 = _config_body("tick_source"); b2["id"] = "probe.tick_ok"; b2["fn"] = "verify.tick_ok"
    b2["params"] = {"base": 10.0, "drift": 0.1, "wave": 0.2, "symbol": "TEST"}
    assert wb.validate_payload({"body": b2})["ok"] is True
