"""第79轮（TXT-36/57 收口）：设计器/注册表改为配置体 + 元统一体生成产物，不再手写类。"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from v2.meta.assemble import BodyInstance
from v2.meta.config_loader import load_config
from v2.runtime.spawn import BusinessInstance, spawn
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _runtime(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    rt = spawn(clock=lambda: 1.0, config_dir=cfg, artifacts_dir=art)
    return rt, cfg, art


def test_designer_registry_are_config_bodies_with_generated_artifacts():
    cfg = load_config(ROOT / "config")
    by_id = {b["id"]: b for b in cfg["bodies"]}
    for bid, fn_ref in (("workbench.designer", "sdk.workbench.designer"), ("workbench.registry", "sdk.workbench.registry")):
        assert bid in by_id, bid
        assert by_id[bid]["fn"] == fn_ref
        assert (ROOT / "config" / "bodies" / bid / "body.yaml").is_file()
        gen = ROOT / "artifacts" / f"{bid}.generated.py"
        assert gen.is_file() and gen.read_text(encoding="utf-8").startswith("# GENERATED - DO NOT EDIT"), gen
        txt = ROOT / "artifacts" / f"{bid}.generated.txt"
        assert txt.is_file()
    # 手写类文件已移除，且 Workbench 不再引用
    assert not (ROOT / "ui" / "designer_body.py").exists()
    wb_src = (ROOT / "workbench.py").read_text(encoding="utf-8")
    assert "designer_body" not in wb_src and "class DesignerBody" not in wb_src


def test_spawn_instantiates_designer_registry_from_generated_artifacts(tmp_path):
    rt, cfg, art = _runtime(tmp_path)
    eng = rt["engine"]
    for bid in ("workbench.designer", "workbench.registry"):
        b = eng.bodies[bid]
        assert isinstance(b, BusinessInstance) and isinstance(b, BodyInstance)
        # fn 来自生成产物模块（而不是 v2.ui）
        mod = getattr(b.fn, "__module__", "")
        assert "generated" in mod, (bid, mod)
        assert isinstance(b.snapshot_bytes(), bytes) and b.restore_bytes(b.snapshot_bytes()) == b.state


def test_workbench_attaches_to_spawned_bodies_and_seal_ok(tmp_path):
    rt, cfg, art = _runtime(tmp_path)
    wb = Workbench(cfg, art, meta=rt["meta"], runtime=rt)
    u = wb._unified_runtime()
    eng = rt["engine"]
    assert u["engine"] is eng and u["bus"] is eng.bus
    assert u["designer"] is eng.bodies["workbench.designer"] and u["registry"] is eng.bodies["workbench.registry"]
    assert getattr(u["designer"], "workbench", None) is wb and getattr(u["registry"], "workbench", None) is wb
    assert u["seal"]["ok"] is True and u["seal"]["templates_ok"] is True and u["seal"]["formation_ok"] is True
    before = eng.counters.get("workbench.designer", {}).get("in", 0)
    r = wb.designer_dispatch("render")
    assert r.get("ok") is True and r.get("slots")
    assert eng.counters["workbench.designer"]["in"] == before + 1
    reg = wb.registry_dispatch("snapshot")
    assert isinstance(reg, dict) and eng.counters["workbench.registry"]["in"] == 1


def test_designer_registry_artifacts_regenerate_byte_identical(tmp_path):
    from v2 import pipeline
    from v2.meta.assemble import assemble
    rt, cfg, art = _runtime(tmp_path)
    config = load_config(cfg)
    defs = {b["id"]: assemble(b, rt["meta"].resolver) for b in config["bodies"]}
    out = pipeline.generate(config, defs, tmp_path / "regen", meta=rt["meta"])
    for bid in ("workbench.designer", "workbench.registry"):
        for ext, key in (("generated.py", "code_path"), ("generated.txt", "path")):
            a = (art / f"{bid}.{ext}").read_bytes()
            b = Path(out[bid][key]).read_bytes()
            assert hashlib.sha256(a).hexdigest() == hashlib.sha256(b).hexdigest(), (bid, ext)