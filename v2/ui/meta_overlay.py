"""UI 视图派生辅助：实时状态摘要、端口详情、连线契约与异常详情。

从元统一体迁出（R7：元统一体 ≤660 行）；本模块只做展示字段派生，不产生业务行为。
"""
from __future__ import annotations

import json
from typing import Any

from . import canvas_design as design


def runtime_status(body: dict[str, Any], bid: str, runtime_states: dict[str, Any],
                   timer_running: list[Any], runtime_ts: float) -> dict[str, Any]:
    """实时 state 摘要/窗口填充 + 真实定时器倒计时（v18.0 V4/V11）。"""
    state_text, state_fill = None, None
    live_state = runtime_states.get(bid) if isinstance(runtime_states, dict) else None
    raw_state = (live_state or {}).get("state") if isinstance(live_state, dict) else None
    if isinstance(raw_state, dict) and raw_state:
        cnt = raw_state.get("count")
        win = body.get("params", {}).get("window") if isinstance(body.get("params"), dict) else None
        if isinstance(win, dict):
            win = win.get("default")
        if isinstance(cnt, (int, float)) and isinstance(win, (int, float)) and win > 0:
            state_fill = max(0.0, min(1.0, float(cnt) / float(win)))
            state_text = f"count={cnt}/{int(win)} last={str(raw_state.get('last', ''))[:10]}"
        else:
            try:
                state_text = json.dumps(raw_state, ensure_ascii=False, sort_keys=True, default=str)[:42]
            except Exception:
                state_text = str(raw_state)[:42]
    timer_text, timer_fill = None, None
    timer_active, timer_kind, timer_remaining, timer_interval = False, None, None, None
    configured_timers = body.get("timer") or []
    if configured_timers:
        for item in timer_running:
            try:
                tb, tk, tnext = item[0], item[1], item[2]
            except Exception:
                continue
            if tb != bid:
                continue
            conf = next((c for c in configured_timers if isinstance(c, dict) and c.get("kind") == tk), None)
            if conf is None:
                continue
            try:
                interval = float(conf.get("interval") or 1.0)
            except Exception:
                interval = 1.0
            remaining = max(0.0, float(tnext) - (runtime_ts or 0.0)) if runtime_ts else float(interval)
            timer_text = f"{tk} {remaining:.1f}s"
            timer_fill = max(0.0, min(1.0, remaining / interval)) if interval > 0 else None
            timer_active, timer_kind, timer_remaining, timer_interval = True, str(tk), remaining, interval
            break
        if timer_text is None:
            first = configured_timers[0] if isinstance(configured_timers[0], dict) else {}
            timer_text = f"{first.get('kind', 'timer')}@{first.get('interval', '?')}s"
            timer_kind = str(first.get("kind") or "timer")
            try:
                timer_interval = float(first.get("interval") or 1.0)
            except Exception:
                timer_interval = None
    return {"state_text": state_text, "state_fill": state_fill, "timer_text": timer_text, "timer_fill": timer_fill,
            "timer_active": timer_active, "timer_kind": timer_kind, "timer_remaining": timer_remaining, "timer_interval": timer_interval}


def edge_row(src: str, dst: str, stream: str, item: dict[str, Any], contract: dict[str, Any],
             body: dict[str, Any] | None, particles: Any) -> dict[str, Any]:
    """一条订阅边：补 schema/sem/事件种类/端口族，供 route_edges 画差异化线型与粒子形状。"""
    payload_sem = item.get("payload") or contract.get("payloadSemantics") or contract.get("payload_semantics") or "snapshot"
    backpressure = item.get("backpressure") or contract.get("backpressure") or "block"
    schema = str(contract.get("schema") or "")
    style = design.port_style(str(stream), schema, payload_sem, backpressure, "in", body, contract, item)
    return {"src": src, "dst": dst, "stream": stream, "particles": particles,
            "payload": payload_sem, "backpressure": backpressure, "schema": schema,
            "sem": payload_sem, "event_kind": style["event_kind"], "port_family": style["family"]}


