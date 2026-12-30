"""UI 视觉语法常量与纯函数（配置 → 轮廓/色板/图案/布局；不使用 hash 或业务名称）。"""
from __future__ import annotations

from typing import Any

# ------------------------------------------------------------------ 固定视觉语法表
# 轮廓/色板按对象角色区分；不是 hash，新增对象只需增加配置字段或落入已有类别。
PROFILES: dict[str, dict[str, Any]] = {
    "source": {"label": "纯源", "shape": "source_arrow", "glyph": "▲", "fill": "#0c2f20", "border": "#22c55e", "accent": "#86efac", "pattern": "waves", "state_layout": "cursor"},
    "sink": {"label": "纯汇", "shape": "sink_funnel", "glyph": "▼", "fill": "#3a220e", "border": "#f97316", "accent": "#fdba74", "pattern": "dots", "state_layout": "phases"},
    "operator": {"label": "纯算子", "shape": "operator_hex", "glyph": "◇", "fill": "#0b2a3b", "border": "#22d3ee", "accent": "#67e8f9", "pattern": "diagonal", "state_layout": "window"},
    "pool": {"label": "纯池", "shape": "pool_cylinder", "glyph": "▤", "fill": "#2b1748", "border": "#a855f7", "accent": "#d8b4fe", "pattern": "bars", "state_layout": "memory"},
    "timer": {"label": "定时统一体", "shape": "timer_octagon", "glyph": "◷", "fill": "#3a2d08", "border": "#eab308", "accent": "#fde047", "pattern": "ticks", "state_layout": "timer"},
    "stateful": {"label": "有状态统一体", "shape": "state_memory", "glyph": "▣", "fill": "#0b3431", "border": "#14b8a6", "accent": "#5eead4", "pattern": "cells", "state_layout": "memory"},
    "composite": {"label": "复合统一体", "shape": "composite_folder", "glyph": "▥", "fill": "#111f47", "border": "#3b82f6", "accent": "#93c5fd", "pattern": "grid", "state_layout": "children"},
    "delay": {"label": "延迟统一体", "shape": "delay_hourglass", "glyph": "⧗", "fill": "#3a2507", "border": "#f59e0b", "accent": "#fcd34d", "pattern": "hourglass", "state_layout": "timer"},
    "view": {"label": "视图/看板", "shape": "view_monitor", "glyph": "◉", "fill": "#3a1130", "border": "#ec4899", "accent": "#f9a8d4", "pattern": "scan", "state_layout": "view"},
    "validator": {"label": "协议校验器", "shape": "shield", "glyph": "✓", "fill": "#3a1114", "border": "#ef4444", "accent": "#fca5a5", "pattern": "checks", "state_layout": "validator"},
    "compiler": {"label": "编译器", "shape": "gear", "glyph": "⚙", "fill": "#1e1b4b", "border": "#818cf8", "accent": "#c7d2fe", "pattern": "gear", "state_layout": "compiler"},
    "renderer": {"label": "渲染器", "shape": "palette", "glyph": "✎", "fill": "#3b1540", "border": "#d946ef", "accent": "#f0abfc", "pattern": "brush", "state_layout": "renderer"},
    "test_runner": {"label": "测试统一体", "shape": "flask", "glyph": "⚗", "fill": "#0f3320", "border": "#34d399", "accent": "#6ee7b7", "pattern": "checks", "state_layout": "test"},
    "log": {"label": "日志统一体", "shape": "scroll", "glyph": "≡", "fill": "#1f2937", "border": "#9ca3af", "accent": "#e5e7eb", "pattern": "lines", "state_layout": "log"},
    "designer": {"label": "设计器", "shape": "pencil", "glyph": "✏", "fill": "#102a43", "border": "#60a5fa", "accent": "#bfdbfe", "pattern": "grid", "state_layout": "designer"},
    "dashboard": {"label": "看板统一体", "shape": "radar", "glyph": "◈", "fill": "#2d1b3d", "border": "#c084fc", "accent": "#e9d5ff", "pattern": "scan", "state_layout": "view"},
    "dynamic_graph": {"label": "动态图统一体", "shape": "graph", "glyph": "✦", "fill": "#0f2f3f", "border": "#2dd4bf", "accent": "#99f6e4", "pattern": "nodes", "state_layout": "view"},
    "generic": {"label": "统一体", "shape": "round_rect", "glyph": "●", "fill": "#1e293b", "border": "#94a3b8", "accent": "#cbd5e1", "pattern": "dots", "state_layout": "generic"},
}

