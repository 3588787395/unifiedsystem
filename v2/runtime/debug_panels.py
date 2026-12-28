"""开发者调试面板模型（E/N/O/T/U/P/F + 六槽/端口/函数/快照）与可视化负向门禁。

只读派生自真实 RuntimeSample/engine op_trace/event_trace/fn_trace；不造假数据、不写第二数据通道。
"""
from __future__ import annotations

from typing import Any, Iterable

PANEL_SPECS: tuple[dict[str, Any], ...] = (
    {"id": "EventTracer", "title": "EventTracer 事件追踪", "category": "E", "collapsible": True, "fields": ("id", "kind", "subject", "payload", "stream", "queue", "consumer", "outputs")},
    {"id": "EngineLoop", "title": "EngineLoop 引擎主循环", "category": "N/O", "collapsible": True, "fields": ("frame", "fetch", "deliver", "elapsed_ms", "snapshot", "backpressure", "timer", "counters")},
    {"id": "TimerHeap", "title": "TimerHeap 唯一定时器", "category": "T", "collapsible": True, "fields": ("registered", "running", "fired", "next_due", "samples")},
    {"id": "BodyInspector", "title": "BodyInspector 统一体检查器", "category": "O", "collapsible": True, "fields": ("body", "state", "last_op", "last_event", "anomaly", "snapshot_bytes")},
    {"id": "SixSlotViewer", "title": "SixSlotViewer 六槽视图", "category": "U", "collapsible": True, "fields": ("L", "E", "C", "B", "S", "V")},
    {"id": "PortInspector", "title": "PortInspector 端口检查器", "category": "P", "collapsible": True, "fields": ("name", "family", "direction", "role", "backpressure", "partition_key", "ordering", "schema", "sem", "valence", "match_dimensions")},
    {"id": "FunctionTracer", "title": "FunctionTracer 函数追踪", "category": "F", "collapsible": True, "fields": ("body", "fn_calls", "elapsed_ms", "in_kind", "out_kinds", "family", "acceleration")},
    {"id": "SnapshotViewer", "title": "SnapshotViewer 快照查看器", "category": "U", "collapsible": True, "fields": ("snapshot_bytes", "digest", "slots", "restore_preview")},
)


def default_panel_prefs(production: bool = False) -> dict[str, Any]:
    """调试可视化默认开启、生产模式可关闭（显式开关）。"""
    return {"debug_visuals_enabled": not production, "collapsed": {p["id"]: False for p in PANEL_SPECS}, "production": bool(production)}


def toggle_panel(prefs: dict[str, Any], panel_id: str, collapsed: bool | None = None) -> dict[str, Any]:
    ids = {p["id"]: p for p in PANEL_SPECS}
    if panel_id not in ids:
        raise KeyError(f"未知调试面板: {panel_id}")
    out = {"debug_visuals_enabled": bool(prefs.get("debug_visuals_enabled", True)),
           "collapsed": dict(prefs.get("collapsed") or {}), "production": bool(prefs.get("production", False))}
    for p in PANEL_SPECS:
        out["collapsed"].setdefault(p["id"], False)
    out["collapsed"][panel_id] = (not out["collapsed"][panel_id]) if collapsed is None else bool(collapsed)
    return out


