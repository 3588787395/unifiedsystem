"""只读探针：展开态（v2/config-unfolded）基线运行，为 D6/D7 展开态删除检验做对照。

只读取配置与运行结果，不写任何被保护目录。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "v2" / "tests"))

from v2.meta.config_loader import load_config, declared_streams  # noqa: E402
from v2.pipeline import check  # noqa: E402
from test_stage2_delete import assemble_and_run, topology_edges, downstream_of  # noqa: E402

UNFOLDED = ROOT / "v2" / "config-unfolded"


def describe(engine, label: str) -> None:
    print(f"--- {label} ---")
    for bid in sorted(engine.bodies):
        print(f"  {bid:22s} counters={engine.counters.get(bid)} state_keys={sorted(engine.bodies[bid].state)[:8]}")
    print("  deliveries =", engine.deliveries)
    print("  edges =", dict(topology_edges(engine)))
    print("  subscribers market.bars =", downstream_of(engine, "market.bars"))
    print("  subscribers pool.signals =", downstream_of(engine, "pool.signals"))
    print("  subscribers pool.signals.commands =", downstream_of(engine, "pool.signals.commands"))
    print("  subscribers pool.signals.drain =", downstream_of(engine, "pool.signals.drain"))


def main() -> int:
    cfg = load_config(UNFOLDED)
    rep = check(cfg, declared_streams(cfg), use_current_time=True)
    print("check ok:", rep["ok"], "rules:", rep["formation"]["rules"])
    run = assemble_and_run(cfg)
    engine = run["engine"]
    print("loop_count =", engine.loop_count)
    describe(engine, "UNFOLDED BASELINE (12 ticks x 4 rounds)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