SCHEMA_COLORS: dict[str, str] = {
    "Bar": "#3b82f6", "Factor": "#22d3ee", "Feature": "#a78bfa", "Signal": "#fb923c",
    "Order": "#ef4444", "Fill": "#22c55e", "Time": "#94a3b8", "Sample": "#60a5fa",
    "Out": "#f472b6", "Tick": "#facc15", "Risk": "#f87171", "RenderFrameEvent": "#2dd4bf",
}
FALLBACK_SCHEMA_COLORS = ["#60a5fa", "#34d399", "#f472b6", "#fbbf24", "#c084fc", "#22d3ee", "#fb7185", "#a3e635"]
EVENT_SHAPES: dict[str, str] = {
    "order": "square", "risk": "diamond", "tick": "diamond", "time": "diamond",
    "sample": "circle", "bar": "circle", "factor": "triangle", "signal": "triangle",
    "feature": "hex", "fill": "ring", "render": "diamond", "config": "hex",
}
EVENT_SHAPE_LABELS = {"circle": "圆", "square": "方", "diamond": "菱", "triangle": "三角", "hex": "六边", "ring": "环", "dot": "点"}
PORT_FAMILY_LABELS = {
    "A": "A 输入", "B": "B 输出", "C": "C 状态", "D": "D 定时", "E": "E 控制",
    "F": "F 观测", "G": "G 命令", "H": "H 迁移", "I": "I 跨进程",
}
PORT_MARKERS = {"A": "circle", "B": "triangle", "C": "square", "D": "diamond",
                "E": "hex", "F": "eye", "G": "chevron", "H": "double_square", "I": "cross"}
SEM_DASH = {"snapshot": "solid", "delta": "dot", "command": "dash", "bypass": "fine_dot"}
SEM_LABELS = {"snapshot": "实线 snapshot", "delta": "点线 delta", "command": "虚线 command", "bypass": "细点线 bypass"}
BP_STYLE = {"block": "solid", "alert": "dot", "drop": "double"}
FN_KEYWORDS: list[tuple[str, str, str, str, str]] = [
    ("risk", "风控", "chevron", "#f87171", "R"),
    ("guard", "守卫", "diagonal", "#f59e0b", "G"),
    ("factor", "因子", "dots", "#c084fc", "F"),
    ("align", "对齐", "grid", "#38bdf8", "A"),
    ("sample", "采样", "waves", "#60a5fa", "S"),
    ("window", "窗口", "bars", "#22d3ee", "W"),
    ("delay", "延迟", "hourglass", "#fbbf24", "D"),
    ("signal", "信号", "chevron", "#fb923c", "Σ"),
    ("order", "执行", "zigzag", "#f87171", "O"),
    ("portfolio", "组合", "grid", "#34d399", "P"),
    ("source", "源", "waves", "#22c55e", "▲"),
    ("sink", "汇", "dots", "#f97316", "▼"),
    ("pool", "池", "bars", "#a855f7", "▤"),
    ("view", "视图", "scan", "#ec4899", "◉"),
    ("dashboard", "看板", "scan", "#c084fc", "◈"),
    ("valid", "校验", "checks", "#ef4444", "✓"),
    ("compil", "编译", "gear", "#818cf8", "⚙"),
    ("render", "渲染", "brush", "#d946ef", "✎"),
    ("test", "测试", "checks", "#34d399", "⚗"),
    ("log", "日志", "lines", "#9ca3af", "≡"),
    ("design", "设计", "grid", "#60a5fa", "✏"),
    ("graph", "图", "nodes", "#2dd4bf", "✦"),
]


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _nonempty(value: Any) -> bool:
    return value not in (None, "", [], {})


def _all_bodies(nodes: list[Any]):
    for b in nodes or []:
        if isinstance(b, dict):
            yield b
            yield from _all_bodies(b.get("children") or [])


