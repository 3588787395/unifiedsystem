"""只读探针：不删任何统一体，看基线运行 N 拍后每个体的 in/out 计数。

目的是核实「其余仍运行」在基线里长什么样：如果基线的 calc.ma20 本来就是 0 out，
那么删除检验就不能断言它 > 0（那是基线条件，不是删除造成的）。
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

sys.path.insert(0, str(ROOT / "v2" / "tests"))
from test_stage2_delete import assemble_and_run, base_config  # noqa: E402


def main() -> int:
    run = assemble_and_run(base_config())
    engine = run["engine"]
    print("bodies:", sorted(engine.bodies))
    for bid in sorted(engine.bodies):
        print(f"  {bid:<20} {engine.counters.get(bid)}")
    print("deliveries:", len(engine.deliveries))
    print("edges:", sorted({(d["from"], d["stream"]) for d in engine.deliveries}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