def port_detail_lines(body: dict[str, Any], contracts: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """逐端口展示 数据类型 · 事件种类 · 端口族 · sem · 背压（颜色/形状/边框/线型的数据来源）。"""
    out: list[dict[str, str]] = []
    for direction, key, title in (("in", "subscribe", "输入端口"), ("out", "produce", "输出端口")):
        for item in body.get(key) or []:
            stream = str(item.get("stream") or "?") if isinstance(item, dict) else str(item)
            contract = contracts.get(stream) or {}
            schema = str(contract.get("schema") or "")
            sem = (item.get("payload") if isinstance(item, dict) else None) or contract.get("payloadSemantics") or contract.get("payload_semantics") or "snapshot"
            bp = (item.get("backpressure") if isinstance(item, dict) else None) or contract.get("backpressure") or "block"
            st = design.port_style(stream, schema, sem, bp, direction, body, contract, item if isinstance(item, dict) else None)
            out.append({"k": f"{title} {stream}", "v": f"{st['schema'] or '?'} · {st['event_kind']} · 族{st['family']}({st['marker']}) · sem={st['sem']} · 背压={st['bp']}"})
    return out


def live_state_line(runtime: dict[str, Any], body_id: str) -> list[dict[str, str]]:
    states = runtime.get("states") if isinstance(runtime, dict) else None
    live_state = ((states.get(body_id) or {}).get("state")) if isinstance(states, dict) else None
    if not (isinstance(live_state, dict) and live_state):
        return []
    try:
        txt = json.dumps(live_state, ensure_ascii=False, sort_keys=True, default=str)
    except Exception:
        txt = str(live_state)
    return [{"k": "state 实时值", "v": txt[:120]}]


def anomaly_detail_lines(anomaly: dict[str, Any] | None) -> list[dict[str, str]]:
    if not anomaly:
        return [{"k": "异常原因", "v": "无", "cls": "ok"}]
    out = [{"k": "异常原因", "v": f"[{anomaly.get('severity')}] {anomaly.get('message')}", "cls": "bad" if anomaly.get("severity") == "错误" else "warn"}]
    triggered = [name for name, on in (anomaly.get("rules") or {}).items() if on]
    out.append({"k": "异常规则", "v": ", ".join(triggered) or "—", "cls": "bad"})
    since, now = anomaly.get("since"), anomaly.get("now")
    held = f"{float(now) - float(since):.1f}s" if since is not None and now is not None else "—（本条规则无时间维度）"
    out.append({"k": "持续多久", "v": held})
    out.append({"k": "最近输入", "v": str(anomaly.get("in", 0))})
    out.append({"k": "最近输出", "v": str(anomaly.get("out", 0))})
    out.append({"k": "建议检查", "v": str(anomaly.get("hint") or "—"), "cls": "warn"})
    return out


def refs(items: Any) -> list[str]:
    if not isinstance(items, list):
        return []
    return [i.get("stream", "") if isinstance(i, dict) else str(i) for i in items]


def is_green(evidence: dict[str, Any]) -> bool:
    """六件事全过 = 绿卡（进度分子的唯一判据，v18.0 §7.3）。"""
    six = evidence.get("six") or {}
    return bool(six) and all(six.values())


def modules_on(body: dict[str, Any]) -> dict[str, bool]:
    """逐体 M1–M11 开关：把 `modules` 块归一化为词键（缺省/缺项视为开）。"""
    from ..seal.formation import normalize_modules
    from . import canvas_design as cv
    try:
        return dict(normalize_modules(body.get("modules"), body.get("id") or "<unknown>"))
    except ValueError:
        return {word: True for _, word in cv.MODULE_LABELS}


def runtime_engine_lines(runtime: dict[str, Any]) -> list[dict[str, str]]:
    """引擎主循环面板可点击详情（真实 RuntimeSample 的 engine/timer/op_trace/observation）。"""
    from . import runtime_visual as rv
    lines = rv._engine_lines(runtime if isinstance(runtime, dict) else {})
    return [{"k": f"引擎 {i + 1}", "v": str(txt)} for i, txt in enumerate(lines)]


def runtime_timer_lines(runtime: dict[str, Any], bodies: list[dict[str, Any]], runtime_ts: float) -> list[dict[str, str]]:
    """TimerHeap 面板可点击详情（注册项/最早触发/interval/end/TimerEvent）。"""
    from . import runtime_visual as rv
    lines = rv._timer_lines(runtime if isinstance(runtime, dict) else {}, bodies, runtime_ts)
    return [{"k": f"定时器 {i + 1}", "v": str(txt)} for i, txt in enumerate(lines)]


def runtime_detail(body_id: str, runtime: dict[str, Any], cfg_bodies: list[dict[str, Any]], runtime_ts: float) -> dict[str, Any] | None:
    """引擎主循环 / TimerHeap 面板的点击详情分发。"""
    if body_id == "runtime.engine":
        return {"kind": "Detail", "id": body_id, "lines": runtime_engine_lines(runtime)}
    if body_id == "runtime.timer":
        return {"kind": "Detail", "id": body_id, "lines": runtime_timer_lines(runtime, cfg_bodies, runtime_ts)}
    return None
