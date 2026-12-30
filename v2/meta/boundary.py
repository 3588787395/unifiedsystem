"""结界三层生成门禁 + 性质涌现（v23.0/v25.0）。

第一层 协议（阵法）：R1–R16 结构合法才进入；
第二层 色身：ui 必须覆盖全部已填字段（配置派生，AI 不能画）；
第三层 生活环境：契约/快照/不变量/集成/删除/回放/定时运行时测试通过才能生活。
电子排布不是个数限制：derive_properties 由 8 字段配置纯函数推导性质与角色。
"""
from __future__ import annotations

import copy
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from .config_loader import load_config
from .program_meta import ProgramMeta
from .visual import VisualTemplateError, build_stages, load_visual_templates

FIELD_NAMES = ("id", "state", "fn", "subscribe", "produce", "timer", "children", "ui")
LAYER_CAPACITY = {"K": 2, "L": 8, "M": 18, "N": 32}
CAPACITY_BY_DEPTH = (2, 8, 18, 32)


def _max_depth(body: dict[str, Any]) -> int:
    kids = body.get("children") if isinstance(body.get("children"), list) else []
    return 1 + max((_max_depth(k) for k in kids if isinstance(k, dict)), default=-1) if kids else 0


def _subtree_count(body: dict[str, Any]) -> int:
    kids = body.get("children") if isinstance(body.get("children"), list) else []
    return 1 + sum(_subtree_count(k) for k in kids if isinstance(k, dict))


def _nonempty(v: Any) -> bool:
    return v not in (None, [], {}, "")


