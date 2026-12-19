"""P0-A 外部参照接口包自检：无向量 WAITING、schema/外部性拒绝、正确向量 OK、错误向量可判别、盲测输入完整。"""
from __future__ import annotations
import importlib.util, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REF = ROOT / "v2/evidence/p2-e/external-ref"
ACTUAL = ROOT / "v2/evidence/p2-e/second-oracle/actual_run1.json"


def _load_mod():
    p = REF / "verify_external_vectors.py"
    spec = importlib.util.spec_from_file_location("verify_external_vectors_r33", p)
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


def _vec(provider=None):
    return {
        "schema_version": "p2e.external-vectors.v1",
        "provider": provider or {"name": "External Reference Lab", "kind": "external-third-party-implementation",
                                  "external_to_repo": True, "derived_from_repo": False,
                                  "provenance": "independent report 2026-12-20 sha256:demo", "authors": ["External Researcher"],
                                  "date": "2026-12-20"},
        "inputs_id": "t28+scenario-b.v1",
        "bodies": {
            "tick_source": {"checks": [
                {"id": "tick0-price", "path": "steps.0.outputs.0.payload.price", "op": "approx", "expected": 100.0, "tolerance": 1e-6},
                {"id": "tick0-cursor", "path": "steps.0.state.cursor", "op": "eq", "expected": 1}]},
            "factor_calc": {"checks": [
                {"id": "ma20-at-20", "path": "steps.19.outputs.0.payload.ma20", "op": "approx", "expected": 101.575, "tolerance": 1e-6}]},
        },
    }


def test_external_ref_bundle_files_and_blind_inputs():
    for f in ("EXTERNAL-REFERENCE-CONTRACT.md", "external-vectors.schema.json", "verify_external_vectors.py",
              "FORMULA-SPEC-GAPS.md", "inputs-and-spec/inputs.json", "inputs-and-spec/specs.json",
              "inputs-and-spec/derivability.json"):
        assert (REF / f).exists(), f
    assert (ROOT / "v2/specs/numeric-behavior-spec.md").exists()
    inputs = json.loads((REF / "inputs-and-spec/inputs.json").read_text(encoding="utf-8"))
    assert len(inputs["bodies"]) == 13 and set(inputs.get("supplementary", {})) == {"delay_feedback.b", "signal_pool.b"}
    # 盲测输入不得夹带 expected/actual/golden 输出
    txt = (REF / "inputs-and-spec/inputs.json").read_text(encoding="utf-8")
    for banned in ('"expected"', '"actual"', '"golden"', '"ma20": 101.575'):
        assert banned not in txt
    assert not (REF / "external-vectors.json").exists()  # 不得提交占位外部向量
    import hashlib
    man = json.loads((REF / "manifest.json").read_text(encoding="utf-8"))
    assert man["status"] == "WAITING_EXTERNAL_INPUT" and man["golden_placeholder_generated"] is False
    for row in man["files"]:
        b = (ROOT / row["file"]).read_bytes()
        assert len(b) == row["bytes"] and hashlib.sha256(b).hexdigest() == row["sha256"], row["file"]


def test_external_ref_waiting_and_discrimination(tmp_path):
    mod = _load_mod()
    w = mod.build_report()  # 默认 external-vectors.json 不存在
    assert w["status"] == "WAITING_EXTERNAL_INPUT" and w["golden_placeholder_generated"] is False
    good_path = tmp_path / "good.json"; good_path.write_text(json.dumps(_vec(), ensure_ascii=False), encoding="utf-8")
    ok = mod.build_report(good_path, ACTUAL)
    assert ok["status"] == "OK" and ok["passed"] == 3 and ok["failed"] == 0, ok
    bad = _vec(); bad["bodies"]["tick_source"]["checks"][0]["expected"] = 999.0
    bad_path = tmp_path / "bad.json"; bad_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
    mm = mod.build_report(bad_path, ACTUAL)
    assert mm["status"] == "MISMATCH" and mm["failed"] == 1 and mm["mismatches"][0]["id"] == "tick0-price", mm
    internal = _vec({"name": "self", "kind": "external-third-party-implementation", "external_to_repo": True,
                     "derived_from_repo": False, "provenance": "internal note 12345",
                     "authors": ["mentor-agent:o_000bLRTX9Lw"], "date": "2026-12-20"})
    ip = tmp_path / "internal.json"; ip.write_text(json.dumps(internal, ensure_ascii=False), encoding="utf-8")
    rej = mod.build_report(ip, ACTUAL)
    assert rej["status"] == "REJECTED_NOT_EXTERNAL", rej
