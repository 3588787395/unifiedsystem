# -*- coding: utf-8 -*-
"""任务 3.2 引擎测试套件 harness。

纪律：禁 mock 事件总线/定时器堆/遥测通道/快照核心机制——全部用真实实例
（EventBus / TimerHeap / sys.metrics / StateStore），对照真实装配断言。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from engine.body import Body
from engine.bus import EventBus, StreamSpec
from engine.core import Engine
from engine.envelope import new_event
from engine.store import StateStore
from engine.time_source import BacktestClock
from engine.trace import TraceRecorder

SYSTEM_ROOT = ROOT


class CounterBody(Body):
    """真实计数统一体：记录 fn 调用次数，状态累计收到的输入事件数，并回显一条输出。"""

    def __init__(self, body_id="demo.echo", subscribe=("demo.in",), produce=("demo.out",),
                 out_kind="demo.out", subject="echo", state=None, label="计数体"):
        self.fn_calls = 0
        super().__init__(
            id=body_id,
            subscribe=list(subscribe),
            produce=list(produce),
            state={"n": 0} if state is None else dict(state),
            fn=self._run,
            label=label,
        )
        self._out_kind = out_kind
        self._subject = subject

    def _run(self, state, events):
        self.fn_calls += 1
        new_state = dict(state)
        new_state["n"] = new_state.get("n", 0) + len(events)
        return new_state, [
            new_event("Evt", self._out_kind, self._subject, {"n": new_state["n"]})
        ]


class RecorderBody(Body):
    """真实记录统一体：把收到的每条事件（cat/kind/subject/payload）记入状态，用于逐事件断言。"""

    def __init__(self, body_id="tape.recorder", subscribe=("sys.metrics",), label="记录体"):
        super().__init__(
            id=body_id,
            subscribe=list(subscribe),
            produce=[],
            state={"events": []},
            fn=self._run,
            label=label,
        )

    def _run(self, state, events):
        new_state = dict(state)
        new_state["events"] = list(new_state.get("events") or []) + [
            {
                "cat": event.cat,
                "kind": event.kind,
                "subject": event.subject,
                "seq": event.seq,
                "ts": event.ts,
                "payload": dict(event.payload or {}),
            }
            for event in events
        ]
        return new_state, []


def std_streams(metrics=True, timer=False, metrics_capacity=2, demo_capacity=64):
    """标准裸装配流表：demo.in/demo.out(/timer.ticks/sys.metrics)。"""
    specs = [
        StreamSpec("demo.in", {"demo.in"}, capacity=demo_capacity),
        StreamSpec("demo.out", {"demo.out"}, capacity=demo_capacity),
    ]
    if timer:
        specs.append(StreamSpec("timer.ticks", {"timer.tick"}, capacity=demo_capacity))
    if metrics:
        specs.insert(len(specs) - 1 if timer else len(specs),
                     StreamSpec("sys.metrics", {"Mtr"}, buffer="Bounded", capacity=metrics_capacity))
    return specs


@pytest.fixture
def make_bare():
    """裸引擎构造器：make_bare(bodies, streams, ...) → dict(engine/bus/store/trace/clock)。

    返回真实 Engine 装配（EventBus + StateStore + TraceRecorder + TimerHeap）。
    """
    def factory(bodies, streams=None, snapshot_every=1, metrics=False, clock=None,
                timer=None, capacity=64, trace=None):
        bus = EventBus()
        for spec in (streams if streams is not None else std_streams(metrics=metrics)):
            bus.add_stream(spec)
        the_clock = clock if clock is not None else BacktestClock(0.0)
        the_trace = trace if trace is not None else TraceRecorder()
        store = StateStore()
        engine = Engine(
            bodies,
            bus,
            store,
            trace_sink=the_trace,
            snapshot_every=snapshot_every,
            clock=the_clock,
            timer=timer,
            metrics_stream="sys.metrics" if metrics else None,
        )
        return {"engine": engine, "bus": bus, "store": store, "trace": the_trace,
                "clock": the_clock}

    return factory


@pytest.fixture
def make_workbench(tmp_path):
    """工作台 System 构造器：DEMO_DSL + BacktestClock(0) + advance_step=1.2，目录全部进 tmp。"""
    def factory(faults=None, dsl=None, advance_step=1.2):
        from run import System

        artifacts = tmp_path / "artifacts"
        artifacts.mkdir(exist_ok=True)
        defs_root = tmp_path / "definitions"
        defs_root.mkdir(exist_ok=True)
        system = System(
            interval=0.05,
            clock=BacktestClock(0.0),
            advance_step=advance_step,
            dsl=dsl,
            seed=7,
            faults=faults,
            definitions_root=str(defs_root),
            audit_path=str(artifacts / "audit.jsonl"),
            artifacts_dir=str(artifacts),
        )
        system._t3_defs_root = defs_root
        system._t3_audit_path = artifacts / "audit.jsonl"
        return system

    return factory


def def_record(system, def_id):
    """取定义记录（definition_get 兼容两种返回形态）。"""
    result = system.definition_get(def_id)
    if isinstance(result, dict) and "record" in result and "definition" not in result:
        return result["record"]
    return result


def audit_rows(path):
    """读审计 JSONL 为 dict 列表。"""
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                import json

                rows.append(json.loads(line))
    return rows


def event_stream_signature(events):
    """事件流签名（排除 uuid id）：跨运行可比。"""
    return [
        (e.cat, e.kind, e.subject, e.seq, e.ts, tuple(sorted((e.payload or {}).items())))
        for e in events
    ]
