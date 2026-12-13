"""元统一体（≤660 行）：系统中唯一手写统一体。

    画布 = 这个统一体的 ui 字段（v24.0 §1）
    渲染 = 这个统一体 fn 的第 2 步（v24.0 §2）
    fn 三件事：1 处理配置变更 → 2 解释配置产渲染帧 → 3 按配置生成统一体
"""
from __future__ import annotations

from typing import Any

from ..core.hash import digest
from ..core.protocol import form_number
from ..seal.body_form import derive
from . import canvas as cv
from .assemble import assemble, flatten

CONFIG_EVENT = "ConfigChange"
FRAME_STREAM = "meta.render.frames"
GENERATED_STREAM = "meta.bodies.generated"
PROBLEM_STREAM = "meta.problems"

META_UI: dict[str, Any] = {
    "画布": cv.CANVAS,
    "卡片": {"title": True, "role": True, "in_port": True, "out_port": True, "state": True, "fn": True, "timer": True, "test_dot": True},
    "连线": {"贝塞尔曲线": True, "粒子": True},
}


class MetaBody:
    """meta.self：生成器 + 画布。

    身份   : meta.self
    契约   : fn(state, events) -> (state, events)
    状态   : 配置库 / 索引 / 变更历史 / 渲染状态 / 管线状态 / 证据
    订阅   : ConfigChangeEvent, EngineRuntimeEvent
    产出   : RenderFrameEvent, GeneratedEvent, ProblemEvent, TestResultEvent
    定时   : autovalidate 2s / autosave 30s
    子体   : []
    ui     : 无穷画布
    """

    id = "meta.self"
    role = "生成角色"
    version = "1.0.0"

    def __init__(self, resolver: Any, declared_streams: set[str]) -> None:
        self.resolver = resolver
        self.declared_streams = declared_streams
        self.canvas = cv.Canvas()
        self.state: dict[str, Any] = {
            "配置库": {},
            "索引": {},
            "变更历史": [],
            "渲染状态": {},
            "管线状态": {},
            "证据": {},
            "运行": {},
        }

    # ============================================================ fn（三件事）
    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        out: list[dict[str, Any]] = []
        kind = event.get("kind")
        if kind == CONFIG_EVENT:
            self._apply_config(event.get("payload", {}), event)
            out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": self._frame()})
            out.append({"stream": GENERATED_STREAM, "kind": "BodiesGenerated", "payload": self._generated()})
        elif kind == "RuntimeSample":
            self.state["运行"] = event.get("payload", {})
            out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": self._frame()})
        elif kind == "EvidenceUpdate":
            self.state["证据"].update(event.get("payload", {}).get("bodies", {}))
            out.append({"stream": FRAME_STREAM, "kind": "RenderFrame", "payload": self._frame()})
        elif kind == "TimerEvent":
            self.state["管线状态"]["autovalidate"] = event.get("payload", {}).get("ts")
        return self.state, out

    # ---------------------------------------------- 1. 处理配置变更
    def _apply_config(self, config: dict[str, Any], event: dict[str, Any]) -> None:
        self.state["配置库"] = config
        self.state["变更历史"].append({"seq": event.get("seq"), "ts": event.get("ts"), "digest": digest(config)})
        report = self.state["管线状态"].get("formation") or {}
        self.state["索引"] = {u.get("id"): {"form": f"F{form_number(u):02d}", "category": u.get("category")} for u in config.get("bodies", [])}
        self.state["管线状态"]["valid"] = bool(report.get("ok"))

    # ---------------------------------------------- 2. 解释配置 → 渲染帧
    def _frame(self) -> dict[str, Any]:
        return self.canvas.frame(self._primitives())

    def _primitives(self) -> list[dict[str, Any]]:
        config = self.state["配置库"] or {}
        bodies = config.get("bodies") or []
        tests = self.state.get("证据", {})
        runtime = self.state.get("运行", {}).get("counters", {})
        positions: dict[str, tuple[float, float]] = {}
        prims: list[dict[str, Any]] = []
        links: list[dict[str, Any]] = []
        for index, body in enumerate(bodies):
            bid = body.get("id", f"<{index}>")
            pos = (body.get("pos") or {}).get("xy") or cv.layout(index)
            positions[bid] = (float(pos[0]), float(pos[1]))
            ui_state = derive(body)
            evidence = tests.get(bid, {})
            counters = runtime.get(bid, {})
            six = evidence.get("six") or {}
            green = bool(six) and all(six.values())
            verified = bool(six)
            red_reason = ""
            if not verified:
                red_reason = "未验证（尚无六件事证据）"
            elif not green:
                failed = [k for k, ok in six.items() if not ok]
                red_reason = "六件事未过: " + ",".join(sorted(failed))
            status = {
                "green": green,
                "verified": verified,
                "red": bool(red_reason) and verified,
                "red_reason": red_reason or "六件事未全过",
                "test_ok": bool(evidence.get("test_ok")),
                "in": counters.get("in", 0),
                "out": counters.get("out", 0),
            }
            prims.extend(cv.card_primitives(body, ui_state, positions[bid], status))
        produced_by: dict[str, str] = {}
        for body in bodies:
            for item in body.get("produce") or []:
                produced_by.setdefault(item.get("stream", ""), body.get("id", ""))
        for body in bodies:
            for item in body.get("subscribe") or []:
                src = produced_by.get(item.get("stream", ""))
                dst = body.get("id", "")
                if src and dst in positions and src in positions:
                    links.extend(cv.link_primitives(src, dst, positions[src], positions[dst], self.state["运行"].get("counters", {}).get(src, {}).get("out", 0)))
        bounds = _bounds(positions, prims)
        return cv.bubble_primitives(bounds) + links + prims

    # ---------------------------------------------- 3. 生成统一体
    def _generated(self) -> dict[str, Any]:
        definitions = []
        problems = []
        for body in (self.state["配置库"] or {}).get("bodies", []):
            try:
                definition = assemble(body, self.resolver)
                definitions.append({"id": definition["id"], "version": definition["version"], "flat": len(flatten(definition))})
            except Exception as exc:  # 装配失败即问题事件，不静默
                problems.append({"id": body.get("id"), "detail": str(exc)})
        self.state["管线状态"]["generated"] = definitions
        self.state["管线状态"]["problems"] = problems
        return {"generated": definitions, "problems": problems}

    def push_frame(self) -> dict[str, Any]:
        """把一次渲染帧推入总线（配置变更后由调用方触发，同一事件驱动两条路）。"""
        return self._frame()


def _bounds(positions: dict[str, tuple[float, float]], prims: list[dict[str, Any]]) -> dict[str, float]:
    if not positions:
        return {"x": 60.0, "y": 60.0, "w": 900.0, "h": 520.0}
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    x0, y0 = min(xs) - 90, min(ys) - 110
    x1 = max(xs) + cv.CARD_W + 90
    y1 = max(ys) + cv.CARD_H + 90
    return {"x": x0, "y": y0, "w": max(x1 - x0, 600.0), "h": max(y1 - y0, 400.0)}
