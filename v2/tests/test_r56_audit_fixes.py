"""R81：剩余 P2 收口——expected_elements 精确匹配、body_results 按次绑定、注册表 overflow 摊销压缩、
观测窗口 4096 截断可见、click→canvas 护栏口径同表双报。"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _meta_template(render: str, self_test: str, expected: list, default_b: str = "8", given_b: str = "8"):
    return {"m": {"name": "m", "applies_to": ["x"], "slot_schema": {"b": "str"},
                  "defaults": {"b": default_b}, "render": render, "self_test": self_test,
                  "anomaly_rules": ["b == ''"], "given_state": [{"b": given_b}],
                  "expected_elements": expected, "expected_anomalies": [[0] if given_b == "" else []]}}


def test_expected_elements_requires_whole_element_not_substring():
    from v2.seal.viz_template_check import check_visual_templates
    # 反例：渲染 "18"，期望元素 "8" 不得因 "8" in "18" 子串命中而通过
    bad = _meta_template("'1' + b", "render(b) == '18'", [["8"]])
    r = check_visual_templates(bad, "x")
    assert r["ok"] is False and any(e["code"] == "V5" and "expected_elements" in e["detail"] for e in r["errors"]), r
    # 正例：完整元素 "18" 通过
    good = _meta_template("'1' + b", "render(b) == '18'", [["18"]])
    assert check_visual_templates(good, "x")["ok"] is True
    # 反例：空渲染不得被空串 token 子串误判；正例：空 token 只在渲染为空时通过
    empty_bad = _meta_template("b", "render(b) == 'x'", [[""]], default_b="x", given_b="x")
    assert check_visual_templates(empty_bad, "x")["ok"] is False
    empty_good = _meta_template("b", "render(b) == ''", [[""]], default_b="", given_b="")
    assert check_visual_templates(empty_good, "x")["ok"] is True
    # 标点元素（如 "!"）按字面出现匹配；词元素按完整词边界匹配
    punct_ok = _meta_template("b", "render(b) == '设计器:8!'", [["设计器", "8", "!"]], default_b="设计器:8!", given_b="设计器:8!")
    assert check_visual_templates(punct_ok, "x")["ok"] is True
    # 真实配置模板在精确匹配下仍全部通过
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2" / "config")
    for cat in ("designer", "registry", "factor", "tester"):
        assert check_visual_templates(cfg["visual_templates"], cat)["ok"] is True, cat


def test_body_results_are_returned_bound_to_each_run_not_via_global():
    import v2.seal.viz_template_check as vtc
    from v2.meta.config_loader import load_config
    cfg = load_config(ROOT / "v2" / "config")
    tpls = cfg["visual_templates"]
    # 污染模块全局，确认 run 返回值不读取全局
    vtc._LAST_TEMPLATE_BODY_RESULTS[:] = [{"id": "poison", "category": "x", "ok": False, "index": 0}]
    run = vtc.run_template_self_tests(tpls, ["factor"], body_checks=[{"id": "b1", "category": "factor", "params": {}}])
    assert run["config_digest"] and len(run["config_digest"]) == 64
    assert run["request_digest"] and len(run["request_digest"]) == 64
    assert [r["id"] for r in run["body_results"]] == ["b1"]
    assert all(r.get("run_digest") == run["request_digest"] and r.get("config_digest") == run["config_digest"] for r in run["body_results"])
    # pipeline.generate 使用本次 run 返回的 body_results，不依赖模块全局
    text = (ROOT / "v2/pipeline.py").read_text(encoding="utf-8")
    assert "last_template_body_results" not in text and "run_template_self_tests" in text
    # 两次不同输入得到不同 run 摘要，结果不串台
    run2 = vtc.run_template_self_tests(tpls, ["tester"], body_checks=[{"id": "b2", "category": "tester", "params": {}}])
    assert run2["request_digest"] != run["request_digest"]
    assert [r["id"] for r in run2["body_results"]] == ["b2"]


def test_registry_overflow_compacts_amortized_and_explicit_compact():
    import v2.runtime.test_registry as regmod
    regmod.reset_test_registry()
    try:
        cap = getattr(regmod, "_MAX_EVENTS", 2000)
        slack = getattr(regmod, "_COMPACT_SLACK", 0)
        assert slack > 0, "overflow 必须摊销压缩（slack>0），不得每条全量重写"
        rewrite_calls = {"n": 0}
        orig_persist = regmod._persist
        def counting_persist(path):
            rewrite_calls["n"] += 1
            return orig_persist(path)
        regmod._persist = counting_persist
        try:
            total = cap + 20
            for i in range(total):
                regmod.register_test_event({"id": f"Event:{i}", "ts": float(i), "seq": i, "category": "Event",
                                            "kind": "TestResultEvent", "subject": "s",
                                            "payload": {"test_id": "x", "all_ok": True}, "meta": {}})
            # 内存始终有界，只保留最新 cap 条
            assert len(regmod.registry_events()) == cap and regmod.registry_events()[0]["seq"] == 20
            # 20 次 overflow 只触发 0 次全量重写（在 slack 内），文件行数上界 cap+slack
            lines = len(regmod._DEFAULT_PATH.read_text(encoding="utf-8").splitlines())
            assert lines == total and rewrite_calls["n"] == 0, (lines, rewrite_calls)
            assert lines <= cap + slack
            # 重新 _load 仍只读尾部 cap 条
            loaded = regmod._load()
            assert len(loaded) == cap and loaded[0]["seq"] == 20 and loaded[-1]["seq"] == total - 1
            # 显式压缩后文件精确 cap 条，且与内存一致
            regmod.compact_test_registry()
            assert rewrite_calls["n"] == 1
            lines2 = len(regmod._DEFAULT_PATH.read_text(encoding="utf-8").splitlines())
            assert lines2 == cap
            assert [r["seq"] for r in regmod._load()[:2]] == [20, 21]
            # 超过 slack 后自动触发一次压缩，随后继续追加
            extra = slack + 5
            for i in range(total, total + extra):
                regmod.register_test_event({"id": f"Event:{i}", "ts": float(i), "seq": i, "category": "Event",
                                            "kind": "TestResultEvent", "subject": "s",
                                            "payload": {"test_id": "x", "all_ok": True}, "meta": {}})
            lines3 = len(regmod._DEFAULT_PATH.read_text(encoding="utf-8").splitlines())
            assert rewrite_calls["n"] == 2, rewrite_calls
            assert lines3 <= cap + slack and len(regmod.registry_events()) == cap
            assert regmod.registry_events()[0]["seq"] == total + extra - cap
        finally:
            regmod._persist = orig_persist
    finally:
        regmod.reset_test_registry()


def test_observation_window_4096_truncation_visible():
    from v2.engine.bus import Bus
    from v2.engine.engine import Engine
    from v2.engine.snapshot import SnapshotStore
    from v2.engine.timer import TimerHeap
    from v2.runtime.observation_window import observation_window
    limit = Engine.OBSERVATION_LIMIT
    assert limit == 4096
    fresh = Engine(bus=Bus(), timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    w0 = observation_window(fresh)
    assert w0["limit"] == limit and w0["deliveries"] == 0 and w0["deliveries_truncated"] is False and w0["trace_truncated"] is False
    bus = Bus()
    bus.declare({"name": "in", "schema": "X", "payloadSemantics": "snapshot", "capacity": limit + 10})
    bus.declare({"name": "out", "schema": "X", "payloadSemantics": "snapshot", "capacity": limit + 10})
    class Emitter:
        id, version, state = "emitter", "1.0.0", {}
        @staticmethod
        def fn(_body, event, _engine):
            return {}, [{"stream": "out", "kind": "E", "payload": {}}]
    eng = Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
    eng.add_body(Emitter()); bus.subscribe("emitter", "in")
    for i in range(limit + 5):
        bus.publish("in", {"i": i})
    eng.deliver()
    for i in range(limit + 5):
        eng.switch_graph_version(f"r{i}")
    w = observation_window(eng)
    assert w["deliveries"] == limit and w["trace"] == limit
    assert w["deliveries_truncated"] is True and w["trace_truncated"] is True
    assert w["saturated"] is True and w["truncated"] is True and w["event_trace"] >= 1
    assert w["note"]
    # CLI 采样与 server debug 都上报同一窗口对象（不再静默截断）
    cli_src = (ROOT / "v2/cli.py").read_text(encoding="utf-8")
    srv_src = (ROOT / "v2/terminal/server.py").read_text(encoding="utf-8")
    assert "observation_window(engine)" in cli_src and '"observation": observation_window' in srv_src


def test_ui_click_to_canvas_guard_dual_report_same_table():
    from v2.tools.ui_e2e_browser import latency_guard_report
    ok = latency_guard_report(35.0, 800.0, 780.0)
    assert ok["ok"] is True
    assert ok["guards"] == {"config_change_to_canvas_ms": 100.0, "click_to_response_ms": 3000.0, "click_to_canvas_ms": 3000.0}
    assert ok["metrics"]["config_change_to_canvas_ms"] == 35.0 and ok["metrics"]["click_to_canvas_ms"] == 780.0
    assert ok["checks"] == {"config_change_to_canvas_ok": True, "click_to_response_ok": True, "click_to_canvas_ok": True}
    # 即使 config_change 指标达标，click 超护栏也必须整项判失败并同表双报
    bad_click = latency_guard_report(35.0, 800.0, 3500.0)
    assert bad_click["ok"] is False and bad_click["checks"]["click_to_canvas_ok"] is False and bad_click["checks"]["config_change_to_canvas_ok"] is True
    bad_resp = latency_guard_report(35.0, 3200.0, 780.0)
    assert bad_resp["ok"] is False and bad_resp["checks"]["click_to_response_ok"] is False
    bad_cfg = latency_guard_report(150.0, 800.0, 780.0)
    assert bad_cfg["ok"] is False and bad_cfg["checks"]["config_change_to_canvas_ok"] is False
    src = (ROOT / "v2/tools/ui_e2e_browser.py").read_text(encoding="utf-8")
    assert "latency_guard_report(publish_latency_ms, publish_response_ms, click_to_canvas_ms)" in src
    assert "same_table_dual_report" in src
