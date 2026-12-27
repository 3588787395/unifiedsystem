"""R103 v20/v25 V11：键合违规（共价键无延迟 CHEM-R9 等）不得被生成或元统一体接收。"""
from __future__ import annotations

import copy
from pathlib import Path

import pytest

from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.seal.properties import bonds_of, unstable_bodies
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _covalent_without_delay():
    cfg = copy.deepcopy(load_config(ROOT / "config"))
    base = next(x for x in cfg["bodies"] if x["id"] == "factor_calc")
    a, b = copy.deepcopy(base), copy.deepcopy(base)
    a["id"], b["id"] = "r103.cov_a", "r103.cov_b"
    a["subscribe"], a["produce"] = ["stream.cov_b"], ["stream.cov_a"]
    b["subscribe"], b["produce"] = ["stream.cov_a"], ["stream.cov_b"]
    for x in (a, b):
        x.pop("role", None); x["timer"] = []; x["children"] = []
    cfg["bodies"].extend([a, b])
    return cfg


def test_r103_v20_bond_violation_is_stable_but_blocks_generation(tmp_path):
    cfg = _covalent_without_delay()
    assert unstable_bodies(cfg) == []
    chem = bonds_of(cfg)
    assert chem["ok"] is False and any(v.get("rule") == "CHEM-R9" for v in chem["violations"])
    wb = Workbench(ROOT / "config", ROOT / "artifacts")
    out = tmp_path / "gen-bonds"
    with pytest.raises(ValueError, match="V20 键合违规禁止生成"):
        wb._generate(cfg, out)
    assert not any(out.glob("r103.cov_*.generated.py")) if out.exists() else True


def test_r103_v20_bond_violation_rejected_by_meta_body_event():
    cfg = _covalent_without_delay()
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    state, _ = meta.fn(None, {"kind": "ConfigChange", "payload": cfg}, None)
    assert state["管线状态"]["valid"] is False
    probs = state["管线状态"]["formation"]["problems"]
    assert any(p.get("rule") == "CHEM-R9" and "键合违规禁止存在" in p.get("detail", "") for p in probs)
    assert "r103.cov_a" not in (state.get("性质") or {})
