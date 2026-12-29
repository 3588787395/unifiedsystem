"""b6a88e V1–V15 / 8121c1：大画布视口裁剪、增量重绘、终端可替换与无构建即时呈现支撑。

纯展示层工具，不持有业务状态、不建立第二条数据通道：输入始终是统一体/引擎已产出的图元。
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Callable, Iterable


def _bbox(p: dict[str, Any]) -> tuple[float, float, float, float]:
    x = float(p.get("x") or 0.0); y = float(p.get("y") or 0.0)
    if "x2" in p or "y2" in p:
        x2 = float(p.get("x2") or x); y2 = float(p.get("y2") or y)
        return min(x, x2), min(y, y2), max(x, x2), max(y, y2)
    w = float(p.get("w") or 0.0); h = float(p.get("h") or 0.0)
    r = float(p.get("r") or 0.0)
    return x - r, y - r, x + max(w, r), y + max(h, r)


def cull_primitives(primitives: Iterable[dict[str, Any]], viewport: tuple[float, float, float, float],
                    margin: float = 80.0) -> list[dict[str, Any]]:
    """视口裁剪：只返回可见（含边距）图元；用于 10000 体画布滚动。"""
    vx0, vy0, vx1, vy1 = viewport
    vx0 -= margin; vy0 -= margin; vx1 += margin; vy1 += margin
    out = []
    for p in primitives:
        x0, y0, x1, y1 = _bbox(p)
        if x1 < vx0 or x0 > vx1 or y1 < vy0 or y0 > vy1:
            continue
        out.append(p)
    return out


def virtual_rows(total: int, scroll_top: float, row_height: float, viewport_height: float,
                 overscan: int = 3) -> dict[str, Any]:
    """万级行的虚拟滚动窗口：渲染行数只与视口高度有关，O(1) 计算。"""
    if total < 0 or row_height <= 0 or viewport_height <= 0:
        raise ValueError("非法的虚拟滚动参数")
    first = max(0, int(scroll_top // row_height) - overscan)
    visible = int(viewport_height // row_height) + 2 * overscan + 1
    last = min(total, first + visible)
    return {"first": first, "last": last, "count": max(0, last - first), "total": total,
            "top_offset": first * row_height, "bottom_offset": max(0, total - last) * row_height}


class IncrementalCanvas:
    """增量重绘器：按图元 id 比较，只返回新增/变化图元与被移除 id；未变图元不重画。"""

    def __init__(self) -> None:
        self._last: dict[str, dict[str, Any]] = {}
        self.last_drawn_ids: list[str] = []
        self.last_removed_ids: list[str] = []

    def apply(self, primitives: Iterable[dict[str, Any]]) -> dict[str, Any]:
        nxt: dict[str, dict[str, Any]] = {}
        for p in primitives:
            pid = str(p.get("id") or "")
            if not pid:
                raise ValueError("图元缺少稳定 id，禁止增量比较")
            if pid in nxt:
                raise ValueError(f"图元 id 重复: {pid}")
            nxt[pid] = p
        drawn = [pid for pid, p in nxt.items() if self._last.get(pid) != p]
        removed = [pid for pid in self._last if pid not in nxt]
        self._last = nxt
        self.last_drawn_ids = drawn
        self.last_removed_ids = removed
        return {"drawn_ids": drawn, "removed_ids": removed, "unchanged": len(nxt) - len(drawn),
                "total": len(nxt)}


def render_primitives_terminal(primitives: Iterable[dict[str, Any]], *, width: int = 120, height: int = 30,
                               scroll_top: float = 0.0) -> str:
    """可替换终端渲染器：无需浏览器/编译，输入同一批图元产出文本画布。"""
    vp = (0.0, scroll_top, float(width), scroll_top + float(height))
    grid = [[" "] * width for _ in range(height)]
    shown = cull_primitives(primitives, vp, margin=0.0)
    for p in shown:
        x = int(float(p.get("x") or 0)); y = int(float(p.get("y") or 0) - scroll_top)
        text = str(p.get("text") or p.get("label") or p.get("shape") or "●")
        for i, ch in enumerate(text):
            if 0 <= y < height and 0 <= x + i < width and ch not in "\r\n":
                grid[y][x + i] = ch
    return "\n".join("".join(row).rstrip() for row in grid)


def terminal_adapters() -> dict[str, Callable[..., str]]:
    """返回同一图元协议的终端适配器集合（浏览器画布由页面原生 SVG/Canvas 消费同一图元 JSON）。"""
    def browser_json(primitives: Iterable[dict[str, Any]], **kw: Any) -> str:
        return json.dumps(list(primitives), ensure_ascii=False, sort_keys=True, **kw)
    return {"browser": browser_json, "terminal": render_primitives_terminal}


def verify_no_build_required(root: str | Path) -> dict[str, Any]:
    """三不需要静态边界：无打包/编译必需、首页只引用本地纯 JS/CSS、无外部构建产物依赖。"""
    root = Path(root)
    static = root / "v2" / "terminal" / "static"
    index = (static / "design_workbench" / "index.html").read_text(encoding="utf-8")
    js = (static / "design_workbench" / "workbench.js").read_text(encoding="utf-8")
    forbidden = ("webpack", "vite.config", "rollup.config", "babel.config", "tsconfig.json")
    build_files = [f for f in forbidden if (root / f).exists() or (static / f).exists()]
    external_scripts = []
    import re
    for m in re.finditer(r'<script[^>]+src="([^"]+)"', index):
        src = m.group(1)
        if src.startswith(("http://", "https://", "//")):
            external_scripts.append(src)
    local_refs = [m.group(1) for m in re.finditer(r'<script[^>]+src="([^"]+)"', index)]
    missing = [r for r in local_refs if not r.startswith(("http://", "https://", "//")) and not (static / r.lstrip("./")).exists()]
    return {"ok": not build_files and not external_scripts and not missing and bool(js.strip()),
            "build_files": build_files, "external_scripts": external_scripts, "missing_local_refs": missing}


def measure_latency_ms(fn: Callable[[], Any], rounds: int = 9) -> dict[str, Any]:
    """即时呈现/交互时延实测（毫秒），返回中位数与最大值。"""
    times = []
    for _ in range(max(1, rounds)):
        t0 = time.perf_counter(); fn(); times.append((time.perf_counter() - t0) * 1000.0)
    times.sort()
    return {"median_ms": round(times[len(times) // 2], 4), "max_ms": round(max(times), 4), "rounds": rounds}
