#!/usr/bin/env python3
"""阶段 4 自举探针（独立进程运行）：种子 → L1 产物 → 行为交叉验证 → schema S 自描述。

用于被 stage4_independent.py 以独立子进程重复调用 N≥20 次；禁止引擎模块参与自举。
输出一行规范 JSON（不含时间/随机），供逐字节比对。
"""
from __future__ import annotations

import hashlib
import importlib.abc
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class _BlockEngine(importlib.abc.MetaPathFinder):
    blocked_attempts: list[str] = []

    def find_spec(self, fullname, path=None, target=None):
        if fullname == "v2.engine" or fullname.startswith("v2.engine."):
            _BlockEngine.blocked_attempts.append(fullname)
            raise ImportError(f"bootstrap forbids engine import: {fullname}")
        return None


sys.meta_path.insert(0, _BlockEngine())

from v2 import pipeline
from v2.core import protocol
from v2.growth import WINDOWS
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.meta_body import MetaBody
from v2.seeds.seed_core import load_seed, meta_seed_body, plan


def sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def behavior_output(body: dict) -> dict:
    kind = (body.get("behavior") or {}).get("kind")
    if not kind:
        return {"skipped": True}
    meta = MetaBody(resolver=None, declared_streams=set())
    rendered = meta.render_artifact(body, assemble(body, None))
    ns: dict = {}
    exec(compile(rendered["code"], f"<{body['id']}.generated.py>", "exec"), ns)
    params = dict(body.get("params") or {})
    tmpdir = None
    if kind == "factor_sink":
        tmpdir = tempfile.TemporaryDirectory(prefix="boot-sink-")
        params["path"] = str(Path(tmpdir.name) / "sink.jsonl")
    fn = ns["build"](params)

    class _B:
        id = body["id"]

    inst = _B(); inst.state = {}
    outputs = []

    def step(ev):
        inst.state, out = fn(inst, ev, None)
        for row in out:
            outputs.append({"stream": row.get("stream"), "kind": row.get("kind"),
                            "payload": json.loads(json.dumps(row.get("payload"), sort_keys=True, ensure_ascii=False))})

    def payload_for(kind, i):
        if kind == "rolling_indicator": return "BarEvent", "Event", {"symbol": "BOOT", "seq": i, "price": 100.0 + (i % 5)}
        if kind == "factor_sink": return "FactorEvent", "Event", {"symbol": "BOOT", "seq": i, "value": 100.0 + i}
        if kind == "recorder":
            ek = str(params.get("kind") or "EntityDelta")
            if ek == "EntitySnapshot": return ek, "State", {"seq": i, "entities": [{"key": "A", "balance": i, "qty": 1, "last_tag": "t"}]}
            return ek, "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
        if kind == "signal_source": return "FeedbackEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
        if kind == "delay_feedback": return "PerformanceEvent", "Event", {"perf_id": i, "perf": 0.2, "perf_ratio": 0.05, "loop": False}
        if kind == "exec_order": return "SignalEvent", "Event", {"signal_id": f"s-{i}", "value": 0.5, "loop": False}
        if kind == "factor_perf": return "OrderEvent", "Event", {"order_id": f"o-{i}", "qty": 10.0, "loop": False}
        if kind == "materializer": return "EntityDelta", "Event", {"seq": i, "entity": "A", "op": "upsert", "delta": {"balance": 1, "qty": 2, "tag": "t"}}
        if kind == "dashboard_view": return "FactorEvent", "Event", {"symbol": "BOOT", "seq": i, "value": 100.0 + i}
        if kind == "signal_pool": return "BarEvent", "Event", {"symbol": "BOOT", "seq": i, "price": 100.0 + i}
        return None, None, None

    if kind in ("tick_source", "delta_source", "signal_source", "delay_feedback", "signal_pool"):
        for t in range(1, 6):
            step({"kind": "TimerEvent", "payload": {"body_id": body["id"], "kind": "tick"}})
    ek, cat, _ = payload_for(kind, 1)
    if ek:
        for i in range(1, 31):
            ek, cat, payload = payload_for(kind, i)
            step({"kind": ek, "payload": payload})
    state_txt = json.dumps(inst.state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    out_txt = json.dumps(outputs, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    if tmpdir is not None:
        tmpdir.cleanup()
    return {"kind": kind, "inputs_output_count": len(outputs), "outputs_sha256": sha(out_txt), "state_sha256": sha(state_txt)}


def runtime_load_check(cfg: dict) -> dict:
    """运行期加载校验：所有 fnRef 经 ResourceLoader 解析为 callable（常驻内核走运行时绑定，业务体走生成模块）。"""
    from types import SimpleNamespace
    from v2.resources.loader import ResourceLoader
    rt_meta = SimpleNamespace(fn=lambda *a, **k: ({}, []))
    rt_term = SimpleNamespace(fn=lambda *a, **k: ({}, []))
    loader = ResourceLoader({"meta": rt_meta, "terminal": rt_term})
    loaded = {}
    for b in cfg.get("bodies", []):
        ref = b.get("fn")
        if not ref:
            continue
        try:
            impl = loader.lookup(ref)
            loaded[b["id"]] = bool(callable(impl))
        except Exception:
            loaded[b["id"]] = False
    return {"all_ok": bool(loaded) and all(loaded.values()), "loaded": loaded}


def main() -> int:
    seed = load_seed()
    seed_meta = meta_seed_body(seed)
    planned = plan(seed)
    cfg = load_config(ROOT / "v2/config")
    streams = declared_streams(cfg) | {s.get("name") for s in planned.get("streams", []) if s.get("name")}
    meta = MetaBody(resolver=None, declared_streams=streams)
    # B1 种子（meta.self 参数组 + 配置 L1）渲染产物
    l1 = {}
    for b in cfg["bodies"]:
        d = assemble(b, None)
        art = meta.render_artifact(b, d)
        l1[b["id"]] = {"hash": art["hash"], "code_hash": art["code_hash"], "code_sha256": sha(art["code"])}
    seed_l1 = {"seed_body_id": seed_meta.get("id"), "seed_form": seed_meta.get("form"),
               "seed_def_digest": sha(json.dumps(seed, sort_keys=True, separators=(",", ":"), ensure_ascii=False)),
               "streams": sorted(streams)}
    # B2 L1 再生（同一独立进程内二次渲染；由外层 20 个独立进程再交叉验证）
    l1p = {b["id"]: {"hash": meta.render_artifact(b, assemble(b, None))["hash"]} for b in cfg["bodies"]}
    l1_regen_equal = all(l1[k]["hash"] == l1p[k]["hash"] for k in l1)
    # 行为交叉验证：逐 behavior kind 实际执行生成代码
    behaviors = {b["id"]: behavior_output(b) for b in cfg["bodies"] if b.get("behavior")}
    # B4 配置 schema S 自描述：从种子/配置真值生成 S，并用 S 校验配置自身 + 非法样本
    s_required = ["project", "bodies", "streams", "events"]
    s_body_required = list(protocol.REQUIRED_FIELDS)
    eight = set(protocol.REQUIRED_FIELDS) | set(protocol.OPTIONAL_FIELDS)
    body_shape_errors = []
    for b in cfg["bodies"]:
        missing = [f for f in s_body_required if f not in b]
        extra = sorted(set(b.keys()) - eight - set(protocol.DERIVED_COLUMNS) - {"source", "behavior", "modules", "effects", "params", "version", "_declared_fields"})
        if missing or extra:
            body_shape_errors.append({"id": b.get("id"), "missing": missing, "extra": extra})
    s = {"schema": "generator.bootstrap.config.v1", "required": s_required,
         "body_required": s_body_required, "body_allowed_eight": sorted(eight),
         "required_present": [k for k in s_required if k in cfg],
         "body_count": len(cfg["bodies"]), "stream_count": len(cfg["streams"]),
         "validates_self": all(k in cfg for k in s_required) and not body_shape_errors,
         "body_shape_errors": body_shape_errors,
         "schema_sha256": sha(json.dumps({"required": s_required, "body_required": s_body_required, "eight": sorted(eight)}, sort_keys=True))}
    # 非法配置必须被 S 拒绝
    bad_cfg = {"project": cfg.get("project"), "bodies": [{"id": "bad"}], "streams": [], "events": []}
    s["rejects_invalid"] = not all(f in bad_cfg["bodies"][0] for f in s_body_required)
    runtime_load = runtime_load_check(cfg)
    result = {
        "seed_l1": seed_l1, "l1": l1, "l1_regen_equal": l1_regen_equal,
        "runtime_load": runtime_load,
        "behavior": behaviors,
        "behaviors_sha256": sha(json.dumps(behaviors, sort_keys=True, separators=(",", ":"), ensure_ascii=False)),
        "L1_all_artifacts_sha256": sha(json.dumps(l1, sort_keys=True, separators=(",", ":"), ensure_ascii=False)),
        "schema_S": s,
        "engine_import_attempts": _BlockEngine.blocked_attempts,
        "engine_participates": bool(_BlockEngine.blocked_attempts) or any(m == "v2.engine" or m.startswith("v2.engine.") for m in sys.modules),
    }
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False))
    return 0 if (l1_regen_equal and s["validates_self"] and s["rejects_invalid"] and runtime_load["all_ok"] and not result["engine_participates"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
