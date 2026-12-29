"""协议可视化设计界面：清晰端口、正交连线、可见断点、可交互。"""
from __future__ import annotations

from pathlib import Path

from v2.cli import _load
from v2.ui import canvas_design as design
from v2.ui.protocol_visual import build_protocol_visual

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "terminal" / "static"


def _visual(config=None):
    cfg = config or _load()
    rules = [{"id": f"R{i}", "name": f"规则{i}"} for i in range(1, 17)]
    from v2.core.protocol import form_table
    forms = [{"form": r["form"], "name": r["name"], "legal": r["legal"]} for r in form_table()]
    return build_protocol_visual(cfg, rules, forms)


def test_layout_no_overlap_and_every_port_has_own_row():
    cfg = _load()
    vis = _visual(cfg)
    assert len(vis["nodes"]) == 17
    pos = [(n["x"], n["y"]) for n in vis["nodes"]]
    assert len(set(pos)) == len(pos)
    for i, a in enumerate(pos):
        for b in pos[i + 1:]:
            assert abs(a[0] - b[0]) >= design.CARD_W or abs(a[1] - b[1]) >= design.CARD_H + 40
    # 每个统一体的每条流都有独立端口（不再挤成一行文字）
    for n in vis["nodes"]:
        out = [p["i"] for p in n["out_ports"]]
        inp = [p["i"] for p in n["in_ports"]]
        assert out == list(range(len(out)))
        assert inp == list(range(len(inp)))
    pool = next(n for n in vis["nodes"] if n["id"] == "signal_pool")
    assert len(pool["in_ports"]) == 3 and len(pool["out_ports"]) == 3
    dash = next(n for n in vis["nodes"] if n["id"] == "dashboard_view")
    assert len(dash["in_ports"]) == 7


def test_edges_are_orthogonal_and_anchor_to_ports():
    cfg = _load(); vis = _visual(cfg)
    by_id = {n["id"]: n for n in vis["nodes"]}
    for e in vis["edges"]:
        pts = e["points"]
        assert len(pts) >= 2
        for a, b in zip(pts, pts[1:]):
            assert abs(a[0] - b[0]) < 0.2 or abs(a[1] - b[1]) < 0.2, f"非正交线段: {e['id']} {a}->{b}"
        src, dst = by_id[e["src"]], by_id[e["dst"]]
        assert abs(pts[0][0] - (src["x"] + src["w"])) < 0.2
        assert abs(pts[0][1] - design.port_center((src["x"], src["y"]), e["src_port"])) < 0.2
        assert abs(pts[-1][0] - dst["x"]) < 0.2
        assert abs(pts[-1][1] - design.port_center((dst["x"], dst["y"]), e["dst_port"])) < 0.2


def test_r9_breakpoint_visible_and_rule_targets_highlight_loop():
    vis = _visual()
    bp = [b for b in vis["breakpoints"] if b["kind"] == "r9"]
    assert len(bp) == 1 and bp[0]["node"] == "delay_feedback"
    assert bp[0]["label"] == "R9 延迟打断点"
    node = next(n for n in vis["nodes"] if n["id"] == "delay_feedback")
    assert node["breakpoint"] is True and node["timer"]
    r9 = vis["rule_targets"]["R9"]
    assert set(r9["nodes"]) == {"delay_feedback", "src.signal", "exec.order", "factor.perf"}
    assert len(r9["edges"]) == 4
    back = [e for e in vis["edges"] if e["kind"] == "back"]
    assert len(back) == 1 and back[0]["src"] == "delay_feedback" and back[0]["dst"] == "src.signal"


def test_external_boundary_ports_and_32_forms():
    vis = _visual()
    ext = {e["stream"]: e for e in vis["external"]}
    assert set(ext) == {"engine.to_bus", "engine.runtime", "meta.config.changes", "designer.commands", "registry.commands"}
    assert len(ext["engine.to_bus"]["consumers"]) == 7
    assert any(c.get("node") == "meta.self" for c in ext["engine.to_bus"]["consumers"])
    assert len(vis["forms"]) == 32
    assert sum(1 for f in vis["forms"] if not f["legal"]) == 2


def test_broken_stream_has_visible_cut_marker():
    cfg = _load()
    broken = build_protocol_visual(cfg, [{"id": "R3", "name": "流已声明"}], [], broken_streams={"entity.deltas"})
    edge = next(e for e in broken["edges"] if e["stream"] == "entity.deltas")
    assert edge["broken"] is True
    assert any(b["kind"] == "broken" and b["edge"] == edge["id"] for b in broken["breakpoints"])
    body = next(b for b in cfg["bodies"] if b["id"] == "delta.gen")
    prims = design.route_edges([{"src": edge["src"], "dst": edge["dst"], "stream": edge["stream"], "broken": True}], cfg["bodies"], design.layout_positions(cfg["bodies"]), ["entity.deltas"])
    seg = next(p for p in prims if p["id"].startswith("link.") and "dash" in p and p.get("dash"))
    assert seg["stroke"] == "#e74c3c"
    assert any(p["id"].startswith("broken.") and p["id"].endswith(".cut1") for p in prims)
    _ = body


def test_card_ports_are_individual_and_breakpoint_badge_present():
    from v2.meta.canvas import card_primitives
    from v2.seal.body_form import derive
    cfg = _load()
    bodies = {b["id"]: b for b in cfg["bodies"]}
    delay = bodies["delay_feedback"]
    prims = card_primitives(delay, derive(delay), (0.0, 0.0), {"green": True, "six": {}, "breakpoint": True})
    ids = {p["id"] for p in prims}
    assert "card.delay_feedback.in_port.0" in ids and "card.delay_feedback.in_port.1" in ids
    assert "card.delay_feedback.out_port.0" in ids
    assert "card.delay_feedback.breakpoint.text" in ids
    assert any("R9 延迟打断点" in p.get("text", "") for p in prims)


def test_terminal_interactive_design_view_present():
    html = (STATIC / "design_workbench" / "index.html").read_text(encoding="utf-8")
    js = (STATIC / "renderer" / "terminal.js").read_text(encoding="utf-8")
    dv = (STATIC / "design_workbench" / "design-view.js").read_text(encoding="utf-8")
    css = (STATIC / "design_workbench" / "design-view.css").read_text(encoding="utf-8")
    assert "design-view.js" in html and "design-view.css" in html
    assert 'id="btn-protocol"' in html and 'id="design-view"' in html
    assert "ProtocolDesignView.mount" in js
    for token in ("mount(container, table", "pdv-node", "pdv-edge", "pdv-rule", "wheel", "pointerdown", "pointermove", "select({ type: 'node'", "R9 延迟打断点"):
        assert token in dv, f"design-view.js 缺交互/可视化 token: {token}"
    assert ".pdv-edge.self" in css and ".pdv-edge.broken" in css
