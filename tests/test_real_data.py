"""真实行情链路测试：通达信日线解析、双均线信号、端到端回测与 CSV 导入。"""

from __future__ import annotations

import csv
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backtest.runner import run_backtest, run_real_backtest
from bodies.business import DualMaSignalBody, load_bar_file
from config.real_graph import DEFAULT_SYMBOLS, build_real_dsl, default_tdx_dir
from engine.envelope import new_event
from market.tdx import RECORD, load_tdx_bars, read_day_file

TDX_DIR = default_tdx_dir()
TDX_OK = os.path.isdir(TDX_DIR)

START = "2026-01-05"
END = "2026-10-30"


def _bar_event(symbol, close, index):
    return new_event(
        "Evt",
        "market.bar.clean",
        symbol,
        {"id": symbol, "close": close, "date": "2026-01-%02d" % (index + 1), "index": index},
        {"body": "clean.bar_validator"},
        ts=float(index),
    )


class TestTdxFileFormat(unittest.TestCase):
    """通达信 .day 记录解析（32 字节、价格 /100、乱序行按日期排序）。"""

    def test_day_file_roundtrip(self):
        # 字段顺序 date/open/high/low/close(×100 整数)、amount(float)、volume、保留
        records = [
            (20260105, 1020, 1060, 1010, 1050, 123456.0, 120000, 0),
            (20260106, 1050, 1090, 1040, 1080, 234567.0, 150000, 0),
            (20260107, 1080, 1100, 1030, 1040, 345678.0, 90000, 0),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "600000.day"
            # 故意倒序写入，解析层必须按日期升序输出
            with open(path, "wb") as handle:
                for record in reversed(records):
                    handle.write(RECORD.pack(*record))
            bars = read_day_file(path)
        self.assertEqual(["2026-01-05", "2026-01-06", "2026-01-07"],
                         [bar["date"] for bar in bars])
        self.assertAlmostEqual(10.50, bars[0]["close"])
        self.assertEqual(120000, bars[0]["volume"])
        self.assertEqual(123456.0, bars[0]["amount"])


@unittest.skipUnless(TDX_OK, "本地通达信 vipdoc 目录不可用: %s" % TDX_DIR)
class TestTdxLoader(unittest.TestCase):
    """真实通达信日线加载：来源、区间、缺失与逐标的条数必须一致。"""

    def test_meta_and_ranges(self):
        probe = load_tdx_bars(TDX_DIR, DEFAULT_SYMBOLS, START, END)
        meta = probe["meta"]
        self.assertEqual("tdx", meta["source"])
        self.assertEqual("通达信本地日线", meta["label"])
        self.assertEqual(START, meta["requested_start"])
        self.assertEqual(END, meta["requested_end"])
        self.assertEqual([], meta["missing"])
        self.assertGreaterEqual(meta["days"], 150)
        self.assertEqual(meta["days"] * len(DEFAULT_SYMBOLS), len(probe["rows"]))
        for symbol in DEFAULT_SYMBOLS:
            count = sum(1 for row in probe["rows"] if row["id"] == symbol)
            self.assertGreater(meta["per_symbol"][symbol], 0, symbol)
            self.assertEqual(meta["per_symbol"][symbol], count)
        self.assertTrue(all(START <= row["date"] <= END for row in probe["rows"]))

    def test_tdx_dir_missing_symbol_reported(self):
        # 699999.SH 不在沪深任何代码段，本地必然没有对应日线文件
        probe = load_tdx_bars(TDX_DIR, ["699999.SH"], START, END)
        self.assertEqual(["699999.SH"], probe["meta"]["missing"])
        self.assertEqual(0, probe["meta"]["days"])
        self.assertEqual([], probe["rows"])


class TestDualMaSignal(unittest.TestCase):
    """双均线算子：金叉提交候选、死叉整仓离场，参数可配置。"""

    def test_golden_then_death_cross(self):
        body = DualMaSignalBody(fast=5, slow=20)
        prices = [100.0] * 24 + [101.0, 102.0, 103.0, 104.0, 105.0, 106.0]
        prices += [103.0, 100.0, 97.0, 94.0, 91.0, 88.0, 85.0, 82.0]
        state = body.state
        ops = []
        for index, close in enumerate(prices):
            state, out = body.fn(state, [_bar_event("600000.SH", close, index)])
            for item in out:
                ops.append(dict(item.payload))
        submits = [item for item in ops if item.get("op") == "submit"]
        expires = [item for item in ops if item.get("op") == "expire"]
        self.assertEqual(1, len(submits), ops)
        self.assertEqual(1, len(expires), ops)
        self.assertEqual("dual_ma", submits[0]["record"]["strategy"])
        self.assertAlmostEqual(prices[24], submits[0]["price"])
        self.assertEqual("death_cross", expires[0]["record"]["reason"])
        self.assertEqual(body.fast, submits[0]["record"]["fast"])
        self.assertEqual(body.slow, submits[0]["record"]["slow"])

    def test_configured_parameters_change_warmup(self):
        body = DualMaSignalBody(fast=3, slow=8)
        self.assertEqual(3, body.fast)
        self.assertEqual(8, body.slow)
        state = body.state
        emitted = 0
        prices = [100.0] * 9 + [101.0, 102.0, 103.0, 104.0]
        for index, close in enumerate(prices):
            state, out = body.fn(state, [_bar_event("000001.SZ", close, index)])
            emitted += len(out)
        self.assertGreaterEqual(emitted, 1)


class TestRealBacktest(unittest.TestCase):
    """真实标的端到端：行情→清洗→因子→信号→委托/成交→持仓与净值。"""

    @unittest.skipUnless(TDX_OK, "本地通达信 vipdoc 目录不可用: %s" % TDX_DIR)
    def test_end_to_end_metrics(self):
        # 用 3 个真实标的、半年区间，兼顾可核对性与测试时长
        symbols = DEFAULT_SYMBOLS[:3]
        result = run_real_backtest(
            tdx_dir=TDX_DIR,
            symbols=symbols,
            start=START,
            end="2026-06-30",
        )
        data_source = result["data_source"]
        metrics = result["metrics"]
        positions = result["positions"]
        self.assertEqual("tdx", data_source["source"])
        self.assertEqual(START, data_source["requested_start"])
        self.assertLessEqual(data_source["end"], "2026-06-30")
        self.assertEqual(0, len(data_source["missing"]))
        self.assertEqual(
            data_source["days"] * len(symbols), data_source["bars"],
            "应逐日逐标的回放，不得少于或多于真实条数",
        )
        self.assertGreater(result["fills"], 0, "真实行情必须产生成交")
        days = result["trading_days"]
        # 每日帧数 + 收尾一天结算帧：最后一天的 session 在收尾帧发布
        self.assertEqual(days * result["frames_per_day"] + result["frames_per_day"],
                         result["iterations"])
        self.assertEqual("2026-06-30", data_source["end"], "区间末日必须计入回测")
        # 双均线慢线 20，需 slow+1 根 bar 形成首个完整窗口，净值曲线按日收盘采样
        self.assertEqual(days - 21, len(result["equity_curve"]))
        self.assertEqual(len(result["equity_curve"]), len(result["equity_dates"]))
        self.assertEqual(metrics["points"], len(result["equity_curve"]))
        self.assertAlmostEqual(positions["equity"], metrics["equity"], places=4)
        first = 1000000.0
        # 净值保留 6 位、收益率保留 6 位，两者互推允许分位内误差
        self.assertAlmostEqual(metrics["equity"], first * (1.0 + metrics["net_return"]),
                               delta=1.0)
        self.assertLess(metrics["max_drawdown"], 0.0)
        self.assertGreaterEqual(metrics["max_drawdown"], -1.0)
        self.assertEqual(64, len(result["digest"]))

    def test_csv_pipeline(self):
        """离线 CSV 导入分支：来源标注为 csv，并回放出真实行数。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bars.csv"
            with open(path, "w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["symbol", "date", "index", "open", "high", "low", "close", "volume"])
                for index, day in enumerate(("2026-03-02", "2026-03-03")):
                    for symbol, base in (("AAA.SH", 10.0), ("BBB.SZ", 20.0)):
                        close = base + index
                        writer.writerow([symbol, day, index, close, close + 0.5,
                                         close - 0.5, close, 1000])
            rows, kind = load_bar_file(path)
            self.assertEqual("csv", kind)
            self.assertEqual(4, len(rows))
            self.assertEqual("AAA.SH", rows[0]["id"])
            self.assertEqual(1, rows[2]["index"])
            self.assertEqual("2026-03-03", rows[2]["date"])

            dsl = build_real_dsl(csv_path=str(path), day_interval=24.0)
            summary = run_backtest(
                dsl=dsl, csv_path=str(path), iterations=60, clock_span=80.0
            )
        self.assertEqual("csv", summary["data_source"]["source"])
        self.assertEqual("CSV 行情文件", summary["data_source"]["label"])
        self.assertEqual(4, summary["data_source"]["bars"])
        self.assertEqual(2, summary["data_source"]["days"])


if __name__ == "__main__":
    unittest.main()
