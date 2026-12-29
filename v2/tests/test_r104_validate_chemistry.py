"""R104：编辑即校验必须与生成硬门一致——validate_payload/_validate_dir 返回真实键合并拦截键合违规。"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

import yaml

from v2.meta.config_loader import load_config
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def test_r104_validate_payload_returns_real_chemistry_for_valid_config(tmp_path):
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    cfg = load_config(ROOT / "config")
    body = next(b for b in cfg["bodies"] if b["id"] == "factor_calc")
    res = wb.validate_payload({"body": copy.deepcopy(body), "streams": cfg.get("streams") or []})
    assert res["ok"] is True
    chem = res.get("chemistry")
    assert isinstance(chem, dict) and chem["ok"] is True and chem["bonds"]
    assert set(chem["types"]) == {"共价键", "离子键", "金属键", "氢键", "配位键"}


def test_r104_validate_dir_surfaces_chemistry_violation_and_fails_ok(tmp_path):
    cfg_dir = tmp_path / "config"
    shutil.copytree(ROOT / "config", cfg_dir)
    cfg = load_config(ROOT / "config")
    base = next(b for b in cfg["bodies"] if b["id"] == "factor_calc")
    for bid, sub, prod in (("r104.a", "s.b", "s.a"), ("r104.b", "s.a", "s.b")):
        b = copy.deepcopy(base)
        b["id"], b["subscribe"], b["produce"] = bid, [sub], [prod]
        b.pop("role", None); b["timer"] = []; b["children"] = []
        p = cfg_dir / "bodies" / bid / "body.yaml"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(yaml.safe_dump(b, allow_unicode=True, sort_keys=False), encoding="utf-8")
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    checked = wb._validate_dir(cfg_dir)
    assert checked["ok"] is False
    chem = checked["chemistry"]
    assert chem["ok"] is False and any(v.get("rule") == "CHEM-R9" for v in chem["violations"])
    assert any(p.get("rule") == "CHEM-R9" and "键合违规" in p.get("detail", "") for p in checked["problems"])


def test_r104_live_validation_chemistry_updates_canvas_bond_edges_immediately():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    wbjs = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    assert "chemistry: (r && r.chemistry) || null" in wbjs
    assert "liveChemistry = d.chemistry" in js and "liveChemistry || (wbState && wbState.chemistry)" in js
    assert "get liveChemistry()" in js
