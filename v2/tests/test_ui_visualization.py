"""UI 强制可视化（铁律 §四 / §六）：人须能在界面上而非命令行判断系统状态。

覆盖：
  - 六件事逐项画在卡片上，且颜色严格映射真值（绿=过/红=未过/灰=未验证）
  - 卡片边框三态与六件事一致
  - 详情查询返回六件事明细与形态号（数据源在元统一体，终端只画）
  - 协议表视图含 R1–R16 与 32 形态
  - 终端不计算：respond() 只转发给数据源
"""
from __future__ import annotations

import pytest

from v2.meta.canvas import SIX_LABELS, card_primitives
from v2.seal.body_form import derive

GREEN, RED, GREY = "#2ecc71", "#e74c3c", "#4a5568"

BODY = {
    "id": "probe.card",
    "role": "探针",
    "fn": "probe.fn",
    "subscribe": [{"stream": "a"}],
    "produce": [{"stream": "b"}],
    "state": {"schema": "s", "version": "1.0.0"},
    "ui": {"title": "t", "fn": "f", "state": {"field": "state"}, "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}},
}

ALL_PASS = {name: True for name, _ in SIX_LABELS}


def _cells(six):
    all_pass = bool(six) and all(six.values())
    status = {"green": all_pass, "verified": bool(six), "six": six, "red": bool(six) and not all_pass, "red_reason": "x"}
    prims = card_primitives(BODY, derive(BODY), (0.0, 0.0), status)
    cells = [p for p in prims if ".six." in p["id"] and not p["id"].endswith(".state")]
    frame = next(p for p in prims if p["id"].endswith(".frame"))
    return cells, frame


def test_six_cells_always_present():
    cells, _ = _cells({})
    assert len(cells) == 6, "每张卡必须恒有六格（缺证据也要画出，不能藏起来）"


def test_all_pass_is_all_green_and_green_border():
    cells, frame = _cells(ALL_PASS)
    assert [c["color"] for c in cells] == [GREEN] * 6
    assert frame["stroke"] == GREEN


def test_single_failure_turns_exactly_that_cell_red():
    """鉴别力：只有第 3 项未过 → 仅第 3 格红，其余绿。"""
    six = dict(ALL_PASS)
    six[SIX_LABELS[2][0]] = False
    cells, frame = _cells(six)
    assert cells[2]["color"] == RED
    assert all(c["color"] == GREEN for i, c in enumerate(cells) if i != 2)
    assert frame["stroke"] == RED


def test_no_evidence_is_all_grey_and_grey_border():
    cells, frame = _cells({})
    assert [c["color"] for c in cells] == [GREY] * 6
    assert frame["stroke"] == "#6b7787"


def test_cell_labels_map_to_six_checks():
    cells, _ = _cells(ALL_PASS)
    labels = [c.get("label", "") for c in cells]
    assert labels[0].startswith("C1产物")
    assert labels[5].startswith("C6删除")
    assert all("✓" in l for l in labels)


def test_spawned_meta_exposes_detail_and_protocol_table():
    from v2.meta.config_loader import load_config
    from v2.runtime.spawn import spawn

    runtime = spawn(clock=lambda: 1.0)
    meta = runtime["meta"]
    config = load_config(__import__("pathlib").Path(__file__).resolve().parents[1] / "config")
    meta.state["配置库"] = config
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in config["bodies"]}

    detail = meta.detail_for(config["bodies"][0]["id"])
    assert detail["kind"] == "Detail"
    keys = [line["k"] for line in detail["lines"]]
    assert any("C1" in k for k in keys) and any("C6" in k for k in keys)
    assert any(k == "形态" for k in keys)

    table = meta.protocol_table()
    assert table["kind"] == "ProtocolTable"
    assert len(table["table"]["rules"]) == 16
    assert len(table["table"]["forms"]) == 32
    assert sum(1 for f in table["table"]["forms"] if not f["legal"]) == 2


def test_terminal_forwards_and_does_not_compute():
    """终端只转发：respond() 把请求交给数据源，自己不做判断。"""
    from v2.terminal.server import ExportSink

    calls: list[str] = []

    class Source:
        def detail_for(self, body_id: str):
            calls.append(f"detail:{body_id}")
            return {"kind": "Detail", "id": body_id, "lines": []}

        def protocol_table(self):
            calls.append("table")
            return {"kind": "ProtocolTable", "table": {"rules": [], "forms": []}}

    sink = ExportSink()
    sink.bind_source(Source())
    assert sink.respond({"type": "detail", "id": "x"})["kind"] == "Detail"
    assert sink.respond({"type": "protocol-table"})["kind"] == "ProtocolTable"
    assert sink.respond({"type": "hello"}) is None
    assert calls == ["detail:x", "table"]


