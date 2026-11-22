"""真实回测命令行入口：通达信本地日线 + 双均线，结果写 JSON。

工作台以独立子进程调用本入口，避免回测计算与 HTTP 服务/引擎线程争抢 GIL。
"""

from __future__ import annotations

import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backtest.runner import run_real_backtest
from config.real_graph import DEFAULT_END, DEFAULT_START


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="真实行情双均线回测")
    parser.add_argument("--tdx-dir", default=None)
    parser.add_argument("--symbols", default="", help="逗号分隔标的列表")
    parser.add_argument("--start", default=DEFAULT_START)
    parser.add_argument("--end", default=DEFAULT_END)
    parser.add_argument("--fast", type=int, default=5)
    parser.add_argument("--slow", type=int, default=20)
    parser.add_argument("--min-spread", type=float, default=0.0)
    parser.add_argument("--notional", type=float, default=1000000.0)
    parser.add_argument("--cash", type=float, default=1000000.0)
    parser.add_argument("--save", required=True)
    args = parser.parse_args(argv)

    symbols = [item.strip() for item in args.symbols.split(",") if item.strip()] or None
    result = run_real_backtest(
        tdx_dir=args.tdx_dir,
        symbols=symbols,
        start=args.start,
        end=args.end,
        fast=args.fast,
        slow=args.slow,
        min_spread=args.min_spread,
        notional=args.notional,
        cash=args.cash,
        save_path=args.save,
    )
    print(
        json.dumps(
            {
                "status": "ok",
                "digest": result.get("digest"),
                "metrics": result.get("metrics"),
                "fills": result.get("fills"),
                "path": args.save,
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
