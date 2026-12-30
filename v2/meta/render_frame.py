"""v24.0：画布=元统一体 ui；渲染=元统一体 fn 第 2 步；渲染帧由引擎投递给显示终端。
纯函数：配置 + 运行态 + 校验问题 + 界面视图 → 图元列表；
旧图元 + 新图元 → 增量帧操作 (add/update/remove/move)。
不调用 AI、不生成代码、不读外部状态。视觉分类全部来自配置与性质推导，
不使用字符串 hash；不同功能/对象得到不同轮廓、色板、边框、徽标与内部布局。
"""
from __future__ import annotations
import copy
from typing import Any
META_UI = {
    "canvas": {"size": "infinite", "coords": "world", "layers": ["background", "links", "cards", "overlay"]},
    "card": {"inherits": "template.ui", "elements": [f"C{i}" for i in range(1, 16)]},
    "link": {"style": "bezier", "particle": True, "color_by": "schema"},
    "primitives": ["rect", "roundrect", "circle", "line", "bezier", "text", "progress", "color",
                   "polygon", "ring", "arc"],
    "boundary": {"outer": "canvas", "layers": ["protocol_bubble", "colorbody", "life_environment"]},
}
# 视觉语法常量/轮廓/纯函数由资源线提供，元统一体 fn 只编排图元生成（核心行数预算门禁）。
from ..resources.visual_grammar import (
    PROFILES, SCHEMA_COLORS, FALLBACK_SCHEMA_COLORS, EVENT_SHAPES, EVENT_SHAPE_LABELS,
    PORT_FAMILY_LABELS, PORT_MARKERS, SEM_DASH, SEM_LABELS, BP_STYLE, FN_KEYWORDS,
    _as_list, _nonempty, _all_bodies, normalize_schema, schema_color, event_shape,
    port_family, sem_dash, fn_style, _derive_props, visual_profile,
    _card_height, _overlap, _layout_top, _shape_points, link_particles, structure_primitives, function_tags_primitives,
)
from ..core.compiler import MODULE_KEYS
def _schema_list(cfg: dict[str, Any]) -> list[str]:
    return [str(s.get("schema") or "") for s in _as_list(cfg.get("streams")) if isinstance(s, dict)]