def normalize_schema(name: str) -> str:
    raw = str(name or "").strip()
    if not raw:
        return "unknown"
    for key in SCHEMA_COLORS:
        if raw.lower() == key.lower() or raw.lower().endswith(key.lower()):
            return key
    for token in ("order", "factor", "feature", "signal", "fill", "time", "sample", "bar", "risk", "tick", "render"):
        if token in raw.lower():
            return {"order": "Order", "factor": "Factor", "feature": "Feature", "signal": "Signal",
                    "fill": "Fill", "time": "Time", "sample": "Sample", "bar": "Bar",
                    "risk": "Risk", "tick": "Tick", "render": "RenderFrameEvent"}[token]
    return raw


def schema_color(schema: str, schemas: list[str] | None = None) -> str:
    key = normalize_schema(schema)
    if key in SCHEMA_COLORS:
        return SCHEMA_COLORS[key]
    ordered = sorted({normalize_schema(s) for s in (schemas or []) if s})
    idx = ordered.index(key) if key in ordered else (len(ordered) if ordered else 0)
    return FALLBACK_SCHEMA_COLORS[idx % len(FALLBACK_SCHEMA_COLORS)]


def event_shape(kind: str, schema: str = "") -> str:
    raw = f"{kind} {schema}".lower()
    for token, shape in EVENT_SHAPES.items():
        if token in raw:
            return shape
    return "dot"


def port_family(direction: str, stream: dict[str, Any] | None = None, body: dict[str, Any] | None = None) -> str:
    stream = stream if isinstance(stream, dict) else {}
    explicit = stream.get("port_family") or stream.get("family")
    if isinstance(explicit, str) and explicit[:1].upper() in PORT_FAMILY_LABELS:
        return explicit[:1].upper()
    if direction == "produce":
        return "B"
    return "A"


def sem_dash(value: str | None) -> str:
    raw = str(value or "snapshot").lower()
    if raw in SEM_DASH:
        return SEM_DASH[raw]
    if "delta" in raw:
        return "dot"
    if "command" in raw or "control" in raw:
        return "dash"
    if "bypass" in raw or "observe" in raw or "side" in raw:
        return "fine_dot"
    return "solid"


def fn_style(fn: Any) -> dict[str, str]:
    raw = str(fn or "").lower()
    if isinstance(fn, dict):
        raw = str(fn.get("name") or fn.get("kind") or fn)
    for key, label, pattern, accent, glyph in FN_KEYWORDS:
        if key in raw:
            return {"label": label, "pattern": pattern, "accent": accent, "glyph": glyph, "key": key}
    return {"label": "函数", "pattern": "dots", "accent": "#94a3b8", "glyph": "ƒ", "key": "generic"}