def test_terminal_without_source_returns_none():
    from v2.terminal.server import ExportSink

    sink = ExportSink()
    assert sink.respond({"type": "detail", "id": "x"}) is None


@pytest.mark.parametrize("bad", [{"type": "detail"}, {"type": "unknown"}])
def test_terminal_ignores_unknown_requests(bad):
    from v2.terminal.server import ExportSink

    sink = ExportSink()
    assert sink.respond(bad) in (None,)


def test_runtime_sample_emits_live_frame_with_particles_state_bar_and_timer_countdown():
    """v18.0 V3/V4/V11/V14/V19：RuntimeSample 必须重发真实帧，画布显示实时计数/填充条/倒计时/粒子。"""
    from v2.meta.config_loader import load_config, declared_streams
    from v2.meta.meta_body import MetaBody
    from pathlib import Path

    cfg = load_config(Path(__file__).resolve().parents[1] / "config")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in cfg["bodies"]}
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": cfg, "ts": 0.0, "seq": 1}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    prims = {}
    for op in frame["ops"]:
        if op["op"] in ("add", "update"):
            prims[op["primitive"]["id"]] = op["primitive"]
    sample = {
        "counters": {"factor_calc": {"in": 4, "out": 4}, "tick_source": {"in": 4, "out": 4}},
        "states": {"factor_calc": {"state": {"count": 4, "window": 20, "last": 101.5}}},
        "timer": {"running": [["tick_source", "pull_bars", 10.4], ["factor_calc", "noop", 10.2]]},
        "observation": {}, "graph_version": 1,
    }
    _, out2 = meta.fn(None, {"kind": "RuntimeSample", "payload": sample, "ts": 10.0, "seq": 2}, None)
    live = next((e for e in out2 if e["kind"] == "RenderFrame"), None)
    assert live is not None, "运行期样本必须推回画布帧，否则界面是死的"
    ops = live["payload"]["ops"]
    assert ops, "运行态变化必须产生真实增量 op"
    by_id = {op["primitive"]["id"]: op["primitive"] for op in ops if op["op"] in ("add", "update")}
    assert any(k.endswith(".counts") and "in 4" in str(v.get("text")) for k, v in by_id.items())
    assert by_id["card.factor_calc.state_text"]["text"].startswith("state: count=4/20")
    assert abs(by_id["card.factor_calc.state.bar"]["value"] - 0.2) < 1e-6
    assert "pull_bars 0.4s" in by_id["card.tick_source.footer"]["text"]
    assert any(k.endswith(".timer.bar") and 0 < float(v.get("value", 0)) <= 1 for k, v in by_id.items())
    particles = [v for v in by_id.values() if v.get("animate") == "flow" and v.get("particle_path")]
    assert particles, "有真实流量必须出现流向粒子图元"
    assert all(len(p["particle_path"]) >= 2 and p["particle_flow"] >= 1 for p in particles)
    # 连线详情字段：实时流量/背压/载荷语义
    # 连线段只保留几何+紧凑视觉串；流量/背压/载荷在每条边唯一的 label 图元（终端点击任一段自动解析到 label）
    seg = next(v for v in by_id.values() if str(v.get("id", "")).startswith("link.") and v.get("shape") == "线段" and ".seg." not in str(v.get("id", "")))
    assert "flow" in seg and "backpressure" in seg and "payload" in seg


def test_edge_detail_payload_and_backpressure_come_from_stream_contracts():
    """v18.0 V19：连线详情必须带真实流契约的载荷语义与背压，不能是空字符串。"""
    from pathlib import Path
    from v2.meta.config_loader import load_config, declared_streams
    from v2.meta.meta_body import MetaBody

    cfg = load_config(Path(__file__).resolve().parents[1] / "config")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in cfg["bodies"]}
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": cfg, "ts": 0.0, "seq": 1}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    segs = [op["primitive"] for op in frame["ops"] if op["op"] in ("add", "update")
            and str(op["primitive"].get("id", "")).startswith("link.")
            and op["primitive"].get("shape") == "线段"
            and ".seg." not in str(op["primitive"].get("id", ""))]
    assert segs
    contracts = {s["name"]: s for s in cfg["streams"]}
    checked = 0
    for seg in segs:
        stream = seg.get("stream")
        if stream in contracts:
            contract = contracts[stream]
            expected_payload = contract.get("payloadSemantics") or contract.get("payload_semantics") or contract.get("schema")
            assert seg.get("payload") == expected_payload, (stream, seg.get("payload"), expected_payload)
            assert seg.get("backpressure") == contract.get("backpressure") or seg.get("backpressure") in ("block", "drop", "buffer")
            checked += 1
    assert checked >= 3


