import copy, os
from pathlib import Path
from v2.seal.viz_template_check import check_visual_templates

BASE = {"tpl": {"name": "tpl", "applies_to": ["factor"], "slot_schema": {"title": "str", "limit": "int"},
                "render": "str(title) + str(limit)", "self_test": "render(title, limit) == 'x3'", "defaults": {"title": "x", "limit": 3}}}

def test_v1_missing_template():
    r = check_visual_templates({}, "factor"); assert not r["ok"] and r["errors"][0]["code"] == "V1"

def test_v2_category_not_applies():
    t = copy.deepcopy(BASE); t["tpl"]["applies_to"] = ["other"]
    assert check_visual_templates(t, "factor")["errors"][0]["code"] == "V2"

def test_v3_bad_slot_schema():
    t = copy.deepcopy(BASE); t["tpl"]["slot_schema"] = []
    assert "V3" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]

def test_v4_impure_render():
    t = copy.deepcopy(BASE); t["tpl"]["render"] = "open('x')"
    assert "V4" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]

def test_v5_selftest_fail():
    t = copy.deepcopy(BASE); t["tpl"]["self_test"] = "render(title, limit) == 'bad'"
    assert "V5" in [e["code"] for e in check_visual_templates(t, "factor")["errors"]]
    t2 = copy.deepcopy(BASE); t2["tpl"]["self_test"] = lambda: True
    assert "V5" in [e["code"] for e in check_visual_templates(t2, "factor")["errors"]]

def test_v6_param_type_and_missing():
    errs = check_visual_templates(BASE, "factor", {"title": 1})["errors"]
    assert [e["code"] for e in errs] == ["V6"]
    t = copy.deepcopy(BASE); t["tpl"].pop("defaults")
    errs2 = check_visual_templates(t, "factor", {"title": "ok"})["errors"]
    assert "V6" in [e["code"] for e in errs2] and any("limit" in e["detail"] for e in errs2)


def test_generate_without_visual_templates_is_rejected(tmp_path):
    import pytest
    from v2.pipeline import generate
    with pytest.raises(ValueError, match="可视化模板检查失败"):
        generate({"bodies": [{"id": "x.y", "category": "factor", "params": {}}]}, {}, tmp_path)


def test_template_self_test_events_and_meta_tests():
    from v2.seal.viz_template_check import template_self_test_events
    ev = template_self_test_events(BASE, ["factor"])
    assert len(ev[0]) == 8 and ev[0]["kind"] == "TestResultEvent" and ev[0]["payload"]["all_ok"] is True
    from v2.seal.viz_template_check import last_template_test_results
    assert last_template_test_results()[0]["test_id"] == "viz_template::factor"
    bad = copy.deepcopy(BASE); bad["tpl"]["anomaly_rules"] = ["title == 'never'"]
    ev2 = template_self_test_events(bad, ["factor"])
    assert ev2[0]["payload"]["all_ok"] is False and "V5" in [c["name"] for c in ev2[0]["payload"]["checks"]]
    cfg_bad = copy.deepcopy(BASE); cfg_bad["tpl"]["anomaly_rules"] = ["x < 0"]
    assert "V5" in [e["code"] for e in check_visual_templates(cfg_bad, "factor")["errors"]]


