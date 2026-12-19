#!/usr/bin/env python3
"""第二语义 oracle · 输入序列（独立重写，仅输入，不含任何期望值）。

输入序列与 v2/tools/t28_behavior_compare.py::_event 的 T2-8 序列同字节，
以便逐体与 T2-8 对照；本文件不读取任何生成物/算子/生成器。

补充场景（B）由本文件提供，用于验证设计文档/config 注释里写明、但 T2-8 序列
没有覆盖到的语义（delay_feedback 的「第 delay 个定时边界才出队」、signal_pool 的
「入池在时钟上、容量 4」）。
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

BODY_ORDER_PREF = [
    "tick_source", "delta.gen", "factor_calc", "src.signal", "exec.order",
    "factor.perf", "delay_feedback", "signal_pool", "materializer",
    "materializer.record", "dashboard_view", "sink.factor", "test.runner",
]


def load_body_specs(config_dir: str | Path) -> dict[str, dict]:
    """只读 config/bodies/*/body.yaml（行为规格声明），不碰代码/产物。"""
    out: dict[str, dict] = {}
    for p in sorted(Path(config_dir, "bodies").glob("*/body.yaml")):
        body = yaml.safe_load(p.read_text(encoding="utf-8"))
        if body and body.get("id"):
            out[body["id"]] = body
    return out


def event_stream(body: dict) -> str:
    """t28 口径：第一条非 engine.to_bus 的 subscribe 流；没有则空串。"""
    subs = [s for s in (body.get("subscribe") or []) if s.get("stream") != "engine.to_bus"]
    return (subs[0] if subs else {}).get("stream", "")


def t28_events(body: dict) -> list[dict]:
    """复刻 T2-8 输入序列（input-only）：12 拍定时 + 30 条业务事件（按 kind）。"""
    bid = body["id"]
    beh = body.get("behavior") or {}
    k = beh.get("kind")
    p = body.get("params") or {}
    stream = event_stream(body)
    ev: list[dict] = []

    if k in ("tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool"):
        for t in range(1, 13):
            ev.append({"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": float(t)}})

    def _one(i: int):
        if k == "rolling_indicator":
            return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + (i % 7) * 0.5}
        if k == "factor_sink":
            return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
        if k == "recorder":
            ek = str(p.get("kind") or "EntityDelta")
            if ek == "EntitySnapshot":
                return ek, "State", {"seq": i, "entities": [{"key": "A", "balance": i, "qty": 1, "last_tag": "t"}]}
            return ek, "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
        if k == "signal_source":
            return "FeedbackEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
        if k == "delay_feedback":
            return "PerformanceEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
        if k == "exec_order":
            return "SignalEvent", "Event", {"signal_id": f"sig-{i}", "value": 0.5, "loop": False}
        if k == "factor_perf":
            return "OrderEvent", "Event", {"order_id": f"ord-{i}", "qty": 10.0, "loop": False}
        if k == "materializer":
            return "EntityDelta", "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
        if k == "dashboard_view":
            return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
        if k == "signal_pool":
            return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + i}
        if k == "test_runner":
            return "TestRequest", "Command", {"test_id": f"t-{i}", "checks": [{"name": "c1", "ok": i % 2 == 0}, {"name": "c2", "ok": True}]}
        return None

    if _one(1) is not None:
        for i in range(1, 31):
            ek, cat, pl = _one(i)
            ev.append({"kind": ek, "category": cat, "payload": copy.deepcopy(pl), "stream": stream})
    return ev


# ---------------- 补充场景 B（设计文档/config 注释明确写明、T2-8 序列未覆盖的语义） ----------------

def delay_feedback_scenario_b(body: dict) -> list[dict]:
    """文档：『入队后第 delay 个定时边界才出队』『入队侧：绩效到达只排队，就地不回吐』。

    delay=2：perf(1) 入队 → tick#1（第 1 个边界，未满 2 拍，不出队）→ tick#2（第 2 个边界，
    出队 FeedbackEvent perf_id=1）→ tick#3（队列空，不出队）。
    """
    bid = body["id"]
    return [
        {"kind": "PerformanceEvent", "payload": {"perf_id": 1, "perf": 0.2, "perf_ratio": 0.05, "loop": False},
         "stream": "factor.perf", "category": "Event"},
        {"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": 1.0}},
        {"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": 2.0}},
        {"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": 3.0}},
    ]


def signal_pool_scenario_b(body: dict) -> list[dict]:
    """文档/config 注释：『行情到达只登记候选，入池仍在时钟上』『池容量 4』
    『候选→入池→停留→到期→离开』。

    5 条 bar → 第 1 拍：至多 4 条入池（容量），其余留候选区；池中条目数始终 ≤ capacity。
    """
    bid = body["id"]
    ev = [{"kind": "BarEvent", "payload": {"symbol": "LIVE", "seq": i, "price": 100.0 + i},
           "stream": "market.bars", "category": "Event"} for i in range(1, 6)]
    for t in range(1, 6):
        ev.append({"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": float(t)}})
    return ev