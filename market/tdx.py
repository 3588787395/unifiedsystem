"""通达信本地日线（vipdoc/<market>/lday/*.day）读取器。

.day 每条记录 32 字节：date/open/high/low/close 为 uint32（价格 ×100），
amount 为 float32（元），volume 为 uint32（股），末尾 uint32 保留。

本模块只读本地文件，不联网、不生成数据。
"""

from __future__ import annotations

import os
import struct

RECORD = struct.Struct("<IIIIIfII")
MARKETS = ("sh", "sz", "bj")
SUFFIX_TO_MARKET = {"SH": "sh", "SZ": "sz", "BJ": "bj"}


def normalize_symbol(symbol: str) -> tuple[str, str]:
    """把 600000.SH / sh600000 统一为 (market, 六位代码)。"""
    text = str(symbol or "").strip().lower()
    if not text:
        raise ValueError("标的不能为空")
    if "." in text:
        code, _, suffix = text.partition(".")
        market = SUFFIX_TO_MARKET.get(suffix.upper())
        if market is None:
            raise ValueError("未知市场后缀: %s" % symbol)
        return market, code
    for market in MARKETS:
        if text.startswith(market) and len(text) > 2:
            return market, text[2:]
    raise ValueError("标的需要形如 600000.SH 或 sh600000: %s" % symbol)


def display_symbol(symbol: str) -> str:
    """返回 600000.SH 形式，供事件 subject 与卡片使用。"""
    market, code = normalize_symbol(symbol)
    return "%s.%s" % (code, market.upper())


def day_file_path(tdx_dir: str, symbol: str) -> str:
    market, code = normalize_symbol(symbol)
    return os.path.join(str(tdx_dir), market, "lday", "%s%s.day" % (market, code))


def _date_text(value: int) -> str:
    text = "%08d" % int(value)
    return "%s-%s-%s" % (text[0:4], text[4:6], text[6:8])


def available_symbols(tdx_dir: str) -> list[str]:
    """列出本地已有日线文件的标的（600000.SH 形式），按交易所+代码排序。"""
    out: list[str] = []
    for market in MARKETS:
        folder = os.path.join(str(tdx_dir), market, "lday")
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if not name.endswith(".day") or len(name) <= 6:
                continue
            code = name[2:-4]
            out.append("%s.%s" % (code, market.upper()))
    return out


def read_day_file(path: str) -> list[dict]:
    """读取单个 .day 文件，返回按日期升序的日线记录。"""
    with open(path, "rb") as handle:
        data = handle.read()
    if len(data) % RECORD.size != 0:
        raise ValueError("日线文件长度不是 32 的整数倍: %s" % path)
    bars: list[dict] = []
    for offset in range(0, len(data), RECORD.size):
        day, open_, high, low, close, amount, volume, _ = RECORD.unpack(
            data[offset:offset + RECORD.size]
        )
        if day <= 0:
            continue
        bars.append(
            {
                "date": _date_text(day),
                "open": round(open_ / 100.0, 4),
                "high": round(high / 100.0, 4),
                "low": round(low / 100.0, 4),
                "close": round(close / 100.0, 4),
                "amount": round(float(amount), 2),
                "volume": int(volume),
            }
        )
    bars.sort(key=lambda row: row["date"])
    return bars


def load_tdx_bars(tdx_dir: str, symbols, start=None, end=None) -> dict:
    """加载多标的日线并按交易日分组。

    返回 ``rows``（含 id/date/index）与 ``meta``（来源、实际区间、缺失标的、条数）。
    区间按 ``YYYY-MM-DD`` 闭区间过滤；缺失文件不静默跳过，记入 meta。
    """
    wanted = [display_symbol(item) for item in symbols]
    rows: list[dict] = []
    missing: list[str] = []
    per_symbol: dict[str, int] = {}
    for symbol in wanted:
        path = day_file_path(tdx_dir, symbol)
        if not os.path.isfile(path):
            missing.append(symbol)
            continue
        bars = read_day_file(path)
        kept = 0
        for bar in bars:
            if start and bar["date"] < str(start):
                continue
            if end and bar["date"] > str(end):
                continue
            row = dict(bar)
            row["symbol"] = symbol
            row["id"] = symbol
            rows.append(row)
            kept += 1
        per_symbol[symbol] = kept
    rows.sort(key=lambda row: (row["date"], row["symbol"]))
    dates: list[str] = []
    seen: dict[str, int] = {}
    for row in rows:
        date = row["date"]
        if date not in seen:
            seen[date] = len(dates) + 1
            dates.append(date)
        row["index"] = seen[date]
    return {
        "rows": rows,
        "meta": {
            "source": "tdx",
            "label": "通达信本地日线",
            "tdx_dir": os.path.abspath(str(tdx_dir)),
            "symbols": wanted,
            "missing": missing,
            "start": dates[0] if dates else "",
            "end": dates[-1] if dates else "",
            "days": len(dates),
            "bars": len(rows),
            "per_symbol": per_symbol,
            "requested_start": str(start or ""),
            "requested_end": str(end or ""),
        },
    }