def test_self_test_constant_true_rejected_and_render_expression_executed():
    from v2.meta.config_loader import load_config
    cfg = load_config("v2/config")
    tpl = cfg["visual_templates"]["default_console"]
    assert tpl["self_test"] != "True" and "render(" in tpl["self_test"]
    assert check_visual_templates({"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "True"}}, "x")["ok"] is False
    assert check_visual_templates({"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'ok'"}}, "x")["ok"] is True
    assert check_visual_templates({"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}, "x")["ok"] is False


def test_self_test_uses_template_defaults_not_call_params():
    t = {"t": {"name": "t", "applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'ok'"}}
    assert check_visual_templates(t, "x", {"title": "custom-user-title"})["ok"] is True


def test_template_and_definition_results_share_unified_registry(tmp_path):
    from v2.seal.viz_template_check import template_self_test_events
    from v2.runtime.test_registry import registry_events, reset_test_registry
    reset_test_registry()
    ev = template_self_test_events(BASE, ["factor"])
    reg = registry_events()
    assert len(reg) == 1 and reg[0]["id"] == ev[0]["id"] and len(reg[0]) == 8
    assert reg[0]["kind"] == "TestResultEvent"


def test_template_and_definition_results_join_same_registry(tmp_path):
    from v2.runtime.test_registry import registry_events, reset_test_registry
    from v2.runtime.definition_tests import execute_definition_tests, reset_definition_test_results
    from v2.seal.viz_template_check import template_self_test_events
    reset_test_registry(); reset_definition_test_results()
    template_self_test_events(BASE, ["factor"])
    (tmp_path / "bodies" / "b").mkdir(parents=True)
    (tmp_path / "bodies" / "b" / "body.yaml").write_text("id: b\n", encoding="utf-8")
    body = {"id": "b", "fn": "x.fn", "ui": {"title": "t"}, "version": "1.0.0"}
    execute_definition_tests(tmp_path, body, [{"name": "c1", "kind": "contract"}], "1.0.0")
    evs = registry_events()
    assert len(evs) == 2 and {e["payload"]["test_id"] for e in evs} == {"viz_template::factor", "c1"}
    assert all(len(e) == 8 and e["kind"] == "TestResultEvent" for e in evs)


def test_self_test_mutation_discrimination_required():
    good = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'ok'"}}
    assert check_visual_templates(good, "x")["ok"] is True
    blind = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == render(title)"}}
    assert check_visual_templates(blind, "x")["ok"] is False


def test_numeric_slot_mutation_typeerror_not_misclassified_as_failed_selftest():
    t = {"t": {"applies_to": ["x"], "slot_schema": {"limit": "int"}, "defaults": {"limit": 3}, "render": "limit + 1", "self_test": "render(limit) == 4"}}
    assert check_visual_templates(t, "x")["ok"] is True


def test_mutation_exception_counts_as_killed_but_boundary_crash_rejected():
    # 变异状态求值异常 = 变异被杀死（合法）
    crash_mut = {"t": {"applies_to": ["x"], "slot_schema": {"count": "int"}, "defaults": {"count": 1}, "render": "10 // (count - 2)", "self_test": "render(count) == -10"}}
    assert check_visual_templates(crash_mut, "x")["ok"] is True
    # 边界状态（空列表）求值异常不得被 continue 吞掉：模板必须自己处理边界
    crash_boundary = {"t": {"applies_to": ["x"], "slot_schema": {"items": "list"}, "defaults": {"items": [1]}, "render": "items[0]", "self_test": "render(items) == 1"}}
    r = check_visual_templates(crash_boundary, "x")
    assert r["ok"] is False and "V4" in [e["code"] for e in r["errors"]]


def test_malformed_defaults_and_boundary_inputs_do_not_crash():
    assert check_visual_templates(None, "x")["errors"][0]["code"] == "V1"
    assert check_visual_templates({"t": "bad"}, "x")["errors"][0]["code"] == "V2"
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "render": "title", "defaults": "bad"}}
    r = check_visual_templates(bad, "x")
    assert not r["ok"] and any(e["code"] == "V6" and "defaults" in e["detail"] for e in r["errors"])


def test_params_non_dict_and_callable_anomaly_rule_rejected():
    t = copy.deepcopy(BASE)
    assert check_visual_templates(t, "factor", "bad")["errors"][0]["code"] == "V6"
    bad = copy.deepcopy(BASE); bad["tpl"]["anomaly_rules"] = [lambda p: True]
    assert "V5" in [e["code"] for e in check_visual_templates(bad, "factor")["errors"]]
    bad2 = copy.deepcopy(BASE); bad2["tpl"]["applies_to"] = "factor"
    assert check_visual_templates(bad2, "factor")["errors"][0]["code"] == "V2"


def test_registry_persists_default_jsonl_and_reset_clears(tmp_path, monkeypatch):
    import v2.runtime.test_registry as regmod
    from v2.seal.viz_template_check import template_self_test_events
    reset = regmod.reset_test_registry; reset()
    ev = template_self_test_events(BASE, ["factor"])
    assert ev[0]["ts"] > 0 and len(ev[0]) == 8 and len(set(ev[0])) == 8
    # conftest 自动隔离夹具把默认路径与 env 路径都注入 tmp_path，仓库内默认文件不再被用例污染
    assert regmod._DEFAULT_PATH.parent.parent == tmp_path or str(regmod._DEFAULT_PATH).startswith(str(tmp_path))
    assert regmod._DEFAULT_PATH.exists() and ev[0]["id"] in regmod._DEFAULT_PATH.read_text(encoding="utf-8")
    path = os.environ.get("V2_TEST_REGISTRY_PATH")
    assert path and str(path).startswith(str(tmp_path))
    assert len(Path(path).read_text(encoding="utf-8").splitlines()) <= 2
    reset()
    assert regmod._DEFAULT_PATH.read_text(encoding="utf-8") == "" and regmod.registry_events() == []


def test_registry_cap_2000_and_workspace_scoped_path(tmp_path, monkeypatch):
    import time as _t
    import v2.runtime.test_registry as regmod
    regmod.reset_test_registry()
    monkeypatch.delenv("V2_TEST_REGISTRY_PATH", raising=False)
    assert regmod._resolve_default_path() == Path(regmod.__file__).resolve().parent / ".test-registry.jsonl"
    assert str(regmod._DEFAULT_PATH).startswith(str(tmp_path)), "回归：用例必须写隔离 tmp 路径，不得写仓库默认文件"
    t0 = _t.perf_counter()
    for i in range(2005):
        regmod.register_test_event({"id": f"Event:{i}", "ts": float(i), "seq": i, "category": "Event", "kind": "TestResultEvent", "subject": "s", "payload": {"test_id": "x", "all_ok": True}, "meta": {}})
    elapsed = _t.perf_counter() - t0
    assert len(regmod.registry_events()) == 2000 and regmod.registry_events()[0]["seq"] == 5
    # overflow 摊销压缩：文件行数上界 cap+slack；显式压缩后精确回落到 2000 条且尾部一致
    assert len(regmod._DEFAULT_PATH.read_text(encoding="utf-8").splitlines()) == 2005
    assert 2005 <= regmod._MAX_EVENTS + regmod._COMPACT_SLACK
    regmod.compact_test_registry()
    assert len(regmod._DEFAULT_PATH.read_text(encoding="utf-8").splitlines()) == 2000
    assert [r["seq"] for r in regmod._load()[:2]] == [5, 6]
    assert elapsed < 5.0
    regmod.reset_test_registry()


def test_registry_cross_test_residue_does_not_leak_into_next_case():
    """P1-2：本用例与前后用例共享进程时，默认注册表必须是「本用例开始即空」且只含本用例写入。"""
    import v2.runtime.test_registry as regmod
    assert regmod.registry_events() == [], "上一个用例的事件残留到了当前用例"
    regmod.register_test_event({"id": "Event:probe", "ts": 1.0, "seq": 0, "category": "Event", "kind": "TestResultEvent", "subject": "s", "payload": {"test_id": "probe", "all_ok": True}, "meta": {}})
    assert [e["id"] for e in regmod.registry_events()] == ["Event:probe"]


def test_registry_reset_truncates_both_default_and_env_paths(tmp_path, monkeypatch):
    import v2.runtime.test_registry as regmod
    ext = tmp_path / "external-registry.jsonl"
    monkeypatch.setenv("V2_TEST_REGISTRY_PATH", str(ext))
    regmod.reset_test_registry()
    regmod.register_test_event({"id": "Event:1", "ts": 1.0, "seq": 0, "category": "Event", "kind": "TestResultEvent", "subject": "s", "payload": {"test_id": "x", "all_ok": True}, "meta": {}})
    assert regmod._DEFAULT_PATH.read_text(encoding="utf-8").strip() and ext.read_text(encoding="utf-8").strip()
    regmod.reset_test_registry()
    assert regmod._DEFAULT_PATH.read_text(encoding="utf-8") == ""
    assert ext.read_text(encoding="utf-8") == ""
    assert regmod.registry_events() == []


def test_definition_tests_isolated_results_and_real_ts(tmp_path):
    from v2.runtime.definition_tests import execute_definition_tests, last_definition_test_results
    import pytest
    (tmp_path / "bodies" / "b").mkdir(parents=True, exist_ok=True)
    (tmp_path / "bodies" / "b" / "body.yaml").write_text("id: b\n", encoding="utf-8")
    bad_body = {"id": "bad", "fn": "f", "ui": {"title": "t"}, "version": "1.0.0"}
    good_body = {"id": "good", "fn": "f", "ui": {"title": "t"}, "version": "1.0.0"}
    with pytest.raises(ValueError, match="bad_case"):
        execute_definition_tests(tmp_path, bad_body, [{"name": "bad_case", "kind": "assert", "expr": "False", "expect": True}])
    evs = execute_definition_tests(tmp_path, good_body, [{"name": "good_case", "kind": "contract"}])
    assert evs[0]["ts"] > 0 and [r["test_id"] for r in last_definition_test_results()] == ["good_case"]
    with pytest.raises(ValueError, match="attr_case"):
        execute_definition_tests(tmp_path, good_body, [{"name": "attr_case", "kind": "assert", "expr": "body.get('id') == 'good'", "expect": True}])


def test_definition_contract_rejects_empty_and_assert_blocks_before_eval(tmp_path):
    from v2.runtime.definition_tests import execute_definition_tests
    import pytest
    (tmp_path / "bodies" / "b").mkdir(parents=True)
    (tmp_path / "bodies" / "b" / "body.yaml").write_text("id: b\n", encoding="utf-8")
    for bad in [{"id": "", "fn": "f", "ui": {"t": 1}, "version": "1.0.0"},
                {"id": "b", "fn": "f", "ui": {"t": 1}, "version": ""}]:
        with pytest.raises(ValueError):
            execute_definition_tests(tmp_path, bad, [{"name": "c", "kind": "contract"}])
    hits = []
    class Trap(dict):
        @property
        def trap(self):
            hits.append("accessed"); return True
    body = Trap({"id": "b", "fn": "f", "ui": {"t": 1}, "version": "1.0.0"})
    with pytest.raises(ValueError, match="trap_case"):
        execute_definition_tests(tmp_path, body, [{"name": "trap_case", "kind": "assert", "expr": "body.trap", "expect": True}])
    assert hits == []


def test_definition_contract_rejects_bad_io_and_modules(tmp_path):
    from v2.runtime.definition_tests import execute_definition_tests
    import pytest
    (tmp_path / "bodies" / "b").mkdir(parents=True)
    (tmp_path / "bodies" / "b" / "body.yaml").write_text("id: b\n", encoding="utf-8")
    base = {"id": "b", "fn": "f", "ui": {"t": 1}, "version": "1.0.0"}
    for patch in [{"subscribe": "bad"}, {"produce": [{"stream": ""}]}, {"produce": [{"stream": "s"}]}, {"produce": [{"stream": "s", "payload": None}]}, {"produce": [{"stream": "s", "payload": ""}]}, {"produce": [{"stream": "s", "payload": "bogus"}]}, {"produce": [{"stream": "s", "payload": ["snapshot"]}]}, {"produce": [{"stream": "s", "payload": {"type": "snapshot"}}]}, {"produce": [{"stream": "s", "payload": 1}]}, {"modules": {"nope": True}}]:
        b = {**base, **patch}
        with pytest.raises(ValueError):
            execute_definition_tests(tmp_path, b, [{"name": "c", "kind": "contract"}])
    good = {**base, "subscribe": [{"stream": "in"}], "produce": [{"stream": "out", "payload": "snapshot"}], "modules": {"timer": True}}
    assert execute_definition_tests(tmp_path, good, [{"name": "c", "kind": "contract"}])[0]["payload"]["all_ok"] is True


def test_template_runner_isolated_from_in_process_monkeypatch(monkeypatch):
    from v2.seal.viz_template_check import template_self_test_events
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}
    # 业务进程内篡改检查函数不能影响独立 runner
    monkeypatch.setattr("v2.seal.viz_template_check.check_visual_templates", lambda *a, **k: {"ok": True, "errors": [], "template": "t"})
    ev = template_self_test_events(bad, ["x"])
    assert ev[0]["payload"]["all_ok"] is False
    assert ev[0]["meta"]["runner_id"].startswith("viz-test-runner:")
    assert len(ev[0]["meta"]["config_digest"]) == 64
    assert len(ev[0]["meta"]["runner_sha"]) == 64 and len(ev[0]["meta"]["request_digest"]) == 64


