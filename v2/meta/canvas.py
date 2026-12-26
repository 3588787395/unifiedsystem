"""元统一体 · 无穷画布（世界坐标、视口、层级、8 类图元、增量帧 diff）。

画布是元统一体的 ui 字段（v24.0 §1），不是独立组件。
渲染帧是数据不是代码：add / update / remove / move（v24.0 §2.3）。
几何布局/端口栏/正交走线在 v2/ui/canvas_design.py（纯布局，不改规则真值）。
"""
from __future__ import annotations

from typing import Any

from ..core.hash import digest
from ..ui import canvas_design as design

LAYERS: tuple[str, ...] = ("背景", "连线", "卡片", "浮层")
PRIMITIVES: tuple[str, ...] = ("矩形", "圆角矩形", "圆", "线段", "贝塞尔曲线", "文字", "进度条", "颜色")

CANVAS: dict[str, Any] = {
    "size": "infinite",
    "coordinate": "world",
    "layers": list(LAYERS),
    "primitives": list(PRIMITIVES),
}

CARD_W = design.CARD_W; CARD_H = design.CARD_H
CARD_GAP = 60.0

SIX_LABELS: tuple[tuple[str, str], ...] = (
    ("C1_产物存在", "C1产物"),
    ("C2_哈希一致", "C2哈希"),
    ("C3_测试通过", "C3测试"),
    ("C4_端到端数据", "C4端到端"),
    ("C5_快照恢复", "C5快照"),
    ("C6_删除检验", "C6删除"),
)

MODULE_LABELS = tuple(zip("M1 M2 M3 M4 M5 M6 M7 M8 M9 M10 M11".split(), "subscribe produce timer children snapshot migration observe view ui persist control".split()))


def layout(index: int) -> tuple[float, float]:
    """单卡默认位（兼容旧调用）；整图排布用 design.layout_positions。"""
    return design.X0 + (index % 4) * design.COL_STEP, design.Y0 + (index // 4) * design.ROW_STEP


def primitive(pid: str, layer: str, shape: str, x: float, y: float, **kw: Any) -> dict[str, Any]:
    item = {"id": pid, "layer": layer, "shape": shape, "x": x, "y": y}
    item.update(kw)
    return item


def bubble_primitives(bounds: dict[str, float]) -> list[dict[str, Any]]:
    """结界层次（v25.0）：最外 更画布 → 协议汽泡（最大）→ 色身（中）→ 生活环境（内）。"""
    x, y, w, h = bounds["x"], bounds["y"], bounds["w"], bounds["h"]
    return [
        primitive("bubble.protocol", "背景", "圆角矩形", x, y, w=w, h=h, stroke="#5b8def", strokeWidth=2.4, label="协议汽泡（R1–R16）", color="#0b1a33"),
        primitive("bubble.body", "背景", "圆角矩形", x + 22, y + 34, w=w - 44, h=h - 58, stroke="#4cc38a", strokeWidth=1.6, label="色身（ui 派生）", color="#0a1526"),
        primitive("bubble.life", "背景", "圆角矩形", x + 44, y + 64, w=w - 88, h=h - 112, stroke="#e0b341", strokeWidth=1.2, label="生活环境（T1–T7）", color="#081120"),
    ]


def gate_panel_primitives(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """闸门/开关覆盖面板（同步可视化）：逐体形态号、闸门过/不过、M1–M11 chip。"""
    x, y, w, line = 340.0, 112.0, 620.0, 13.0
    h = 22.0 + line * (len(rows) + 1)
    out = [primitive("gate.box", "浮层", "圆角矩形", x, y, w=w, h=h, color="#0b1422f2", stroke="#3a4a66", strokeWidth=1.2, label="闸门 / 开关（同步）")]
    for i, row in enumerate(rows):
        chips = " ".join(f"{m}{'●' if row['modules'].get(word) else '○'}" for m, word in MODULE_LABELS)
        out.append(primitive(f"gate.row.{row['id']}", "浮层", "文字", x + 10, y + 28 + i * line, text=f"{row['id']} {row['form']} 闸门{'过' if row['pass'] else '不过'}  {chips}", size=9.5, color="#c8d4e6"))
    return out


def card_primitives(body: dict[str, Any], ui_state: dict[str, Any], pos: tuple[float, float], status: dict[str, Any],
                    stream_meta: dict[str, dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """一张卡片 = 一个统一体；布局与端口栏委托给 ui.canvas_design（含 schema/端口族/事件视觉语法）。"""
    return design.card_primitives(body, ui_state, pos, status, SIX_LABELS, stream_meta=stream_meta)


def broken_link_primitives(src: str, stream: str, a: tuple[float, float]) -> list[dict[str, Any]]:
    """兼容旧调用：无下游断流画红虚线与断口。"""
    x1, y1 = a[0] + CARD_W, a[1] + CARD_H / 2
    return [
        primitive(f"broken.{src}->{stream}", "连线", "线段", x1, y1, x2=x1 + 46, y2=y1, stroke="#e74c3c", strokeWidth=2.4, dash=[6, 4]),
        primitive(f"broken.{src}->{stream}.text", "浮层", "文字", x1 + 4, y1 - 18, text=f"✖ 断流 {stream}", size=9, color="#e74c3c"),
    ]


def link_primitives(src: str, dst: str, a: tuple[float, float], b: tuple[float, float], particles: int, broken: bool = False) -> list[dict[str, Any]]:
    """单条连线兼容包装（整图连线用 design.route_edges 做正交避障）。"""
    x1, y1 = a[0] + CARD_W, a[1] + CARD_H / 2
    x2, y2 = b[0], b[1] + CARD_H / 2
    cx = (x1 + x2) / 2
    stroke = "#e74c3c" if broken else "#4b6bff"
    return [
        primitive(f"link.{src}->{dst}", "连线", "贝塞尔曲线", x1, y1, x2=x2, y2=y2, c1x=cx, c1y=y1, c2x=cx, c2y=y2, stroke=stroke, strokeWidth=2.4 if broken else 1.5 + min(particles, 8) * 0.3),
        primitive(f"particle.{src}->{dst}", "连线", "圆", cx, (y1 + y2) / 2, r=3 + min(particles, 6), color="#e74c3c" if broken else "#6ea8ff"),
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