def test_header_layout_keeps_tools_and_panel_close_accessible_and_debug_exposes_red_cards():
    """工具按钮不能被模式栏遮挡；详情关闭按钮必须避开右上 AI 面板；画布调试暴露红卡数。"""
    from pathlib import Path
    static = Path(__file__).resolve().parents[1] / "terminal" / "static"
    html = (static / "design_workbench" / "index.html").read_text(encoding="utf-8")
    js = (static / "renderer" / "terminal.js").read_text(encoding="utf-8")
    assert "flex-wrap: nowrap !important" in html
    assert "left: 196px; right: auto; top: 48px" in html
    assert "position: fixed; right: 12px; top: 118px; width: 420px" in html
    assert "red_cards:" in js and ".endsWith('.warn')" in js


def _meta_main_prims():
    from pathlib import Path
    from v2.meta.config_loader import load_config, declared_streams
    from v2.meta.meta_body import MetaBody

    cfg = load_config(Path(__file__).resolve().parents[1] / "config")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in cfg["bodies"]}
    meta.state["运行"]["counters"] = {"tick_source": {"in": 6, "out": 6}, "factor_calc": {"in": 5, "out": 5},
                                      "signal_pool": {"in": 4, "out": 4}, "exec.order": {"in": 3, "out": 3}}
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": cfg, "ts": 0.0, "seq": 1}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    from v2.ui import canvas_design as _design
    prims = {}
    for op in frame["ops"]:
        if op["op"] in ("add", "update"):
            prims[op["primitive"]["id"]] = _design.expand_vstyle(op["primitive"])
    return cfg, meta, prims


