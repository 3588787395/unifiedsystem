"""显示终端：引擎输出端的消费者（与行情源是输入端生产者对称）。

它不是统一体（统一体不做 IO，v24.0 §7.1），只做一件事：
    接收渲染帧事件 → 通过 WebSocket 推给浏览器 → 浏览器画像素。
代码常数，写一次不改；不读配置、不访问业务 state、不做业务计算。
"""
from __future__ import annotations

import asyncio
import http.server
import json
import math
import threading
import time
from pathlib import Path
from typing import Any

import websockets

STATIC = Path(__file__).parent / "static"
FRAME_KIND = "RenderFrame"


class ExportSink:
    """渲染帧出口：终端自身只登记收到的帧，不做任何加工。

    帧历史有界（默认 128 帧），并维护图元索引，避免全量 RenderFrame 无界堆积；
    WebSocket 广播采用合并发送：慢客户端积压的多帧 ops 按序合并、不丢任何 add/update/remove，避免差分链断裂。
    """

    MAX_FRAMES = 128

    def __init__(self) -> None:
        self.frames: list[dict[str, Any]] = []
        self.frames_seen: int = 0
        self.primitives: dict[str, dict[str, Any]] = {}
        self.clients: set[Any] = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.offline: bool = True
        self._lock = threading.Lock()
        self._pending_ops: list[dict[str, Any]] = []
        self._pending_digest: str = ""
        self._scheduled: bool = False

    def __getstate__(self) -> dict[str, Any]:
        state = self.__dict__.copy()
        state.pop("_lock", None)
        state["loop"] = None
        state["clients"] = set()
        state["_scheduled"] = False
        state["_pending_ops"] = []
        state["_pending_digest"] = ""
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        self.__dict__.update(state)
        self._lock = threading.Lock()

    def _apply_frame(self, frame: dict[str, Any]) -> None:
        for op in frame.get("ops", []) or []:
            kind = op.get("op")
            if kind in ("add", "update"):
                prim = op.get("primitive")
                if isinstance(prim, dict) and prim.get("id") is not None:
                    self.primitives[str(prim["id"])] = prim
            elif kind == "remove":
                self.primitives.pop(str(op.get("id")), None)

    def on_frame(self, frame: dict[str, Any]) -> None:
        self._apply_frame(frame)
        self.frames.append(frame)
        if len(self.frames) > self.MAX_FRAMES:
            del self.frames[: len(self.frames) - self.MAX_FRAMES]
        self.frames_seen += 1
        if self.offline or self.loop is None:
            return
        with self._lock:
            self._pending_ops.extend(frame.get("ops", []) or [])
            self._pending_digest = str(frame.get("digest", ""))
            if self._scheduled:
                return
            self._scheduled = True
        try:
            asyncio.run_coroutine_threadsafe(self._flush_latest(), self.loop)
        except Exception:
            with self._lock:
                self._scheduled = False

    async def _flush_latest(self) -> None:
        while True:
            with self._lock:
                if not self._pending_ops:
                    self._scheduled = False
                    return
                ops, digest = self._pending_ops, self._pending_digest
                self._pending_ops, self._pending_digest = [], ""
            payload = json.dumps({"kind": FRAME_KIND, "ops": ops, "digest": digest}, ensure_ascii=False)
            await self._broadcast(payload)

    async def _broadcast(self, payload: str) -> None:
        dead = []
        for client in list(self.clients):
            try:
                await client.send(payload)
            except Exception:
                dead.append(client)
        for client in dead:
            self.clients.discard(client)

    def primitives_snapshot(self) -> list[dict[str, Any]]:
        with self._lock:
            return list(self.primitives.values())

    def collate(self, runtime: dict[str, Any]) -> dict[str, Any]:
        """终端的 fn：订阅渲染帧 + 运行时样本，产出终端视图事件（不计算，只搬运）。"""
        return {
            "kind": FRAME_KIND,
            "frames_seen": self.frames_seen,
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

    @staticmethod
    def _finite(value: Any) -> Any:
        if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
            return None
        if isinstance(value, dict):
            return {k: _StaticHandler._finite(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [_StaticHandler._finite(v) for v in value]
        return value

    def _json(self, result: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(self._finite(result), ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:  # noqa: N802
        note = getattr(self.server, "note_activity", None)
        if callable(note):
            note()
        path = self.path.split("?")[0]
        if path == "/api/canvas/primitives":
            term = getattr(self.server, "terminal", None)
            if term is not None and hasattr(term, "all_primitives"):
                prims = term.all_primitives()
            else:
                sink = getattr(self.server, "sink", None)
                prims = sink.primitives_snapshot() if sink is not None and hasattr(sink, "primitives_snapshot") else []
            self._json({"ok": True, "count": len(prims), "primitives": prims})
            return
        if path == "/api/debug/entot":
            term = getattr(self.server, "terminal", None)
            st = getattr(term, "state", {}) if term is not None else {}
            from ..seal.viz_template_check import last_template_test_results
            from ..runtime.definition_tests import last_definition_test_results
            from ..runtime.test_registry import registry_events
            rt = st.get("runtime") if isinstance(st.get("runtime"), dict) else {}
            from ..runtime.observation_window import observation_window_from_sample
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
            def _brief_ev(e: Any) -> dict[str, Any]:
                out = {k: e.get(k) for k in ("id", "kind", "subject", "stream", "queue", "consumer", "outputs")}
                pl = e.get("payload")
                try:
                    if len(json.dumps(pl, ensure_ascii=False, default=str)) <= 300:
                        out["payload"] = pl
                    elif isinstance(pl, dict):
                        out["payload"] = {"_keys": list(pl)[:10], "ok": pl.get("ok"), "all_ok": pl.get("all_ok")}
                except Exception:
                    out["payload"] = None
                return out
            brief_events = [_brief_ev(e) for e in events[-60:]]
            self._json({"ok": True,
                        "E": {"events": brief_events, "template_tests": last_template_test_results(), "definition_tests": last_definition_test_results(), "test_registry": registry_events(), "frames": st.get("frames", 0), "last_digest": st.get("last_digest", "")},
                        "N": {"observation": observation_window_from_sample(rt), "engine": rt.get("counters") or {}, "timer": rt.get("timer"), "graph_version": rt.get("graph_version"), "frames": st.get("frames", 0), "last_digest": st.get("last_digest", ""), "timer_triggers": (rt.get("timer") or {}).get("fired") if isinstance(rt.get("timer"), dict) else None},
                        "O": {"generated": list(st.get("generated") or [])[:16], "fn_trace": rt.get("fn_trace") or [], "op_trace": rt.get("op_trace") or []},
                        "T": {"last_digest": st.get("last_digest", ""), "timer_samples": rt.get("timer"), "registered": (rt.get("timer") or {}).get("registered") if isinstance(rt.get("timer"), dict) else None},
                        "U": {"slots": rt.get("states") or {}, "canonical": ("L", "E", "C", "B", "S", "V")},
                        "P": {"ports": rt.get("ports") or [], "refs": rt.get("port_refs") or [], "errors": rt.get("port_errors") or []},
                        "F": {"fn_trace": rt.get("fn_trace") or []}})
            return
        if path == "/api/debug/panels":
            from urllib.parse import parse_qs, urlparse
            from ..runtime.debug_panels import build_debug_panels, default_panel_prefs
            qs = parse_qs(urlparse(self.path).query)
            body = (qs.get("body") or [None])[0]
            production = (qs.get("production") or ["0"])[0] in ("1", "true", "True")
            term = getattr(self.server, "terminal", None)
            st = getattr(term, "state", {}) if term is not None else {}
            rt = st.get("runtime") if isinstance(st, dict) else None
            result = build_debug_panels(rt if isinstance(rt, dict) else {}, selected_body=body, prefs=default_panel_prefs(production))
            self._json({"ok": True, **result})
            return
        # 活的生命系统说明书：实时 AST 映射（只读）
        if path in ("/api/living-system/overview", "/api/living-system/functions", "/api/living-system/function"):
            from urllib.parse import parse_qs, urlparse
            from .. import living_system as life
            qs = parse_qs(urlparse(self.path).query)
            try:
                if path == "/api/living-system/overview":
                    force = (qs.get("refresh") or ["0"])[0] in ("1", "true", "True")
                    self._json(life.overview(force=force))
                elif path == "/api/living-system/functions":
                    self._json(life.query_functions(
                        q=(qs.get("q") or [""])[0],
                        ring=(qs.get("ring") or [""])[0],
                        tier=(qs.get("tier") or [""])[0],
                        status=(qs.get("status") or [""])[0],
                        improvement=(qs.get("improvement") or [""])[0],
                        files=(qs.get("files") or [""])[0],
                        page=(qs.get("page") or ["1"])[0],
                        page_size=(qs.get("page_size") or ["50"])[0],
                    ))
                else:
                    self._json(life.function_detail((qs.get("id") or [""])[0]))
            except Exception as exc:
                self._json({"ok": False, "detail": f"生命系统说明书生成失败: {type(exc).__name__}: {exc}"}, 500)
            return
        if path == "/api/canvas/boundary":
            src = getattr(getattr(self.server, "sink", None), "source", None)
            self._json(src.boundary_state() if src is not None and hasattr(src, "boundary_state") else {"ok": False, "detail": "无元统一体数据源"})
            return
        if path in ("/api/workbench/state", "/api/workbench/config", "/api/workbench/designer", "/api/workbench/audit", "/api/workbench/layout", "/api/workbench/collab", "/api/workbench/dsl", "/api/workbench/views", "/api/workbench/search", "/api/workbench/commands", "/api/workbench/compile", "/api/workbench/targets", "/api/workbench/review", "/api/workbench/control"):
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
            elif path == "/api/workbench/targets":
                self._json(wb.compile_targets())
            elif path == "/api/workbench/review":
                self._json(wb.designer_dispatch("review_state", {"id": (qs.get("id") or [""])[0]}))
            elif path == "/api/workbench/control":
                self._json(wb.control({"action": "status", "id": (qs.get("id") or [""])[0]}))
            else:
                self._json(wb.state())
            return
        if path in ("/", "/index.html"):
            suffix = self.path[len(path):]
            self.path = "/design_workbench/index.html" + suffix
        super().do_GET()

    def do_POST(self) -> None:  # noqa: N802
        note = getattr(self.server, "note_activity", None)
        if callable(note):
            note()
        path = self.path.split("?")[0]
        if not path.startswith("/api/workbench/") and path != "/api/definition":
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
            if path == "/api/definition":
                from ..meta.definition_api import DefinitionAPI
                from ..tools.program_workbench_app import DEFAULT_PROGRAMS, WorkbenchSession
                lock = getattr(self.server, "_definition_lock", None)
                if lock is None:
                    lock = threading.Lock()
                    self.server._definition_lock = lock
                with lock:
                    sess = getattr(self.server, "definition_session", None)
                    if sess is None:
                        sess = WorkbenchSession(Path(wb.config_dir), programs_dir=DEFAULT_PROGRAMS)
                        self.server.definition_session = sess
                    api = DefinitionAPI(sess, source=str(data.get("source") or "api"),
                                        actor=str(data.get("actor") or "terminal-user"))
                    result = api.call(str(data.get("method") or "runPipeline"), data)
                self._json(result, 200 if result.get("ok") else 422)
                return
            if path == "/api/workbench/validate":
                result = wb.designer_dispatch("validate", data)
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
                result = wb.designer_dispatch("delete", data)
            elif path == "/api/workbench/test":
                result = wb.designer_dispatch("test", data)
            elif path == "/api/workbench/apply":
                result = wb.designer_dispatch("apply", data)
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
            elif path == "/api/workbench/control":
                result = wb.control(data)
            elif path == "/api/workbench/definitions":
                result = wb.designer_dispatch("definitions", data)
                if result.get("ok") and str(data.get("action") or "") == "publishDefinition" and callable(getattr(self.server, "on_apply", None)):
                    self.server.on_apply()
                    result["apply_requested"] = True
            elif path == "/api/workbench/edge":
                result = wb.designer_dispatch("connect", data)
            elif path == "/api/workbench/layout":
                result = wb.designer_dispatch("layout", data)
            elif path == "/api/workbench/refactor":
                result = wb.designer_dispatch("refactor", data)
            elif path == "/api/workbench/collab":
                result = wb.designer_dispatch("collab", data)
            elif path == "/api/workbench/artifact":
                result = wb.designer_dispatch("artifact", data)
            elif path == "/api/workbench/dsl":
                result = wb.designer_dispatch("dsl", data)
            elif path == "/api/workbench/expr":
                result = wb.designer_dispatch("expr", data)
            elif path == "/api/workbench/autofix":
                result = wb.designer_dispatch("autofix", data)
            elif path == "/api/workbench/ai_propose":
                result = wb.designer_dispatch("ai_propose", data)
            elif path == "/api/workbench/ai_decision":
                result = wb.designer_dispatch("ai_decide", data)
            elif path == "/api/workbench/review_action":
                result = wb.designer_dispatch("review", data)
            elif path == "/api/workbench/undo":
                result = wb.designer_dispatch("undo", data)
            elif path == "/api/workbench/redo":
                result = wb.designer_dispatch("redo", data)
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
                 workbench: Any = None, on_apply: Any = None, on_reject: Any = None,
                 terminal: Any = None, on_wake: Any = None) -> None:
        self.sink = sink
        self.host = host
        self.port = port
        self.ws_port = port + 1
        self.workbench = workbench
        self.on_apply = on_apply
        self.on_reject = on_reject
        self.on_wake = on_wake
        self.terminal = terminal  # 真实 term.display 统一体；/api/debug/entot 读取它的运行期 state
        self._http: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._ws_thread: threading.Thread | None = None
        self._ws_server: Any = None
        self._ws_stop: asyncio.Event | None = None
        self.last_activity = 0.0
        self._activity_lock = threading.Lock()

    def note_activity(self) -> None:
        """标记外部交互；仅用于在活跃交互期恢复运行期观测采样，不改变引擎语义。"""
        with self._activity_lock:
            self.last_activity = time.monotonic()
        if callable(self.on_wake):
            self.on_wake()

    def activity_age(self) -> float:
        with self._activity_lock:
            return time.monotonic() - self.last_activity

    def _wake_driver(self) -> None:
        if callable(self.on_wake):
            self.on_wake()

    def start(self) -> "TerminalServer":
        handler = lambda *a, **kw: _StaticHandler(*a, directory=str(STATIC), **kw)  # noqa: E731
        self._http = http.server.ThreadingHTTPServer((self.host, self.port), handler)
        self._http.workbench = self.workbench
        self._http.on_apply = self.on_apply
        self._http.on_reject = self.on_reject
        self._http.sink = self.sink
        self._http.terminal = self.terminal if self.terminal is not None else self
        self._http.note_activity = self.note_activity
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
            self._wake_driver()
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
                self._wake_driver()

        async def main() -> None:
            async with websockets.serve(handler, self.host, self.ws_port) as server:
                self._ws_server = server
                self._ws_stop = asyncio.Event()
                await self._ws_stop.wait()

        try:
            loop.run_until_complete(main())
        except Exception:
            pass
        finally:
            self._ws_server = None
            self._ws_stop = None
            self.sink.loop = None
            try:
                loop.close()
            except Exception:
                pass

    def all_primitives(self) -> list[dict[str, Any]]:
        """首屏同步：返回按帧增量维护的当前图元集合（只搬运，不计算）。"""
        return self.sink.primitives_snapshot()

    def url(self) -> str:
        return f"http://{self.host}:{self.port}/?ws={self.ws_port}"

    def stop(self) -> None:
        self.sink.offline = True
        if self._http is not None:
            self._http.shutdown()
            self._http.server_close()
        loop = self.sink.loop
        if loop is not None and self._ws_stop is not None:
            try:
                loop.call_soon_threadsafe(self._ws_stop.set)
            except Exception:
                pass
        if self._ws_thread is not None and self._ws_thread.is_alive():
            self._ws_thread.join(timeout=2.0)
