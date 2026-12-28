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
