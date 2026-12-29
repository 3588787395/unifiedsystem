"""运行期控制面：真实 ControlEvent / 引擎层启用-禁用 / 事件积压与回放恢复。

设计依据：
- `deepseek_txt_20261209_b4af19.txt` L79：MetaBody 订阅 `ControlEvent`（启用/禁用/热更新）；
- `deepseek_txt_20261123_100f4f.txt` M11：`control` 模块关闭时不接受启用/禁用/热更新 Control 事件；
- `deepseek_text_20261107_8121c1.txt` 问题 20：业务统一体禁用/暂停时池事件积压与恢复，
  v0.5 注：积压由背压/丢弃策略处理。

实现不修改冻结的 `v2/engine/engine.py`：通过公开的运行期组合点替换业务体实例的 `fn`
（BodyInstance.fn 是实例槽）形成运行期门闸，进入禁用态时不执行原 fn，而是将事件
放入有界积压队列（满时按丢弃策略淘汰最旧事件）；启用时先按序回放积压并恢复真实产出。
同时通过 `engine.to_bus` 发布 `Control` 类 `ControlEvent`，使引擎/元统一体/观测端可见。
"""
from __future__ import annotations

import copy
import threading
import time
from collections import deque
from typing import Any

CONTROL_STREAM = "engine.to_bus"
DEFAULT_BACKLOG_CAPACITY = 64


