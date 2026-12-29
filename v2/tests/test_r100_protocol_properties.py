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
    dw = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    wb = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    css = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.css").read_text(encoding="utf-8")
    assert "dw-props-badge" in dw and "props-stable" in dw and "props-unstable" in dw
    assert "data-valence" in dw and "data-stability" in dw and "data-reactivity" in dw
    assert "properties: b.properties" in dw and "properties: (r && r.properties)" in wb
    assert "get properties()" in dw
    assert ".dw-props-badge" in css and ".dw-node.props-stable" in css and ".dw-node.props-unstable" in css
    # 清空检查器字段必须真实清空数组（否则 timer/children/端口残留导致性质推导与校验失真）
    assert "b.timer = tim ?" in wb and ": [];" in wb
    assert "b.subscribe = sub.map" in wb and "b.produce = pro.map" in wb and "b.children = kids.map" in wb


def test_r100_v20_derive_five_bond_types_and_covalent_delay_violation():
    from v2.seal.properties import derive_bonds
    streams = [{"name": n} for n in ("a.out", "b.out", "fan.out", "mat.out", "single.out")]
    # 共价键：A 订阅 B 产出、B 订阅 A 产出；无延迟统一体 → CHEM-R9 违规
    a = _body(id="chem.a", produce=[{"stream": "a.out"}], subscribe=[{"stream": "b.out"}])
    b = _body(id="chem.b", produce=[{"stream": "b.out"}], subscribe=[{"stream": "a.out"}])
    bad = derive_bonds({"bodies": [a, b], "streams": streams})
    assert bad["ok"] is False and bad["counts"]["共价键"] >= 2
    assert any(v["rule"] == "CHEM-R9" for v in bad["violations"])
    a_delay = _body(id="chem.a", produce=[{"stream": "a.out"}], subscribe=[{"stream": "b.out"}],
                    params={"delay": 2}, timer=[{"kind": "tick", "interval": 2, "end_time": "inf"}])
    good = derive_bonds({"bodies": [a_delay, b], "streams": streams})
    assert good["ok"] is True
    assert all(x["ok"] and x["delay_from"] == "chem.a" for x in good["bonds"] if x["type"] == "共价键")
    # 离子键
    src = _body(id="chem.src", produce=[{"stream": "single.out"}])
    sink = _body(id="chem.sink", subscribe=[{"stream": "single.out"}])
    # 金属键：1 源 N 消费（无 filter）
    fan_src = _body(id="chem.fan", produce=[{"stream": "fan.out"}])
    n1 = _body(id="chem.n1", subscribe=[{"stream": "fan.out"}])
    n2 = _body(id="chem.n2", subscribe=[{"stream": "fan.out"}])
    # 氢键：订阅声明 filter
    hydro = _body(id="chem.h", subscribe=[{"stream": "fan.out", "filter": {"kind": "FactorEvent"}}])
    # 配位键：materializer 中介
    mat = _body(id="chem.mat", behavior={"kind": "materializer"}, produce=[{"stream": "mat.out"}])
    msink = _body(id="chem.msink", subscribe=[{"stream": "mat.out"}])
    res = derive_bonds({"bodies": [src, sink, fan_src, n1, n2, hydro, mat, msink], "streams": streams})
    types = {x["type"] for x in res["bonds"]}
    assert types == {"共价键", "离子键", "金属键", "氢键", "配位键"} or {"离子键", "金属键", "氢键", "配位键"} <= types
    assert res["counts"]["离子键"] >= 1 and res["counts"]["金属键"] >= 2 and res["counts"]["氢键"] >= 1 and res["counts"]["配位键"] == 1
    metal = [x for x in res["bonds"] if x["type"] == "金属键"][0]
    assert metal["fanout"] == 2
    assert any(x["type"] == "配位键" and x.get("materializer") == "chem.mat" for x in res["bonds"])
    assert res["ok"] is True
    # 氢键过滤条件必须是带 kind 的声明对象；非法 filter 明确拦截
    bad_h = _body(id="chem.badh", subscribe=[{"stream": "fan.out", "filter": {"predicate": "x"}}])
    bad_h_res = derive_bonds({"bodies": [fan_src, n1, n2, bad_h], "streams": streams})
    assert bad_h_res["ok"] is False and any(v["rule"] == "CHEM-FILTER" for v in bad_h_res["violations"])


