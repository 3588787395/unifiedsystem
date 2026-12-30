"""RenderFrame 视觉语法与不同对象不同可视化：按配置/元统一体派生，不靠浏览器 hash/假动画。"""
from __future__ import annotations

import json
from pathlib import Path

from v2.meta.program_meta import ProgramMeta
from v2.meta.render_frame import (BP_STYLE, META_UI, PROFILES, build_primitives, diff_primitives,
                                  event_shape, sem_dash, visual_profile)
from v2.tools.program_workbench_app import HTML_PATH, _json_dumps


def _cfg():
    return {
        "streams": [
            {"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "backpressure": "block", "version": "1.0.0"},
            {"name": "out", "schema": "Out", "payloadSemantics": "delta", "backpressure": "alert", "version": "1.0.0"},
            {"name": "cmd", "schema": "Signal", "payloadSemantics": "command", "backpressure": "drop", "version": "1.0.0"},
            {"name": "tap", "schema": "Risk", "payloadSemantics": "bypass", "backpressure": "drop", "version": "1.0.0"},
        ],
        "events": [{"kind": "risk", "streams": ["in"]}, {"kind": "order", "streams": ["out"]}],
        "bodies": [
            {"id": "src", "fn": "operator.sample_source", "produce": [{"stream": "in"}], "ui": {"title": "SRC"}, "pos": {"x": 80, "y": 120}},
            {"id": "op", "fn": "operator.window_guard", "params": {"limit": 4},
             "subscribe": [{"stream": "in", "backpressure": "block"}], "produce": [{"stream": "out"}],
             "ui": {"title": "OP"}, "pos": {"x": 430, "y": 120}},
            {"id": "sink", "fn": "operator.sample_sink", "subscribe": [{"stream": "out", "backpressure": "alert"}],
             "ui": {"title": "SINK"}, "pos": {"x": 780, "y": 120}},
            {"id": "mem", "fn": "operator.window_guard", "params": {"limit": 2},
             "subscribe": [{"stream": "in"}], "produce": [{"stream": "out"}],
             "state": {"schema": "m.s", "version": "1"}, "ui": {"title": "MEM"}, "pos": {"x": 430, "y": 460}},
            {"id": "comp", "fn": "operator.window_guard", "params": {"limit": 3},
             "subscribe": [{"stream": "in"}], "produce": [{"stream": "cmd"}],
             "children": [{"id": "comp.child.1", "fn": "operator.window_guard", "params": {"limit": 2}}],
             "ui": {"title": "COMP"}, "pos": {"x": 780, "y": 460}},
            {"id": "timer", "fn": "operator.timer_tick", "timer": [{"kind": "tick", "interval": 1, "end_time": "inf"}],
             "ui": {"title": "TIMER"}, "pos": {"x": 80, "y": 460}},
            {"id": "view", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}],
             "ui": {"title": "VIEW", "visual_class": "view"}, "pos": {"x": 80, "y": 760}},
        ],
    }


def test_different_functions_objects_get_distinct_shapes_palettes_glyphs_and_layouts():
    cfg = _cfg()
    profiles = {b["id"]: visual_profile(b) for b in cfg["bodies"]}
    expected = {"src": "source_arrow", "op": "operator_hex", "sink": "sink_funnel", "mem": "state_memory",
                "comp": "composite_folder", "timer": "timer_octagon", "view": "view_monitor"}
    for bid, shape in expected.items():
        assert profiles[bid]["shape"] == shape, (bid, profiles[bid])
        assert profiles[bid]["shape"] in {p["shape"] for p in PROFILES.values()}
    # 不同对象类别：轮廓/填充/边框/内布局/徽标都不同（不是同一圆角矩形套文字）
    keys = ("shape", "fill", "border", "accent", "state_layout", "glyph")
    for a, b in (("src", "op"), ("op", "sink"), ("op", "mem"), ("mem", "comp"), ("op", "timer"), ("op", "view")):
        da = {k: profiles[a][k] for k in keys}
        db = {k: profiles[b][k] for k in keys}
        assert da != db, (a, b, da, db)
    assert profiles["op"]["role"] == "纯算子" and profiles["mem"]["props"]["memory"] is True
    # 8 字段性质每张卡都带（来自配置推导，不是浏览器计算）
    assert set(profiles["src"]["props"]) >= {"valence", "direction", "direction_label", "memory", "initiative",
                                            "complexity", "stability", "reactivity", "inert", "period", "form"}


