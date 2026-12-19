#!/usr/bin/env python3
"""P2-e G3：8 类行为体的固定黄金数值向量。

期望值为硬编码字面量（按业务公式手算），不从受试实现读取；受试体仅通过生成产物
`v2/artifacts/<id>.generated.py` 的 build(params) 在独立状态上执行并与期望逐项比对。
本文件不修改冻结层/配置/生成物；只写自身证据报告。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / "v2/artifacts"
OUT = ROOT / "v2/evidence/p2-e/numeric-golden/golden-report.json"


class Body:
    def __init__(self, bid: str, definition: dict | None = None):
        self.id = bid
        self.state = None
        self.definition = definition or {}


def _load(bid: str):
    p = ART / f"{bid}.generated.py"
    spec = importlib.util.spec_from_file_location(f"p2e_golden_{bid.replace('.', '_')}", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Checker:
    def __init__(self):
        self.items = []

    def eq(self, name: str, actual, expected):
        ok = actual == expected
        self.items.append({"check": name, "ok": ok,
                           "actual": actual if ok else actual,
                           "expected": expected})
        return ok


def _tick_source():
    checks = Checker()
    fn = _load("tick_source").build({"base": 100.0, "drift": 0.35, "wave": 2.4, "symbol": "SH000001"})
    b = Body("tick_source")
    prices, seqs, ts = [], [], []
    for n in range(6):
        st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "tick_source"}}, None)
        b.state = st
        p = out[0]["payload"]
        prices.append(p["price"]); seqs.append(p["seq"]); ts.append(p["ts"])
    checks.eq("prices", prices, [100.0, 101.135267, 102.184088, 103.06953, 103.732651, 104.138979])
    checks.eq("seq", seqs, [0, 1, 2, 3, 4, 5])
    checks.eq("ts", ts, [0, 1000, 2000, 3000, 4000, 5000])
    checks.eq("cursor_emitted", [b.state.get("cursor"), b.state.get("emitted")], [6, 6])
    b.state = {"cursor": 0, "emitted": 0, "skipped": 0}
    st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "other"}}, None)
    checks.eq("other_body_skipped", [out, st.get("skipped"), st.get("cursor")], [[], 1, 0])
    return checks.items


def _exec_order():
    checks = Checker()
    fn = _load("exec.order").build({})
    b = Body("exec.order")
    outs = []
    for ev in (
        {"signal_id": "sig-1", "value": 0.2, "loop": False},
        {"signal_id": "sig-2", "value": -0.1, "loop": False},
        {"signal_id": "sig-3", "value": 0.3, "loop": True},
        {"signal_id": "sig-4", "value": 0.0, "loop": False},
    ):
        st, out = fn(b, {"kind": "SignalEvent", "payload": ev}, None); b.state = st
        outs.extend(out)
    checks.eq("orders_count", b.state.get("orders"), 3)
    checks.eq("position", b.state.get("position"), -2.0)
    checks.eq("payloads", [o["payload"] for o in outs], [
        {"order_id": "ord-0", "signal_id": "sig-1", "phase": "执行", "side": "buy", "qty": 2.0, "position": 2.0, "loop": False},
        {"order_id": "ord-1", "signal_id": "sig-2", "phase": "执行", "side": "sell", "qty": -1.0, "position": 1.0, "loop": False},
        {"order_id": "ord-2", "signal_id": "sig-3", "phase": "执行", "side": "sell", "qty": -3.0, "position": -2.0, "loop": True},
    ])
    st, out = fn(b, {"kind": "BarEvent", "payload": {}}, None)
    checks.eq("non_signal_skipped", [out, st.get("skipped")], [[], 1])
    return checks.items


def _factor_perf():
    checks = Checker()
    fn = _load("factor.perf").build({})
    b = Body("factor.perf")
    outs = []
    for oid, qty in (("ord-0", 2.0), ("ord-1", -1.0), ("ord-2", 3.0)):
        st, out = fn(b, {"kind": "OrderEvent", "payload": {"order_id": oid, "qty": qty, "loop": False}}, None)
        b.state = st; outs.extend(out)
    checks.eq("payloads", [o["payload"] for o in outs], [
        {"perf_id": 0, "order_id": "ord-0", "phase": "绩效", "perf": 0.7, "perf_ratio": 0.1, "cum": 0.7, "loop": False},
        {"perf_id": 1, "order_id": "ord-1", "phase": "绩效", "perf": -0.35, "perf_ratio": -0.1, "cum": 0.35, "loop": False},
        {"perf_id": 2, "order_id": "ord-2", "phase": "绩效", "perf": 1.05, "perf_ratio": 0.1, "cum": 1.4, "loop": False},
    ])
    checks.eq("state", [b.state.get("perf_id"), b.state.get("cum"), b.state.get("last")], [3, 1.4, 1.05])
    st, out = fn(b, {"kind": "FactorEvent", "payload": {}}, None)
    checks.eq("factor_event_ignored", [out, st.get("skipped")], [[], 0])
    return checks.items


def _src_signal():
    checks = Checker()
    fn = _load("src.signal").build({"angle": 0.9, "gain": 0.5, "arm_at": 2})
    b = Body("src.signal", {"contract": {"fnRef": "sdk.factor.signal"}})
    outs = []
    for _ in range(4):  # ticks n=0..3
        st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "src.signal"}}, None); b.state = st; outs.extend(out)
    checks.eq("arm_delay", [o["payload"]["tick"] for o in outs], [2, 3])
    st, _ = fn(b, {"kind": "FeedbackEvent", "payload": {"perf_id": 7, "perf_ratio": 0.2}}, None); b.state = st
    for _ in range(2):  # ticks n=4,5
        st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "src.signal"}}, None); b.state = st; outs.extend(out)
    checks.eq("payloads", [o["payload"] for o in outs], [
        {"signal_id": "sig-2", "tick": 2, "phase": "信号", "value": 0.973848, "base": 0.973848, "closed_from": [], "loop": False, "symbol": "sdk.factor.signal"},
        {"signal_id": "sig-3", "tick": 3, "phase": "信号", "value": 0.42738, "base": 0.42738, "closed_from": [], "loop": False, "symbol": "sdk.factor.signal"},
        {"signal_id": "sig-4", "tick": 4, "phase": "信号", "value": -0.54252, "base": -0.44252, "closed_from": [7], "loop": True, "symbol": "sdk.factor.signal"},
        {"signal_id": "sig-5", "tick": 5, "phase": "信号", "value": -0.97753, "base": -0.97753, "closed_from": [], "loop": False, "symbol": "sdk.factor.signal"},
    ])
    checks.eq("state", [b.state.get("tick"), b.state.get("emitted"), b.state.get("closed"), b.state.get("pending_feedback")], [6, 4, 1, []])
    return checks.items


def _signal_pool():
    checks = Checker()
    fn = _load("signal_pool").build({"capacity": 4, "stay": 3})
    b = Body("signal_pool")
    for price in (1.0, 2.0, 3.0, 4.0, 5.0):
        st, _ = fn(b, {"kind": "BarEvent", "payload": {"symbol": "A" if price < 5 else "B", "price": price}}, None); b.state = st
    checks.eq("after_bars", [b.state["tick"], len(b.state["candidates"]), b.state["stage_ct"]],
              [0, 5, {"候选": 5, "入池": 0, "停留": 0, "到期": 0, "离开": 0}])
    ops_per_tick = []
    for _ in range(5):
        st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "signal_pool", "kind": "expire_scan"}}, None); b.state = st
        ops_per_tick.append([e["payload"].get("op") for e in out if e["kind"] == "PoolEvent" and e["payload"].get("op") != "snapshot"])
    checks.eq("ops_ticks_1_to_5", ops_per_tick,
              [["enter", "enter", "enter", "enter"], ["stay", "stay", "stay", "stay"], [], ["expire", "expire", "expire", "expire", "leave", "leave", "leave", "leave"], ["enter"]])
    checks.eq("after_tick5", [b.state["tick"], len(b.state["candidates"]), b.state["stage_ct"],
                              [(i["key"], i["stage"], i["born"]) for i in b.state["items"]]],
              [5, 0, {"候选": 5, "入池": 5, "停留": 4, "到期": 4, "离开": 4}, [("B", "入池", 5)]])
    st, out = fn(b, {"kind": "TimerEvent", "payload": {"body_id": "other"}}, None)
    checks.eq("other_body_skipped", [out, st.get("skipped")], [[], 1])
    return checks.items


def _dashboard_view():
    checks = Checker()
    subs = [
        ("factor.ma20", "FactorEvent"), ("pool.signals.drain", "PoolEvent"), ("entity.snapshots", "EntitySnapshot"),
        ("factor.signal", "SignalEvent"), ("exec.order", "OrderEvent"), ("factor.perf", "PerformanceEvent"),
        ("feedback.signal", "FeedbackEvent"),
    ]
    fn = _load("dashboard_view").build({"ma_window": 20, "capacity": 4})
    b = Body("dashboard_view", {"contract": {"fnRef": "sdk.dashboard.view"},
                                "subscribe": {"streams": [{"stream": s, "filter": {"kind": k}} for s, k in subs]}})
    events = [
        {"kind": "FactorEvent", "stream": "factor.ma20", "payload": {"seq": 20, "ma20": 101.575}},
        {"kind": "PoolEvent", "stream": "pool.signals.drain", "payload": {"op": "snapshot", "tick": 1, "items": [{"key": "SH000001", "score": 100, "stage": "入池"}], "capacity": 4}},
        {"kind": "EntitySnapshot", "stream": "entity.snapshots", "payload": {"seq": 1, "count": 1, "entities": [{"key": "A", "balance": 1, "qty": 2, "last_tag": "t"}]}},
        {"kind": "SignalEvent", "stream": "factor.signal", "payload": {"signal_id": "sig-2", "value": 0.973848}},
        {"kind": "OrderEvent", "stream": "exec.order", "payload": {"order_id": "ord-0", "qty": 2.0}},
        {"kind": "PerformanceEvent", "stream": "factor.perf", "payload": {"perf_id": 0, "perf": 0.7}},
        {"kind": "FeedbackEvent", "stream": "feedback.signal", "payload": {"perf_id": 0, "perf_ratio": 0.1}},
    ]
    for ev in events:
        st, _ = fn(b, ev, None); b.state = st
    checks.eq("seen_frames_skipped", [b.state["seen"], b.state["frames"], b.state["skipped"]], [7, 7, 0])
    checks.eq("pads_source_seen", {k: [v["seen"], v["source"]] for k, v in b.state["pads"].items()}, {
        "ma20": [1, "factor_calc"], "pool": [1, "signal_pool"], "entity": [1, "materializer"],
        "signal": [1, "src.signal"], "perf": [1, "factor.perf"], "feedback": [1, "delay_feedback"], "order": [1, "exec.order"]})
    checks.eq("ledger_counts", {k: v["count"] for k, v in b.state["ledger"].items()}, {
        "factor.ma20": 1, "pool.signals.drain": 1, "entity.snapshots": 1, "factor.signal": 1,
        "exec.order": 1, "factor.perf": 1, "feedback.signal": 1})
    checks.eq("pool_panel", b.state["pads"]["pool"]["payload"]["panel"],
              {"size": 1, "capacity": 4, "keys": ["SH000001"], "stages": ["入池"]})
    checks.eq("frame_counter", b.state["last_frame"]["frame"], 7)
    st, out = fn(b, {"kind": "FactorEvent", "stream": "wrong.stream", "payload": {}}, None)
    checks.eq("wrong_stream_skipped", [out, st.get("skipped"), st.get("seen")], [[], 1, 7])
    return checks.items


def _materializer():
    checks = Checker()
    fn = _load("materializer").build({"snapshot_every": 1, "include_meta": False})
    b = Body("materializer")
    outs = []
    evs = [
        ("upsert", {"entity": "A", "delta": {"balance": 1, "qty": 2, "tag": "a"}, "seq": 10}),
        ("touch", {"entity": "A", "delta": {"tag": "b"}, "seq": 11}),
        ("upsert", {"entity": "B", "delta": {"balance": 2, "qty": 3, "tag": "c"}, "seq": 12}),
        ("remove", {"entity": "A", "delta": {}, "seq": 13}),
    ]
    for op, payload in evs:
        st, out = fn(b, {"kind": "EntityDelta", "op": op, "payload": payload}, None); b.state = st; outs.extend(out)
    got = []
    for o in outs:
        p = o["payload"]
        got.append({k: p.get(k) for k in ("seq", "count", "total_balance", "total_qty", "mean_balance", "handover", "entities")})
    checks.eq("snapshots", got, [
        {"seq": 1, "count": 1, "total_balance": 1, "total_qty": 2, "mean_balance": 1, "handover": 2,
         "entities": [{"key": "A", "balance": 1, "qty": 2, "last_tag": "a"}]},
        {"seq": 2, "count": 1, "total_balance": 1, "total_qty": 2, "mean_balance": 1, "handover": 2,
         "entities": [{"key": "A", "balance": 1, "qty": 2, "last_tag": "b"}]},
        {"seq": 3, "count": 2, "total_balance": 3, "total_qty": 5, "mean_balance": 1, "handover": 8,
         "entities": [{"key": "A", "balance": 1, "qty": 2, "last_tag": "b"}, {"key": "B", "balance": 2, "qty": 3, "last_tag": "c"}]},
        {"seq": 4, "count": 1, "total_balance": 2, "total_qty": 3, "mean_balance": 2, "handover": 6,
         "entities": [{"key": "B", "balance": 2, "qty": 3, "last_tag": "c"}]},
    ])
    checks.eq("state_counts", [b.state.get("applied"), b.state.get("emitted"), b.state.get("last_seq")], [4, 4, 13])
    checks.eq("store_seq", b.state["store"]["seq"], 4)
    return checks.items


def _test_runner():
    checks = Checker()
    fn = _load("test.runner").build({})
    b = Body("test.runner")
    outs = []
    for tid, checks_list in (
        ("t1", [{"name": "a", "ok": True}, {"name": "b", "ok": False}]),
        ("t2", [{"name": "a", "ok": True}, {"name": "b", "ok": True}]),
        ("t3", []),
    ):
        st, out = fn(b, {"kind": "TestRequest", "payload": {"test_id": tid, "checks": checks_list}}, None)
        b.state = st; outs.extend(out)
    checks.eq("payloads", [o["payload"] for o in outs], [
        {"test_id": "t1", "all_ok": False, "total": 2, "passed": 1, "failed": 1,
         "results": [{"name": "a", "ok": True}, {"name": "b", "ok": False}], "body_id": "test.runner"},
        {"test_id": "t2", "all_ok": True, "total": 2, "passed": 2, "failed": 0,
         "results": [{"name": "a", "ok": True}, {"name": "b", "ok": True}], "body_id": "test.runner"},
        {"test_id": "t3", "all_ok": False, "total": 0, "passed": 0, "failed": 0, "results": [], "body_id": "test.runner"},
    ])
    checks.eq("state_totals", [b.state.get("requests"), b.state.get("passed"), b.state.get("failed"), b.state.get("last_all_ok")],
              [3, 3, 1, False])
    st, out = fn(b, {"kind": "BarEvent", "payload": {}}, None)
    checks.eq("non_request_ignored", [out, st.get("requests")], [[], 3])
    return checks.items


ACTORS = {
    "tick_source": _tick_source, "exec.order": _exec_order, "factor.perf": _factor_perf,
    "src.signal": _src_signal, "signal_pool": _signal_pool, "dashboard_view": _dashboard_view,
    "materializer": _materializer, "test.runner": _test_runner,
}


def build_report() -> dict:
    actors, failed = {}, []
    total = 0
    for name, fn in ACTORS.items():
        items = fn()
        ok = all(i["ok"] for i in items)
        if not ok:
            failed.append(name)
        total += len(items)
        actors[name] = {"ok": ok, "assertions": len(items),
                        "failed_checks": [i for i in items if not i["ok"]],
                        "checks": [i["check"] for i in items]}
    return {
        "rule": "P2-e G3 8 类非可推导行为体固定黄金数值向量（硬编码期望，受试为生成产物）",
        "ok": not failed,
        "actor_count": len(ACTORS),
        "actors_failed": failed,
        "total_assertions": total,
        "actors": actors,
        "scope_note": "期望为手算/业务公式推导后硬编码的黄金字面量；该证据补齐数值覆盖，不改变 P2-e G1/G2 外部第三方独立性与身份冲突口径。",
        "generated_artifacts": [f"v2/artifacts/{bid}.generated.py" for bid in ACTORS],
    }


def main() -> int:
    rep = build_report()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": rep["ok"], "actors": rep["actor_count"], "assertions": rep["total_assertions"], "out": str(OUT)}, ensure_ascii=False))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
