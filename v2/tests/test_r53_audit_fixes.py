"""第75轮：TXT-36/57 主引擎单实例与 8 协议设计器/注册表统一体；TXT-126 模板元测试与完整 test.runner；TXT-47 主引擎时延。"""
from __future__ import annotations

import inspect
import shutil
import time
from pathlib import Path

from v2.meta.config_loader import load_config
from v2.runtime.spawn import spawn
from v2.seal.body_form import check_derivation, derive
from v2.seal.formation import validate
from v2.seal.viz_template_check import check_visual_templates, last_runner_info, template_self_test_events
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _runtime_and_workbench(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    rt = spawn(clock=time.time, config_dir=cfg, artifacts_dir=art)
    wb = Workbench(cfg, art, meta=rt["meta"], runtime=rt)
    return rt, wb, cfg, art


def test_workbench_shares_main_spawn_engine_and_designer_events_hit_it(tmp_path):
    rt, wb, cfg, art = _runtime_and_workbench(tmp_path)
    eng = rt["engine"]
    u = wb._unified_runtime()
    assert u["engine"] is eng and u["bus"] is eng.bus
    assert {"workbench.designer", "workbench.registry"} <= set(eng.bodies)
    before = eng.counters.get("workbench.designer", {}).get("in", 0)
    r = wb.designer_dispatch("render")
    assert r["ok"] is True and r["slots"]
    assert eng.counters["workbench.designer"]["in"] == before + 1
    # 主引擎的字节级快照/恢复覆盖设计器/注册表 state
    des = eng.bodies["workbench.designer"]
    saved = des.state["commands"]
    eng.snapshot()
    des.state["commands"] = saved + 100
    eng.restore()
    assert des.state["commands"] == saved


def test_designer_registry_bodies_are_8_protocol_sealed_definitions(tmp_path):
    rt, wb, cfg, art = _runtime_and_workbench(tmp_path)
    u = wb._unified_runtime()
    eng = rt["engine"]
    for bid in ("workbench.designer", "workbench.registry"):
        b = eng.bodies[bid]
        d = getattr(b, "definition", None)
        assert isinstance(d, dict), bid
        assert {"id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest"} <= set(d), bid
        assert d["id"] == bid and str(d["contract"]["fnRef"]).startswith("sdk.workbench.")
        raw = b.snapshot_bytes()
        assert isinstance(raw, bytes) and raw
        assert b.preview_restore_bytes(raw) is not None
        assert isinstance(b.restore_bytes(raw), dict)
        assert b.migrate("1.0.0", b.state) == b.state
        body_cfg = b.body_config()
        assert isinstance(body_cfg, dict) and body_cfg["id"] == bid
        assert check_derivation(body_cfg, derive(body_cfg)) == [], bid
    # 阵法校验：两体纳入同一配置后 R1–R18 必须通过
    config = load_config(cfg)
    bodies = list(config.get("bodies") or []) + [eng.bodies[x].body_config() for x in ("workbench.designer", "workbench.registry")]
    streams = {s["name"] for s in config.get("streams") or []} | {"designer.commands", "designer.render.frames", "registry.commands", "registry.results"}
    report = validate({"bodies": bodies, "streams": config.get("streams") or [],
                       "external_producers": {**(config.get("external_producers") or {}),
                                              "designer.commands": "user", "registry.commands": "user"}},
                      streams, None, time.time())
    assert report["ok"] is True, report["problems"]
    seal = u.get("seal") or {}
    assert seal.get("ok") is True and seal.get("templates_ok") is True and seal.get("formation_ok") is True and seal.get("body_form_ok") is True, seal


def test_cmd_run_passes_its_spawn_runtime_into_workbench():
    from v2 import cli
    src = inspect.getsource(cli.cmd_run)
    assert "runtime = spawn(" in src
    assert "Workbench(config_dir, artifact_dir, meta=meta, runtime=runtime)" in src


def test_main_engine_config_change_to_render_frame_within_100ms(tmp_path):
    rt, wb, cfg, art = _runtime_and_workbench(tmp_path)
    wb._unified_runtime()
    eng = rt["engine"]

    def one() -> float:
        t0 = time.perf_counter()
        eng.publish("meta.config.changes", eng._envelope("Command", "ConfigChange", "meta.self", rt["config"], time.time()))
        eng.deliver()
        ms = (time.perf_counter() - t0) * 1000.0
        assert eng.render_frames()
        return ms

    one()  # 预热一次，避免首帧 JIT/缓存冷启动
    samples = [one() for _ in range(3)]
    assert max(samples) <= 100.0, samples


def test_render_exception_in_default_or_boundary_state_is_v4_not_swallowed():
    for tpl in (
        {"t": {"applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1}, "render": "1 / 0", "self_test": "render(a) == 1"}},
        {"t": {"applies_to": ["x"], "slot_schema": {"items": "list"}, "defaults": {"items": [1]}, "render": "items[0]", "self_test": "render(items) == 1"}},
    ):
        r = check_visual_templates(tpl, "x")
        assert r["ok"] is False and any(e["code"] == "V4" and "异常" in e["detail"] for e in r["errors"]), r


def test_self_test_must_actually_call_render():
    t = {"t": {"applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1}, "render": "a + 1", "self_test": "a == 1"}}
    r = check_visual_templates(t, "x")
    assert r["ok"] is False and any(e["code"] == "V5" and "render" in e["detail"] for e in r["errors"]), r


def test_anomaly_rules_zero_division_boundary_not_miskilled():
    t = {"t": {"name": "t", "applies_to": ["x"], "slot_schema": {"size": "int", "capacity": "int"}, "defaults": {"size": 8, "capacity": 4},
               "render": "size * 2", "self_test": "render(size, capacity) == 16 and capacity == 4", "anomaly_rules": ["size / capacity > 0.7"]}}
    r = check_visual_templates(t, "x")
    assert r["ok"] is True, r


def _meta_template(**over):
    t = {"name": "m", "applies_to": ["x"], "slot_schema": {"a": "int", "b": "str"}, "defaults": {"a": 1, "b": "x"},
         "render": "str(a) + b if a > 0 else b", "self_test": "render(a, b) == '1x'",
         "anomaly_rules": ["a == 0"],
         "given_state": [{"a": 0, "b": "z"}, {"a": 2, "b": "q"}],
         "expected_elements": [["z"], ["2", "q"]],
         "expected_anomalies": [[0], []]}
    t.update(over)
    return {"m": t}


def test_given_state_expected_elements_expected_anomalies_meta_tests():
    good = _meta_template()
    r = check_visual_templates(good, "x")
    assert r["ok"] is True, r
    wrong_elem = _meta_template(expected_elements=[["z"], ["9", "q"]])
    r2 = check_visual_templates(wrong_elem, "x")
    assert r2["ok"] is False and any(e["code"] == "V5" and "expected_elements" in e["detail"] for e in r2["errors"]), r2
    wrong_anom = _meta_template(expected_anomalies=[[], []])
    r3 = check_visual_templates(wrong_anom, "x")
    assert r3["ok"] is False and any(e["code"] == "V5" and "expected_anomalies" in e["detail"] for e in r3["errors"]), r3
    wrong_len = _meta_template(expected_elements=[["z"]])
    r4 = check_visual_templates(wrong_len, "x")
    assert r4["ok"] is False and any(e["code"] == "V5" and "expected_elements" in e["detail"] for e in r4["errors"]), r4
    crash_state = {"m": {"name": "m", "applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1},
                         "render": "10 // a", "self_test": "render(a) == 10",
                         "given_state": [{"a": 0}], "expected_elements": [["x"]]}}
    r5 = check_visual_templates(crash_state, "x")
    assert r5["ok"] is False and any(e["code"] == "V4" and "given_state" in e["detail"] for e in r5["errors"]), r5


def test_real_config_templates_carry_given_state_meta_tests():
    cfg = load_config(ROOT / "config")
    tpls = cfg["visual_templates"]
    for cat in ("designer", "registry", "factor", "tester"):
        r = check_visual_templates(tpls, cat)
        assert r["ok"] is True, (cat, r)
    chosen = next(t for t in tpls.values() if "designer" in (t.get("applies_to") or []))
    assert chosen.get("given_state") and chosen.get("expected_elements") and chosen.get("expected_anomalies")
    assert chosen.get("anomaly_rules") and chosen.get("self_test") and "render(" in chosen.get("self_test", "")


def test_template_runner_body_is_full_eight_protocol_test_runner():
    ev = template_self_test_events(load_config(ROOT / "config")["visual_templates"], ["factor"])
    assert ev and ev[0]["payload"]["all_ok"] is True
    info = last_runner_info()
    assert info.get("id") == "test.runner" and info.get("is_body_instance") is True
    assert info.get("has_snapshot_bytes") is True and info.get("has_restore_bytes") is True
    assert {"id", "role", "version", "contract", "state", "subscribe", "produce", "timer", "ui", "selftest", "fn"} <= set(info.get("definition_keys") or [])