def test_data_type_event_kind_and_port_constraints_have_distinct_visual_grammar():
    """强制可视化：数据类型=颜色、事件种类=形状、端口族=标记、背压=边框、sem=线型。"""
    from pathlib import Path
    from v2.ui import canvas_design as design

    cfg, meta, prims = _meta_main_prims()
    contracts = {s["name"]: s for s in cfg["streams"]}
    # 1) 数据类型：同一 schema 同色；不同 schema 不同色（卡片端口/类型条/连线/粒子/图例一致）
    by_schema: dict[str, set[str]] = {}
    for p in prims.values():
        sch = p.get("schema")
        if sch and p.get("schema_color"):
            by_schema.setdefault(sch, set()).add(p["schema_color"])
    for sch, cols in by_schema.items():
        assert len(cols) == 1, f"schema {sch} 出现多个颜色: {cols}"
    core_schemas = ["Bar", "Factor", "Order", "Signal", "Feedback", "Performance", "RenderFrame", "RuntimeSample"]
    core_cols = {design.schema_colour("", sch) for sch in core_schemas}
    assert len(core_cols) == len(core_schemas), "不同数据类型不得共用同一颜色"
    # 卡片：标题文字颜色随数据类型（不再额外占色条图元）+ 角色行中的类型简称
    title = prims["card.factor_calc.title"]
    role = prims["card.factor_calc.role"]["text"]
    assert title["schema"] == "Factor" and title["color"] == design.schema_colour("", "Factor") and title["schema_color"] == title["color"]
    assert "Factor" in role
    # 同一流在不同体端口同色（与卡片标题同色）
    out_dot = next(p for p in prims.values() if p["id"] == "card.factor_calc.out_port.0.dot")
    assert out_dot["schema"] == "Factor" and out_dot["schema_color"] == title["color"]
    # 2) 事件种类：不同 kind 粒子形状不同，同一 kind 形状一致且颜色=其 schema 颜色
    kind_markers: dict[str, set[str]] = {}
    kind_colors: dict[str, set[str]] = {}
    particles = [p for p in prims.values() if p.get("animate") == "flow" and p.get("event_kind")]
    assert particles
    for p in particles:
        kind_markers.setdefault(p["event_kind"], set()).add(p["marker"])
        kind_colors.setdefault(p["event_kind"], set()).add(p["schema_color"])
    for k, ms in kind_markers.items():
        assert len(ms) == 1, f"事件 {k} 形状不唯一: {ms}"
        assert len(kind_colors[k]) == 1
    expected_distinct = ["BarEvent", "FactorEvent", "SignalEvent", "OrderEvent", "FeedbackEvent", "PerformanceEvent"]
    present = [k for k in expected_distinct if k in kind_markers]
    if len(present) >= 4:
        assert len({next(iter(kind_markers[k])) for k in present}) == len(present), "不同事件种类必须不同形状"
    assert design.event_marker_for("BarEvent") == "circle"
    assert design.event_marker_for("FactorEvent") == "diamond"
    assert design.event_marker_for("OrderEvent") == "square"
    assert design.event_marker_for("SignalEvent") == "triangle"
    assert design.event_marker_for("FeedbackEvent") == "cross"
    # 3) 端口族：标记形状随族变化；背压写入端口 bp 字段
    port_dots = [p for p in prims.values() if p.get("id", "").endswith(".dot") and p.get("port_family")]
    families = {p["port_family"]: p["marker"] for p in port_dots}
    for fam, mk in families.items():
        assert mk == design.PORT_FAMILY_MARKERS[fam]
    assert "Normal" in families and families["Normal"] == "circle"
    assert any(f in families for f in ("TimerIn", "Control", "Observation", "PoolWrite", "PoolRead"))
    if "TimerIn" in families: assert families["TimerIn"] == "ring"
    if "Control" in families: assert families["Control"] == "square"
    if "Observation" in families: assert families["Observation"] == "dash_ring"
    assert all(p.get("bp") for p in port_dots), "每个端口都必须带背压约束"
    assert {p["bp"] for p in port_dots} & {"block", "drop"}
    # 4) sem 线型：snapshot 实线、delta 点线、command 虚线
    segs = [p for p in prims.values() if p.get("shape") == "线段" and p.get("id", "").startswith("link.") and p.get("flow", 0) >= 0 and p.get("sem")]
    by_sem = {p["sem"]: p.get("dash") for p in segs}
    assert by_sem.get("snapshot", "missing") is None, "snapshot 必须是实线"
    assert by_sem.get("command") == design.SEM_DASH["command"] and by_sem["command"], "command 必须是虚线"
    assert by_sem.get("delta") == design.SEM_DASH["delta"] and by_sem["delta"], "delta 必须是点线"
    # 5) 常驻图例包含五类语法说明与真实标记
    sheet = prims["bubble.legend.sheet"]
    assert sheet["shape"] == "文字" and len(sheet["rows"]) >= 28
    rows = [str(r).split("|") for r in sheet["rows"]]
    legend_texts = " ".join(r[8] for r in rows if len(r) > 8)
    for token in ("数据类型", "事件种类", "端口族", "背压", "snapshot 实线", "delta 点线", "command 虚线", "event 点划线", "TimerIn", "PoolRead", "PoolWrite"):
        assert token in legend_texts, f"图例缺 {token}"
    legend_marks = [r for r in rows if len(r) > 8 and r[5]]
    assert len(legend_marks) >= 20
    glyph_blob = " ".join(r[8] for r in legend_marks)
    for glyph in ("●", "◆", "▲", "■", "✕", "◷", "◌", "»", "«"):
        assert glyph in glyph_blob, f"图例缺形状字形 {glyph}"
    assert len({r[4] for r in legend_marks}) >= 10, "图例必须按数据类型使用不同颜色"
    # 6) 卡片详情逐端口给出约束
    detail = meta.detail_for("factor_calc")
    text = " | ".join(f"{l['k']} {l['v']}" for l in detail["lines"])
    assert "输入端口 market.bars" in text and "Bar" in text and "BarEvent" in text and "sem=snapshot" in text and "背压=block" in text
    assert "输出端口 factor.ma20" in text and "Factor" in text and "FactorEvent" in text
    # 7) 终端绘制/调试支持
    js = (Path(__file__).resolve().parents[1] / "terminal" / "static" / "renderer" / "terminal.js").read_text(encoding="utf-8")
    for token in ("drawMarker", "event_kinds", "port_families", "port_bps", "sem_lines", "diamond", "timer_ring", "diverge", "converge", "schema_colors"):
        assert token in js, f"terminal.js 缺 {token}"