def test_r100_v20_real_state_chemistry_and_canvas_edge_bond_visualization(tmp_path):
    from v2.meta.config_loader import load_config
    from v2.seal.properties import derive_bonds
    cfg, art = tmp_path / "config", tmp_path / "artifacts"
    shutil.copytree(ROOT / "config", cfg)
    shutil.copytree(ROOT / "artifacts", art)
    wb = Workbench(cfg, art)
    st = wb.state()
    chem = st.get("chemistry")
    assert chem and chem["ok"] is True and chem["bonds"]
    assert chem == derive_bonds(load_config(cfg))
    assert sum(chem["counts"].values()) == len(chem["bonds"])
    assert set(chem["types"]) == {"共价键", "离子键", "金属键", "氢键", "配位键"}
    dw = (ROOT / "terminal" / "static" / "design_workbench" / "design-workbench.js").read_text(encoding="utf-8")
    css = (ROOT / "terminal" / "static" / "design_workbench" / "workbench.css").read_text(encoding="utf-8")
    assert "wbState.chemistry" in dw and "data-bond" in dw and "'covalent'" in dw and "bond-coordinate" in css
    for cls in ("bond-covalent", "bond-ionic", "bond-metallic", "bond-hydrogen", "bond-coordinate"):
        assert ".dw-edge-line." + cls in css


def test_r100_v25_reactivity_drives_real_particle_speed():
    """v25 V14：反应性（源统一体结构成本）真实反映在流向粒子速度，同一流量下高反应性更快。"""
    from v2.ui.canvas_design import route_edges
    ui = {"title": "title", "role": "role", "fn": "fn"}
    low = {"id": "r.low", "fn": "x", "ui": ui, "produce": [{"stream": "flow.x"}]}
    high = {"id": "r.high", "fn": "x", "ui": ui, "produce": [{"stream": "flow.x"}],
            "state": {"schema": "s", "version": "1.0.0"}, "timer": [{"kind": "tick", "interval": 1, "end_time": "inf"}],
            "children": [{"id": "r.child", "fn": "x", "ui": ui, "produce": [{"stream": "flow.x"}]}]}
    sink1 = {"id": "r.sink1", "fn": "x", "ui": ui, "subscribe": [{"stream": "flow.x"}]}
    sink2 = {"id": "r.sink2", "fn": "x", "ui": ui, "subscribe": [{"stream": "flow.x"}]}
    bodies = [low, high, sink1, sink2]
    pos = {"r.low": (0.0, 0.0), "r.high": (0.0, 200.0), "r.sink1": (360.0, 0.0), "r.sink2": (360.0, 200.0)}
    edges = [
        {"src": "r.low", "dst": "r.sink1", "stream": "flow.x", "particles": 4},
        {"src": "r.high", "dst": "r.sink2", "stream": "flow.x", "particles": 4},
    ]
    prims = route_edges(edges, bodies, pos, [], stream_meta={"flow.x": {"name": "flow.x", "schema": "T", "payloadSemantics": "snapshot", "backpressure": "block"}})
    parts = {p["src"]: p for p in prims if p.get("animate") == "flow" and p.get("src")}
    assert parts["r.low"]["particle_speed"] < parts["r.high"]["particle_speed"]
    assert parts["r.high"]["particle_speed"] == round(0.10 + min(4, 20) * 0.012 + min(derive_properties(high)["reactivity"]["score"], 30) * 0.004, 6)
    labels = [p for p in prims if p.get("flow") == 4 and p.get("reactivity") is not None]
    assert labels and {x["reactivity"] for x in labels} == {derive_properties(low)["reactivity"]["score"], derive_properties(high)["reactivity"]["score"]}
    js = (ROOT / "terminal" / "static" / "renderer" / "terminal.js").read_text(encoding="utf-8")
    assert "源反应性" in js and "p.particle_speed !== undefined" in js