def _derive_props(body: dict[str, Any]) -> dict[str, Any]:
    """8 字段配置 → 视觉所需性质（纯函数；与结界性质同源规则，不依赖 seal 规则层）。"""
    body = body if isinstance(body, dict) else {}
    subs = [x for x in (body.get("subscribe") or []) if isinstance(x, dict)]
    prods = [x for x in (body.get("produce") or []) if isinstance(x, dict)]
    timers = [x for x in (body.get("timer") or []) if isinstance(x, dict)]
    kids = [x for x in (body.get("children") or []) if isinstance(x, dict)]
    valence = len(subs) + len(prods)
    delta = len(prods) - len(subs)
    direction = "source" if delta > 0 else ("sink" if delta < 0 else "neutral")
    memory = _nonempty(body.get("state"))
    initiative = len(timers) > 0

    def depth(nodes):
        return 1 + max((depth(k.get("children") or []) for k in nodes if isinstance(k, dict)), default=-1) if nodes else 0
    complexity = depth(kids)
    total = 1 + sum(1 for _ in _all_bodies(kids))
    cohesion = round((total - 1) / total, 4) if total > 1 else 0.0
    fields = ("id", "state", "fn", "subscribe", "produce", "timer", "children", "ui")
    filled = sum(1 for k in fields if k in body and body.get(k) is not None)
    saturation = filled / len(fields)
    fn = body.get("fn")
    if isinstance(fn, dict):
        handlers = fn.get("handlers") if isinstance(fn.get("handlers"), list) else []
        ops = sum(len(h.get("do") or []) for h in handlers if isinstance(h, dict))
        reactivity = max(1, ops)
    else:
        reactivity = max(1, len(str(fn or "")) // 8)
    inert = valence == 0 and not initiative and not kids
    stability = saturation == 1.0 and not inert
    if inert:
        role = "惰性"
    elif complexity > 0 and cohesion > 0:
        role = "复合"
    elif memory and initiative and valence >= 2:
        role = "纯池"
    elif not memory and initiative and direction == "source" and valence == 1:
        role = "纯源"
    elif not memory and not initiative and direction == "sink" and valence == 1:
        role = "纯汇"
    elif not memory and not initiative and complexity == 0 and valence == 2:
        role = "纯算子"
    else:
        role = "通用"
    period = ("K", "L", "M", "N")[min(complexity, 3)]
    return {"role": role, "valence": valence, "direction": direction,
            "direction_label": {"source": "源倾向", "sink": "汇倾向", "neutral": "中性和"}[direction],
            "memory": memory, "initiative": initiative, "complexity": complexity,
            "cohesion": cohesion, "saturation": saturation, "stability": stability,
            "reactivity": {"score": reactivity, "level": "high" if reactivity >= 4 else ("mid" if reactivity >= 2 else "low")},
            "inert": inert, "bond_type": "无键" if inert else ("共价键" if subs and prods else "单向外键"),
            "form": f"F{filled:02d}", "form_label": f"{filled}/8 字段",
            "period": period, "layer": period, "family": len(prods),
            "ports": {"in": len(subs), "out": len(prods)},
            "problems": ([f"8 字段饱和不足: {filled}/8"] if not stability else []) + (["惰性形态非法"] if inert else [])}

def visual_profile(body: dict[str, Any]) -> dict[str, Any]:
    """纯函数：8 字段配置 → 视觉类别（轮廓/色板/徽标/内部布局）。"""
    body = body if isinstance(body, dict) else {}
    ui = body.get("ui") if isinstance(body.get("ui"), dict) else {}
    props = _derive_props(body)
    fn = body.get("fn")
    raw = f"{fn or ''} {body.get('category') or ''} {body.get('role') or ''} {ui.get('role') or ''}".lower()
    explicit = ui.get("visual_class") or body.get("visual_class")
    mods = body.get("modules") if isinstance(body.get("modules"), dict) else {}
    cls = None
    if isinstance(explicit, str) and explicit in PROFILES:
        cls = explicit
    if cls is None:
        for key, val in (("dynamic_graph", "dynamic_graph"), ("dashboard", "dashboard"), ("validator", "validator"),
                         ("compiler", "compiler"), ("renderer", "renderer"), ("test_runner", "test_runner"),
                         ("log", "log"), ("designer", "designer")):
            if key in raw:
                cls = val
                break
    if cls is None and any(k in raw for k in ("delay", "hourglass")):
        cls = "delay"
    if cls is None:
        for key, val in (("timer", "timer"), ("composite", "composite"), ("stateful", "stateful"), ("pool", "pool")):
            if key in raw:
                cls = val
                break
    if cls is None and ("view" in raw or "terminal" in raw or "dashboard" in raw):
        cls = "view"
    if cls is None:
        role = str(props.get("role") or "")
        if "复合" in role or (body.get("children") and "纯" not in role):
            cls = "composite" if _as_list(body.get("children")) else None
        if cls is None:
            if "纯源" in role or (props.get("direction") == "source" and not props.get("memory") and not _as_list(body.get("children"))):
                cls = "source"
            elif "纯汇" in role or (props.get("direction") == "sink" and not props.get("memory") and not _as_list(body.get("children"))):
                cls = "sink"
            elif "纯池" in role:
                cls = "pool"
            elif props.get("memory") and props.get("initiative"):
                cls = "pool"
            elif props.get("initiative") and not props.get("memory"):
                cls = "timer"
            elif props.get("memory"):
                cls = "stateful"
            elif "纯算子" in role:
                cls = "operator"
    if cls is None:
        cls = "generic"
    prof = dict(PROFILES[cls])
    prof["class"] = cls
    prof["fn_style"] = fn_style(fn)
    prof["role"] = str(props.get("role") or prof["label"])
    prof["props"] = {k: props.get(k) for k in ("valence", "direction", "direction_label", "memory", "initiative",
                                                "complexity", "stability", "reactivity", "inert", "period", "form")}
    prof["container_pure"] = bool(isinstance(body.get("container"), dict) and body["container"].get("pure"))
    return prof



def _card_height(body: dict[str, Any], unfolded_children: int = 0) -> float:
    rows = max(1, max(len(_as_list(body.get("subscribe"))), len(_as_list(body.get("produce")))))
    h = 46 + 18 + rows * 24 + 30 + 14 + 66 + 18 + 22 + 20 + 22 + 26 + functions_extra_height(body)
    if unfolded_children:
        h += 34 + 54 * unfolded_children
    return float(h)


def _overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], gap: float = 46.0) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return not (ax + aw + gap <= bx or bx + bw + gap <= ax or ay + ah + gap <= by or by + bh + gap <= ay)


