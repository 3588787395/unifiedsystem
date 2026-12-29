"""P6 真实可交互自由设计工作台（新声明式 Program 管线后端 + 单页前端）。

不是静态演示/不是第二数据通道：
- 所有画布/检查器/操作按钮调用本进程会话 API；
- 编辑写入 ConfigTransaction 隔离候选目录并真实 compile_plan 校验；
- 运行按钮真实 spawn_program → Engine.publish/deliver → 读回六槽状态与总线条目；
- 发布/回滚走 ConfigTransaction.publish/rollback 原子换目录；
- 前端只渲染 API 返回的配置/计划/运行数据，视觉语法由 schema/端口约束/事件种类推导。
"""
from __future__ import annotations

import argparse
import copy
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml

from v2.meta.config_loader import load_config, stream_contracts
from v2.meta.config_transaction import ConfigTransaction
from v2.runtime.program_spawn import spawn_program

DEFAULT_PROGRAMS = Path(__file__).resolve().parent.parent / "resources" / "programs"
HTML_PATH = Path(__file__).resolve().parent.parent / "ui" / "program_workbench.html"


def _clean(node: Any) -> Any:
    if isinstance(node, list):
        return [_clean(x) for x in node]
    if isinstance(node, dict):
        return {k: _clean(v) for k, v in node.items() if not str(k).startswith("_") and k != "source"}
    return node


