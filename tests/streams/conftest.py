# -*- coding: utf-8 -*-
"""任务 5「连线正确性」逐流测试 harness：真实引擎＋99 体默认图（源注入→宿观测）。

【harness｜真实装配】EventBus / Engine / StateStore / TraceRecorder / TimerHeap 与全部
99 个真实统一体（任务 11 重锚：＋1 链吸收延迟体，旧值 98；任务 10 曾＋3 延迟体，
旧值 95；compile_graph 真实物化）零 mock、
零打桩：探针事件走 engine.submit（真实全局 seq 分配）→ 真实总线队列 → engine.iterate
（_tick → next_batch → _deliver → _snapshot → _switch_version）→
TraceRecorder 真实观测（queued → delivered → processed）。

本文件自含（不依赖也不创建顶层 tests/conftest.py）；sys.path 引导到仓库根。
逐流期望事实见 _expected_streams.py；探针配方见 _probe_events.py；
E1/E2/E3 三分法处置见 test_anomaly_adjudication.py。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from backtest.runner import register_system_timers
from config.business_graph import build_business_dsl
from config.graph import compile_graph
from engine.bus import EventBus
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder
from sdk.timer_client import TimerClient

#: 探针标记位（meta 键；不侵入 payload 语义）
PROBE_META_KEY = "task5_probe"
#: 编译器自动补的内部指标流（不在业务矩阵 100 流内）
AUTO_METRICS_STREAM = "sys.metrics"


class StreamProbeHarness:
    """单图探针台：99 体默认图＋108 流真实总线＋真实引擎（每测试全新装配）。"""

    def __init__(self):
        self.compiled = compile_graph(build_business_dsl())
        self.bus = EventBus()
        for spec in self.compiled.streams:
            self.bus.add_stream(spec)
        self.trace = TraceRecorder(max_events=20000, max_calls=64)
        self.clock = BacktestClock(0.0)
        self.store = StateStore()
        self.engine = Engine(
            self.compiled.bodies,
            self.bus,
            self.store,
            trace_sink=self.trace,
            clock=self.clock,
        )
        self.subscribers = {
            name: list(ids) for name, ids in self.engine.subscription_table.items()
        }
        self.producers = {}
        for body in self.compiled.bodies:
            for name in body.produce:
                self.producers.setdefault(name, []).append(body.id)
        self.registered_timers = 0

    # ---- 只读事实 ----
    def body_ids(self) -> list:
        return list(self.engine.body_table)

    def stream_names(self) -> list:
        return self.bus.streams()

    def spec(self, stream: str):
        return self.bus.stream(stream).spec

    def queue(self, stream: str):
        return self.bus.stream(stream)

    def subscribers_of(self, stream: str) -> list:
        return self.subscribers.get(stream, [])

    def producers_of(self, stream: str) -> list:
        return self.producers.get(stream, [])

    # ---- 探针事件（真实信封；meta 携带标记） ----
    def make_probe_event(self, recipe: dict, tag: str):
        return new_event(
            recipe["cat"],
            recipe["kind"],
            recipe["subject"],
            recipe["payload"],
            {PROBE_META_KEY: tag},
        )

    def submit_probe(self, stream: str, recipe: dict, tag: str):
        event = self.make_probe_event(recipe, tag)
        accepted = self.engine.submit(stream, event)
        return event, accepted

    # ---- 推进与观测 ----
    def iterate(self, times: int = 1) -> None:
        for _ in range(times):
            self.engine.iterate()

    def event_record(self, event_id: str):
        """按事件 id 取 TraceRecorder 观测记录（只读；无则 None）。"""
        for record in self.trace.events:
            if record["id"] == event_id:
                return record
        return None

    def records_where(self, predicate):
        """过滤观测记录的只读副本列表。"""
        return [dict(record) for record in self.trace.events if predicate(record)]

    def last_call(self, body_id: str):
        """统一体最近一次调用记录（只读副本；无则 None）。"""
        calls = self.trace.calls.get(body_id)
        return dict(calls[-1]) if calls else None

    # ---- 活定时（E2 timer.ticks 真实供给路径，与 run.py/backtest 同一注册逻辑） ----
    def register_real_timers(self) -> int:
        client = TimerClient()
        client.bind(self.engine.timer)
        self.registered_timers = register_system_timers(
            client, self.engine.body_table.values(), self.clock
        )
        return self.registered_timers

    def advance_and_iterate(self, step: float = 1.2, frames: int = 1) -> None:
        for _ in range(frames):
            self.clock.advance(step)
            self.engine.iterate()


@pytest.fixture()
def harness():
    """每测试全新真实装配（状态零污染，确定性隔离；禁 mock 纪律见模块 docstring）。"""
    return StreamProbeHarness()
