"""R16 严格裁决技术缺口补强：V10 时延实测、阶段3每模板下游效应、阶段4 CI 固化、探针运行期加载。"""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_v10_config_to_canvas_server_push_under_25ms():
    from v2.tools import v10_latency_probe
    res = v10_latency_probe.run()
    assert res["rounds"] == 30 and res["limit_ms"] == 25.0
    assert res["all_under_limit"] is True, res
    for k in ("min_ms", "median_ms", "p95_ms", "max_ms"):
        assert res[k] < 25.0, (k, res[k])
    ev = json.loads((ROOT / "v2/evidence/h-wb/V10-latency.json").read_text(encoding="utf-8"))
    assert ev["all_under_limit"] is True and ev["max_ms"] < 25.0 and ev["limit_ms"] == 25.0
    assert len(ev["samples_ms"]) == 30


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
    assert d["runtime_load"]["all_ok"] is True and len(d["runtime_load"]["loaded"]) == 14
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
