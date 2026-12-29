"""元统一体运行宿主：fn 产出事件经真实 Engine 投递，显示终端为输出端外部消费者。"""
from __future__ import annotations

from typing import Any

from ..engine.bus import Bus
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from .render_frame import initial_meta_state, meta_fn


class MetaRuntime:
    def __init__(self) -> None:
        self.state = initial_meta_state()
        self.engine = Engine(Bus(), TimerHeap(), SnapshotStore(), lambda: 0.0)
        self.engine.bus.declare({"name": "render.frame", "schema": "RenderFrameEvent",
                                 "payloadSemantics": "snapshot", "version": "1.0.0",
                                 "backpressure": "block", "capacity": 4096})
        self.engine.bus.declare({"name": "body.generation", "schema": "BodyGenerationEvent",
                                 "payloadSemantics": "snapshot", "version": "1.0.0",
                                 "backpressure": "block", "capacity": 4096})
        self.last_frame: dict[str, Any] = {"ops": [], "frame_no": 0, "revision": None}
        self.frames: list[dict[str, Any]] = []

    def apply(self, event: dict[str, Any]) -> dict[str, Any]:
        new_state, outputs = meta_fn(self.state, [event])
        self.state = new_state
        frame = None
        for ev in outputs:
            stream = "render.frame" if ev["kind"] == "RenderFrameEvent" else "body.generation"
            env = self.engine._envelope("Event", ev["kind"], "meta", ev["payload"], self.engine.clock())
            self.engine.publish(stream, env)
            if ev["kind"] == "RenderFrameEvent":
                frame = ev["payload"]
        # 显示终端是引擎输出端外部消费者：从总线流消费渲染帧（不经过统一体）
        drained = self.engine.bus.streams["render.frame"].drain()
        if drained:
            payload = drained[-1]["payload"]
            self.last_frame = payload
            self.frames.append(payload)
            frame = payload
        return {"state": self.state, "frame": frame, "delivered_frames": len(drained),
                "events": outputs}


class TerminalConsumer:
    """固定显示终端（代码常数）：消费渲染帧图元操作，不包含业务语义。"""
    def __init__(self) -> None:
        self.primitives: dict[str, dict[str, Any]] = {}

    def consume(self, frame: dict[str, Any]) -> int:
        n = 0
        for op in frame.get("ops") or []:
            n += 1
            pid = op.get("id")
            if op.get("op") == "remove":
                self.primitives.pop(pid, None)
            elif op.get("op") in ("add", "update"):
                self.primitives[pid] = op.get("primitive") or {}
            elif op.get("op") == "move":
                if pid in self.primitives:
                    self.primitives[pid] = {**self.primitives[pid], "x": op.get("x"), "y": op.get("y")}
        return n
