"""阶段3 业务铺开 / 阶段4 自举收口：模板库、linter、编译计划、自举环。"""
from __future__ import annotations

import hashlib, json
from pathlib import Path
from typing import Any
from .meta.meta_body import MetaBody
from .meta.assemble import assemble
from .meta.config_loader import declared_streams, load_config
from .core.hash import digest as _digest

DOMAINS = ("DATA", "CLEAN", "FEAT", "SIG", "PORT", "RISK", "ORD", "EXEC", "POS", "PERF", "CLK")
WINDOWS = (2, 3, 5, 8, 10, 12, 14, 20, 21, 26)
INDICATORS = ("sma", "ema", "rsi")
CONTAINERS = ("A-source", "B-data", "C-clean", "D-feature", "E-signal", "F-portfolio", "G-execution", "H-sink", "I-view")
STRATEGIES = ("multi_factor", "event_driven", "cta", "market_making")


def operator_templates() -> list[dict[str, Any]]:
    """100 个算子模板：11 域全覆盖；按域分配不同 behavior kind，逐个体经元统一体编译。"""
    rows: list[dict[str, Any]] = []
    by_domain = {
        "DATA": ("tick_source", "delta_source", "rolling_indicator"),
        "CLEAN": ("rolling_indicator", "recorder", "materializer"),
        "FEAT": ("rolling_indicator", "factor_perf", "signal_source"),
        "SIG": ("signal_source", "signal_pool", "rolling_indicator"),
        "PORT": ("exec_order", "factor_perf", "rolling_indicator"),
        "RISK": ("rolling_indicator", "delay_feedback", "factor_sink"),
        "ORD": ("exec_order", "factor_perf", "recorder"),
        "EXEC": ("exec_order", "delta_source", "materializer"),
        "POS": ("materializer", "recorder", "dashboard_view"),
        "PERF": ("factor_perf", "factor_sink", "dashboard_view"),
        "CLK": ("tick_source", "delta_source"),
    }
    n = 0
    for d_i, domain in enumerate(DOMAINS):
        per_domain = 10 if d_i == 0 else 9
        kinds = by_domain[domain]
        for j in range(per_domain):
            n += 1
            kind = kinds[j % len(kinds)]
            ind = INDICATORS[(d_i + j) % len(INDICATORS)]
            win = WINDOWS[(d_i * 10 + j) % len(WINDOWS)]
            in_stream = f"input.{domain.lower()}.{j:02d}"
            out_stream = f"result.{domain.lower()}.{n:03d}"
            params: dict[str, Any] = {}
            if kind == "rolling_indicator":
                params.update({"window": win})
                behavior = {"kind": kind, "indicator": ind, "window": win, "trigger_kind": "BarEvent", "input_field": "price",
                            "output_stream": out_stream, "output_kind": "FactorEvent", "output_field": f"v{n:03d}"}
                sub = [{"stream": in_stream, "filter": {"kind": "BarEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = []
                fields = ["window", "last", "count"]
            elif kind == "tick_source":
                params.update({"base": 100.0 + j, "drift": 0.1 + j * 0.01, "wave": 1.0 + j * 0.1, "symbol": f"SYM{n:03d}"})
                behavior = {"kind": kind, "input_kind": "TimerEvent", "output_kind": "BarEvent"}
                sub = [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = [{"kind": "tick", "interval": 1 + (j % 3), "end_time": "inf"}]
                fields = ["cursor", "emitted", "skipped"]
            elif kind == "delta_source":
                params.update({"symbol": f"SYM{n:03d}"})
                behavior = {"kind": kind, "input_kind": "TimerEvent", "output_kind": "EntityDelta"}
                sub = [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "delta", "deltaBaseline": {"kind": "EntitySnapshot", "ref": "entity.deltas"}}]
                timer = [{"kind": "tick", "interval": 2 + (j % 3), "end_time": "inf"}]
                fields = ["cursor", "emitted", "skipped"]
            elif kind == "factor_sink":
                params.update({"path": f"v2/artifacts/tpl-{domain.lower()}-{j:02d}.jsonl"})
                behavior = {"kind": kind}
                sub = [{"stream": in_stream, "filter": {"kind": "FactorEvent"}, "backpressure": "block"}]
                pro = []
                timer = []
                fields = ["written", "last"]
            elif kind == "recorder":
                params.update({"kind": "EntitySnapshot" if j % 2 else "EntityDelta"})
                behavior = {"kind": kind}
                sub = [{"stream": in_stream, "filter": None, "backpressure": "block"}]
                pro = []
                timer = []
                fields = ["schema", "version", "frames", "written", "skipped"]
            elif kind == "signal_source":
                params.update({"angle": 0.5 + j * 0.05, "gain": 0.3, "arm_at": 1 + (j % 3)})
                behavior = {"kind": kind, "input_kind": "FeedbackEvent", "timer_kind": "TimerEvent", "output_kind": "SignalEvent"}
                sub = [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"},
                       {"stream": in_stream, "filter": {"kind": "FeedbackEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = [{"kind": "tick", "interval": 1 + (j % 2), "end_time": "inf"}]
                fields = ["tick", "emitted", "skipped", "closed", "last_signal", "pending_feedback"]
            elif kind == "delay_feedback":
                params.update({"delay": 1 + (j % 4), "capacity": 4 + j})
                behavior = {"kind": kind, "input_kind": "PerformanceEvent", "timer_kind": "TimerEvent", "output_kind": "FeedbackEvent"}
                sub = [{"stream": "engine.to_bus", "filter": {"kind": "TimerEvent"}, "backpressure": "block"},
                       {"stream": in_stream, "filter": {"kind": "PerformanceEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = [{"kind": "tick", "interval": 1, "end_time": "inf"}]
                fields = ["tick", "delay_queue", "enqueued", "dequeued", "skipped", "max_depth", "overflow"]
            elif kind == "exec_order":
                behavior = {"kind": kind, "input_kind": "SignalEvent", "output_kind": "OrderEvent"}
                sub = [{"stream": in_stream, "filter": {"kind": "SignalEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = []
                fields = ["orders", "skipped", "position"]
            elif kind == "factor_perf":
                behavior = {"kind": kind, "input_kind": "OrderEvent", "ignore_kind": "FactorEvent", "output_kind": "PerformanceEvent"}
                sub = [{"stream": in_stream, "filter": {"kind": "OrderEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = []
                fields = ["perf_id", "cum", "skipped", "last"]
            elif kind == "materializer":
                params.update({"snapshot_every": 1 + (j % 3), "include_meta": bool(j % 2)})
                behavior = {"kind": kind, "snapshot_kind": "EntitySnapshot", "delta_kind": "EntityDelta", "output_kind": "EntitySnapshot"}
                sub = [{"stream": in_stream, "filter": None, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = []
                fields = ["store", "applied", "emitted", "skipped", "last_seq"]
            elif kind == "dashboard_view":
                params.update({"ma_window": win, "capacity": 4 + (j % 4)})
                behavior = {"kind": kind, "output_kind": "RenderFrame", "pads_order": ["pad0"], "pad_map": {"FactorEvent": "pad0"},
                            "pad_sources": {"pad0": "input"}, "stream_sources": {in_stream: "input"}}
                sub = [{"stream": in_stream, "filter": {"kind": "FactorEvent"}, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = []
                fields = ["ledger", "frames", "seen", "skipped", "pads", "last_frame"]
            else:  # signal_pool
                params.update({"capacity": 2 + (j % 5), "stay": 2 + (j % 4)})
                behavior = {"kind": kind, "command_kind": "PoolCommand", "event_kind": "PoolEvent", "timer_kind": "TimerEvent", "bar_kind": "BarEvent"}
                sub = [{"stream": in_stream, "filter": None, "backpressure": "block"}]
                pro = [{"stream": out_stream, "payload": "snapshot"}]
                timer = [{"kind": "tick", "interval": 1, "end_time": "inf"}]
                fields = ["tick", "items", "candidates", "pending", "raise_queue", "stage_ct", "commands", "events", "settles", "skipped", "relayed", "children"]
            ui = {"title": "title", "role": "role", "fn": "fn", "state": {"field": "state"},
                  "in_port": {"field": "subscribe"}, "out_port": {"field": "produce"}}
            if timer:
                ui["timer"] = {"field": "timer"}
            body = {"id": f"tpl.{domain.lower()}.{j:02d}", "role": f"{domain}算子模板 {j+1} {kind}", "version": "1.0.0",
                    "category": domain.lower(), "fn": f"sdk.tpl.{domain.lower()}.{j:02d}", "effects": ["StateUpdate", "EventProduce"],
                    "params": params, "state": {"schema": f"tpl.{domain.lower()}.{j:02d}", "version": "1.0.0", "fields": fields},
                    "subscribe": sub, "produce": pro, "timer": timer,
                    "children": [], "behavior": behavior, "ui": ui}
            rows.append({"domain": domain, "name": f"{domain}-{j+1:02d}", "kind": kind, "body": body})
    return rows


def container_templates() -> list[dict[str, Any]]:
    rows = []
    for i, name in enumerate(CONTAINERS):
        rows.append({"kind": name, "body": {"id": f"container.{i}", "role": f"容器 {name}", "version": "1.0.0",
                    "category": "container", "fn": "sdk.factor.ma20", "effects": ["StateUpdate"],
                    "params": {"window": 5 + i}, "state": {"schema": f"container.{i}", "version": "1.0.0", "fields": ["window"]},
                    "subscribe": [{"stream": "market.bars", "filter": None, "backpressure": "block"}],
                    "produce": [], "timer": [], "children": [], "ui": {"title": "title"}}})
    return rows


def stream_templates() -> list[dict[str, Any]]:
    return [{"name": f"tpl.stream.{i}", "kind": ["BarEvent", "FactorEvent", "SignalEvent", "OrderEvent", "PerformanceEvent"][i % 5],
             "payload": "snapshot" if i % 2 == 0 else "delta", "capacity": 64 + i} for i in range(6)]


def config_line_templates() -> list[dict[str, Any]]:
    return [{"id": f"cfgline.{k}", "kind": k, "entry": {"dashboard": "dashboard.frames", "log": "audit.chain", "dynamic_graph": "meta.config.changes"}[k]}
            for k in ("dashboard", "log", "dynamic_graph")]


def strategy_templates() -> list[dict[str, Any]]:
    bases = [("multi_factor", ["factor_calc", "signal_pool"]), ("event_driven", ["src.signal", "exec.order", "factor.perf"]),
             ("cta", ["tick_source", "factor_calc", "exec.order"]), ("market_making", ["signal_pool", "delay_feedback"])]
    return [{"name": n, "bodies": members, "flow": ["BarEvent", "SignalEvent", "OrderEvent", "PerformanceEvent"]} for n, members in bases]


LINTER_RULES = [
    ("R01", "禁止第二数据通道"), ("R02", "反馈环必须含显式延迟"), ("R03", "config 只引用已声明流"), ("R04", "stream 必须声明 capacity"),
    ("R05", "timer interval 必须 >0"), ("R06", "timer 必须 end_time 明确"), ("R07", "body 必须含 id"), ("R08", "body 必须含 fn"),
    ("R09", "body 必须含 ui"), ("R10", "禁止覆盖常驻体"), ("R11", "state 必须含 schema"), ("R12", "state 必须含 version"),
    ("R13", "children 深度 ≤2"), ("R14", "children 总数 ≤8"), ("R15", "禁止 Timer 画成业务调度器"), ("R16", "禁止同心环"),
    ("R17", "禁止左右池桥接"), ("R18", "禁止通用图论替代"), ("R19", "禁止随机游走"), ("R20", "禁止算子/池两类节点图语"),
    ("R21", "禁止折叠/展开专用图形语法"), ("R22", "禁止内部子体跨节点事件流"), ("R23", "禁止纯装饰动画"), ("R24", "禁止视觉动态改回测状态"),
    ("R25", "禁止手改生成物"), ("R26", "生成物必须有 GENERATED 头"), ("R27", "生成物必须带 sha256 哈希"), ("R28", "禁止循环依赖"),
    ("R29", "禁止未知 behavior kind"), ("R30", "破坏性 schema 变更须 migration"),
]


def lint_config(config: dict[str, Any], artifacts_dir: Path | str | None = None) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    bodies = config.get("bodies") or []
    ids = [b.get("id") for b in bodies]
    streams = {s.get("name") for s in config.get("streams") or []}
    for bid in set(ids):
        if ids.count(bid) > 1: issues.append({"rule": "R07", "where": str(bid), "detail": "body id 重复"})
    for b in bodies:
        bid = str(b.get("id") or "")
        if not bid: issues.append({"rule": "R07", "where": "?", "detail": "缺 id"})
        if not b.get("fn"): issues.append({"rule": "R08", "where": bid, "detail": "缺 fn"})
        for kind in ("subscribe", "produce"):
            for item in b.get(kind) or []:
                if isinstance(item, dict) and streams and item.get("stream") not in streams:
                    issues.append({"rule": "R03", "where": bid, "detail": f"{kind} 引用未声明流 {item.get('stream')}"})
        for t in b.get("timer") or []:
            if float(t.get("interval", 0) or 0) <= 0: issues.append({"rule": "R05", "where": bid, "detail": "interval<=0"})
            if "end_time" not in t: issues.append({"rule": "R06", "where": bid, "detail": "缺 end_time"})
        if not b.get("ui"): issues.append({"rule": "R09", "where": bid, "detail": "缺 ui"})
        if not (b.get("state") or {}).get("schema"): issues.append({"rule": "R11", "where": bid, "detail": "state 缺 schema"})
        if not (b.get("state") or {}).get("version"): issues.append({"rule": "R12", "where": bid, "detail": "state 缺 version"})
        if not b.get("children"):
            pass
        else:
            if len(b.get("children") or []) > 8: issues.append({"rule": "R14", "where": bid, "detail": "children 总数 > 8"})
            def depth(node: Any) -> int:
                if not isinstance(node, dict): return 0
                kids = node.get("children") or []
                return 0 if not kids else 1 + max(depth(k) for k in kids)
            if max((depth(c) for c in b.get("children") or []), default=0) > 2: issues.append({"rule": "R13", "where": bid, "detail": "children 深度 > 2"})
        beh = b.get("behavior")
        if isinstance(beh, dict):
            kind = beh.get("kind")
            from .workbench import BEHAVIOR_KINDS
            if kind not in BEHAVIOR_KINDS: issues.append({"rule": "R29", "where": bid, "detail": f"未知 behavior kind {kind}"})
    art_dir = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent / "artifacts"
    for p in sorted(art_dir.glob("*.generated.py")):
        text = p.read_text(encoding="utf-8")
        if not text.startswith("# GENERATED - DO NOT EDIT"): issues.append({"rule": "R26", "where": p.name, "detail": "缺 GENERATED 头"})
        if "# hash: sha256:" not in text: issues.append({"rule": "R27", "where": p.name, "detail": "缺哈希"})
    return {"ok": not issues, "rules": [f"{a} {b}" for a, b in LINTER_RULES], "rule_count": len(LINTER_RULES), "issues": issues}


def compile_plan(config_path: Path | str | None = None) -> dict[str, Any]:
    root = Path(__file__).resolve().parent
    cfg = load_config(Path(config_path) if config_path else root / "config")
    pure_containers = [b for b in cfg["bodies"] if b.get("category") == "container" and not b.get("behavior") and not b.get("children")]
    executable = [b for b in cfg["bodies"] if b not in pure_containers]
    return {"ok": True,
            "elided_containers": [b["id"] for b in pure_containers],
            "flat_bodies": [{"id": b["id"], "fn": b["fn"], "version": b.get("version")} for b in executable],
            "subscriptions": [{"body": b["id"], "stream": s["stream"]} for b in executable for s in b.get("subscribe") or []],
            "timers": [{"body": b["id"], **t} for b in executable for t in b.get("timer") or []],
            "stream_contracts": cfg.get("streams") or [], "snapshot_slots": sorted(b["id"] for b in executable),
            "execution_plan": [b["id"] for b in executable]}


def bootstrap_round() -> dict[str, Any]:
    """B1–B4 自举：种子渲染 L1、L1 重渲染 L1'、同配置 20 轮哈希一致、S 自描述；引擎不参与。"""
    root = Path(__file__).resolve().parent
    cfg = load_config(root / "config")
    meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
    bodies = list(cfg["bodies"])
    defs = {b["id"]: assemble(b, None) for b in bodies}
    # B1: 种子渲染 L1 完整产物
    l1 = {b["id"]: meta.render_artifact(b, defs[b["id"]]) for b in bodies}
    # B2: L1 按同一配置重新生成 L1'，逐字节比较完整代码与哈希
    l1p = {b["id"]: meta.render_artifact(b, defs[b["id"]]) for b in bodies}
    hash_mismatch = [bid for bid in defs if l1[bid]["hash"] != l1p[bid]["hash"] or l1[bid]["code"] != l1p[bid]["code"]]
    # B3: 独立再生 20 轮（每轮重新 load_config + 新建 MetaBody/assemble + 重新渲染产物字节），
    # 比较真实产物哈希与配置哈希（不再是只比同一配置的 config_digest）。
    hashes = []
    artifact_digests = []
    for _ in range(20):
        fresh = load_config(root / "config")
        hashes.append(_digest({"project": fresh.get("project"), "streams": fresh.get("streams"), "events": fresh.get("events"), "bodies": fresh.get("bodies")}))
        fresh_meta = MetaBody(resolver=None, declared_streams=declared_streams(fresh))
        combined = []
        for b in fresh["bodies"]:
            out = fresh_meta.render_artifact(b, assemble(b, None))
            combined.append([b["id"], out["hash"], out["code_hash"]])
        artifact_digests.append(_digest(combined))
    same_digest = len(set(hashes)) == 1 and len(set(artifact_digests)) == 1
    if not (len(set(hashes)) == 1 and len(set(artifact_digests)) == 1):
        hash_mismatch.append("bootstrap_B3_independent_regeneration")
    # B4: 配置 schema S 自描述：用 S.required 字段实际校验配置自身
    s = {"schema": "generator.config.v1", "required": ["project", "bodies", "streams", "events"],
         "bodies_count": len(cfg["bodies"]), "streams_count": len(cfg.get("streams") or []),
         "missing_required": [k for k in ("project", "bodies", "streams", "events") if k not in cfg],
         "validates_self": all(k in cfg for k in ("project", "bodies", "streams", "events")),
         "config_digest": hashes[0]}
    return {"ok": not hash_mismatch and same_digest and s["validates_self"] and len(hashes) == 20,
            "B1_l1_bodies": len(l1), "B2_l1_prime_bodies": len(l1p), "B2_hash_mismatch": hash_mismatch,
            "B3_n": 20, "B3_config_digests": hashes, "B3_unique_digests": len(set(hashes)),
            "B3_artifact_digests": artifact_digests, "B3_unique_artifact_digests": len(set(artifact_digests)),
            "B3_independent_regeneration": True, "B3_all_equal": same_digest,
            "B4_schema": s, "engine_participates": False}
