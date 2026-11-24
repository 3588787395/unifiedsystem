"""统一引擎：单循环、常数行数、无业务状态、无 kind 分派。

循环严格四步：定时触发 → 事件投递 → 字节级快照 → 图版本切换。
引擎只认识标准定时器流与信封，不读任何业务字段。
"""

from __future__ import annotations

import copy
import hashlib
import time
from dataclasses import replace

from engine.envelope import Event, new_event
from engine.time_source import BacktestClock
from engine.timer import TimerHeap

# 标准定时器流与到时事件 kind（来自规范的事件基线，不是业务类型）
TIMER_STREAM = "timer.ticks"
TIMER_KIND = "timer.tick"


class ContractError(Exception):
    """统一体违反返回值契约：(state, [events]) 二元组。"""


class Engine:
    """唯一引擎实例：扁平统一体表 + 订阅表 + 单一总线 + 单一状态存储。"""

    def __init__(
        self,
        bodies,
        bus,
        store,
        trace_sink=None,
        snapshot_every: int = 1,
        clock=None,
        timer=None,
        metrics_stream=None,
    ):
        self.bus = bus
        self.store = store
        self.trace_sink = trace_sink
        self.snapshot_every = max(1, int(snapshot_every))
        self.metrics_stream = metrics_stream
        self._digest_cache = None

        self.iteration = 0
        self.graph_version = "v1"
        self.next_seq = 0
        self._staged = None

        # 时间源与唯一全局定时器堆：缺省回测时钟 + 单堆
        if clock is None:
            clock = timer.clock if timer is not None and timer.clock is not None else BacktestClock()
        self.clock = clock
        self.timer = timer or TimerHeap(clock=self.clock)
        if self.timer.clock is None:
            self.timer.clock = self.clock
        if getattr(self.timer, "trace_sink", None) is None:
            self.timer.trace_sink = self.trace_sink

        self.body_table, self.subscription_table = self._compile(bodies)
        self._publish_subscriptions()

    # ---- 图编译 ----
    def _compile(self, bodies) -> tuple[dict, dict]:
        """把统一体列表编译为扁平表 + 订阅表，并校验流均已注册。"""
        table: dict[str, object] = {}
        for body in bodies:
            if body.id in table:
                raise ValueError("统一体 id 重复: %s" % body.id)
            table[body.id] = body
        subs: dict[str, list[str]] = {}
        for body in bodies:
            for stream_name in body.subscribe:
                self._require_stream(body, stream_name, "订阅")
                subs.setdefault(stream_name, []).append(body.id)
            for stream_name in body.produce:
                self._require_stream(body, stream_name, "产出")
        for stream_name in self.bus.streams():
            subs.setdefault(stream_name, [])
        return table, subs

    def _require_stream(self, body, stream_name, action) -> None:
        try:
            self.bus.stream(stream_name)
        except KeyError:
            raise ValueError(
                "统一体 %s %s了未注册的流 %s" % (body.id, action, stream_name)
            ) from None

    def _publish_subscriptions(self) -> None:
        sink = self.trace_sink
        if sink is not None and hasattr(sink, "subscriptions"):
            sink.subscriptions = {
                name: list(ids) for name, ids in self.subscription_table.items()
            }

    # ---- 只读旁路 ----
    def _trace_event(self, event, status: str, body_ids=None, stream=None) -> None:
        sink = self.trace_sink
        if sink is not None:
            sink.record_event(
                event,
                status,
                body_ids=body_ids or [],
                iteration=self.iteration,
                stream=stream,
            )

    def _trace_frame(self, frame: dict) -> None:
        sink = self.trace_sink
        if sink is not None:
            sink.record_frame(frame)

    def _trace_call(
        self, body_id, input_count, in_bytes, out_bytes, outputs, elapsed_ms, received=None
    ) -> None:
        sink = self.trace_sink
        if sink is not None:
            sink.record_call(
                body_id,
                input_count,
                in_bytes,
                out_bytes,
                outputs,
                elapsed_ms,
                iteration=self.iteration,
                received=received,
            )

    def _trace_switch(self, version, staged: bool) -> None:
        sink = self.trace_sink
        if sink is not None and hasattr(sink, "record_switch"):
            sink.record_switch(version, self.iteration, staged)

    # ---- 入队 ----
    def submit(self, stream_name: str, event: Event) -> bool:
        """提交事件到总线；seq 为负时由引擎分配全局单调序号。"""
        if event.seq < 0:
            event = replace(event, seq=self.next_seq)
            self.next_seq += 1
        accepted = self.bus.push(stream_name, event)
        self._trace_event(event, "queued" if accepted else "dropped", stream=stream_name)
        return accepted

    # ---- 单循环 ----
    def iterate(self) -> dict:
        """执行一次完整循环并返回本帧统计。"""
        self.iteration += 1
        timer_fired = self._tick()
        batch = self.bus.next_batch()
        events_in, deliveries, fn_ms = self._deliver(batch)
        snapshot_bytes = self._snapshot()
        self._switch_version(batch)
        frame = {
            "iteration": self.iteration,
            "events_in": events_in,
            "deliveries": deliveries,
            "fn_ms": round(fn_ms, 4),
            "snapshot_bytes": snapshot_bytes,
            "backpressure": self.bus.backpressure_total(),
            "timer_fired": timer_fired,
            "graph_version": self.graph_version,
        }
        self._trace_frame(frame)
        self._publish_metrics(frame)
        self._flush_metrics()
        return frame

    def _publish_metrics(self, frame: dict) -> None:
        """R1 单一数据通道：另向内部指标流发布自身计数（不读业务字段）。

        引擎级 MetricEvent（kind=Mtr）每轮一条：§1.2 十字段 + 本帧五字段；
        watermarks 先行剔除内部指标流自身；digest 按 snapshot_every 节流缓存。
        """
        if not self.metrics_stream:
            return
        if self._digest_cache is None or self.iteration % self.snapshot_every == 0:
            self._digest_cache = self.store.digest()
        payload = {
            "source": "engine",
            "iteration": self.iteration,
            "graph_version": self.graph_version,
            "now": self.clock.now(),
            "backpressure": self.bus.backpressure_total(),
            "watermarks": [
                stats
                for stats in self.bus.watermarks()
                if stats.get("stream") != self.metrics_stream
            ],
            "store_bytes": self.store.total_bytes(),
            "digest": self._digest_cache,
            "timer_entries": len(self.timer.entries()),
            "stream_pushed": {
                name: self.bus.stream(name).stats()["pushed"]
                for name in self.bus.streams()
            },
            "events_in": frame["events_in"],
            "deliveries": frame["deliveries"],
            "fn_ms": frame["fn_ms"],
            "snapshot_bytes": frame["snapshot_bytes"],
            "timer_fired": frame["timer_fired"],
        }
        self.bus.push(
            self.metrics_stream, new_event("Evt", "Mtr", "engine", payload)
        )

    def _flush_metrics(self) -> None:
        """R1 尾排：内部指标流当帧排空投递（订阅体零在队残留）。

        指标事件（引擎级 + 接线包装直推）发布后立即投递给订阅体：
        MonitorBody 载荷与总线水位在帧边界一致，telemetry 的 queue_level
        恒等于总线实际在队深度；业务流「产出下个迭代才投递」语义不变。
        """
        if not self.metrics_stream:
            return
        try:
            queue = self.bus.stream(self.metrics_stream)
        except KeyError:
            return
        # XProcBus 回环流：push 落链路不入本地队（_push_loop），需先泵入再排空
        # （与 XProcBus.next_batch 的先 pump 后 drain 同构）；EventBus 无泵，
        # getattr 探测为空操作。
        pump = getattr(queue, "pump", None)
        if callable(pump):
            pump()
        events = queue.drain()
        if events:
            self._deliver({self.metrics_stream: events})

    def _tick(self) -> int:
        """定时触发阶段：只发 TimerEvent，不调用任何统一体、不等待处理结果。"""
        now = self.clock.now()
        due, _renewed = self.timer.pop_due(now)
        if due:
            try:
                self.bus.stream(TIMER_STREAM)
            except KeyError:
                raise ValueError("定时器流未注册: %s" % TIMER_STREAM) from None
        for entry in due:
            event = new_event(
                "Tmr",
                TIMER_KIND,
                entry.body_id,
                {
                    "body_id": entry.body_id,
                    "kind": entry.kind,
                    "next_ts": float(entry.next_ts),
                    "interval": float(entry.interval),
                    "end_time": float(entry.end_time),
                },
                {"timer_seq": int(entry.seq)},
                ts=now,
            )
            self.submit(TIMER_STREAM, event)
        return len(due)

    def _deliver(self, batch: dict) -> tuple[int, int, float]:
        """按流顺序与订阅表顺序调用统一体，产出事件下个迭代才投递。"""
        events_in = 0
        deliveries = 0
        fn_ms = 0.0
        for stream_name, events in batch.items():
            events_in += len(events)
            if not events:
                continue
            for body_id in self.subscription_table.get(stream_name, []):
                body = self.body_table[body_id]
                kept = self._filter_events(body, stream_name, events)
                if not kept:
                    continue
                for event in kept:
                    self._trace_event(event, "delivered", [body_id], stream_name)
                in_bytes = len(body.serialize(body.state))
                started = time.perf_counter()
                result = body.fn(body.state, kept)
                elapsed_ms = (time.perf_counter() - started) * 1000.0
                fn_ms += elapsed_ms
                self._check_contract(body, result)
                new_state, out_events = result
                body.state = new_state
                out_bytes = len(body.serialize(body.state))
                deliveries += len(kept)
                self._trace_call(
                    body_id,
                    len(kept),
                    in_bytes,
                    out_bytes,
                    len(out_events),
                    elapsed_ms,
                    received=len(events),
                )
                for event in kept:
                    self._trace_event(event, "processed", [body_id], stream_name)
                for out_event in out_events:
                    self.submit(self._route_output(body, out_event), out_event)
        return events_in, deliveries, fn_ms

    def _filter_events(self, body, stream_name: str, events) -> list:
        """按订阅方声明的流契约过滤（仅遍历通用字段 key，不涉业务值）。"""
        rule = (getattr(body, "filters", None) or {}).get(stream_name)
        if not rule:
            return events
        kept = []
        for event in events:
            keep = True
            for field_name, allowed in rule.items():
                if allowed is None:
                    continue
                if getattr(event, field_name, None) not in allowed:
                    keep = False
                    break
            if keep:
                kept.append(event)
        return kept

    def _check_contract(self, body, result) -> None:
        """运行时校验返回值结构，违约抛 ContractError。"""
        if not isinstance(result, tuple) or len(result) != 2:
            raise ContractError(
                "统一体 %s 返回值必须是 (state, [events]) 二元组" % body.id
            )
        new_state, out_events = result
        if not isinstance(new_state, dict):
            raise ContractError("统一体 %s 返回的 state 必须是 dict" % body.id)
        if not isinstance(out_events, list):
            raise ContractError("统一体 %s 返回的事件必须是 list" % body.id)
        for event in out_events:
            if not isinstance(event, Event):
                raise ContractError("统一体 %s 返回了非事件对象" % body.id)

    def _route_output(self, body, event: Event) -> str:
        """按产出流声明的 schema 做结构匹配，决定事件进入哪条流。"""
        for stream_name in body.produce:
            spec = self.bus.stream(stream_name).spec
            if event.kind in spec.schema:
                return stream_name
        raise ContractError(
            "统一体 %s 产出的事件 kind=%s 不匹配任何产出流 schema"
            % (body.id, event.kind)
        )

    def _snapshot(self) -> int:
        """按 body_id 逐片快照（含递归子体 part），返回本帧快照总字节数。"""
        if self.iteration % self.snapshot_every != 0:
            return 0
        total = 0
        sink = self.trace_sink
        for body in self.body_table.values():
            parts = body.snapshot_parts(body.state)
            for part_id, data in parts.items():
                self.store.put(part_id, data)
                total += len(data)
                if sink is not None:
                    sink.record_snapshot(
                        part_id, len(data), hashlib.sha256(data).hexdigest(), self.iteration
                    )
        return total

    # ---- 图版本切换 ----
    def stage_graph(self, bodies, version, seed_states=None) -> None:
        """预编译新扁平表/订阅表但不生效，等待批次边界切换。"""
        table, subs = self._compile(bodies)
        self._staged = {
            "bodies": table,
            "subscriptions": subs,
            "version": str(version),
            "seed_states": {
                str(body_id): state
                for body_id, state in (seed_states or {}).items()
            },
        }

    def _apply_staged(self) -> None:
        staged = self._staged
        self._staged = None
        if staged is None:
            return
        bodies = staged["bodies"]
        seeds = staged.get("seed_states") or {}
        for body_id, body in bodies.items():
            if body_id in seeds:
                body.state = copy.deepcopy(seeds[body_id])
                continue
            old = self.body_table.get(body_id)
            if old is not None:
                body.state = old.state
        self.body_table = bodies
        self.subscription_table = staged["subscriptions"]
        self._publish_subscriptions()

    def apply_graph_version(self, version) -> bool:
        """在批次边界应用已暂存图并记录切换；返回是否应用了暂存图。"""
        self.graph_version = str(version)
        had_staged = self._staged is not None
        if had_staged:
            self._apply_staged()
        self._trace_switch(self.graph_version, had_staged)
        return had_staged

    def _switch_version(self, batch) -> None:
        """图版本切换阶段：仅在批次投递结束后生效。"""
        version = None
        for events in batch.values():
            for event in events:
                if event.cat != "Ctrl":
                    continue
                value = event.payload.get("graph_version")
                if value is not None:
                    version = str(value)
        if version is None:
            return
        self.apply_graph_version(version)