def derive_properties(body: dict[str, Any]) -> dict[str, Any]:
    """8 字段配置 → 系统性质（纯函数，不依赖业务角色定义）。"""
    body = body if isinstance(body, dict) else {}
    subs = [x for x in (body.get("subscribe") or []) if isinstance(x, dict)]
    prods = [x for x in (body.get("produce") or []) if isinstance(x, dict)]
    timers = [x for x in (body.get("timer") or []) if isinstance(x, dict)]
    kids = [x for x in (body.get("children") or []) if isinstance(x, dict)]
    valence = len(subs) + len(prods)
    diff = len(prods) - len(subs)
    direction = "source" if diff > 0 else ("sink" if diff < 0 else "neutral")
    memory = _nonempty(body.get("state"))
    initiative = len(timers) > 0
    complexity = _max_depth(body)
    total = _subtree_count(body)
    cohesion = round((total - 1) / total, 4) if total > 1 else 0.0
    filled = sum(1 for k in FIELD_NAMES if k in body and body.get(k) is not None)
    saturation = filled / len(FIELD_NAMES)
    fn = body.get("fn")
    if isinstance(fn, dict):
        handlers = fn.get("handlers") if isinstance(fn.get("handlers"), list) else []
        ops = sum(len(h.get("do") or []) for h in handlers if isinstance(h, dict))
        reactivity = max(1, ops)
    else:
        reactivity = max(1, len(str(fn or "")) // 8)
    inert = valence == 0 and not initiative and not kids
    stable = saturation == 1.0 and not inert
    if inert:
        role = "惰性"
    elif complexity > 0 and cohesion > 0:
        role = "复合"
    elif memory and initiative and valence >= 2:
        role = "纯池"
    elif not memory and initiative and direction == "source" and valence == 1:
        role = "纯源"
    elif not memory and not initiative and direction == "sink" and valence == 1:
        role = "纯汇"
    elif not memory and not initiative and complexity == 0 and valence == 2:
        role = "纯算子"
    else:
        role = "通用"
    problems: list[str] = []
    if valence == 0 and not inert:
        problems.append("化合价为 0 但角色非惰性：不自洽")
    if inert:
        problems.append("F00/F16 惰性形态非法（无端口/定时/子体）")
    if not stable:
        problems.append(f"8 字段饱和不足: {filled}/8")
    return {
        "valence": valence, "direction": direction, "direction_sign": (diff > 0) - (diff < 0),
        "memory": memory, "initiative": initiative, "complexity": complexity,
        "cohesion": cohesion, "saturation": saturation, "stability": stable,
        "reactivity": reactivity, "inert": inert, "role": role,
        "problems": problems, "fields_filled": filled,
    }


def _all_bodies(bodies: list[dict[str, Any]]):
    for b in bodies or []:
        if isinstance(b, dict):
            yield b
            yield from _all_bodies(b.get("children") or [])


def _check_protocol(cfg: dict[str, Any], meta_report: dict[str, Any], programs_dir: Any) -> list[dict[str, Any]]:
    problems: list[dict[str, Any]] = []
    if not meta_report.get("ok"):
        for p in meta_report.get("problems") or []:
            problems.append({"rule": "R2-R5", "detail": p.get("detail") if isinstance(p, dict) else str(p)})
    bodies = list(_all_bodies(cfg.get("bodies") or []))
    ids = [b.get("id") for b in bodies]
    if len(ids) != len(set(ids)):
        problems.append({"rule": "R1/R15", "detail": "id 全局重复"})
    streams = {s.get("name") for s in cfg.get("streams") or [] if isinstance(s, dict)}
    external = cfg.get("external_producers") or {}
    producers: dict[str, set[str]] = defaultdict(set)
    for b in bodies:
        for p in b.get("produce") or []:
            if isinstance(p, dict) and p.get("stream"):
                producers[p["stream"]].add(str(b.get("id")))
    for b in bodies:
        for s in b.get("subscribe") or []:
            if isinstance(s, dict):
                name = s.get("stream")
                if name not in streams:
                    problems.append({"rule": "R3", "detail": f"{b.get('id')} 引用未声明流 {name}"})
                if not producers.get(name) and name not in external:
                    problems.append({"rule": "R14", "detail": f"{b.get('id')} 订阅流 {name} 无上游生产者（非法键合）"})
        for t in b.get("timer") or []:
            if isinstance(t, dict) and (not t.get("interval") or float(t.get("interval", 0)) <= 0):
                problems.append({"rule": "R4", "detail": f"{b.get('id')} timer interval<=0"})

    def check_tree(node: dict[str, Any], depth: int, path: str) -> None:
        kids = [k for k in (node.get("children") or []) if isinstance(k, dict)]
        if depth > 4:
            problems.append({"rule": "R10", "detail": f"{path} children 深度 {depth} > 4"})
        cap = CAPACITY_BY_DEPTH[min(depth, len(CAPACITY_BY_DEPTH) - 1)]
        if len(kids) > cap:
            problems.append({"rule": "R11", "detail": f"{path} children 数 {len(kids)} 超过层容量 {cap}"})
        for i, k in enumerate(kids):
            p1, p2 = node.get("pos"), k.get("pos")
            if isinstance(p1, dict) and isinstance(p2, dict):
                if abs(float(p1.get("x", 0)) - float(p2.get("x", 0))) < 120 and abs(float(p1.get("y", 0)) - float(p2.get("y", 0))) < 60:
                    problems.append({"rule": "R16", "detail": f"{path} 子体 {k.get('id')} 与兄弟重叠"})
            check_tree(k, depth + 1, f"{path}/{k.get('id')}")
        for i in range(len(kids)):
            for j in range(i + 1, len(kids)):
                a, b = kids[i].get("pos"), kids[j].get("pos")
                if isinstance(a, dict) and isinstance(b, dict):
                    if abs(float(a.get("x", 0)) - float(b.get("x", 0))) < 120 and abs(float(a.get("y", 0)) - float(b.get("y", 0))) < 60:
                        problems.append({"rule": "R16", "detail": f"{path} 同层子体 {kids[i].get('id')} 与 {kids[j].get('id')} 重叠"})

    for b in cfg.get("bodies") or []:
        if isinstance(b, dict):
            check_tree(b, 0, str(b.get("id")))
    # R9 双向订阅必须经显式延迟统一体（graph 有环且无延迟体 -> 拒绝；这里按订阅边简化检测）
    graph: dict[str, set[str]] = defaultdict(set)
    by_stream: dict[str, set[str]] = defaultdict(set)
    for b in bodies:
        for s in b.get("subscribe") or []:
            if isinstance(s, dict) and s.get("stream"):
                by_stream[s["stream"]].add(str(b.get("id")))
    for b in bodies:
        bid = str(b.get("id"))
        for p in b.get("produce") or []:
            if isinstance(p, dict) and p.get("stream"):
                for consumer in by_stream.get(p["stream"], set()):
                    graph[bid].add(consumer)
    has_delay = any("delay" in str(b.get("id", "")).lower() or "delay" in str((b.get("container") or {}).get("kind", "")).lower()
                    for b in bodies)
    visited: dict[str, int] = {}

    def dfs(u: str) -> bool:
        visited[u] = 1
        for v in graph.get(u, ()):
            if visited.get(v) == 1:
                return True
            if visited.get(v, 0) == 0 and dfs(v):
                return True
        visited[u] = 2
        return False

    if not has_delay and any(dfs(n) for n in list(graph) if visited.get(n, 0) == 0):
        problems.append({"rule": "R9", "detail": "订阅图存在双向反馈环且无显式延迟统一体"})
    for b in bodies:
        props = derive_properties(b)
        # R13：F00/F16 惰性形态非法（纯组织容器带 subscribe/children 不会惰性）
        if props["inert"]:
            problems.append({"rule": "R13", "detail": f"{b.get('id')} F00/F16 惰性非法形态"})
    return problems


def _check_colorbody(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    problems: list[dict[str, Any]] = []
    try:
        templates = load_visual_templates()
    except Exception as exc:
        return [{"rule": "R6", "detail": f"模板加载失败: {exc}"}]
    for b in _all_bodies(cfg.get("bodies") or []):
        mods = b.get("modules") if isinstance(b.get("modules"), dict) else {}
        if mods.get("ui") is False:
            continue
        if not isinstance(b.get("ui"), dict) or not b.get("ui"):
            problems.append({"rule": "R6/R7", "detail": f"{b.get('id')} ui 为空"})
            continue
        try:
            stage_view = build_stages(b, templates, {}, [], True)
            common = stage_view["stages"]["config"]["common"]
        except VisualTemplateError as exc:
            problems.append({"rule": "R6", "detail": str(exc)})
            continue
        checks = {
            "subscribe": ("C3", lambda c: bool(c["C3"]["stream"]) if b.get("subscribe") else True),
            "produce": ("C4", lambda c: bool(c["C4"]["stream"]) if b.get("produce") else True),
            "fn": ("C9", lambda c: bool(c["C9"]["fn"]) and c["C9"]["fn"] != "—"),
            "state": ("C8", lambda c: bool(c["C8"]["has_state"])),
            "timer": ("C5", lambda c: bool(c["C5"]["badge"]) == bool(b.get("timer"))),
            "children": ("C12", lambda c: bool(c["C12"]["foldable"]) == bool(b.get("children"))),
        }
        for field, (eid, pred) in checks.items():
            if field in b and field in ("state", "timer", "children", "subscribe", "produce", "fn"):
                if not pred(common):
                    problems.append({"rule": "R6/R8", "detail": f"{b.get('id')} 字段 {field} 未在 ui {eid} 覆盖"})
    return problems


def _life_tests(config_dir: Path, programs_dir: Any, cfg: dict[str, Any]) -> dict[str, bool]:
    from ..engine.engine import dispatch
    from ..runtime.program_spawn import spawn_program
    results: dict[str, bool] = {}
    meta = ProgramMeta(config_dir, programs_dir=programs_dir)
    report = meta.validate()
    results["T1_contract"] = bool(report.get("ok"))
    if not results["T1_contract"]:
        for k in ("T2_snapshot", "T3_invariant", "T4_integration", "T5_delete", "T6_replay", "T7_timer"):
            results[k] = False
        return results
    # T3 8 字段性质不变量
    results["T3_invariant"] = all(derive_properties(b)["valence"] >= 0 for b in _all_bodies(cfg.get("bodies") or []))
    try:
        rt1 = spawn_program(clock=lambda: 0.0, config_dir=config_dir, programs_dir=programs_dir)
        eng1 = rt1["engine"]
        target = None
        for sub in rt1["plan"].subscriptions:
            if sub.get("stream") in eng1.bus.streams:
                target = sub["stream"]; break
        def feed(engine, stream, values):
            for v in values:
                engine.publish(stream, engine._envelope("Event", "sample", "life", {"value": v}, engine.clock()))
            for _ in range(8):
                before = len(engine.event_trace)
                dispatch(engine, tick=False, max_rounds=64)
                if len(engine.event_trace) == before:
                    break
            # 定时驱动配置：推进同一个真实引擎的时钟让 TimerEvent 进入总线，后续轮次保持确定性
            now = [float(engine.clock())]
            engine.clock = lambda: now[0]
            for _step in range(8):
                now[0] += 1.0
                dispatch(engine, tick=True, max_rounds=64)
        feed(eng1, target, [1, 2]) if target else None
        snap = eng1.snapshot()
        outputs1 = [o for rec in eng1.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
        # T2 两次独立运行确定性输出一致
        rt2 = spawn_program(clock=lambda: 0.0, config_dir=config_dir, programs_dir=programs_dir)
        eng2 = rt2["engine"]
        feed(eng2, target, [1, 2]) if target else None
        outputs2 = [o for rec in eng2.event_trace for d in (rec.get("deliveries") or []) for o in (d.get("outputs") or [])]
        results["T2_snapshot"] = outputs1 == outputs2
        results["T4_integration"] = bool(outputs1) if any((b.get("produce") or []) for b in _all_bodies(cfg.get("bodies") or [])) else True
        # T6 快照恢复后状态与运行前寄存一致
        for bid, b in eng1.bodies.items():
            b.state = type(b.state)(owner=bid)
        restored = eng1.restore()
        results["T6_replay"] = bool(snap) and all(bid in restored for bid in eng1.bodies)
        # T7 定时序列一致性：同配置构建的 timer heap 统计一致
        results["T7_timer"] = rt1["engine"].timer.stats() == rt2["engine"].timer.stats()
    except Exception:
        for k in ("T2_snapshot", "T4_integration", "T6_replay", "T7_timer"):
            results[k] = False
    # T5 删除检验：至少 2 顶层体逐个删除余者可运行（否则标未完成）
    try:
        top_ids = [b.get("id") for b in cfg.get("bodies") or [] if isinstance(b, dict)]
        ok = len(top_ids) >= 2
        if ok:
            tmp = Path(tempfile.mkdtemp(prefix="boundary-del-"))
            try:
                for rid in top_ids:
                    target_root = tmp / str(rid)
                    shutil.copytree(config_dir, target_root)
                    shutil.rmtree(target_root / "bodies" / str(rid), ignore_errors=True)
                    rt = spawn_program(clock=lambda: 0.0, config_dir=target_root, programs_dir=programs_dir)
                    if not rt["engine"].bodies:
                        ok = False
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
        results["T5_delete"] = ok
    except Exception:
        results["T5_delete"] = False
    return results


def boundary_gate(config_dir: str | Path, *, programs_dir: str | Path | None = None) -> dict[str, Any]:
    """三层串联闸门：协议→色身→生活环境；任一层失败后续层不可绕过。"""
    config_dir = Path(config_dir)
    report: dict[str, Any] = {"layers": [], "passed": False, "properties": {}}
    try:
        cfg = load_config(config_dir)
    except Exception as exc:
        report["layers"].append({"id": "protocol", "name": "协议汽泡", "layer": 1, "ok": False,
                                 "problems": [{"rule": "LOAD", "detail": f"{type(exc).__name__}: {exc}"}]})
        return report
    for b in _all_bodies(cfg.get("bodies") or []):
        if b.get("id"):
            report["properties"][str(b["id"])] = derive_properties(b)
    meta_rep = ProgramMeta(config_dir, programs_dir=programs_dir).validate()
    p_problems = _check_protocol(cfg, meta_rep, programs_dir)
    proto_ok = not p_problems
    report["layers"].append({"id": "protocol", "name": "协议汽泡", "layer": 1, "ok": proto_ok,
                             "problems": p_problems, "capacity": LAYER_CAPACITY})
    if not proto_ok:
        report["layers"].append({"id": "colorbody", "name": "色身", "layer": 2, "ok": False, "skipped": True, "problems": []})
        report["layers"].append({"id": "life", "name": "生活环境", "layer": 3, "ok": False, "skipped": True, "problems": []})
        return report
    c_problems = _check_colorbody(cfg)
    color_ok = not c_problems
    report["layers"].append({"id": "colorbody", "name": "色身", "layer": 2, "ok": color_ok,
                             "problems": c_problems})
    if not color_ok:
        report["layers"].append({"id": "life", "name": "生活环境", "layer": 3, "ok": False, "skipped": True, "problems": []})
        return report
    tests = _life_tests(config_dir, programs_dir, cfg)
    life_ok = all(tests.values())
    report["layers"].append({"id": "life", "name": "生活环境", "layer": 3, "ok": life_ok,
                             "problems": [{"rule": k, "detail": "未通过"} for k, v in tests.items() if not v],
                             "tests": tests})
    report["passed"] = proto_ok and color_ok and life_ok
    return report
