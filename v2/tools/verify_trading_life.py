#!/usr/bin/env python3
"""R117 活交易链真实验证：纯配置生成 → 产物哈希验真 → 生活环境门禁 → 90 刻度真实引擎闭环 → 会计恒等式。

用法: python3 v2/tools/verify_trading_life.py [--write]
证据输出: v2/evidence/trading-life/verify.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from v2 import pipeline  # noqa: E402
from v2.living_system import manual  # noqa: E402
from v2.meta.assemble import assemble  # noqa: E402
from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.meta.meta_body import MetaBody  # noqa: E402
from v2.runtime.spawn import spawn  # noqa: E402
from v2.workbench import operator_layer_check, stream_contract_problems  # noqa: E402

TRADE = ROOT / "v2/systems/trading-life"
OUT = ROOT / "v2/evidence/trading-life/verify.json"
BUSINESS = ("market_feed", "factor_ma", "alpha_signal", "risk_gate", "order_book",
            "position_account", "performance_monitor", "feedback_delay")


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


class _BpProducer:
    def __init__(self, bid: str, out_stream: str, n: int) -> None:
        self.id = bid
        self.version = "1.0.0"
        self.state: dict = {}
        self.out_stream = out_stream
        self.n = n

    def fn(self, body, event, engine):  # noqa: ANN001, ANN201
        return self.state, [{"stream": self.out_stream, "kind": "Out", "payload": {"i": i}} for i in range(self.n)]


class _BpConsumer:
    def __init__(self, bid: str) -> None:
        self.id = bid
        self.version = "1.0.0"
        self.state: dict = {}
        self.seen = 0

    def fn(self, body, event, engine):  # noqa: ANN001, ANN201
        self.seen += 1
        return self.state, []


def backpressure_probe() -> dict:
    """P1-4 / S9：在受控活链路上分别注入 block/drop/alert 背压，记录命中、账目、超时与恢复后继续产出。"""
    from v2.engine.snapshot import SnapshotStore
    from v2.engine.timer import TimerHeap
    from v2.runtime.backpressure import BackpressureBus, BackpressureEngine

    rows = {}
    ok_all = True
    for policy in ("block", "drop", "alert"):
        bus = BackpressureBus()
        bus.declare({"name": "seed", "schema": "S", "payloadSemantics": "snapshot"})
        bus.declare({"name": "tiny", "schema": "T", "payloadSemantics": "snapshot", "capacity": 1,
                     "backpressure": policy, "pendingCapacity": 8})
        eng = BackpressureEngine(bus=bus, timer=TimerHeap(), snapshots=SnapshotStore(), clock=lambda: 0.0)
        prod = _BpProducer("prod", "tiny", 3)
        cons = _BpConsumer("cons")
        eng.add_body(prod)
        eng.add_body(cons)
        bus.subscribe("prod", "seed")
        bus.subscribe("cons", "tiny")
        eng.publish("seed", eng._envelope("Event", "Go", "seed", {}, 0.0))
        eng.deliver()
        first = dict(bus.stats()["tiny"])
        # 恢复期：继续 deliver 直至队列/pending 排空（有界等待避免死循环）
        drained_steps = 0
        for _ in range(8):
            if first["pending"] == 0 and first["queued"] == 0:
                break
            eng.deliver()
            drained_steps += 1
            first = dict(bus.stats()["tiny"])
        after = dict(bus.stats()["tiny"])
        # 恢复后继续生产：再点火一次，确认链路仍可继续产出
        consumed_before = cons.seen
        eng.publish("seed", eng._envelope("Event", "Go", "seed", {}, 0.0))
        eng.deliver()
        for _ in range(8):
            st = bus.stats()["tiny"]
            if st["pending"] == 0 and st["queued"] == 0:
                break
            eng.deliver()
        final = dict(bus.stats()["tiny"])
        expected_consumed = 2 if policy == "drop" else 6
        row_ok = (
            first["backpressure"] >= 1
            and after["pending"] == 0 and after["queued"] == 0
            and (after["dropped"] == 2 if policy == "drop" else after["blocked"] >= 2)
            and after["sent"] + after["pending"] + after["dropped"] == after["pushed"]
            and cons.seen > 0
            and final["pushed"] == after["pushed"] + 3 and final["pending"] == 0
            and cons.seen == expected_consumed
        )
        ok_all = ok_all and row_ok
        rows[policy] = {
            "ok": row_ok, "trigger_stats": first, "recovered_stats": after,
            "drain_deliver_calls": drained_steps, "consumed_after_first": consumed_before,
            "consumed_final": cons.seen, "final_stats": final,
            "semantics": "alert 按既有 S9 契约与 block 同路径暂存 pending_block（不静默丢件），恢复后提升",
        }
    return {"ok": ok_all, "policies": rows,
            "note": "block/alert 背压时事件进入 pending_block 迟到不丢；drop 精确丢弃并计入 dropped；三策略推入=已发+待发+丢弃守恒，恢复后可继续生产。"}


def deletion_probe(cfg_dir: Path, art_dir: Path) -> dict:
    """ARCH-08：12 体运行期移除业务体/顶层产出者/池体后，其余体继续运行且账目恒等。"""
    from v2.engine.engine import remove_body
    from v2.runtime.spawn import spawn as _spawn

    out: dict = {}
    clock = [0.0]
    rt = _spawn(clock=lambda: clock[0], config_dir=cfg_dir, artifacts_dir=art_dir)
    eng = rt["engine"]

    def run_ticks(n: int) -> None:
        for _ in range(n):
            clock[0] += 1.0
            for _ in range(12):
                eng.step()

    run_ticks(20)
    before = {
        "market_feed_emitted": eng.bodies["market_feed"].state["emitted"],
        "factor_ma_count": eng.bodies["factor_ma"].state["count"],
        "business_present": sorted(b for b in BUSINESS if b in eng.bodies),
    }
    removed_leaf = remove_body(eng, "factor_ma")
    run_ticks(10)
    acct = eng.bodies["position_account"].state
    identity_after_leaf = abs(acct["equity"] - (acct["cash"] + acct["position"] * acct["last_price"])) < 1e-6
    after_leaf = {
        "factor_ma_absent": "factor_ma" not in eng.bodies,
        "market_feed_emitted": eng.bodies["market_feed"].state["emitted"],
        "business_present": sorted(b for b in BUSINESS if b in eng.bodies),
        "accounting_identity_exact": identity_after_leaf,
        "feed_advanced_by": eng.bodies["market_feed"].state["emitted"] - before["market_feed_emitted"],
    }
    removed_top = remove_body(eng, "market_feed")
    run_ticks(5)
    acct2 = eng.bodies["position_account"].state
    identity_after_top = abs(acct2["equity"] - (acct2["cash"] + acct2["position"] * acct2["last_price"])) < 1e-6
    after_top = {
        "market_feed_absent": "market_feed" not in eng.bodies,
        "business_present": sorted(b for b in BUSINESS if b in eng.bodies),
        "accounting_identity_exact": identity_after_top,
        "remaining_count": len([b for b in BUSINESS if b in eng.bodies]),
    }
    ok = (
        bool(removed_leaf) and bool(removed_top)
        and after_leaf["factor_ma_absent"] and after_leaf["feed_advanced_by"] == 10
        and after_leaf["business_present"] == sorted(b for b in BUSINESS if b != "factor_ma")
        and after_leaf["accounting_identity_exact"]
        and after_top["market_feed_absent"] and after_top["remaining_count"] == 6
        and after_top["accounting_identity_exact"]
    )
    out["trading_life"] = {"ok": ok, "before": before, "after_remove_business_body": after_leaf,
                           "after_remove_top_producer": after_top}
    # 展开态池体：默认主配置中的 signal_pool 删除后其余体继续稳定运行
    rt3 = _spawn(clock=lambda: 1.0)
    eng3 = rt3["engine"]
    for _ in range(5):
        eng3.step()
    pool_before = sorted(eng3.bodies)
    removed_pool = remove_body(eng3, "signal_pool")
    for _ in range(5):
        eng3.step()
    pool_after = sorted(eng3.bodies)
    out["default_pool_body"] = {
        "ok": bool(removed_pool) and "signal_pool" not in pool_after and len(pool_after) == len(pool_before) - 1,
        "before_count": len(pool_before), "after_count": len(pool_after), "after": pool_after,
    }
    out["ok"] = bool(ok and out["default_pool_body"]["ok"])
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    tmp = Path(tempfile.mkdtemp(prefix="trading-life-verify-"))
    try:
        cfg_dir, art_dir = tmp / "config", tmp / "artifacts"
        shutil.copytree(TRADE / "config", cfg_dir)
        cfg = load_config(cfg_dir)
        meta = MetaBody(resolver=None, declared_streams=declared_streams(cfg))
        defs = {b["id"]: assemble(b, None) for b in cfg["bodies"]}
        pipeline.generate(cfg, defs, art_dir, meta=meta)
        checks = {
            "pure_config_pipeline_check": pipeline.check(cfg, declared_streams(cfg), use_current_time=True)["ok"],
            "operator_layer_check": operator_layer_check(cfg)["ok"],
            "stream_contract_clean": stream_contract_problems(cfg) == [],
            "repo_artifacts_hash_verified": pipeline.verify_artifacts(cfg, defs, TRADE / "artifacts") == [],
            "regen_bytes_identical": all(
                (art_dir / f"{b['id']}.generated.py").read_bytes()
                == (TRADE / "artifacts" / f"{b['id']}.generated.py").read_bytes()
                for b in cfg["bodies"]
            ),
            "no_handwritten_py_in_config": [p.name for p in (TRADE / "config").rglob("*.py")] == [],
            "no_handwritten_escape_in_bodies": all(
                not b.get("advanced") and "code" not in b for b in cfg["bodies"]
            ),
        }
        clock = [0.0]
        rt = spawn(clock=lambda: clock[0], config_dir=cfg_dir, artifacts_dir=art_dir)
        eng = rt["engine"]
        for step in range(1, 91):
            clock[0] = float(step)
            for _ in range(12):
                eng.step()
        fields = {b["id"]: list(b["state"]["fields"]) for b in cfg["bodies"]}
        st = {bid: {k: eng.bodies[bid].state[k] for k in fields[bid]} for bid in BUSINESS}
        acct = st["position_account"]
        checks["life_gate_all_true"] = bool(rt["life_gate"]["ok"]) and all(
            rt["life_gate"]["checks"][k]["ok"] for k in ("T1", "T2", "T3", "T4", "T5", "T6", "T7")
        )
        checks["trading_chain_alive"] = (
            st["market_feed"]["emitted"] == 90 and st["factor_ma"]["count"] == 90
            and st["alpha_signal"]["emitted"] >= 1 and st["risk_gate"]["approved"] >= 1
            and st["order_book"]["fills"] >= 1 and acct["fills"] == st["order_book"]["fills"]
            and st["performance_monitor"]["snapshots"] >= 1
            and st["feedback_delay"]["released"] >= 1 and st["feedback_delay"]["overflow"] == 0
        )
        checks["accounting_identity_exact"] = abs(acct["equity"] - (acct["cash"] + acct["position"] * acct["last_price"])) < 1e-6
        checks["pnl_closes_within_cent"] = abs(100000.0 + acct["realized_pnl"] + acct["unrealized_pnl"] - acct["fees"] - acct["equity"]) < 0.01
        checks["feedback_explicit_delay_2_ticks"] = (
            st["feedback_delay"]["last_feedback"].get("delay_ticks") == 2
            and st["feedback_delay"]["last_feedback"].get("released_tick", 0) - st["feedback_delay"]["last_feedback"].get("queued_tick", 0) == 2
        )
        bp = backpressure_probe()
        dp = deletion_probe(cfg_dir, art_dir)
        checks["backpressure_s9_all_policies_and_recovery"] = bool(bp["ok"])
        checks["deletion_runtime_probe_all_ok"] = bool(dp["ok"])
        ov = manual.overview(ROOT, force=True)
        checks["living_manual_zero_orphans_and_duplicates"] = (
            ov["stats"]["orphans"] == 0 and ov["stats"]["mapped"] == ov["stats"]["functions"]
            and not ov.get("duplicate_definitions") and ov["completeness"]["complete"] is True
        )
        report = {
            "round": "R117",
            "checks": checks,
            "all_ok": all(checks.values()),
            "states": st,
            "life_gate": rt["life_gate"]["checks"],
            "backpressure": bp,
            "deletion_probe": dp,
            "living_manual": {
                "modules": ov["stats"]["modules"], "functions": ov["stats"]["functions"],
                "mapped": ov["stats"]["mapped"], "orphans": ov["stats"]["orphans"],
                "redundant_candidates": ov["stats"]["redundant_candidates"],
                "duplicate_definitions": ov["stats"]["duplicate_definitions"],
                "life_process": [ov["stats"]["life_process_resolved"], ov["stats"]["life_process_total"]],
            },
            "source_hashes": {
                p: sha(ROOT / p) for p in (
                    "v2/resources/behavior_catalog.json", "v2/resources/codegen_templates.py",
                    "v2/workbench.py", "v2/runtime/definition_tests.py",
                    "v2/systems/trading-life/config/project.yaml",
                    "v2/tests/test_trading_life_system.py",
                )
            },
        }
        if args.write:
            OUT.parent.mkdir(parents=True, exist_ok=True)
            OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"all_ok": report["all_ok"], "failed": [k for k, v in checks.items() if not v],
                          "equity": acct["equity"], "fills": acct["fills"],
                          "living_manual": report["living_manual"]}, ensure_ascii=False))
        return 0 if report["all_ok"] else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