def _stream_map(cfg: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for s in _as_list(cfg.get("streams")):
        if isinstance(s, dict) and s.get("name"):
            out[str(s["name"])] = s
    return out
def _add(prims: dict[str, dict[str, Any]], pid: str, **kw: Any) -> None:
    prims[pid] = {"id": pid, **kw}


def _pattern_lines(prims: dict[str, dict[str, Any]], pid: str, pattern: str, x: float, y: float, w: float, h: float, color: str) -> None:
    """在标题区画函数图案，让不同 fn 族一眼可辨（不是随机/伪动画）。"""
    if pattern in ("diagonal", "zigzag"):
        for i in range(1, 3):
            _add(prims, f"{pid}:p{i}", type="line", layer="cards", x1=x, y1=y + h * i / 3,
                 x2=x + w, y2=y + h * (i - 1) / 3, color=color, width=1.2, opacity=0.75)
    elif pattern in ("waves", "brush", "scan"):
        for i in range(3):
            _add(prims, f"{pid}:p{i}", type="line", layer="cards", x1=x, y1=y + h * (0.25 + i * 0.25),
                 x2=x + w, y2=y + h * (0.35 if i % 2 == 0 else 0.15), color=color, width=1.2, opacity=0.75)
    elif pattern in ("bars", "cells", "grid", "gear", "hourglass"):
        for i in range(3):
            _add(prims, f"{pid}:p{i}", type="rect", layer="cards", x=x + i * w / 3 + 1, y=y,
                 w=w / 3 - 3, h=h * (0.5 + 0.2 * (i % 2)), color=color, opacity=0.65)
    elif pattern == "checks":
        for i in range(2):
            _add(prims, f"{pid}:p{i}", type="polygon", layer="cards",
                 points=[[x + i * w / 2, y + h * 0.5], [x + i * w / 2 + w * 0.15, y + h], [x + i * w / 2 + w * 0.38, y]],
                 color=color, opacity=0.75)
    else:
        for i in range(3):
            _add(prims, f"{pid}:p{i}", type="circle", layer="cards", x=x + i * w / 3 + 2, y=y + h / 2,
                 r=1.8, color=color, opacity=0.8)


def _port_marker(prims: dict[str, dict[str, Any]], pid: str, kind: str, x: float, y: float, color: str, dash: str) -> None:
    if kind == "triangle":
        _add(prims, pid, type="polygon", layer="cards", points=[[x - 5, y + 5], [x + 5, y + 5], [x, y - 5]], color=color, stroke="#0b1220", width=1)
    elif kind == "square":
        _add(prims, pid, type="rect", layer="cards", x=x - 4, y=y - 4, w=8, h=8, color=color, stroke="#0b1220", width=1)
    elif kind == "diamond":
        _add(prims, pid, type="polygon", layer="cards", points=[[x, y - 6], [x + 6, y], [x, y + 6], [x - 6, y]], color=color, stroke="#0b1220", width=1)
    elif kind == "hex":
        _add(prims, pid, type="polygon", layer="cards", points=[[x - 5, y], [x - 2.5, y - 5], [x + 2.5, y - 5], [x + 5, y], [x + 2.5, y + 5], [x - 2.5, y + 5]], color=color, stroke="#0b1220", width=1)
    elif kind == "eye":
        _add(prims, pid, type="polygon", layer="cards", points=[[x - 6, y], [x, y - 4], [x + 6, y], [x, y + 4]], color=color, stroke="#0b1220", width=1)
        _add(prims, pid + ":c", type="circle", layer="cards", x=x, y=y, r=1.6, color="#0b1220")
    elif kind == "chevron":
        _add(prims, pid, type="polygon", layer="cards", points=[[x - 5, y - 5], [x + 4, y], [x - 5, y + 5]], color=color, stroke="#0b1220", width=1)
    elif kind == "double_square":
        _add(prims, pid, type="rect", layer="cards", x=x - 4, y=y - 4, w=8, h=8, color="transparent", stroke=color, width=2)
        _add(prims, pid + ":in", type="rect", layer="cards", x=x - 2, y=y - 2, w=4, h=4, color=color)
    elif kind == "cross":
        _add(prims, pid, type="polygon", layer="cards", points=[[x - 5, y], [x, y - 5], [x + 5, y], [x, y + 5]], color=color)
        _add(prims, pid + ":c", type="circle", layer="cards", x=x, y=y, r=2.2, color="#0b1220")
    else:
        _add(prims, pid, type="circle", layer="cards", x=x, y=y, r=4.5, color=color, stroke="#0b1220", width=1)
    # 背压边框：block 实线 / alert 点线 / drop 双线，独立于端口族标记形状。
    dash_map = {"solid": "solid", "dot": "dot", "double": "dash"}
    _add(prims, pid + ":bp", type="circle", layer="cards", x=x, y=y, r=7.5, stroke=color,
         width=1.2, dash=dash_map.get(dash, "solid"))
    if dash == "double":
        _add(prims, pid + ":bp2", type="circle", layer="cards", x=x, y=y, r=9.5, stroke=color,
             width=0.9, dash="solid")


def _count_text(value: Any) -> str:
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(int(value)) if float(value).is_integer() else f"{value:.1f}"
    if isinstance(value, dict):
        if "count" in value:
            return _count_text(value.get("count"))
        return str(len(value))
    if isinstance(value, list):
        return str(len(value))
    return "—" if value in (None, "") else str(value)[:12]


def _state_summary(st: Any) -> str:
    if not isinstance(st, dict) or not st:
        return "—"
    parts = []
    for k in ("L", "E", "C", "B", "S", "V", "window", "value"):
        if k in st:
            v = st[k]
            if isinstance(v, dict):
                v = v.get("count", v.get("value", len(v)))
            if isinstance(v, list):
                v = len(v)
            parts.append(f"{k}={str(v)[:8]}")
    if not parts:
        parts = [f"{k}={str(v)[:8]}" for k, v in list(st.items())[:3]]
    return " · ".join(parts)


def _build_card(prims: dict[str, dict[str, Any]], bid: str, lay: dict[str, Any], cfg: dict[str, Any],
                runtime: dict[str, Any], selected: str | None,
                schemas: list[str], streams: dict[str, dict[str, Any]], mini: bool = False) -> None:
    b = lay["body"]
    prof = lay["profile"]
    x, y, w, h = lay["x"], lay["y"], lay["w"], lay["h"]
    ui = b.get("ui") if isinstance(b.get("ui"), dict) else {}
    title = str(ui.get("title") or b.get("id") or bid)
    cls = prof["class"]
    blocked = bool(lay.get("blocked"))
    is_sel = str(selected or "") == bid
    base = f"card:{bid}"
    anoms = (runtime.get("_anomalies") or {}).get(bid) or [] if isinstance(runtime.get("_anomalies"), dict) else []
    ared = any(isinstance(a, dict) and a.get("level") == "red" for a in anoms); ayel = any(isinstance(a, dict) and a.get("level") == "yellow" for a in anoms)
    stroke = "#ef4444" if (blocked or ared) else ("#eab308" if ayel else ("#ffffff" if is_sel else prof["border"]))
    opacity = 0.6 if ui.get("disabled") else 1.0
    shape = prof["shape"]
    points = _shape_points(shape, x, y, w, h)
    # 外轮廓：不同对象不同轮廓。
    if points:
        _add(prims, base, type="polygon", layer="cards", points=points, fill=prof["fill"], stroke=stroke,
             width=3.0 if is_sel or blocked or ared or ayel else (2.6 if cls == "composite" and not prof["container_pure"] else 1.6),
             dash="dash" if prof["container_pure"] else "solid", opacity=opacity,
             body_id=bid, tag=base, visual_class=cls, shape=shape, selected=is_sel, blocked=blocked,
             content=title, x=x, y=y, w=w, h=h)
    else:
        shape_dash = "dash" if prof["container_pure"] else "solid"
        _add(prims, base, type="roundrect", layer="cards", x=x, y=y, w=w, h=h, radius=16 if cls in ("pool", "stateful", "composite", "generic") else 12,
             fill=prof["fill"], stroke=stroke, width=3.0 if is_sel or blocked or ared or ayel else (3.0 if cls == "composite" else 1.6),
             dash=shape_dash, opacity=opacity, body_id=bid, tag=base, visual_class=cls, shape=shape,
             selected=is_sel, blocked=blocked, content=title)
        if cls == "composite":
            _add(prims, f"{base}:inner", type="roundrect", layer="cards", x=x + 7, y=y + 7, w=w - 14, h=h - 14,
                 radius=11, fill="transparent", stroke=prof["border"], width=1.2, dash="dot", opacity=0.9)
            _add(prims, f"{base}:tab", type="roundrect", layer="cards", x=x + 16, y=y - 10, w=112, h=22, radius=7,
                 fill=prof["fill"], stroke=prof["border"], width=1.2)
        elif cls == "pool":
            _add(prims, f"{base}:cap", type="arc", layer="cards", x=x + 12, y=y + 4, w=w - 24, h=24,
                 start=0, end=180, color=prof["accent"], width=1.4)
            for i in range(1, 4):
                _add(prims, f"{base}:band{i}", type="line", layer="cards", x1=x + 10, y1=y + h * (0.32 + i * 0.13),
                     x2=x + w - 10, y2=y + h * (0.32 + i * 0.13), color=prof["accent"], width=1.0, opacity=0.55)
        elif cls == "stateful":
            for i in range(3):
                _add(prims, f"{base}:cell{i}", type="rect", layer="cards", x=x + 12 + i * 16, y=y + 12, w=10, h=10,
                     color=prof["accent"], opacity=0.7)
        elif cls == "view":
            _add(prims, f"{base}:signal", type="circle", layer="cards", x=x + w - 20, y=y + 14, r=4, color=prof["accent"])
    # 子体迷你卡只画精简内容。
    if mini:
        _add(prims, f"{base}:title", type="text", layer="cards", x=x + 12, y=y + 10, text=f"{prof['glyph']} {title}", color="#f1f5f9", size=12, weight="600")
        _add(prims, f"{base}:cls", type="text", layer="cards", x=x + w - 78, y=y + 12, text=prof["label"], color=prof["accent"], size=10)
        _add(prims, f"{base}:fn", type="text", layer="cards", x=x + 12, y=y + 27, text=f"fn:{b.get('fn') or '—'}", color="#94a3b8", size=10)
        return
    # 头部固定区：标题 / 角色标签 / 测试点 / 描述 / 问题 / 版本 / 函数图案 / 徽标。
    _add(prims, f"{base}:glyph", type="text", layer="cards", x=x + 12, y=y + 10, text=prof["glyph"], color=prof["accent"], size=17, weight="700")
    _add(prims, f"{base}:title", type="text", layer="cards", x=x + 34, y=y + 11,
         text=title[:26], color="#f8fafc", size=13, weight="700", body_id=bid)
    fs = prof["fn_style"]
    wf = ui.get("workflow") if isinstance(ui.get("workflow"), dict) else {}
    tres = wf.get("tests") if isinstance(wf.get("tests"), dict) else {}
    tok = tres.get("ok")
    tcol = "#ef4444" if blocked or ared or tok is False else ("#22c55e" if tok is True else "#eab308")
    bui = b.get("ui") if isinstance(b.get("ui"), dict) else {}
    desc = str(bui.get("description") or bui.get("desc") or "")
    _add(prims, f"{base}:role_bg", type="roundrect", layer="cards", x=x + w - 138, y=y + 9, w=54, h=20, radius=8, fill=prof["border"], opacity=0.25)
    _add(prims, f"{base}:role", type="text", layer="cards", x=x + w - 134, y=y + 12, text=prof["label"][:5], color=prof["accent"], size=10, weight="600")
    brk = bool(bui.get("breakpoint"))
    _add(prims, f"{base}:breakpoint", type="polygon", layer="cards", points=[[x + 12, y + 7], [x + 18, y + 13], [x + 12, y + 19], [x + 6, y + 13]], fill="#ef4444" if brk else "#0f172a", stroke="#fca5a5" if brk else "#475569", width=1.0, content="断点" if brk else "—", body_id=bid, brk=brk)
    _add(prims, f"{base}:test", type="circle", layer="cards", x=x + w - 26, y=y + 19, r=5,
         color=tcol, content="red" if tcol == "#ef4444" else ("green" if tcol == "#22c55e" else "yellow"))
    _add(prims, f"{base}:desc", type="text", layer="cards", x=x + w - 78, y=y + 10, text="⚙" if desc else "⚙ —",
         color="#cbd5e1" if desc else "#475569", size=12 if desc else 9, content=desc or "—")
    _add(prims, f"{base}:problem", type="text", layer="cards", x=x + w - 88, y=y + 28, text="! 问题" if blocked else "! 0",
         color="#fecaca" if blocked else "#64748b", size=10, weight="700")
    wtxt = ("⚠" + "；".join(str(a.get("text") or "") for a in anoms))[:16] if anoms else "⚠"
    wcol = "#ef4444" if (blocked or ared) else ("#eab308" if ayel else "#475569")
    _add(prims, f"{base}:warning", type="text", layer="cards", x=x + w - 88, y=y + 28 if not anoms else y + 36, text=wtxt, color=wcol, size=9 if anoms else 10, width=2.2 if anoms else 1.0)
    if anoms:
        _add(prims, f"{base}:anomaly", type="roundrect", layer="overlay", x=x + 8, y=y + h - 24, w=w - 16, h=20, radius=5, fill="#7f1d1d" if ared else "#713f12", stroke="#ef4444" if ared else "#eab308", width=1.2)
        _add(prims, f"{base}:anomaly_text", type="text", layer="overlay", x=x + 14, y=y + h - 19, text=("⚠ " + "；".join(str(a.get("text") or "") for a in anoms))[:44], color="#fee2e2" if ared else "#fef3c7", size=9.5)
    _add(prims, f"{base}:ver", type="text", layer="cards", x=x + 34, y=y + 28,
         text=f"v{(b.get('state') or {}).get('version') if isinstance(b.get('state'), dict) and b.get('state', {}).get('version') else b.get('version', '1.0.0')} · {fs['label']}",
         color=prof["accent"], size=9.5)
    _add(prims, f"{base}:pattern_bg", type="rect", layer="cards", x=x + w - 106, y=y + 33, w=72, h=9, color="#0b1220", opacity=0.55)
    _pattern_lines(prims, f"{base}:pattern", fs["pattern"], x + w - 104, y + 34, 68, 7, fs["accent"])
    _add(prims, f"{base}:div", type="line", layer="cards", x1=x + 10, y1=y + 47, x2=x + w - 10, y2=y + 47, color=prof["border"], width=1.0, opacity=0.55)
    # 端口区：每个流一个端口，锚点形状=端口族，锚点边框=背压，连线颜色=schema。
    subs = [s for s in _as_list(b.get("subscribe")) if isinstance(s, dict)]
    prods = [p for p in _as_list(b.get("produce")) if isinstance(p, dict)]
    rows = max(1, len(subs), len(prods))
    port_top = y + 56.0
    in_ports: list[dict[str, Any]] = []
    out_ports: list[dict[str, Any]] = []
    for i in range(rows):
        ry = port_top + i * 24.0
        if i < len(subs):
            s = subs[i]
            name = str(s.get("stream") or "—")
            sc = streams.get(name) or {}
            schema = sc.get("schema") or s.get("schema") or name
            color = schema_color(schema, schemas)
            fam = port_family("subscribe", sc, b)
            bp = str(s.get("backpressure") or sc.get("backpressure") or "block")
            marker = PORT_MARKERS.get(fam, "circle")
            _add(prims, f"{base}:inbg:{i}", type="roundrect", layer="cards", x=x + 8, y=ry - 8, w=w * 0.56, h=20, radius=5, fill="#0b1220", opacity=0.5)
            _port_marker(prims, f"{base}:in:{i}", marker, x + 2, ry + 2, color, BP_STYLE.get(bp, "solid"))
            _add(prims, f"{base}:inlbl:{i}", type="text", layer="cards", x=x + 14, y=ry - 2, text=f"{name} [{fam}]", color=color, size=10.5, weight="600")
            in_ports.append({"stream": name, "x": x + 2.0, "y": ry + 2.0, "family": fam, "schema": schema, "color": color, "bp": bp})
        if i < len(prods):
            p = prods[i]
            name = str(p.get("stream") or "—")
            sc = streams.get(name) or {}
            schema = sc.get("schema") or p.get("schema") or name
            color = schema_color(schema, schemas)
            fam = port_family("produce", sc, b)
            bp = str(p.get("backpressure") or sc.get("backpressure") or "block")
            marker = PORT_MARKERS.get(fam, "circle")
            _add(prims, f"{base}:outbg:{i}", type="roundrect", layer="cards", x=x + w * 0.46, y=ry - 8, w=w * 0.44, h=20, radius=5, fill="#0b1220", opacity=0.5)
            _port_marker(prims, f"{base}:out:{i}", marker, x + w - 2, ry + 2, color, BP_STYLE.get(bp, "solid"))
            _add(prims, f"{base}:outlbl:{i}", type="text", layer="cards", x=x + w - 64, y=ry - 2, text=f"[{fam}] {name}", color=color, size=10.5, weight="600", align="right")
            out_ports.append({"stream": name, "x": x + w - 2.0, "y": ry + 2.0, "family": fam, "schema": schema, "color": color, "bp": bp})
    if not subs:
        _add(prims, f"{base}:in_none", type="text", layer="cards", x=x + 14, y=port_top - 2, text="输入 —", color="#64748b", size=10)
    if not prods:
        _add(prims, f"{base}:out_none", type="text", layer="cards", x=x + w - 58, y=port_top - 2, text="输出 —", color="#64748b", size=10, align="right")
    py = port_top + rows * 24.0 + 2
    ctr = (runtime.get("counters") or {}).get(bid) if isinstance(runtime.get("counters"), dict) else {}
    ctr = ctr if isinstance(ctr, dict) else {}
    cin = int(ctr.get("in", 0) or 0)
    cout = int(ctr.get("out", 0) or 0)
    _add(prims, f"{base}:count_in", type="text", layer="cards", x=x + 12, y=py, text=f"in: {cin}", color="#93c5fd", size=10.5)
    _add(prims, f"{base}:count_out", type="text", layer="cards", x=x + w - 80, y=py,
         text=f"out: {cout}" + (" ⚠" if cin > 0 and cout == 0 else ""), color="#fca5a5" if cin > 0 and cout == 0 else "#93c5fd", size=10.5, align="right")
    py += 18.0
    st_map = runtime.get("states") if isinstance(runtime.get("states"), dict) else {}
    rt_state = st_map.get(bid) if isinstance(st_map.get(bid), dict) else {}
    six = rt_state.get("six") if isinstance(rt_state.get("six"), dict) else rt_state
    slot_w = (w - 20) / 6.0
    for si, slot in enumerate(("L", "E", "C", "B", "S", "V")):
        sx = x + 10 + si * slot_w
        val = six.get(slot) if isinstance(six, dict) else None
        if isinstance(val, dict):
            val = val.get("value", val.get("count", val.get("len", "—")))
        _add(prims, f"{base}:six:{slot}:bg", type="roundrect", layer="cards", x=sx + 1, y=py, w=slot_w - 2, h=24, radius=4,
             fill="#0f172a", stroke=prof["border"], width=0.8, opacity=0.9)
        _add(prims, f"{base}:six:{slot}", type="text", layer="cards", x=sx + 4, y=py + 5,
             text=f"{slot}:{_count_text(val) if val is not None else '—'}"[:8], color="#cbd5e1", size=8.5)
    py += 30.0
    stages = ("取", "判", "算", "产", "记")
    active_stage = rt_state.get("stage") if isinstance(rt_state.get("stage"), int) else -1
    seg_w = (w - 20 - 4 * 3) / 5.0
    for si, _sname in enumerate(stages):
        _add(prims, f"{base}:stage:{si}", type="roundrect", layer="cards", x=x + 10 + si * (seg_w + 3), y=py, w=seg_w, h=10, radius=3,
             fill=fs["accent"] if si == active_stage else "#1e293b", stroke="#334155", width=0.6, opacity=1.0 if si == active_stage else 0.7)
    _add(prims, f"{base}:stage_lbl", type="text", layer="cards", x=x + w - 108, y=py - 3, text="五段:" + ("".join(stages) if active_stage >= 0 else "—"), color="#64748b", size=8.5, align="right")
    py += 14.0
    state_h = 62.0
    _add(prims, f"{base}:state_bg", type="roundrect", layer="cards", x=x + 8, y=py, w=w - 16, h=state_h, radius=7,
         fill="#08101f", stroke=prof["border"], width=0.8, opacity=0.85)
    _add(prims, f"{base}:state_lbl", type="text", layer="cards", x=x + 14, y=py + 5,
         text=f"state · {prof['state_layout']}", color=prof["accent"], size=9, weight="600")
    params = b.get("params") if isinstance(b.get("params"), dict) else {}
    outs = [o for o in _as_list(runtime.get("outputs")) if isinstance(o, dict) and str(o.get("subject") or "") == bid]
    last_txt = _count_text(outs[-1].get("payload"))[:24] if outs else "—"
    limit = params.get("limit", 1)
    try:
        limit_f = max(1.0, float(limit))
    except Exception:
        limit_f = 1.0
    if cls in ("validator", "compiler", "renderer", "test_runner", "log", "designer", "dashboard", "dynamic_graph"):
        state_line1 = f"{ui.get('checks') or ui.get('count') or ui.get('compiles') or ui.get('frames') or '—'} 次"
        state_line2 = f"{prof['label']} · {b.get('fn') or '—'}"
    elif prof["state_layout"] == "cursor":
        state_line1 = f"速率: {cout or '—'} · 输入: {cin}"
        state_line2 = f"游标: {_state_summary(rt_state)}"
    elif prof["state_layout"] == "phases":
        state_line1 = f"接收: {cin} · 输出: {cout}"
        state_line2 = f"负载/队列: {_count_text(rt_state.get('queue', rt_state.get('load', '—')))}"
    elif prof["state_layout"] == "children":
        kids = [k.get("id") for k in _as_list(b.get("children")) if isinstance(k, dict)]
        state_line1 = f"子体 {len(kids)} · {'展开' if lay.get('children_open') else '折叠'}"
        state_line2 = "、".join(str(k) for k in kids[:3]) or "—"
    elif prof["state_layout"] == "timer":
        tnames = [str(t.get("kind") or "tick") for t in _as_list(b.get("timer")) if isinstance(t, dict)]
        state_line1 = f"定时: {', '.join(tnames) or '—'}"
        state_line2 = f"堆: {_count_text(runtime.get('timer_entries'))}"
    elif prof["state_layout"] == "memory":
        l_raw = rt_state.get("L")
        lv = l_raw.get("count", "—") if isinstance(l_raw, dict) else (l_raw if l_raw is not None else "—")
        state_line1 = f"窗口: {_count_text(lv)}/{int(limit_f)}"
        state_line2 = f"slots: {_state_summary(rt_state)}"
    else:
        state_line1 = f"params: {', '.join(f'{k}={v}' for k, v in list(params.items())[:2]) or '—'}"
        state_line2 = f"最近: {last_txt} · 耗时: {rt_state.get('elapsed_ms', '—')}"
    _add(prims, f"{base}:state1", type="text", layer="cards", x=x + 14, y=py + 19, text=state_line1[:42], color="#e2e8f0", size=10)
    _add(prims, f"{base}:state2", type="text", layer="cards", x=x + 14, y=py + 34, text=state_line2[:46], color="#94a3b8", size=9.5)
    l_raw = rt_state.get("L") if isinstance(rt_state, dict) else None
    fill_cnt = 0.0
    if isinstance(l_raw, dict):
        fill_cnt = float(l_raw.get("count", 0) or 0)
    elif isinstance(l_raw, (int, float)):
        fill_cnt = float(l_raw)
    prog = min(1.0, max(0.0, fill_cnt / limit_f)) if fill_cnt else 0.0
    _add(prims, f"{base}:progress", type="progress", layer="cards", x=x + 14, y=py + 49, w=w - 28, h=7,
         value=prog, color=prof["accent"], bg="#1e293b", content=f"{int(fill_cnt)}/{int(limit_f)}")
    py += state_h + 4.0
    props = prof["props"]
    ptext = (f"化合价{props.get('valence', 0)} {props.get('direction_label', '中性')} "
             f"记忆{'✓' if props.get('memory') else '—'} 主动{'✓' if props.get('initiative') else '—'} "
             f"稳定{'✓' if props.get('stability') else '—'} 层{props.get('period', 'K')}")
    _add(prims, f"{base}:props", type="text", layer="cards", x=x + 12, y=py, text=ptext[:52], color="#a5b4fc", size=9)
    py += 16.0
    mods = b.get("modules") if isinstance(b.get("modules"), dict) else {}
    on_n = sum(1 for k in MODULE_KEYS if bool(mods.get(k, True)))
    for mi, mk in enumerate(MODULE_KEYS):
        on = bool(mods.get(mk, True))
        _add(prims, f"{base}:mod:{mk}", type="rect", layer="cards", x=x + 12 + mi * 9, y=py, w=7, h=9,
             color=prof["accent"] if on else "#334155", opacity=1.0 if on else 0.55)
    _add(prims, f"{base}:modules", type="text", layer="cards", x=x + 118, y=py - 1,
         text=f"模块 {on_n}/{len(MODULE_KEYS)}" + ("" if on_n == len(MODULE_KEYS) else " 灰=关"),
         color=prof["accent"] if on_n == len(MODULE_KEYS) else "#94a3b8", size=8.5)
    py += 16.0
    _add(prims, f"{base}:fn", type="text", layer="cards", x=x + 12, y=py, text=f"fn: {b.get('fn') or '—'}", color=fs["accent"], size=10.5, weight="600")
    _add(prims, f"{base}:contract", type="text", layer="cards", x=x + w - 10, y=py + 1, text=f"◇ {fs['label']}"[:14], color=fs["accent"], size=8.5, align="right")
    py += 22.0 + (16.0 if function_tags_primitives(prims, base, b, x, py + 20, w - 24) else 0.0)
    timers = [t for t in _as_list(b.get("timer")) if isinstance(t, dict)]
    if timers:
        t0 = timers[0]
        _add(prims, f"{base}:timer", type="text", layer="cards", x=x + 12, y=py, text=f"◷ {t0.get('kind', 'tick')} {t0.get('interval', '?')}s", color="#fde047", size=10)
        _add(prims, f"{base}:timer_ring", type="ring", layer="cards", x=x + w - 25, y=py - 2, r=7, width=2.2,
             value=0.0 if not runtime.get("timer_entries") else 0.66, color="#eab308", bg="#334155", content=str(t0.get("interval", "")))
    else:
        _add(prims, f"{base}:timer", type="text", layer="cards", x=x + 12, y=py, text="定时: —", color="#64748b", size=10)
        _add(prims, f"{base}:timer_ring", type="ring", layer="cards", x=x + w - 25, y=py - 2, r=7, width=1.4,
             value=0.0, color="#64748b", bg="#1e293b", content="—")
    py += 20.0
    kids = [k for k in _as_list(b.get("children")) if isinstance(k, dict)]
    if kids:
        folded = not bool(lay.get("children_open"))
        _add(prims, f"{base}:fold_bg", type="roundrect", layer="cards", x=x + 8, y=py - 2, w=w - 16, h=20, radius=5,
             fill="#111827", stroke=prof["border"], width=0.8, opacity=0.9)
        _add(prims, f"{base}:fold", type="text", layer="cards", x=x + 14, y=py + 2,
             text=f"{'▸' if folded else '▾'} 子体 {len(kids)} · 点击{'展开' if folded else '折叠'}", color="#c4b5fd", size=10,
             tag=f"fold:{bid}", body_id=bid)
    else:
        _add(prims, f"{base}:children", type="text", layer="cards", x=x + 12, y=py, text="子体: —", color="#64748b", size=10)
    if blocked:
        _add(prims, f"{base}:blocked_banner", type="roundrect", layer="cards", x=x - 8, y=y - 26, w=w + 16, h=24, radius=6,
             fill="#7f1d1d", stroke="#ef4444", width=1.4)
        _add(prims, f"{base}:blocked_text", type="text", layer="cards", x=x, y=y - 20,
             text=f"⛔ 被拦（协议不通过）：{lay.get('problem') or '见问题面板'}"[:48], color="#fee2e2", size=10)
        _add(prims, f"{base}:blocked_outline", type="roundrect", layer="overlay", x=x - 4, y=y - 4, w=w + 8, h=h + 8,
             radius=18, fill="transparent", stroke="#ef4444", width=2.5, dash="dash")
    if lay.get("parent"):
        _add(prims, f"{base}:parentline", type="line", layer="links", x1=lay["x"] - 6, y1=lay["y"] + 23,
             x2=lay["x"] + 4, y2=lay["y"] + 23, color=prof["border"], width=1.2, opacity=0.7)
    in_id = f"{base}:in:0" if subs else f"{base}:in_none"
    out_id = f"{base}:out:0" if prods else f"{base}:out_none"
    prims[base]["elements"] = {"C1": base, "C2": f"{base}:role", "C3": in_id, "C4": out_id,
        "C5": f"{base}:timer_ring", "C6": f"{base}:test", "C7": f"{base}:desc", "C8": f"{base}:state_bg",
        "C9": f"{base}:contract", "C10": f"{base}:problem", "C11": f"{base}:modules",
        "C12": f"{base}:fold" if kids else f"{base}:children", "C13": in_id,
        "C14": f"{base}:ver", "C15": f"{base}:warning", "breakpoint": f"{base}:breakpoint"}
    lay["in_ports"] = in_ports
    lay["out_ports"] = out_ports


def _build_boundary(prims: dict[str, dict[str, Any]], layout_info: dict[str, Any], cfg: dict[str, Any],
                    ui: dict[str, Any], runtime: dict[str, Any]) -> None:
    bub = layout_info["bubble"]
    x, y, w, h = bub["x"], bub["y"], bub["w"], bub["h"]
    _add(prims, "boundary:bubble", type="roundrect", layer="boundary", x=x, y=y, w=w, h=h, radius=24,
         fill="rgba(14,33,68,0.58)", stroke="#3b82f6", width=2.4, dash="solid",
         text="协议汽泡 · 第一层（符合协议才能进入）", content="协议汽泡")
    _add(prims, "boundary:bubble_label", type="text", layer="boundary", x=x + 16, y=y + 10,
         text="① 协议汽泡 · 符合协议才能进入", color="#93c5fd", size=12, weight="700")
    _add(prims, "boundary:colorbody", type="roundrect", layer="boundary", x=x + 60, y=y + 44, w=w - 120, h=h - 88, radius=18,
         fill="rgba(15,76,70,0.38)", stroke="#2dd4bf", width=2.0, dash="solid", content="色身")
    _add(prims, "boundary:colorbody_label", type="text", layer="boundary", x=x + 76, y=y + 56,
         text="② 色身 · 有色身才存在（配置派生）", color="#5eead4", size=11.5, weight="700")
    bnd = ui.get("boundary") if isinstance(ui.get("boundary"), dict) else {}
    life_ok = bnd.get("life_ok") is True
    _add(prims, "boundary:life", type="roundrect", layer="boundary", x=x + 118, y=y + 92, w=w - 236, h=(h - 168) if life_ok else 38, radius=14,
         fill="rgba(34,197,94,0.10)", stroke="#22c55e" if life_ok else "#64748b", width=1.6, dash="dash", content="生活环境")
    _add(prims, "boundary:life_label", type="text", layer="boundary", x=x + 134, y=y + 102,
         text="③ 生活环境 · 通过测试才能生活" if life_ok else "③ 生活环境 · 待运行测试（卡片暂不进入）", color="#86efac" if life_ok else "#94a3b8", size=11, weight="700")
    _add(prims, "boundary:color_note", type="text", layer="boundary", x=x + 76, y=y + h - 32,
         text="色身元素: " + ("C1–C15 派生" if layout_info["cards"] else "—"), color="#99f6e4", size=9.5)
    proto = ui.get("protocols") if isinstance(ui.get("protocols"), dict) else {}
    pbodies = proto.get("bodies") if isinstance(proto.get("bodies"), dict) else {}
    names = ["designer", "validator", "compiler", "renderer", "dashboard", "log", "dynamic_graph", "test_runner"]
    cw = 108.0
    start_x = x + 18.0
    for i, name in enumerate(names):
        px = start_x + (i % 4) * (cw + 8)
        py = y + h + 10 + (i // 4) * 52
        prof = visual_profile({"id": f"protocol.{name}", "fn": f"protocol.{name}", "role": name, "ui": {"title": name}})
        st = pbodies.get(name) if isinstance(pbodies.get(name), dict) else {}
        metric = st.get("checks", st.get("compiles", st.get("frames", st.get("total", st.get("snapshots", "—")))))
        points = _shape_points(prof["shape"], px, py, cw, 42)
        if points:
            _add(prims, f"protocol:{name}", type="polygon", layer="overlay", points=points, fill=prof["fill"],
                 stroke=prof["border"], width=1.4, content=name, tag=f"protocol:{name}", visual_class=prof["class"], x=px, y=py, w=cw, h=42)
        else:
            _add(prims, f"protocol:{name}", type="roundrect", layer="overlay", x=px, y=py, w=cw, h=42, radius=8,
                 fill=prof["fill"], stroke=prof["border"], width=1.4, content=name, tag=f"protocol:{name}", visual_class=prof["class"])
        _add(prims, f"protocol:{name}:t", type="text", layer="overlay", x=px + 7, y=py + 7,
             text=f"{prof['glyph']} {name}"[:14], color=prof["accent"], size=11, weight="700")
        _add(prims, f"protocol:{name}:m", type="text", layer="overlay", x=px + 7, y=py + 23,
             text=f"{metric if metric is not None else '—'}", color="#cbd5e1", size=9.5)


def _build_links(prims: dict[str, dict[str, Any]], layout_info: dict[str, Any], cfg: dict[str, Any],
                 runtime: dict[str, Any], schemas: list[str], streams: dict[str, dict[str, Any]]) -> None:
    cards = layout_info["cards"]
    producers: dict[str, list[tuple[str, int]]] = {}
    # 事件种类来自配置 events：同一流配置不同事件 kind 时，粒子/标记形状随 kind 改变。
    event_kinds: dict[str, list[str]] = {}
    for ev in _as_list(cfg.get("events")):
        if isinstance(ev, dict):
            kind = str(ev.get("kind") or ev.get("name") or "")
            targets = ev.get("streams") if isinstance(ev.get("streams"), list) else []
            for st in targets:
                event_kinds.setdefault(str(st), []).append(kind)
        elif isinstance(ev, str):
            event_kinds.setdefault(ev, []).append(ev)
    for bid, lay in cards.items():
        for idx, port in enumerate(lay.get("out_ports") or []):
            producers.setdefault(port["stream"], []).append((bid, idx))
    counters = runtime.get("counters") if isinstance(runtime.get("counters"), dict) else {}
    outputs = runtime.get("outputs") if isinstance(runtime.get("outputs"), list) else []
    for dst_bid, lay in cards.items():
        for j, inport in enumerate(lay.get("in_ports") or []):
            stream = inport["stream"]
            sc = streams.get(stream) or {}
            schema = inport.get("schema") or sc.get("schema") or stream
            color = schema_color(schema, schemas)
            sem = str(sc.get("payloadSemantics") or "snapshot")
            dash = sem_dash(sem)
            kinds = event_kinds.get(stream) or []
            kind = kinds[0] if kinds else stream
            shape = event_shape(kind, schema)
            for src_bid, i in producers.get(stream, []):
                if src_bid == dst_bid:
                    continue
                src_lay = cards.get(src_bid)
                if not src_lay or not src_lay.get("out_ports"):
                    continue
                outport = src_lay["out_ports"][i]
                x1, y1 = outport["x"], outport["y"]
                x2, y2 = inport["x"], inport["y"]
                dx = max(70.0, abs(x2 - x1) * 0.45)
                ctrs = counters.get(src_bid) if isinstance(counters.get(src_bid), dict) else {}
                flow = int(ctrs.get("out", 0) or 0)
                if not flow:
                    dctr = counters.get(dst_bid) if isinstance(counters.get(dst_bid), dict) else {}
                    flow = int(dctr.get("in", 0) or 0)
                dan = (runtime.get("_anomalies") or {}).get(dst_bid) if isinstance(runtime.get("_anomalies"), dict) else None
                if isinstance(dan, list) and any(isinstance(a, dict) and a.get("code") == "stream_disconnect" for a in dan):
                    color = "#ef4444"; flow = max(flow, 1)
                react = (visual_profile(src_lay["body"]).get("props") or {}).get("reactivity")
                reactivity = int(react.get("score", 1) or 1) if isinstance(react, dict) else 1
                lid = f"link:{stream}:{src_bid}:{i}->{dst_bid}:{j}"
                _add(prims, lid, type="bezier", layer="links", x1=x1, y1=y1, x2=x2, y2=y2,
                     cx1=x1 + dx, cy1=y1, cx2=x2 - dx, cy2=y2, color=color, width=1.6 + min(4.0, flow / 4.0),
                     dash=dash, opacity=0.92, content=f"{stream} [{sem}]", body_id=dst_bid,
                     src_body=src_bid, dst_body=dst_bid, stream=stream, schema=schema,
                     particles=link_particles(flow, reactivity, shape, color, kind),
                     label=f"{stream} · {kind} · {sem} · {shape}")
                _add(prims, f"{lid}:lbl", type="text", layer="links", x=(x1 + x2) / 2 - 30, y=(y1 + y2) / 2 - 18,
                     text=f"{stream} · {kind} · {shape} · {sem}", color=color, size=8.5, opacity=0.9)
                if any(str(o.get("subject") or "") == src_bid for o in outputs if isinstance(o, dict)):
                    _add(prims, f"{lid}:pulse", type="circle", layer="overlay", x=(x1 + x2) / 2, y=(y1 + y2) / 2, r=4, color=color, opacity=0.9)
    ext = cfg.get("external_producers") if isinstance(cfg.get("external_producers"), dict) else {}
    cards_vals = list(cards.values())
    minx_all = min([v["x"] for v in cards_vals] or [300.0])
    for name, _desc in ext.items():
        for dst_bid, lay in cards.items():
            for j, inport in enumerate(lay.get("in_ports") or []):
                if inport["stream"] != name:
                    continue
                x2, y2 = inport["x"], inport["y"]
                x1 = minx_all - 230.0
                sc = streams.get(name) or {}
                schema = inport.get("schema") or sc.get("schema") or name
                color = schema_color(schema, schemas)
                kinds = event_kinds.get(name) or []
                kind = kinds[0] if kinds else name
                shape = event_shape(kind, schema)
                flow = sum(1 for o in outputs if isinstance(o, dict) and str(o.get("stream") or "") == name)
                _add(prims, f"source:{name}->{dst_bid}:{j}", type="bezier", layer="links", x1=x1, y1=y2,
                     x2=x2, y2=y2, cx1=x1 + 80, cy1=y2, cx2=x2 - 80, cy2=y2, color=color,
                     width=1.6 + min(4.0, flow / 4.0), dash=sem_dash(sc.get("payloadSemantics")), opacity=0.9,
                     content=f"行情源 {name}", particles=link_particles(flow, 1, shape, color, kind))
                _add(prims, f"source:{name}:badge", type="polygon", layer="overlay",
                     points=[[x1 - 56, y2 - 17], [x1 + 8, y2 - 17], [x1 + 22, y2], [x1 + 8, y2 + 17], [x1 - 56, y2 + 17]],
                     fill="#0c2f20", stroke="#22c55e", width=1.4)
                _add(prims, f"source:{name}:text", type="text", layer="overlay", x=x1 - 46, y=y2 - 5,
                     text=f"▲ 行情源 {name}"[:14], color="#86efac", size=9)


def build_primitives(cfg: dict[str, Any], runtime: dict[str, Any] | None = None,
                     problems: list[str] | None = None, ui: dict[str, Any] | None = None) -> dict[str, dict[str, Any]]:
    runtime = runtime if isinstance(runtime, dict) else {}
    problems = [str(p) for p in (problems or [])]
    ui = ui if isinstance(ui, dict) else {}
    cfg = cfg if isinstance(cfg, dict) else {}
    runtime = {**runtime, "_anomalies": ui.get("anomalies") if isinstance(ui.get("anomalies"), dict) else {}}
    prims: dict[str, dict[str, Any]] = {}
    schemas = _schema_list(cfg)
    streams = _stream_map(cfg)
    layout_info = _layout_top(cfg, problems)
    selected = ui.get("selected")
    _add(prims, "bg:canvas", type="rect", layer="background", x=-1600, y=-1200, w=8000, h=6000,
         color="#070b16", content="无穷画布 · 世界坐标")
    _add(prims, "bg:note", type="text", layer="background", x=layout_info["bubble"]["x"], y=layout_info["bubble"]["y"] - 110,
         text="无穷画布（元统一体 ui）· 视口只改变窗口，不改变世界坐标数据", color="#475569", size=11)
    _build_boundary(prims, layout_info, cfg, ui, runtime)
    for bid, lay in layout_info["cards"].items():
        _build_card(prims, bid, lay, cfg, runtime, selected, schemas, streams, mini=not lay.get("top", False))
    _build_links(prims, layout_info, cfg, runtime, schemas, streams)
    prims.update(structure_primitives(ui, layout_info))
    # 完整图例由同一 ui.legend 载荷在 DOM 侧栏渲染；画布不重复绘制会遮挡/被裁切的长图例。
    return prims


def diff_primitives(prev: dict[str, dict[str, Any]], nxt: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for pid in sorted(set(prev) - set(nxt)):
        ops.append({"op": "remove", "id": pid})
    for pid in sorted(nxt):
        if pid not in prev:
            ops.append({"op": "add", "id": pid, "primitive": nxt[pid]})
            continue
        a, b = prev[pid], nxt[pid]
        if a == b:
            continue
        changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
        if changed <= {"x", "y"}:
            ops.append({"op": "move", "id": pid, "x": b.get("x", 0), "y": b.get("y", 0)})
        else:
            ops.append({"op": "update", "id": pid, "primitive": b})
    return ops


def initial_meta_state() -> dict[str, Any]:
    return {"config_library": {}, "index": [], "history": [], "render_state": {}, "frame_no": 0,
            "runtime": {}, "problems": [], "ui": {}}


def _frame_payload(st: dict[str, Any], ops: list[dict[str, Any]], revision: Any) -> dict[str, Any]:
    return {"ops": ops, "frame_no": st.get("frame_no", 0), "revision": revision,
            "incremental": True, "ui": copy.deepcopy(st.get("ui") or {})}


def meta_fn(state: dict[str, Any] | None, events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """元统一体 fn：1 更新配置库 2 解释配置生成增量渲染帧 3 生成统一体索引。纯函数。"""
    st = copy.deepcopy(state if isinstance(state, dict) and state else initial_meta_state())
    outputs: list[dict[str, Any]] = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        kind = ev.get("kind")
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if kind in ("ConfigChanged", "RuntimeEvent", "UIChanged"):
            if kind == "ConfigChanged":
                cfg_in = payload.get("config") if isinstance(payload.get("config"), dict) else {}
                st["config_library"] = copy.deepcopy(cfg_in)
                if isinstance(payload.get("ui"), dict):
                    st["ui"] = copy.deepcopy(payload["ui"])
                if isinstance(payload.get("runtime"), dict):
                    st["runtime"] = copy.deepcopy(payload["runtime"])
                if "problems" in payload:
                    st["problems"] = list(payload.get("problems") or [])
            elif kind == "RuntimeEvent":
                if isinstance(payload.get("runtime"), dict):
                    st["runtime"] = copy.deepcopy(payload["runtime"])
                if "problems" in payload:
                    st["problems"] = list(payload.get("problems") or [])
                if isinstance(payload.get("ui"), dict):
                    st["ui"] = copy.deepcopy(payload["ui"])
            else:
                if isinstance(payload.get("ui"), dict):
                    st["ui"] = copy.deepcopy(payload["ui"])
                if isinstance(payload.get("config"), dict):
                    st["config_library"] = copy.deepcopy(payload["config"])
            cfg = st.get("config_library") or {}
            runtime = st.get("runtime") or {}
            problems = st.get("problems") or []
            old_prims = st.get("render_state") or {}
            new_prims = build_primitives(cfg, runtime, problems, st.get("ui") or {})
            ops = diff_primitives(old_prims, new_prims)
            st["render_state"] = new_prims
            ids = [str(b.get("id")) for b in _all_bodies(_as_list(cfg.get("bodies")))]
            if kind == "ConfigChanged":
                st["index"] = ids
                st["history"] = (list(st.get("history") or []) + [{"change_id": payload.get("change_id"),
                                                                    "frame_no": int(st.get("frame_no", 0)) + 1,
                                                                    "bodies": ids}])[-32:]
            st["frame_no"] = int(st.get("frame_no", 0)) + 1
            outputs.append({"kind": "RenderFrameEvent",
                            "payload": _frame_payload(st, ops, payload.get("change_id") or ("runtime" if kind == "RuntimeEvent" else "ui"))})
            if kind == "ConfigChanged":
                outputs.append({"kind": "BodyGenerationEvent", "payload": {"bodies": ids, "frame_no": st["frame_no"]}})
    return st, outputs
