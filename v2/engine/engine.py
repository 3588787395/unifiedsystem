"""引擎 · 唯一循环。

五件事，全部在此，行数为常数：
    1. 唯一定时器触发（先续订、再发布 TimerEvent）
    2. 事件投递（订阅表是数据，无类型分支；统一体递归在 fn 内）
    3. 背压传导（只传信号）
    4. 字节级树形快照存取（不解析内容）
    5. 图版本切换（唯一变更点）

引擎不认识算子/池/画布/日志；任何需要引擎改代码的需求都是抽象错误。
"""
from __future__ import annotations

from typing import Any, Callable

from .bus import Bus
from .envelope import EnvelopeFactory
from .snapshot import SnapshotStore
from .timer import TimerHeap
from ..core.observer import DefaultObserver

TO_BUS_STREAM = "engine.to_bus"


def _invoke_unified_fn(body: Any, state: Any, event: dict[str, Any]) -> tuple[Any, Any]:
    """只接受统一签名 fn(state, events) -> (state, events)；不向 fn 传 body 或 engine。"""
    import inspect
    fn = getattr(body, "fn", None)
    if not callable(fn):
        raise TypeError(f"统一体 {getattr(body, 'id', '?')!r} 缺可调用 fn")
    params = list(inspect.signature(fn).parameters.values())
    if len(params) != 2 or any(p.kind not in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD) for p in params):
        raise TypeError(f"统一体 {getattr(body, 'id', '?')!r} fn 签名必须为 fn(state, events)")
    return fn(state, [event])


def _module_on(body: Any, name: str) -> bool:
    definition = getattr(body, "definition", None)
    modules = definition.get("modules") if isinstance(definition, dict) else None
    return not (isinstance(modules, dict) and modules.get(name) is False)


