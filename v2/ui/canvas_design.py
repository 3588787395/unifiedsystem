"""元统一体 ui · 画布可视布局与连线路由（纯函数）。

只负责几何：卡片/端口分层排布、正交走线、断点/断流标记、端口插口。
不读业务 state，不计算规则真值；真值全部由元统一体传入。
"""
from __future__ import annotations

import hashlib
from typing import Any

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


def card_primitives(
    body: dict[str, Any],
    ui_state: dict[str, Any],
    pos: tuple[float, float],
    status: dict[str, Any],
    six_labels: tuple[tuple[str, str], ...],
) -> list[dict[str, Any]]:
    """统一体卡片：清晰分隔的输入/输出端口栏 + 六件事 + 异常/断点徽标。"""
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
    out = [
        _primitive(f"{p}.frame", "卡片", "圆角矩形", x, y, w=CARD_W, h=CARD_H, color="#101824", stroke=stroke, strokeWidth=sw),
        _primitive(f"{p}.title", "卡片", "文字", x + 12, y + 9, text=bid, size=14, color="#f2f5fa", weight="bold"),
        _primitive(f"{p}.role", "卡片", "文字", x + 12, y + 28, text=f"{body.get('role') or '—'} · {('F%02d' % _form_no(body))}", size=10, color="#8ea2c0"),
        _primitive(f"{p}.test", "卡片", "圆", x + CARD_W - 18, y + 17, r=5, color=dot),
        _primitive(f"{p}.counts", "卡片", "文字", x + 12, y + 42, text=f"in {status.get('in', 0)}  out {status.get('out', 0)}", size=9, color="#6f83a2"),
    ]
    subs = [ _stream(i) for i in (body.get("subscribe") or []) ]
    prods = [ _stream(i) for i in (body.get("produce") or []) ]
    elements = ui_state.get("elements", {})
    in_present = bool(elements.get("in_port", {}).get("present", bool(subs)))
    out_present = bool(elements.get("out_port", {}).get("present", bool(prods)))
    # 端口栏：每端口独立一行，左右分栏 + 插口圆点，彻底消除文字重叠
    if not subs:
        out.append(_primitive(f"{p}.in_port.empty", "卡片", "文字", x + 12, port_center(pos, 0) - 6, text="○ 无输入", size=9, color="#4a5568" if in_present else "#3b4657"))
    for i, s in enumerate(subs[:7]):
        cy = port_center(pos, i)
        out.append(_primitive(f"{p}.in_port.{i}.dot", "卡片", "圆", x, cy, r=3.2, color="#6ea8ff" if in_present else "#3b4657"))
        out.append(_primitive(f"{p}.in_port.{i}", "卡片", "文字", x + 9, cy - 5, text=_clip(s, 18), size=PORT_FONT, color="#b9c9e0" if in_present else "#4a5568"))
    if not prods:
        out.append(_primitive(f"{p}.out_port.empty", "卡片", "文字", x + 142, port_center(pos, 0) - 6, text="无输出 ●", size=9, color="#4a5568" if out_present else "#3b4657"))
    for i, s in enumerate(prods[:7]):
        cy = port_center(pos, i)
        out.append(_primitive(f"{p}.out_port.{i}.dot", "卡片", "圆", x + CARD_W, cy, r=3.2, color="#2ecc71" if out_present else "#3b4657"))
        out.append(_primitive(f"{p}.out_port.{i}", "卡片", "文字", x + CARD_W - 9, cy - 5, text=_clip(s, 18), size=PORT_FONT, color="#b9c9e0" if out_present else "#4a5568", align="right"))
    state_el = elements.get("state", {})
    state_text = state_el.get("display", "—")
    out.append(_primitive(f"{p}.state", "卡片", "圆角矩形", x + 10, y + 174, w=CARD_W - 20, h=22, color="#0a111b", stroke="#243248", strokeWidth=1.0))
    out.append(_primitive(f"{p}.state_text", "卡片", "文字", x + 16, y + 180, text=_clip(f"state: {state_text}", 40), size=8.5, color="#7f8ea8" if state_el.get("present") else "#3b4657"))
    timer_display = elements.get("timer", {}).get("display", "—")
    out.append(_primitive(f"{p}.footer", "卡片", "文字", x + 12, y + 199, text=_clip(f"fn: {body.get('fn') or '—'} · T: {timer_display}", 45), size=8, color="#6f83a2"))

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
        out.append({
            "id": eid,
            "src": src,
            "dst": dst,
            "stream": stream,
            "points": pts,
            "kind": kind,
            "broken": bool(edge.get("broken")),
            "particles": int(edge.get("particles", 0)),
            "payload": edge.get("payload", ""),
            "backpressure": edge.get("backpressure", ""),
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
) -> list[dict[str, Any]]:
    """生成画布连线图元：正交多段线、端口断点、箭头、标签、断流断口。"""
    paths = route_paths(edges, bodies, positions)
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

    for path in paths:
        pts = path["points"]
        broken = path["broken"]
        loop = path["kind"] in ("back", "self")
        colour = "#e74c3c" if broken else ("#e0b341" if loop else "#4b6bff")
        eid = path["id"]
        width = 2.6 if broken or loop else 1.8
        for i in range(len(pts) - 1):
            ax, ay = pts[i]
            bx, by = pts[i + 1]
            pid = eid if i == 0 else f"{eid}.seg.{i}"
            out.append(_primitive(pid, "连线", "线段", ax, ay, x2=bx, y2=by, stroke=colour, strokeWidth=width, dash=[6, 4] if broken else None, stream=path["stream"], src=path["src"], dst=path["dst"]))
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
            label = path["stream"] if not broken else f"✕ 断流 {path['stream']}"
            if loop and not show_labels:
                label = f"R9 闭环 · {path['stream']}" if path["kind"] == "back" else f"回流 · {path['stream']}"
            lw = min(160, max(38, len(label) * 5.2 + 10))
            if abs(pts[best + 1][1] - pts[best][1]) < 2:
                lx, ly = mx - lw / 2, my - 12
            else:
                lx, ly = mx + 5, my - 6
            lx, ly = _place(lx, ly, lw)
            out.append(_primitive(f"{eid}.label.bg", "浮层", "圆角矩形", lx, ly, w=lw, h=12, color="#07101bf2", stroke=colour, strokeWidth=0.5))
            out.append(_primitive(f"{eid}.label", "浮层", "文字", lx + 4, ly + 1, text=label, size=8.2, color=colour))
        # 端点断点（插口）：来源/目的两侧各一个空心圆标记
        src = path["src"]; dst = path["dst"]; stream = path["stream"]
        for name, (px_, py_) in (("src", pts[0]), ("dst", pts[-1])):
            out.append(_primitive(f"port.{eid}.{name}", "浮层", "圆", px_, py_, r=4.2, color="#07101b", stroke=colour, strokeWidth=1.6))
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