def _layout_top(cfg: dict[str, Any], problems: list[str]) -> dict[str, Any]:
    """顶层布局：配置位置优先，重叠时确定性右移；被拦对象移到汽泡外。"""
    bodies = [b for b in _as_list(cfg.get("bodies")) if isinstance(b, dict)]
    visible = []
    for b in bodies:
        mods = b.get("modules") if isinstance(b.get("modules"), dict) else {}
        if mods.get("ui") is False or mods.get("view") is False:
            continue
        visible.append(b)
    blocked_text: dict[str, str] = {}
    for p in problems:
        for b in visible:
            bid = str(b.get("id") or "")
            if bid and bid in str(p):
                blocked_text.setdefault(bid, str(p))
    # 编译错误（如 PRG-002 @ params.limit）未必带 body id：无法定位具体统一体时，被拦候选全部标红，不静默假装通过。
    if problems and not blocked_text:
        for b in visible:
            bid = str(b.get("id") or "")
            if bid:
                blocked_text[bid] = str(problems[0])
    layout: dict[str, dict[str, Any]] = {}
    placed: list[tuple[float, float, float, float]] = []
    for i, b in enumerate(visible):
        bid = str(b.get("id") or f"anon{i}")
        kids = [k for k in _as_list(b.get("children")) if isinstance(k, dict)]
        ui = b.get("ui") if isinstance(b.get("ui"), dict) else {}
        folded = bool(ui.get("folded"))
        unfolded = 0 if folded else len(kids)
        w = 304.0
        h = _card_height(b, unfolded)
        pos = b.get("pos") if isinstance(b.get("pos"), dict) else {}
        x = float(pos.get("x", 80 + i * 360))
        y = float(pos.get("y", 90 + (i % 2) * 420))
        guard = 0
        while any(_overlap((x, y, w, h), p) for p in placed) and guard < 40:
            x += w + 70
            guard += 1
        placed.append((x, y, w, h))
        layout[bid] = {"body": b, "x": x, "y": y, "w": w, "h": h, "blocked": bid in blocked_text,
                       "problem": blocked_text.get(bid, ""), "children_open": unfolded, "top": True,
                       "profile": visual_profile(b)}
    valid = [v for v in layout.values() if not v["blocked"]]
    if valid:
        minx = min(v["x"] for v in valid); miny = min(v["y"] for v in valid)
        maxx = max(v["x"] + v["w"] for v in valid); maxy = max(v["y"] + v["h"] for v in valid)
    else:
        minx, miny, maxx, maxy = 300.0, 180.0, 680.0, 560.0
    bubble = {"x": minx - 190.0, "y": miny - 145.0, "w": (maxx - minx) + 380.0, "h": (maxy - miny) + 290.0}
    for i, (bid, v) in enumerate(layout.items()):
        if v["blocked"]:
            v["x"] = bubble["x"] - 304.0 - 48.0
            v["y"] = bubble["y"] + 30.0 + i * (v["h"] + 60.0)
    for bid, v in list(layout.items()):
        b = v["body"]
        kids = [k for k in _as_list(b.get("children")) if isinstance(k, dict)]
        if not kids or v["blocked"]:
            continue
        child_y = v["y"] + (v["h"] - (34 + 54 * len(kids) if v["children_open"] else 0)) + 30
        if v["children_open"]:
            for ci, child in enumerate(kids):
                cid = str(child.get("id") or f"{bid}.child.{ci}")
                layout[cid] = {"body": child, "x": v["x"] + 12.0, "y": child_y + ci * 54.0,
                               "w": v["w"] - 24.0, "h": 46.0, "blocked": False, "problem": "",
                               "children_open": 0, "top": False, "parent": bid,
                               "profile": visual_profile(child)}
    return {"cards": layout, "bubble": bubble, "valid": valid}