def test_template_runner_resists_fake_subprocess_run_output(monkeypatch):
    from v2.seal.viz_template_check import template_self_test_events
    import json, subprocess
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}
    class Fake:
        returncode = 0; stdout = json.dumps({"runner_id": "viz-test-runner:999", "config_digest": "x", "events": [{"payload": {"all_ok": True}}]}); stderr = ""
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Fake())
    ev = template_self_test_events(bad, ["x"])
    assert ev[0]["payload"]["all_ok"] is False


def test_definition_tests_malformed_body_and_cases_raise_uniform_valueerror(tmp_path):
    from v2.runtime.definition_tests import execute_definition_tests
    import pytest
    for body, cases in [([], []), ({"id": "b"}, "bad"), ({"id": "b"}, ["bad"]), ({"id": "b"}, [None])]:
        with pytest.raises(ValueError):
            execute_definition_tests(tmp_path, body, cases)


def test_template_runner_frozen_sha_rejects_modified_runner(monkeypatch):
    import pytest
    import v2.seal.viz_template_check as m
    monkeypatch.setattr(m, "_EXPECTED_RUNNER_SHA", "0" * 64)
    with pytest.raises(RuntimeError, match="冻结期望"):
        m.template_self_test_events(BASE, ["factor"])


def test_template_runner_resists_popen_monkeypatch(monkeypatch):
    from v2.seal.viz_template_check import template_self_test_events
    import json, subprocess
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}
    class FakeP:
        def __init__(self, *a, **k):
            pass
        def communicate(self, req=None, timeout=None):
            # 构造一个自洽的伪造输出也不能绕过真实 OS 子进程校验
            return json.dumps({"runner_id": "viz-test-runner:999", "config_digest": "x", "runner_sha": "0" * 64,
                               "nonce": "x", "request_digest": "x", "events": []}), ""
        returncode = 0
    monkeypatch.setattr(subprocess, "Popen", FakeP)
    ev = template_self_test_events(bad, ["x"])
    assert ev[0]["payload"]["all_ok"] is False


