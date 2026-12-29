"""R102 v25.0 V13：人/AI 只填配置，角色由性质自动推导；校验不要求填 role，画布以推导角色为准。"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

import yaml

from v2.seal.properties import derive_properties
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def test_r102_v25_v13_role_not_required_in_config_validate_and_state_expose_derived_role(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    body = yaml.safe_load((cfg / "bodies" / "factor_calc" / "body.yaml").read_text(encoding="utf-8"))
    no_role = copy.deepcopy(body)
    no_role.pop("role", None)
    assert "role" not in no_role
    res = wb.validate_payload({"body": no_role, "streams": []})
    assert res.get("ok") is True, res.get("problems")
    pr = res["properties"]
    assert pr["role"] == "有状态统一体" and pr["valence"] == 2 and pr["consistent"] is True
    # 状态接口：原始 role 与自动推导 role 分开暴露，列表以 derived_role 为权威展示值
    st = wb.state()
    for row in st["bodies"]:
        assert row["role_source"] == "derived"
        assert row["derived_role"] == row["properties"]["role"]
    fc = next(r for r in st["bodies"] if r["id"] == "factor_calc")
    assert fc["derived_role"] == "有状态统一体" == derive_properties(fc["raw"])["role"]


def test_r102_v25_v13_canvas_uses_derived_role_not_configured_role():
    js = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    assert "(pr && pr.role) || b.role || '统一体'" in js
    assert 'data-role="${esc(roleText)}"' in js and 'data-derived-role="${esc((pr && pr.role) || \'\')}"' in js
    assert '<div class="dw-sub">${esc(roleText)} ·' in js
