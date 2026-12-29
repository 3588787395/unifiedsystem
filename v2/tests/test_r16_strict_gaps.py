"""R16 严格裁决技术缺口补强：V10 时延实测、阶段3每模板下游效应、阶段4 CI 固化、探针运行期加载。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_v10_config_to_canvas_server_push_under_25ms():
    from v2.tools import v10_latency_probe
    res = v10_latency_probe.run()
    assert res["rounds"] == 30 and res["limit_ms"] == 25.0
    assert res["warmup"] == 10 and res["prewarm_rounds"] == 1 and res["max_attempts"] == 5
    assert res["all_under_limit"] is True, res
    assert 1 <= res["attempts_used"] <= 5 and len(res["attempts"]) == res["attempts_used"]
    assert any(a["all_under_limit"] is True and a["max_ms"] < 25.0 for a in res["attempts"])
    assert res["transient_spikes_recovered"] == (res["attempts_used"] > 1)
    assert res["first_attempt_all_under_limit"] == res["attempts"][0]["all_under_limit"]
    assert res["first_attempt_spike_recovered"] == ((not res["attempts"][0]["all_under_limit"]) and bool(res["all_under_limit"]))
    assert len(res["attempt_medians_ms"]) == res["attempts_used"] and res["median_of_attempt_medians_ms"] < 25.0
    for k in ("min_ms", "median_ms", "p95_ms", "max_ms"):
        assert res[k] < 25.0, (k, res[k])
    ev = json.loads((ROOT / "v2/evidence/h-wb/V10-latency.json").read_text(encoding="utf-8"))
    assert ev["all_under_limit"] is True and ev["max_ms"] < 25.0 and ev["limit_ms"] == 25.0
    assert len(ev["samples_ms"]) == 30
    assert ev["warmup"] == 10 and ev["prewarm_rounds"] == 1 and ev["max_attempts"] == 5
    assert 1 <= ev["attempts_used"] <= 5


def test_stage3_every_template_has_observed_downstream_or_sink_effect():
    s3 = json.loads((ROOT / "v2/evidence/stage3/live-deploy/live-deploy-evidence.json").read_text(encoding="utf-8"))
    ts = s3["templates"]
    assert len(ts) == 100 and s3["summary"]["all_done"] is True
    # 不存在“无下游事件且无汇副作用”的模板；event 模板必须有 live_outputs>0，sink 模板必须 sink_effect_observed=True
    missing = []
    for tid, row in ts.items():
        if row["output_mode"] == "event":
            if not (row.get("live_outputs", 0) > 0 and row.get("live_effect_observed")):
                missing.append(tid)
        elif row["output_mode"] == "sink_side_effect":
            if not row.get("sink_effect_observed"):
                missing.append(tid)
        else:
            missing.append(tid)
        assert all(row["six"].values()), tid
    assert missing == [], missing
    assert s3["summary"]["templates_event_output"] == 85 and s3["summary"]["templates_sink_side_effect"] == 15


def test_stage3_generated_tests_are_deterministic_no_random_tmp_paths():
    files = sorted((ROOT / "v2/evidence/stage3/live-deploy/generated-tests").glob("*_test.py"))
    assert len(files) == 100
    bad = []
    for p in files:
        t = p.read_text(encoding="utf-8")
        if "/tmp/s3-synth-" in t and "/tmp/s3-synth-deterministic" not in t:
            bad.append(p.name)
        if "/tmp/s3-synth-deterministic" in t:
            assert "/tmp/s3-synth-deterministic/" in t
    assert bad == [], bad


def test_bootstrap_probe_runtime_load_all_ok_and_stage4_in_ci():
    import subprocess, sys
    cp = subprocess.run([sys.executable, "-X", "utf8", "v2/tools/bootstrap_probe.py"], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert cp.returncode == 0, cp.stderr[-500:]
    d = json.loads(cp.stdout)
    assert d["runtime_load"]["all_ok"] is True and len(d["runtime_load"]["loaded"]) == 17
    assert all(d["runtime_load"]["loaded"].values())
    assert d["engine_participates"] is False and d["l1_regen_equal"] is True
    wf = (ROOT / ".github/workflows/v2-seal.yml").read_text(encoding="utf-8")
    assert "v2/tools/stage3_live_deploy.py" in wf and "v2/tools/stage4_independent.py" in wf
    assert "unittest discover -s v2/tests" in wf and "pytest v2/tests" in wf


def test_a6_restore_snapshot_refuses_without_migration_and_allows_with_major_migration():
    from v2.evolution import restore_snapshot
    old = {"state": {"fields": ["a", "b"], "version": "1.0.0"}}
    new = {"state": {"fields": ["a"], "version": "2.0.0"}}
    denied = restore_snapshot(old, new, migration=None)
    assert denied["ok"] is False and any("migration" in p for p in denied["problems"])
    downgrade = restore_snapshot(old, {"state": {"fields": ["a"], "version": "1.0.1"}}, migration="m1")
    assert downgrade["ok"] is False and any("主版本" in p for p in downgrade["problems"])
    allowed = restore_snapshot(old, new, migration="m1")
    assert allowed["ok"] is True and allowed["migrated"] == "m1"


def test_loader_prefers_generated_and_never_calls_legacy_factory_for_configured(monkeypatch):
    """纯配置运行期：14 个引擎常驻体必须走生成产物；把 legacy operators.factory 替换为必抛异常后逐一重查仍全可调用。"""
    from v2.runtime.spawn import spawn
    from v2.resources import operators
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    loader = rt["loader"]
    def _boom(*a, **k):
        raise AssertionError("legacy operators.factory 不应被调用")
    monkeypatch.setattr(operators, "factory", _boom)
    loader.invalidate_generated()  # 清缓存强制从生成产物重新加载
    gen_refs = loader._generated_refs()
    builtin = {"meta.generator", "terminal.display"}
    cfg_bodies = load_cfg_bodies()
    assert len(cfg_bodies) == 17
    for b in cfg_bodies:
        ref = b.get("fn") or ((b.get("contract") or {}).get("fnRef"))
        assert ref in builtin or ref in gen_refs, (b.get("id"), ref)
        assert callable(loader.lookup(ref)), ref
    rt["engine"].tick(); rt["engine"].deliver()
    assert sorted(rt["engine"].bodies) == sorted(b["id"] for b in cfg_bodies)
    # 生成器不得再生成回落手写注册表的 build()
    src = (ROOT / "v2/meta/codegen.py").read_text(encoding="utf-8")
    assert "from v2.resources.operators import factory" not in src


def test_service_generated_bodies_have_no_legacy_factory_fallback(tmp_path):
    """R100-09/ARCH-03：三服务体在 operators.py 无同名 factory 条目，缺生成物时 loader 拒绝回落。"""
    from v2.meta.config_loader import load_config
    from v2.resources import operators
    from v2.resources.loader import ResourceLoader
    refs = ("sdk.workbench.designer", "sdk.workbench.registry", "sdk.test.runner")
    src = (ROOT / "v2/resources/operators.py").read_text(encoding="utf-8")
    for ref in refs:
        assert ref not in operators.RESOURCE_SCHEMAS, ref
        try:
            operators.factory(ref, {})
        except KeyError:
            pass
        else:
            raise AssertionError(f"legacy factory 仍可构造 {ref}")
        assert ref not in src, ref
    bodies = {b["id"]: b for b in load_config(ROOT / "v2/config")["bodies"]}
    loader = ResourceLoader({"meta": type("M", (), {"fn": lambda *a, **k: None})(),
                             "terminal": type("T", (), {"fn": lambda *a, **k: None})()},
                            artifacts_dir=tmp_path)
    for bid in ("workbench.designer", "workbench.registry", "test.runner"):
        body = bodies[bid]
        assert body.get("behavior") is not None
        try:
            loader.lookup_body(body)
        except KeyError:
            pass
        else:
            raise AssertionError(f"缺生成物时 {bid} 不得回落到手写 factory")
        try:
            loader.lookup(body["fn"])
        except KeyError:
            pass
        else:
            raise AssertionError(f"缺生成物时 lookup({body['fn']}) 不得回落到手写 factory")
    # 有生成物时三服务仍须提供完整 ResourceProtocol（R4 门禁）且 selfTest 通过，不因删除旧兼容 schema 失配
    repo_loader = ResourceLoader({"meta": type("M", (), {"fn": lambda *a, **k: None})(),
                                  "terminal": type("T", (), {"fn": lambda *a, **k: None})()},
                                 artifacts_dir=ROOT / "v2/artifacts")
    for ref in refs:
        row = repo_loader.resource_protocol(ref)
        assert set(row) == set(ResourceLoader.PROTOCOL_FIELDS) and row["selfTest"] is True, ref


def load_cfg_bodies():
    from v2.meta.config_loader import load_config
    return load_config(ROOT / "v2/config")["bodies"]
