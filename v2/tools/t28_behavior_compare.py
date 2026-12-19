#!/usr/bin/env python3
"""T2-8 手写基线 vs 生成实现：行为等价比对（逐事件状态与产出）。

手写基线 = v2/resources/operators.py 既有 baseline 函数（早于生成器入库的独立代码路径），
生成实现 = v2/artifacts/<id>.generated.py（behavior DSL 经元统一体生成）。
逐 body 喂相同输入事件/定时事件，逐事件规范化比较 state 与 outputs；输出证据 JSON。
"""
from __future__ import annotations
import copy, hashlib, importlib.util, json, tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
import sys
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.resources import operators


def _sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


def _event(body: dict[str, Any], i: int):
    k = (body.get("behavior") or {}).get("kind"); p = body.get("params") or {}
    if k == "rolling_indicator": return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + (i % 7) * 0.5}
    if k == "factor_sink": return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
    if k == "recorder":
        ek = str(p.get("kind") or "EntityDelta")
        if ek == "EntitySnapshot": return ek, "State", {"seq": i, "entities": [{"key": "A", "balance": i, "qty": 1, "last_tag": "t"}]}
        return ek, "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
    if k == "signal_source": return "FeedbackEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
    if k == "delay_feedback": return "PerformanceEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
    if k == "exec_order": return "SignalEvent", "Event", {"signal_id": f"sig-{i}", "value": 0.5, "loop": False}
    if k == "factor_perf": return "OrderEvent", "Event", {"order_id": f"ord-{i}", "qty": 10.0, "loop": False}
    if k == "materializer": return "EntityDelta", "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
    if k == "dashboard_view": return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
    if k == "signal_pool": return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + i}
    return None, None, None


def _canon(state: Any, out: Any) -> dict[str, Any]:
    rows = [{"stream": o.get("stream"), "kind": o.get("kind"), "payload": o.get("payload")} for o in out]
    return {"state": state, "outputs": rows}


def _state_equivalent(gen: dict[str, Any], leg: dict[str, Any]) -> tuple[bool, list[str]]:
    """生成体按新 state schema 可多带值为 None 的声明字段；忽略仅此差异，其余必须严格相等。"""
    if gen == leg:
        return True, []
    diffs = []
    keys = set(gen) | set(leg)
    for k in sorted(keys):
        if k not in leg and gen.get(k) is None:
            diffs.append(f"generated-only null field: {k}")
            continue
        if gen.get(k) != leg.get(k):
            return False, [f"field mismatch: {k}"]
    return True, diffs


def compare() -> dict[str, Any]:
    cfg = load_config(ROOT / "v2/config")
    rows = []
    for b in cfg.get("bodies", []):
        kind = (b.get("behavior") or {}).get("kind")
        if not kind:
            continue
        bid = b["id"]
        row: dict[str, Any] = {"id": bid, "behavior_kind": kind, "legacy_fn": b.get("fn")}
        td = tempfile.TemporaryDirectory(prefix="t28beh-")
        try:
            params = copy.deepcopy(b.get("params") or {})
            if kind == "factor_sink":
                params["path"] = str(Path(td.name) / "sink.jsonl")
            art = ROOT / "v2/artifacts" / f"{bid}.generated.py"
            spec = importlib.util.spec_from_file_location("t28gen_" + bid.replace(".", "_"), art)
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            gfn = mod.build(params)
            lfn = operators.factory(b["fn"], params)
            definition = assemble(b, None)
            class B:
                pass
            gb = B(); gb.id = bid; gb.version = b.get("version", "1.0.0"); gb.definition = definition; gb.state = {}
            lb = B(); lb.id = bid; lb.version = b.get("version", "1.0.0"); lb.definition = definition; lb.state = {}
            events = []
            if kind in ("tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool"):
                for t in range(1, 13):
                    events.append({"kind": "TimerEvent", "payload": {"body_id": bid, "kind": "tick", "ts": float(t)}})
            if _event(b, 1)[0]:
                for i in range(1, 31):
                    ek, cat, pl = _event(b, i)
                    events.append({"kind": ek, "category": cat, "payload": pl, "stream": ([s for s in b.get("subscribe") or [] if s.get("stream") != "engine.to_bus"] or [{}])[0].get("stream", "")})
            mismatch = None
            outputs_hashes = []
            for idx, ev in enumerate(events, 1):
                gs, go = gfn(gb, ev, None); ls, lo = lfn(lb, ev, None)
                gb.state, lb.state = gs, ls
                out_eq = _canon({}, go)["outputs"] == _canon({}, lo)["outputs"]
                st_eq, notes = _state_equivalent(gs, ls) if isinstance(gs, dict) and isinstance(ls, dict) else (gs == ls, [])
                outputs_hashes.append(_sha(_canon(gs, go)))
                if not out_eq or not st_eq:
                    mismatch = {"step": idx, "event": ev.get("kind"), "output_equal": out_eq, "state_equal": st_eq, "notes": notes,
                                "gen_state": gs, "legacy_state": ls, "gen_out": go, "legacy_out": lo}
                    break
                row.setdefault("normalized_state_notes", [])
                for n in notes:
                    if n not in row["normalized_state_notes"]:
                        row["normalized_state_notes"].append(n)
            row.update({"events_compared": len(outputs_hashes), "matched": mismatch is None,
                        "exact_state_at_end": gb.state == lb.state, "mismatch": mismatch,
                        "trace_sha256": _sha(outputs_hashes)})
        finally:
            td.cleanup()
        rows.append(row)
    matched = sum(1 for r in rows if r["matched"])
    exact = sum(1 for r in rows if r.get("exact_state_at_end"))
    out = {"total": len(rows), "matched": matched, "exact_state": exact,
           "all_equivalent": matched == len(rows), "rows": rows}
    out["summary_sha256"] = _sha(out)
    return out


def main() -> int:
    res = compare()
    p = ROOT / "v2/evidence/audit/T2-8-handwritten-vs-generated.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": res["total"], "matched": res["matched"], "exact_state": res["exact_state"], "all_equivalent": res["all_equivalent"]}, ensure_ascii=False))
    return 0 if res["all_equivalent"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
