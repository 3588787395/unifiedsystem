"""观测窗口截断可见性（E4）：不修改冻结的 Engine/Core，在任何观测输出里显式上报 4096 窗口占用与饱和状态。"""
from __future__ import annotations
from typing import Any

from ..engine.engine import Engine


def observation_window(engine: Any) -> dict[str, Any]:
    limit = int(getattr(engine, "OBSERVATION_LIMIT", Engine.OBSERVATION_LIMIT))
    counts = {name: len(getattr(engine, name, None) or []) for name in ("deliveries", "trace", "event_trace", "op_trace")}
    flags = {f"{name}_truncated": counts[name] >= limit for name in counts}
    saturated = any(counts[name] >= limit for name in ("deliveries", "trace", "event_trace", "op_trace"))
    return {"limit": limit, "deliveries": counts["deliveries"], "trace": counts["trace"],
            "event_trace": counts["event_trace"], "op_trace": counts["op_trace"], **flags,
            "saturated": saturated, "truncated": saturated,
            "note": "观测账本为有界滑动窗口；saturated/truncated=true 表示窗口已满，继续写入将淘汰最旧观测（业务状态不受影响）"}


def observation_window_from_sample(sample: dict[str, Any] | None) -> dict[str, Any]:
    """从 terminal runtime 采样（已含 observation 则复用）生成窗口对象。"""
    sample = sample if isinstance(sample, dict) else {}
    if isinstance(sample.get("observation"), dict):
        return dict(sample["observation"])
    limit = int(Engine.OBSERVATION_LIMIT)
    counts = {name: len(sample.get(name) or []) for name in ("deliveries", "trace", "event_trace", "op_trace")}
    flags = {f"{name}_truncated": counts[name] >= limit for name in counts}
    saturated = any(counts[name] >= limit for name in counts)
    return {"limit": limit, **counts, **flags, "saturated": saturated, "truncated": saturated,
            "note": "观测账本为有界滑动窗口；saturated/truncated=true 表示窗口已满，继续写入将淘汰最旧观测（业务状态不受影响）"}


def engine_overview(engine: Any) -> dict[str, Any]:
    """引擎主循环只读概览（供 RuntimeSample.engine 字段，全部来自真实引擎/总线统计）。"""
    try:
        bus_stats = engine.bus.stats()
    except Exception:
        bus_stats = {}
    totals = {
        "streams": len(bus_stats),
        "queued": sum(int(v.get("queued", 0)) for v in bus_stats.values() if isinstance(v, dict)),
        "dropped": sum(int(v.get("dropped", 0)) for v in bus_stats.values() if isinstance(v, dict)),
        "backpressure": sum(int(v.get("backpressure", 0)) for v in bus_stats.values() if isinstance(v, dict)),
        "sent": sum(int(v.get("sent", 0)) for v in bus_stats.values() if isinstance(v, dict)),
    }
    return {"loop": int(getattr(engine, "loop_count", 0)), "delivered": int(getattr(getattr(engine, "bus", None), "delivered", 0)),
            "bodies": len(getattr(engine, "bodies", {}) or {}), "graph_version": getattr(engine, "graph_version", 0),
            "bus": totals}


def timer_stats(engine: Any) -> dict[str, Any]:
    """TimerHeap 只读快照：stats() + 最近触发序列（真实 sequence），供 TimerHeap 可视化。"""
    stats = dict(engine.timer.stats())
    seq = getattr(engine.timer, "sequence", None)
    if isinstance(seq, list):
        stats["recent"] = [[str(x[0]), str(x[1]), float(x[2])] for x in seq[-3:] if isinstance(x, (list, tuple)) and len(x) >= 3]
    return stats
