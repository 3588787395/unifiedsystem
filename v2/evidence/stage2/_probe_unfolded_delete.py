"""只读探针：展开态（v2/config-unfolded）上真正删掉展开态子体 pool.drain / pool.command.feed。

只读取配置与运行结果，不写任何被保护目录。
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "v2" / "tests"))

from v2.meta.config_loader import load_config, declared_streams  # noqa: E402
from v2.pipeline import check  # noqa: E402
from test_stage2_delete import assemble_and_run, topology_edges, delete_top_level  # noqa: E402

UNFOLDED = ROOT / "v2" / "config-unfolded"


def describe(engine, label: str) -> None:
    print(f"--- {label} ---")
    for bid in sorted(engine.bodies):
        print(f"  {bid:22s} counters={engine.counters.get(bid)}")
    print("  edges =", dict(topology_edges(engine)))


def try_delete(target: str) -> int:
    cfg = copy.deepcopy(load_config(UNFOLDED))
    before = check(cfg, declared_streams(cfg), use_current_time=True)
    assert before["ok"], before["formation"]["problems"]
    base = assemble_and_run(cfg)
    describe(base["engine"], "BASELINE")

    reduced = delete_top_level(cfg, target)
    rep = check(reduced, declared_streams(reduced), use_current_time=True)
    print(f"=== delete {target} ===")
    print("  remaining bodies:", [b["id"] for b in reduced["bodies"]])
    print("  check ok:", rep["ok"])
    print("  rules:", rep["formation"]["rules"])
    print("  formation problems:", rep["formation"]["problems"])
    print("  body_form_problems:", rep["body_form_problems"])
    run = assemble_and_run(reduced)
    engine = run["engine"]
    print("  loop_count:", engine.loop_count, "deliveries:", len(engine.deliveries))
    describe(engine, "AFTER DELETE")
    print()
    return 0


def main() -> int:
    try_delete("pool.drain")
    try_delete("pool.command.feed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
