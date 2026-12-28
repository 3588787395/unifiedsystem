"""元统一体 ui · 画布可视布局与连线路由（纯函数）。

只负责几何：卡片/端口分层排布、正交走线、断点/断流标记、端口插口。
不读业务 state，不计算规则真值；真值全部由元统一体传入。
"""
from __future__ import annotations
import math
import colorsys

import hashlib
from typing import Any

from ..seal.properties import derive_properties

CARD_W = 280.0
CARD_H = 210.0
COL_STEP = 350.0
ROW_STEP = 360.0
X0 = 30.0
Y0 = 140.0
ROW_COUNT = 3
PORT_START = 54.0
PORT_ROW = 17.0
PORT_FONT = 9.0
SIX_CELL_W = 44.0


def _stream(item: Any) -> str:
    return item.get("stream", "?") if isinstance(item, dict) else str(item)


def _internal_edges(bodies: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    produced: dict[str, str] = {}
    for body in bodies:
        for item in body.get("produce") or []:
            produced.setdefault(_stream(item), str(body.get("id", "")))
    out: list[tuple[str, str, str]] = []
    for body in bodies:
        dst = str(body.get("id", ""))
        for item in body.get("subscribe") or []:
            s = _stream(item)
            src = produced.get(s)
            if src and src != dst:
                out.append((src, dst, s))
    return out


def graph_cycles(bodies: list[dict[str, Any]]) -> tuple[set[str], set[tuple[str, str]]]:
    """返回 (闭环节点集, 回边集)。只用于 R9 打断点与绕行高亮，不改任何规则真值。"""
    ids = [str(b.get("id", "")) for b in bodies]
    edges = _internal_edges(bodies)
    adj: dict[str, list[str]] = {i: [] for i in ids}
    for s, d, _ in edges:
        if s in adj and d in adj:
            adj[s].append(d)
    color: dict[str, int] = {i: 0 for i in ids}
    back: set[tuple[str, str]] = set()

    def dfs(u: str) -> None:
        color[u] = 1
        for v in sorted(set(adj.get(u, []))):
            if color.get(v, 0) == 0:
                dfs(v)
            elif color.get(v) == 1:
                back.add((u, v))
        color[u] = 2

    for i in sorted(ids):
        if color[i] == 0:
            dfs(i)
    cyc: set[str] = set()
    for s, d in back:
        cyc.update((s, d))
        # d 能回到 s 的路径都属同一闭环
        seen: set[str] = set()
        stack = [d]
        while stack:
            u = stack.pop()
            if u in seen:
                continue
            seen.add(u)
            if u == s:
                cyc.update(seen)
                break
            stack.extend(adj.get(u, []))
    # 闭环若含延迟打断体，则把「延迟体 -> 闭环后继」作为回边，
    # 让布局把它排到右侧/末端，反馈回路线从底部显式绕回入口（R9 可视化）。
    by_id = {str(b.get("id", "")): b for b in bodies}
    delay_nodes = {i for i in cyc if str(by_id.get(i, {}).get("category", "")).lower() == "delay" or "延迟" in str(by_id.get(i, {}).get("role", ""))}
    if delay_nodes:
        refined = {(s, d) for s, d, _ in edges if s in delay_nodes and d in cyc}
        if refined:
            back = refined
    return cyc, back


def breakpoint_nodes(bodies: list[dict[str, Any]], cycle_nodes: set[str]) -> set[str]:
    """闭环中的延迟打断点：优先取延迟角色，退化时取闭环内带 timer+state 的体。"""
    preferred = {
        str(b.get("id")) for b in bodies
        if str(b.get("id")) in cycle_nodes and (
            str(b.get("category", "")).lower() == "delay"
            or "延迟" in str(b.get("role", ""))
            or "delay" in str(b.get("id", "")).lower()
        )
    }
    if preferred:
        return preferred
    return {str(b.get("id")) for b in bodies if str(b.get("id")) in cycle_nodes and b.get("timer") and b.get("state")}


def layout_positions(bodies: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """按流拓扑稳定排序，再按列蛇形分格（3 行 × 最多 5 列），保证卡片不重叠。"""
    ids = [str(b.get("id", f"<{i}>")) for i, b in enumerate(bodies)]
    edges = _internal_edges(bodies)
    _, back = graph_cycles(bodies)
    dag = [(s, d) for s, d, _ in edges if (s, d) not in back]
    indeg = {i: 0 for i in ids}
    adj: dict[str, list[str]] = {i: [] for i in ids}
    for s, d in dag:
        if s in adj and d in indeg:
            adj[s].append(d)
            indeg[d] += 1
    layer = {i: 0 for i in ids}
    ready = sorted([i for i in ids if indeg[i] == 0], key=ids.index)
    order: list[str] = []
    while ready:
        u = ready.pop(0)
        order.append(u)
        for v in adj.get(u, []):
            layer[v] = max(layer[v], layer[u] + 1)
            indeg[v] -= 1
            if indeg[v] == 0:
                ready.append(v)
                ready.sort(key=ids.index)
    for i in ids:
        if i not in order:
            order.append(i)
    order = sorted(ids, key=lambda i: (layer.get(i, 0), order.index(i) if i in order else 10**6))
    n = max(1, len(order))
    rows = min(ROW_COUNT, n) if n else 1
    cols = max(1, (n + rows - 1) // rows)
    if cols > 5:
        cols = 5
        rows = max(1, (n + cols - 1) // cols)
    out: dict[str, tuple[float, float]] = {}
    for index, bid in enumerate(order):
        col, row = divmod(index, rows)
        out[bid] = (X0 + col * COL_STEP, Y0 + row * ROW_STEP)
    return out


def port_center(pos: tuple[float, float], index: int) -> float:
    return pos[1] + PORT_START + index * PORT_ROW + PORT_ROW / 2.0


def _clip(text: str, n: int = 19) -> str:
    text = str(text)
    return text if len(text) <= n else text[: n - 1] + "…"


def _primitive(pid: str, layer: str, shape: str, x: float, y: float, **kw: Any) -> dict[str, Any]:
    item = {"id": pid, "layer": layer, "shape": shape, "x": x, "y": y}
    item.update(kw)
    return item


# ---------------------------------------------------------------------------
# 强制可视化语法：数据类型/端口约束/事件种类 —— 不一样的东西必须不一样。
#   数据类型 → 颜色（同一 schema 同色；不同 schema 不同色）
#   事件种类 → 形状（同一 kind 同形；不同 kind 不同形）
#   端口族   → 标记形状；背压约束 → 边框样式；流语义 → 线型
# 所有样式均由元统一体随图元下发，终端只按字段绘制，不做业务推断。
# ---------------------------------------------------------------------------
SCHEMA_COLORS: dict[str, str] = {
    "Bar": "#38bdf8", "Factor": "#a78bfa", "Signal": "#fbbf24", "Order": "#fb7185",
    "Performance": "#34d399", "Feedback": "#f472b6", "EntityDelta": "#22d3ee",
    "EntitySnapshot": "#60a5fa", "PoolEvent": "#facc15", "PoolCommand": "#f97316",
    "RenderFrame": "#94a3b8", "RuntimeSample": "#2dd4bf", "Definition": "#c084fc",
    "TimerRegistration": "#eab308", "TimerEvent": "#eab308", "body[8]": "#e879f9",
    "DesignerCommand": "#fb923c", "DesignerRenderFrame": "#93c5fd",
    "RegistryCommand": "#fda4af", "RegistryResult": "#86efac", "Envelope": "#f0abfc",
    "TestRequest": "#fdba74", "TestResultEvent": "#4ade80", "Problem": "#ef4444",
}
SCHEMA_SHORT: dict[str, str] = {
    "Bar": "Bar", "Factor": "Factor", "Signal": "Signal", "Order": "Order",
    "Performance": "Perf", "Feedback": "Feedbk", "EntityDelta": "Delta",
    "EntitySnapshot": "Snap", "PoolEvent": "PoolEv", "PoolCommand": "PoolCmd",
    "RenderFrame": "Render", "RuntimeSample": "Runtime", "Definition": "Def",
    "TimerRegistration": "Timer", "TimerEvent": "TimerEv", "body[8]": "Config",
    "DesignerCommand": "DsnCmd", "DesignerRenderFrame": "DsnFrm",
    "RegistryCommand": "RegCmd", "RegistryResult": "RegRes", "Envelope": "Env",
    "TestRequest": "TestReq", "TestResultEvent": "TestRes", "Problem": "Problem",
}
EVENT_KIND_BY_SCHEMA: dict[str, str] = {
    "Bar": "BarEvent", "Factor": "FactorEvent", "Signal": "SignalEvent", "Order": "OrderEvent",
    "Performance": "PerformanceEvent", "Feedback": "FeedbackEvent", "EntityDelta": "EntityDelta",
    "EntitySnapshot": "EntitySnapshot", "PoolEvent": "PoolEvent", "PoolCommand": "PoolCommand",
    "RenderFrame": "RenderFrame", "RuntimeSample": "RuntimeSample", "Definition": "BodiesGenerated",
    "TimerRegistration": "TimerEvent", "body[8]": "ConfigChange", "DesignerCommand": "DesignerCommand",
    "DesignerRenderFrame": "DesignerRenderFrame", "RegistryCommand": "RegistryCommand",
    "RegistryResult": "RegistryResult", "Envelope": "TimerEvent", "TestRequest": "TestRequest",
    "TestResultEvent": "TestResultEvent", "Problem": "Problem",
}
EVENT_KIND_BY_STREAM: dict[str, str] = {
    "engine.to_bus": "TimerEvent", "meta.config.changes": "ConfigChange",
    "designer.commands": "DesignerCommand", "designer.render.frames": "DesignerRenderFrame",
    "registry.commands": "RegistryCommand", "registry.results": "RegistryResult",
    "dashboard.frames": "RenderFrame", "meta.render.frames": "RenderFrame",
    "pool.signals.commands": "PoolCommand", "pool.signals": "PoolEvent",
    "pool.signals.drain": "PoolEvent", "test.requests": "TestRequest",
    "test.results": "TestResultEvent", "meta.bodies.generated": "BodiesGenerated",
    "meta.problems": "Problem", "engine.runtime": "RuntimeSample",
    "entity.deltas": "EntityDelta", "entity.snapshots": "EntitySnapshot",
    "market.bars": "BarEvent", "factor.ma20": "FactorEvent",
    "factor.perf": "PerformanceEvent", "factor.signal": "SignalEvent",
    "exec.order": "OrderEvent", "feedback.signal": "FeedbackEvent",
}
# 事件种类 → 粒子形状（同一 kind 同形，不同 kind 不同形）
EVENT_KIND_MARKERS: dict[str, str] = {
    "BarEvent": "circle", "FactorEvent": "diamond", "SignalEvent": "triangle",
    "OrderEvent": "square", "PerformanceEvent": "ring", "FeedbackEvent": "cross",
    "EntityDelta": "hex", "EntitySnapshot": "hexring", "PoolEvent": "star",
    "PoolCommand": "pentagon", "TimerEvent": "timer_ring", "ConfigChange": "square",
    "DesignerCommand": "square", "RegistryCommand": "square", "RegistryResult": "circle",
    "DesignerRenderFrame": "dash_ring", "RenderFrame": "dash_ring",
    "RuntimeSample": "double_ring", "BodiesGenerated": "diamond",
    "TestRequest": "square", "TestResultEvent": "circle", "Problem": "triangle",
}
# 端口族 → 标记形状（A 组基础端口；不新增第二套节点语法）
PORT_FAMILY_MARKERS: dict[str, str] = {
    "Normal": "circle", "TimerIn": "ring", "Control": "square",
    "PoolRead": "diverge", "PoolWrite": "converge",
    "Observation": "dash_ring", "CrossProcess": "double_ring",
}
SEM_DASH: dict[str, list[int] | None] = {
    "snapshot": None, "delta": [2, 3], "command": [9, 5],
    "event": [9, 3, 2, 3], "state": [3, 3], "timer": [9, 3, 2, 3],
}


def _fallback_schema_colour(name: str) -> str:
    h = int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:6], 16) % 360 / 360.0
    r, g, b = colorsys.hsv_to_rgb(h, 0.68, 0.96)
    return "#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255))


_VSTYLE_KEYS = ("schema", "schema_color", "marker", "bp", "port_family", "sem", "event_kind", "event_marker")


def vstyle(*, schema: str = "", schema_color: str = "", marker: str = "", bp: str = "",
           port_family: str = "", sem: str = "", event_kind: str = "", event_marker: str = "") -> str:
    """把视觉语法字段压成一个紧凑字符串：一个图元只多 1 个叶子，降低信封冻结/解冻开销（25ms 预算）。"""
    vals = (schema, schema_color, marker, bp, port_family, sem, event_kind, event_marker)
    while vals and not vals[-1]:
        vals = vals[:-1]
    return "|".join(str(v or "") for v in vals)


def expand_vstyle(p: dict[str, Any]) -> dict[str, Any]:
    """解码 vstyle 回普通字段（终端入口与测试用），原图元不变。"""
    raw = p.get("vstyle")
    if not raw:
        return p
    out = dict(p)
    for i, val in enumerate(str(raw).split("|")):
        if i < len(_VSTYLE_KEYS) and val:
            out.setdefault(_VSTYLE_KEYS[i], val)
    return out


def schema_colour(stream: str = "", schema: str | None = None) -> str:
    """数据类型颜色：按 schema 取色，同一 schema 同色，不同 schema 不同色。"""
    key = str(schema or "").strip()
    if key:
        return SCHEMA_COLORS.get(key) or _fallback_schema_colour(key)
    # 兼容旧调用（只给流名）：先按流名映射推断 schema
    name = str(stream or "")
    if name in EVENT_KIND_BY_STREAM:
        schema = EVENT_KIND_BY_SCHEMA.get({v: k for k, v in EVENT_KIND_BY_SCHEMA.items()}.get(EVENT_KIND_BY_STREAM[name], ""), "")
    legacy = {
        "factor": "Factor", "market": "Bar", "bar": "Bar", "signal": "Signal",
        "pool": "PoolEvent", "order": "Order", "exec": "Order", "feedback": "Feedback",
        "perf": "Performance", "delta": "EntityDelta", "snapshot": "EntitySnapshot",
        "render": "RenderFrame", "runtime": "RuntimeSample", "test": "TestResultEvent",
    }
    low = name.lower()
    for needle, sch in legacy.items():
        if needle in low:
            return SCHEMA_COLORS[sch]
    return _fallback_schema_colour(name or "unknown")


def schema_short(schema: str | None) -> str:
    key = str(schema or "?")
    return SCHEMA_SHORT.get(key, key[:7])


def event_kind_for(stream: str, schema: str | None = None) -> str:
    if stream in EVENT_KIND_BY_STREAM:
        return EVENT_KIND_BY_STREAM[stream]
    if schema in EVENT_KIND_BY_SCHEMA:
        return EVENT_KIND_BY_SCHEMA[schema]
    return "Event"


def event_marker_for(kind: str) -> str:
    return EVENT_KIND_MARKERS.get(kind, "circle")


def port_family_for(stream: str, schema: str | None, sem: str | None, direction: str,
                    body: dict[str, Any] | None, contract: dict[str, Any] | None = None,
                    port: dict[str, Any] | None = None) -> str:
    """由真实契约/端口配置推导端口族：TimerIn/PoolRead/PoolWrite/Control/Observation/Normal。"""
    contract = contract or {}
    body = body or {}
    filt = (port or {}).get("filter") if isinstance(port, dict) else None
    filter_kind = str((filt or {}).get("kind") or "") if isinstance(filt, dict) else ""
    if direction == "in" and (filter_kind == "TimerEvent" or (stream == "engine.to_bus" and bool(body.get("timer")))):
        return "TimerIn"
    # PoolWrite = 写入信号池（收敛）；PoolRead = 从信号池读出/发散给消费者
    if stream == "pool.signals.commands":
        return "PoolWrite"
    if stream in ("pool.signals", "pool.signals.drain"):
        return "PoolRead"
    role = str(contract.get("topologyRole") or contract.get("topology_role") or "")
    if role == "bypass_observer" or schema == "RenderFrame":
        return "Observation"
    if str(sem or "").lower() == "command":
        return "Control"
    return "Normal"


def port_style(stream: str, schema: str | None, sem: str | None, backpressure: str | None,
               direction: str, body: dict[str, Any] | None = None,
               contract: dict[str, Any] | None = None, port: dict[str, Any] | None = None) -> dict[str, Any]:
    """端口视觉语法：颜色=数据类型；标记形状=端口族；边框=背压约束。"""
    family = port_family_for(stream, schema, sem, direction, body, contract, port)
    return {
        "schema": str(schema or ""),
        "schema_color": schema_colour(stream, schema),
        "schema_short": schema_short(schema),
        "sem": str(sem or "snapshot").lower(),
        "event_kind": event_kind_for(stream, schema),
        "family": family,
        "marker": PORT_FAMILY_MARKERS.get(family, "circle"),
        "bp": str(backpressure or "block").lower(),
    }


def stream_style(stream: str, contracts: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    contract = (contracts or {}).get(stream) or {}
    schema = contract.get("schema") or ""
    sem = contract.get("payloadSemantics") or contract.get("payload_semantics") or "snapshot"
    bp = contract.get("backpressure") or "block"
    kind = event_kind_for(stream, schema)
    return {
        "schema": str(schema), "schema_color": schema_colour(stream, schema),
        "schema_short": schema_short(schema), "sem": str(sem).lower(),
        "backpressure": str(bp).lower(), "event_kind": kind,
        "event_marker": event_marker_for(kind),
    }


def legend_sections(config: dict[str, Any]) -> list[dict[str, Any]]:
    """图例数据（全部来自配置中的真实流契约/事件契约，不是装饰）。"""
    contracts = {str(s.get("name")): s for s in (config.get("streams") or []) if isinstance(s, dict) and s.get("name")}
    schemas: list[str] = []
    kinds: list[tuple[str, str]] = []
    for stream in contracts:
        st = stream_style(stream, contracts)
        if st["schema"] and st["schema"] not in schemas:
            schemas.append(st["schema"])
        if st["event_kind"] != "Event" and st["event_kind"] not in [k for k, _ in kinds]:
            kinds.append((st["event_kind"], st["schema_color"]))
    # 事件契约里未绑定流的 kind 也如实列出（从 schema 推色）
    for ev in config.get("events") or []:
        kind = str(ev.get("kind") or "")
        if not kind or kind in [k for k, _ in kinds]:
            continue
        sch = str(ev.get("schema") or "")
        kinds.append((kind, schema_colour("", sch)))
    port_items = [(fam, mk) for fam, mk in PORT_FAMILY_MARKERS.items()]
    bp_items = [("block 粗实框", "block"), ("drop 虚框", "drop"), ("buffer 双环", "buffer")]
    sem_items = [("snapshot 实线", "snapshot"), ("delta 点线", "delta"), ("command 虚线", "command"), ("event 点划线", "event")]
    key_schemas = ["Bar", "Factor", "Signal", "Order", "Performance", "Feedback", "PoolEvent", "PoolCommand"]
    shown_schemas = [s for s in key_schemas if s in schemas] + [s for s in schemas if s not in key_schemas][:2]
    key_kinds = ["BarEvent", "FactorEvent", "SignalEvent", "OrderEvent", "PerformanceEvent",
                 "FeedbackEvent", "PoolEvent", "TimerEvent"]
    kind_map = {k: c for k, c in kinds}
    shown_kinds = [(k, kind_map[k]) for k in key_kinds if k in kind_map] + [(k, c) for k, c in kinds if k not in key_kinds][:2]
    schema_title = f"数据类型（颜色，{len(schemas)} 种）"
    kind_title = f"事件种类（形状，{len(kinds)} 种）"
    return [
        {"title": schema_title, "kind": "schema",
         "items": [{"label": s, "schema": s, "color": schema_colour("", s), "marker": "circle"} for s in shown_schemas]},
        {"title": kind_title, "kind": "event",
         "items": [{"label": k, "kind": k, "color": c, "marker": event_marker_for(k)} for k, c in shown_kinds]},
        {"title": "端口族（标记）", "kind": "port",
         "items": [{"label": f, "marker": mk, "family": f, "bp": "block", "color": "#c8d4e6"} for f, mk in port_items]},
        {"title": "端口约束（边框）", "kind": "bp",
         "items": [{"label": l, "marker": "circle", "bp": b, "color": "#c8d4e6"} for l, b in bp_items]},
        {"title": "流语义（线型）", "kind": "sem",
         "items": [{"label": l, "sem": sm, "color": "#c8d4e6"} for l, sm in sem_items]},
    ]


def polyline_point(points: list[tuple[float, float]], t: float) -> tuple[float, float]:
    """在正交折线上按弧长比例取点，供粒子位置（x,y）由元统一体真实算出并下发。"""
    if not points:
        return (0.0, 0.0)
    if len(points) == 1:
        return points[0]
    seg = [math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]) for i in range(len(points) - 1)]
    total = sum(seg) or 1.0
    target = max(0.0, min(1.0, t)) * total
    acc = 0.0
    for i, length in enumerate(seg):
        if acc + length >= target or i == len(seg) - 1:
            u = 0.0 if length == 0 else (target - acc) / length
            a, b = points[i], points[i + 1]
            return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u)
        acc += length
    return points[-1]