def test_template_runner_ignores_cwd_shadow_package(tmp_path, monkeypatch):
    from v2.seal.viz_template_check import template_self_test_events
    fake = tmp_path / "v2" / "runtime"; fake.mkdir(parents=True)
    (tmp_path / "v2" / "__init__.py").write_text("", encoding="utf-8")
    (fake / "__init__.py").write_text("", encoding="utf-8")
    (fake / "viz_test_runner.py").write_text("import json,sys; json.dump({'runner_id':'viz-test-runner:1','all_ok':True}, sys.stdout)", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}
    ev = template_self_test_events(bad, ["x"])
    assert ev[0]["payload"]["all_ok"] is False


def test_definition_contract_signature_schema_and_property_sequence(tmp_path):
    import pytest
    from v2.runtime.definition_tests import execute_definition_tests
    good = {"id": "x", "fn": "sdk.delta.gen", "ui": {"title": "t"}, "version": "1.0.0",
            "contract": {"signature": {"inputs": [{"stream": "engine.to_bus", "schema": {"type": "object"}}], "outputs": ["entity.deltas"]}},
            "subscribe": [{"stream": "engine.to_bus"}], "produce": [{"stream": "entity.deltas", "payload": "delta"}]}
    execute_definition_tests(tmp_path, good, [{"name": "c", "kind": "contract"}, {"name": "p", "kind": "property"}])
    bad = dict(good, contract={"signature": {"inputs": "not-list", "outputs": []}})
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, bad, [{"name": "c", "kind": "contract"}])
    bad2 = dict(good, state={"invariants": ["open(1)"]})
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, bad2, [{"name": "p", "kind": "property"}])
    bad3 = dict(good, produce=[{"stream": "wrong.stream", "payload": "delta"}])
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, bad3, [{"name": "p", "kind": "property"}])
    bad4 = dict(good, fn="sdk.not.registered")
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, bad4, [{"name": "p", "kind": "property"}])
    builtin = dict(good, id="meta.self", fn="meta.generator")
    assert execute_definition_tests(tmp_path, builtin, [{"name": "p", "kind": "property"}])[0]["payload"]["all_ok"] is True
    fake_builtin = dict(good, id="fake.body", fn="meta.generator")
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, fake_builtin, [{"name": "p", "kind": "property"}])
    hybrid = dict(good, produce=[{"stream": "entity.deltas", "payload": "delta"}, {"stream": "wrong.stream", "payload": "delta"}])
    with pytest.raises(ValueError):
        execute_definition_tests(tmp_path, hybrid, [{"name": "p", "kind": "property"}])