def test_protocol_visual_carries_same_visual_grammar_as_main_canvas():
    """协议可视化与主画布使用同一套类型/事件/端口族/sem/背压视觉语法。"""
    from pathlib import Path
    from v2.cli import _load
    from v2.core.protocol import form_table
    from v2.ui import canvas_design as design
    from v2.ui.protocol_visual import build_protocol_visual

    cfg = _load()
    rules = [{"id": f"R{i}", "name": f"规则{i}"} for i in range(1, 17)]
    forms = [{"form": r["form"], "name": r["name"], "legal": r["legal"]} for r in form_table()]
    vis = build_protocol_visual(cfg, rules, forms)
    pool = next(n for n in vis["nodes"] if n["id"] == "signal_pool")
    for p in pool["out_ports"]:
        assert p["schema"] and p["schema_color"] == design.schema_colour("", p["schema"])
        assert p["event_kind"] and p["sem"] and p["port_family"] and p["marker"] and p["bp"]
    drain = next(p for p in pool["out_ports"] if p["stream"] == "pool.signals.drain")
    assert drain["port_family"] == "PoolRead" and drain["marker"] == "diverge"
    cmds = next(p for p in pool["out_ports"] if p["stream"] == "pool.signals.commands")
    assert cmds["port_family"] == "PoolWrite" and cmds["marker"] == "converge"
    e2b = [p for n in vis["nodes"] for p in n["in_ports"] if p["stream"] == "engine.to_bus"]
    timer_ports = [p for p in e2b if (p.get("filter") or {}).get("kind") == "TimerEvent"]
    req_ports = [p for p in e2b if (p.get("filter") or {}).get("kind") == "TestRequest"]
    assert timer_ports and all(p["port_family"] == "TimerIn" and p["marker"] == "ring" for p in timer_ports)
    assert req_ports and all(p["port_family"] == "Control" and p["marker"] == "square" for p in req_ports)
    for e in vis["edges"]:
        assert e["schema"] and e["schema_color"] == design.schema_colour("", e["schema"])
        assert e["event_kind"] and e["sem"] and e["line_dash"] == design.SEM_DASH.get(e["sem"])
    # 至少存在非实线流语义（command/delta）
    assert any(e["line_dash"] for e in vis["edges"])
    dv = (Path(__file__).resolve().parents[1] / "terminal" / "static" / "design_workbench" / "design-view.js").read_text(encoding="utf-8")
    for token in ("socketEl", "svgMarker", "strokeDasharray", "port_family", "event_kind", "diverge", "converge", "timer_ring"):
        assert token in dv, f"design-view.js 缺 {token}"


