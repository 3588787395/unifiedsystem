"""元统一体运行期装配（仅常驻两体）。

元统一体只负责“把自己装配起来并登记订阅/定时”。
业务统一体的实例化属于结界外编排（`v2/runtime/spawn.py`），
元统一体不认识任何业务统一体、业务流或业务资源（v9.0 V6 / v14.0 B1–B4 / v9.0 V14）。
"""
from __future__ import annotations

from typing import Any, Callable

from ..core.hash import digest
from ..engine.bus import Bus
from ..engine.engine import Engine
from ..engine.snapshot import SnapshotStore
from ..engine.timer import TimerHeap
from ..seeds.seed_core import load_seed, meta_seed_body, plan
from ..terminal.server import ExportSink, TerminalBody
from .assemble import BodyInstance, assemble, flatten
from .meta_body import MetaBody
from .resolver import Resolver

TERMINAL_BODY: dict[str, Any] = {
    "id": "term.display",
    "role": "显示角色",
    "version": "1.0.0",
    "fn": "terminal.display",
    "effects": ["StateUpdate"],
    "state": {"schema": "terminal.state", "version": "1.0.0"},
    "subscribe": [{"stream": "meta.render.frames"}, {"stream": "engine.runtime"}],
    "ui": {"title": "title", "role": "role", "in_port": {"field": "subscribe"}, "state": {"field": "state"}, "fn": {"field": "fn"}},
}


def build_engine(contracts: list[dict[str, Any]], clock: Callable[[], float] | None = None) -> Engine:
    bus = Bus()
    for contract in contracts:
        bus.declare(contract)
    return Engine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=clock or (lambda: 0.0))


def spawn(clock: Callable[[], float] | None = None) -> dict[str, Any]:
    """装配 L1 元统一体 + 显示端（常驻两体），并登记订阅与定时。"""
    seed = load_seed()
    planned = plan(seed)
    contracts = planned["streams"]
    engine = build_engine(contracts, clock)
    sink = ExportSink()
    meta = MetaBody(resolver=None, declared_streams={c["name"] for c in contracts})
    terminal = TerminalBody(sink)
    resolver = Resolver()
    resolver.bind("meta.generator", meta.fn)
    resolver.bind("terminal.display", terminal.fn)
    meta.resolver = resolver

    instances: list[BodyInstance] = []
    for row in flatten(assemble(meta_seed_body(seed), resolver)):
        instances.append(BodyInstance(definition=row, fn=meta.fn, state=meta.state))
    for row in flatten(assemble(TERMINAL_BODY, resolver)):
        instances.append(BodyInstance(definition=row, fn=terminal.fn, state=terminal.state))

    for instance in instances:
        engine.add_body(instance)
        for item in (instance.definition.get("subscribe") or {}).get("streams") or []:
            engine.bus.subscribe(instance.id, item["stream"])
        for spec in (instance.definition.get("timer") or {}).get("specs") or []:
            end = float("inf") if spec.get("end_time") == "inf" else float(spec["end_time"])
            engine.timer.register(instance.id, spec["kind"], float(spec["interval"]), end, engine.clock())

    return {
        "seed": planned,
        "engine": engine,
        "meta": meta,
        "terminal": terminal,
        "sink": sink,
        "instances": instances,
        "seed_digest": digest(seed),
    }
