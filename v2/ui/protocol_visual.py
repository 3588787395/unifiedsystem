"""协议可视化 · 交互式设计视图数据（纯派生，不含规则计算）。

把元统一体的配置、流契约、R1–R16 与 32 形态组织成可交互图：
无歧义端口（逐流一行）、正交避障连线、可见断点（端口断点/R9 延迟打断点/
断流断口）、规则->节点/连线映射、外部边界端口。
"""
from __future__ import annotations

from typing import Any

from ..core.protocol import form_label, form_number
from . import canvas_design as design


def _stream(item: Any) -> str:
    return item.get("stream", "?") if isinstance(item, dict) else str(item)


def _cycle_nodes(bodies: list[dict[str, Any]]) -> tuple[set[str], set[tuple[str, str]]]:
    return design.graph_cycles(bodies)


def build_protocol_visual(
    config: dict[str, Any],
    rules: list[dict[str, Any]],
    forms: list[dict[str, Any]],
    evidence: dict[str, Any] | None = None,
    counters: dict[str, Any] | None = None,
    broken_streams: set[str] | None = None,
) -> dict[str, Any]:
    bodies: list[dict[str, Any]] = list(config.get("bodies") or [])
    evidence = evidence or {}
    counters = counters or {}
    broken_streams = broken_streams or set()
    positions = design.layout_positions(bodies)
    cycle_nodes, back_edges = _cycle_nodes(bodies)
    break_nodes = design.breakpoint_nodes(bodies, cycle_nodes)
    stream_meta: dict[str, dict[str, Any]] = {}
    for st in config.get("streams") or []:
        if isinstance(st, dict):
            stream_meta[st.get("name", "")] = st
    produced: dict[str, str] = {}
    for body in bodies:
        for item in body.get("produce") or []:
            produced.setdefault(_stream(item), str(body.get("id", "")))
    external_kinds = config.get("external_producers") or {}

    nodes: list[dict[str, Any]] = []
    for idx, body in enumerate(bodies):
        bid = str(body.get("id", f"<{idx}>"))
        pos = positions[bid]
        ev = evidence.get(bid) or {}
        six = ev.get("six") or {}
        status = "unverified"
        if six:
            status = "green" if all(bool(v) for v in six.values()) else "red"
        in_ports = []
        for i, item in enumerate(body.get("subscribe") or []):
            s = _stream(item)
            sm = stream_meta.get(s, {})
            schema = str(sm.get("schema") or "")
            sem = item.get("payload") or sm.get("payloadSemantics") or sm.get("payload_semantics") or "snapshot"
            bp = item.get("backpressure") or sm.get("backpressure") or "block"
            pstyle = design.port_style(s, schema, sem, bp, "in", body, sm, item if isinstance(item, dict) else None)
            in_ports.append({
                "i": i,
                "stream": s,
                "backpressure": bp,
                "filter": item.get("filter") or {},
                "external": s not in produced,
                "producer": produced.get(s, ""),
                "schema": schema,
                "schema_short": design.schema_short(schema),
                "schema_color": pstyle["schema_color"],
                "sem": pstyle["sem"],
                "event_kind": pstyle["event_kind"],
                "port_family": pstyle["family"],
                "marker": pstyle["marker"],
                "bp": pstyle["bp"],
            })
        out_ports = []
        for i, item in enumerate(body.get("produce") or []):
            s = _stream(item)
            sm = stream_meta.get(s, {})
            schema = str(sm.get("schema") or "")
            sem = item.get("payload") or sm.get("payloadSemantics") or sm.get("payload_semantics") or "snapshot"
            bp = item.get("backpressure") or sm.get("backpressure") or "block"
            pstyle = design.port_style(s, schema, sem, bp, "out", body, sm, item if isinstance(item, dict) else None)
            out_ports.append({
                "i": i,
                "stream": s,
                "payload": sem,
                "backpressure": bp,
                "consumers": [str(b.get("id")) for b in bodies for it in (b.get("subscribe") or []) if _stream(it) == s],
                "schema": schema,
                "schema_short": design.schema_short(schema),
                "schema_color": pstyle["schema_color"],
                "sem": pstyle["sem"],
                "event_kind": pstyle["event_kind"],
                "port_family": pstyle["family"],
                "marker": pstyle["marker"],
                "bp": pstyle["bp"],
            })
        timer = body.get("timer") or []
        nodes.append({
            "id": bid,
            "role": body.get("role") or "—",
            "category": body.get("category") or "",
            "fn": body.get("fn") or "",
            "form": f"F{form_number(body):02d}",
            "form_label": form_label(form_number(body)),
            "x": pos[0],
            "y": pos[1],
            "w": design.CARD_W,
            "h": design.CARD_H,
            "status": status,
            "six": six,
            "counters": {"in": (counters.get(bid) or {}).get("in", 0), "out": (counters.get(bid) or {}).get("out", 0)},
            "state_schema": f"{((body.get('state') or {}).get('schema'))} v{((body.get('state') or {}).get('version'))}" if body.get("state") else "",
            "timer": [f"{t.get('kind')}@{t.get('interval')}s" for t in timer],
            "in_ports": in_ports,
            "out_ports": out_ports,
            "breakpoint": bid in break_nodes,
            "cycle": bid in cycle_nodes,
            "position": pos,
        })

    edge_specs: list[dict[str, Any]] = []
    for body in bodies:
        dst = str(body.get("id", ""))
        for item in body.get("subscribe") or []:
            s = _stream(item)
            src = produced.get(s)
            if not src:
                continue
            sm = stream_meta.get(s, {})
            edge_specs.append({
                "src": src,
                "dst": dst,
                "stream": s,
                "broken": s in broken_streams,
                "particles": int((counters.get(src) or {}).get("out", 0)),
                "payload": item.get("payload") or sm.get("payloadSemantics") or "",
                "backpressure": item.get("backpressure") or sm.get("backpressure") or "block",
            })
    paths = design.route_paths(edge_specs, bodies, positions, stream_meta=stream_meta)
    edges: list[dict[str, Any]] = []
    used_ids: dict[str, int] = {}
    for path, spec in zip(paths, edge_specs):
        eid = path["id"]
        if eid in used_ids:
            eid = f"{eid}.{path['stream']}"
        used_ids[eid] = 1
        pts = path["points"]
        edge_rules = ["R3", "R14"]
        if path["src"] in cycle_nodes and path["dst"] in cycle_nodes:
            edge_rules.append("R9")
        edges.append({
            "id": eid,
            "src": path["src"],
            "dst": path["dst"],
            "stream": path["stream"],
            "points": [[float(x), float(y)] for x, y in pts],
            "kind": path["kind"],
            "broken": bool(path["broken"]),
            "src_port": path["src_port"],
            "dst_port": path["dst_port"],
            "payload": spec.get("payload", ""),
            "backpressure": spec.get("backpressure", ""),
            "schema": path.get("schema", ""),
            "schema_short": design.schema_short(path.get("schema", "")),
            "schema_color": path.get("schema_color", ""),
            "event_kind": path.get("event_kind", ""),
            "event_marker": path.get("event_marker", "circle"),
            "sem": path.get("sem", "snapshot"),
            "line_dash": design.SEM_DASH.get(str(path.get("sem") or "snapshot")),
            "port_family": path.get("family", "Normal"),
            "port_marker": path.get("family_marker", "circle"),
            "rules": edge_rules,
            "ports": {"from": {"node": path["src"], "index": path["src_port"]}, "to": {"node": path["dst"], "index": path["dst_port"]}},
        })

    external: list[dict[str, Any]] = []
    ext_seen: set[str] = set()
    consumers_by_stream: dict[str, list[dict[str, Any]]] = {}
    for node in nodes:
        for p in node["in_ports"]:
            if p["external"]:
                consumers_by_stream.setdefault(p["stream"], []).append({"node": node["id"], "port": p["i"]})
    for stream in sorted(consumers_by_stream):
        sm = stream_meta.get(stream, {})
        external.append({
            "id": f"ext.{stream}",
            "stream": stream,
            "kind": external_kinds.get(stream, sm.get("schema", "external")),
            "schema": sm.get("schema", ""),
            "backpressure": sm.get("backpressure", "block"),
            "capacity": sm.get("capacity", 0),
            "consumers": consumers_by_stream[stream],
        })
        ext_seen.add(stream)

    breakpoints: list[dict[str, Any]] = []
    for node in nodes:
        if node["breakpoint"]:
            breakpoints.append({
                "id": f"bp.R9.{node['id']}",
                "rule": "R9",
                "node": node["id"],
                "kind": "r9",
                "label": "R9 延迟打断点",
                "detail": f"{node['id']} 位于反馈闭环中，以 state + timer（{', '.join(node['timer']) or 'timer'}）打断双向订阅。",
            })
    for edge in edges:
        if edge["broken"]:
            breakpoints.append({
                "id": f"bp.broken.{edge['src']}.{edge['dst']}.{edge['stream']}",
                "rule": "V5-3",
                "node": edge["dst"],
                "edge": edge["id"],
                "kind": "broken",
                "label": f"断流断口 · {edge['stream']}",
                "detail": "上游有输出但下游无输入；连线标红并显示断口十字。",
            })

    node_ids = [n["id"] for n in nodes]
    edge_ids = [e["id"] for e in edges]
    loop_edge_ids = [e["id"] for e in edges if e["kind"] in ("back", "self")]
    r9_edge_ids = [e["id"] for e in edges if e["src"] in cycle_nodes and e["dst"] in cycle_nodes]
    timer_nodes = [n["id"] for n in nodes if n["timer"]]
    state_nodes = [n["id"] for n in nodes if n["state_schema"]]
    children_nodes = [str(b.get("id")) for b in bodies if b.get("children")]
    rule_targets: dict[str, dict[str, list[str]]] = {}
    for r in rules:
        rid = r.get("id", "")
        nodes_t, edges_t = [], []
        if rid in ("R1", "R2", "R6", "R7", "R12", "R13", "R15"):
            nodes_t = list(node_ids)
        elif rid == "R4":
            nodes_t = timer_nodes
        elif rid in ("R5", "R10", "R11", "R16"):
            nodes_t = children_nodes
        elif rid == "R8":
            nodes_t = state_nodes
        elif rid in ("R3", "R14"):
            edges_t = list(edge_ids)
            nodes_t = sorted({e["src"] for e in edges if e["id"] in edge_ids} | {e["dst"] for e in edges if e["id"] in edge_ids})
        elif rid == "R9":
            nodes_t = sorted(cycle_nodes)
            edges_t = r9_edge_ids
        rule_targets[rid] = {"nodes": nodes_t, "edges": edges_t}

    xs = [n["x"] for n in nodes] or [0.0]
    ys = [n["y"] for n in nodes] or [0.0]
    width = max(xs) + design.CARD_W + 60.0
    height = max(ys) + design.CARD_H + 120.0
    if edges:
        width = max(width, max(pt[0] for e in edges for pt in e["points"]) + 40.0)
        height = max(height, max(pt[1] for e in edges for pt in e["points"]) + 30.0)
    return {
        "bounds": {"x": 0.0, "y": 0.0, "w": float(width), "h": float(height)},
        "nodes": nodes,
        "edges": edges,
        "external": external,
        "breakpoints": breakpoints,
        "rule_targets": rule_targets,
        "rules": rules,
        "forms": forms,
        "stats": {
            "nodes": len(nodes),
            "edges": len(edges),
            "external": len(external),
            "breakpoints": len(breakpoints),
            "broken": sum(1 for e in edges if e["broken"]),
            "loops": len(loop_edge_ids),
            "rules": len(rules),
            "forms": len(forms),
        },
        "legend": [
            {"key": "port", "label": "端口断点（每条流独立插口）", "color": "#6ea8ff", "marker": "circle"},
            {"key": "r9", "label": "R9 延迟打断点（闭环）", "color": "#e0b341", "marker": "diamond"},
            {"key": "broken", "label": "断流断口（红色虚线 + ✕）", "color": "#e74c3c", "marker": "cross"},
            {"key": "schema", "label": "颜色=数据类型（同 schema 同色）", "color": "#a78bfa", "marker": "circle"},
            {"key": "kind", "label": "形状=事件种类（粒子同形）", "color": "#38bdf8", "marker": "diamond"},
            {"key": "family", "label": "端口标记=端口族（●标准 ◎定时 ◇池读 ◈池写 ■控制 ◌观测 ◍跨进程）", "color": "#c8d4e6", "marker": "ring"},
            {"key": "sem", "label": "线型 sem：实线 snapshot / 点线 delta / 虚线 command / 点划线 event", "color": "#c8d4e6", "sem": "command"},
        ],
    }
