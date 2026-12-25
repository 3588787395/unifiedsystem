"""R24：L2/L10/M4/M6/M7 静态门禁、M5 新增业务体后 meta 行数 diff=0。"""
from __future__ import annotations
import copy, hashlib, json, shutil
from pathlib import Path
import yaml
from v2.tools import static_audit
ROOT = Path(__file__).resolve().parents[2]


def test_l2_l10_m4_m6_m7_static_audit_all_pass():
    res = static_audit.run_all(ROOT)
    assert res["ok"] is True, {k: v.get("violations") or v.get("problems") or v for k, v in res.items() if isinstance(v, dict) and v.get("ok") is False}
    assert res["L2"]["core_groups"] == ["engine", "meta"]
    assert res["L2"]["third_core_symbols_outside_whitelist"] == []
    assert res["L10"]["forbidden_hits"] == [] and res["L10"]["lines"] <= 800
    assert res["M4"]["negative_import_subprocess_rejected"] is True
    assert res["M7"]["negative_logic_rejected"] is True
    p = ROOT / "v2/evidence/static/static-audit.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_m7_rejects_inline_logic_and_m4_rejects_non_whitelist_import():
    bad = static_audit.scan_config_text("id: x\nbehavior:\n  logic: 'lambda x: x'\ncode: 'import os'\n", "bad.yaml")
    assert bad["ok"] is False and len(bad["problems"]) >= 2
    assert static_audit.allowed_meta_import("subprocess") is False
    assert static_audit.allowed_meta_import("v2.evolution") is False
    assert static_audit.allowed_meta_import("v2.core.invariants") is True


def test_m5_adding_new_business_body_keeps_meta_lines_and_hashes_unchanged(tmp_path):
    from v2.meta.config_loader import load_config
    from v2.runtime.spawn import spawn
    from v2.meta.assemble import assemble
    from v2.meta.resolver import Resolver
    from v2.pipeline import generate
    meta_files = sorted((ROOT / "v2/meta").glob("*.py"))
    before = {p.name: (len(p.read_text(encoding="utf-8").splitlines()), hashlib.sha256(p.read_bytes()).hexdigest()) for p in meta_files}
    cfg = tmp_path / "config"; shutil.copytree(ROOT / "v2/config", cfg)
    body = yaml.safe_load((ROOT / "v2/config/bodies/factor_calc/body.yaml").read_text(encoding="utf-8"))
    new = copy.deepcopy(body); new["id"] = "probe.m5"
    new["state"]["schema"] = "factor.m5probe"
    new["subscribe"][0]["stream"] = "market.bars"
    new["produce"][0]["stream"] = "factor.m5probe"
    new["behavior"]["output_stream"] = "factor.m5probe"
    d = cfg / "bodies" / "probe.m5"; d.mkdir(parents=True, exist_ok=True)
    (d / "body.yaml").write_text(yaml.safe_dump(new, allow_unicode=True, sort_keys=False), encoding="utf-8")
    (cfg / "streams" / "factor.m5probe.yaml").write_text("name: factor.m5probe\nschema: FactorEvent\npayloadSemantics: snapshot\npartitionKey: symbol\nbackpressure: block\ncapacity: 4096\n", encoding="utf-8")
    rt = spawn(clock=lambda: 1.0, config_dir=str(ROOT / "v2/config"), artifacts_dir=str(ROOT / "v2/artifacts"))
    cfg_obj = load_config(cfg)
    defs = {b["id"]: assemble(b, Resolver(rt["loader"])) for b in cfg_obj["bodies"]}
    out = generate(cfg_obj, defs, tmp_path / "artifacts", meta=rt["meta"])
    after = {p.name: (len(p.read_text(encoding="utf-8").splitlines()), hashlib.sha256(p.read_bytes()).hexdigest()) for p in meta_files}
    assert before == after
    assert "probe.m5" in out and (tmp_path / "artifacts" / "probe.m5.generated.py").exists()
    ev = {"all_ok": True, "new_body": "probe.m5", "artifact_created": True, "meta_files": before, "meta_diff_lines": 0, "meta_hashes_identical": True}
    p = ROOT / "v2/evidence/m5/meta-diff-zero.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(ev, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_c1_t6_hot_sync_delete_propagates_to_engine_bodies(tmp_path):
    from v2.workbench import Workbench, hot_sync
    from v2.runtime.spawn import spawn
    cfg = tmp_path / "config"; art = tmp_path / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg); shutil.copytree(ROOT / "v2/artifacts", art)
    wb = Workbench(cfg, art)
    # 用工作台新增一个纯配置体并热同步，再删除它，验证引擎/订阅/定时器全部移除
    tpl = wb.templates()["rolling_indicator"]
    body = json.loads(json.dumps(tpl["body"])); stream = json.loads(json.dumps(tpl["stream"]))
    body["id"] = "probe.del"; stream["name"] = "factor.del"
    body["produce"][0]["stream"] = "factor.del"; body["behavior"]["output_stream"] = "factor.del"
    res = wb.put_body({"body": body, "streams": [stream], "test": False})
    assert res["ok"], res
    assert wb.publish_body("probe.del", approvals=["human:reviewer-a"])["ok"]
    rt = spawn(clock=lambda: 1.0, config_dir=str(cfg), artifacts_dir=str(art))
    h1 = hot_sync(rt); assert h1["ok"] and "probe.del" in rt["engine"].bodies
    assert wb.delete_body("probe.del")["ok"]
    assert wb.publish_body("probe.del", approvals=["human:reviewer-a"])["ok"]
    h2 = hot_sync(rt); assert h2["ok"]
    assert "probe.del" not in rt["engine"].bodies
    assert all("probe.del" not in subs for subs in rt["engine"].bus.subscriptions.values())
    assert all(x[2] != "probe.del" for x in rt["engine"].timer._heap)


def test_p2e_independent_oracle_golden_vectors_and_mutation():
    import subprocess, sys
    p = subprocess.run([sys.executable, "-X", "utf8", str(ROOT / "v2/tools/independent_oracle.py")], capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    ev = json.loads((ROOT / "v2/evidence/p2-e/independent-oracle.json").read_text(encoding="utf-8"))
    assert ev["ok"] is True and ev["generated_count"] == 17 and ev["unique_pids"] == 4
    assert ev["oracle_imports_v2"] is False and ev["mutation_self_test"]["detected"] is True
    assert len(ev["four_entries"]) == 4 and all(r["ok"] for r in ev["four_entries"])
