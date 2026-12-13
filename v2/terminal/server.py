"""显示终端：引擎输出端的消费者（与行情源是输入端生产者对称）。

它不是统一体（统一体不做 IO，v24.0 §7.1），只做一件事：
    接收渲染帧事件 → 通过 WebSocket 推给浏览器 → 浏览器画像素。
代码常数，写一次不改；不读配置、不访问业务 state、不做业务计算。
"""
from __future__ import annotations

import asyncio
import http.server
import json
import threading
from pathlib import Path
from typing import Any

import websockets

STATIC = Path(__file__).parent / "static"
FRAME_KIND = "RenderFrame"


class ExportSink:
    """渲染帧出口：终端自身只登记收到的帧，不做任何加工。"""

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []
        self.clients: set[Any] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.offline: bool = True

    def on_frame(self, frame: dict[str, Any]) -> None:
        self.frames.append(frame)
        if self.offline or self.loop is None:
            return
        payload = json.dumps({"kind": FRAME_KIND, "ops": frame.get("ops", []), "digest": frame.get("digest", "")}, ensure_ascii=False)
        asyncio.run_coroutine_threadsafe(self._broadcast(payload), self.loop)

    async def _broadcast(self, payload: str) -> None:
        dead = []
        for client in list(self.clients):
            try:
                await client.send(payload)
            except Exception:
                dead.append(client)
        for client in dead:
            self.clients.discard(client)

    def collate(self, runtime: dict[str, Any]) -> dict[str, Any]:
        """终端的 fn：订阅渲染帧 + 运行时样本，产出终端视图事件（不计算，只搬运）。"""
        return {
            "kind": FRAME_KIND,
            "frames_seen": len(self.frames),
            "runtime_keys": sorted(runtime),
        }


class TerminalBody:
    """term.display：显示端统一体（纯汇）。

    订阅 meta.render.frames + engine.runtime；不产出业务事件（只做搬运）。
    """

    id = "term.display"
    role = "显示角色"
    version = "1.0.0"

    def __init__(self, sink: ExportSink) -> None:
        self.sink = sink
        self.state: dict[str, Any] = {"frames": 0, "last_digest": "", "runtime": {}}

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        kind = event.get("kind")
        if kind == FRAME_KIND:
            self.state["frames"] += 1
            self.state["last_digest"] = event.get("payload", {}).get("digest", "")
            self.sink.on_frame(event.get("payload", {}))
        elif kind == "RuntimeSample":
            self.state["runtime"] = event.get("payload", {})
            self.sink.collate(event.get("payload", {}))
        return self.state, []


class _StaticHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, directory: str | None = None, **kw: Any) -> None:
        super().__init__(*args, directory=directory or str(STATIC), **kw)

    def log_message(self, *_args: Any) -> None:  # 静默
        return


class TerminalServer:
    """传输层：静态页面（端口 P）+ WebSocket 渲染帧（端口 P+1）。

    浏览器页面通过 ?ws=<P+1> 得知 WebSocket 端口，避免让页面去猜。
    """

    def __init__(self, sink: ExportSink, host: str = "127.0.0.1", port: int = 8787) -> None:
        self.sink = sink
        self.host = host
        self.port = port
        self.ws_port = port + 1
        self._http: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._ws_thread: threading.Thread | None = None

    def start(self) -> "TerminalServer":
        handler = lambda *a, **kw: _StaticHandler(*a, directory=str(STATIC), **kw)  # noqa: E731
        self._http = http.server.ThreadingHTTPServer((self.host, self.port), handler)
        self._thread = threading.Thread(target=self._http.serve_forever, daemon=True)
        self._thread.start()
        self._ws_thread = threading.Thread(target=self._run_ws, daemon=True)
        self._ws_thread.start()
        for _ in range(50):
            if self.sink.loop is not None:
                break
            threading.Event().wait(0.05)
        self.sink.offline = False
        return self

    def _run_ws(self) -> None:
        loop = asyncio.new_event_loop()
        self.sink.loop = loop
        asyncio.set_event_loop(loop)

        async def handler(websocket: Any, *_a: Any) -> None:
            self.sink.clients.add(websocket)
            try:
                await websocket.send(json.dumps({"kind": "Snapshot", "primitives": self.all_primitives(), "digest": ""}, ensure_ascii=False))
                async for _message in websocket:
                    pass
            except Exception:
                pass
            finally:
                self.sink.clients.discard(websocket)

        async def main() -> None:
            async with websockets.serve(handler, self.host, self.ws_port):
                await asyncio.Future()

        try:
            loop.run_until_complete(main())
        except Exception:
            self.sink.loop = None

    def all_primitives(self) -> list[dict[str, Any]]:
        """首屏同步：把已投递的帧按顺序重放成当前图元集合（只搬运，不计算）。"""
        state: dict[str, dict[str, Any]] = {}
        for frame in self.sink.frames:
            for op in frame.get("ops", []):
                if op.get("op") in ("add", "update"):
                    state[op["primitive"]["id"]] = op["primitive"]
                elif op.get("op") == "remove":
                    state.pop(op.get("id"), None)
        return list(state.values())

    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?ws={self.ws_port}"

    def stop(self) -> None:
        self.sink.offline = True
        if self._http is not None:
            self._http.shutdown()
