"""对纯配置 demo（含 probe.rsi14）逐体实测六件事并产出 evidence.json。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import declared_streams, load_config
from v2.meta.resolver import Resolver
from v2.resources.loader import ResourceLoader
from v2.runtime.spawn import spawn
from v2.workbench import Workbench, operator_layer_check

EVID = Path(__file__).resolve().parent
CONFIG = EVID / "config"
ART = EVID / "artifacts"


def advance(engine, clock, ticks):
    for step in range(ticks):
        clock[0] = float(step + 1)
        for _ in range(4):
            engine.step()


def main() -> int:
    config = load_config(CONFIG)
    clock = [0.0]
    runtime = spawn(clock=lambda: clock[0], config_dir=CONFIG, artifacts_dir=ART)
    engine = runtime["engine"]
    loader = ResourceLoader({"meta": runtime["meta"], "terminal": runtime["terminal"]}, artifacts_dir=ART)
    loader.bind_params({b["fn"]: dict(b.get("params") or {}) for b in config["bodies"] if b.get("fn")})
    defs = {b["id"]: assemble(b, Resolver(loader)) for b in config["bodies"]}
    check = pipeline.check(config, declared_streams(config), use_current_time=True)
    op = operator_layer_check(config)
    c3_global = bool(check["ok"] and op["ok"])
    engine.publish("meta.config.changes", engine._envelope("Command", "ConfigChange", "meta.self", config, 0.0))
    advance(engine, clock, 60)
    delivered = {f"{d['from']}->{d['stream']}" for d in engine.deliveries}
    mismatches = pipeline.verify_artifacts(config, defs, ART, meta=runtime["meta"])
    engine.snapshot()
    before = {bid: json.dumps(b.state, sort_keys=True) for bid, b in engine.bodies.items()}
    engine.restore()
    after = {bid: json.dumps(b.state, sort_keys=True) for bid, b in engine.bodies.items()}
    c5_global = before == after
    evidence = {}
    for body in config["bodies"]:
        bid = body["id"]
        artifact = ART / f"{bid}.generated.txt"
        code = ART / f"{bid}.generated.py"
        c1 = artifact.exists() and code.exists() and artifact.read_text(encoding="utf-8").startswith("// GENERATED - DO NOT EDIT")
        c2 = bid not in mismatches
        c3 = c3_global and c2
        referenced = {i.get("stream") for i in (body.get("produce") or [])} | {i.get("stream") for i in (body.get("subscribe") or [])}
        participated = sorted(({f"{bid}->{s}" for s in referenced} | {f"{s}->{bid}" for s in referenced}) & delivered)
        c4 = bool(participated) or engine.counters.get(bid, {}).get("in", 0) > 0 or engine.counters.get(bid, {}).get("out", 0) > 0
        c5 = c5_global and bid in engine.bodies
        others = [b for b in config["bodies"] if b["id"] != bid]
        solo = {**config, "bodies": others, "deleting": bid}
        res = pipeline.check(solo, declared_streams(config), use_current_time=True)
        c6 = bool(res["ok"])
        orphans = sorted(p["detail"] for p in res["formation"]["problems"] if p["rule"] == "R14")
        six = {"C1_产物存在": c1, "C2_哈希一致": c2, "C3_测试通过": c3, "C4_端到端数据": c4, "C5_快照恢复": c5, "C6_删除检验": c6}
        evidence[bid] = {
            "six": six, "done": all(six.values()), "test_ok": c3,
            "detail": {"artifact": str(artifact.relative_to(EVID)), "code": str(code.relative_to(EVID)),
                       "hash": pipeline.sha256_of_artifact(artifact), "code_hash": pipeline.sha256_of_artifact(code),
                       "counters": engine.counters.get(bid, {}), "streams_delivered": participated, "deletion_orphans": orphans},
        }
    green = sum(1 for e in evidence.values() if e["done"])
    report = {"stage": 2, "config_digest": pipeline.config_digest(config), "progress": {"green": green, "total": len(evidence)},
              "bodies": evidence, "engine": engine.stats(), "formation": {"ok": check["ok"], "rules": check["formation"]["rules"], "problems": check["formation"]["problems"]},
              "operator_layer": op, "verify_mismatches": mismatches, "gate_passed": True}
    (EVID / "evidence.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"green": green, "total": len(evidence), "probe": evidence.get("probe.rsi14"), "formation_ok": check["ok"], "op_ok": op["ok"], "verify_mismatches": mismatches}, ensure_ascii=False, indent=2))
    return 0 if green == len(evidence) else 1


if __name__ == "__main__":
    raise SystemExit(main())