def test_render_frame_visual_grammar_links_ports_events_boundaries_and_incremental_ui():
    cfg = _cfg()
    prims = build_primitives(cfg, {}, [], {"selected": "op"})
    # 1) 对象卡：真实不同轮廓，选中高亮，子体嵌套迷你卡，定时器环/六槽/五段条/性质行
    assert prims["card:src"]["type"] == "polygon" and prims["card:src"]["shape"] == "source_arrow"
    assert prims["card:op"]["type"] == "polygon" and prims["card:op"]["stroke"] == "#ffffff" and prims["card:op"]["selected"]
    assert prims["card:sink"]["shape"] == "sink_funnel"
    assert prims["card:mem"]["shape"] == "state_memory" and prims["card:mem"]["type"] == "roundrect"
    assert prims["card:comp"]["shape"] == "composite_folder"
    assert "card:comp.child.1" in prims and prims["card:comp.child.1"]["shape"] == "round_rect"
    assert prims["card:timer:timer_ring"]["type"] == "ring"
    assert all(f"card:op:six:{s}" in prims for s in ("L", "E", "C", "B", "S", "V"))
    assert all(f"card:op:stage:{i}" in prims for i in range(5))
    assert "性质" not in prims["card:op:props"]["text"] and "主动" in prims["card:op:props"]["text"]
    # 1b) v23 色身 C1–C15 固定可视元素：配置存在或显示“—”，不隐藏位置
    for bid in ("src", "op", "sink", "mem", "comp", "timer", "view"):
        els = prims[f"card:{bid}"]["elements"]
        assert {f"C{i}" for i in range(1, 16)} <= set(els) and "breakpoint" in els, (bid, els)
        assert all(pid in prims for pid in els.values()), (bid, els)
    assert prims["card:op:breakpoint"]["brk"] is False and prims["card:op:breakpoint"]["content"] == "—"
    cfgbrk = _cfg(); cfgbrk["bodies"][1] = {**cfgbrk["bodies"][1], "ui": {"title": "OP", "breakpoint": True}}
    pbrk = build_primitives(cfgbrk, {}, [], {})
    assert pbrk["card:op:breakpoint"]["brk"] is True and pbrk["card:op:breakpoint"]["fill"] == "#ef4444"
    assert prims["card:view:desc"]["text"].endswith("—") and prims["card:view:desc"]["content"] == "—"
    cfgd = _cfg(); cfgd["bodies"][1] = {**cfgd["bodies"][1], "ui": {"title": "OP", "description": "窗口守卫"}}
    pdesc = build_primitives(cfgd, {}, [], {})
    assert pdesc["card:op:desc"]["text"] == "⚙" and pdesc["card:op:desc"]["content"] == "窗口守卫"
    assert prims["card:view:problem"]["text"] == "! 0"
    assert prims["card:view:timer_ring"]["type"] == "ring" and prims["card:view:timer_ring"]["value"] == 0.0
    offcfg = _cfg(); offcfg["bodies"][1] = {**offcfg["bodies"][1], "modules": {"subscribe": False}}
    offp = build_primitives(offcfg, {}, [], {})
    assert "灰=关" in offp["card:op:modules"]["text"] and offp["card:op:mod:subscribe"]["color"] == "#334155"
    # 2) 三层结界：协议汽泡 > 色身 > 生活环境 + 8 协议统一体徽标
    b, c, l = prims["boundary:bubble"], prims["boundary:colorbody"], prims["boundary:life"]
    assert b["layer"] == "boundary" and c["layer"] == "boundary" and l["layer"] == "boundary"
    assert (b["x"] < c["x"] and b["y"] < c["y"] and c["x"] < l["x"] and c["y"] < l["y"])
    assert b["x"] + b["w"] > l["x"] + l["w"] and b["y"] + b["h"] > l["y"] + l["h"]
    assert l["dash"] == "dash"  # 生活环境虚线结界
    op, life, color = prims["card:op"], prims["boundary:life"], prims["boundary:colorbody"]
    assert op["y"] >= color["y"] and op["y"] + op["h"] <= color["y"] + color["h"]  # 待测试：在色身内但暂不进入生活环境
    assert not (life["y"] <= op["y"] and op["y"] + op["h"] <= life["y"] + life["h"])
    lived = build_primitives(cfg, {}, [], {"boundary": {"life_ok": True}})
    lo, ll = lived["card:op"], lived["boundary:life"]
    assert ll["y"] <= lo["y"] and lo["y"] + lo["h"] <= ll["y"] + ll["h"] and ll["x"] <= lo["x"] and lo["x"] + lo["w"] <= ll["x"] + ll["w"]
    proto = [prims[f"protocol:{n}"] for n in ("designer", "validator", "compiler", "renderer", "dashboard", "log", "dynamic_graph", "test_runner")]
    assert len({p["visual_class"] for p in proto}) == 8
    assert len({p["stroke"] for p in proto}) == 8
    # 3) schema 颜色 / 事件种类粒子形状 / payload 语义线型 / 背压边框
    links = {k: v for k, v in prims.items() if k.startswith("link:") and v.get("type") == "bezier"}
    l_in = links["link:in:src:0->op:0"]
    l_out = links["link:out:op:0->sink:0"]
    assert l_in["dash"] == sem_dash("snapshot") == "solid" and l_in["schema"] == "Sample"
    assert l_out["dash"] == sem_dash("delta") == "dot" and l_out["schema"] == "Out"
    assert l_in["color"] != l_out["color"]  # schema 不同颜色不同
    assert l_in["particles"]["shape"] == event_shape("risk", "Sample") == "diamond"
    assert l_out["particles"]["shape"] == event_shape("order", "Out") == "square"
    assert l_in["particles"]["flow"] == 0 and l_in["particles"]["count"] == 0  # 未运行不伪造流动粒子
    # 端口：端口族不同标记形状不同；背压 block/alert/drop 边框线型不同
    assert prims["card:op:in:0"]["type"] == "circle"            # A 输入 -> 圆
    assert prims["card:op:out:0"]["type"] == "polygon"          # B 输出 -> 三角
    assert prims["card:op:in:0:bp"]["dash"] == BP_STYLE["block"] or prims["card:op:in:0:bp"]["dash"] == "solid"
    assert prims["card:op:out:0:bp"]["dash"] == "dot"           # alert -> 点线
    assert prims["card:sink:in:0:bp"]["dash"] == "dot"
    assert prims["card:comp:out:0:bp"]["dash"] == "dash"        # drop -> 双线外框
    assert "card:comp:out:0:bp2" in prims
    # 4) 运行时真实计数才推动粒子 flow；被拦配置画布红框 + 问题标记
    running = build_primitives(cfg, {"counters": {"src": {"out": 4}, "op": {"in": 4, "out": 4}}}, [], {"selected": "op"})
    fl = running["link:in:src:0->op:0"]["particles"]
    assert fl["flow"] == 4 and fl["count"] >= 1 and fl["shape"] == "diamond"
    blocked = build_primitives(cfg, {}, ["op: limit must be >= 1"], {"selected": "op"})
    assert blocked["card:op"]["stroke"] == "#ef4444" and blocked["card:op"]["blocked"] is True
    assert "card:op:problem" in blocked and blocked["card:src"]["stroke"] != "#ef4444"
    assert blocked["card:op"]["x"] + blocked["card:op"]["w"] < blocked["boundary:bubble"]["x"]
    # 4b) 外部行情源也按真实 outputs 计数画粒子；结构/事件/流/函数/分组/层/便签反映到帧
    extcfg = {"streams": [{"name": "in", "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0"}],
              "bodies": [{"id": "only", "fn": "operator.window_guard", "subscribe": [{"stream": "in"}], "ui": {"title": "ONLY"}}],
              "external_producers": {"in": "行情"}}
    extp = build_primitives(extcfg, {"outputs": [{"stream": "in"}, {"stream": "in"}]}, [], {})
    assert extp["source:in->only:0"]["particles"]["flow"] == 2 and extp["source:in->only:0"]["particles"]["count"] >= 1
    design_ui = {"design": {"items": [{"kind": "event", "name": "ev.x", "pos": {"x": 10, "y": 10}},
        {"kind": "stream", "name": "st.x", "pos": {"x": 10, "y": 50}},
        {"kind": "function", "name": "fn.x", "pos": {"x": 10, "y": 90}},
        {"kind": "group", "name": "grp.x", "pos": {"x": 10, "y": 150}, "members": ["only"]},
        {"kind": "layer", "name": "lay.x", "pos": {"x": 10, "y": 260}},
        {"kind": "note", "name": "note.x", "pos": {"x": 10, "y": 300}, "text": "说明"}]}}
    dp = build_primitives(cfg, {}, [], design_ui)
    for pid in ("design:event:ev.x", "design:stream:st.x", "design:function:fn.x",
                "design:group:grp.x", "design:layer:lay.x", "design:note:note.x"):
        assert pid in dp and dp[pid].get("design_art") is True, pid
    # 5) UIChanged：改选中只更新受影响图元，不重建配置/不新增卡片
    st, out = ProgramMeta.meta_fn(None, [{"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": "c1", "ui": {"selected": "op"}}}])
    st2, out2 = ProgramMeta.meta_fn(st, [{"kind": "UIChanged", "payload": {"ui": {"selected": "src"}}}])
    ops = out2[0]["payload"]["ops"]
    assert ops and all(o["op"] == "update" for o in ops)
    assert any(o["id"] == "card:op" and o["primitive"]["stroke"] != "#ffffff" for o in ops)
    assert any(o["id"] == "card:src" and o["primitive"]["selected"] is True for o in ops)
    # 同配置再次 ConfigChanged 不产生重复图元
    _, out3 = ProgramMeta.meta_fn(st2, [{"kind": "ConfigChanged", "payload": {"config": cfg, "change_id": "c2", "ui": {"selected": "src"}}}])
    assert out3[0]["payload"]["ops"] == []


def test_json_finite_and_html_single_visual_channel_contract():
    # Infinity 必须转为字符串，保证 SSE 的 JSON.parse 不崩
    payload = {"timer": {"next": float("inf"), "prev": float("-inf")}, "list": [1.5]}
    text = _json_dumps(payload)
    assert "Infinity" not in text and json.loads(text) == {"timer": {"next": "inf", "prev": "-inf"}, "list": [1.5]}
    html = HTML_PATH.read_text(encoding="utf-8")
    # 浏览器固定显示终端：不拉 /api/state、/api/events，不内置视觉语法计算/假动画
    for forbidden in ("'/api/state'", '"/api/state"', "'/api/events'", '"/api/events"', "animateMotion",
                      "schemaColor(", "portClass(", "eventShape("):
        assert forbidden not in html, forbidden
    assert "/api/render-events" in html and "Canvas" in html or "getContext('2d')" in html
    assert META_UI["primitives"] and "polygon" in META_UI["primitives"] and "bezier" in META_UI["primitives"]