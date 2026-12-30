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
import math
import queue
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import yaml

from v2.meta.config_loader import load_config, stream_contracts
from v2.meta.config_transaction import ConfigTransaction
from v2.meta.interface_ops import InterfaceOpsMixin
from v2.runtime.program_spawn import spawn_program
from v2.resources.visual_grammar import FAMILY_COLORS, FAMILY_LABELS, function_family, normalize_functions

DEFAULT_PROGRAMS = Path(__file__).resolve().parent.parent / "resources" / "programs"
HTML_PATH = Path(__file__).resolve().parent.parent / "ui" / "program_workbench.html"
TERMINAL_PATH = Path(__file__).resolve().parent.parent / "ui" / "render_terminal.html"
MODULE_KEYS = ("subscribe", "produce", "timer", "children", "snapshot", "persist", "observe",
               "control", "migration", "ui", "view")
MODULE_DEPS = {"view": ["produce", "ui"], "control": ["produce"], "timer": ["produce"],
               "persist": ["snapshot"], "migration": ["snapshot"], "observe": ["subscribe"]}
MODULE_IMPACT = {"ui": "关闭后该统一体不进入画布", "view": "关闭后不生成视图入口",
                 "produce": "关闭后不能产出事件流", "subscribe": "关闭后不能接收事件",
                 "timer": "关闭后无主动定时触发", "children": "关闭后不显示子体嵌套",
                 "snapshot": "关闭后无法快照/恢复", "persist": "关闭后不持久化状态",
                 "observe": "关闭后不计入运行时观测", "control": "关闭后无外部控制入口",
                 "migration": "关闭后不参与折叠/提升等迁移"}


def _json_safe(node: Any) -> Any:
    """JSON 标准不允许 Infinity/NaN：SSE/HTTP 响应前转为字符串，避免浏览器 JSON.parse 失败。"""
    if isinstance(node, float):
        if math.isnan(node):
            return "nan"
        if math.isinf(node):
            return "inf" if node > 0 else "-inf"
        return node
    if isinstance(node, dict):
        return {str(k): _json_safe(v) for k, v in node.items()}
    if isinstance(node, (list, tuple)):
        return [_json_safe(x) for x in node]
    return node


def _json_dumps(node: Any) -> str:
    return json.dumps(_json_safe(node), ensure_ascii=False, allow_nan=False)


def _clean(node: Any) -> Any:
    if isinstance(node, list):
        return [_clean(x) for x in node]
    if isinstance(node, dict):
        return {k: _clean(v) for k, v in node.items() if not str(k).startswith("_") and k != "source"}
    return node