def _shape_points(shape: str, x: float, y: float, w: float, h: float) -> list[list[float]]:
    if shape == "operator_hex":
        c = 20.0
        return [[x + c, y], [x + w - c, y], [x + w, y + c], [x + w, y + h - c], [x + w - c, y + h], [x + c, y + h], [x, y + h - c], [x, y + c]]
    if shape == "source_arrow":
        return [[x, y + 10], [x + w - 34, y + 10], [x + w, y + h / 2], [x + w - 34, y + h - 10], [x, y + h - 10]]
    if shape == "sink_funnel":
        return [[x, y], [x + w, y + 8], [x + w * 0.78, y + h * 0.62], [x + w * 0.64, y + h], [x + w * 0.36, y + h], [x + w * 0.22, y + h * 0.62], [x, y + 8]]
    if shape == "timer_octagon":
        c = 18.0
        return [[x + c, y], [x + w - c, y], [x + w, y + c], [x + w, y + h - c], [x + w - c, y + h], [x + c, y + h], [x, y + h - c], [x, y + c]]
    if shape == "delay_hourglass":
        return [[x, y], [x + w, y], [x + w - 44, y + h / 2], [x + w, y + h], [x, y + h], [x + 44, y + h / 2]]
    if shape == "view_monitor":
        return [[x, y], [x + w, y], [x + w, y + h - 30], [x + w * 0.66, y + h - 30], [x + w * 0.66, y + h - 10], [x + w * 0.8, y + h], [x + w * 0.2, y + h], [x + w * 0.34, y + h - 10], [x + w * 0.34, y + h - 30], [x, y + h - 30]]
    if shape == "shield":
        return [[x, y], [x + w, y], [x + w, y + h * 0.68], [x + w / 2, y + h], [x, y + h * 0.68]]
    if shape == "gear":
        pts = []
        import math
        cx, cy = x + w / 2, y + h / 2
        rx, ry = w / 2, h / 2
        for i in range(16):
            ang = math.pi * 2 * i / 16
            k = 1.0 if i % 2 == 0 else 0.86
            pts.append([cx + math.cos(ang) * rx * k, cy + math.sin(ang) * ry * k])
        return pts
    if shape == "palette":
        return [[x + 24, y], [x + w - 24, y], [x + w, y + 28], [x + w - 12, y + h - 22], [x + w * 0.7, y + h], [x + w * 0.3, y + h], [x + 12, y + h - 22], [x, y + 28]]
    if shape == "flask":
        return [[x + w * 0.36, y], [x + w * 0.64, y], [x + w * 0.64, y + h * 0.28], [x + w * 0.88, y + h], [x + w * 0.12, y + h], [x + w * 0.36, y + h * 0.28]]
    if shape == "scroll":
        return [[x + 10, y], [x + w - 10, y], [x + w, y + 12], [x + w - 6, y + 20], [x + w, y + h - 12], [x + w - 10, y + h], [x + 10, y + h], [x, y + h - 12], [x + 6, y + 20], [x, y + 12]]
    if shape == "pencil":
        return [[x, y + h * 0.25], [x + w * 0.25, y], [x + w, y + h * 0.72], [x + w * 0.8, y + h], [x + w * 0.12, y + h * 0.42]]
    if shape in ("radar", "graph"):
        return [[x + w * 0.5, y], [x + w, y + h * 0.5], [x + w * 0.5, y + h], [x, y + h * 0.5]]
    return []