class WorkbenchSession:
    def __init__(self, config_dir: str | Path, programs_dir: str | Path | None = None) -> None:
        self.config_dir = Path(config_dir).resolve()
        self.programs_dir = Path(programs_dir).resolve() if programs_dir else DEFAULT_PROGRAMS
        self.txn = ConfigTransaction(self.config_dir, programs_dir=self.programs_dir)
        self.candidate = self.txn.begin()
        self.runtime: dict[str, Any] | None = None
        self.runtime_view: dict[str, Any] = {}
        self.last_issue: list[str] = []
        self.last_token: str | None = None

    # ------------------------------------------------------------ 配置/计划/运行视图
    def _safe_cfg(self) -> dict[str, Any]:
        try:
            return load_config(self.candidate.dir)
        except Exception:
            try:
                return load_config(self.config_dir)
            except Exception:
                return {"bodies": [], "streams": [], "events": []}

    def _plan_view(self, report: dict[str, Any]) -> dict[str, Any]:
        plan = report.get("plan") if report.get("ok") else None
        if plan is None:
            return {"units": [], "subscriptions": [], "timers": [], "hierarchy": [], "eliminations": []}
        return {
            "plan_hash": plan.plan_hash,
            "units": [{"id": u["id"], "path": u["path"], "depth": u["depth"], "parent": u["parent"],
                       "folded": u["folded"], "fn": u["definition"].get("fn"),
                       "params": u["definition"].get("params") or {},
                       "modules": u["definition"].get("modules") or {},
                       "folded_children": sorted((u.get("folded_children") or {}).keys())}
                      for u in plan.units],
            "subscriptions": list(plan.subscriptions),
            "timers": list(plan.timers),
            "hierarchy": list(plan.hierarchy),
            "eliminations": list(plan.eliminations),
        }

    def state(self) -> dict[str, Any]:
        report = self.candidate.validate()
        cfg = report.get("cfg") if report.get("ok") else self._safe_cfg()
        self.last_issue = list(report.get("issues") or [])
        canvas_bodies = [b for b in _clean(cfg.get("bodies") or []) if not (isinstance(b, dict) and isinstance(b.get("modules"), dict) and (b["modules"].get("ui") is False or b["modules"].get("view") is False))]
        try:
            from ..meta.visual import VisualTemplateError, build_stages, load_visual_templates
            templates = load_visual_templates()
            for b in canvas_bodies:
                try:
                    b["visual"] = build_stages(b, templates, self.runtime_view, self.last_issue, bool(report.get("ok")))
                except VisualTemplateError as exc:
                    b["visual"] = {"error": str(exc)}
        except Exception as exc:
            for b in canvas_bodies:
                b["visual"] = {"error": f"{type(exc).__name__}: {exc}"}
        return {
            "config_dir": str(self.config_dir),
            "bodies": _clean(cfg.get("bodies") or []),
            "canvas_bodies": canvas_bodies,
            "runtime_view_bodies": [b.get("id") for b in (cfg.get("bodies") or []) if isinstance(b, dict) and not (isinstance(b.get("modules"), dict) and b.get("modules", {}).get("view") is False)],
            "streams": _clean(cfg.get("streams") or []),
            "events": _clean(cfg.get("events") or []),
            "design": self._design_artifacts(),
            "validation": {"ok": bool(report.get("ok")), "issues": self.last_issue,
                           "plan_hash": report.get("plan_hash")},
            "plan": self._plan_view(report),
            "runtime": self.runtime_view,
            "last_token": self.last_token,
        }

    def _design_artifacts(self) -> dict[str, list[str]]:
        root = self.candidate.dir
        out: dict[str, list[str]] = {}
        for kind, sub in (("functions", "functions"), ("groups", "groups"), ("layers", "layers"), ("notes", "notes")):
            d = root / sub
            out[kind] = sorted(p.stem for p in d.glob("*.yaml")) if d.is_dir() else []
        events = root / "events"
        out["events"] = sorted(p.stem for p in events.glob("*.yaml")) if events.is_dir() else []
        return out

    def create_artifact(self, kind: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """右键空白新建：统一体/事件/流/函数/分组/层/便签均落到隔离候选配置目录的真实文件。"""
        payload = payload or {}
        if kind == "body":
            return self.create_body(payload)
        dirs = {"event": (Path("events"), "ev"), "stream": (Path("streams"), "stream"),
                "function": (Path("functions"), "fn"), "group": (Path("groups"), "group"),
                "layer": (Path("layers"), "layer"), "note": (Path("notes"), "note")}
        if kind not in dirs:
            return {"ok": False, "issues": [f"未知新建类型: {kind}"], "state": self.state()}
        sub, prefix = dirs[kind]
        existing = sorted((self.candidate.dir / sub).glob("*.yaml")) if (self.candidate.dir / sub).is_dir() else []
        n = len(existing) + 1
        name = str(payload.get("name") or f"{prefix}.{n}").strip()
        if not name or "/" in name or "\\" in name or ".." in name:
            return {"ok": False, "issues": ["名称非法"], "state": self.state()}
        target = self.candidate.dir / sub / f"{name}.yaml"
        target.parent.mkdir(parents=True, exist_ok=True)
        if kind == "event":
            data = {"kind": name, "category": "Event", "streams": [], "payload": {"type": "object"}}
        elif kind == "stream":
            data = {"name": name, "schema": "Sample", "payloadSemantics": "snapshot",
                    "version": "1.0.0", "backpressure": "block", "capacity": 1024}
        elif kind == "function":
            data = {"name": name, "kind": "OperatorResource", "version": "1.0.0",
                    "params": {}, "program": "声明式 Program 资源草稿（无业务 Python）"}
        elif kind == "group":
            data = {"name": name, "members": [], "pos": payload.get("pos") or {"x": 100, "y": 100}}
        elif kind == "layer":
            data = {"name": name, "order": n, "visible": True}
        else:
            data = {"name": name, "text": str(payload.get("text") or "便签"), "pos": payload.get("pos") or {"x": 100, "y": 100}}
        target.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        st = self.state()
        return {"ok": True, "issues": [], "artifact": {"kind": kind, "name": name}, "state": st}

    # ------------------------------------------------------------ 编辑/动作
    def _write_body(self, body: dict[str, Any]) -> dict[str, Any]:
        report = self.candidate.validate()
        cfg = report.get("cfg") if report.get("ok") else self._safe_cfg()
        self.candidate.write_body(_clean(body))
        return self.state()

    def upsert_body(self, body: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(body, dict) or not str(body.get("id") or ""):
            return {"ok": False, "issues": ["body.id 必填"]}
        try:
            self.candidate.write_body(_clean(body))
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        st = self.state()
        return {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}

    def update_body(self, body_id: str, patch: dict[str, Any]) -> dict[str, Any]:
        cfg = self._safe_cfg()
        body = next((b for b in cfg.get("bodies") or [] if b.get("id") == body_id), None)
        if body is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "state": self.state()}
        body = _clean(copy.deepcopy(body))
        if isinstance(patch.get("params"), dict):
            body.setdefault("params", {}).update(patch["params"])
        if "name" in patch:
            body.setdefault("ui", {})["title"] = patch["name"]
        if "subscribe_stream" in patch:
            subs = list(body.get("subscribe") or [])
            if subs:
                subs[0] = {**subs[0], "stream": patch["subscribe_stream"]}
            else:
                subs = [{"stream": patch["subscribe_stream"], "backpressure": "block"}]
            body["subscribe"] = subs
        if "backpressure" in patch and body.get("subscribe"):
            body["subscribe"][0]["backpressure"] = patch["backpressure"]
        if "produce_stream" in patch and body.get("produce"):
            body["produce"][0]["stream"] = patch["produce_stream"]
        if "pos" in patch:
            body["pos"] = patch["pos"]
        try:
            self.candidate.write_body(body)
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        st = self.state()
        return {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}

    def create_body(self, payload: dict[str, Any]) -> dict[str, Any]:
        bid = str(payload.get("id") or "").strip()
        if not bid:
            n = len(self._safe_cfg().get("bodies") or []) + 1
            bid = f"body.{n}"
            while any(b.get("id") == bid for b in self._safe_cfg().get("bodies") or []):
                n += 1
                bid = f"body.{n}"
        body = {
            "id": bid, "fn": "operator.window_guard", "version": "1.0.0",
            "params": {"limit": 5},
            "subscribe": [{"stream": "in", "backpressure": "block"}],
            "produce": [{"stream": "out", "payload": "snapshot"}],
            "ui": {"title": bid},
            "pos": payload.get("pos") or {"x": 120, "y": 120},
        }
        return self.upsert_body(body)

    def delete_body(self, body_id: str) -> dict[str, Any]:
        cfg = self._safe_cfg()
        if not any(b.get("id") == body_id for b in cfg.get("bodies") or []):
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "state": self.state()}
        target = self.candidate.dir / "bodies" / body_id
        import shutil
        if target.is_dir():
            shutil.rmtree(target)
        st = self.state()
        return {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}

    def run(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        try:
            rt = spawn_program(clock=lambda: float(payload.get("clock", 0.0)),
                               config_dir=self.candidate.dir, programs_dir=self.programs_dir)
            eng = rt["engine"]
            value = payload.get("value", 3)
            target = str(payload.get("stream") or "in")
            if target in eng.bus.streams:
                env = eng._envelope("Event", str(payload.get("kind") or "sample"), "workbench",
                                    {"value": value}, eng.clock())
                eng.publish(target, env)
            from v2.engine.engine import dispatch
            rounds = 0
            for _ in range(16):
                before = len(eng.event_trace)
                dispatch(eng, tick=False, max_rounds=4)
                rounds += 1
                if len(eng.event_trace) == before:
                    break
            out_events: list[dict[str, Any]] = []
            for rec in eng.event_trace:
                for delivery in (rec.get("deliveries") or []):
                    for item in (delivery.get("outputs") or []):
                        out_events.append({**item, "subject": delivery.get("consumer") or rec.get("subject")})
            def snap_state(obj: Any) -> Any:
                if isinstance(obj, dict):
                    return {k: snap_state(v) for k, v in obj.items() if k not in ("owner",)}
                if isinstance(obj, list):
                    return [snap_state(x) for x in obj]
                return obj
            def _visible(body: Any) -> bool:
                mods = (getattr(body, "definition", None) or {}).get("modules") if isinstance(getattr(body, "definition", None), dict) else None
                return not (isinstance(mods, dict) and (mods.get("view") is False or mods.get("observe") is False))
            states = {bid: snap_state(body.state) for bid, body in eng.bodies.items() if _visible(body)}
            visible_counters = {bid: c for bid, c in eng.counters.items() if bid in states}
            visible_traces = [rec for rec in eng.event_trace if any(d.get("consumer") in states for d in (rec.get("deliveries") or [])) or rec.get("subject") in states]
            self.runtime = rt
            self.runtime_view = {
                "loop_count": eng.loop_count, "graph_version": eng.graph_version,
                "rounds": rounds, "plan_hash": rt["plan"].plan_hash,
                "states": states,
                "counters": copy.deepcopy(visible_counters),
                "timer": eng.timer.stats(),
                "timer_entries": list(eng.timer._heap) if hasattr(eng.timer, "_heap") else [],
                "deliveries": len(visible_traces),
                "outputs": out_events,
                "trace_tail": copy.deepcopy(visible_traces[-8:]),
                "snapshot_ids": [s["body_id"] for s in eng.snapshot()],
            }
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        return {"ok": True, "issues": [], "state": self.state()}

    def publish(self) -> dict[str, Any]:
        try:
            res = self.candidate.publish()
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        if not res.get("ok"):
            return {"ok": False, "issues": res.get("issues") or ["发布校验失败"], "state": self.state()}
        self.last_token = res["token"]
        self.candidate = self.txn.begin()
        self.runtime = None
        self.runtime_view = {}
        st = self.state()
        return {"ok": True, "issues": [], "state": st}

    def rollback(self, token: str | None = None) -> dict[str, Any]:
        token = token or self.last_token
        if not token:
            return {"ok": False, "issues": ["无可回滚 token"], "state": self.state()}
        try:
            res = self.txn.rollback(token)
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        self.candidate = self.txn.begin()
        self.runtime = None
        self.runtime_view = {}
        self.last_token = None
        return {"ok": bool(res.get("ok")), "issues": [], "state": self.state()}


def make_handler(session: WorkbenchSession):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def _json(self, data: Any, code: int = 200) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")
        def _read(self) -> dict[str, Any]:
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw.decode("utf-8") or "{}")
            except Exception:
                data = {}
            return data if isinstance(data, dict) else {}
        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, HTML_PATH.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/state":
                self._json(session.state())
            else:
                self._json({"error": "not found"}, 404)
        def do_POST(self):
            data = self._read()
            if self.path == "/api/body":
                if "id" in data and str(data.get("id")) in {b.get("id") for b in session._safe_cfg().get("bodies") or []}:
                    out = session.update_body(str(data["id"]), data)
                elif "patch" in data and "id" in data:
                    out = session.update_body(str(data["id"]), data.get("patch") or {})
                else:
                    out = session.create_body(data) if data.get("new") else session.upsert_body(data)
            elif self.path == "/api/create":
                out = session.create_artifact(str(data.get("kind") or "body"), data)
            elif self.path == "/api/update":
                out = session.update_body(str(data.get("id")), data.get("patch") or {})
            elif self.path == "/api/delete":
                out = session.delete_body(str(data.get("id")))
            elif self.path == "/api/run":
                out = session.run(data)
            elif self.path == "/api/publish":
                out = session.publish()
            elif self.path == "/api/rollback":
                out = session.rollback(data.get("token"))
            else:
                out = {"ok": False, "issues": ["not found"]}
            self._json(out)
    return Handler


def serve(config_dir: str | Path, *, host: str = "127.0.0.1", port: int = 0,
          programs_dir: str | Path | None = None) -> tuple[ThreadingHTTPServer, WorkbenchSession, threading.Thread]:
    session = WorkbenchSession(config_dir, programs_dir)
    server = ThreadingHTTPServer((host, port), make_handler(session))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, session, thread


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--programs-dir", default=None)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), make_handler(WorkbenchSession(args.config_dir, args.programs_dir)))
    print(f"http://127.0.0.1:{args.port}/")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
