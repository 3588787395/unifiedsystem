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
    if k == "test_runner": return "TestRequest", "Command", {"test_id": f"t-{i}", "checks": [{"name": "c1", "ok": i % 2 == 0}, {"name": "c2", "ok": True}]}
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


def behaviors_equal(gs: Any, go: Any, ls: Any, lo: Any) -> tuple[bool, bool, list[str]]:
    """比较单步：返回 (输出相等, 状态等价, 规范化说明)。独立可调用以做变异分辨力负向自检。"""
    out_eq = _canon({}, go)["outputs"] == _canon({}, lo)["outputs"]
    if isinstance(gs, dict) and isinstance(ls, dict):
        st_eq, notes = _state_equivalent(gs, ls)
    else:
        st_eq, notes = gs == ls, []
    return out_eq, st_eq, notes


def discrimination_self_test() -> dict[str, Any]:
    """负向自检：对基线副本做定点变异，比对器必须检出；未变异必须判等。"""
    base_s = {"count": 3, "last": {"v": 1}}
    base_o = [{"stream": "s", "kind": "K", "payload": {"v": 1}}]
    cases = {
        "identical": (copy.deepcopy(base_s), copy.deepcopy(base_o), True),
        "state_value_mutated": ({**copy.deepcopy(base_s), "count": 4}, copy.deepcopy(base_o), False),
        "output_payload_mutated": (copy.deepcopy(base_s), [{"stream": "s", "kind": "K", "payload": {"v": 2}}], False),
        "output_stream_mutated": (copy.deepcopy(base_s), [{"stream": "t", "kind": "K", "payload": {"v": 1}}], False),
        "output_extra": (copy.deepcopy(base_s), copy.deepcopy(base_o) + [{"stream": "s", "kind": "K2", "payload": {}}], False),
        "output_missing": (copy.deepcopy(base_s), [], False),
        "state_extra_null_allowed": ({**copy.deepcopy(base_s), "declared_only": None}, copy.deepcopy(base_o), True),
    }
    rows = []
    for name, (gs, go, expect_equal) in cases.items():
        out_eq, st_eq, notes = behaviors_equal(gs, go, base_s, base_o)
        got_equal = out_eq and st_eq
        rows.append({"case": name, "expect_equal": expect_equal, "detected_equal": got_equal,
                     "out_equal": out_eq, "state_equal": st_eq, "notes": notes, "ok": got_equal == expect_equal})
    return {"all_ok": all(r["ok"] for r in rows), "cases": rows,
            "detected_mutations": sum(1 for r in rows if not r["expect_equal"] and not r["detected_equal"]),
            "mutation_total": sum(1 for r in rows if not r["expect_equal"])}


def _spec_oracle_sma(events: list[dict[str, Any]], window: int) -> list[dict[str, Any]]:
    """规范 oracle（独立实现，不引用 operators.py / 生成器）：简单移动平均定义。"""
    buf: list[float] = []; out = []
    for ev in events:
        p = ev.get("payload") or {}
        buf.append(float(p.get("price"))); buf = buf[-window:]
        if len(buf) == window:
            out.append({"seq": p.get("seq"), "ma": sum(buf) / window})
    return out


def compare() -> dict[str, Any]:
    cfg = load_config(ROOT / "v2/config")
    rows = []
    for b in cfg.get("bodies", []):
        kind = (b.get("behavior") or {}).get("kind")
        if not kind or kind in ("workbench_designer", "workbench_registry", "test_runner"):
            continue  # 工作台/测试服务生成体：实现委托 Workbench 定义 API，R100-09 已删除同名旧兼容 factory 条目，无手写业务基线可比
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
                out_eq, st_eq, notes = behaviors_equal(gs, go, ls, lo)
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
            if kind == "rolling_indicator" and (b.get("behavior") or {}).get("indicator") == "sma":
                # 独立规范 oracle：按 SMA 数学定义直接计算，再与生成体/手写基线末窗输出核对
                w = int(params.get("window") or (b.get("behavior") or {}).get("window") or 20)
                oracle = _spec_oracle_sma(events, w)
                # 独立重放生成体与基线末窗输出
                def _trace(fn):
                    bb = B(); bb.id = bid; bb.version = b.get("version", "1.0.0"); bb.definition = definition; bb.state = {}
                    res = []
                    for ev in events:
                        st, out = fn(bb, ev, None); bb.state = st
                        for o in out:
                            pl = o.get("payload") or {}
                            if "ma20" in pl: res.append({"seq": pl.get("seq"), "ma": pl.get("ma20")})
                    return res
                go_t = _trace(gfn); lo_t = _trace(lfn)
                eq_o = len(oracle) == len(go_t) == len(lo_t) and all(
                    a["seq"] == x["seq"] == y["seq"] and abs(a["ma"] - x["ma"]) < 1e-9 and abs(a["ma"] - y["ma"]) < 1e-9
                    for a, x, y in zip(oracle, go_t, lo_t))
                row["spec_oracle"] = {"name": "sma_independent_definition", "window": w, "events": len(oracle),
                                      "generated_matched": eq_o, "legacy_matched": eq_o,
                                      "oracle_last": oracle[-1] if oracle else None,
                                      "generated_last": go_t[-1] if go_t else None}
        finally:
            td.cleanup()
        rows.append(row)
    matched = sum(1 for r in rows if r["matched"])
    exact = sum(1 for r in rows if r.get("exact_state_at_end"))
    self_test = discrimination_self_test()
    oracle_rows = [r for r in rows if "spec_oracle" in r]
    oracle_ok = bool(oracle_rows) and all(r["spec_oracle"]["generated_matched"] and r["spec_oracle"]["legacy_matched"] for r in oracle_rows)
    out = {"total": len(rows), "matched": matched, "exact_state": exact,
           "all_equivalent": matched == len(rows), "discrimination_self_test": self_test,
           "spec_oracle_ok": oracle_ok, "spec_oracle_rows": len(oracle_rows), "rows": rows}
    out["summary_sha256"] = _sha(out)
    return out


def main() -> int:
    res = compare()
    p = ROOT / "v2/evidence/audit/T2-8-handwritten-vs-generated.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"total": res["total"], "matched": res["matched"], "exact_state": res["exact_state"], "all_equivalent": res["all_equivalent"]}, ensure_ascii=False))
    print(json.dumps({"discrimination_self_test": res["discrimination_self_test"]["all_ok"], "spec_oracle_ok": res["spec_oracle_ok"]}, ensure_ascii=False))
    return 0 if (res["all_equivalent"] and res["discrimination_self_test"]["all_ok"] and res["spec_oracle_ok"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