def link_particles(flow: int, reactivity: int, shape: str, color: str, kind: str) -> dict[str, Any]:
    """真实流量与反应性决定粒子数量/速度；无流量不画粒子。"""
    f = int(flow or 0)
    r = max(1, int(reactivity or 1))
    return {"shape": shape, "flow": f, "count": (0 if f <= 0 else min(5, 1 + f // 2)),
            "speed": round(0.16 + min(0.5, 0.05 * r), 3), "color": color, "kind": kind}


STRUCT_STYLE = {
    "group": ("#3b82f6", "#0f1f3d", "▣ 分组"),
    "layer": ("#2dd4bf", "#0b2a2a", "▤ 层"),
    "note": ("#eab308", "#3a2d08", "▦ 便签"),
    "function": ("#c084fc", "#2b1748", "λ 函数"),
    "event": ("#22d3ee", "#0b2a3b", "◇ 事件"),
    "stream": ("#60a5fa", "#111f47", "→ 流"),
}


def structure_primitives(ui: dict[str, Any], layout_info: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """右键新建的事件/流/函数/分组/层/便签 → 渲染帧图元（反映设计结构，不进入业务配置）。"""
    design = ui.get("design") if isinstance(ui.get("design"), dict) else {}
    items = _as_list(design.get("items"))
    bub = layout_info.get("bubble") or {"x": 0.0, "y": 0.0, "w": 400.0, "h": 300.0}
    out: dict[str, dict[str, Any]] = {}
    for i, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        kind, name = str(it.get("kind") or ""), str(it.get("name") or "")
        if not kind or not name:
            continue
        pos = it.get("pos") if isinstance(it.get("pos"), dict) else {}
        x = float(pos.get("x", bub["x"] + bub["w"] + 30 + (i % 2) * 190))
        y = float(pos.get("y", bub["y"] + 40 + (i // 2) * 74))
        stroke, fill, label = STRUCT_STYLE.get(kind, ("#94a3b8", "#1e293b", kind))
        pid = f"design:{kind}:{name}"
        if kind == "layer":
            out[pid] = {"id": pid, "type": "line", "layer": "background", "x1": x - 60, "y1": y + 16, "x2": x + 300, "y2": y + 16,
                        "color": stroke, "width": 2, "dash": "dash", "content": name, "tag": pid, "design_kind": kind,
                        "design_name": name, "x": x - 60, "y": y + 8, "w": 360, "h": 16, "design_art": True}
            out[pid + ":t"] = {"id": pid + ":t", "type": "text", "layer": "background", "x": x - 54, "y": y - 4,
                               "text": f"{label}: {name}", "color": stroke, "size": 10, "weight": "600"}
            continue
        if kind == "note":
            out[pid] = {"id": pid, "type": "roundrect", "layer": "overlay", "x": x, "y": y, "w": 150, "h": 58, "radius": 6,
                        "fill": fill, "stroke": stroke, "width": 1.4, "content": name, "tag": pid, "design_kind": kind,
                        "design_name": name, "design_art": True}
            out[pid + ":t"] = {"id": pid + ":t", "type": "text", "layer": "overlay", "x": x + 8, "y": y + 7,
                               "text": f"{label}: {name}"[:24], "color": stroke, "size": 10, "weight": "600"}
            out[pid + ":b"] = {"id": pid + ":b", "type": "text", "layer": "overlay", "x": x + 8, "y": y + 24,
                               "text": str(it.get("text") or "—")[:26], "color": "#e2e8f0", "size": 9.5}
            continue
        if kind == "group":
            w, h = 210.0, 86.0
            out[pid] = {"id": pid, "type": "roundrect", "layer": "overlay", "x": x, "y": y, "w": w, "h": h, "radius": 12,
                        "fill": fill, "stroke": stroke, "width": 1.4, "dash": "dash", "content": name, "tag": pid,
                        "design_kind": kind, "design_name": name, "design_art": True}
            out[pid + ":t"] = {"id": pid + ":t", "type": "text", "layer": "overlay", "x": x + 10, "y": y + 8,
                               "text": f"{label}: {name} · 成员 {len(_as_list(it.get('members')))}", "color": stroke, "size": 10, "weight": "600"}
            continue
        if kind == "function":
            w, h = 156.0, 52.0
            pts = _shape_points("operator_hex", x, y, w, h) or [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
            out[pid] = {"id": pid, "type": "polygon", "layer": "overlay", "points": pts, "fill": fill, "stroke": stroke,
                        "width": 1.4, "content": name, "tag": pid, "design_kind": kind, "design_name": name,
                        "design_art": True, "x": x, "y": y, "w": w, "h": h}
            out[pid + ":t"] = {"id": pid + ":t", "type": "text", "layer": "overlay", "x": x + 14, "y": y + 9,
                               "text": f"{label}: {name}"[:22], "color": stroke, "size": 10, "weight": "600"}
            out[pid + ":b"] = {"id": pid + ":b", "type": "text", "layer": "overlay", "x": x + 14, "y": y + 26,
                               "text": str(it.get("summary") or "声明式函数草稿")[:24], "color": "#cbd5e1", "size": 9}
            continue
        w, h = 132.0, 30.0
        out[pid] = {"id": pid, "type": "roundrect", "layer": "overlay", "x": x, "y": y, "w": w, "h": h, "radius": 8,
                    "fill": fill, "stroke": stroke, "width": 1.4, "content": name, "tag": pid, "design_kind": kind,
                    "design_name": name, "design_art": True}
        out[pid + ":t"] = {"id": pid + ":t", "type": "text", "layer": "overlay", "x": x + 8, "y": y + 7,
                           "text": f"{label}: {name}"[:20], "color": stroke, "size": 9.5, "weight": "600"}
    return out
# ------------------------------------------------------------------ 函数族 A/B/C/D 与 FunctionTracer 辅助
FAMILY_COLORS = {"A": "#38bdf8", "B": "#22c55e", "C": "#c084fc", "D": "#f59e0b", "?": "#94a3b8"}
FAMILY_LABELS = {"A": "A 逐元素", "B": "B 窗口增量", "C": "C 横截面", "D": "D 约束优化", "?": "未归类"}
FAMILY_KEYWORDS = {
    "A": ("zscore", "z_score", "ma(", "ma_", "winsor", "tanh", "drawdown", "clip", "log", "rank_pct"),
    "B": ("rolling", "ema", "vwap", "ewm", "welford", "delta", "cumsum", "window"),
    "C": ("cross_", "industry_neutral", "size_neutral", "neutralize", "cross_section", "group_rank", "peer"),
    "D": ("qp", "min_variance", "risk_parity", "cov_shrink", "constraint", "optimizer", "projection", "solver"),
}


def function_family(name: Any, explicit: Any = None) -> str:
    if isinstance(explicit, str) and explicit.strip().upper() in ("A", "B", "C", "D"):
        return explicit.strip().upper()
    low = str(name or "").strip().lower()
    for fam in ("D", "C", "B", "A"):
        if any(k in low for k in FAMILY_KEYWORDS[fam]):
            return fam
    return "?"


def normalize_functions(body: Any) -> list[dict[str, Any]]:
    if not isinstance(body, dict):
        return []
    ui = body.get("ui") if isinstance(body.get("ui"), dict) else {}
    raw = ui.get("functions") if isinstance(ui.get("functions"), list) else []
    out: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            name = item.strip(); row = {}
        elif isinstance(item, dict):
            name = str(item.get("name") or item.get("fn") or "").strip(); row = item
        else:
            continue
        if not name:
            continue
        fam = function_family(name, row.get("family"))
        out.append({"name": name, "family": fam, "color": FAMILY_COLORS[fam],
                    "label": f"{fam} {name}", "raw": row})
    return out


def functions_extra_height(body: Any) -> float:
    return 16.0 if normalize_functions(body) else 0.0


def function_tags_primitives(prims: dict[str, dict[str, Any]], base: str, body: Any,
                             x: float, y: float, w: float) -> bool:
    """在算段下方画函数族标签（颜色按 A/B/C/D，来自声明的 ui.functions，不伪造调用）。"""
    funcs = normalize_functions(body)
    if not funcs:
        return False
    cx = x + 12.0
    for i, f in enumerate(funcs[:6]):
        label = f["label"]
        tw = max(34.0, min(88.0, len(label) * 5.8 + 10.0))
        if cx + tw > x + w - 8:
            break
        prims[f"{base}:fntag:{i}"] = {"id": f"{base}:fntag:{i}", "type": "roundrect", "layer": "cards",
                                      "x": cx, "y": y, "w": tw, "h": 14, "radius": 4, "fill": "#0b1220",
                                      "stroke": f["color"], "width": 1.2, "content": label, "tag": f"fnfamily:{f['family']}", "body_id": body.get("id")}
        prims[f"{base}:fntag:{i}:t"] = {"id": f"{base}:fntag:{i}:t", "type": "text", "layer": "cards",
                                        "x": cx + 4, "y": y + 2, "text": label[:16], "color": f["color"], "size": 8.5}
        cx += tw + 4.0
    return True