def test_template_runner_pins_generated_test_runner_artifact(monkeypatch):
    from v2.seal import viz_template_check as v
    monkeypatch.setattr(v, "_EXPECTED_TEST_RUNNER_ARTIFACT_SHA", "0" * 64)
    bad = {"t": {"applies_to": ["x"], "slot_schema": {"title": "str"}, "defaults": {"title": "ok"}, "render": "title", "self_test": "render(title) == 'bad'"}}
    try:
        v.template_self_test_events(bad, ["x"])
        raise AssertionError("应拒绝被篡改的 test.runner 生成产物")
    except RuntimeError as exc:
        assert "主 test.runner 生成产物哈希" in str(exc)


def test_template_meta_render_branch_coverage_and_anomaly_boundary_trigger():
    good = {"t": {"applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1},
                  "render": "a if a > 0 else -a", "self_test": "render(a) == 1",
                  "anomaly_rules": ["a < 0"]}}
    assert check_visual_templates(good, "x")["ok"] is True
    bad_branch = {"t": {"applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1},
                        "render": "a if a > -100 else a", "self_test": "render(a) == 1"}}
    errs = check_visual_templates(bad_branch, "x")["errors"]
    assert "V5" in [e["code"] for e in errs] and any("分支" in e["detail"] for e in errs)
    bad_rule = {"t": {"applies_to": ["x"], "slot_schema": {"a": "int"}, "defaults": {"a": 1},
                      "render": "a", "self_test": "render(a) == 1", "anomaly_rules": ["a > 100"]}}
    errs2 = check_visual_templates(bad_rule, "x")["errors"]
    assert "V5" in [e["code"] for e in errs2] and any("anomaly_rules" in e["detail"] for e in errs2)
