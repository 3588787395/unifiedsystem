"""元统一体 · 无穷画布（世界坐标、视口、层级、8 类图元、增量帧 diff）。

画布是元统一体的 ui 字段（v24.0 §1），不是独立组件。
渲染帧是数据不是代码：add / update / remove / move（v24.0 §2.3）。
"""
from __future__ import annotations

from typing import Any

from ..core.hash import digest

LAYERS: tuple[str, ...] = ("背景", "连线", "卡片", "浮层")
PRIMITIVES: tuple[str, ...] = ("矩形", "圆角矩形", "圆", "线段", "贝塞尔曲线", "文字", "进度条", "颜色")

CANVAS: dict[str, Any] = {
    "size": "infinite",
    "coordinate": "world",
    "layers": list(LAYERS),
    "primitives": list(PRIMITIVES),
}

CARD_W = 300.0
CARD_H = 200.0
CARD_GAP = 60.0


def layout(index: int) -> tuple[float, float]:
    """自由拓扑的默认位：世界坐标，按列排布（不重叠，洪特规则）。"""
    col = index % 4
    row = index // 4
    return float(160 + col * (CARD_W + CARD_GAP)), float(180 + row * (CARD_H + CARD_GAP))


def primitive(pid: str, layer: str, shape: str, x: float, y: float, **kw: Any) -> dict[str, Any]:
    item = {"id": pid, "layer": layer, "shape": shape, "x": x, "y": y}
    item.update(kw)
    return item


def bubble_primitives(bounds: dict[str, float]) -> list[dict[str, Any]]:
    """结界层次（v25.0）：最外 更画布 → 协议汽泡（最大）→ 色身（中）→ 生活环境（内）。"""
    x, y, w, h = bounds["x"], bounds["y"], bounds["w"], bounds["h"]
    out = [
        primitive("bubble.protocol", "背景", "圆角矩形", x, y, w=w, h=h, stroke="#5b8def", strokeWidth=3.0, label="协议汽泡（R1–R16）", color="#0b1a33"),
        primitive("bubble.body", "背景", "圆角矩形", x + 26, y + 40, w=w - 52, h=h - 66, stroke="#4cc38a", strokeWidth=2.0, label="色身（ui 派生）", color="#0a1526"),
        primitive("bubble.life", "背景", "圆角矩形", x + 52, y + 78, w=w - 104, h=h - 130, stroke="#e0b341", strokeWidth=1.5, label="生活环境（T1–T7）", color="#081120"),
    ]
    return out


def card_primitives(body: dict[str, Any], ui_state: dict[str, Any], pos: tuple[float, float], status: dict[str, Any]) -> list[dict[str, Any]]:
    """一张卡片 = 一个统一体（v17.0 §3.1 固定布局）。"""
    x, y = pos
    bid = body["id"]
    p = f"card.{bid}"
    elements = ui_state.get("elements", {})
    # 三态：绿=六件事全过；红=六件事有证据但未全过；灰=尚未验证（没有证据不能说完成，也不能说失败）
    verified = bool(status.get("verified"))
    green = bool(status.get("green"))
    if green:
        stroke, stroke_w = "#2ecc71", 2.0
    elif verified:
        stroke, stroke_w = "#e74c3c", 2.0
    else:
        stroke, stroke_w = "#6b7787", 1.5
    out = [
        primitive(f"{p}.frame", "卡片", "圆角矩形", x, y, w=CARD_W, h=CARD_H, color="#131a26", stroke=stroke, strokeWidth=stroke_w),
        primitive(f"{p}.title", "卡片", "文字", x + 14, y + 14, text=bid, size=15, color="#f2f5fa", weight="bold"),
        primitive(f"{p}.role", "卡片", "文字", x + 14, y + 38, text=str(body.get("role") or "—"), size=11, color="#9aa7bd"),
        primitive(f"{p}.test", "卡片", "圆", x + CARD_W - 22, y + 20, r=6, color="#2ecc71" if status.get("test_ok") else "#e0b341"),
        primitive(f"{p}.counts", "卡片", "文字", x + 14, y + 62, text=f"in {status.get('in', 0)}  out {status.get('out', 0)}", size=11, color="#8ea2c0"),
    ]
    for name in ("in_port", "out_port"):
        element = elements.get(name, {})
        px = x + 14 if name == "in_port" else x + CARD_W - 90
        label = element.get("display", "—")
        glyph = "○" if name == "in_port" else "●"
        out.append(primitive(f"{p}.{name}", "卡片", "文字", px, y + 84, text=f"{glyph} {label}", size=11, color="#d6deeb" if element.get("present") else "#4a5568"))
    state_element = elements.get("state", {}).get("display", "—")
    out.append(primitive(f"{p}.state", "卡片", "圆角矩形", x + 14, y + 106, w=CARD_W - 28, h=44, color="#0d1420", stroke="#2b3648", strokeWidth=1.0))
    out.append(primitive(f"{p}.state_text", "卡片", "文字", x + 22, y + 116, text=f"state: {state_element}", size=10, color="#7f8ea8" if elements.get("state", {}).get("present") else "#3b4657"))
    timer_display = elements.get("timer", {}).get("display", "—")
    footer = f"fn: {body.get('fn') or '—'}   timer: {timer_display}"
    out.append(primitive(f"{p}.footer", "卡片", "文字", x + 14, y + 166, text=footer, size=10, color="#8ea2c0"))
    if status.get("red"):
        out.append(primitive(f"{p}.warn", "浮层", "文字", x + 14, y + CARD_H + 6, text=f"⚠ {status.get('red_reason', '未完成')}", size=11, color="#e74c3c"))
    return out


def link_primitives(src: str, dst: str, a: tuple[float, float], b: tuple[float, float], particles: int) -> list[dict[str, Any]]:
    x1, y1 = a[0] + CARD_W, a[1] + CARD_H / 2
    x2, y2 = b[0], b[1] + CARD_H / 2
    cx = (x1 + x2) / 2
    return [
        primitive(f"link.{src}->{dst}", "连线", "贝塞尔曲线", x1, y1, x2=x2, y2=y2, c1x=cx, c1y=y1, c2x=cx, c2y=y2, stroke="#4b6bff", strokeWidth=1.5 + min(particles, 8) * 0.3),
        primitive(f"particle.{src}->{dst}", "连线", "圆", cx, (y1 + y2) / 2, r=3 + min(particles, 6), color="#6ea8ff"),
    ]


class Canvas:
    """增量渲染帧：维护上次渲染的图元表，只发变化。"""

    def __init__(self) -> None:
        self.primitives: dict[str, dict[str, Any]] = {}

    def frame(self, next_primitives: list[dict[str, Any]]) -> dict[str, Any]:
        nxt = {item["id"]: item for item in next_primitives}
        ops: list[dict[str, Any]] = []
        for pid, item in nxt.items():
            if pid not in self.primitives:
                ops.append({"op": "add", "primitive": item})
            elif self.primitives[pid] != item:
                ops.append({"op": "update", "primitive": item})
        for pid in self.primitives:
            if pid not in nxt:
                ops.append({"op": "remove", "id": pid})
        self.primitives = nxt
        return {"kind": "RenderFrame", "ops": ops, "primitives": len(nxt), "digest": digest(next_primitives)}

    def full(self) -> dict[str, Any]:
        return {"kind": "RenderFrame", "ops": [{"op": "add", "primitive": p} for p in self.primitives.values()], "primitives": len(self.primitives)}