def test_engine_loop_and_timer_heap_visuals_show_live_real_runtime_facts():
    """强制可视化补缺：引擎主循环、TimerHeap 定时器堆、卡片定时器环与引擎调用箭头必须可见且来自真实样本。"""
    from pathlib import Path
    from v2.meta.config_loader import load_config, declared_streams
    from v2.meta.meta_body import MetaBody

    cfg = load_config(Path(__file__).resolve().parents[1] / "config")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    meta.state["证据"] = {b["id"]: {"six": dict(ALL_PASS), "detail": {}} for b in cfg["bodies"]}
    _, out = meta.fn(None, {"kind": "ConfigChange", "payload": cfg, "ts": 0.0, "seq": 1}, None)
    frame = next(e for e in out if e["kind"] == "RenderFrame")["payload"]
    prims = {op["primitive"]["id"]: op["primitive"] for op in frame["ops"] if op["op"] in ("add", "update")}
    # 即使尚未收到运行样本，引擎/定时器面板也必须已经存在（显示等待/已配置事实）
    assert "runtime.engine.frame" in prims and "runtime.timer.frame" in prims
    assert any(k.startswith("runtime.engine.call.") for k in prims)
    sample = {
        "now": 10.0,
        "counters": {"factor_calc": {"in": 4, "out": 4}, "tick_source": {"in": 4, "out": 4}},
        "states": {"factor_calc": {"state": {"count": 4, "window": 20, "last": 101.5}}},
        "timer": {"size": 2, "earliest": 10.4, "renewals": 7, "fired": 12, "rejected": [],
                  "running": [["tick_source", "pull_bars", 10.4], ["factor_calc", "noop", 10.2]]},
        "engine": {"loop": 321, "delivered": 654, "bodies": 18, "graph_version": 3,
                   "bus": {"queued": 2, "dropped": 1, "backpressure": 4, "streams": 41}},
        "op_trace": [{"body": "tick_source", "kind": "TimerEvent", "stream": "engine.to_bus", "seq": 9, "elapsed_ms": 0.12,
                      "outputs": [{"kind": "BarEvent"}]}],
        "event_trace": [{"id": "Event:9", "seq": 9, "kind": "TimerEvent", "stream": "engine.to_bus", "subject": "tick_source"}],
        "observation": {"limit": 4096, "op_trace": 20, "event_trace": 40, "saturated": False},
    }
    _, out2 = meta.fn(None, {"kind": "RuntimeSample", "payload": sample, "ts": 10.0, "seq": 2}, None)
    live = next(e for e in out2 if e["kind"] == "RenderFrame")["payload"]
    by_id = {op["primitive"]["id"]: op["primitive"] for op in live["ops"] if op["op"] in ("add", "update")}
    # 1) 引擎主循环条：真实 loop/delivered/graph/bus 统计 + 心跳 + 调用箭头
    eng = by_id["runtime.engine.frame"]
    assert "循环 #321" in eng["details"][0] or any("循环 #321" in d for d in eng["details"])
    title = by_id["runtime.engine.title"]["text"]
    assert "循环 #321" in title and "投递累计 654" in title and "图版本 v3" in title and "queued 2" in title
    assert by_id["runtime.engine.heartbeat"].get("animate") == "pulse"
    arrows = [p for p in by_id.values() if p.get("id", "").startswith("runtime.engine.call.")]
    assert len(arrows) >= 3 and all(p["shape"] == "箭头" for p in arrows), "引擎必须有指向顶层卡片的真实调用箭头"
    assert "tick_source" in by_id["runtime.engine.last_op"]["text"] and "BarEvent" in by_id["runtime.engine.last_op"]["text"]
    # 卡片上引擎调用计数
    assert "引擎调用" in by_id["card.tick_source.counts"]["text"] and "in 4" in by_id["card.tick_source.counts"]["text"]
    # 2) TimerHeap：逐项注册信息 + 最早触发高亮（排序后第一条）
    assert "TimerHeap" in by_id["runtime.timer.title"]["text"]
    assert "注册 2" in by_id["runtime.timer.title"]["text"] and "已触发 12" in by_id["runtime.timer.title"]["text"] and "续订 7" in by_id["runtime.timer.title"]["text"]
    assert "TimerEvent" in by_id["runtime.timer.title"]["text"] and "tick_source" in by_id["runtime.timer.title"]["text"]
    rows = [p for p in by_id.values() if p.get("id", "").startswith("runtime.timer.row.")]
    assert len(rows) == 2
    rows_sorted = sorted(rows, key=lambda p: p["y"])
    assert "最早" in rows_sorted[0]["text"] and "factor_calc" in rows_sorted[0]["text"] and "剩余 0.2s" in rows_sorted[0]["text"]
    assert "pull_bars" in rows_sorted[1]["text"] and "interval=1.0s" in rows_sorted[1]["text"] and "剩余 0.4s" in rows_sorted[1]["text"]
    assert by_id["runtime.timer.earliest.box"]["stroke"] == "#e0b341"
    # 3) 卡片定时器环：有 timer 的卡带虚线边框和倒计时环；无 timer 的卡没有环
    ring = by_id["card.tick_source.timer.ring"]
    assert ring["shape"] == "定时器环" and ring["running"] is True and abs(ring["value"] - 0.4) < 1e-6
    assert prims["card.tick_source.frame"].get("dash") == [7, 4]
    assert "card.factor_calc.timer.ring" not in prims and not prims["card.factor_calc.frame"].get("dash")
    # 4) 点击引擎/定时器面板可读详情（来自真实样本）
    eng_detail = meta.detail_for("runtime.engine")
    eng_text = " | ".join(f"{l['k']} {l['v']}" for l in eng_detail["lines"])
    assert "循环 #321" in eng_text and "投递累计 654" in eng_text and "queued 2" in eng_text
    timer_detail = meta.detail_for("runtime.timer")
    timer_text = " | ".join(f"{l['k']} {l['v']}" for l in timer_detail["lines"])
    assert "TimerHeap" in timer_text and "tick_source" in timer_text and "pull_bars" in timer_text and "interval=1.0s" in timer_text
    # 5) 终端绘制支持
    js = (Path(__file__).resolve().parents[1] / "terminal" / "static" / "renderer" / "terminal.js").read_text(encoding="utf-8")
    for token in ("定时器环", "箭头", "animate === 'pulse'", "timer_rings", "timer_running_rings", "engine_arrows", "timer_rows", "details"):
        assert token in js, f"terminal.js 缺 {token}"
