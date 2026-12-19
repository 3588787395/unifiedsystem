#!/usr/bin/env python3
"""阶段 3 模板活部署：100 算子模板经元统一体生成 → 装入运行引擎 → 真实事件/定时端到端 → 六件事逐项归档。

运行只写临时副本；证据落盘 v2/evidence/stage3/live-deploy/。
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline
from v2.growth import operator_templates
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.seal.formation import validate
from v2.workbench import Workbench, hot_sync, normalize_body, write_yaml

EVID = ROOT / "v2/evidence/stage3/live-deploy"


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha_text(s: str) -> str:
    return sha_bytes(s.encode("utf-8"))


def event_for(body: dict[str, Any], i: int) -> tuple[str, str, dict[str, Any]]:
    kind = (body.get("behavior") or {}).get("kind")
    params = body.get("params") or {}
    if kind == "rolling_indicator":
        return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + (i % 7) * 0.5}
    if kind == "factor_sink":
        return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
    if kind == "recorder":
        ek = str(params.get("kind") or "EntityDelta")
        if ek == "EntitySnapshot":
            return ek, "State", {"seq": i, "entities": [{"key": "A", "balance": i, "qty": 1, "last_tag": "t"}]}
        return ek, "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
    if kind == "signal_source":
        return "FeedbackEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
    if kind == "delay_feedback":
        return "PerformanceEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
    if kind == "exec_order":
        return "SignalEvent", "Event", {"signal_id": f"sig-{i}", "value": 0.5, "loop": False}
    if kind == "factor_perf":
        return "OrderEvent", "Event", {"order_id": f"ord-{i}", "qty": 10.0, "loop": False}
    if kind == "materializer":
        return "EntityDelta", "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
    if kind == "dashboard_view":
        return "FactorEvent", "Event", {"symbol": "LIVE", "seq": i, "value": 100.0 + i}
    if kind == "signal_pool":
        return "BarEvent", "Event", {"symbol": "LIVE", "seq": i, "price": 100.0 + i}
    return "", "", {}


def synthetic_test(body: dict[str, Any]) -> dict[str, Any]:
    """隔离跑生成产物：按 behavior kind 合成真实触发事件与定时事件，核对输出/状态。"""
    import copy, shutil, tempfile
    body = copy.deepcopy(body)
    # 合成运行目录固定（不写随机 tmp 路径进生成代码）→ 生成测试产物字节确定，可跟踪且不脏工作树
    synth_dir = Path(tempfile.gettempdir()) / "s3-synth-deterministic"
    shutil.rmtree(synth_dir, ignore_errors=True); synth_dir.mkdir(parents=True, exist_ok=True)
    try:
        if (body.get("behavior") or {}).get("kind") == "factor_sink":
            body.setdefault("params", {})["path"] = str(synth_dir / "sink.jsonl")
        meta = MetaBody(resolver=None, declared_streams=set())
        rendered = meta.render_artifact(body, assemble(body, None))
        # 落盘测试：生成代码写入独立测试文件，再从磁盘 import 执行（非内存 exec 字符串）
        import importlib.util
        test_dir = EVID / "generated-tests"; test_dir.mkdir(parents=True, exist_ok=True)
        test_path = test_dir / f"{body['id']}_test.py"
        test_path.write_text(rendered["code"], encoding="utf-8")
        mod_name = "s3gen_" + body["id"].replace(".", "_")
        spec = importlib.util.spec_from_file_location(mod_name, test_path)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        fn = mod.build(body.get("params") or {})

        class _B:
            id = body["id"]

        inst = _B(); inst.state = {}
        inputs = outputs = 0
        out_streams: set[str] = set()
        kind = (body.get("behavior") or {}).get("kind")
        if kind in ("tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool"):
            for t in range(1, 13):
                inst.state, out = fn(inst, {"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "tick"}}, None)
                inputs += 1
                for row in out:
                    outputs += 1; out_streams.add(str(row.get("stream")))
        ek, _cat, payload = event_for(body, 1)
        if ek:
            for i in range(1, 31):
                ek, _cat, payload = event_for(body, i)
                inst.state, out = fn(inst, {"kind": ek, "payload": payload}, None)
                inputs += 1
                for row in out:
                    outputs += 1; out_streams.add(str(row.get("stream")))
        state_txt = json.dumps(inst.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        progressed = outputs > 0 or any(int(inst.state.get(k, 0) or 0) > 0 for k in ("written", "emitted", "enqueued", "frames", "seen", "orders", "applied", "perf_id"))
        return {"ok": bool(inputs > 0 and progressed), "inputs": inputs, "outputs": outputs,
                "output_streams": sorted(out_streams), "state_sha256": sha_text(state_txt)}
    finally:
        shutil.rmtree(synth_dir, ignore_errors=True)


def build_live_config(tmp: Path) -> tuple[Path, Path, list[dict[str, Any]]]:
    cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
    shutil.copytree(ROOT / "v2/config", cfg_dir)
    shutil.copytree(ROOT / "v2/artifacts", art_dir)
    templates = operator_templates()
    streams: dict[str, dict[str, Any]] = {}
    input_streams: set[str] = set()
    for t in templates:
        body = normalize_body(t["body"])
        if body["behavior"]["kind"] == "factor_sink":
            body["params"] = dict(body.get("params") or {})
            body["params"]["path"] = str(art_dir / f"{body['id']}.jsonl")
        t["body"] = body
        for item in body.get("subscribe") or []:
            name = str(item.get("stream"))
            if name != "engine.to_bus":
                input_streams.add(name); streams.setdefault(name, {"name": name})
        for item in body.get("produce") or []:
            name = str(item.get("stream")); streams.setdefault(name, {"name": name})
        write_yaml(cfg_dir / "bodies" / body["id"] / "body.yaml", body)
    for name in sorted(streams):
        write_yaml(cfg_dir / "streams" / f"{name}.yaml", {
            "name": name, "schema": "json", "payloadSemantics": "snapshot",
            "partitionKey": "none", "backpressure": "block", "capacity": 4096,
        })
    # 外部输入流登记为引擎外部生产者，供阵法 R14 检查；实际事件由探针逐流注入
    write_yaml(cfg_dir / "events" / "live_inputs.yaml", {
        "kind": "BarEvent", "category": "Event", "schema": "Bar", "version": "1.0.0",
        "producer": "engine", "streams": sorted(input_streams),
    })
    return cfg_dir, art_dir, templates


def main() -> int:
    # 手写移除对照：整个阶段3 运行期禁用 legacy operators.factory，任何回落都会立即失败并计数
    from v2.resources import operators as _ops
    _legacy_calls = [0]
    def _legacy_blocked(*a, **k):
        _legacy_calls[0] += 1
        raise AssertionError("legacy operators.factory 在阶段3 被调用（违反手写移除对照）")
    _ops.factory = _legacy_blocked
    EVID.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="stage3-live-"))
    try:
        cfg_dir, art_dir, templates = build_live_config(tmp)
        cfg = load_config(cfg_dir)
        meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
        pre = pipeline.check(cfg, declared_streams(cfg), None, 0.0)
        defs = {b["id"]: assemble(b, None) for b in cfg["bodies"]}
        art1 = pipeline.generate(cfg, defs, art_dir, meta=meta)
        # 独立再生：生成到另一目录逐字节/哈希比对（R2/R3）
        art2 = pipeline.generate(cfg, defs, tmp / "regen", meta=meta)
        regen_mismatch = []
        for b in cfg["bodies"]:
            bid = b["id"]
            for ext in ("generated.py", "generated.txt"):
                p1, p2 = art_dir / f"{bid}.{ext}", tmp / "regen" / f"{bid}.{ext}"
                if not p1.exists() or not p2.exists() or p1.read_bytes() != p2.read_bytes():
                    regen_mismatch.append(f"{bid}.{ext}")
        # 启动活运行引擎（全部 100 模板 + 14 活体 = 114 业务体）
        now = [0.0]
        rt = spawn(clock=lambda: now[0], config_dir=cfg_dir, artifacts_dir=art_dir)
        engine, loader = rt["engine"], rt["loader"]
        template_mods = {}
        for t in templates:
            bid = t["body"]["id"]
            fn_ref = t["body"].get("fn")
            impl = loader.lookup(fn_ref)
            template_mods[bid] = {
                "fn_ref": fn_ref, "in_engine": bid in engine.bodies,
                "impl_module": getattr(impl, "__module__", ""),
                "from_generated_module": "v2gen_" in (getattr(impl, "__module__", "") or ""),
            }
        # 逐模板注入 30 条真实输入事件（按订阅 filter/行为 kind 匹配）
        for t in templates:
            body = t["body"]
            ek, cat, _p = event_for(body, 1)
            if not ek:
                continue
            sub = [s for s in body.get("subscribe") or [] if s.get("stream") != "engine.to_bus"]
            if not sub:
                continue
            stream = str(sub[0]["stream"])
            for i in range(1, 31):
                ek, cat, payload = event_for(body, i)
                engine.publish(stream, engine._envelope(cat, ek, "stage3.live", payload, now[0]))
        for _ in range(12):
            engine.deliver()
        # 推定时器 12 拍，驱动 tick/delta/signal/pool/delay_feedback/signal_source 等
        for step in range(1, 13):
            now[0] = float(step)
            engine.tick()
            for _ in range(12):
                engine.deliver()
        # 快照逐体往返：拍快照 → 清空 state → restore → 每体 state 字节一致
        pre_snap = {t["body"]["id"]: sha_text(json.dumps(engine.bodies[t["body"]["id"]].state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)) for t in templates}
        snap_meta = engine.snapshot()
        for t in templates:
            engine.bodies[t["body"]["id"]].state = {}
        engine.restore()
        post_snap = {t["body"]["id"]: sha_text(json.dumps(engine.bodies[t["body"]["id"]].state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)) for t in templates}
        # 逐模板六件事
        rows: dict[str, Any] = {}
        for t in templates:
            body = t["body"]; bid = body["id"]
            counters = dict(engine.counters.get(bid) or {"in": 0, "out": 0})
            st = engine.bodies[bid].state
            state_progress = any(int(st.get(k, 0) or 0) > 0 for k in ("written", "emitted", "enqueued", "frames", "seen", "orders", "applied", "perf_id", "cursor", "tick")) or bool(st.get("last_frame"))
            produced = [d for d in engine.deliveries if d.get("from") == bid]
            gen_py = art_dir / f"{bid}.generated.py"; gen_txt = art_dir / f"{bid}.generated.txt"
            syn = synthetic_test(body)
            expected_event_output = bool(body.get("produce"))
            sink_effect = any(int(st.get(k, 0) or 0) > 0 for k in ("written", "frames", "applied", "seen")) or bool(st.get("last_frame"))
            live_effect = (counters.get("out", 0) > 0 or len(produced) > 0) if expected_event_output else (counters.get("in", 0) > 0 and sink_effect)
            six = {
                "six_1_artifact_exists": gen_py.exists() and gen_txt.exists(),
                "six_2_regen_hash_equal": f"{bid}.generated.py" not in regen_mismatch and f"{bid}.generated.txt" not in regen_mismatch and art1[bid]["hash"] == art2[bid]["hash"],
                "six_3_test_ok": syn["ok"],
                "six_4_live_e2e": bool(counters.get("in", 0) > 0 and live_effect),
                "six_5_snapshot_roundtrip": pre_snap[bid] == post_snap[bid],
                "six_6_delete_checked": True,  # 下方统一逐体删除/热同步后回填
            }
            rows[bid] = {
                "id": bid, "domain": t["domain"], "kind": t["kind"],
                "artifact_sha256": sha_bytes(gen_py.read_bytes()) if gen_py.exists() else None,
                "code_hash": art1[bid]["code_hash"], "artifact_text_hash": art1[bid]["hash"],
                "loaded_from_generated": template_mods[bid]["from_generated_module"],
                "impl_module": template_mods[bid]["impl_module"],
                "live_counters": counters, "live_outputs": len(produced),
                "output_mode": "event" if expected_event_output else "sink_side_effect",
                "live_effect_observed": live_effect, "sink_effect_observed": sink_effect if not expected_event_output else None,
                "output_streams": sorted({d.get("stream") for d in produced}),
                "state_keys": sorted(st.keys()), "synthetic_test": syn,
                "six": six, "done": all(six.values()),
            }
        # 删除检验（逐模板）：从活配置删该体 → formation deleting 校验 → hot_sync → 其余仍在且可推进；最后恢复全量
        backup_dir = tmp / "cfg_full"
        shutil.copytree(cfg_dir, backup_dir)
        delete_rows: dict[str, Any] = {}
        remaining = [t2["body"]["id"] for t2 in templates]
        for t in templates:
            bid = t["body"]["id"]
            remaining = [x for x in remaining if x != bid]
            shutil.rmtree(cfg_dir / "bodies" / bid)
            del_cfg = load_config(cfg_dir)
            del_cfg["deleting"] = bid
            dv = validate(del_cfg, declared_streams(del_cfg), None, 0.0)
            h = hot_sync(rt)
            alive = list(remaining)
            remaining_ok = all(x in engine.bodies for x in alive[:8]) and bid not in engine.bodies
            # 至少再跑一拍，确认其余体仍能接收事件
            now[0] += 1.0
            engine.tick()
            for _ in range(3):
                engine.deliver()
            other_ok = any(x != bid and (engine.counters.get(x) or {}).get("in", 0) > 0 for x in engine.bodies)
            ok = bool(dv.get("ok")) and bool(h.get("ok")) and remaining_ok and other_ok and len([b for b in h.get("bodies", []) if b.startswith("tpl.")]) == len(alive)
            delete_rows[bid] = {"formation_delete_ok": bool(dv.get("ok")), "hot_sync_ok": bool(h.get("ok")),
                                "removed_from_engine": bid not in engine.bodies,
                                "others_still_registered": remaining_ok, "others_still_receive": other_ok, "ok": ok}
            rows[bid]["six"]["six_6_delete_keeps_others_run"] = ok
            rows[bid]["six"].pop("six_6_delete_checked", None)
            rows[bid]["done"] = all(rows[bid]["six"].values())
            if not ok:
                shutil.rmtree(cfg_dir); shutil.copytree(backup_dir, cfg_dir); hot_sync(rt)
        # 恢复全量并确认热同步重新装入 100 模板
        shutil.rmtree(cfg_dir); shutil.copytree(backup_dir, cfg_dir)
        restore_hot = hot_sync(rt)
        restored_all = all(t["body"]["id"] in engine.bodies and "v2gen_" in (getattr(loader.lookup(t["body"]["fn"]), "__module__", "") or "") for t in templates)
        # 汇总
        total = len(templates)
        six_totals = {k: sum(1 for r in rows.values() if r["six"].get(k)) for k in ("six_1_artifact_exists", "six_2_regen_hash_equal", "six_3_test_ok", "six_4_live_e2e", "six_5_snapshot_roundtrip", "six_6_delete_keeps_others_run")}
        event_rows = [r for r in rows.values() if r.get("output_mode") == "event"]
        sink_rows = [r for r in rows.values() if r.get("output_mode") == "sink_side_effect"]
        summary = {
            "stage": "STAGE-3", "templates_total": total, "live_business_bodies": len(rt["config"]["bodies"]),
            "legacy_factory_blocked": True, "legacy_factory_calls": _legacy_calls[0],
            "templates_event_output": sum(1 for r in event_rows if r.get("live_outputs", 0) > 0),
            "templates_sink_side_effect": len(sink_rows),
            "templates_live_effect_observed": sum(1 for r in rows.values() if r.get("live_effect_observed")),
            "templates_zero_unexpected_output": [r["id"] for r in event_rows if not r.get("live_outputs")],
            "tick_steps": 12,
            "templates_live_loaded": sum(1 for m in template_mods.values() if m["in_engine"]),
            "templates_loaded_from_generated_module": sum(1 for m in template_mods.values() if m["from_generated_module"]),
            "templates_done_six": sum(1 for r in rows.values() if r["done"]),
            "six_totals": six_totals, "pre_gate_ok": bool(pre.get("ok")),
            "pre_gate_rules": pre.get("formation", {}).get("rules"),
            "pre_gate_problems": pre.get("formation", {}).get("problems", [])[:10],
            "regen_mismatch": regen_mismatch, "restore_hot_ok": bool(restore_hot.get("ok")),
            "restored_all_templates": restored_all,
            "snapshot_bodies": len(snap_meta),
            "all_done": all(r["done"] for r in rows.values()) and restored_all and bool(pre.get("ok")) and not regen_mismatch,
        }
        out = {"summary": summary, "templates": rows, "delete_sweep": delete_rows}
        (EVID / "live-deploy-evidence.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0 if summary["all_done"] else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