class Engine:
    OBSERVATION_LIMIT = 4096

    def __init__(
        self,
        bus: Bus,
        timer: TimerHeap,
        snapshots: SnapshotStore,
        clock: Callable[[], float],
    ) -> None:
        self.bus = bus
        self.timer = timer
        self.snapshots = snapshots
        self.clock = clock
        self.envelopes = EnvelopeFactory()
        self.bodies: dict[str, Any] = {}
        self.graph_version = 1
        self.loop_count = 0
        self.counters: dict[str, dict[str, int]] = {}
        self.trace: list[dict[str, Any]] = []
        self.deliveries: list[dict[str, Any]] = []
        self.op_trace: list[dict[str, Any]] = []
        self.event_trace: list[dict[str, Any]] = []
        self.observer = DefaultObserver()

    # ================================================= 1. 唯一定时器
    def tick(self) -> int:
        now = self.clock()
        fired = 0
        while True:
            event = self.timer.step(now)
            if event is None:
                break
            self.publish(TO_BUS_STREAM, self._envelope("Timer", "TimerEvent", event["body_id"], event, now))
            fired += 1
        return fired

    # ================================================= 2. 事件投递
    def deliver(self) -> int:
        batch = self.bus.next_batch()
        routed, batch_ids = 0, {e.get("id") for _, e in batch}
        for stream_name, event in batch:
            for body_id in tuple(self.bus.subscribers(stream_name)):
                if body_id not in self.bodies:
                    raise KeyError(f"订阅者未注册统一体: {body_id}")
                if hasattr(self.bus, "accepts") and not self.bus.accepts(stream_name, body_id, event):
                    continue
                body = self.bodies[body_id]
                obs = _module_on(body, "observe")
                count = self.counters.setdefault(body_id, {"in": 0, "out": 0}) if obs else {"in": 0, "out": 0}
                if obs:
                    count["in"] += 1
                import copy as _copy, time as _time
                prev_state = _copy.deepcopy(body.state)
                _t0 = _time.perf_counter()
                event_for_body = event
                meta = event.get("meta")
                if isinstance(meta, dict) and "stream" not in meta:
                    event_for_body = {**event, "meta": {**meta, "stream": stream_name}}
                state, out = _invoke_unified_fn(body, body.state, event_for_body)
                elapsed_ms = round((_time.perf_counter() - _t0) * 1000.0, 4)
                body.state = state
                outputs = []
                for out_item in out:
                    out_stream = out_item.get("stream", "")
                    if not out_stream:
                        raise ValueError(f"{body_id} 产出事件缺 stream")
                    env = self._envelope(out_item.get("category", "Event"), out_item.get("kind", "Event"), body_id, out_item.get("payload", {}), self.clock(), out_item.get("meta", {}))
                    self.publish(out_stream, env)
                    outputs.append({"id": env["id"], "seq": env["seq"], "stream": out_stream, "kind": out_item.get("kind", "Event"), "payload": out_item.get("payload", {})})
                    if obs:
                        count["out"] += 1
                        self._remember(self.deliveries, {"from": body_id, "stream": out_stream, "kind": out_item.get("kind", "Event")})
                if obs:
                    self.observer.delivered(self, event, stream_name, body_id, prev_state, state, outputs, elapsed_ms)
                routed += 1
        self.observer.batch(self, batch_ids)
        return routed

    # ================================================= 3. 背压传导（无判断，只登记）
    def publish(self, stream_name: str, envelope: dict[str, Any]) -> str:
        signal = self.bus.publish(stream_name, envelope)
        self.observer.publish(self, stream_name, envelope, signal)
        if signal != "ok":
            self._remember(self.trace, {"seq": envelope["seq"], "kind": "backpressure", "stream": stream_name, "signal": signal})
        return signal

    # ================================================= 4. 字节级树形快照
    def snapshot(self) -> list[dict[str, Any]]:
        from ..core.engine_ops import snapshot
        return snapshot(self)

    def _decode_body_snapshots(self) -> dict[str, Any]:
        from ..core.engine_ops import decode
        return decode(self)

    def restore(self) -> dict[str, Any]:
        from ..core.engine_ops import restore
        return restore(self)

    # ================================================= 5. 图版本切换（唯一变更点）
    def switch_graph_version(self, reason: str) -> int:
        self.graph_version += 1
        self._remember(self.trace, {"seq": 0, "kind": "graph_version", "version": self.graph_version, "reason": reason})
        return self.graph_version

    # ================================================= 循环
    def step(self) -> None:
        self.loop_count += 1
        self.tick()
        self.deliver()

    def run(self, steps: int = 1) -> None:
        for _ in range(steps):
            self.step()

    # ================================================= 登记（扩展点一）
    def add_body(self, body: Any) -> None:
        if hasattr(body, "bind_observer"):
            body.bind_observer(self)
        self.bodies[body.id] = body


    # ================================================= 观测窗口
    def _remember(self, bucket: list[dict[str, Any]], item: dict[str, Any]) -> None:
        """观测账本使用有界滑动窗口，不改变业务状态/投递语义（E4 观测边界）。"""
        bucket.append(item)
        overflow = len(bucket) - self.OBSERVATION_LIMIT
        if overflow > 0:
            del bucket[:overflow]

    # ================================================= 信封
    def _envelope(self, category: str, kind: str, subject: str, payload: dict[str, Any], ts: float, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        env = self.envelopes.make(category, kind, subject, payload, ts, meta)
        return env.as_dict()

    def stats(self) -> dict[str, Any]:
        return {
            "loop": self.loop_count,
            "graph_version": self.graph_version,
            "delivered": self.bus.delivered,
            "bodies": sorted(self.bodies),
            "counters": self.counters,
            "timer": self.timer.stats(),
            "streams": self.bus.stats(),
        }

def remove_body(engine: Any, body_id: str) -> bool:
    """引擎模块生命周期函数（不扩展 Engine 公共 API，保持 E5 契约）：移除统一体及其总线/定时挂载；幂等。"""
    existed = body_id in engine.bodies
    engine.bodies.pop(body_id, None)
    engine.counters.pop(body_id, None)
    engine.bus.unsubscribe(body_id)
    engine.timer.unregister(body_id)
    return existed


def dispatch(engine: Engine, *, max_rounds: int = 64, tick: bool = True) -> int:
    """事件驱动主入口（模块级，不扩展 Engine 公共 API）：推进定时与级联投递至静默。

    每轮最多一次 tick（发布 TimerEvent）+ 一次 deliver；本轮无路由且总线无待投递即收敛。
    返回实际执行轮数；超过 max_rounds 仍有事件视为不收敛，抛出 RuntimeError 拒绝空转。
    """
    if not isinstance(max_rounds, int) or max_rounds <= 0:
        raise ValueError("max_rounds 必须是正整数")
    rounds = 0
    while rounds < max_rounds:
        rounds += 1
        if tick:
            engine.tick()
        routed = engine.deliver()
        if routed == 0 and not engine.bus.has_pending():
            return rounds
    raise RuntimeError(f"事件分发超过 {max_rounds} 轮仍未收敛")