def _flatten_bodies(nodes: list[Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(items: list[Any]) -> None:
        for b in items or []:
            if isinstance(b, dict):
                out.append(b)
                walk(b.get("children") or [])

    walk(nodes)
    return out


def _timeout_ms(definition: Any) -> float | None:
    if not isinstance(definition, dict):
        return None
    ui = definition.get("ui") if isinstance(definition.get("ui"), dict) else {}
    vals: list[float] = []
    for key in ("timeout_ms", "timeout"):
        v = ui.get(key)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            vals.append(float(v))
    for f in (ui.get("functions") or []) if isinstance(ui.get("functions"), list) else []:
        if isinstance(f, dict):
            v = f.get("timeout_ms") or f.get("timeout")
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                vals.append(float(v))
    return min(vals) if vals else None


def _instrument_bodies(engine: Any) -> dict[str, list[dict[str, Any]]]:
    """运行态 FunctionTracer 剖面：只在工作台 run 会话内包装 body.fn，记录真实解释器语句/循环/耗时，不改语义。"""
    from v2.core.interpreter import EXEC_METRICS
    profiles: dict[str, list[dict[str, Any]]] = {}
    for body_id, body in getattr(engine, "bodies", {}).items():
        orig = getattr(body, "fn", None)
        if not callable(orig):
            continue
        def make_wrapper(fn: Any, bid: str):
            def wrapped(state: Any, events: Any) -> Any:
                metrics = {"execute_calls": 0, "statements": 0, "loop_iterations": 0}
                tok = EXEC_METRICS.set(metrics)
                t0 = time.perf_counter()
                try:
                    res = fn(state, events)
                finally:
                    EXEC_METRICS.reset(tok)
                elapsed = round((time.perf_counter() - t0) * 1000.0, 4)
                outs = res[1] if isinstance(res, tuple) and len(res) == 2 and isinstance(res[1], list) else []
                profiles.setdefault(bid, []).append({**metrics, "profile_elapsed_ms": elapsed, "out_count": len(outs)})
                return res
            return wrapped
        setattr(body, "fn", make_wrapper(orig, str(body_id)))
    return profiles


def _function_debug(sel_body: dict[str, Any] | None, selected: str, runtime: dict[str, Any]) -> dict[str, Any]:
    """FunctionTracer A/B/C/D：函数族声明、真实调用行、增量/交叉验证/V槽/迭代/降级与加速四层十项。"""
    body = sel_body if isinstance(sel_body, dict) else {}
    ui_funcs = normalize_functions(body)
    func_rows = []
    for f in ui_funcs:
        raw = f.get("raw") or {}
        fam = f["family"]
        impl = str(raw.get("implementation") or raw.get("accel") or "")
        layers = {
            "algorithm": bool(raw.get("incremental") or raw.get("cross_validated") or raw.get("algorithm") or fam in ("B", "C")),
            "implementation": bool(raw.get("implementation") or raw.get("warmup") or raw.get("simd") or raw.get("vectorized")),
            "architecture": bool(raw.get("architecture") or raw.get("batch") or raw.get("sharded")),
            "hardware": bool(raw.get("hardware") or raw.get("simd") or raw.get("avx") or raw.get("gpu")),
        }
        impl_set = ("vector", "simd", "jit", "native", "numba", "cython", "prealloc", "cache", "warmup")
        items = [
            {"name": "函数归类 A/B/C/D", "ok": fam in ("A", "B", "C", "D"), "detail": f"{f['name']} → {fam}"},
            {"name": "A 无隐式状态 / B 进 L 槽 / C 只读 V 槽", "ok": (fam == "A" or fam == "B" or fam == "C"), "detail": f"family={fam}"},
            {"name": "B 增量命中且交叉验证通过", "ok": (bool(raw.get("incremental") or fam == "B") and bool(raw.get("cross_validated") or raw.get("cross_validation") == "passed")) if fam == "B" else None, "detail": "增量/交叉验证"},
            {"name": "函数无副作用（纯函数）", "ok": not bool(raw.get("side_effects")), "detail": "只读输入，不写路由/定时/资源"},
            {"name": "不共享可变状态（C 用本统一体 V 槽）", "ok": not bool(raw.get("shared_mutable")), "detail": str(raw.get("view_source") or ("本统一体 V 槽" if fam == "C" else "无共享可变状态"))},
            {"name": "不修改引擎/不扩签名，跨模式共用", "ok": not bool(raw.get("engine_change")), "detail": "常数内核，签名冻结"},
            {"name": "热路径零分配/预热完成", "ok": bool(raw.get("zero_alloc") or raw.get("warmup")), "detail": str(raw.get("warmup") or raw.get("zero_alloc") or "未声明")},
            {"name": "生产热路径向量化/JIT/原生/SIMD/特化", "ok": bool(impl and any(k in impl.lower() for k in impl_set)), "detail": impl or "未声明"},
            {"name": "研究/生产分离且共享契约", "ok": bool(raw.get("paths") or raw.get("shared_contract")), "detail": str(raw.get("paths") or raw.get("shared_contract") or "未声明")},
            {"name": "不新增第二调度器/动态分发", "ok": not bool(raw.get("dynamic_dispatch")) and not bool(body.get("scheduler")), "detail": "由既有事件/定时驱动"},
        ]
        checklist = [{"name": it["name"], "ok": it["ok"], "detail": it["detail"]} for it in items]
        func_rows.append({"name": f["name"], "family": fam, "family_label": FAMILY_LABELS.get(fam, fam),
                          "color": FAMILY_COLORS.get(fam, "#94a3b8"),
                          "incremental_hit": raw.get("incremental") if isinstance(raw.get("incremental"), bool) else None,
                          "cross_validated": raw.get("cross_validated", raw.get("cross_validation") == "passed" if raw.get("cross_validation") else None),
                          "v_slot_source": str(raw.get("view_source") or ("本统一体 V 槽" if fam == "C" else "—")),
                          "declared_iterations": raw.get("iterations", "—"),
                          "declared_degraded": bool(raw.get("degraded")),
                          "layers": layers, "layers_source": "declaration（未独立 profiling）",
                          "checklist": [{"name": it["name"], "ok": it["ok"], "detail": it["detail"],
                                         "source": "declaration"} for it in checklist]})
    trace = runtime.get("op_trace") if isinstance(runtime.get("op_trace"), list) else []
    rows = []
    for rec in trace:
        if not isinstance(rec, dict):
            continue
        if selected and str(rec.get("body") or "") != selected:
            continue
        primary = func_rows[0] if func_rows else None
        rm = rec.get("runtime_metrics") if isinstance(rec.get("runtime_metrics"), dict) else {}
        rows.append({
            "function": primary["name"] if primary else str(body.get("fn") or "—"),
            "family": primary["family"] if primary else "?",
            "color": primary["color"] if primary else "#94a3b8",
            "callee": str(body.get("fn") or "—"), "body": rec.get("body"), "kind": rec.get("kind"),
            "input_event": rec.get("event_id"), "stream": rec.get("stream"),
            "state_before": rec.get("state_before"), "state_after": rec.get("state_after"),
            "state_diff": rec.get("state_diff") or {},
            "outputs": [o.get("kind") for o in (rec.get("outputs") or []) if isinstance(o, dict)],
            "elapsed_ms": rec.get("elapsed_ms", "—"),
            "incremental_hit": bool(primary and primary.get("incremental_hit")),
            "cross_validated": primary.get("cross_validated") if primary else "—",
            "v_slot_source": primary.get("v_slot_source") if primary else "—",
            "runtime_metrics": rm,
            "profile_source": rm.get("profile_source") or "none",
            "iterations": rm.get("loop_iterations") if rm else "—",
            "iterations_source": "runtime:interpreter_contextvar" if rm else "none",
            "statements": rm.get("statements") if rm else "—",
            "execute_calls": rm.get("execute_calls") if rm else "—",
            "timeout_degraded": bool(rm.get("degraded")) if rm else False,
        })
    return {"fn": str(body.get("fn") or "—"), "families": func_rows, "rows": rows[-30:],
            "family_legend": [{"family": k, "label": FAMILY_LABELS[k], "color": FAMILY_COLORS[k]} for k in ("A", "B", "C", "D")],
            "call_count": len(rows), "note": "FunctionTracer：函数族声明来自 ui.functions；调用行/状态前后/耗时/迭代/降级来自真实 op_trace + 运行态解释器剖面"}


class WorkbenchSession(InterfaceOpsMixin):
    def __init__(self, config_dir: str | Path, programs_dir: str | Path | None = None) -> None:
        self.config_dir = Path(config_dir).resolve()
        self.programs_dir = Path(programs_dir).resolve() if programs_dir else DEFAULT_PROGRAMS
        self.txn = ConfigTransaction(self.config_dir, programs_dir=self.programs_dir)
        self.candidate = self.txn.begin()
        self.runtime: dict[str, Any] | None = None
        self.runtime_view: dict[str, Any] = {}
        self.last_issue: list[str] = []
        self.last_token: str | None = None
        self.change_seq = 0
        self.changed_at_ms = 0.0
        self._subs: list[queue.Queue] = []
        self._sub_lock = threading.Lock()
        self._state_lock = threading.RLock()
        self._completion_cache: dict[str, Any] | None = None
        self._completion_key: tuple[int, str] | None = None
        self._last_generate_manifest: dict[str, Any] | None = None
        self._boundary_cache: dict[str, Any] | None = None
        self._boundary_key: tuple[int, str] | None = None
        self._render_rt: Any = None
        self.last_render_frame: dict[str, Any] = {"ops": [], "frame_no": 0, "revision": None}
        self.selected_id: str | None = None
        self._last_review: dict[str, Any] | None = None
        self._last_test: dict[str, Any] | None = None
        self._last_definition: dict[str, Any] | None = None
        self._last_audit_limit: int = 40
        self._completion_request: int = 0
        self._frame_subs: list[queue.Queue] = []
        self._frame_lock = threading.Lock()
        self._protocol_rt: Any = None
        self._protocol_sync_err: str | None = None
        self._ensure_ui()
        self._init_protocol_rt()
        self._sync_protocol_config()
        self._sync_render_config()
        self._schedule_completion_frame()

    def subscribe_frames(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=32)
        with self._frame_lock:
            self._frame_subs.append(q)
        return q

    def unsubscribe_frames(self, q: queue.Queue) -> None:
        with self._frame_lock:
            if q in self._frame_subs:
                self._frame_subs.remove(q)

    def _deliver_frame(self, frame: dict[str, Any]) -> None:
        if not frame:
            return
        self.last_render_frame = frame
        msg = {"frame": frame}
        with self._frame_lock:
            for q in list(self._frame_subs):
                try:
                    q.put_nowait(msg)
                except Exception:
                    pass

    def _init_protocol_rt(self) -> None:
        try:
            from ..meta.protocol_bodies import spawn_protocol_engine
            self._protocol_rt = spawn_protocol_engine(clock=lambda: time.time())
        except Exception as exc:
            self._protocol_rt = None
            self._protocol_sync_err = f"{type(exc).__name__}: {exc}"

    def _protocol_model(self, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
        cfg = cfg if isinstance(cfg, dict) else self._safe_cfg()
        bodies = []
        for b in cfg.get("bodies") or []:
            if not isinstance(b, dict):
                continue
            bodies.append({
                "id": b.get("id"), "role": b.get("role") or b.get("category") or "统一体",
                "version": b.get("version") or "1.0.0", "fn": b.get("fn"),
                "ui": b.get("ui") or {}, "pos": b.get("pos") or {"x": 80, "y": 80},
                "params": b.get("params") or {}, "modules": b.get("modules") or {},
                "subscribe": b.get("subscribe") or [], "produce": b.get("produce") or [],
            })
        streams = [str(x.get("name")) for x in (cfg.get("streams") or []) if isinstance(x, dict) and x.get("name")]
        # links: producer produce stream -> consumer subscribe stream
        links = []
        for src in bodies:
            for prod in src.get("produce") or []:
                stream = prod.get("stream") if isinstance(prod, dict) else None
                if not stream:
                    continue
                for dst in bodies:
                    if dst.get("id") == src.get("id"):
                        continue
                    for sub in dst.get("subscribe") or []:
                        if isinstance(sub, dict) and sub.get("stream") == stream:
                            links.append({"src": src.get("id"), "dst": dst.get("id"), "stream": stream})
        return {"bodies": bodies, "streams": streams, "links": links}

    def _sync_protocol_config(self, cfg: dict[str, Any] | None = None) -> None:
        """把工作台配置/操作作为 UserInputEvent 投递到真实 8 协议统一体引擎。"""
        if self._protocol_rt is None:
            return
        try:
            eng = self._protocol_rt["engine"]
            model = self._protocol_model(cfg)
            seq = self.change_seq + 1
            eng.publish("design.user_input", {
                "id": f"ui-sync-{seq}", "seq": seq, "category": "Event", "kind": "UserInputEvent",
                "subject": "workbench", "meta": {"stream": "design.user_input"},
                "payload": {"op": "sync", "model": model, "revision": self.change_seq},
            })
            # 同一引擎上同时驱动编译与测试协议体，使 8 体链路每次变更都完整级联。
            eng.publish("design.compile_request", {
                "id": f"ui-compile-{seq}", "seq": seq, "category": "Event", "kind": "CompileRequest",
                "subject": "workbench", "meta": {"stream": "design.compile_request"},
                "payload": {"model": model, "revision": self.change_seq},
            })
            eng.publish("design.test_request", {
                "id": f"ui-test-{seq}", "seq": seq, "category": "Event", "kind": "TestRequest",
                "subject": "workbench", "meta": {"stream": "design.test_request"},
                "payload": {"model": model, "revision": self.change_seq},
            })
            self._protocol_rt["dispatch"](tick=False)
            self._protocol_sync_err = None
        except Exception as exc:
            self._protocol_sync_err = f"{type(exc).__name__}: {exc}"

    def protocols(self) -> dict[str, Any]:
        if self._protocol_rt is None:
            return {"ok": False, "error": self._protocol_sync_err or "协议引擎未启动", "bodies": {}}
        eng = self._protocol_rt["engine"]
        states = {bid: copy.deepcopy(getattr(eng.bodies[bid], "state", {})) for bid in eng.bodies}
        return {
            "ok": self._protocol_sync_err is None,
            "error": self._protocol_sync_err,
            "engine": eng.stats(),
            "bodies": states,
            "counters": copy.deepcopy(eng.counters),
            "designer_revision": states.get("designer", {}).get("revision", 0),
            "validator_checks": states.get("validator", {}).get("checks", 0),
            "validator_problems": states.get("validator", {}).get("problems", []),
            "compiler_compiles": states.get("compiler", {}).get("compiles", 0),
            "renderer_snapshots": states.get("renderer", {}).get("snapshots", 0),
            "dashboard_frames": states.get("dashboard", {}).get("frames", 0),
            "log_total": states.get("log", {}).get("total", 0),
            "dynamic_graph_frames": states.get("dynamic_graph", {}).get("frames", 0),
            "test_requests": states.get("test_runner", {}).get("requests", 0),
        }

    def _ui_model(self) -> dict[str, Any]:
        """显示终端视图载荷：随 RenderFrame 同一 SSE 帧下发；浏览器不做业务/视觉推导。"""
        report = self.candidate.validate()
        ok = bool(report.get("ok"))
        issues = [str(x) for x in (report.get("issues") or [])]
        warnings = [str(x) for x in (report.get("warnings") or [])]
        cfg = _clean(report.get("cfg") if ok else self._safe_cfg())
        bodies = [b for b in (cfg.get("bodies") or []) if isinstance(b, dict)]
        flat = _flatten_bodies(bodies)
        ids = [str(b.get("id")) for b in flat if b.get("id")]
        selected = str(self.selected_id or "")
        if selected not in ids and not selected.startswith("protocol:"):
            selected = ids[0] if ids else ""
        sel_body = next((b for b in flat if str(b.get("id")) == selected), None)
        try:
            from ..meta.render_frame import (visual_profile, fn_style, PORT_FAMILY_LABELS, EVENT_SHAPE_LABELS,
                                             PROFILES, SCHEMA_COLORS, EVENT_SHAPES, PORT_MARKERS, SEM_LABELS,
                                             port_family, sem_dash)
            prof = visual_profile(sel_body) if sel_body else None
        except Exception:
            visual_profile = fn_style = None
            PORT_FAMILY_LABELS = EVENT_SHAPE_LABELS = {}
            PROFILES, SCHEMA_COLORS, EVENT_SHAPES, PORT_MARKERS, SEM_LABELS = {}, {}, {}, {}, {}
            port_family = sem_dash = None
            prof = None
        streams = []
        for s in cfg.get("streams") or []:
            if isinstance(s, dict):
                streams.append({"name": s.get("name"), "schema": s.get("schema") or "unknown",
                                "payloadSemantics": s.get("payloadSemantics") or "snapshot",
                                "backpressure": s.get("backpressure") or "block",
                                "capacity": s.get("capacity"), "version": s.get("version")})
        events = []
        for e in cfg.get("events") or []:
            if isinstance(e, dict):
                events.append({"kind": e.get("kind") or e.get("name"), "category": e.get("category"),
                               "streams": e.get("streams") or [], "payload": e.get("payload") if isinstance(e.get("payload"), dict) else {}})
            elif isinstance(e, str):
                events.append({"kind": e, "category": "Event", "streams": []})
        modules = {k: True for k in MODULE_KEYS}
        if sel_body and isinstance(sel_body.get("modules"), dict):
            modules.update({k: bool(v) for k, v in sel_body["modules"].items()})
        dep_warnings = []
        impact = []
        for m, deps in MODULE_DEPS.items():
            if modules.get(m, True):
                for d in deps:
                    if not modules.get(d, True):
                        dep_warnings.append(f"模块 {m} 依赖 {d}，但 {d} 已关闭")
        for m, enabled in modules.items():
            if not enabled:
                impact.append(f"{m}: {MODULE_IMPACT.get(m, '关闭')}")
        try:
            protocols = self.protocols()
        except Exception as exc:
            protocols = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "bodies": {}}
        audit = self.audit(limit=self._last_audit_limit)
        try:
            collab = self._collab_load()
        except Exception:
            collab = {"comments": [], "tasks": [], "changesets": [], "lock": None}
        runtime = self.runtime_view if isinstance(self.runtime_view, dict) else {}
        status = {
            "validation_ok": ok, "plan_hash": report.get("plan_hash"),
            "artifact_hash": (self._last_generate or {}).get("artifact_hash") if isinstance(self._last_generate, dict) else None,
            "publish_token": self.last_token, "change_seq": self.change_seq,
            "runtime_ok": bool(runtime), "selected": selected,
        }
        completion = self._completion_cache if isinstance(self._completion_cache, dict) else {
            "ok": None, "all_green": None, "checks": [], "note": "生活环境测试待运行"}
        blocked_ids = [b.get("id") for b in flat if b.get("id") and any(str(b.get("id")) in i for i in issues)]
        if issues and not blocked_ids:
            blocked_ids = [b.get("id") for b in flat if b.get("id")]
        boundary_status = {
            "protocol_ok": ok, "issues": issues,
            "blocked": blocked_ids,
            "life_ok": completion.get("all_green") if isinstance(completion, dict) else None,
        }
        # 调试可视化 E/N/O/T/U/P/F：全部来自真实运行数据，未运行明确显示“—”。
        outputs = runtime.get("outputs") if isinstance(runtime.get("outputs"), list) else []
        trace_tail = runtime.get("trace_tail") if isinstance(runtime.get("trace_tail"), list) else []
        counters = runtime.get("counters") if isinstance(runtime.get("counters"), dict) else {}
        states = runtime.get("states") if isinstance(runtime.get("states"), dict) else {}
        sel_state = states.get(selected) if isinstance(states.get(selected), dict) else {}
        sel_counter = counters.get(selected) if isinstance(counters.get(selected), dict) else {}
        ev_rows = []
        for rec in trace_tail[-8:]:
            if isinstance(rec, dict):
                ev_rows.append({"kind": rec.get("kind"), "subject": rec.get("subject"),
                                "status": "投递" if rec.get("deliveries") else "排队",
                                "deliveries": len(rec.get("deliveries") or [])})
        for out in outputs[:10]:
            if isinstance(out, dict):
                ev_rows.append({"kind": out.get("kind"), "subject": out.get("subject"), "status": "产出", "deliveries": 0})
        timer_stats = runtime.get("timer") if isinstance(runtime.get("timer"), dict) else {}
        timer_entries = runtime.get("timer_entries") if isinstance(runtime.get("timer_entries"), list) else []
        selected_ports = []
        if sel_body:
            for direction, key in (("subscribe", "subscribe"), ("produce", "produce")):
                for p in sel_body.get(key) or []:
                    if isinstance(p, dict):
                        sc = next((s for s in streams if s.get("name") == p.get("stream")), {}) or {}
                        fam = port_family(direction, sc, sel_body) if port_family else "A"
                        selected_ports.append({"direction": direction, "dir": direction, "stream": p.get("stream"),
                                               "family": fam, "marker": PORT_MARKERS.get(fam, "circle"),
                                               "backpressure": p.get("backpressure") or sc.get("backpressure") or "block",
                                               "schema": sc.get("schema") or p.get("schema") or "unknown",
                                               "semantics": sc.get("payloadSemantics") or "snapshot",
                                               "dash": sem_dash(sc.get("payloadSemantics") or "snapshot") if sem_dash else "solid"})
        debug_rows = []
        for out in outputs[:12]:
            if isinstance(out, dict):
                debug_rows.append({"fn": out.get("fn") or "—", "kind": out.get("kind") or "—",
                                   "subject": out.get("subject") or "—", "elapsed_ms": out.get("elapsed_ms", "—")})
        ft = _function_debug(sel_body, selected, runtime)
        debug = {
            "E": {"rows": ev_rows, "note": "事件全链路：trace_tail/outputs（真实运行）"},
            "N": {"loop_count": runtime.get("loop_count", "—"), "rounds": runtime.get("rounds", "—"),
                  "deliveries": runtime.get("deliveries", "—"), "graph_version": runtime.get("graph_version", "—"),
                  "plan_hash": runtime.get("plan_hash", "—"), "timer": timer_stats},
            "O": {"fn": sel_body.get("fn") if sel_body else "—", "state": sel_state, "counters": sel_counter},
            "T": {"stats": timer_stats, "entries": timer_entries},
            "U": {"slots": sel_state.get("six") if isinstance(sel_state.get("six"), dict) else {k: sel_state.get(k, "—") for k in ("L", "E", "C", "B", "S", "V")},
                  "state_bytes": len(json.dumps(sel_state, ensure_ascii=False)) if sel_state else "—"},
            "P": {"ports": selected_ports, "families": PORT_FAMILY_LABELS, "markers": {"A": "circle", "B": "triangle", "C": "square", "D": "diamond", "E": "hex", "F": "eye", "G": "chevron", "H": "double_square", "I": "cross"}},
            "F": {"fn": sel_body.get("fn") if sel_body else "—", "fn_style": fn_style(sel_body.get("fn")) if sel_body and fn_style else {},
                  "rows": debug_rows, "tracer": ft, "families": ft.get("families") or [],
                  "note": "FunctionTracer：函数族声明 + 真实 op_trace 调用行/状态前后/耗时/增量/V槽/迭代/降级/加速十项"},
            "ENOT_UPF": {"E": "事件", "N": "引擎", "O": "统一体", "T": "定时器", "U": "六槽", "P": "端口", "F": "函数"},
        }
        # AI 建议轻量镜像（不递归调用 state）。
        ai_sugs = []
        for b in flat:
            bid = b.get("id")
            if not b.get("ui"):
                ai_sugs.append({"id": f"ai-ui-{bid}", "title": f"为 {bid} 补充 UI 描述", "reason": "ui 必填", "body_id": bid})
            limit = (b.get("params") or {}).get("limit") if isinstance(b.get("params"), dict) else None
            if isinstance(limit, (int, float)) and limit <= 0:
                ai_sugs.append({"id": f"ai-limit-{bid}", "title": f"将 {bid} 的 limit 调整为 8", "reason": "窗口参数必须为正", "body_id": bid})
            mods = b.get("modules") if isinstance(b.get("modules"), dict) else {}
            if mods.get("view") is True and mods.get("produce") is False:
                ai_sugs.append({"id": f"ai-mod-{bid}", "title": f"为 {bid} 打开 produce 模块", "reason": "view 依赖 produce", "body_id": bid})
        if not ok:
            ai_sugs.append({"id": "ai-validate", "title": "按校验问题生成候选修正", "reason": "当前候选校验未通过", "body_id": None})
        ai_sugs = [s for s in ai_sugs if s["id"] not in getattr(self, "_rejected_ai", set())]
        body_index = []
        for b in bodies:
            bid = str(b.get("id"))
            prof_i = visual_profile(b) if visual_profile else {}
            body_index.append({"id": bid, "title": (b.get("ui") or {}).get("title") or bid,
                               "role": prof_i.get("role"), "class": prof_i.get("class"),
                               "shape": prof_i.get("shape"), "color": prof_i.get("border"),
                               "label": prof_i.get("label"), "glyph": prof_i.get("glyph") or "●", "fn": str(b.get("fn") or "—"),
                               "pos": b.get("pos") if isinstance(b.get("pos"), dict) else None,
                               "blocked": bid in boundary_status["blocked"]})
        legend = {
            "profiles": [{"class": k, "label": v["label"], "shape": v["shape"], "glyph": v["glyph"],
                          "border": v["border"], "accent": v["accent"]} for k, v in PROFILES.items()],
            "schemas": [{"name": k, "color": v, "schema": k} for k, v in SCHEMA_COLORS.items()],
            "events": [{"kind": k, "shape": v} for k, v in EVENT_SHAPES.items()],
            "ports": [{"family": k, "label": PORT_FAMILY_LABELS.get(k, k), "marker": PORT_MARKERS.get(k, "circle")} for k in ("A", "B", "C", "D", "E", "F", "G", "H", "I")],
            "sem": [{"name": k, "dash": v} for k, v in SEM_LABELS.items()],
        }
        inspector = {
            "kind": "protocol" if selected.startswith("protocol:") else ("body" if sel_body else "none"),
            "id": selected or None, "body": _clean(sel_body) if sel_body else None,
            "modules": modules, "module_keys": list(MODULE_KEYS), "module_deps": MODULE_DEPS,
            "module_impact": MODULE_IMPACT, "dependency_warnings": dep_warnings, "disable_impact": impact,
            "streams": streams, "events": events, "visual": prof,
            "state_schema": (sel_body.get("state") if isinstance(sel_body, dict) and isinstance(sel_body.get("state"), dict)
                             else {"schema": "", "version": (sel_body or {}).get("version", "1.0.0")}),
            "dsl": yaml.safe_dump(sel_body, allow_unicode=True, sort_keys=False) if sel_body else "",
            "protocol": (protocols.get("bodies") or {}).get(selected.split(":", 1)[1]) if selected.startswith("protocol:") else None,
            "stage_view": None,
        }
        try:
            tpl_name = str((sel_body or {}).get("visual_template") or "operator")
            templates0 = self._load_templates()
            tpl0 = templates0.get(tpl_name) if isinstance(templates0.get(tpl_name), dict) else {}
            from ..meta.visual import COMMON_ELEMENTS
            tpl_approvals = [x for x in (collab.get("template_approvals") or []) if isinstance(x, dict) and x.get("name") == tpl_name]
            inspector["template_info"] = {
                "name": tpl_name, "template": tpl0,
                "common": [{"id": cid, "label": cl} for cid, cl in COMMON_ELEMENTS],
                "inherited": list(tpl0.get("slots") or []),
                "extensions": list(((sel_body or {}).get("ui") or {}).get("extensions") or []),
                "inherited_readonly": True,
                "approvals": tpl_approvals,
                "required_approvals": 2,
                "note": "模板元素继承只读，不能删除；模板 ui 改动须至少 2 名不同审批人签署",
            }
        except Exception as exc:
            inspector["template_info"] = {"error": f"{type(exc).__name__}: {exc}"}
        try:
            if sel_body:
                from ..meta.visual import build_stages
                templates = self._load_templates()
                inspector["stage_view"] = build_stages(sel_body, templates, runtime, issues, ok)
        except Exception as exc:
            inspector["stage_view"] = {"error": f"{type(exc).__name__}: {exc}"}
        try:
            layout_path = Path(self.candidate.dir) / "layout.json"
            layout_data = json.loads(layout_path.read_text(encoding="utf-8")) if layout_path.is_file() else {}
        except Exception:
            layout_data = {}
        anoms: dict[str, list[dict[str, Any]]] = {}
        def _an(bid: str, code: str, level: str, text: str) -> None:
            anoms.setdefault(str(bid), []).append({"code": code, "level": level, "text": text})
        since = getattr(self, "_anomaly_since", None)
        if not isinstance(since, dict):
            since = {}; self._anomaly_since = since
        now = time.time(); test_failed_bids: set[str] = set()
        if isinstance(self._last_test, dict) and self._last_test.get("ok") is False:
            for lay in self._last_test.get("layers") or []:
                if isinstance(lay, dict) and not lay.get("ok"):
                    nm = str(lay.get("name") or ""); det = str(lay.get("detail") or "")
                    for b in flat:
                        bid0 = str(b.get("id") or "")
                        if bid0 and (bid0 == nm or bid0 in det):
                            test_failed_bids.add(bid0)
        producers_stream: dict[str, bool] = {}
        for b in flat:
            bid = str(b.get("id") or ""); ctr = counters.get(bid) if isinstance(counters.get(bid), dict) else {}
            cin = int(ctr.get("in", 0) or 0); cout = int(ctr.get("out", 0) or 0)
            rt = states.get(bid) if isinstance(states.get(bid), dict) else {}
            if cin > 0 and cout == 0:
                st0 = since.get(bid)
                if st0 is None:
                    since[bid] = now; st0 = now
                if now - float(st0) >= 3.0:
                    _an(bid, "no_output_3s", "red", "有输入无输出持续3s")
            else:
                since.pop(bid, None)
            timers = b.get("timer") if isinstance(b.get("timer"), list) else []
            if timers and bid in states and cin == 0:
                _an(bid, "timer_idle", "yellow", "定时空转")
            st_def = b.get("state") if isinstance(b.get("state"), dict) else {}
            if any(k not in ("schema", "version") for k in st_def) and (bid not in states or not states.get(bid)):
                _an(bid, "state_uninitialized", "red", "state未初始化")
            if bid in test_failed_bids:
                _an(bid, "test_failed", "red", "测试失败")
            if rt.get("timeout") is True or rt.get("expired") is True or rt.get("timer_overdue") is True:
                _an(bid, "timer_overdue", "yellow", "定时延迟")
            if cout > 0:
                for p0 in b.get("produce") or []:
                    if isinstance(p0, dict) and p0.get("stream"):
                        producers_stream[str(p0["stream"])] = True
        for b in flat:
            bid = str(b.get("id") or ""); ctr = counters.get(bid) if isinstance(counters.get(bid), dict) else {}
            cin = int(ctr.get("in", 0) or 0)
            for sub in b.get("subscribe") or []:
                if isinstance(sub, dict) and producers_stream.get(str(sub.get("stream"))) and cin == 0:
                    _an(bid, "stream_disconnect", "red", "流断开：上游有输出下游无输入")
        live_ids = {str(b.get("id") or "") for b in flat}
        for k in list(since):
            if k not in live_ids:
                since.pop(k, None)
        anomalies = {k: v for k, v in anoms.items() if v}
        workflow = {
            "issues": {"validation": {"ok": ok, "issues": issues, "warnings": warnings, "plan_hash": report.get("plan_hash")},
                       "anomalies": anomalies,
                       "completion": completion, "boundary": boundary_status},
            "tests": self._last_test or {"ok": None, "layers": [], "note": "尚未运行测试分层"},
            "definition_diff": self._last_review or {"ok": None, "definition_diff": [], "generate_diff": [], "risks": [], "note": "尚未运行审查"},
            "generate": self._last_generate or {"ok": None, "note": "尚未生成"},
            "timers": {"runtime": timer_stats, "entries": timer_entries,
                       "plan": (self._plan_view(report).get("timers") if ok else [])},
            "snapshots": {"runtime_ids": runtime.get("snapshot_ids") or [],
                          "rows": runtime.get("snapshot_rows") or [],
                          "tree_digest": runtime.get("snapshot_tree_digest"),
                          "versions": [{"id": b.get("id"), "version": (b.get("state") or {}).get("version") if isinstance(b.get("state"), dict) else b.get("version")} for b in flat]},
            "audit": audit,
            "collab": collab,
            "ai": {"suggestions": ai_sugs, "rejected": sorted(getattr(self, "_rejected_ai", set()))},
            "definition": self._last_definition or {"ok": None, "steps": [], "note": "尚未运行定义流水线"},
            "search": {"note": "Ctrl+K 调用 /api/search"},
        }
        return {
            "frame_title": "统一体可视化工作台 · RenderFrame 终端",
            "selected": selected or None,
            "inspector": inspector,
            "bodies": body_index,
            "streams": streams,
            "events": events,
            "validation": {"ok": ok, "issues": issues, "warnings": warnings, "plan_hash": report.get("plan_hash")},
            "anomalies": anomalies,
            "completion": completion,
            "boundary": boundary_status,
            "protocols": protocols,
            "bootstrap": self.bootstrap(),
            "engine": {
                "loop_count": runtime.get("loop_count", "—"), "rounds": runtime.get("rounds", "—"),
                "deliveries": runtime.get("deliveries", "—"), "graph_version": runtime.get("graph_version", "—"),
                "timer": timer_stats, "outputs": outputs[:8], "plan_hash": runtime.get("plan_hash", "—"),
                "trace_tail": trace_tail[-6:], "snapshot_ids": runtime.get("snapshot_ids") or [],
            },
            "debug": debug,
            "workflow": workflow,
            "legend": legend,
            "status": status,
            "layout": layout_data,
            "design": self._design_artifacts(),
            "modules": {"keys": list(MODULE_KEYS), "deps": MODULE_DEPS, "impact": MODULE_IMPACT},
        }

    def select(self, body_id: str | None) -> dict[str, Any]:
        self.selected_id = str(body_id or "") or None
        self._sync_render_config()
        return {"ok": True, "selected": self.selected_id, "frame": self.last_render_frame}

    def _sync_render_config(self) -> None:
        try:
            from ..meta.meta_runtime import MetaRuntime
            if self._render_rt is None:
                self._render_rt = MetaRuntime()
            cfg = _clean(self._safe_cfg())
            ui = self._ui_model()
            res = self._render_rt.apply({"kind": "ConfigChanged",
                                         "payload": {"config": cfg, "change_id": self.change_seq,
                                                     "ui": ui, "runtime": self.runtime_view,
                                                     "problems": ui.get("validation", {}).get("issues") or self.last_issue}})
            if res.get("frame"):
                self._deliver_frame(res["frame"])
        except Exception as exc:
            self.last_render_frame = {**self.last_render_frame, "ui_error": f"{type(exc).__name__}: {exc}"}

    def _sync_render_runtime(self) -> None:
        try:
            if self._render_rt is None:
                return
            ui = self._ui_model()
            res = self._render_rt.apply({"kind": "RuntimeEvent",
                                         "payload": {"runtime": self.runtime_view, "problems": self.last_issue,
                                                     "change_id": self.change_seq, "ui": ui}})
            if res.get("frame"):
                self._deliver_frame(res["frame"])
        except Exception as exc:
            self.last_render_frame = {**self.last_render_frame, "ui_error": f"{type(exc).__name__}: {exc}"}

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=16)
        with self._sub_lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._sub_lock:
            if q in self._subs:
                self._subs.remove(q)

    def completion(self) -> dict[str, Any]:
        with self._state_lock:
            report = self.candidate.validate()
            key = (self.change_seq, str(report.get("plan_hash") or ""))
            if self._completion_cache is not None and self._completion_key == key:
                return self._completion_cache
            from ..meta.completion import six_checks
            data = six_checks(self.candidate.dir, programs_dir=self.programs_dir)
            self._completion_cache = data
            self._completion_key = key
            return data

    def bootstrap(self) -> dict[str, Any]:
        if getattr(self, "_bootstrap_cache", None) is None:
            from ..meta.seed import bootstrap_report
            self._bootstrap_cache = bootstrap_report()
        return self._bootstrap_cache

    def boundary(self) -> dict[str, Any]:
        report = self.candidate.validate()
        key = (self.change_seq, str(report.get("plan_hash") or ""))
        if self._boundary_cache is not None and self._boundary_key == key:
            return self._boundary_cache
        from ..meta.boundary import boundary_gate
        data = boundary_gate(self.candidate.dir, programs_dir=self.programs_dir)
        self._boundary_cache = data
        self._boundary_key = key
        return data

    def _invalidate_results(self) -> None:
        """配置真实变化后，旧生成/审查/测试/完成度结果失效，避免继续展示旧绿灯。"""
        self._last_generate = None
        self._last_review = None
        self._last_test = None
        self._last_definition = None
        self._completion_cache = None
        self._boundary_cache = None

    def _publish_config_change(self) -> dict[str, Any]:
        with self._state_lock:
            self._invalidate_results()
            return self._publish_change_locked()

    def _publish_change(self) -> dict[str, Any]:
        with self._state_lock:
            return self._publish_change_locked()

    def _publish_change_locked(self) -> dict[str, Any]:
        self._ensure_ui()
        self._audit_event("change", {"seq": self.change_seq + 1})
        with self._sub_lock:
            self.change_seq += 1
            # 事件时间戳取配置变更发生时刻：服务端校验/编译/状态与渲染帧同步耗时计入
            # 全链路延迟窗口（不缩窄 <100ms 口径）。
            self.changed_at_ms = time.time() * 1000.0
            st = self.state()
            # 先驱动 8 协议统一体级联，再生成包含最新协议状态的渲染帧，最后广播 SSE。
            self._sync_protocol_config()
            self._sync_render_config()
            st["changed_at_ms"] = self.changed_at_ms
            msg = {"type": "state", "seq": self.change_seq, "event_ts_ms": self.changed_at_ms, "state": st}
            for q in list(self._subs):
                try:
                    q.put_nowait(msg)
                except Exception:
                    pass
        self._schedule_completion_frame()
        return st

    def _schedule_completion_frame(self) -> None:
        """后台计算完成六件事并只经 RenderFrame SSE 下发，不在前端开第二数据通道。"""
        self._completion_request = getattr(self, "_completion_request", 0) + 1
        gen = self._completion_request

        def work() -> None:
            time.sleep(0.05)
            try:
                with self._state_lock:
                    if gen != self._completion_request:
                        return
                    self.completion()
                    if gen != self._completion_request:
                        return
                    self._sync_render_config()
            except Exception:
                pass
        threading.Thread(target=work, daemon=True, name="completion-frame").start()

    # ------------------------------------------------------------ 配置/计划/运行视图
    def _load_templates(self) -> dict[str, Any]:
        from ..meta.visual import load_visual_templates
        import hashlib as _hashlib
        templates = load_visual_templates()
        override = self.candidate.dir / "visual_templates"
        if override.is_dir():
            try:
                def _norm_slot(x: Any) -> dict[str, str]:
                    sid = str(x.get("id"))
                    return {"id": sid, "label": str(x.get("label") if x.get("label") is not None else sid)}
                for tname, tpl in load_visual_templates(override).items():
                    if not isinstance(tpl, dict):
                        continue
                    ap = tpl.get("_approval") if isinstance(tpl.get("_approval"), dict) else {}
                    votes = ap.get("votes") if isinstance(ap.get("votes"), list) else []
                    aslots = ap.get("slots") if isinstance(ap.get("slots"), list) else []
                    tslots = tpl.get("slots") if isinstance(tpl.get("slots"), list) else []
                    if len({str(v) for v in votes}) < 2 or not aslots or not all(isinstance(x, dict) and str(x.get("id") or "").strip() for x in aslots):
                        continue
                    actual: list[dict[str, str]] = []
                    for aps in aslots:
                        match = next((x for x in tslots if isinstance(x, dict) and str(x.get("id")) == str(aps.get("id"))), None)
                        if not isinstance(match, dict):
                            actual = []
                            break
                        actual.append(_norm_slot(match))
                    if not actual:
                        continue
                    try:
                        digest = _hashlib.sha256(json.dumps(actual, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
                    except Exception:
                        continue
                    if str(ap.get("slots_hash") or "") != digest or [_norm_slot(x) for x in aslots] != actual:
                        continue
                    # 未获批准的继承槽位必须与全局只读模板完全一致（防篡改基底）
                    base_tpl = templates.get(tname) if isinstance(templates.get(tname), dict) else {}
                    base_by = {str(x.get("id")): x for x in (base_tpl.get("slots") or []) if isinstance(x, dict)}
                    out_by = {str(x.get("id")): x for x in tslots if isinstance(x, dict)}
                    approved_ids = {str(x.get("id")) for x in aslots}
                    if any(out_by.get(sid) != bs for sid, bs in base_by.items() if sid not in approved_ids):
                        continue
                    templates[tname] = tpl
            except Exception:
                pass
        return templates

    def _template_policy_issues(self, body: dict[str, Any]) -> list[str]:
        issues: list[str] = []
        ui = body.get("ui") if isinstance(body.get("ui"), dict) else {}
        for key in ("template_removed", "removed_template_slots", "delete_template_elements", "template_remove"):
            if ui.get(key):
                issues.append(f"模板继承元素只读，禁止删除/覆盖: ui.{key}")
        ext = ui.get("extensions")
        if ext is not None and not isinstance(ext, list):
            issues.append("ui.extensions 必须是扩展对象数组")
        elif isinstance(ext, list):
            tpl_name = str(body.get("visual_template") or ui.get("template") or "operator")
            tpl = self._load_templates().get(tpl_name) if isinstance(self._load_templates().get(tpl_name), dict) else {}
            inherited = {str(x.get("id")) for x in (tpl.get("slots") or []) if isinstance(x, dict)}
            for item in ext:
                if not isinstance(item, dict) or not str(item.get("id") or "").strip():
                    issues.append("ui.extensions 每项必须是含 id 的对象")
                elif str(item.get("id")) in inherited:
                    issues.append(f"模板继承元素只读，不能修改或删除: {item.get('id')}（只能新增扩展 id）")
        return issues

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
            from ..meta.visual import VisualTemplateError, build_stages
            templates = self._load_templates()
            from ..meta.boundary import derive_properties
            for b in canvas_bodies:
                try:
                    b["visual"] = build_stages(b, templates, self.runtime_view, self.last_issue, bool(report.get("ok")))
                    b["visual"]["properties"] = derive_properties(b)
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
                           "warnings": list(report.get("warnings") or []),
                           "plan_hash": report.get("plan_hash")},
            "plan": self._plan_view(report),
            "runtime": self.runtime_view,
            "last_token": self.last_token,
            "change_seq": self.change_seq,
            "changed_at_ms": self.changed_at_ms,
        }

    def _design_artifacts(self) -> dict[str, list[str]]:
        root = self.candidate.dir
        out: dict[str, Any] = {}
        singular = {"events": "event", "streams": "stream", "functions": "function", "groups": "group", "layers": "layer", "notes": "note"}
        out["items"] = []
        for kind in ("events", "streams", "functions", "groups", "layers", "notes"):
            d = root / kind
            names = sorted(p.stem for p in d.glob("*.yaml")) if d.is_dir() else []
            out[kind] = names
            for p in (sorted(d.glob("*.yaml")) if d.is_dir() else []):
                try:
                    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
                except Exception:
                    data = {}
                if not isinstance(data, dict):
                    data = {}
                item = {"kind": singular[kind], "name": str(data.get("name") or data.get("kind") or p.stem)}
                for k in ("pos", "text", "members", "summary", "order", "visible"):
                    if k in data:
                        item[k] = data[k]
                out["items"].append(item)
        log = root / "design-log.jsonl"
        rows: list[dict[str, Any]] = []
        if log.is_file():
            for line in log.read_text(encoding="utf-8").splitlines():
                try:
                    rows.append(json.loads(line))
                except Exception:
                    continue
        out["refactor_log"] = rows
        return out

    def create_artifact(self, kind: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self._push_undo()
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
        pos = payload.get("pos") or {"x": 100, "y": 100}
        if kind == "event":
            data = {"kind": name, "category": "Event", "streams": [], "payload": {"type": "object"}, "pos": pos}
        elif kind == "stream":
            data = {"name": name, "schema": "Sample", "payloadSemantics": "snapshot",
                    "version": "1.0.0", "backpressure": "block", "capacity": 1024, "pos": pos}
        elif kind == "function":
            data = {"name": name, "kind": "OperatorResource", "version": "1.0.0",
                    "params": {}, "summary": "声明式 Program 资源草稿（无业务 Python）", "pos": pos}
        elif kind == "group":
            data = {"name": name, "members": [], "pos": pos}
        elif kind == "layer":
            data = {"name": name, "order": n, "visible": True, "pos": pos}
        else:
            data = {"name": name, "text": str(payload.get("text") or "便签"), "pos": pos}
        target.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        st = self._publish_config_change()
        return {"ok": True, "issues": [], "artifact": {"kind": kind, "name": name}, "state": st}

    # ------------------------------------------------------------ 卡片右键操作
    def update_contract(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        kind = str(payload.get("kind") or "").strip(); patch = payload.get("patch") if isinstance(payload.get("patch"), dict) else {}
        orig = str(payload.get("name") or "").strip(); name = str(patch.get("name") or orig).strip()
        if kind not in ("stream", "event"):
            return {"ok": False, "issues": [f"不支持的契约类型: {kind}"], "state": self.state()}
        if not name or any(x in name for x in ("/", "\\", "..")):
            return {"ok": False, "issues": ["名称非法"], "state": self.state()}
        sub = "streams" if kind == "stream" else "events"
        old_path = self.candidate.dir / sub / f"{orig}.yaml" if orig else None
        target = self.candidate.dir / sub / f"{name}.yaml"
        try:
            old_data = yaml.safe_load(old_path.read_text(encoding="utf-8")) if old_path and old_path.is_file() else {}
        except Exception:
            old_data = {}
        data = old_data if isinstance(old_data, dict) else {}
        if kind == "stream":
            data = {**{"name": name, "schema": "Sample", "payloadSemantics": "snapshot", "version": "1.0.0",
                       "backpressure": "block", "capacity": 1024}, **data, "name": name}
            for key in ("schema", "payloadSemantics", "version", "backpressure"):
                if key in patch and patch[key] is not None:
                    data[key] = str(patch[key])
            if "payloadSemantics" in data and data["payloadSemantics"] not in ("snapshot", "delta", "command", "bypass"):
                return {"ok": False, "issues": [f"payloadSemantics 非法: {data['payloadSemantics']}"], "state": self.state()}
            if "backpressure" in data and data["backpressure"] not in ("block", "alert", "drop"):
                return {"ok": False, "issues": [f"backpressure 非法: {data['backpressure']}"], "state": self.state()}
            if "capacity" in patch:
                try:
                    cap = int(patch["capacity"])
                except Exception:
                    return {"ok": False, "issues": ["capacity 必须为整数"], "state": self.state()}
                if cap <= 0:
                    return {"ok": False, "issues": ["capacity 必须为正整数"], "state": self.state()}
                data["capacity"] = cap
        else:
            data = {**{"kind": name, "category": "Event", "streams": [], "payload": {"type": "object"}}, **data, "kind": name}
            if "category" in patch:
                data["category"] = str(patch["category"] or "Event")
            if "streams" in patch:
                raw = patch["streams"]
                if isinstance(raw, str):
                    raw = [x.strip() for x in raw.replace("，", ",").split(",") if x.strip()]
                if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
                    return {"ok": False, "issues": ["streams 必须为字符串列表"], "state": self.state()}
                data["streams"] = raw
            if "payload" in patch:
                raw = patch["payload"]
                if isinstance(raw, str):
                    try:
                        raw = json.loads(raw) if raw.strip() else {"type": "object"}
                    except Exception as exc:
                        return {"ok": False, "issues": [f"payload JSON 非法: {exc}"], "state": self.state()}
                if not isinstance(raw, dict):
                    return {"ok": False, "issues": ["payload 必须为 JSON 对象"], "state": self.state()}
                data["payload"] = raw
        self._push_undo()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        if old_path and old_path != target and old_path.is_file():
            try:
                old_path.unlink()
            except Exception:
                pass
        self._audit_event("contract.update", {"kind": kind, "name": name})
        st = self._publish_config_change()
        return {"ok": True, "issues": [], "contract": {"kind": kind, "name": name}, "state": st}

    def _log_refactor(self, op: str, body_id: str, **extra: Any) -> None:
        row = {"op": op, "body_id": body_id, **extra}
        log = self.candidate.dir / "design-log.jsonl"
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    @staticmethod
    def _find_in_tree(bodies: list[dict[str, Any]], body_id: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
        def walk(nodes: list[dict[str, Any]], parent: dict[str, Any] | None):
            for b in nodes or []:
                if not isinstance(b, dict):
                    continue
                if b.get("id") == body_id:
                    return b, parent
                got = walk(b.get("children") or [], b)
                if got[0] is not None:
                    return got
            return None, None
        return walk(bodies, None)

    def _write_body_tree(self, body: dict[str, Any]) -> None:
        self.candidate.write_body(_clean(copy.deepcopy(body)))

    def body_op(self, op: str, body_id: str | None = None, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        self._push_undo()
        payload = payload or {}
        reason = str(payload.get("reason") or "").strip()
        cfg = self._safe_cfg()
        bodies = cfg.get("bodies") or []
        if op == "view_problems":
            issues = list(self.last_issue)
            mine = [i for i in issues if body_id and str(body_id) in i] or issues
            return {"ok": True, "issues": [], "detail": {"body_id": body_id, "problems": mine or ["无问题"]}, "state": self.state()}
        if not body_id:
            return {"ok": False, "issues": ["缺少 body_id"], "state": self.state()}
        body, parent = self._find_in_tree(bodies, body_id)
        if body is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "state": self.state()}
        root = body
        for top in bodies:
            if top is body or self._find_in_tree([top], body_id)[0] is not None:
                root = top
                break
        detail: dict[str, Any] = {}
        if op == "view_snapshot":
            rt = (self.runtime_view.get("states") or {}).get(body_id) or {}
            detail = {"body_id": body_id, "version": body.get("version", "1.0.0"),
                      "snapshot_version": (body.get("state") or {}).get("version") if isinstance(body.get("state"), dict) else body.get("version", "1.0.0"),
                      "state": rt, "counters": (self.runtime_view.get("counters") or {}).get(body_id) or {}}
            return {"ok": True, "issues": [], "detail": detail, "state": self.state()}
        if op in ("fold", "expand", "toggle_fold"):
            ui = dict(body.get("ui") or {})
            folded = bool(ui.get("folded"))
            ui["folded"] = (not folded) if op == "toggle_fold" else (op == "fold")
            body["ui"] = ui
            self._write_body_tree(root)
            self._log_refactor(op, body_id, folded=ui["folded"], replay_compatible=True, reason=reason)
            return {"ok": True, "issues": [], "detail": {"folded": ui["folded"]}, "state": self._publish_config_change()}
        if op in ("disable", "enable", "toggle_disabled"):
            ui = dict(body.get("ui") or {})
            dis = bool(ui.get("disabled"))
            ui["disabled"] = (not dis) if op == "toggle_disabled" else (op == "disable")
            body["ui"] = ui
            self._write_body_tree(root)
            self._log_refactor(op, body_id, disabled=ui["disabled"], reason=reason)
            return {"ok": True, "issues": [], "detail": {"disabled": ui["disabled"]}, "state": self._publish_config_change()}
        if op in ("breakpoint", "toggle_breakpoint"):
            ui = dict(body.get("ui") or {})
            ui["breakpoint"] = (not bool(ui.get("breakpoint"))) if op == "toggle_breakpoint" else bool(payload.get("on", True))
            body["ui"] = ui
            self._write_body_tree(root)
            self._log_refactor(op, body_id, breakpoint=ui["breakpoint"], reason=reason)
            return {"ok": True, "issues": [], "detail": {"breakpoint": ui["breakpoint"]}, "state": self._publish_config_change()}
        if op == "copy":
            idx = 1
            existing_ids = set()
            def collect(nodes):
                for n in nodes or []:
                    if isinstance(n, dict):
                        existing_ids.add(n.get("id")); collect(n.get("children") or [])
            collect(bodies)
            new_id = f"{body_id}.copy{idx}"
            while new_id in existing_ids:
                idx += 1; new_id = f"{body_id}.copy{idx}"
            clone = _clean(copy.deepcopy(body))
            def rename(node, new_root_id="", suffix=""):
                if not isinstance(node, dict):
                    return
                old = node.get("id")
                node["id"] = new_root_id if old == body_id else f"{old}.copy{idx}"
                if isinstance(node.get("source"), str):
                    node.pop("source", None)
                node["ui"] = {**(node.get("ui") if isinstance(node.get("ui"), dict) else {}),
                              "title": f"{(node.get('ui') or {}).get('title') or old} 副本"}
                for ch in node.get("children") or []:
                    rename(ch)
            clone["id"] = body_id
            rename(clone, new_id)
            # 避免复制后与源共享同输出流导致多生产者歧义：副本默认保留订阅/产出，交由校验如实反馈
            clone["pos"] = {"x": float((body.get("pos") or {}).get("x", 80)) + 40,
                            "y": float((body.get("pos") or {}).get("y", 80)) + 40}
            self._write_body_tree(clone)
            self._log_refactor("copy", body_id, copy_id=new_id, replay_compatible=True, reason=reason)
            return {"ok": True, "issues": [], "detail": {"copy_id": new_id}, "state": self._publish_config_change()}
        if op == "promote":
            idx = 1
            existing_ids = {b.get("id") for b in bodies if isinstance(b, dict)}
            new_id = f"promoted.{idx}"
            while new_id in existing_ids:
                idx += 1; new_id = f"promoted.{idx}"
            sub = _clean(copy.deepcopy(body))
            subs = [dict(x) for x in (sub.get("subscribe") or []) if isinstance(x, dict)]
            if not subs:
                return {"ok": False, "issues": ["提升需要统一体存在订阅端口（纯组织容器 forward_map 等价）"], "state": self.state()}
            fm = [{"from": s["stream"], "to_child": body_id} for s in subs]
            wrapper = {
                "id": new_id, "version": "1.0.0", "container": {"pure": True},
                "subscribe": subs, "forward_map": fm, "children": [sub],
                "ui": {"title": f"复合 {new_id}"}, "pos": dict(body.get("pos") or {"x": 80, "y": 80}),
            }
            # 替换顶层节点：删除源顶层目录，写入复合父体
            if parent is None:
                import shutil
                src_dir = self.candidate.dir / "bodies" / body_id
                if src_dir.is_dir():
                    shutil.rmtree(src_dir)
                self._write_body_tree(wrapper)
            else:
                siblings = parent.get("children") or []
                parent["children"] = [wrapper if s is body else s for s in siblings]
                self._write_body_tree(root)
            self._log_refactor("promote", body_id, parent=new_id, semantic_diff="内聚为纯组织复合体（forward_map 等价）",
                               replay_compatible=True, reason=reason)
            return {"ok": True, "issues": [], "detail": {"promoted_id": new_id}, "state": self._publish_config_change()}
        if op == "demote":
            kids = [k for k in (body.get("children") or []) if isinstance(k, dict)]
            if not kids:
                return {"ok": False, "issues": ["降合需要复合统一体包含子体"], "state": self.state()}
            for k in kids:
                self._write_body_tree(k)
            if parent is None:
                import shutil
                target = self.candidate.dir / "bodies" / body_id
                if target.is_dir():
                    shutil.rmtree(target)
            else:
                parent["children"] = [c for c in (parent.get("children") or []) if c is not body]
                self._write_body_tree(root)
            self._log_refactor("demote", body_id, children=[k.get("id") for k in kids],
                               semantic_diff="解耦子体回顶层统一体，保留原契约", replay_compatible=True, reason=reason)
            return {"ok": True, "issues": [], "detail": {"children": [k.get("id") for k in kids]}, "state": self._publish_config_change()}
        if op == "insert_child":
            kids = list(body.get("children") or [])
            n = len(kids) + 1
            cid = f"{body_id}.child.{n}"
            child = {
                "id": cid, "fn": "operator.window_guard", "version": "1.0.0", "params": {"limit": 2},
                "produce": [{"stream": "out", "payload": "snapshot"}],
                "ui": {"title": f"子体 {cid}"},
            }
            kids.append(child)
            body["children"] = kids
            ui = dict(body.get("ui") or {})
            ui["folded"] = False
            body["ui"] = ui
            self._write_body_tree(root)
            self._log_refactor("insert_child", body_id, child_id=cid, reason=reason)
            return {"ok": True, "issues": [], "detail": {"child_id": cid}, "state": self._publish_config_change()}
        return {"ok": False, "issues": [f"未知卡片操作: {op}"], "state": self.state()}

    # ------------------------------------------------------------ 编辑/动作
    def _write_body(self, body: dict[str, Any]) -> dict[str, Any]:
        report = self.candidate.validate()
        cfg = report.get("cfg") if report.get("ok") else self._safe_cfg()
        self.candidate.write_body(_clean(body))
        return self.state()

    def upsert_body(self, body: dict[str, Any]) -> dict[str, Any]:
        self._push_undo()
        if not isinstance(body, dict) or not str(body.get("id") or ""):
            return {"ok": False, "issues": ["body.id 必填"]}
        pissues = self._template_policy_issues(body)
        if pissues:
            return {"ok": False, "issues": pissues, "state": self.state()}
        try:
            self.candidate.write_body(_clean(body))
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        st = self._publish_config_change()
        return {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}

    @staticmethod
    def _merge_field(base: Any, current: Any, local: Any, path: str, conflicts: list[dict[str, Any]],
                     force: bool = False) -> Any:
        """三路合并：本地未改字段保留服务端最新值；同字段冲突默认保留服务端并报告。"""
        if isinstance(base, dict) and isinstance(current, dict) and isinstance(local, dict):
            # 只返回本地补丁实际触及的字段，避免把服务端其它字段再次覆盖回本地旧值。
            out: dict[str, Any] = {}
            for key in sorted(local.keys()):
                sub = f"{path}.{key}" if path else str(key)
                if key in base or key in current:
                    out[key] = WorkbenchSession._merge_field(base.get(key), current.get(key), local[key], sub, conflicts, force)
                else:
                    out[key] = copy.deepcopy(local[key])
            return out
        local_changed = local != base
        server_changed = current != base
        if not local_changed:
            return copy.deepcopy(current)
        if server_changed and current != local:
            conflicts.append({"field": path, "base": copy.deepcopy(base), "local": copy.deepcopy(local),
                              "server": copy.deepcopy(current), "resolution": "local_wins" if force else "kept_server"})
            return copy.deepcopy(local if force else current)
        return copy.deepcopy(local)

    def _merge_stale_patch(self, base_body: dict[str, Any], current_body: dict[str, Any], patch: dict[str, Any],
                           force: bool = False) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        conflicts: list[dict[str, Any]] = []
        merged = self._merge_field(base_body, current_body, patch, "", conflicts, force=force)
        return (merged if isinstance(merged, dict) else {}), conflicts

    def update_body(self, body_id: str, patch: dict[str, Any], base_seq: int | None = None,
                    base_body: dict[str, Any] | None = None, force: bool = False) -> dict[str, Any]:
        self._push_undo()
        cfg = self._safe_cfg()
        body = next((b for b in cfg.get("bodies") or [] if b.get("id") == body_id), None)
        if body is None:
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "state": self.state()}
        merged = False
        conflicts: list[dict[str, Any]] = []
        if base_seq is not None and int(base_seq) != self.change_seq:
            if not isinstance(base_body, dict):
                return {"ok": False, "issues": ["编辑基线已过期：缺少 base_body，无法三路合并"],
                        "conflict": True, "conflicts": [{"field": "*", "base_seq": base_seq, "current_seq": self.change_seq}],
                        "state": self.state()}
            patch, conflicts = self._merge_stale_patch(base_body, _clean(copy.deepcopy(body)), patch, force=force)
            merged = True
        body = _clean(copy.deepcopy(body))
        if isinstance(patch.get("params"), dict):
            body.setdefault("params", {}).update(patch["params"])
        if "name" in patch:
            body.setdefault("ui", {})["title"] = patch["name"]
        if isinstance(patch.get("ui"), dict):
            body.setdefault("ui", {}).update(patch["ui"])
        if isinstance(patch.get("modules"), dict):
            body.setdefault("modules", {}).update(patch["modules"])
        if isinstance(patch.get("subscribe"), list):
            body["subscribe"] = copy.deepcopy(patch["subscribe"])
        if isinstance(patch.get("produce"), list):
            body["produce"] = copy.deepcopy(patch["produce"])
        if "timer" in patch and isinstance(patch["timer"], list):
            body["timer"] = patch["timer"]
        if "state" in patch and isinstance(patch["state"], dict):
            body["state"] = patch["state"]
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
        pissues = self._template_policy_issues(body)
        if pissues:
            return {"ok": False, "issues": pissues, "state": self.state()}
        try:
            self.candidate.write_body(body)
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        st = self._publish_config_change()
        out = {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}
        if merged:
            out["merged"] = True
            out["conflicts"] = conflicts
        return out

    def create_body(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._push_undo()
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
        self._push_undo()
        cfg = self._safe_cfg()
        if not any(b.get("id") == body_id for b in cfg.get("bodies") or []):
            return {"ok": False, "issues": [f"统一体不存在: {body_id}"], "state": self.state()}
        target = self.candidate.dir / "bodies" / body_id
        import shutil
        if target.is_dir():
            shutil.rmtree(target)
        st = self._publish_config_change()
        return {"ok": st["validation"]["ok"], "issues": st["validation"]["issues"], "state": st}

    def run(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        try:
            now = [float(payload.get("clock", 0.0))]
            rt = spawn_program(clock=lambda: now[0],
                               config_dir=self.candidate.dir, programs_dir=self.programs_dir)
            eng = rt["engine"]
            profiles = _instrument_bodies(eng)
            value = payload.get("value", 3)
            target = str(payload.get("stream") or "in")
            if target in eng.bus.streams:
                env = eng._envelope("Event", str(payload.get("kind") or "sample"), "workbench",
                                    {"value": value}, eng.clock())
                eng.publish(target, env)
            from v2.engine.engine import dispatch
            rounds = 0
            # tick=true/ticks=N：推进注入时钟并驱动定时器，使 timer 驱动配置在“运行样本”中真实产出事件
            ticks = int(payload.get("ticks") or (3 if payload.get("tick") else 0))
            for _ in range(max(0, ticks)):
                now[0] += 1.0
                dispatch(eng, tick=True, max_rounds=64)
            for _ in range(16):
                before = len(eng.event_trace)
                dispatch(eng, tick=False, max_rounds=4)
                rounds += 1
                if len(eng.event_trace) == before:
                    break
            # 将运行态剖面绑定到真实 op_trace（按 body 调用顺序配对；仅记录解释器真实执行量/耗时，不伪造）
            for rec in getattr(eng, "op_trace", []):
                bid = str(rec.get("body") or "")
                q = profiles.get(bid) or []
                prof = q.pop(0) if q else None
                if not prof:
                    continue
                tm = _timeout_ms(getattr(eng.bodies.get(bid), "definition", {}))
                rm = dict(prof)
                rm["profile_source"] = "runtime:interpreter_contextvar+perf_counter"
                rm["timeout_ms"] = tm
                rm["degraded"] = bool(tm is not None and rm.get("profile_elapsed_ms", 0.0) > tm)
                rec["runtime_metrics"] = rm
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
            snap_rows = eng.snapshot()
            self.runtime = rt
            self.runtime_view = {
                "loop_count": eng.loop_count, "graph_version": eng.graph_version,
                "rounds": rounds, "plan_hash": rt["plan"].plan_hash,
                "states": states,
                "counters": copy.deepcopy(visible_counters),
                "timer": eng.timer.stats(),
                "timer_entries": [
                    [("inf" if isinstance(v, float) and v == float("inf") else
                      ("-inf" if isinstance(v, float) and v == float("-inf") else v)) for v in row]
                    for row in (eng.timer._heap if hasattr(eng.timer, "_heap") else [])
                ],
                "deliveries": len(visible_traces),
                "outputs": out_events,
                "trace_tail": copy.deepcopy(visible_traces[-8:]),
                "op_trace": copy.deepcopy(getattr(eng, "op_trace", [])[-100:]),
                "snapshot_ids": [s["body_id"] for s in snap_rows],
                "snapshot_rows": [{"body_id": s.get("body_id"), "version": s.get("version"), "hash": s.get("hash"),
                                   "size": s.get("size"), "parent": s.get("parent"), "children": s.get("children") or []}
                                  for s in snap_rows],
                "snapshot_tree_digest": (eng.snapshots.tree_digest() if hasattr(eng.snapshots, "tree_digest") else None),
            }
        except Exception as exc:
            return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
        self._sync_render_runtime()
        # 运行样本只推进运行时视图（RuntimeEvent 帧），不是配置变更：不改 change_seq、不重建检查器输入、不使生成/测试结果失效。
        return {"ok": True, "issues": [], "state": self.state()}

    def publish(self) -> dict[str, Any]:
        with self._state_lock:
            return self._publish_locked()

    def _publish_locked(self) -> dict[str, Any]:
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
        st = self._publish_config_change()
        return {"ok": True, "issues": [], "state": st}

    def rollback(self, token: str | None = None) -> dict[str, Any]:
        with self._state_lock:
            return self._rollback_locked(token)

    def _rollback_locked(self, token: str | None = None) -> dict[str, Any]:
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
        return {"ok": bool(res.get("ok")), "issues": [], "state": self._publish_config_change()}



    # ---------------- 人机协作工作流入口（H1–H25） ----------------
    def definition_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        from ..meta.definition_api import DefinitionAPI
        api = DefinitionAPI(self, source=str(payload.get("source") or "api"), actor=str(payload.get("actor") or "user"))
        method = str(payload.get("method") or "getLifecycle")
        res = api.call(method, payload)
        self._last_definition = {k: v for k, v in res.items() if k != "state"} if isinstance(res, dict) else None
        self._sync_render_config()
        return res

    def replace_definition(self, body_id: str, text: str) -> dict[str, Any]:
        try:
            data = yaml.safe_load(text)
        except Exception as exc:
            return {"ok": False, "issues": [f"DSL/JSON 解析失败: {exc}"], "state": self.state()}
        if not isinstance(data, dict) or data.get("id") != body_id:
            return {"ok": False, "issues": ["DSL 必须为对象且 id 与当前选中一致"], "state": self.state()}
        return self.upsert_body(data)

    def generate_workbench(self) -> dict[str, Any]:
        res = self.generate_preview()
        self._last_generate = {k: v for k, v in res.items() if k != "state"}
        self._sync_render_config()
        return res

    def review_workbench(self) -> dict[str, Any]:
        res = self.review()
        self._last_review = {k: v for k, v in res.items() if k != "state"}
        self._sync_render_config()
        return res

    def test_workbench(self) -> dict[str, Any]:
        res = self.test_layers()
        self._last_test = {k: v for k, v in res.items() if k != "state"}
        self._sync_render_config()
        return res

    def audit_workbench(self, action: str | None = None) -> dict[str, Any]:
        res = self.audit(action, limit=self._last_audit_limit)
        self._sync_render_config()
        return res

    def collab_workbench(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        res = self.collab(payload)
        self._sync_render_config()
        return res

    def review_decision_workbench(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = payload or {}
        action = str(payload.get("action") or "")
        if action not in ("approve", "reject", "request_changes", "assign"):
            return {"ok": False, "issues": [f"未知审查动作: {action}"], "state": self.state()}
        data = self._collab_load()
        rows = data.get("review_decisions") if isinstance(data.get("review_decisions"), list) else []
        row = {"id": f"rv{len(rows) + 1}", "action": action, "actor": "用户",
               "assignee": str(payload.get("assignee") or "").strip(),
               "note": str(payload.get("note") or "").strip(), "ts": time.time()}
        rows.append(row); data["review_decisions"] = rows
        self._collab_save(data)
        self._audit_event(f"review.{action}", {"id": row["id"], "assignee": row["assignee"], "note": row["note"]})
        self._sync_render_config()
        return {"ok": True, "decision": row, "state": self.state()}

    def template_ui_change(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """E06：模板 ui 改动提案与 >=2 名不同审批人签署；未满 2 人保持 pending，不伪造批准。"""
        payload = payload or {}
        name = str(payload.get("name") or payload.get("template") or "operator").strip()
        actor = str(payload.get("actor") or "").strip()
        if not actor:
            return {"ok": False, "issues": ["审批人不能为空（需要至少 2 名不同审批人）"], "state": self.state()}
        slots = payload.get("slots")
        if slots is None and payload.get("slot_id"):
            slots = [{"id": payload.get("slot_id"), "label": payload.get("slot_label") or payload.get("slot_id")}]
        if not isinstance(slots, list) or not slots:
            return {"ok": False, "issues": ["缺少模板扩展元素 slots"], "state": self.state()}
        clean_slots = []
        for sl in slots:
            if not isinstance(sl, dict) or not str(sl.get("id") or "").strip():
                return {"ok": False, "issues": ["模板 slot.id 必填"], "state": self.state()}
            sid = str(sl["id"]).strip()
            if not all(ch.isalnum() or ch in "_-" for ch in sid):
                return {"ok": False, "issues": [f"模板 slot.id 非法: {sid}"], "state": self.state()}
            clean_slots.append({"id": sid, "label": str(sl.get("label") or sid)})
        collab = self._collab_load()
        rows = collab.get("template_approvals") if isinstance(collab.get("template_approvals"), list) else []
        hit = next((r for r in rows if isinstance(r, dict) and r.get("name") == name and r.get("status") == "pending" and r.get("slots") == clean_slots), None)
        if hit is None:
            if any(isinstance(r, dict) and r.get("name") == name and r.get("slots") == clean_slots and r.get("status") == "approved" for r in rows):
                return {"ok": False, "issues": ["该模板扩展已由 >=2 名审批人批准并生效"], "state": self.state()}
            hit = {"id": f"tp{len(rows) + 1}", "name": name, "slots": clean_slots, "votes": [], "status": "pending", "ts": time.time()}
            rows.append(hit)
        votes = [str(v) for v in (hit.get("votes") or [])]
        if actor in votes:
            return {"ok": False, "issues": [f"{actor} 已签署，须由不同审批人签署（>=2 人）"], "state": self.state()}
        votes.append(actor)
        hit["votes"] = votes
        self._audit_event("template.ui.vote", {"name": name, "actor": actor, "votes": len(votes), "slots": clean_slots})
        if len(votes) >= 2:
            base = self._load_templates().get(name)
            tpl = copy.deepcopy(base) if isinstance(base, dict) else {"key": f"visual.{name}", "name": name, "slots": []}
            merged = list(tpl.get("slots") or [])
            by_id = {str(s.get("id")): s for s in merged if isinstance(s, dict)}
            for sl in clean_slots:
                if sl["id"] in by_id:
                    by_id[sl["id"]]["label"] = sl["label"]
                else:
                    merged.append(dict(sl)); by_id[sl["id"]] = sl
            tpl["slots"] = merged
            import hashlib as _hashlib
            slots_hash = _hashlib.sha256(json.dumps(clean_slots, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()
            hit["status"] = "approved"
            hit["approved_at"] = time.time()
            hit["slots_hash"] = slots_hash
            tpl["_approval"] = {"id": hit.get("id"), "votes": votes, "slots": copy.deepcopy(clean_slots),
                                "slots_hash": slots_hash, "approved_at": hit["approved_at"]}
            out_dir = self.candidate.dir / "visual_templates"
            out_dir.mkdir(parents=True, exist_ok=True)
            (out_dir / f"{name}.yaml").write_text(yaml.safe_dump(tpl, allow_unicode=True, sort_keys=False), encoding="utf-8")
            self._audit_event("template.ui.approved", {"name": name, "votes": votes, "slots": clean_slots,
                                                       "approval_id": hit.get("id"), "slots_hash": slots_hash})
            collab["template_approvals"] = rows
            self._collab_save(collab)
            st = self._publish_config_change()
            return {"ok": True, "status": "approved", "approval": hit, "votes": votes, "required": 2, "state": st}
        collab["template_approvals"] = rows
        self._collab_save(collab)
        self._sync_render_config()
        return {"ok": True, "status": "pending", "approval": hit, "votes": votes, "required": 2, "state": self.state()}

    def state_wizard(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        """F04：EntityStore/状态机/字段向导/迁移增量写入与真实声明式迁移回放。"""
        payload = payload or {}
        action = str(payload.get("action") or "")
        cfg = self._safe_cfg()
        flat = _flatten_bodies(cfg.get("bodies") or [])
        bid = str(payload.get("body_id") or self.selected_id or (flat[0].get("id") if flat else ""))
        body = next((b for b in flat if str(b.get("id")) == bid), None)
        if body is None:
            return {"ok": False, "issues": [f"统一体不存在: {bid}"], "state": self.state()}

        def path_set(root: dict[str, Any], path: str, value: Any) -> None:
            parts = [p for p in str(path).split(".") if p]
            cur = root
            for key in parts[:-1]:
                nxt = cur.get(key)
                if not isinstance(nxt, dict):
                    nxt = {}; cur[key] = nxt
                cur = nxt
            if parts:
                cur[parts[-1]] = value

        def path_get(root: dict[str, Any], path: str, default: Any = None) -> Any:
            cur: Any = root
            for key in [p for p in str(path).split(".") if p]:
                if not isinstance(cur, dict) or key not in cur:
                    return default
                cur = cur[key]
            return cur

        def path_drop(root: dict[str, Any], path: str) -> None:
            parts = [p for p in str(path).split(".") if p]
            cur: Any = root
            for key in parts[:-1]:
                if not isinstance(cur, dict):
                    return
                cur = cur.get(key)
            if isinstance(cur, dict) and parts:
                cur.pop(parts[-1], None)

        st_def = body.get("state") if isinstance(body.get("state"), dict) else {}
        if action in ("field_add", "machine_add", "migration_add"):
            new_body = copy.deepcopy(body)
            sdef = new_body.get("state") if isinstance(new_body.get("state"), dict) else {"schema": f"{bid}.state", "version": str(new_body.get("version") or "1.0.0"), "fields": {}}
            if action == "field_add":
                fname = str(payload.get("name") or "").strip()
                ftype = str(payload.get("type") or "str").strip()
                if not fname or not (fname[0].isalpha() or fname[0] == "_") or not all(c.isalnum() or c == "_" for c in fname):
                    return {"ok": False, "issues": [f"字段名非法: {fname!r}"], "state": self.state()}
                if ftype not in ("int", "float", "str", "bool", "list", "dict", "json", "number", "string", "object", "array"):
                    return {"ok": False, "issues": [f"字段类型非法: {ftype}"], "state": self.state()}
                sdef.setdefault("fields", {})[fname] = ftype
                if "default" in payload and str(payload.get("default") or "").strip() != "":
                    dv = payload.get("default")
                    if isinstance(dv, str):
                        try:
                            dv = json.loads(dv)
                        except Exception:
                            pass
                    sdef.setdefault("defaults", {})[fname] = dv
                self._audit_event("state.field", {"body": bid, "field": fname, "type": ftype})
            elif action == "machine_add":
                mname = str(payload.get("name") or "").strip()
                states = [x.strip() for x in str(payload.get("states") or "").split(",") if x.strip()]
                if not mname or len(states) < 2:
                    return {"ok": False, "issues": ["状态机名必填且至少两个状态"], "state": self.state()}
                sdef.setdefault("machines", {})[mname] = {"initial": str(payload.get("initial") or states[0]),
                                                            "states": states,
                                                            "transitions": payload.get("transitions") or []}
                self._audit_event("state.machine", {"body": bid, "machine": mname, "states": states})
            else:
                frm = str(payload.get("from") or "").strip(); to = str(payload.get("to") or "").strip()
                if not frm or not to or frm == to:
                    return {"ok": False, "issues": ["迁移 from/to 必填且不能相同"], "state": self.state()}
                sets = payload.get("set") if isinstance(payload.get("set"), dict) else {}
                drops = payload.get("drop") if isinstance(payload.get("drop"), list) else []
                renames = payload.get("rename") if isinstance(payload.get("rename"), dict) else {}
                mig = list(sdef.get("migration") or []) if isinstance(sdef.get("migration"), list) else []
                if any(isinstance(x, dict) and str(x.get("from")) == frm and str(x.get("to")) == to for x in mig):
                    return {"ok": False, "issues": [f"迁移 {frm}->{to} 已存在"], "state": self.state()}
                mig.append({"from": frm, "to": to, "set": sets, "drop": drops, "rename": renames})
                sdef["migration"] = mig
                self._audit_event("state.migration", {"body": bid, "from": frm, "to": to})
            new_body["state"] = sdef
            try:
                self.candidate.write_body(_clean(new_body))
            except Exception as exc:
                return {"ok": False, "issues": [f"{type(exc).__name__}: {exc}"], "state": self.state()}
            st = self._publish_config_change()
            return {"ok": bool(st["validation"]["ok"]), "issues": st["validation"]["issues"], "state": st}
        if action == "snapshot_save":
            states = (self.runtime_view or {}).get("states") if isinstance(self.runtime_view, dict) else {}
            sample = payload.get("sample") if isinstance(payload.get("sample"), dict) and payload.get("sample") else (states.get(bid) if isinstance(states, dict) else None)
            if not isinstance(sample, dict) or not sample:
                return {"ok": False, "issues": ["无运行态状态可保存（请先运行样本或提供 sample）"], "state": self.state()}
            snap_id = f"{bid}-{int(time.time() * 1000)}"
            rows = (self.runtime_view or {}).get("snapshot_rows") if isinstance(self.runtime_view, dict) else []
            eng_snap = next((r for r in (rows or []) if isinstance(r, dict) and r.get("body_id") == bid), None)
            snap = {"id": snap_id, "body_id": bid, "version": str(body.get("version") or "1.0.0"),
                    "state": copy.deepcopy(sample), "ts": time.time(),
                    "engine_snapshot": copy.deepcopy(eng_snap) if isinstance(eng_snap, dict) else None}
            snap_dir = self.candidate.dir / "state_snapshots"
            snap_dir.mkdir(parents=True, exist_ok=True)
            (snap_dir / f"{bid}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=2), encoding="utf-8")
            self._audit_event("state.snapshot", {"body": bid, "snapshot_id": snap_id, "version": snap["version"]})
            return {"ok": True, "issues": [], "snapshot": snap, "state": self.state()}
        if action == "migration_replay":
            sample = payload.get("sample") if isinstance(payload.get("sample"), dict) else {}
            snapshot_meta = None
            snap_path = self.candidate.dir / "state_snapshots" / f"{bid}.json"
            use_snap = bool(payload.get("use_snapshot") or payload.get("snapshot_id") or not sample)
            if use_snap:
                if not snap_path.is_file():
                    return {"ok": False, "issues": ["无持久化状态快照（请先保存状态快照）"], "state": self.state()}
                try:
                    snap = json.loads(snap_path.read_text(encoding="utf-8"))
                except Exception as exc:
                    return {"ok": False, "issues": [f"状态快照读取失败: {type(exc).__name__}: {exc}"], "state": self.state()}
                want = str(payload.get("snapshot_id") or "").strip()
                if want and str(snap.get("id")) != want:
                    return {"ok": False, "issues": [f"快照 id 不匹配: {want}"], "state": self.state()}
                if not isinstance(snap.get("state"), dict):
                    return {"ok": False, "issues": ["状态快照内容非法"], "state": self.state()}
                sample = copy.deepcopy(snap["state"])
                snapshot_meta = {"id": snap.get("id"), "version": snap.get("version"), "ts": snap.get("ts"),
                                 "body_id": snap.get("body_id"), "engine_snapshot": snap.get("engine_snapshot")}
            cur = str(payload.get("from_version") or (snapshot_meta.get("version") if snapshot_meta else "") or "")
            mig = st_def.get("migration") if isinstance(st_def.get("migration"), list) else []
            if not mig:
                return {"ok": False, "issues": ["未声明迁移步骤"], "state": self.state()}
            if not cur:
                cur = str(mig[0].get("from") or "")
            work = copy.deepcopy(sample)
            applied: list[dict[str, Any]] = []
            seen = set()
            for _ in range(32):
                step = next((x for x in mig if isinstance(x, dict) and str(x.get("from")) == cur), None)
                if step is None:
                    break
                key = (str(step.get("from")), str(step.get("to")))
                if key in seen:
                    return {"ok": False, "issues": [f"迁移环路: {key}"], "state": self.state()}
                seen.add(key)
                for old, new in (step.get("rename") or {}).items():
                    if isinstance(old, str) and isinstance(new, str) and path_get(work, old) is not None:
                        val = path_get(work, old); path_drop(work, old); path_set(work, new, val)
                for path in (step.get("drop") or []):
                    path_drop(work, str(path))
                for path, val in (step.get("set") or {}).items():
                    path_set(work, str(path), copy.deepcopy(val))
                applied.append({"from": step.get("from"), "to": step.get("to")})
                cur = str(step.get("to") or "")
            return {"ok": True, "issues": [], "applied": applied, "snapshot": snapshot_meta,
                    "from_version": str(payload.get("from_version") or (snapshot_meta.get("version") if snapshot_meta else "") or (mig[0].get("from") if mig else "")),
                    "final_version": cur, "final_state": work, "body_id": bid, "state": self.state()}
        return {"ok": False, "issues": [f"未知 state wizard 动作: {action}"], "state": self.state()}

    def ai_suggest_workbench(self) -> dict[str, Any]:
        res = self.ai_suggest()
        return res

    def ai_apply_workbench(self, sid: str) -> dict[str, Any]:
        res = self.ai_apply(sid)
        self._sync_render_config()
        return res

    def ai_reject_workbench(self, sid: str) -> dict[str, Any]:
        res = self.ai_reject(sid)
        self._sync_render_config()
        return res

    def search_workbench(self, q: str) -> dict[str, Any]:
        res = self.search(q)
        needle = str(q or "").strip().lower()
        if not needle:
            return res
        st = self.state(); rows = list(res.get("results") or []); seen = {(str(r.get("type")), str(r.get("id"))) for r in rows}
        cfg_events = self._safe_cfg().get("events") or []
        for e in cfg_events:
            if isinstance(e, dict) and needle in json.dumps(e, ensure_ascii=False).lower():
                key = ("event", str(e.get("kind")))
                if key not in seen:
                    rows.append({"type": "event", "id": e.get("kind"), "label": f"事件 {e.get('kind')} · {e.get('category') or ''}", "action": "info"}); seen.add(key)
        for i, issue in enumerate((st.get("validation") or {}).get("issues") or []):
            if needle in str(issue).lower():
                key = ("issue", str(i))
                if key not in seen:
                    rows.append({"type": "issue", "id": str(i), "label": f"问题 #{i}: {str(issue)[:120]}", "action": "issues"}); seen.add(key)
        gen = self._last_generate if isinstance(self._last_generate, dict) else {}
        for f in gen.get("files") or []:
            if isinstance(f, dict) and needle in json.dumps(f, ensure_ascii=False).lower():
                key = ("product", str(f.get("name")))
                if key not in seen:
                    rows.append({"type": "product", "id": f.get("name"), "label": f"产物 {f.get('name')} · {f.get('bytes')} bytes", "action": "generate"}); seen.add(key)
        return {"ok": True, "results": rows[:60]}

    def layout_workbench(self, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        res = self.layout(payload)
        self._sync_render_config()
        return res

    def undo_workbench(self) -> dict[str, Any]:
        res = self.undo()
        if res.get("ok"):
            self._sync_render_config()
        return res

    def redo_workbench(self) -> dict[str, Any]:
        res = self.redo()
        if res.get("ok"):
            self._sync_render_config()
        return res


def make_handler(session: WorkbenchSession):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return
        def _send(self, code: int, body: bytes, ctype: str) -> None:
            try:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                # 浏览器关闭/服务关闭时迟到连接：客户端已断开，不向日志打异常栈
                pass
        def _json(self, data: Any, code: int = 200) -> None:
            self._send(code, _json_dumps(data).encode("utf-8"), "application/json; charset=utf-8")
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
            elif self.path in ("/terminal", "/render_terminal.html"):
                self._send(200, TERMINAL_PATH.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/render-events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                q = session.subscribe_frames()
                try:
                    base = dict(session.last_render_frame or {"ops": [], "frame_no": 0})
                    rt = getattr(session, "_render_rt", None)
                    prims = (getattr(rt, "state", {}) or {}).get("render_state") if rt is not None else None
                    if isinstance(prims, dict) and prims:
                        base["ops"] = [{"op": "add", "id": pid, "primitive": prim} for pid, prim in prims.items()]
                    init = {"frame": base}
                    self.wfile.write(("data: " + _json_dumps(init) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                    while True:
                        try:
                            msg = q.get(timeout=15)
                            payload = "data: " + _json_dumps(msg) + "\n\n"
                        except queue.Empty:
                            payload = ": keepalive\n\n"
                        self.wfile.write(payload.encode("utf-8"))
                        self.wfile.flush()
                except Exception:
                    pass
                finally:
                    session.unsubscribe_frames(q)
            elif self.path == "/api/state":
                self._json(session.state())
            elif self.path == "/api/completion":
                try:
                    with session._state_lock:
                        data = session.completion()
                        session._sync_render_config()
                except Exception as exc:
                    data = {"ok": False, "all_green": False, "checks": [],
                            "error": f"{type(exc).__name__}: {exc}"}
                self._json(data)
            elif self.path == "/api/boundary":
                self._json(session.boundary())
            elif self.path == "/api/bootstrap":
                self._json(session.bootstrap())
            elif self.path == "/api/protocols":
                self._json(session.protocols())
            elif self.path.startswith("/api/generate"):
                self._json(session.generate_workbench())
            elif self.path.startswith("/api/review"):
                self._json(session.review_workbench())
            elif self.path.startswith("/api/test-layers"):
                self._json(session.test_workbench())
            elif self.path.startswith("/api/audit"):
                from urllib.parse import parse_qs, urlparse
                qs = parse_qs(urlparse(self.path).query)
                self._json(session.audit_workbench((qs.get("action") or [None])[0]))
            elif self.path.startswith("/api/collab"):
                self._json(session.collab_workbench())
            elif self.path.startswith("/api/ai/suggest"):
                self._json(session.ai_suggest_workbench())
            elif self.path.startswith("/api/search"):
                from urllib.parse import parse_qs, urlparse
                qs = parse_qs(urlparse(self.path).query)
                self._json(session.search_workbench((qs.get("q") or [""])[0]))
            elif self.path.startswith("/api/layout"):
                self._json(session.layout_workbench())
            elif self.path == "/api/events":
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "keep-alive")
                self.end_headers()
                q = session.subscribe()
                try:
                    initial = {"type": "state", "seq": session.change_seq,
                               "event_ts_ms": session.changed_at_ms or time.time() * 1000.0, "state": session.state()}
                    self.wfile.write(("data: " + _json_dumps(initial) + "\n\n").encode("utf-8"))
                    self.wfile.flush()
                    while True:
                        try:
                            msg = q.get(timeout=15)
                            payload = "data: " + _json_dumps(msg) + "\n\n"
                        except queue.Empty:
                            payload = ": keepalive\n\n"
                        self.wfile.write(payload.encode("utf-8"))
                        self.wfile.flush()
                except Exception:
                    pass
                finally:
                    session.unsubscribe(q)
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
            elif self.path == "/api/select":
                out = session.select(str(data.get("id") or ""))
            elif self.path == "/api/create":
                out = session.create_artifact(str(data.get("kind") or "body"), data)
            elif self.path == "/api/body-op":
                out = session.body_op(str(data.get("op") or ""), data.get("id"), data)
            elif self.path == "/api/update":
                out = session.update_body(str(data.get("id")), data.get("patch") or {},
                                          base_seq=data.get("base_seq"), base_body=data.get("base_body"),
                                          force=bool(data.get("force", False)))
            elif self.path == "/api/body-def":
                out = session.replace_definition(str(data.get("id") or ""), str(data.get("yaml") or ""))
            elif self.path == "/api/delete":
                out = session.delete_body(str(data.get("id")))
            elif self.path == "/api/run":
                out = session.run(data)
            elif self.path == "/api/publish":
                out = session.publish()
                note = str(data.get("note") or "").strip()
                if out.get("ok") and note:
                    session._audit_event("publish_note", {"note": note[:500], "token": (out.get("state") or {}).get("last_token")})
                session._sync_render_config()
            elif self.path == "/api/definition":
                out = session.definition_call(data)
            elif self.path == "/api/collab":
                out = session.collab_workbench(data)
            elif self.path == "/api/review-decision":
                out = session.review_decision_workbench(data)
            elif self.path == "/api/contract":
                out = session.update_contract(data)
            elif self.path == "/api/action":
                act = str(data.get("action") or "")
                if act == "completion":
                    with session._state_lock:
                        res = session.completion()
                        session._sync_render_config()
                elif act == "generate":
                    res = session.generate_workbench()
                elif act == "review":
                    res = session.review_workbench()
                elif act == "test_layers":
                    res = session.test_workbench()
                else:
                    res = {"ok": False, "issues": [f"未知动作: {act}"]}
                out = {"ok": bool(res.get("ok", True)), "action": act, "issues": list(res.get("issues") or [])}
            elif self.path == "/api/template-ui":
                out = session.template_ui_change(data)
            elif self.path == "/api/entity-wizard":
                out = session.state_wizard(data)
            elif self.path == "/api/ai/apply":
                out = session.ai_apply_workbench(str(data.get("id") or ""))
            elif self.path == "/api/ai/reject":
                out = session.ai_reject_workbench(str(data.get("id") or ""))
            elif self.path == "/api/undo":
                out = session.undo_workbench()
            elif self.path == "/api/redo":
                out = session.redo_workbench()
            elif self.path == "/api/layout":
                out = session.layout_workbench(data)
            elif self.path == "/api/rollback":
                out = session.rollback(data.get("token"))
                session._sync_render_config()
            else:
                out = {"ok": False, "issues": ["not found"]}
            self._json(out)
    return Handler


class QuietHTTPServer(ThreadingHTTPServer):
    """服务关闭/客户端提前断开导致的 BrokenPipe/Reset 不打印 traceback，其他异常正常抛出。"""

    def handle_error(self, request: Any, client_address: Any) -> None:
        import sys as _sys
        exc = _sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
            return
        super().handle_error(request, client_address)


def serve(config_dir: str | Path, *, host: str = "127.0.0.1", port: int = 0,
          programs_dir: str | Path | None = None) -> tuple[ThreadingHTTPServer, WorkbenchSession, threading.Thread]:
    session = WorkbenchSession(config_dir, programs_dir)
    server = QuietHTTPServer((host, port), make_handler(session))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, session, thread


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config-dir", required=True)
    ap.add_argument("--programs-dir", default=None)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = QuietHTTPServer(("127.0.0.1", args.port), make_handler(WorkbenchSession(args.config_dir, args.programs_dir)))
    print(f"http://127.0.0.1:{args.port}/")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