class ControlPlane:
    """绑定到单个 Engine 的运行期控制面（不侵入 Engine 源码）。"""

    def __init__(self, engine: Any, capacity: int = DEFAULT_BACKLOG_CAPACITY, history_limit: int = 256,
                 rebuild_fn: Any = None) -> None:
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
            raise ValueError("ControlPlane capacity 必须是正整数")
        self.engine = engine
        self.rebuild_fn = rebuild_fn
        self.default_capacity = capacity
        self.history_limit = history_limit
        self.states: dict[str, dict[str, Any]] = {}
        self.events: list[dict[str, Any]] = []
        self.lock = threading.RLock()
        try:
            bus = getattr(engine, "bus", None)
            if bus is not None and hasattr(bus, "declared") and not bus.declared(CONTROL_STREAM):
                bus.declare({"name": CONTROL_STREAM, "schema": "json", "payloadSemantics": "snapshot",
                             "backpressure": "drop", "capacity": 256})
        except Exception:
            pass

    # ------------------------------------------------------------ 基础
    def _body(self, body_id: str) -> Any:
        return (getattr(self.engine, "bodies", {}) or {}).get(str(body_id))

    @staticmethod
    def _modules(body: Any) -> dict[str, bool]:
        mods = getattr(body, "modules", None)
        if isinstance(mods, dict):
            return dict(mods)
        cfg = {}
        try:
            if hasattr(body, "body_config"):
                cfg = body.body_config() or {}
        except Exception:
            cfg = {}
        raw = cfg.get("modules") if isinstance(cfg, dict) else None
        if isinstance(raw, dict) and raw.get("control") is False:
            return {"control": False}
        return {"control": True}

    def _capacity_for(self, body: Any, capacity: int | None) -> int:
        if capacity is not None:
            if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity <= 0:
                raise ValueError("backlog capacity 必须是正整数")
            return capacity
        try:
            cfg = body.body_config() if hasattr(body, "body_config") else {}
        except Exception:
            cfg = {}
        params = cfg.get("params") if isinstance(cfg, dict) else None
        val = params.get("backlog_capacity") if isinstance(params, dict) else None
        if isinstance(val, int) and not isinstance(val, bool) and val > 0:
            return val
        return self.default_capacity

    def _emit(self, action: str, body_id: str, reason: str = "", actor: str = "control", extra: dict[str, Any] | None = None) -> dict[str, Any]:
        now = float(self.engine.clock()) if callable(getattr(self.engine, "clock", None)) else time.time()
        payload = {"action": action, "target": body_id, "reason": str(reason or ""), "actor": str(actor or "control"), "ts": now}
        if extra:
            payload.update(extra)
        ev: dict[str, Any] = {"action": action, "target": body_id, "ts": now, **({"extra": copy.deepcopy(extra)} if extra else {})}
        try:
            env = self.engine._envelope("Control", "ControlEvent", body_id, payload, now)
            signal = self.engine.publish(CONTROL_STREAM, env)
            ev.update({"id": env.get("id"), "seq": env.get("seq"), "event": env, "signal": signal})
        except Exception as exc:  # 控制事件发布失败不能掩盖已生效的控制状态，但必须如实记录
            ev["error"] = f"{type(exc).__name__}: {exc}"
        self.events.append(ev)
        if len(self.events) > self.history_limit:
            del self.events[: len(self.events) - self.history_limit]
        return ev

    # ------------------------------------------------------------ 门闸
    def _make_gate(self, body_id: str, original_fn: Any):
        plane = self

        def gate(body: Any, event: dict[str, Any], engine: Any):
            st = plane.states.get(body_id)
            if not st or st.get("enabled"):
                return original_fn(body, event, engine)
            backlog: deque = st["backlog"]
            dropped = False
            if len(backlog) >= st["capacity"]:
                backlog.popleft()
                st["dropped"] += 1
                dropped = True
            backlog.append(event)
            st["queued_total"] += 1
            st["backlog_depth"] = len(backlog)
            st["last_queued_kind"] = event.get("kind") if isinstance(event, dict) else None
            st["overflow_drops_last"] = dropped
            # 引擎在调用 fn 前先记了 in；被门闸挡住、尚未执行的事件不计入已处理 in。
            cnt = engine.counters.get(body_id)
            if isinstance(cnt, dict) and int(cnt.get("in", 0)) > 0:
                cnt["in"] = int(cnt["in"]) - 1
            return body.state, []

        return gate

    def _replay_one(self, body: Any, body_id: str, original_fn: Any, event: dict[str, Any]) -> int:
        from ..core.observer import record_op

        engine = self.engine
        count = engine.counters.setdefault(body_id, {"in": 0, "out": 0})
        count["in"] = int(count.get("in", 0)) + 1
        prev_state = copy.deepcopy(body.state)
        t0 = time.perf_counter()
        state, out = original_fn(body, event, engine)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 4)
        observer = getattr(engine, "observer", None)
        if observer is not None and hasattr(observer, "transition"):
            state, out = observer.transition(engine, body_id, body, event, prev_state, state, out)
        elif hasattr(engine, "_transition"):
            state, out = engine._transition(body_id, body, event, prev_state, state, out)
        else:
            state, out = engine._state_transition(body_id, body, event, prev_state, state, out)
        body.state = state
        outputs: list[dict[str, Any]] = []
        published = 0
        for out_item in out or []:
            out_stream = out_item.get("stream", "")
            if not out_stream:
                raise ValueError(f"{body_id} 产出事件缺 stream")
            env = engine._envelope(out_item.get("category", "Event"), out_item.get("kind", "Event"), body_id,
                                   out_item.get("payload", {}), engine.clock(), out_item.get("meta", {}))
            signal = engine.publish(out_stream, env)
            outputs.append({"id": env["id"], "seq": env["seq"], "stream": out_stream,
                            "kind": out_item.get("kind", "Event"), "payload": out_item.get("payload", {})})
            if signal != "ok":
                count[signal] = count.get(signal, 0) + 1
                continue
            count["out"] = int(count.get("out", 0)) + 1
            published += 1
            try:
                engine._remember(engine.deliveries, {"from": body_id, "stream": out_stream, "kind": out_item.get("kind", "Event")})
            except Exception:
                pass
        try:
            record_op(engine, event, "control.backlog.replay", body_id, prev_state, state, outputs, elapsed_ms)
        except Exception:
            pass
        return published

    # ------------------------------------------------------------ 控制 API
    def status(self, body_id: str | None = None) -> dict[str, Any]:
        with self.lock:
            if body_id is not None:
                st = self.states.get(str(body_id))
                if st:
                    return {"ok": True, "id": str(body_id), **self._public(st)}
                body = self._body(str(body_id))
                if body is None:
                    return {"ok": False, "detail": f"统一体不存在: {body_id}"}
                return {"ok": True, "id": str(body_id), "enabled": True, "backlog_depth": 0, "capacity": self._capacity_for(body, None),
                        "dropped": 0, "queued_total": 0, "replayed": 0, "control_events": len(self.events)}
            rows = {bid: {"enabled": True, "backlog_depth": 0} for bid in sorted((getattr(self.engine, "bodies", {}) or {}).keys())}
            for bid, st in self.states.items():
                rows[bid] = self._public(st)
            return {"ok": True, "bodies": rows, "control_events": list(self.events[-20:]), "capacity_default": self.default_capacity}

    @staticmethod
    def _public(st: dict[str, Any]) -> dict[str, Any]:
        return {"enabled": bool(st.get("enabled", True)), "backlog_depth": len(st.get("backlog") or []),
                "capacity": st.get("capacity"), "dropped": st.get("dropped", 0), "queued_total": st.get("queued_total", 0),
                "replayed": st.get("replayed", 0), "disabled_at": st.get("disabled_at"),
                "enabled_at": st.get("enabled_at"), "reason": st.get("reason", ""),
                "hot_updates": list(st.get("hot_updates") or [])}

    def disable(self, body_id: str, reason: str = "", actor: str = "control", capacity: int | None = None) -> dict[str, Any]:
        bid = str(body_id or "")
        body = self._body(bid)
        if body is None:
            return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "统一体不存在于运行期"}]}
        if not self._modules(body).get("control", True):
            return {"ok": False, "runtime": True, "plugins": False,
                    "problems": [{"rule": "WB-CTRL-TERM", "where": bid, "detail": "统一体 control 模块已关闭（M11），拒绝启用/禁用 Control 事件"}]}
        with self.lock:
            now = float(self.engine.clock())
            st = self.states.get(bid)
            if st is not None and not st.get("enabled"):
                return {"ok": True, "runtime": True, "already_disabled": True, "id": bid, **self._public(st), "event": st.get("last_event")}
            orig = body.fn if st is None or st.get("enabled") else st.get("original_fn")
            cap = self._capacity_for(body, capacity if capacity is not None else (st or {}).get("capacity"))
            if st is None:
                st = {"backlog": deque(), "capacity": cap, "dropped": 0, "queued_total": 0, "replayed": 0,
                      "hot_updates": [], "disabled_at": None, "enabled_at": None, "original_fn": orig}
                self.states[bid] = st
            else:
                st["original_fn"] = orig
                st["capacity"] = cap
            st.update({"enabled": False, "reason": str(reason or ""), "disabled_at": now, "last_queued_kind": None})
            body.fn = self._make_gate(bid, orig)
            ev = self._emit("disable", bid, reason, actor, {"backlog_capacity": cap})
            st["last_event"] = ev
            return {"ok": True, "runtime": True, "id": bid, **self._public(st), "event": ev}

    def enable(self, body_id: str, reason: str = "", actor: str = "control") -> dict[str, Any]:
        bid = str(body_id or "")
        body = self._body(bid)
        if body is None:
            return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "统一体不存在于运行期"}]}
        if not self._modules(body).get("control", True):
            return {"ok": False, "runtime": True,
                    "problems": [{"rule": "WB-CTRL-TERM", "where": bid, "detail": "统一体 control 模块已关闭（M11），拒绝 Control 事件"}]}
        elock = getattr(self.engine, "_deliver_lock", None)
        with (elock if elock is not None else _NullLock()), self.lock:
            now = float(self.engine.clock())
            st = self.states.get(bid)
            if st is None or st.get("enabled"):
                return {"ok": True, "runtime": True, "already_enabled": True, "id": bid, "enabled": True,
                        "backlog_depth": 0, "replayed": 0, "outputs": 0, "event": None}
            orig = st.get("original_fn")
            if not callable(orig):
                return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "原始 fn 缺失，无法恢复"}]}
            body.fn = orig
            st["enabled"] = True
            st["enabled_at"] = now
            st["reason"] = str(reason or st.get("reason") or "")
            pending = list(st["backlog"])
            st["backlog"].clear()
            st["backlog_depth"] = 0
            replayed, outputs, errors = 0, 0, []
            for ev0 in pending:
                try:
                    outputs += self._replay_one(body, bid, orig, ev0)
                    replayed += 1
                except Exception as exc:
                    errors.append(f"{type(exc).__name__}: {exc}")
            st["replayed"] += replayed
            ev = self._emit("enable", bid, reason, actor, {"replayed": replayed, "outputs": outputs, "errors": errors})
            st["last_event"] = ev
            return {"ok": True, "runtime": True, "id": bid, **self._public(st), "replayed": replayed,
                    "outputs": outputs, "errors": errors, "event": ev}

    def hot_update(self, body_id: str, params: dict[str, Any] | None = None, reason: str = "", actor: str = "control",
                   timer: dict[str, Any] | None = None) -> dict[str, Any]:
        """ControlEvent 热更新：校验 control 模块后发布 Control 类事件并真实重建活动实例参数闭包。

        R97 起不再只登记 control_overrides：若构造时提供 rebuild_fn(body, merged_params)->fn，
        则合并旧参数与新参数、重建运行期 fn 并切换 BodyInstance.fn；禁用态下重建的是门闸内保存的
        原始 fn，启用回放时直接使用新参数闭包。重建失败时返回 WB-CTRL-PARAM 且不改动活动实例。
        """
        bid = str(body_id or "")
        body = self._body(bid)
        if body is None:
            return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "统一体不存在于运行期"}]}
        if not self._modules(body).get("control", True):
            return {"ok": False, "runtime": True,
                    "problems": [{"rule": "WB-CTRL-TERM", "where": bid, "detail": "统一体 control 模块已关闭（M11），拒绝热更新 Control 事件"}]}
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "热更新 params 必须是对象"}]}
        if timer is not None and not isinstance(timer, dict):
            return {"ok": False, "runtime": True, "problems": [{"rule": "WB-CTRL", "where": bid, "detail": "热更新 timer 必须是 {kind: interval} 对象"}]}
        with self.lock:
            now = float(self.engine.clock())
            timer_applied = False
            timer_specs_now: list[dict[str, Any]] | None = None
            if timer:
                if not self._modules(body).get("timer", True):
                    return {"ok": False, "runtime": True, "applied": False, "timer_applied": False,
                            "problems": [{"rule": "WB-CTRL-TERM", "where": bid,
                                          "detail": "统一体 timer 模块已关闭（M6），拒绝动态改周期"}]}
                try:
                    def_timer = (body.definition.get("timer") if isinstance(getattr(body, "definition", None), dict) else None) or {}
                    specs = [dict(x) for x in (def_timer.get("specs") or []) if isinstance(x, dict)]
                except Exception:
                    specs = []
                by_kind = {str(x.get("kind")): x for x in specs if x.get("kind")}
                for kind, iv in timer.items():
                    if str(kind) not in by_kind:
                        return {"ok": False, "runtime": True, "applied": False, "timer_applied": False,
                                "problems": [{"rule": "WB-CTRL-TIMER", "where": bid,
                                              "detail": f"定时规格不存在: {kind}（可用: {sorted(by_kind)}）"}]}
                    if isinstance(iv, bool) or not isinstance(iv, (int, float)) or not (float(iv) > 0) or float(iv) == float("inf"):
                        return {"ok": False, "runtime": True, "applied": False, "timer_applied": False,
                                "problems": [{"rule": "WB-CTRL-TIMER", "where": bid,
                                              "detail": f"定时周期必须是正有限数: {kind}={iv!r}"}]}
                heap = getattr(self.engine, "timer", None)
                if heap is None or not hasattr(heap, "unregister") or not hasattr(heap, "register"):
                    return {"ok": False, "runtime": True, "applied": False, "timer_applied": False,
                            "problems": [{"rule": "WB-CTRL-TIMER", "where": bid, "detail": "引擎定时器堆不可用"}]}
                for kind, iv in timer.items():
                    by_kind[str(kind)]["interval"] = iv
                # 先移除旧条目，再按新周期注册（不触碰冻结的 v2/engine/timer.py）
                heap.unregister(bid)
                for spec in specs:
                    end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
                    if not heap.register(bid, str(spec["kind"]), float(spec["interval"]), end, now):
                        return {"ok": False, "runtime": True, "applied": False, "timer_applied": False,
                                "problems": [{"rule": "WB-CTRL-TIMER", "where": bid,
                                              "detail": f"定时器重新注册被拒绝: {spec.get('kind')}"}]}
                timer_specs_now = specs
                timer_applied = True
            st = self.states.setdefault(bid, {"backlog": deque(), "capacity": self._capacity_for(body, None), "dropped": 0,
                                               "queued_total": 0, "replayed": 0, "hot_updates": [], "enabled": True,
                                               "disabled_at": None, "enabled_at": None, "original_fn": body.fn})
            old_params: dict[str, Any] = {}
            try:
                cfg = body.body_config() if hasattr(body, "body_config") else {}
                if isinstance(cfg, dict) and isinstance(cfg.get("params"), dict):
                    old_params.update(cfg["params"])
            except Exception:
                pass
            try:
                if isinstance(getattr(body, "definition", None), dict) and isinstance(body.definition.get("params"), dict):
                    old_params.update(body.definition["params"])
            except Exception:
                pass
            merged = dict(old_params)
            merged.update(copy.deepcopy(params))
            applied = False
            rebuilt = None
            if callable(self.rebuild_fn):
                try:
                    rebuilt = self.rebuild_fn(body, merged)
                    if not callable(rebuilt):
                        raise TypeError("rebuild_fn 未返回可调用 fn")
                    applied = True
                except Exception as exc:
                    return {"ok": False, "runtime": True, "applied": False,
                            "problems": [{"rule": "WB-CTRL-PARAM", "where": bid,
                                          "detail": f"热更新参数重建失败: {type(exc).__name__}: {exc}"}]}
            elif hasattr(body, "rebuild_params") and callable(getattr(body, "rebuild_params")):
                try:
                    rebuilt = body.rebuild_params(merged)
                    applied = callable(rebuilt)
                except Exception as exc:
                    return {"ok": False, "runtime": True, "applied": False,
                            "problems": [{"rule": "WB-CTRL-PARAM", "where": bid,
                                          "detail": f"热更新参数重建失败: {type(exc).__name__}: {exc}"}]}
            if timer_applied and timer_specs_now is not None:
                try:
                    if isinstance(getattr(body, "definition", None), dict):
                        body.definition.setdefault("timer", {})["specs"] = copy.deepcopy(timer_specs_now)
                    if hasattr(body, "_body_config") and isinstance(body._body_config, dict):
                        body._body_config["timer"] = copy.deepcopy(timer_specs_now)
                except Exception:
                    pass
            if applied and rebuilt is not None:
                disabled = not bool(st.get("enabled", True))
                st["original_fn"] = rebuilt
                body.fn = self._make_gate(bid, rebuilt) if disabled else rebuilt
                try:
                    if hasattr(body, "_body_config") and isinstance(body._body_config, dict):
                        body._body_config["params"] = dict(merged)
                    if isinstance(getattr(body, "definition", None), dict):
                        body.definition["params"] = dict(merged)
                except Exception:
                    pass
            upd = {"ts": now, "params": copy.deepcopy(params), "merged_params": copy.deepcopy(merged),
                   "timer": copy.deepcopy(timer) if timer else None, "timer_applied": bool(timer_applied),
                   "reason": str(reason or ""), "actor": str(actor or "control"), "applied": bool(applied)}
            st.setdefault("hot_updates", []).append(upd)
            st["hot_updates"] = st["hot_updates"][-20:]
            try:
                if isinstance(getattr(body, "definition", None), dict):
                    body.definition.setdefault("control_overrides", {})
                    if isinstance(body.definition["control_overrides"], dict):
                        body.definition["control_overrides"].update(copy.deepcopy(params))
            except Exception:
                pass
            ev = self._emit("hot_update", bid, reason, actor, {"params": copy.deepcopy(params),
                                                               "merged_params": copy.deepcopy(merged),
                                                               "timer": copy.deepcopy(timer) if timer else None,
                                                               "timer_applied": bool(timer_applied),
                                                               "applied": bool(applied)})
            st["last_event"] = ev
            return {"ok": True, "runtime": True, "id": bid, "enabled": bool(st.get("enabled", True)),
                    "applied": bool(applied), "timer_applied": bool(timer_applied), "params": dict(merged),
                    "hot_updates": list(st["hot_updates"]), "event": ev}


class _NullLock:
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def control_status(engine: Any) -> dict[str, Any]:
    plane = getattr(engine, "_control_plane", None)
    return plane.status() if isinstance(plane, ControlPlane) else {"ok": True, "bodies": {}, "control_events": []}
