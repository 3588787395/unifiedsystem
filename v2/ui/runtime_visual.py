"""引擎主循环 / TimerHeap / 卡片定时器环的强制可视化（纯展示派生）。

数据全部来自 RuntimeSample 的真实载荷（engine.*、timer.*、op_trace、event_trace、
observation）与配置的 timer 契约；本模块不计算规则真值、不伪造运行数字。
"""
from __future__ import annotations

import math
from typing import Any

from . import canvas_design as design

ENGINE_COLOR = "#29b6f6"
ENGINE_IDLE = "#2a3a4d"
TIMER_COLOR = "#e0b341"
TEXT = "#c8d4e6"
MUTED = "#7c8ea8"


def _p(pid: str, layer: str, shape: str, x: float, y: float, **kw: Any) -> dict[str, Any]:
    item = {"id": pid, "layer": layer, "shape": shape, "x": x, "y": y}
    item.update(kw)
    return item


def _cfg_timers(bodies: list[dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for body in bodies:
        bid = str(body.get("id") or "")
        for conf in body.get("timer") or []:
            if isinstance(conf, dict) and conf.get("kind"):
                out[(bid, str(conf["kind"]))] = conf
    return out


def _fmt_end(v: Any) -> str:
    if v is None:
        return "?"
    try:
        if math.isinf(float(v)):
            return "∞"
    except Exception:
        pass
    s = str(v).strip().lower()
    return "∞" if s in ("inf", "infinity", "+inf") else str(v)


def _running_entries(timer: dict[str, Any]) -> list[list[Any]]:
    entries: list[list[Any]] = []
    for item in timer.get("running") or []:
        try:
            if isinstance(item, dict):
                entries.append([str(item.get("body")), str(item.get("kind")), float(item.get("next"))])
            elif len(item) >= 3:
                entries.append([str(item[0]), str(item[1]), float(item[2])])
        except Exception:
            continue
    entries.sort(key=lambda e: (e[2], e[0], e[1]))
    return entries


def _latest_timer_event(runtime: dict[str, Any]) -> dict[str, Any] | None:
    for ev in reversed(runtime.get("event_trace") or []):
        if isinstance(ev, dict) and ev.get("kind") == "TimerEvent":
            return ev
    timer = runtime.get("timer") if isinstance(runtime.get("timer"), dict) else {}
    recent = timer.get("recent") if isinstance(timer.get("recent"), list) else []
    if recent and isinstance(recent[-1], (list, tuple)) and len(recent[-1]) >= 3:
        return {"subject": f"{recent[-1][0]}·{recent[-1][1]}", "ts": recent[-1][2], "kind": "TimerEvent"}
    return None


def _engine_lines(runtime: dict[str, Any]) -> list[str]:
    eng = runtime.get("engine") if isinstance(runtime.get("engine"), dict) else {}
    obs = runtime.get("observation") if isinstance(runtime.get("observation"), dict) else {}
    timer = runtime.get("timer") if isinstance(runtime.get("timer"), dict) else {}
    if not eng and not runtime.get("timer") and not runtime.get("op_trace"):
        return ["引擎主循环 · 等待 RuntimeSample", "最近 fn 调用: —", "观测账本: —"]
    bus = eng.get("bus") if isinstance(eng.get("bus"), dict) else {}
    lines = [
        f"引擎主循环 tick→deliver: 循环 #{eng.get('loop', '—')} · 投递累计 {eng.get('delivered', '—')} · 图版本 v{eng.get('graph_version', runtime.get('graph_version', '—'))} · 挂载体 {eng.get('bodies', '—')}",
        f"背压: queued {bus.get('queued', '—')} · dropped {bus.get('dropped', '—')} · hits {bus.get('backpressure', '—')} · streams {bus.get('streams', '—')}",
    ]
    ops = runtime.get("op_trace") or []
    if ops and isinstance(ops[-1], dict):
        op = ops[-1]
        outs = [str(o.get("kind") if isinstance(o, dict) else o) for o in (op.get("outputs") or [])]
        lines.append(f"最近 fn 调用: {op.get('body', '?')} · {op.get('kind', '?')} · {op.get('elapsed_ms', '?')}ms → 产出 {'+'.join(outs) if outs else '—'}")
    else:
        lines.append("最近 fn 调用: —")
    limit = obs.get("limit", 4096)
    op_n = obs.get("op_trace", len(ops)); ev_n = obs.get("event_trace", len(runtime.get("event_trace") or []))
    lines.append(f"观测账本: op_trace {op_n}/{limit} · event_trace {ev_n}/{limit} · saturated {obs.get('saturated', False)}")
    lines.append(f"定时触发累计: fired {timer.get('fired', '—')} · renewals {timer.get('renewals', '—')} · heap size {timer.get('size', '—')}")
    return lines


def engine_panel(runtime: dict[str, Any], bodies: list[dict[str, Any]], positions: dict[str, tuple[float, float]]) -> list[dict[str, Any]]:
    if not positions:
        return []
    min_x = min(p[0] for p in positions.values())
    max_x = max(p[0] for p in positions.values()) + design.CARD_W
    min_y = min(p[1] for p in positions.values())
    x, y, w, h = min_x, min_y - 62.0, max_x - min_x, 48.0
    lines = _engine_lines(runtime)
    eng = runtime.get("engine") if isinstance(runtime.get("engine"), dict) else {}
    active = bool(eng) or bool(runtime.get("timer"))
    col = ENGINE_COLOR if active else ENGINE_IDLE
    title = lines[0]
    last_op = lines[2] if len(lines) > 2 else lines[-1]
    obs = lines[3] if len(lines) > 3 else ""
    # 首行：引擎身份 + 循环/投递/图版本 + 背压；次行：观测账本与最近一次 fn 调用
    title_text = (title + " ｜ " + lines[1]) if active and len(lines) > 1 else title
    out: list[dict[str, Any]] = [
        _p("runtime.engine.frame", "浮层", "圆角矩形", x, y, w=w, h=h, color="#071624", stroke=col, strokeWidth=1.8, details=lines),
        _p("runtime.engine.heartbeat", "浮层", "圆", x + 20.0, y + 24.0, r=9.0, color=col, marker="ring",
           animate="pulse" if active else None, running=active, role="engine.heartbeat"),
        _p("runtime.engine.title", "浮层", "文字", x + 38.0, y + 5.0, text=title_text, size=12.0,
           color="#9be7ff" if active else MUTED, weight="bold"),
        _p("runtime.engine.last_op", "浮层", "文字", x + 12.0, y + 26.0,
           text=(last_op + " ｜ " + obs).strip(" ｜"), size=9.6, color=TEXT if active else MUTED),
    ]
    # 引擎 → 顶层卡片（每列第一行）调用箭头：真实表示引擎 deliver 调用卡片 fn
    for bid, (px, py) in positions.items():
        if abs(py - min_y) < 1e-6:
            out.append(_p(f"runtime.engine.call.{bid}", "连线", "箭头", px + design.CARD_W / 2.0, y + h,
                          x2=px + design.CARD_W / 2.0, y2=py - 2.0, stroke=col, strokeWidth=1.3,
                          dash=[4, 3], target=str(bid)))
    return out


def _timer_lines(runtime: dict[str, Any], bodies: list[dict[str, Any]], runtime_ts: float) -> list[str]:
    timer = runtime.get("timer") if isinstance(runtime.get("timer"), dict) else {}
    entries = _running_entries(timer)
    if not timer and not entries:
        return ["唯一定时器堆 TimerHeap · 等待 RuntimeSample"]
    cfg = _cfg_timers(bodies)
    ev = _latest_timer_event(runtime)
    ev_txt = (f"{ev.get('subject', '?')} #{ev.get('seq', '?')}" if ev and ev.get("seq") is not None else (f"{ev.get('subject', '?')} @{float(ev.get('ts', 0)):.1f}s" if ev else "—"))
    lines = [f"唯一定计时器堆 TimerHeap: 注册 {timer.get('size', len(entries))} 项 · 已触发 {timer.get('fired', '—')} · 续订 {timer.get('renewals', '—')} · 最早 next {timer.get('earliest', '—')} · rejected {len(timer.get('rejected') or [])} · 最近 TimerEvent: {ev_txt}"]
    for i, (bid, kind, nxt) in enumerate(entries):
        conf = cfg.get((bid, kind)) or {}
        interval = conf.get("interval", "?")
        try:
            interval_s = f"{float(interval):.1f}s"
        except Exception:
            interval_s = str(interval)
        rem = max(0.0, nxt - float(runtime_ts)) if runtime_ts else None
        rem_s = f"{rem:.1f}s" if rem is not None else "—"
        flag = "▶ 最早 · " if i == 0 else ""
        lines.append(f"{flag}◷ {bid} · {kind}  next={nxt:.2f}  剩余 {rem_s}  interval={interval_s}  end={_fmt_end(conf.get('end_time'))}")
    if not entries:
        configured = [f"{b.get('id')}.{c.get('kind')}" for b in bodies for c in (b.get('timer') or []) if isinstance(c, dict)]
        lines.append("已配置待注册: " + (", ".join(configured) if configured else "无"))
    return lines


def timer_panel(runtime: dict[str, Any], bodies: list[dict[str, Any]], positions: dict[str, tuple[float, float]], runtime_ts: float = 0.0) -> list[dict[str, Any]]:
    if not positions:
        return []
    min_x = min(p[0] for p in positions.values())
    max_x = max(p[0] for p in positions.values()) + design.CARD_W
    max_y = max(p[1] for p in positions.values()) + design.CARD_H
    x, w = min_x, max_x - min_x
    y = max_y + 118.0
    timer = runtime.get("timer") if isinstance(runtime.get("timer"), dict) else {}
    entries = _running_entries(timer)
    cols = 2 if len(entries) > 3 else 1
    rows_n = max(1, math.ceil(len(entries) / cols)) if entries else 1
    h = max(122.0, 36.0 + rows_n * 17.0 + 10.0)
    lines = _timer_lines(runtime, bodies, runtime_ts)
    active = bool(timer)
    out: list[dict[str, Any]] = [
        _p("runtime.timer.frame", "浮层", "圆角矩形", x, y, w=w, h=h, color="#0d1420", stroke=TIMER_COLOR if active else ENGINE_IDLE,
           strokeWidth=1.8, details=lines),
        _p("runtime.timer.title", "浮层", "文字", x + 12.0, y + 6.0, text=lines[0], size=11.5, color="#ffd166" if active else MUTED, weight="bold"),
    ]
    if not entries:
        out.append(_p("runtime.timer.empty", "浮层", "文字", x + 12.0, y + 30.0, text=lines[1] if len(lines) > 1 else "当前无注册定时器", size=10.0, color=MUTED))
        return out
    cfg = _cfg_timers(bodies)
    col_w = (w - 24.0) / cols
    for i, (bid, kind, nxt) in enumerate(entries[:12]):
        col_i, row_i = divmod(i, rows_n)
        rx, ry = x + 12.0 + col_i * col_w, y + 30.0 + row_i * 17.0
        conf = cfg.get((bid, kind)) or {}
        try:
            interval_s = f"{float(conf.get('interval', 1.0)):.1f}s"
        except Exception:
            interval_s = str(conf.get("interval", "?"))
        rem = max(0.0, nxt - float(runtime_ts)) if runtime_ts else None
        rem_s = f"{rem:.1f}s" if rem is not None else "—"
        flag = "▶ 最早 · " if i == 0 else "◷ "
        txt = f"{flag}{bid} · {kind}  next={nxt:.2f}  剩余 {rem_s}  interval={interval_s}  end={_fmt_end(conf.get('end_time'))}"
        if i == 0:
            out.append(_p("runtime.timer.earliest.box", "浮层", "圆角矩形", rx - 4.0, ry - 1.0, w=min(col_w - 8.0, 760.0), h=16.0,
                          color="#2a1e08", stroke=TIMER_COLOR, strokeWidth=1.0))
        out.append(_p(f"runtime.timer.row.{bid}.{kind}", "浮层", "文字", rx, ry, text=txt, size=9.6,
                      color="#ffd166" if i == 0 else TEXT, weight="bold" if i == 0 else "normal"))
    return out


def panels(runtime: dict[str, Any], bodies: list[dict[str, Any]], positions: dict[str, tuple[float, float]], runtime_ts: float = 0.0) -> list[dict[str, Any]]:
    """运行时全部强制可视化面板（引擎主循环条 + TimerHeap 定时器堆）。"""
    rt = runtime if isinstance(runtime, dict) else {}
    return engine_panel(rt, bodies, positions) + timer_panel(rt, bodies, positions, runtime_ts)


def bounds(positions: dict[str, tuple[float, float]], prims: list[dict[str, Any]], card_w: float, card_h: float) -> dict[str, float]:
    """结界/画布边界：覆盖卡片、引擎主循环条、TimerHeap 面板与预留边距。"""
    if not positions:
        return {"x": 60.0, "y": 60.0, "w": 900.0, "h": 520.0}
    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    x0, y0 = min(xs) - 16, min(ys) - 104
    x1 = max(xs) + card_w + 16
    y1 = max(ys) + card_h + 104
    runtime_bottom = max((float(p.get("y", 0)) + float(p.get("h", 0)) for p in prims
                          if str(p.get("id", "")).startswith(("runtime.engine.", "runtime.timer."))), default=0.0)
    if runtime_bottom:
        y1 = max(y1, runtime_bottom + 18.0)
    return {"x": x0, "y": y0, "w": max(x1 - x0, 600.0), "h": max(y1 - y0, 400.0)}



def merge_runtime_sample(state: dict, payload: dict) -> dict:
    """R98: RuntimeSample 替换 state['运行'] 时保留 meta 已消费的运行期控制投影。"""
    prev = state.get("运行") if isinstance(state, dict) else None
    merged = dict(payload or {})
    if isinstance(prev, dict) and "control" in prev:
        merged["control"] = prev["control"]
    return merged


def on_timer_event(state: dict, event: dict) -> None:
    """R98: meta.self 订阅 engine.to_bus 后只将自身 autovalidate 定时事件计入管线状态。"""
    pay = event.get("payload") or {}
    if str(pay.get("body_id") or event.get("subject") or "") == "meta.self" and str(pay.get("kind") or "") == "autovalidate":
        state.setdefault("管线状态", {})["autovalidate"] = pay.get("ts")


def consume_control_event(state: dict, event: dict) -> None:
    """R98: 元统一体真实消费 ControlEvent（v7.0 L79 / cat=Ctrl），投影到运行态并保留最近历史。"""
    pay = event.get("payload") or {}
    target = str(pay.get("target") or event.get("subject") or "")
    action = str(pay.get("action") or "")
    if not target or not action:
        return
    run = state.setdefault("运行", {})
    if not isinstance(run, dict):
        run = state["运行"] = {}
    controls = run.setdefault("control", {})
    if not isinstance(controls, dict):
        controls = run["control"] = {}
    entry = controls.setdefault(target, {"enabled": True, "history": []})
    if action == "disable":
        entry["enabled"] = False
    elif action == "enable":
        entry["enabled"] = True
    entry["last_action"] = action
    entry["last_ts"] = event.get("ts")
    entry["last_reason"] = str(pay.get("reason") or "")
    if isinstance(pay.get("merged_params"), dict):
        entry["params"] = dict(pay.get("merged_params") or {})
    if isinstance(pay.get("timer"), dict):
        entry["timer"] = dict(pay.get("timer") or {})
    if "applied" in pay:
        entry["applied"] = bool(pay.get("applied"))
    if "timer_applied" in pay:
        entry["timer_applied"] = bool(pay.get("timer_applied"))
    history = entry.setdefault("history", [])
    history.append({"action": action, "ts": event.get("ts"), "seq": event.get("seq"),
                    "applied": pay.get("applied"), "timer_applied": pay.get("timer_applied")})
    del history[:-12]
    ring = state.setdefault("最近事件", {}).setdefault(target, [])
    ring.append({"category": event.get("category", "Control"), "kind": event.get("kind", "ControlEvent"),
                 "action": action, "ts": event.get("ts"), "seq": event.get("seq")})
    del ring[:-8]
