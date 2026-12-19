"""只读探针：基线下 meta.self 有没有真的发出 render.frames，term.display 收到几帧。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "v2" / "tests"))

from test_stage2_delete import TICKS, ROUNDS, assemble_and_run, base_config, topology_edges  # noqa: E402


def main() -> int:
    run = assemble_and_run(base_config())
    engine = run["engine"]
    print("TICKS,ROUNDS =", TICKS, ROUNDS, "loop_count =", engine.loop_count)
    print("meta.self counters:", engine.counters.get("meta.self"))
    print("term.display counters:", engine.counters.get("term.display"))
    print("terminal.state:", run["terminal"].state)
    print("meta.state['管线状态']:", run["meta"].state.get("管线状态"))
    print("edges:")
    for k, v in sorted(topology_edges(engine).items()):
        print("   ", k, v)
    print("bus subscribers of meta.render.frames:", engine.bus.subscribers("meta.render.frames"))
    print("bus subscribers of engine.runtime:", engine.bus.subscribers("engine.runtime"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