def card_primitives(
    body: dict[str, Any],
    ui_state: dict[str, Any],
    pos: tuple[float, float],
    status: dict[str, Any],
    six_labels: tuple[tuple[str, str], ...],
    stream_meta: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """统一体卡片：六格真值区 + 数据类型色条/标签 + 端口（颜色=数据类型，形状=端口族，边框=背压）。"""
    x, y = pos
    bid = str(body.get("id", ""))
    p = f"card.{bid}"
    green = bool(status.get("green"))
    red = bool(status.get("red"))
    warn = bool(status.get("warn"))
    stroke, sw = ("#2ecc71", 2.2) if green else (("#e74c3c", 2.2) if red else (("#e0b341", 2.0) if warn else ("#6b7787", 1.4)))
    six = status.get("six") or {}
    c3 = six.get("C3_测试通过") if six else None
    dot = "#e74c3c" if c3 is False else ("#2ecc71" if c3 is True else ("#4a5568" if not six else ("#2ecc71" if status.get("test_ok") else "#e0b341")))
    contracts = stream_meta or {}
    body_timer = body.get("timer") or []
    in_ports: list[tuple[str, dict[str, Any]]] = []
    for item in body.get("subscribe") or []:
        stream = _stream(item)
        contract = contracts.get(stream) or {}
        schema = contract.get("schema") or ""
        sem = item.get("payload") or contract.get("payloadSemantics") or contract.get("payload_semantics") or "snapshot"
        bp = item.get("backpressure") or contract.get("backpressure") or "block"
        style = port_style(stream, schema, sem, bp, "in", body, contract, item if isinstance(item, dict) else None)
        in_ports.append((stream, style))
    out_ports: list[tuple[str, dict[str, Any]]] = []
    for item in body.get("produce") or []:
        stream = _stream(item)
        contract = contracts.get(stream) or {}
        schema = contract.get("schema") or ""
        sem = item.get("payload") or contract.get("payloadSemantics") or contract.get("payload_semantics") or "snapshot"
        bp = item.get("backpressure") or contract.get("backpressure") or "block"
        style = port_style(stream, schema, sem, bp, "out", body, contract, item if isinstance(item, dict) else None)
        out_ports.append((stream, style))
    all_styles = [st for _, st in in_ports] + [st for _, st in out_ports]
    primary_schema = next((st["schema"] for _, st in out_ports if st["schema"]), "") or next((st["schema"] for _, st in in_ports if st["schema"]), "")
    primary_colour = schema_colour("", primary_schema) if primary_schema else ""
    type_suffix = f" · {schema_short(primary_schema)}" if primary_schema else ""
    timer_cfg = body_timer
    frame_kw = {"dash": [7, 4]} if timer_cfg else {}
    out = [
        _primitive(f"{p}.frame", "卡片", "圆角矩形", x, y, w=CARD_W, h=CARD_H, color="#101824", stroke=stroke, strokeWidth=sw, **frame_kw),
        _primitive(f"{p}.title", "卡片", "文字", x + 12, y + 9, text=bid, size=14,
                   color=primary_colour or "#f2f5fa", weight="bold",
                   **({"vstyle": vstyle(schema=primary_schema, schema_color=primary_colour)} if primary_schema else {})),
        _primitive(f"{p}.role", "卡片", "文字", x + 12, y + 28, text=f"{body.get('role') or '—'} · {('F%02d' % _form_no(body))} · 价{len(body.get('subscribe') or []) + len(body.get('produce') or [])}{type_suffix}", size=10, color="#9fb3cc"),
        _primitive(f"{p}.test", "卡片", "圆", x + CARD_W - 18, y + 17, r=5, color=dot),
        _primitive(f"{p}.counts", "卡片", "文字", x + 12, y + 42, text=f"↯ 引擎调用 in {status.get('in', 0)} · out {status.get('out', 0)}", size=9, color="#6f83a2"),
    ]
    # 定时器源卡片：虚线圆角外框 + 外圈倒计时环（真实剩余时间/interval；未运行显示待触发）
    if timer_cfg:
        ring_fill = status.get("timer_fill")
        if not status.get("timer_active") or not isinstance(ring_fill, (int, float)):
            ring_fill = 1.0 if not status.get("timer_active") else 0.0
        out.append(_primitive(f"{p}.timer.ring", "卡片", "定时器环", x + CARD_W - 44, y + 17, r=9.5,
                              value=float(max(0.0, min(1.0, ring_fill))), running=bool(status.get("timer_active")),
                              color="#e0b341", kind=status.get("timer_kind"),
                              remaining=status.get("timer_remaining"), interval=status.get("timer_interval")))
    # 数据类型颜色直接落在卡片标题文字（+端口/连线/粒子），不再为色条多占图元；类型简称并入角色行
    subs = [s for s, _ in in_ports]
    prods = [s for s, _ in out_ports]
    elements = ui_state.get("elements", {})
    in_present = bool(elements.get("in_port", {}).get("present", bool(subs)))
    out_present = bool(elements.get("out_port", {}).get("present", bool(prods)))
    # 端口栏：每端口独立一行；颜色=数据类型；标记形状=端口族；边框样式=背压约束（由终端绘制）
    if not in_ports:
        out.append(_primitive(f"{p}.in_port.empty", "卡片", "文字", x + 12, port_center(pos, 0) - 6, text="○ 无输入", size=9, color="#4a5568" if in_present else "#3b4657"))
    for i, (s, st) in enumerate(in_ports[:7]):
        cy = port_center(pos, i)
        out.append(_primitive(f"{p}.in_port.{i}.dot", "卡片", "圆", x, cy, r=5.0,
                              color=st["schema_color"] if in_present else "#3b4657",
                              vstyle=vstyle(schema=st["schema"], schema_color=st["schema_color"], marker=st["marker"], bp=st["bp"], port_family=st["family"])))
        out.append(_primitive(f"{p}.in_port.{i}", "卡片", "文字", x + 10, cy - 5, text=_clip(s, 22), size=PORT_FONT,
                              color=st["schema_color"] if in_present else "#4a5568"))
    if not out_ports:
        out.append(_primitive(f"{p}.out_port.empty", "卡片", "文字", x + 142, port_center(pos, 0) - 6, text="无输出 ●", size=9, color="#4a5568" if out_present else "#3b4657"))
    for i, (s, st) in enumerate(out_ports[:7]):
        cy = port_center(pos, i)
        out.append(_primitive(f"{p}.out_port.{i}.dot", "卡片", "圆", x + CARD_W, cy, r=5.0,
                              color=st["schema_color"] if out_present else "#3b4657",
                              vstyle=vstyle(schema=st["schema"], schema_color=st["schema_color"], marker=st["marker"], bp=st["bp"], port_family=st["family"])))
        out.append(_primitive(f"{p}.out_port.{i}", "卡片", "文字", x + CARD_W - 10, cy - 5, text=_clip(s, 22), size=PORT_FONT, align="right",
                              color=st["schema_color"] if out_present else "#4a5568"))
    state_el = elements.get("state", {})
    state_text = status.get("state_text") or state_el.get("display", "—")
    out.append(_primitive(f"{p}.state", "卡片", "圆角矩形", x + 10, y + 174, w=CARD_W - 20, h=22, color="#0a111b", stroke="#243248", strokeWidth=1.0))
    out.append(_primitive(f"{p}.state_text", "卡片", "文字", x + 16, y + 178, text=_clip(f"state: {state_text}", 40), size=8.5, color="#b9c9e0" if status.get("state_text") else ("#7f8ea8" if state_el.get("present") else "#3b4657")))
    # v18.0 V11：state 窗口填充度，不是文字占位；值来自真实 state 的 count/window
    state_fill = status.get("state_fill")
    if isinstance(state_fill, (int, float)):
        out.append(_primitive(f"{p}.state.bar", "卡片", "进度条", x + 16, y + 190, w=CARD_W - 32, h=3.2, value=float(state_fill), color="#2ecc71"))
    timer_display = status.get("timer_text") or elements.get("timer", {}).get("display", "—")
    out.append(_primitive(f"{p}.footer", "卡片", "文字", x + 12, y + 198, text=_clip(f"fn: {body.get('fn') or '—'} · T: {timer_display}", 46), size=7.8, color="#e0b341" if status.get("timer_text") else "#6f83a2"))
    timer_fill = status.get("timer_fill")
    if isinstance(timer_fill, (int, float)):
        out.append(_primitive(f"{p}.timer.bar", "卡片", "进度条", x + 12, y + 207.2, w=CARD_W - 24, h=2.0, value=float(timer_fill), color="#e0b341"))

    cell_gap, cell_y = 2.0, y + CARD_H + 14
    for index, (name, label) in enumerate(six_labels):
        passed = six.get(name)
        colour = "#2ecc71" if passed is True else ("#e74c3c" if passed is False else "#4a5568")
        cx = x + 2 + index * (SIX_CELL_W + cell_gap)
        out.append(_primitive(f"{p}.six.{index}", "浮层", "圆角矩形", cx, cell_y, w=SIX_CELL_W, h=14, color=colour, stroke=colour, strokeWidth=1.0, label=f"{label}{'✓' if passed is True else ('✗' if passed is False else '?')}"))
    done = status.get("green")
    state_line = "已完成（六件事全过）" if done else ("未完成" if status.get("verified") else "未验证（无六件事证据）")
    out.append(_primitive(f"{p}.six.state", "浮层", "文字", x + 2, cell_y + 18, text=state_line, size=9.5, color="#2ecc71" if done else ("#e74c3c" if status.get("verified") else "#8ea2c0")))
    if status.get("red") and status.get("red_reason"):
        out.append(_primitive(f"{p}.warn", "浮层", "文字", x + 2, cell_y + 32, text=_clip(f"⚠ {status.get('red_reason')}", 36), size=8.5, color="#e74c3c"))
    anomaly = status.get("anomaly") or {}
    if anomaly:
        error = anomaly.get("severity") == "错误"
        colour = "#e74c3c" if error else "#e0b341"
        out.append(_primitive(f"{p}.anomaly.box", "浮层", "圆角矩形", x - 3, y - 3, w=CARD_W + 6, h=CARD_H + 6, stroke=colour, strokeWidth=3.0))
        out.append(_primitive(f"{p}.anomaly.text", "浮层", "文字", x + 2, cell_y + 46, text=_clip(f"{'✖' if error else '⚠'} {anomaly.get('severity', '')}：{anomaly.get('message', '')}", 42), size=8.5, color=colour))
    if status.get("breakpoint"):
        bx, by = x + CARD_W - 104, y - 16
        out.append(_primitive(f"{p}.breakpoint.box", "浮层", "圆角矩形", bx, by, w=104, h=15, color="#2a1e08", stroke="#e0b341", strokeWidth=1.2))
        out.append(_primitive(f"{p}.breakpoint.text", "浮层", "文字", bx + 5, by + 2, text="◆ R9 延迟打断点", size=8.5, color="#e0b341", weight="bold"))
    return out


def _form_no(body: dict[str, Any]) -> int:
    weights = {"children": 1, "timer": 2, "produce": 4, "subscribe": 8, "state": 16}
    return sum(w for field, w in weights.items() if body.get(field) not in (None, [], {}))


def _simplify(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out: list[tuple[float, float]] = []
    for pt in points:
        if out and abs(pt[0] - out[-1][0]) < 0.1 and abs(pt[1] - out[-1][1]) < 0.1:
            continue
        out.append(pt)
    # remove collinear middle points
    clean: list[tuple[float, float]] = []
    for pt in out:
        while len(clean) >= 2:
            a, b = clean[-2], clean[-1]
            if (abs(a[0] - b[0]) < 0.1 and abs(b[0] - pt[0]) < 0.1) or (abs(a[1] - b[1]) < 0.1 and abs(b[1] - pt[1]) < 0.1):
                clean.pop()
            else:
                break
        clean.append(pt)
    return clean


def _hash_offset(text: str, mod: int = 18) -> int:
    return int(hashlib.sha1(text.encode("utf-8")).hexdigest()[:4], 16) % mod


def route_paths(
    edges: list[dict[str, Any]],
    bodies: list[dict[str, Any]],
    positions: dict[str, tuple[float, float]],
    stream_meta: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """把每条内部流契约路由成不穿卡片的正交折线，返回带 points 与端口的边对象。"""
    by_id = {str(b.get("id", "")): b for b in bodies}
    _cyc, back_pairs = graph_cycles(bodies)
    in_idx: dict[tuple[str, str], int] = {}
    out_idx: dict[tuple[str, str], int] = {}
    for b in bodies:
        bid = str(b.get("id", ""))
        for i, item in enumerate(b.get("subscribe") or []):
            in_idx[(bid, _stream(item))] = min(i, 6)
        for i, item in enumerate(b.get("produce") or []):
            out_idx[(bid, _stream(item))] = min(i, 6)
    rows = sorted({round(p[1], 3) for p in positions.values()})
    row_of_y = {y: r for r, y in enumerate(rows)}
    lanes: dict[float, int] = {}
    channels: dict[float, int] = {}
    out_use: dict[str, int] = {}
    in_use: dict[str, int] = {}
    bottom_i = 0
    used_ids: dict[str, int] = {}
    out: list[dict[str, Any]] = []
    for edge in edges:
        src, dst, stream = edge["src"], edge["dst"], edge["stream"]
        if src not in positions or dst not in positions:
            continue
        a, b = positions[src], positions[dst]
        # 多流同名端点分别占端口索引
        si = out_idx.get((src, stream), 0)
        di = in_idx.get((dst, stream), 0)
        so = out_use.get(src, 0); out_use[src] = so + 1
        duse = in_use.get(dst, 0); in_use[dst] = duse + 1
        x1, y1 = a[0] + CARD_W, port_center(a, si)
        x2, y2 = b[0], port_center(b, di)
        src_col = round((a[0] - X0) / COL_STEP)
        dst_col = round((b[0] - X0) / COL_STEP)
        src_row = row_of_y.get(round(a[1], 3), 0)
        dst_row = row_of_y.get(round(b[1], 3), 0)
        kind = "forward"
        pts: list[tuple[float, float]]
        if src == dst:
            kind = "self"
            xr = a[0] + CARD_W + 14
            yt = a[1] - 12 - (bottom_i % 3) * 5
            pts = [(x1, y1), (xr, y1), (xr, yt), (a[0] - 10, yt), (a[0] - 10, y2), (x2, y2)]
            bottom_i += 1
        elif (src, dst) in back_pairs or dst_col < src_col:
            kind = "back"
            xr = a[0] + CARD_W + 10 + (so % 4) * 7
            xl = b[0] - 10 - (duse % 4) * 7
            max_y = max(p[1] for p in positions.values())
            yb = max_y + CARD_H + 62 + bottom_i * 6
            pts = [(x1, y1), (xr, y1), (xr, yb), (xl, yb), (xl, y2), (x2, y2)]
            bottom_i += 1
        elif dst_col == src_col:
            kind = "jog"
            gap_row = min(src_row, dst_row)
            base_y = rows[gap_row] + CARD_H + 48 if gap_row < len(rows) else rows[-1] + CARD_H + 48
            key = round(base_y + 1000.0, 1)
            n = lanes.get(key, 0); lanes[key] = n + 1
            lane_y = base_y + n * 7.0
            xr = a[0] + CARD_W + 8 + (so % 5) * 6
            xl = b[0] - 8 - (duse % 5) * 6
            pts = [(x1, y1), (xr, y1), (xr, lane_y), (xl, lane_y), (xl, y2), (x2, y2)]
        elif dst_col == src_col + 1:
            gap = b[0] - (a[0] + CARD_W)
            ckey = round(a[0] + b[0], 1)
            ccount = channels.get(ckey, 0)
            channels[ckey] = ccount + 1
            xm = a[0] + CARD_W + gap * 0.16 + (ccount % 6) * (gap * 0.68 / 6.0)
            pts = [(x1, y1), (xm, y1), (xm, y2), (x2, y2)]
        else:
            gap_row = min(src_row, dst_row)
            base_y = rows[gap_row] + CARD_H + 48 if gap_row < len(rows) else rows[-1] + CARD_H + 48
            key = round(base_y, 1)
            n = lanes.get(key, 0)
            lanes[key] = n + 1
            lane_y = base_y + n * 7.0
            xr = a[0] + CARD_W + 8 + (so % 7) * 7
            xl = b[0] - 8 - (duse % 7) * 7
            pts = [(x1, y1), (xr, y1), (xr, lane_y), (xl, lane_y), (xl, y2), (x2, y2)]
        pts = _simplify(pts)
        eid = f"link.{src}->{dst}"
        if eid in used_ids:
            eid = f"{eid}.{stream}"
        used_ids[eid] = 1
        contracts = stream_meta or {}
        contract = contracts.get(stream) or {}
        st = stream_style(stream, contracts)
        schema = str(edge.get("schema") or contract.get("schema") or st.get("schema") or "")
        sem = str(edge.get("payload") or contract.get("payloadSemantics") or contract.get("payload_semantics") or st.get("sem") or "snapshot")
        bp = str(edge.get("backpressure") or contract.get("backpressure") or st.get("backpressure") or "block")
        ekind = str(edge.get("event_kind") or event_kind_for(stream, schema) or st.get("event_kind") or "Event")
        dst_body = by_id.get(dst) or {}
        dst_port = next((it for it in (dst_body.get("subscribe") or []) if _stream(it) == stream), None)
        family = str(edge.get("port_family") or port_family_for(stream, schema, sem, "in", dst_body, contract, dst_port))
        out.append({
            "id": eid,
            "src": src,
            "dst": dst,
            "stream": stream,
            "points": pts,
            "kind": kind,
            "broken": bool(edge.get("broken")),
            "particles": int(edge.get("particles", 0)),
            "payload": sem,
            "backpressure": bp,
            "schema": schema,
            "schema_color": schema_colour(stream, schema),
            "event_kind": ekind,
            "event_marker": event_marker_for(ekind),
            "sem": sem,
            "family": family,
            "family_marker": PORT_FAMILY_MARKERS.get(family, "circle"),
            "src_port": si,
            "dst_port": di,
        })
    return out


def route_edges(
    edges: list[dict[str, Any]],
    bodies: list[dict[str, Any]],
    positions: dict[str, tuple[float, float]],
    orphan_broken: list[str],
    show_labels: bool = True,
    stream_meta: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """生成画布连线图元：颜色=数据类型、线型=sem、粒子形状=事件种类、端口标记=端口族、边框=背压。"""
    paths = route_paths(edges, bodies, positions, stream_meta=stream_meta)
    by_id = {str(b.get("id", "")): b for b in bodies}
    out: list[dict[str, Any]] = []
    placed: list[tuple[float, float, float, float]] = []

    def _place(lx: float, ly: float, lw: float) -> tuple[float, float]:
        for dx, dy in [(0, 0), (0, -14), (0, 13), (34, 0), (-34, 0), (0, 26), (0, -27), (58, -14), (-58, -14)]:
            nx, ny = lx + dx, ly + dy
            rect = (nx - 2, ny - 2, nx + lw + 2, ny + 14)
            if all(rect[2] < r[0] or rect[0] > r[2] or rect[3] < r[1] or rect[1] > r[3] for r in placed):
                placed.append(rect)
                return nx, ny
        placed.append((lx - 2, ly - 2, lx + lw + 2, ly + 14))
        return lx, ly

    react_cache: dict[str, int] = {}
    for path in paths:
        pts = path["points"]
        broken = path["broken"]
        loop = path["kind"] in ("back", "self")
        schema = path.get("schema", "")
        colour = "#e74c3c" if broken else schema_colour(path["stream"], schema)
        eid = path["id"]
        width = 2.6 if broken or loop else 1.8
        flow = int(path.get("particles") or 0)
        src_id = str(path.get("src") or "")
        if src_id not in react_cache:
            src_body = by_id.get(src_id) or {}
            react_cache[src_id] = int(((derive_properties(src_body).get("reactivity") or {}).get("score")) or 0)
        react_score = react_cache[src_id]
        sem = str(path.get("sem") or path.get("payload") or "snapshot").lower()
        marker = path.get("event_marker", "circle")
        family_marker = path.get("family_marker", "circle")
        bp = str(path.get("backpressure") or "block").lower()
        dash = [6, 4] if broken else SEM_DASH.get(sem)
        # 几何段只带流名/端点/紧凑视觉串；流量/背压/载荷/kind 只放在该边唯一的 label 图元上（点击任一段会解析到 label）
        edge_meta = {"stream": path["stream"], "src": path["src"], "dst": path["dst"],
                     "vstyle": vstyle(schema=schema, schema_color=colour, marker=family_marker, bp=bp,
                                      port_family=path.get("family", "Normal"), sem=sem,
                                      event_kind=path.get("event_kind", ""), event_marker=marker)}
        label_meta = {**edge_meta, "flow": flow, "backpressure": path.get("backpressure", ""),
                      "payload": path.get("payload", ""), "link_kind": path.get("kind", ""),
                      "reactivity": react_score}
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            pid = eid if i == 0 else f"{eid}.seg.{i}"
            # 首段携带完整详情（流量/背压/载荷/kind），其余段只带几何+紧凑视觉串；点击任意段解析回首段
            out.append(_primitive(pid, "连线", "线段", ax, ay, x2=bx, y2=by, stroke=colour, strokeWidth=width, dash=dash, **(label_meta if i == 0 else edge_meta)))
        # v18.0 V14 / v25.0 V12：粒子 = 事件流；无流量不出粒子；颜色=schema；形状=事件种类；速度/尺寸随真实流量
        if flow > 0 and not broken:
            pcolour = schema_colour(path["stream"], schema)
            # 每条有流量的边至少 2 个、最多 3 个粒子：形状/颜色/速度仍随事件与流量真实变化，同时控制帧图元数
            count = 1 + min(flow, 2)
            # v25.0 V14：反应性（源 fn/外围成本）真实反映为粒子速度；流速仍来自真实流量
            speed = round(0.10 + min(flow, 20) * 0.012 + min(react_score, 30) * 0.004, 6)
            radius = 3.6 + min(flow, 6) * 0.22
            base_phase = (flow * 0.137) % 1.0
            for k in range(count):
                phase = (base_phase + k / count) % 1.0
                px_, py_ = polyline_point(pts, phase)
                out.append(_primitive(
                    f"{eid}.particle.{k}", "连线", "圆", px_, py_, r=radius, color=pcolour,
                    vstyle=vstyle(schema=schema, schema_color=pcolour, marker=marker,
                                  event_kind=path.get("event_kind", ""), event_marker=marker),
                    particle_path=[[float(x), float(y)] for x, y in pts], particle_phase=phase,
                    particle_speed=speed, particle_flow=flow, animate="flow", stream=path["stream"],
                    src=path["src"], dst=path["dst"],
                ))
        # 目的端箭头（两个短线段组成的 V 形）
        if len(pts) >= 2:
            ax, ay = pts[-2]
            bx, by = pts[-1]
            ang = (bx - ax, by - ay)
            norm = (ang[0] ** 2 + ang[1] ** 2) ** 0.5 or 1.0
            ux, uy = ang[0] / norm, ang[1] / norm
            px, py = -uy, ux
            back = 7.0
            out.append(_primitive(f"{eid}.arrow1", "连线", "线段", bx, by, x2=bx - ux * back + px * 4, y2=by - uy * back + py * 4, stroke=colour, strokeWidth=width))
            out.append(_primitive(f"{eid}.arrow2", "连线", "线段", bx, by, x2=bx - ux * back - px * 4, y2=by - uy * back - py * 4, stroke=colour, strokeWidth=width))
        # 最长段中部放流名标签（深色底衬）
        best = max(range(len(pts) - 1), key=lambda i: abs(pts[i + 1][0] - pts[i][0]) + abs(pts[i + 1][1] - pts[i][1]))
        mx = (pts[best][0] + pts[best + 1][0]) / 2
        my = (pts[best][1] + pts[best + 1][1]) / 2
        if show_labels or broken or loop:
            tag = f"{schema_short(schema)}·" if schema else ""
            label = f"{tag}{path['stream']}" if not broken else f"✕ 断流 {tag}{path['stream']}"
            if loop and not show_labels:
                label = f"R9 闭环[{tag}-{sem}] {path['stream']}" if path["kind"] == "back" else f"回流[{tag}-{sem}] {path['stream']}"
            lw = min(210, max(38, len(label) * 5.2 + 10))
            if abs(pts[best + 1][1] - pts[best][1]) < 2:
                lx, ly = mx - lw / 2, my - 12
            else:
                lx, ly = mx + 5, my - 6
            lx, ly = _place(lx, ly, lw)
            out.append(_primitive(f"{eid}.label.bg", "浮层", "圆角矩形", lx, ly, w=lw, h=12, color="#07101bf2", stroke=colour, strokeWidth=0.5))
            out.append(_primitive(f"{eid}.label", "浮层", "文字", lx + 4, ly + 1, text=label, size=8.2, color=colour, **label_meta))
        # 端点断点（插口）：来源/目的两侧各一个空心圆标记
        src = path["src"]; dst = path["dst"]; stream = path["stream"]
        src_body = by_id.get(src) or {}
        src_port_item = next((it for it in (src_body.get("produce") or []) if _stream(it) == stream), None)
        src_family = port_family_for(stream, schema, sem, "out", src_body, (stream_meta or {}).get(stream) or {}, src_port_item)
        src_marker = PORT_FAMILY_MARKERS.get(src_family, family_marker)
        for name, (px_, py_), pmk, pbp in (("src", pts[0], src_marker, bp), ("dst", pts[-1], family_marker, bp)):
            out.append(_primitive(f"port.{eid}.{name}", "浮层", "圆", px_, py_, r=4.7, color=colour, stroke="#07101b", strokeWidth=1.4,
                                   vstyle=vstyle(schema=schema, schema_color=colour, marker=pmk, bp=pbp, port_family=path.get("family", src_family))))
    # 无下游的断流：红虚线和断口十字 + 标签
    produced: dict[str, tuple[str, int]] = {}
    for b in bodies:
        bid = str(b.get("id", ""))
        for i, item in enumerate(b.get("produce") or []):
            produced.setdefault(_stream(item), (bid, min(i, 6)))
    for stream in sorted(set(orphan_broken)):
        if stream not in produced:
            continue
        src, si = produced[stream]
        if src not in positions:
            continue
        a = positions[src]
        x1, y1 = a[0] + CARD_W, port_center(a, si)
        x2 = x1 + 44
        eid = f"broken.{src}->{stream}"
        out.append(_primitive(eid, "连线", "线段", x1, y1, x2=x2, y2=y1, stroke="#e74c3c", strokeWidth=2.6, dash=[6, 4]))
        out.append(_primitive(f"{eid}.cut1", "连线", "线段", x2 - 4, y1 - 7, x2=x2 + 4, y2=y1 + 7, stroke="#e74c3c", strokeWidth=2.6))
        out.append(_primitive(f"{eid}.cut2", "连线", "线段", x2 + 4, y1 - 7, x2=x2 - 4, y2=y1 + 7, stroke="#e74c3c", strokeWidth=2.6))
        out.append(_primitive(f"{eid}.text", "浮层", "文字", x1 + 4, y1 - 17, text=f"✕ 断口 {stream}", size=8.5, color="#e74c3c", weight="bold"))
    return out
