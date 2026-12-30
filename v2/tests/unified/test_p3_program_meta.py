"""P3：L1 纯配置元统一体 G1–G6：结构化校验、确定性 JSON 产物、真实引擎测试与发布候选。"""
from __future__ import annotations

from pathlib import Path

import yaml

from v2.meta.program_meta import ProgramMeta

PROGRAMS = Path(__file__).resolve().parents[2] / "resources" / "programs"


def _write(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(data, allow_unicode=True), encoding="utf-8")


def _cfg(root: Path, *, limit=5, fn="operator.window_guard"):
    _write(root / "project.yaml", {"name": "meta-demo"})
    _write(root / "streams" / "in.yaml", {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "streams" / "out.yaml", {"name": "out", "schema": "SampleOut", "payloadSemantics": "snapshot", "version": "1.0.0"})
    _write(root / "bodies" / "guard" / "body.yaml", {
        "id": "guard", "fn": fn, "version": "1.0.0", "params": {"limit": limit},
        "subscribe": [{"stream": "in", "backpressure": "block"}],
        "produce": [{"stream": "out", "payload": "snapshot"}], "ui": {"title": "Guard"},
    })


def test_g1_to_g6_pipeline_renders_deterministic_json_and_real_engine_test(tmp_path):
    cfg = tmp_path / "cfg"
    _cfg(cfg)
    meta = ProgramMeta(cfg, programs_dir=PROGRAMS, artifact_dir=tmp_path / "artifacts")
    v = meta.validate()
    assert v["ok"] and v["plan"].units[0]["id"] == "guard"
    g1 = meta.generate()
    g2 = ProgramMeta(cfg, programs_dir=PROGRAMS, artifact_dir=tmp_path / "artifacts2").generate()
    assert g1["ok"] and g1["artifact_hash"] == g2["artifact_hash"]
    assert g1["artifact_bytes"] == g2["artifact_bytes"]
    assert g1["path"].endswith(".plan.json") and not list((tmp_path / "artifacts").glob("*.py"))
    manifest = g1["manifest"]
    assert manifest["generator"] == "meta.program" and manifest["plan_hash"] == v["plan_hash"]
    assert manifest["units"][0]["resource"]["protocol"]["key"] == "operator.window_guard"
    assert set(manifest["units"][0]["resource"]["protocol"]) == {
        "key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe"}
    report = meta.pipeline()
    assert report["ok"] and report["stage"] == "tested"
    assert report["test"]["snapshot_roundtrip"] == {"guard": True}
    assert report["test"]["removed_all"] is True


def test_validate_reports_structured_problems_for_missing_resource_and_bad_params(tmp_path):
    cfg = tmp_path / "cfg"
    _cfg(cfg, fn="operator.missing")
    report = ProgramMeta(cfg, programs_dir=PROGRAMS).validate()
    assert report["ok"] is False and report["problems"]
    assert report["plan"] is None
    _cfg(cfg, limit=0)
    report2 = ProgramMeta(cfg, programs_dir=PROGRAMS).validate()
    assert report2["ok"] is False
    assert any(p["code"].startswith("PRG-") or p["code"].startswith("RES-") for p in report2["problems"])
    g = ProgramMeta(cfg, programs_dir=PROGRAMS).generate()
    assert g["ok"] is False and g["artifact_hash"] is None and g["problems"]


def test_generate_hash_changes_with_config_and_publish_candidate_is_isolated(tmp_path):
    cfg = tmp_path / "cfg"
    _cfg(cfg, limit=5)
    meta = ProgramMeta(cfg, programs_dir=PROGRAMS)
    h1 = meta.generate()["artifact_hash"]
    _cfg(cfg, limit=7)
    h2 = ProgramMeta(cfg, programs_dir=PROGRAMS).generate()["artifact_hash"]
    assert h1 != h2
    txn, cand = meta.begin_publish()
    body = yaml.safe_load((cfg / "bodies" / "guard" / "body.yaml").read_text(encoding="utf-8"))
    body["params"]["limit"] = 9
    cand.write_body(body)
    assert cand.validate()["ok"] is True
    published = cand.publish()
    assert published["ok"] is True
    assert yaml.safe_load((cfg / "bodies" / "guard" / "body.yaml").read_text(encoding="utf-8"))["params"]["limit"] == 9
    txn2, cand2 = meta.begin_publish()
    body["params"]["limit"] = 10
    cand2.write_body(body)
    published2 = cand2.publish()
    assert txn2.rollback(published2["token"])["ok"] is True
    assert yaml.safe_load((cfg / "bodies" / "guard" / "body.yaml").read_text(encoding="utf-8"))["params"]["limit"] == 9


def test_verify_artifact_detects_on_disk_tamper_and_stale(tmp_path):
    """P1-4 补强：真实改写落盘 .plan.json 后重新加载拒绝；正常落盘重新加载通过。"""
    cfg = tmp_path / "cfg"
    _cfg(cfg, limit=5)
    meta = ProgramMeta(cfg, programs_dir=PROGRAMS, artifact_dir=tmp_path / "artifacts")
    gen = meta.generate()
    assert gen["ok"] is True
    path = Path(gen["path"])
    verifier = ProgramMeta(cfg, programs_dir=PROGRAMS)
    assert verifier.verify_artifact(path)["ok"] is True
    raw = path.read_bytes()
    path.write_bytes(raw[:-1] + (b" " if raw[-1:] != b" " else b"\n"))
    tampered = verifier.verify_artifact(path)
    assert tampered["ok"] is False and tampered["errors"]
    assert any("不一致" in e or "改写" in e or "解析" in e for e in tampered["errors"])
    path.write_bytes(raw)
    assert verifier.verify_artifact(path)["ok"] is True
    _cfg(cfg, limit=8)  # 配置变更后旧产物过期，重新加载必须拒绝
    stale = verifier.verify_artifact(path)
    assert stale["ok"] is False and any("不一致" in e for e in stale["errors"])
