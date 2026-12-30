"""设计器/校验器/编译器/渲染器/看板/日志/动态图/测试 = 同一引擎上的 8 协议统一体（v3.0 §9）。"""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from ..core.hash import digest
from ..engine.engine import Engine, dispatch, remove_body
from ..engine.snapshot import SnapshotStore
from ..runtime.backpressure import BackpressureBus, BackpressureEngine, ObservableTimerHeap
from .assemble import BodyInstance, assemble
from .resolver import Resolver

PROTOCOL_YAML = Path(__file__).resolve().parent.parent / "resources" / "protocol_bodies.yaml"
PROTOCOL_NAMES = ("designer", "validator", "compiler", "renderer", "dashboard", "log", "dynamic_graph", "test_runner")


def load_protocol_configs(path: Path = PROTOCOL_YAML) -> dict[str, Any]:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def _emit(stream: str, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"stream": stream, "category": "Event", "kind": kind, "payload": payload}


def _designer(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    kind = ev.get("kind"); payload = ev.get("payload") or {}
    state = copy.deepcopy(state)
    if kind == "TimerEvent":
        if payload.get("body_id") == "designer" and payload.get("kind") == "design.autosave":
            state["autosave_count"] = int(state.get("autosave_count", 0)) + 1
        return state, []
    op = str(payload.get("op") or "")
    if kind == "DesignUndo":
        if state["undo"]:
            state["redo"].append(state["model"])
            state["model"] = state["undo"].pop()
            state["revision"] += 1
            return state, [_emit("design.model_changed", "ModelChangedEvent", {"model": state["model"], "revision": state["revision"], "op": "undo"})]
        return state, []
    if kind == "DesignRedo":
        if state["redo"]:
            state["undo"].append(state["model"])
            state["model"] = state["redo"].pop()
            state["revision"] += 1
            return state, [_emit("design.model_changed", "ModelChangedEvent", {"model": state["model"], "revision": state["revision"], "op": "redo"})]
        return state, []
    if kind != "UserInputEvent":
        return state, []
    if op == "sync":
        model = copy.deepcopy(payload.get("model") or {})
        state["model"] = model
        state["revision"] = int(state.get("revision", 0)) + 1
        return state, [_emit("design.model_changed", "ModelChangedEvent",
                             {"model": model, "revision": state["revision"], "op": "sync"})]
    state["undo"].append(copy.deepcopy(state["model"]))
    state["undo"] = state["undo"][-50:]
    state["redo"] = []
    model = copy.deepcopy(state["model"])
    changed = True
    if op == "create":
        model["bodies"].append(copy.deepcopy(payload.get("body") or {}))
    elif op == "move":
        for b in model["bodies"]:
            if b.get("id") == payload.get("id"):
                b["pos"] = copy.deepcopy(payload.get("pos") or {"x": 0, "y": 0})
    elif op == "config":
        for b in model["bodies"]:
            if b.get("id") == payload.get("id"):
                b.update(copy.deepcopy(payload.get("patch") or {}))
    elif op == "connect":
        model["links"].append(copy.deepcopy(payload.get("link") or {}))
    elif op == "delete":
        bid = payload.get("id")
        model["bodies"] = [b for b in model["bodies"] if b.get("id") != bid]
        model["links"] = [l for l in model["links"] if l.get("src") != bid and l.get("dst") != bid]
    elif op == "batch":
        for item in payload.get("ops") or []:
            iop = item.get("op")
            if iop == "config":
                for b in model["bodies"]:
                    if b.get("id") == item.get("id"):
                        b.update(copy.deepcopy(item.get("patch") or {}))
            elif iop == "create":
                model["bodies"].append(copy.deepcopy(item.get("body") or {}))
    else:
        changed = False
    if not changed:
        state["undo"].pop()
        return state, []
    state["model"] = model
    state["revision"] = int(state.get("revision", 0)) + 1
    return state, [_emit("design.model_changed", "ModelChangedEvent", {"model": model, "revision": state["revision"], "op": op})]


def _validate_model(model: dict[str, Any]) -> list[dict[str, Any]]:
    problems: list[dict[str, Any]] = []
    bodies = model.get("bodies") or []
    seen: set[str] = set()
    if not bodies:
        problems.append({"code": "VAL-EMPTY-04", "where": "model.bodies", "detail": "模型为空"})
    for i, b in enumerate(bodies):
        bid = b.get("id")
        if not bid:
            problems.append({"code": "VAL-ID-01", "where": f"bodies[{i}]", "detail": "缺 id"})
        elif bid in seen:
            problems.append({"code": "VAL-ID-02", "where": f"body:{bid}", "detail": "id 重复"})
        if bid:
            seen.add(bid)
        if not b.get("role"):
            problems.append({"code": "VAL-ROLE-05", "where": f"body:{bid}", "detail": "缺 role"})
        if not b.get("ui"):
            problems.append({"code": "VAL-UI-01", "where": f"body:{bid}", "detail": "缺 ui 描述"})
    for j, link in enumerate(model.get("links") or []):
        if link.get("src") not in seen or link.get("dst") not in seen:
            problems.append({"code": "VAL-LINK-03", "where": f"links[{j}]", "detail": "连线端点不存在"})
        if not link.get("stream"):
            problems.append({"code": "VAL-LINK-06", "where": f"links[{j}]", "detail": "连线缺流契约"})
    return problems


def _validator(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if ev.get("kind") != "ModelChangedEvent":
        return state, []
    state = copy.deepcopy(state); payload = ev.get("payload") or {}; model = payload.get("model") or {}
    problems = _validate_model(model)
    state["checks"] = int(state.get("checks", 0)) + 1
    state["problems"] = problems
    state["model_revision"] = payload.get("revision", 0)
    return state, [_emit("design.problem", "ProblemEvent", {"ok": not problems, "problems": problems, "model_revision": payload.get("revision", 0)})]


def _compiler(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if ev.get("kind") != "CompileRequest":
        return state, []
    state = copy.deepcopy(state); payload = ev.get("payload") or {}; model = payload.get("model") or {}
    units = [{"id": b.get("id"), "role": b.get("role"), "version": b.get("version", "1.0.0")} for b in model.get("bodies") or [] if isinstance(b, dict) and b.get("id")]
    plan = {"units": units, "streams": list(model.get("streams") or []), "links": copy.deepcopy(model.get("links") or []),
            "model_revision": payload.get("revision", 0)}
    plan_hash = digest(plan)
    state["compiles"] = int(state.get("compiles", 0)) + 1
    state["last_plan_hash"] = plan_hash
    return state, [_emit("design.execution_plan", "ExecutionPlanEvent", {**plan, "hash": plan_hash})]


def _renderer(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    state = copy.deepcopy(state)
    kind = ev.get("kind"); payload = ev.get("payload") or {}
    if kind not in ("ModelChangedEvent", "ExecutionPlanEvent", "TestResultEvent", "ProblemEvent"):
        return state, []
    state["snapshots"] = int(state.get("snapshots", 0)) + 1
    model = payload.get("model") or {}
    snap = {"from_kind": kind, "revision": payload.get("revision", payload.get("model_revision", 0)),
            "bodies": len(model.get("bodies") or []) if model else (state.get("last") or {}).get("bodies", 0),
            "plan_hash": payload.get("hash") or (state.get("last") or {}).get("plan_hash"),
            "ok": payload.get("ok", True), "problems": len(payload.get("problems") or [])}
    state["last"] = snap
    return state, [_emit("design.render_snapshot", "RenderSnapshotEvent", snap)]


def _dashboard(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    kind = ev.get("kind"); payload = ev.get("payload") or {}
    if kind not in ("RenderSnapshotEvent", "ProblemEvent", "ExecutionPlanEvent", "TestResultEvent"):
        return state, []
    state = copy.deepcopy(state); metrics = dict(state.get("metrics") or {})
    metrics["last_kind"] = kind; metrics["events"] = int(metrics.get("events", 0)) + 1
    if kind == "ProblemEvent":
        metrics["problems"] = len(payload.get("problems") or []); metrics["ok"] = payload.get("ok")
    if kind == "ExecutionPlanEvent":
        metrics["plan_hash"] = payload.get("hash"); metrics["units"] = len(payload.get("units") or [])
    if kind == "TestResultEvent":
        metrics["test_passed"] = payload.get("passed", 0); metrics["test_failed"] = payload.get("failed", 0)
    state["metrics"] = metrics; state["frames"] = int(state.get("frames", 0)) + 1
    return state, [_emit("design.dashboard_snapshot", "RenderSnapshotEvent", {"metrics": metrics})]


def _log(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if ev.get("category") == "Timer":
        return state, []
    state = copy.deepcopy(state)
    state["total"] = int(state.get("total", 0)) + 1
    rec = {"seq": state["total"], "kind": ev.get("kind"), "subject": ev.get("subject"), "meta": ev.get("meta", {})}
    buf = list(state.get("buffer") or []); buf.append(rec); buf = buf[-200:]
    state["buffer"] = buf
    return state, [_emit("design.log_record", "LogRecordEvent", rec)]


def _dynamic_graph(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    kind = ev.get("kind"); payload = ev.get("payload") or {}
    if kind not in ("ModelChangedEvent", "ExecutionPlanEvent", "RuntimeEvent", "ProblemEvent"):
        return state, []
    state = copy.deepcopy(state); frames = int(state.get("frames", 0)) + 1
    if "model" in payload or kind == "ModelChangedEvent":
        model = payload.get("model") or {}
        layout = {}
        for b in model.get("bodies") or []:
            p = b.get("pos") or {}
            layout[str(b.get("id"))] = {"x": int(p.get("x", 0)), "y": int(p.get("y", 0))}
    else:
        layout = dict(state.get("layout") or {})
    particles = [{"id": f"p{frames}-{bid}", "x": pos["x"] + (frames % 10), "y": pos["y"], "rev": frames}
                 for bid, pos in sorted(layout.items())]
    state["frames"] = frames; state["layout"] = layout; state["particles"] = particles
    return state, [_emit("design.dynamic_graph", "DynamicGraphEvent", {"frame": frames, "layout": layout, "particles": particles})]


def _test_runner(ev: dict[str, Any], state: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if ev.get("kind") != "TestRequest":
        return state, []
    state = copy.deepcopy(state); payload = ev.get("payload") or {}; model = payload.get("model") or {}
    bodies = model.get("bodies") or []
    ids = [b.get("id") for b in bodies]
    cases = [
        {"name": "model_nonempty", "ok": bool(bodies)},
        {"name": "unique_ids", "ok": len(ids) == len(set(ids)) and all(ids)},
        {"name": "ui_present", "ok": all(bool(b.get("ui")) for b in bodies)},
        {"name": "links_valid", "ok": all(l.get("src") in ids and l.get("dst") in ids and l.get("stream") for l in model.get("links") or [])},
    ]
    passed = sum(1 for c in cases if c["ok"]); failed = len(cases) - passed
    state["requests"] = int(state.get("requests", 0)) + 1
    state["passed"] = int(state.get("passed", 0)) + passed; state["failed"] = int(state.get("failed", 0)) + failed
    res = {"passed": passed, "failed": failed, "cases": cases, "model_revision": payload.get("revision", 0)}
    state["results"] = state.get("results", [])[-49:] + [res]
    return state, [_emit("design.test_result", "TestResultEvent", res)]


HANDLERS = {"designer": _designer, "validator": _validator, "compiler": _compiler, "renderer": _renderer,
            "dashboard": _dashboard, "log": _log, "dynamic_graph": _dynamic_graph, "test_runner": _test_runner}


def _initial_state(name: str, params: dict[str, Any]) -> dict[str, Any]:
    if name == "designer":
        return {"model": {"bodies": [], "streams": ["in", "out"], "links": []}, "revision": 0,
                "undo": [], "redo": [], "autosave_count": 0}
    if name == "validator":
        return {"checks": 0, "problems": [], "model_revision": 0}
    if name == "compiler":
        return {"compiles": 0, "last_plan_hash": None}
    if name == "renderer":
        return {"snapshots": 0, "last": None}
    if name == "dashboard":
        return {"metrics": {}, "frames": 0}
    if name == "log":
        return {"buffer": [], "total": 0}
    if name == "dynamic_graph":
        return {"frames": 0, "layout": {}, "particles": []}
    if name == "test_runner":
        return {"requests": 0, "passed": 0, "failed": 0, "results": []}
    raise KeyError(name)


def spawn_protocol_engine(clock=None, config_path: Path = PROTOCOL_YAML) -> dict[str, Any]:
    """把 8 协议统一体装配进同一个 Engine + 同一条 BackpressureBus；全部使用统一签名。"""
    import time
    now = clock or time.time
    cfg = load_protocol_configs(config_path)
    bus = BackpressureBus()
    for c in cfg["streams"]:
        bus.declare(c)
    engine = BackpressureEngine(bus=bus, timer=ObservableTimerHeap(), snapshots=SnapshotStore(), clock=now)
    resolver = Resolver(None)
    body_functions: dict[str, Any] = {}
    for name in PROTOCOL_NAMES:
        def _make(n=name):
            def _fn(state: dict[str, Any], events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
                ev = events[-1] if events else {}
                next_state, out = HANDLERS[n](ev, state)
                return next_state, out
            return _fn
        body_functions[name] = _make()
    for name, fn in body_functions.items():
        resolver.bind(f"protocol.{name}", fn)
    instances: dict[str, BodyInstance] = {}
    for cfg_body in cfg["bodies"]:
        definition = assemble(cfg_body, resolver)
        inst = BodyInstance(definition, resolver.resolve(definition["contract"]["fnRef"]), _initial_state(cfg_body["id"], cfg_body.get("params") or {}))
        engine.add_body(inst)
        instances[inst.id] = inst
        for item in (definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(inst.id, item["stream"], item.get("backpressure"), filter=item.get("filter"))
        for spec in (definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(inst.id, spec["kind"], float(spec["interval"]), end, engine.clock())
    return {"engine": engine, "bodies": instances, "config": cfg, "dispatch": lambda **kw: dispatch(engine, **kw),
            "remove": lambda bid: remove_body(engine, bid)}
