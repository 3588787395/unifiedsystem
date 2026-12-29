"""v24.0：画布=元统一体 ui；渲染=元统一体 fn 第 2 步；渲染帧由引擎投递给显示终端。

纯函数：配置 + 运行态 → 图元列表；旧图元 + 新图元 → 增量帧操作
(add/update/remove/move)。不调用 AI、不生成代码、不读外部状态。
"""
from __future__ import annotations

import copy
from typing import Any

META_UI = {
    "canvas": {"size": "infinite", "coords": "world", "layers": ["background", "links", "cards", "overlay"]},
    "card": {"inherits": "template.ui", "elements": [f"C{i}" for i in range(1, 16)]},
    "link": {"style": "bezier", "particle": True, "color_by": "schema"},
    "primitives": ["rect", "roundrect", "circle", "line", "bezier", "text", "progress", "color"],
}


def _color_for(name: str) -> str:
    h = 0
    for ch in str(name or "none"):
        h = (h * 31 + ord(ch)) % 360
    return f"hsl({h} 75% 62%)"


def _all_bodies(nodes: list[dict[str, Any]]):
    for b in nodes or []:
        if isinstance(b, dict):
            yield b
            yield from _all_bodies(b.get("children") or [])


def build_primitives(cfg: dict[str, Any], runtime: dict[str, Any] | None = None,
                     problems: list[str] | None = None) -> dict[str, dict[str, Any]]:
    runtime = runtime if isinstance(runtime, dict) else {}
    problems = list(problems or [])
    prims: dict[str, dict[str, Any]] = {}
    prims["bg:canvas"] = {"id": "bg:canvas", "type": "rect", "x": 0, "y": 0, "w": 2400, "h": 1600,
                          "color": "#0b1220", "content": "无穷画布"}
    bodies = cfg.get("bodies") or []
    flat: list[tuple[dict[str, Any], int]] = []

    def walk(nodes: list[dict[str, Any]], depth: int) -> None:
        for i, b in enumerate(nodes or []):
            if not isinstance(b, dict):
                continue
            flat.append((b, depth))
            pos = b.get("pos") if isinstance(b.get("pos"), dict) else {"x": 80 + i * 260, "y": 80 + depth * 120}
            bid = str(b.get("id") or f"anon{i}")
            sub = (b.get("subscribe") or [{}])[0] if isinstance(b.get("subscribe"), list) and b.get("subscribe") else {}
            prod = (b.get("produce") or [{}])[0] if isinstance(b.get("produce"), list) and b.get("produce") else {}
            ui = b.get("ui") if isinstance(b.get("ui"), dict) else {}
            ctr = (runtime.get("counters") or {}).get(bid) or {}
            st = (runtime.get("states") or {}).get(bid) or {}
            mine = [p for p in problems if bid in str(p)]
            color = _color_for((cfg.get("streams") and next((s.get("schema") for s in cfg.get("streams") if s.get("name") == sub.get("stream")), "none")) or "none")
            x, y = float(pos.get("x", 80)), float(pos.get("y", 80))
            w, h = 220.0, 118.0 + (24.0 * min(3, len(b.get("children") or [])))
            base = f"card:{bid}"
            prims[base] = {"id": base, "type": "roundrect", "x": x, "y": y, "w": w, "h": h,
                           "color": color, "content": str(ui.get("title") or bid), "body_id": bid}
            prims[f"{base}:title"] = {"id": f"{base}:title", "type": "text", "x": x + 10, "y": y + 8,
                                      "text": str(ui.get("title") or bid), "color": "#e2e8f0"}
            prims[f"{base}:role"] = {"id": f"{base}:role", "type": "text", "x": x + 150, "y": y + 8,
                                     "text": str(b.get("role") or ui.get("role") or "—"), "color": "#a78bfa"}
            prims[f"{base}:in"] = {"id": f"{base}:in", "type": "circle", "x": x, "y": y + 38,
                                   "r": 6, "color": color, "content": str(sub.get("stream") or "—")}
            prims[f"{base}:out"] = {"id": f"{base}:out", "type": "circle", "x": x + w, "y": y + 38,
                                    "r": 6, "color": color, "content": str(prod.get("stream") or "—")}
            prims[f"{base}:count_in"] = {"id": f"{base}:count_in", "type": "text", "x": x + 12, "y": y + 50,
                                         "text": f"in:{int(ctr.get('in', 0))}", "color": "#93c5fd"}
            prims[f"{base}:count_out"] = {"id": f"{base}:count_out", "type": "text", "x": x + 118, "y": y + 50,
                                          "text": f"out:{int(ctr.get('out', 0))}", "color": "#93c5fd"}
            prims[f"{base}:timer"] = {"id": f"{base}:timer", "type": "text", "x": x + 10, "y": y + 68,
                                      "text": "timer:" + (",".join(str(t.get("kind")) for t in b.get("timer") or [] if isinstance(t, dict)) or "—"),
                                      "color": "#fbbf24"}
            prims[f"{base}:test"] = {"id": f"{base}:test", "type": "circle", "x": x + w - 14, "y": y + 12,
                                     "r": 4, "color": "#22c55e" if not mine else "#ef4444",
                                     "content": "red" if mine else "green"}
            L = st.get("L") if isinstance(st, dict) else None
            cnt = int((L or {}).get("count", 0)) if isinstance(L, dict) else 0
            limit = float((b.get("params") or {}).get("limit", 1) or 1)
            prims[f"{base}:progress"] = {"id": f"{base}:progress", "type": "progress", "x": x + 10, "y": y + 86,
                                         "w": w - 20, "h": 8, "value": min(1.0, max(0.0, cnt / max(1.0, limit))),
                                         "color": "#22c55e"}
            prims[f"{base}:fn"] = {"id": f"{base}:fn", "type": "text", "x": x + 10, "y": y + h - 18,
                                   "text": f"fn:{b.get('fn') or '—'}", "color": "#94a3b8"}
            prims[f"{base}:snap"] = {"id": f"{base}:snap", "type": "text", "x": x + 150, "y": y + h - 18,
                                     "text": f"v{(b.get('state') or {}).get('version', b.get('version', '1.0.0')) if isinstance(b.get('state'), dict) else b.get('version', '1.0.0')}",
                                     "color": "#94a3b8"}
            for ci, ch in enumerate(b.get("children") or []):
                if isinstance(ch, dict):
                    prims[f"{base}:child:{ci}"] = {"id": f"{base}:child:{ci}", "type": "text",
                                                   "x": x + 16, "y": y + 104 + ci * 20,
                                                   "text": f"↳ {ch.get('id')}", "color": "#a5b4fc"}
            walk(b.get("children") or [], depth + 1)

    walk(bodies, 0)
    # 连线：订阅流到其生产者（贝塞尔曲线，颜色按 schema）
    producers: dict[str, str] = {}
    for b, _ in flat:
        for p in b.get("produce") or []:
            if isinstance(p, dict) and p.get("stream"):
                producers.setdefault(p["stream"], str(b.get("id")))
    for b, _ in flat:
        dst_id = str(b.get("id"))
        for s in b.get("subscribe") or []:
            if not isinstance(s, dict) or not s.get("stream"):
                continue
            stream = s["stream"]
            src_id = producers.get(stream)
            if not src_id or src_id == dst_id:
                continue
            src = next((x for x, _ in flat if x.get("id") == src_id), None)
            if src is None:
                continue
            sp = src.get("pos") if isinstance(src.get("pos"), dict) else {"x": 80, "y": 80}
            dp = b.get("pos") if isinstance(b.get("pos"), dict) else {"x": 180, "y": 180}
            x1, y1 = float(sp.get("x", 80)) + 220, float(sp.get("y", 80)) + 40
            x2, y2 = float(dp.get("x", 80)), float(dp.get("y", 80)) + 40
            lid = f"link:{stream}:{src_id}->{dst_id}"
            schema = next((sc.get("schema") for sc in cfg.get("streams") or [] if sc.get("name") == stream), "none")
            prims[lid] = {"id": lid, "type": "bezier", "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                          "color": _color_for(schema), "content": f"{stream} [{s.get('backpressure', 'block')}]"}
    return prims


def diff_primitives(prev: dict[str, dict[str, Any]], nxt: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    ops: list[dict[str, Any]] = []
    for pid in sorted(set(prev) - set(nxt)):
        ops.append({"op": "remove", "id": pid})
    for pid in sorted(nxt):
        if pid not in prev:
            ops.append({"op": "add", "id": pid, "primitive": nxt[pid]})
            continue
        a, b = prev[pid], nxt[pid]
        if a == b:
            continue
        if a.get("type") == b.get("type") and a.get("x") == b.get("x") and a.get("y") == b.get("y"):
            changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
            if changed <= {"x", "y"}:
                ops.append({"op": "move", "id": pid, "x": b.get("x"), "y": b.get("y")})
            else:
                ops.append({"op": "update", "id": pid, "primitive": b})
        elif a.get("type") == b.get("type") and {k for k in set(a) | set(b) if a.get(k) != b.get(k)} <= {"x", "y"}:
            ops.append({"op": "move", "id": pid, "x": b.get("x", 0), "y": b.get("y", 0)})
        else:
            ops.append({"op": "update", "id": pid, "primitive": b})
    return ops


def initial_meta_state() -> dict[str, Any]:
    return {"config_library": {}, "index": [], "history": [], "render_state": {}, "frame_no": 0, "runtime": {}}


def meta_fn(state: dict[str, Any] | None, events: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """元统一体 fn：1 更新配置库 2 解释配置生成增量渲染帧 3 生成统一体索引。纯函数。"""
    st = copy.deepcopy(state if isinstance(state, dict) and state else initial_meta_state())
    outputs: list[dict[str, Any]] = []
    for ev in events or []:
        if not isinstance(ev, dict):
            continue
        kind = ev.get("kind")
        payload = ev.get("payload") if isinstance(ev.get("payload"), dict) else {}
        if kind == "ConfigChanged":
            cfg = payload.get("config") if isinstance(payload.get("config"), dict) else {}
            old_prims = st.get("render_state") or {}
            new_prims = build_primitives(cfg, st.get("runtime") or {}, [])
            changed_paths = [p for p in diff_primitives(old_prims, new_prims) if p.get("op") in ("add", "remove") or p.get("primitive", {}).get("body_id") or not str(p.get("id", "")).startswith("card:")]
            ops = diff_primitives(old_prims, new_prims)
            st["config_library"] = copy.deepcopy(cfg)
            st["render_state"] = new_prims
            ids = [str(b.get("id")) for b in cfg.get("bodies") or [] if isinstance(b, dict)]
            st["index"] = ids
            st["frame_no"] = int(st.get("frame_no", 0)) + 1
            st["history"] = (list(st.get("history") or []) + [{"change_id": payload.get("change_id"), "frame_no": st["frame_no"], "bodies": ids}])[-32:]
            outputs.append({"kind": "RenderFrameEvent", "payload": {"ops": ops, "frame_no": st["frame_no"],
                                                                     "revision": payload.get("change_id"), "incremental": True}})
            outputs.append({"kind": "BodyGenerationEvent", "payload": {"bodies": ids, "frame_no": st["frame_no"]}})
        elif kind == "RuntimeEvent":
            runtime = payload.get("runtime") if isinstance(payload.get("runtime"), dict) else {}
            new_prims = build_primitives(st.get("config_library") or {}, runtime, payload.get("problems") or [])
            old_prims = st.get("render_state") or {}
            ops = diff_primitives(old_prims, new_prims)
            st["runtime"] = copy.deepcopy(runtime)
            st["render_state"] = new_prims
            st["frame_no"] = int(st.get("frame_no", 0)) + 1
            outputs.append({"kind": "RenderFrameEvent", "payload": {"ops": ops, "frame_no": st["frame_no"],
                                                                     "revision": payload.get("change_id") or "runtime", "incremental": True}})
    return st, outputs