def build_debug_panels(runtime: dict[str, Any] | None, *, selected_body: str | None = None,
                       prefs: dict[str, Any] | None = None, port_contracts: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """由真实 RuntimeSample 构造八个可折叠面板；所有面板共享同一 selection 联动。"""
    rt = runtime or {}
    prefs = prefs or default_panel_prefs(False)
    op_trace = list(rt.get("op_trace") or [])
    event_trace = list(rt.get("event_trace") or [])
    fn_trace = list(rt.get("fn_trace") or [])
    states = dict(rt.get("states") or {})
    timer = rt.get("timer") or {}
    engine = rt.get("engine") or {}
    counters = rt.get("counters") or {}
    if selected_body is None and states:
        selected_body = sorted(states)[0]
    # selection 过滤：BodyInspector/SixSlot/Snapshot/Function 聚焦同一 body，其余保留全局或该 body 事件
    body_ops = [x for x in op_trace if not selected_body or x.get("body") == selected_body] if selected_body else op_trace
    body_events = [e for e in event_trace if not selected_body or selected_body in (e.get("consumer"), e.get("subject")) or selected_body in (e.get("consumers") or [])] if selected_body else event_trace
    body_fns = [x for x in fn_trace if not selected_body or x.get("body") == selected_body] if selected_body else fn_trace
    state_entry = states.get(selected_body) if selected_body else None
    if isinstance(state_entry, dict):
        slot_values = state_entry.get("slot_values") or {k: (state_entry.get(k) or {}) for k in ("L", "E", "C", "B", "S", "V")}
        snapshot_bytes = state_entry.get("snapshot_bytes", 0)
        state_obj = state_entry.get("state") or {}
    else:
        slot_values = {k: {} for k in ("L", "E", "C", "B", "S", "V")}
        snapshot_bytes = 0
        state_obj = {}
    ports = list(port_contracts if port_contracts is not None else (rt.get("ports") or []))
    port_rows = []
    for p in ports:
        if not isinstance(p, dict):
            continue
        port_rows.append({"name": p.get("name"), "family": p.get("family") or p.get("portFamily"),
                          "direction": p.get("direction"), "role": p.get("role") or p.get("topologyRole"),
                          "backpressure": p.get("backpressure"), "partition_key": p.get("partitionKey") or p.get("partition_key"),
                          "ordering": p.get("ordering") or p.get("order"), "schema": p.get("schema"),
                          "sem": p.get("sem") or p.get("payloadSemantics"), "valence": p.get("valence"),
                          "match_dimensions": p.get("match_dimensions") or ["S", "K", "M", "V"]})
    collapse = dict(prefs.get("collapsed") or {})
    panels: list[dict[str, Any]] = []
    for spec in PANEL_SPECS:
        pid = spec["id"]
        if pid == "EventTracer":
            data = {"events": body_events[-60:], "total": len(event_trace)}
        elif pid == "EngineLoop":
            data = {"counters": counters, "engine": engine, "op_trace": body_ops[-20:], "frame": rt.get("now"),
                    "timer": timer, "backpressure": engine.get("backpressure") if isinstance(engine, dict) else None}
        elif pid == "TimerHeap":
            data = {"timer": timer, "samples": timer.get("samples") if isinstance(timer, dict) else None,
                    "registered": timer.get("registered") if isinstance(timer, dict) else None,
                    "running": timer.get("running") if isinstance(timer, dict) else None,
                    "fired": timer.get("fired") if isinstance(timer, dict) else None,
                    "next_due": timer.get("next_due") if isinstance(timer, dict) else None}
        elif pid == "BodyInspector":
            last_op = body_ops[-1] if body_ops else None
            last_event = body_events[-1] if body_events else None
            data = {"body": selected_body, "state": state_obj, "last_op": last_op, "last_event": last_event,
                    "anomaly": (state_obj or {}).get("anomaly") if isinstance(state_obj, dict) else None,
                    "snapshot_bytes": snapshot_bytes}
        elif pid == "SixSlotViewer":
            data = {"body": selected_body, "slots": slot_values, "canonical": ["L", "E", "C", "B", "S", "V"]}
        elif pid == "PortInspector":
            data = {"ports": port_rows, "port_errors": rt.get("port_errors") or [], "port_refs": rt.get("port_refs") or []}
        elif pid == "FunctionTracer":
            data = {"body": selected_body, "fns": body_fns, "op_trace": body_ops, "families": ["A", "B", "C", "D"]}
        else:  # SnapshotViewer
            data = {"body": selected_body, "snapshot_bytes": snapshot_bytes, "slots": slot_values, "digest": (engine or {}).get("digest") if isinstance(engine, dict) else None}
        panels.append({"id": pid, "title": spec["title"], "category": spec["category"], "collapsible": bool(spec["collapsible"]),
                       "collapsed": bool(collapse.get(pid, False)), "fields": list(spec["fields"]),
                       "selection": {"body": selected_body}, "data": data})
    return {"enabled": bool(prefs.get("debug_visuals_enabled", True)), "production": bool(prefs.get("production", False)),
            "selection": {"body": selected_body}, "panels": panels, "panel_ids": [p["id"] for p in panels]}


def linked_panel_selection(result: dict[str, Any], action: str, target: str) -> dict[str, Any]:
    """七面板联动：点击卡片/连线/函数/定时器/事件后所有面板的 selection 同步切换。"""
    sel = {"body": target if action in ("card", "event", "function") else (result.get("selection") or {}).get("body"),
           "port": target if action in ("port", "link") else None,
           "timer": target if action == "timer" else None,
           "event_id": target if action == "event" else None,
           "ts": result.get("ts")}
    out = dict(result)
    out["selection"] = {k: v for k, v in sel.items() if v is not None or k == "body"}
    out["panels"] = [dict(p, selection=out["selection"]) for p in result.get("panels") or []]
    return out


def assert_panels_complete(result: dict[str, Any]) -> list[str]:
    need = {"EventTracer", "EngineLoop", "TimerHeap", "BodyInspector", "SixSlotViewer", "PortInspector", "FunctionTracer", "SnapshotViewer"}
    got = set(result.get("panel_ids") or [])
    problems = []
    if need - got:
        problems.append(f"缺调试面板: {sorted(need - got)}")
    for p in result.get("panels") or []:
        if not p.get("collapsible") or not p.get("title") or not p.get("fields"):
            problems.append(f"面板 {p.get('id')} 缺折叠/标题/字段")
    return problems


# ---- 可视化语法/负向规则（可由前端真实 DOM/图元扫描复核） ----
REPRESENTATIVE_PORT_FAMILIES = {
    "A": ["Normal", "Filtered", "Keyed", "Ordered"],
    "B": ["Timer", "TimerTrigger", "ClockTick"],
    "C": ["PoolRead", "PoolWrite", "PoolCommand"],
    "D": ["Snapshot", "Delta", "Command"],
    "E": ["Shard", "Fanout", "Fanin"],
    "F": ["Buffer", "Batch", "Delay"],
    "G": ["Metric", "Alert", "Audit"],
    "H": ["MarketData", "Fundamental", "OrderState"],
    "I": ["CrossProcess", "ProcessBoundary"],
}

REPRESENTATIVE_FUNCTION_FAMILIES = {
    "A": {"desc": "纯局部标量/窗口", "acceleration": ["zero_alloc", "vectorize"], "examples": ["factor_calc", "factor.ma20"]},
    "B": {"desc": "实体/池状态机", "acceleration": ["incremental_update", "indexed_lookup"], "examples": ["signal_pool", "materializer"]},
    "C": {"desc": "统计/聚合/视图", "acceleration": ["histogram_O1", "incremental_aggregate"], "examples": ["dashboard_view", "stat_observe"]},
    "D": {"desc": "优化器/学习（仅定时周期，不进热点）", "acceleration": ["periodic_batch", "jit_optional"], "examples": ["optimizer.periodic", "learning.proposal"]},
}


def visual_grammar_coverage(primitives: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """检查端口族 A–I 代表与函数族 A–D 是否在可视化中有标记/标签。"""
    prims = list(primitives)
    text = " ".join(str(p.get(k) or "") for p in prims for k in ("label", "text", "id", "portFamily", "family", "fnFamily", "data-family"))
    missing_ports = [fam for group in REPRESENTATIVE_PORT_FAMILIES.values() for fam in group if fam.lower() not in text.lower()]
    missing_fn = [f for f in REPRESENTATIVE_FUNCTION_FAMILIES if f"fn-{f}" not in text and f"fnFamily.{f}" not in text]
    return {"ok": not missing_ports and not missing_fn, "missing_ports": missing_ports, "missing_fns": missing_fn}


def check_visual_negative_rules(primitives: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """V-NO / 3.3 / 6.5 负向规则可执行检查。"""
    prims = list(prims) if False else list(primitives)
    problems: list[str] = []
    for p in prims:
        kind = str(p.get("shape") or p.get("kind") or "")
        pid = str(p.get("id") or "")
        label = str(p.get("label") or p.get("text") or "")
        meta = str(p.get("visualRole") or p.get("role") or "")
        if p.get("concentricNest") or p.get("nestedRings") or "同心环套同心环" in label:
            problems.append(f"V-NO-01 同心环嵌套: {pid}")
        if p.get("splitPoolDiagram") or p.get("twoColumns") or "左右两列" in label:
            problems.append(f"V-NO-02 统一体与池分成两个图/两列: {pid}")
        if p.get("threeSegmentBridge") or "中间桥接" in label:
            problems.append(f"V-NO-03 左体右池三段式: {pid}")
        if p.get("genericGraphOnly") or kind == "force-directed-graph":
            problems.append(f"V-NO-04 通用图论图替代统一体树融合: {pid}")
        if "环" in label and "统一体" in label and ("环=统一体" in label or "环是一个统一体" in label):
            problems.append(f"V-NO-05 把环表述为统一体: {pid}")
        if "池" in label and ("独立数据结构" in label or "独立池结构" in label):
            problems.append(f"V-NO-06 把池表述为独立数据结构: {pid}")
        if p.get("randomWalk") or p.get("motionSource") == "random" or "随机游走" in label:
            problems.append(f"V-NO-07 随机游走模拟股票流动: {pid}")
        if p.get("randomJitter") or p.get("jitterSource") == "random":
            problems.append(f"V-NO-09 随机抖动或随机闪烁: {pid}")
        if p.get("decorative") or meta == "decoration" or p.get("decorationOnly"):
            problems.append(f"V-NO-DECOR 纯装饰元素: {pid}")
        if p.get("timerAsBackground") or (kind.startswith("Timer") and p.get("role") == "system_background"):
            problems.append(f"V-NO-13/19 把 Timer 画成系统后台组件/业务调度器: {pid}")
        if p.get("separateStateVisualObject") or (p.get("represents") in ("state", "entity_state", "view", "state_update") and not p.get("insideCard")):
            problems.append(f"V-NO-14 为状态/视图新增独立可视化对象: {pid}")
        if p.get("impliesEngineSchedulesTimer") or "引擎调度定时器" in label:
            problems.append(f"V-NO-15 表达引擎在调度 Timer: {pid}")
        if p.get("foldedDedicatedShape") or p.get("foldGraphicSystem"):
            problems.append(f"V-NO-17 折叠/展开专用图形语法: {pid}")
        if p.get("childCollabAsCrossEvent") or (p.get("edgeScope") == "child_collab" and p.get("asCrossNodeEvent")):
            problems.append(f"V-NO-18 内部子体协作画成跨节点事件流: {pid}")
        if p.get("genericSchedulingBox") or p.get("timerAsScheduler"):
            problems.append(f"V-NO-19 定时器画成引擎业务调度器: {pid}")
        if kind == "state" and not p.get("insideCard"):
            problems.append(f"V-NO-14 状态对象未内嵌卡片: {pid}")
    return {"ok": not problems, "problems": problems, "checked": len(prims)}


def check_fused_layout(scene: dict[str, Any]) -> dict[str, Any]:
    """检查同屏融合布局：统一体卡片、池角色内嵌、股票/标的点、流关系；无遮挡/同屏。"""
    cards = scene.get("cards") or []
    pool_in_card = scene.get("pool_role_inside_card", False)
    stock_dots = scene.get("stock_dots") or []
    edges = scene.get("edges") or []
    same_screen = all(c.get("viewport") == "main" for c in cards)
    overlap = []
    for i, a in enumerate(cards):
        for b in cards[i + 1:]:
            if _rect_overlap(a.get("bounds"), b.get("bounds")):
                overlap.append((a.get("id"), b.get("id")))
    ok = bool(cards) and pool_in_card and bool(stock_dots) and bool(edges) and same_screen and not overlap
    return {"ok": ok, "cards": len(cards), "pool_role_inside_card": pool_in_card, "stock_dots": len(stock_dots),
            "edges": len(edges), "overlaps": overlap, "problems": [] if ok else ["V5-1 同屏融合布局不完整或卡片遮挡"]}


def _rect_overlap(a: Any, b: Any) -> bool:
    if not isinstance(a, (list, tuple)) or not isinstance(b, (list, tuple)) or len(a) < 4 or len(b) < 4:
        return False
    ax, ay, aw, ah = a[:4]; bx, by, bw, bh = b[:4]
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def acceptance_record(feature_id: str, visual_panel: str, visual_field: str, outcome: str, evidence: str) -> dict[str, Any]:
    """功能验收+可视化验收分开登记，并避免软标准。"""
    soft = {"理解正确", "大致正常", "应该可以", "看起来对", "基本完成"}
    if outcome.strip() in soft or outcome.strip() == "":
        raise ValueError("验收结果不得使用软标准，须为可观察结果")
    if not feature_id or not visual_panel or not visual_field or not evidence:
        raise ValueError("验收须绑定功能编号/可视化面板/字段/证据路径")
    return {"feature_id": feature_id, "visual": {"panel": visual_panel, "field": visual_field},
            "outcome": outcome, "evidence": evidence}
