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

    def bind_source(self, source: Any) -> None:
        """绑定数据源（元统一体）：终端只向它索取已算好的展示数据，自己不做判断。"""
        self.source = source

    def respond(self, request: dict[str, Any]) -> dict[str, Any] | None:
        """处理界面请求：只转发给数据源，终端自身不计算（v24.0 §7.2）。"""
        kind = request.get("type")
        if kind == "hello":
            return None
        source = getattr(self, "source", None)
        if source is None:
            return None
        if kind == "detail":
            return source.detail_for(request.get("id", ""))
        if kind == "protocol-table":
            return source.protocol_table()
        return None


class TerminalBody:
    """term.display：显示端统一体（纯汇）。

    订阅 meta.render.frames + engine.runtime；不产出业务事件（只做搬运）。
    """

    id = "term.display"
    role = "显示角色"
    version = "1.0.0"

    def __init__(self, sink: ExportSink) -> None:
        self.sink = sink
        self.state: dict[str, Any] = {"frames": 0, "last_digest": "", "runtime": {}, "generated": [], "problems": [], "tests": []}

    def fn(self, body: Any, event: dict[str, Any], engine: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        kind = event.get("kind")
        if kind == FRAME_KIND:
            self.state["frames"] += 1
            self.state["last_digest"] = event.get("payload", {}).get("digest", "")
            self.sink.on_frame(event.get("payload", {}))
        elif kind == "RuntimeSample":
            self.state["runtime"] = event.get("payload", {})
            self.sink.collate(event.get("payload", {}))
        elif kind == "BodiesGenerated":
            # U11：元统一体发布的装配结果在这里被真实消费（只登记，不判断）
            payload = event.get("payload", {})
            self.state["generated"] = payload.get("generated", [])
            if payload.get("problems"):
                self.state["problems"] = payload.get("problems", [])
        elif kind == "ProblemEvent":
            # 元统一体校验失败时发布的 ProblemEvent：终端只登记，不计算
            self.state["problems"] = list(event.get("payload", {}).get("problems") or [])
        elif kind == "TestResultEvent":
            # T1/R41：test.runner 发布的测试结果在默认运行期有真实消费者；终端只登记最近 32 条，不计算
            tests = list(self.state.get("tests") or [])
            tests.append(dict(event.get("payload") or {}))
            self.state["tests"] = tests[-32:]
        return self.state, []


class _StaticHandler(http.server.SimpleHTTPRequestHandler):
    """静态文件 + 配置工作台 HTTP API（写入口在 Workbench，终端自身不计算）。"""

    def __init__(self, *args: Any, directory: str | None = None, **kw: Any) -> None:
        super().__init__(*args, directory=directory or str(STATIC), **kw)

    def log_message(self, *_args: Any) -> None:  # 静默
        return

    def _json(self, result: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path == "/api/canvas/primitives":
            term = getattr(self.server, "terminal", None)
            prims = term.all_primitives() if term is not None and hasattr(term, "all_primitives") else []
            self._json({"ok": True, "count": len(prims), "primitives": prims})
            return
        if path == "/api/debug/entot":
            term = getattr(self.server, "terminal", None)
            st = getattr(term, "state", {}) if term is not None else {}
            from ..seal.viz_template_check import last_template_test_results
            from ..runtime.definition_tests import last_definition_test_results
            from ..runtime.test_registry import registry_events
            rt = st.get("runtime") if isinstance(st.get("runtime"), dict) else {}
            events = []
            for i, t in enumerate(list(st.get("tests") or [])):
                events.append({"id": t.get("event_id") or f"test:{i}", "kind": t.get("kind") or "TestResultEvent", "subject": t.get("subject") or t.get("body_id") or "test",
                               "payload": t, "stream": "test.results", "queue": "terminal.tests", "consumer": "term.display", "outputs": []})
            for i, t in enumerate(last_definition_test_results()):
                events.append({"id": t.get("event_id") or f"definition:{i}", "kind": "TestResultEvent", "subject": t.get("body_id"), "payload": t,
                               "stream": "definition.tests", "queue": "spawn.gate", "consumer": t.get("body_id"), "outputs": []})
            for i, t in enumerate(last_template_test_results()):
                events.append({"id": f"template:{i}", "kind": "TestResultEvent", "subject": "meta.self", "payload": t,
                               "stream": "meta.self.tests", "queue": "pipeline.generate", "consumer": "meta.self"})
            events.extend(list(rt.get("event_trace") or []))
            self._json({"ok": True,
                        "E": {"events": events, "template_tests": last_template_test_results(), "definition_tests": last_definition_test_results(), "test_registry": registry_events(), "frames": st.get("frames", 0), "last_digest": st.get("last_digest", "")},
                        "N": {"engine": rt.get("counters") or {}, "timer": rt.get("timer"), "graph_version": rt.get("graph_version"), "frames": st.get("frames", 0), "last_digest": st.get("last_digest", ""), "timer_triggers": (rt.get("timer") or {}).get("fired") if isinstance(rt.get("timer"), dict) else None},
                        "O": {"generated": list(st.get("generated") or [])[:16], "fn_trace": rt.get("fn_trace") or [], "op_trace": rt.get("op_trace") or []},
                        "T": {"last_digest": st.get("last_digest", ""), "timer_samples": rt.get("timer"), "registered": (rt.get("timer") or {}).get("registered") if isinstance(rt.get("timer"), dict) else None},
                        "U": {"slots": rt.get("states") or {}, "canonical": ("L", "E", "C", "B", "S", "V")},
                        "P": {"ports": rt.get("ports") or [], "refs": rt.get("port_refs") or [], "errors": rt.get("port_errors") or []},
                        "F": {"fn_trace": rt.get("fn_trace") or []}})
            return
        if path == "/api/canvas/boundary":
            src = getattr(getattr(self.server, "sink", None), "source", None)
            self._json(src.boundary_state() if src is not None and hasattr(src, "boundary_state") else {"ok": False, "detail": "无元统一体数据源"})
            return
        if path in ("/api/workbench/state", "/api/workbench/config", "/api/workbench/designer", "/api/workbench/audit", "/api/workbench/layout", "/api/workbench/collab", "/api/workbench/dsl", "/api/workbench/views", "/api/workbench/search", "/api/workbench/commands", "/api/workbench/compile"):
            from urllib.parse import parse_qs, urlparse
            qs = parse_qs(urlparse(self.path).query)
            wb = getattr(self.server, "workbench", None)
            if wb is None:
                self._json({"ok": False, "detail": "workbench 未启用"}, 503)
            elif path == "/api/workbench/designer":
                self._json(wb.designer_state())
            elif path == "/api/workbench/audit":
                self._json(wb.audit_state())
            elif path == "/api/workbench/layout":
                self._json({"ok": True, **wb.layout_state()})
            elif path == "/api/workbench/collab":
                self._json(wb.collab("list"))
            elif path == "/api/workbench/dsl":
                self._json(wb.dsl("export"))
            elif path == "/api/workbench/views":
                self._json(wb.runtime_views())
            elif path == "/api/workbench/search":
                self._json(wb.search((qs.get("q") or [""])[0]))
            elif path == "/api/workbench/commands":
                self._json(wb.command_palette())
            elif path == "/api/workbench/compile":
                self._json(wb.compile_state())
            else:
                self._json(wb.state())
            return
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if not path.startswith("/api/workbench/"):
            self._json({"ok": False, "detail": "unknown endpoint"}, 404)
            return
        wb = getattr(self.server, "workbench", None)
        if wb is None:
            self._json({"ok": False, "detail": "workbench 未启用"}, 503)
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(length).decode("utf-8") or "{}") if length else {}
        except Exception as exc:
            self._json({"ok": False, "detail": f"JSON 解析失败: {exc}"}, 400)
            return
        try:
            if path == "/api/workbench/validate":
                result = wb.validate_payload(data)
                if not result.get("ok") and callable(getattr(self.server, "on_reject", None)):
                    self.server.on_reject()
                    result["visual_sync"] = True
            elif path == "/api/workbench/body":
                result = wb.designer_dispatch("put", data)
                if result.get("ok"):
                    result["pending_publish"] = True
                elif callable(getattr(self.server, "on_reject", None)):
                    self.server.on_reject()
                    result["visual_sync"] = True
            elif path == "/api/workbench/delete":
                result = wb.delete_body(str(data.get("id") or ""))
            elif path == "/api/workbench/test":
                result = wb.test_body(data.get("body") or data, streams=data.get("streams"))
            elif path == "/api/workbench/apply":
                result = wb.apply_existing()
            elif path == "/api/workbench/publish":
                result = wb.designer_dispatch("publish", {"body_id": str(data.get("id") or ""), "reason": str(data.get("reason") or "publish"),
                                                          "approvals": data.get("approvals"), "release_type": str(data.get("release_type") or "candidate"),
                                                          "release_notes": data.get("release_notes")})
                if result.get("ok") and callable(getattr(self.server, "on_apply", None)):
                    self.server.on_apply()
                    result["apply_requested"] = True
            elif path == "/api/workbench/rollback":
                result = wb.designer_dispatch("rollback", {"body_id": str(data.get("id") or ""), "reason": str(data.get("reason") or "rollback"),
                                                           "approvals": data.get("approvals")})
                if result.get("ok") and callable(getattr(self.server, "on_apply", None)):
                    self.server.on_apply()
                    result["apply_requested"] = True
            elif path == "/api/workbench/definitions":
                act = str(data.get("action") or "")
                payload = dict(data.get("payload") or {})
                if act == "publishDefinition":
                    result = wb.publish_body(str(payload.get("id") or ""), reason=str(payload.get("reason") or "publish"),
                                             approvals=payload.get("approvals"), release_type=str(payload.get("release_type") or "candidate"))
                else:
                    result = wb.definitions_api(act, payload)
                if result.get("ok") and act == "publishDefinition" and callable(getattr(self.server, "on_apply", None)):
                    self.server.on_apply()
                    result["apply_requested"] = True
            elif path == "/api/workbench/edge":
                result = wb.connect(str(data.get("from") or ""), str(data.get("to") or ""), data.get("stream"))
            elif path == "/api/workbench/layout":
                if data.get("action") == "add_layer": result = wb.add_layer(str(data.get("name") or ""), "add")
                elif data.get("action") == "delete_layer": result = wb.add_layer(str(data.get("name") or ""), "delete")
                else: result = wb.save_layout(data)
            elif path == "/api/workbench/refactor":
                result = wb.refactor(str(data.get("id") or ""), str(data.get("op") or ""), str(data.get("reason") or ""))
            elif path == "/api/workbench/collab":
                result = wb.collab(str(data.get("action") or "list"), data.get("payload") or {})
            elif path == "/api/workbench/artifact":
                result = wb.artifact_code(str(data.get("id") or ""))
            elif path == "/api/workbench/dsl":
                dact = str(data.get("action") or "export")
                result = wb.dsl(dact, data.get("payload") or {})
            elif path == "/api/workbench/expr":
                result = wb.expr_eval(str(data.get("expression") or ""))
            elif path == "/api/workbench/autofix":
                result = wb.autofix(data)
            elif path == "/api/workbench/ai_propose":
                result = wb.ai_propose(str(data.get("prompt") or ""))
            elif path == "/api/workbench/ai_decision":
                result = wb.ai_decide(str(data.get("decision") or "reject"), data.get("proposal"), actor=str(data.get("actor") or "user"), reason=str(data.get("reason") or ""))
            elif path == "/api/workbench/undo":
                result = wb.undo(actor=str(data.get("actor") or "user"))
            elif path == "/api/workbench/redo":
                result = wb.redo(actor=str(data.get("actor") or "user"))
            else:
                self._json({"ok": False, "detail": "unknown endpoint"}, 404)
                return
            self._json(result, 200 if result.get("ok") else 422)
        except Exception as exc:
            self._json({"ok": False, "detail": f"{type(exc).__name__}: {exc}"}, 500)


class TerminalServer:
    """传输层：静态页面（端口 P）+ WebSocket 渲染帧（端口 P+1）。

    浏览器页面通过 ?ws=<P+1> 得知 WebSocket 端口，避免让页面去猜。
    """

    def __init__(self, sink: ExportSink, host: str = "127.0.0.1", port: int = 8787,
                 workbench: Any = None, on_apply: Any = None, on_reject: Any = None) -> None:
        self.sink = sink
        self.host = host
        self.port = port
        self.ws_port = port + 1
        self.workbench = workbench
        self.on_apply = on_apply
        self.on_reject = on_reject
        self._http: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._ws_thread: threading.Thread | None = None

    def start(self) -> "TerminalServer":
        handler = lambda *a, **kw: _StaticHandler(*a, directory=str(STATIC), **kw)  # noqa: E731
        self._http = http.server.ThreadingHTTPServer((self.host, self.port), handler)
        self._http.workbench = self.workbench
        self._http.on_apply = self.on_apply
        self._http.on_reject = self.on_reject
        self._http.sink = self.sink
        self._http.terminal = self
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
                async for message in websocket:
                    request = json.loads(message)
                    reply = self.sink.respond(request)
                    if reply is not None:
                        await websocket.send(json.dumps(reply, ensure_ascii=False))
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
