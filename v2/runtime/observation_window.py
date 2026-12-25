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
