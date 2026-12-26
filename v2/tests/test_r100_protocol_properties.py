"""R100 v25.0：协议是性质推导器（8 字段 → 性质 → 角色），纯函数 + 真实 API/画布可视化。"""
from __future__ import annotations

import copy
import shutil
from pathlib import Path

import yaml

from v2.seal.properties import derive_properties
from v2.workbench import Workbench

ROOT = Path(__file__).resolve().parents[1]


def _body(**kw):
    base = {
        "id": "probe.body", "fn": "sdk.factor.rsi14", "state": None,
        "subscribe": [], "produce": [], "timer": [], "children": [],
        "ui": {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
               "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"},
               "timer": {"field": "timer"}, "children": {"field": "children"}},
    }
    base.update(kw)
    return base


def test_r100_v25_properties_derive_valence_direction_memory_role_from_fields():
    # 纯算子：1 入 1 出，中性，无记忆/无主动 → 化合价 2、纯算子、共价键
    op = derive_properties(_body(subscribe=[{"stream": "in.a"}], produce=[{"stream": "out.b"}]))
    assert op["valence"] == 2 and op["ports"] == {"in": 1, "out": 1}
    assert op["direction"] == "neutral" and op["direction_label"] == "中性和"
    assert op["memory"] is False and op["initiative"] is False
    assert op["role"] == "纯算子" and op["stability"] is True and op["consistent"] is True
    assert "共价键" in op["bond_type"] and op["complexity"] == 0 and op["inert"] is False

    # 纯源：0 入 1 出 + timer → valence 1、源倾向、纯源
    src = derive_properties(_body(produce=[{"stream": "out.b"}], timer=[{"kind": "pull", "interval": 1, "end_time": "inf"}]))
    assert src["valence"] == 1 and src["direction"] == "source"
    assert src["initiative"] is True and src["role"] == "纯源" and "离子键" in src["bond_type"]

    # 纯汇：1 入 0 出 → 汇倾向、纯汇
    sink = derive_properties(_body(subscribe=[{"stream": "in.a"}]))
    assert sink["direction"] == "sink" and sink["role"] == "纯汇" and "离子键" in sink["bond_type"]

    # 纯池：有 state + timer + 1 入 1 出 → 记忆性/主动性/化合价>=2、纯池
    pool = derive_properties(_body(
        state={"schema": "probe.state", "version": "1.0.0", "fields": ["x"]},
        subscribe=[{"stream": "in.a"}], produce=[{"stream": "out.b"}],
        timer=[{"kind": "tick", "interval": 2, "end_time": "inf"}],
    ))
    assert pool["memory"] is True and pool["initiative"] is True and pool["valence"] == 2
    assert pool["role"] == "纯池" and pool["stability"] is True and pool["consistent"] is True


def test_r100_v25_properties_inert_illegal_and_composite_emergence():
    # state-only（F16）→ 惰性 + 不稳定，明确不自洽（v25 例 3）
    inert = derive_properties(_body(state={"schema": "probe.s", "version": "1.0.0"}))
    assert inert["inert"] is True and inert["role"] == "惰性（非法）"
    assert inert["consistent"] is False and inert["stability"] is False
    assert any("惰性" in r for r in inert["reasons"])

    # 复合：children 嵌套 → complexity/cohesion 涌现，角色=复合；不改父配置、纯函数确定
    child = _body(id="probe.child", produce=[{"stream": "out.b"}])
    comp = _body(children=[child], produce=[{"stream": "out.b"}])
    before = copy.deepcopy(comp)
    a = derive_properties(comp)
    b = derive_properties(comp)
    assert a == b, "性质推导必须是纯函数/确定性"
    assert comp == before, "性质推导不得修改输入配置"
    assert a["complexity"] == 1 and a["cohesion"] == 1.0 and a["role"] == "复合"
    assert a["period"] == 2 and a["layer"] == "L"


def test_r100_v25_real_workbench_state_and_validate_return_properties(tmp_path):
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    st = wb.state()
    assert st["ok"] is True and st["bodies"]
    for row in st["bodies"]:
        pr = row.get("properties")
        assert isinstance(pr, dict) and pr.get("role")
        for key in ("valence", "direction", "memory", "initiative", "complexity", "cohesion",
                    "stability", "reactivity", "inert", "bond_type", "form", "period", "family"):
            assert key in pr, (row.get("id"), key)
    body = yaml.safe_load((cfg / "bodies" / "factor_calc" / "body.yaml").read_text(encoding="utf-8"))
    res = wb.validate_payload({"body": copy.deepcopy(body), "streams": []})
    assert res.get("ok") is True, res.get("problems")
    assert res.get("properties") == derive_properties(body)
    assert res["properties"]["valence"] >= 2


def test_r100_v25_canvas_renders_derived_properties_badge_and_stability_color():
    dw = (ROOT / "terminal" / "static" / "design-workbench.js").read_text(encoding="utf-8")
    wb = (ROOT / "terminal" / "static" / "workbench.js").read_text(encoding="utf-8")
    css = (ROOT / "terminal" / "static" / "workbench.css").read_text(encoding="utf-8")
    assert "dw-props-badge" in dw and "props-stable" in dw and "props-unstable" in dw
    assert "data-valence" in dw and "data-stability" in dw and "data-reactivity" in dw
    assert "properties: b.properties" in dw and "properties: (r && r.properties)" in wb
    assert "get properties()" in dw
    assert ".dw-props-badge" in css and ".dw-node.props-stable" in css and ".dw-node.props-unstable" in css
    # 清空检查器字段必须真实清空数组（否则 timer/children/端口残留导致性质推导与校验失真）
    assert "b.timer = tim ?" in wb and ": [];" in wb
    assert "b.subscribe = sub.map" in wb and "b.produce = pro.map" in wb and "b.children = kids.map" in wb
