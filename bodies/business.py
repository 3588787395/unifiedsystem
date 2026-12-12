"""业务统一体：行情 → 清洗 → 因子 → 信号 → 组合 → 风控 → 订单 → 执行 → 持仓 → 绩效。

所有 state 更新都是纯函数；事件载荷只含 JSON 可序列化字段；Bar 由
sha256(seed:index:symbol) 确定性生成，不使用墙钟与随机数。
"""

from __future__ import annotations

import copy
import csv
import hashlib
import json
import math
import time
from collections import deque

from engine.body import Body
from engine.envelope import new_event
from formulas import family_a, family_b, family_c, family_d
from market.tdx import load_tdx_bars

# 业务图的四个标的
SYMBOLS = ("600000.SH", "000001.SZ", "600519.SH", "000858.SZ")

# 行情价格区间
PRICE_MIN = 12.0
PRICE_SPAN = 158.0


def _round(value, digits=6) -> float:
    """统一小数位，保证快照字节稳定可读。"""
    return round(float(value), int(digits))


def _audit_record(ring, chain, node, action, kind, rule, entity_id, body_id, event_id, ts, detail):
    """追加一条审计记录：节点序/动作/规则/实体/body_id/事件 id/时间戳（事件级可审计）。"""
    ring.append(
        {
            "chain": int(chain),
            "node": int(node),
            "action": str(action),
            "kind": str(kind),
            "rule": str(rule),
            "entity_id": str(entity_id),
            "body_id": str(body_id),
            "event_id": str(event_id),
            "ts": float(ts),
            "detail": dict(detail),
        }
    )


def _hash_bytes(seed, index, symbol) -> bytes:
    """确定性哈希：同一 (seed,index,symbol) 永远得到同一字节序列。"""
    text = "%s:%s:%s" % (seed, index, symbol)
    return hashlib.sha256(text.encode("utf-8")).digest()


def bar_payload(seed, index, symbol) -> dict:
    """按 (seed,index,symbol) 生成一根确定性 Bar。"""
    digest = _hash_bytes(seed, index, symbol)
    base = PRICE_MIN + (digest[0] * 256 + digest[1]) % int(PRICE_SPAN * 100) / 100.0
    direction = 1.0 if digest[2] < 128 else -1.0
    move = 0.005 + digest[3] / 255.0 * 0.035
    close = base * (1.0 + direction * move)
    open_move = (digest[4] / 255.0 - 0.5) * 0.006
    open_price = close * (1.0 + open_move)
    wick = digest[5] / 255.0 * 0.008
    high = max(open_price, close) * (1.0 + wick)
    low = min(open_price, close) * (1.0 - wick)
    volume = 1000 + (digest[6] * 256 + digest[7]) % 9000
    return {
        "id": symbol,
        "open": _round(open_price),
        "high": _round(high),
        "low": _round(low),
        "close": _round(close),
        "volume": int(volume),
        "ts": 0.0,
        "index": int(index),
    }


def tick_payload(seed, index, symbol, seq, close) -> dict:
    """按 (seed,index,symbol,seq) 生成一笔确定性逐笔成交（F-DATA-1 Tick 通道）。"""
    digest = _hash_bytes(seed, "%s#tick%d" % (index, seq), symbol)
    delta = (digest[0] / 255.0 - 0.5) * 0.004
    price = float(close) * (1.0 + delta)
    volume = 10 + digest[1] % 90
    return {
        "id": symbol,
        "seq": int(seq),
        "price": _round(price),
        "volume": int(volume),
        "close": _round(float(close)),
        "ts": 0.0,
        "index": int(index),
    }


def book_payload(seed, index, symbol, close) -> dict:
    """按 (seed,index,symbol) 生成五档确定性盘口（F-DATA-1 OrderBook 通道）。"""
    bids, asks = [], []
    for level in range(5):
        bid_digest = _hash_bytes(seed, "%s#bid%d" % (index, level), symbol)
        ask_digest = _hash_bytes(seed, "%s#ask%d" % (index, level), symbol)
        bids.append(
            [
                _round(
                    float(close)
                    * (1.0 - 0.0002 * (level + 1) - bid_digest[0] / 255.0 * 0.0001)
                ),
                100 + bid_digest[1] % 900,
            ]
        )
        asks.append(
            [
                _round(
                    float(close)
                    * (1.0 + 0.0002 * (level + 1) + ask_digest[0] / 255.0 * 0.0001)
                ),
                100 + ask_digest[1] % 900,
            ]
        )
    return {
        "id": symbol,
        "bids": bids,
        "asks": asks,
        "close": _round(float(close)),
        "ts": 0.0,
        "index": int(index),
    }


def load_csv_bars(path) -> list[dict]:
    """读取行情 CSV：必填列 symbol/open/high/low/close/volume，可选 index（交易日序号）。

    行序即回放顺序；数值非法直接抛 ValueError，不做静默修补。
    """
    rows: list[dict] = []
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = {str(name or "").strip().lower() for name in (reader.fieldnames or [])}
        required = {"symbol", "open", "high", "low", "close", "volume"}
        missing = sorted(required - fields)
        if missing:
            raise ValueError("行情 CSV 缺少列: %s" % ",".join(missing))
        for raw in reader:
            symbol = str(raw.get("symbol") or "").strip()
            if not symbol:
                continue
            row = {
                "id": symbol,
                "open": _round(raw.get("open")),
                "high": _round(raw.get("high")),
                "low": _round(raw.get("low")),
                "close": _round(raw.get("close")),
                "volume": int(float(raw.get("volume"))),
            }
            if raw.get("index") not in (None, ""):
                row["index"] = int(float(raw.get("index")))
            if raw.get("date") not in (None, ""):
                row["date"] = str(raw.get("date")).strip()[:10]
            rows.append(row)
    return rows


def _normalize_row(raw) -> dict | None:
    """把 CSV/Parquet 的一行归一为 Bar 字段；缺 symbol 的行跳过。"""
    symbol = str(raw.get("symbol") or raw.get("id") or "").strip()
    if not symbol:
        return None
    row = {
        "id": symbol,
        "open": _round(raw.get("open")),
        "high": _round(raw.get("high")),
        "low": _round(raw.get("low")),
        "close": _round(raw.get("close")),
        "volume": int(float(raw.get("volume") or 0)),
    }
    if raw.get("index") not in (None, ""):
        row["index"] = int(float(raw.get("index")))
    if raw.get("date") not in (None, ""):
        row["date"] = str(raw.get("date")).strip()[:10]
    return row


def load_parquet_bars(path) -> list[dict]:
    """读取 Parquet 行情（需 pyarrow）；列约定与 CSV 一致。"""
    try:
        import pyarrow.parquet as pq
    except ImportError as exc:  # pragma: no cover - 环境缺依赖时给出明确原因
        raise ValueError("读取 Parquet 需要 pyarrow: %s" % exc) from None
    table = pq.read_table(str(path))
    fields = {str(name).strip().lower() for name in table.column_names}
    required = {"open", "high", "low", "close", "volume"}
    missing = sorted(required - fields)
    has_symbol = "symbol" in fields or "id" in fields
    if missing or not has_symbol:
        raise ValueError("行情 Parquet 缺少列: %s" % ",".join(missing + ([] if has_symbol else ["symbol"])))
    rows = []
    for raw in table.to_pylist():
        item = {str(k).strip().lower(): v for k, v in raw.items()}
        row = _normalize_row(item)
        if row is not None:
            rows.append(row)
    return rows


def load_bar_file(path) -> tuple[list[dict], str]:
    """按扩展名读取行情文件，返回 (行, 数据格式 csv|parquet)。"""
    suffix = str(path).lower().rsplit(".", 1)[-1]
    if suffix in ("parquet", "pq"):
        return load_parquet_bars(path), "parquet"
    return load_csv_bars(path), "csv"


def group_csv_bars(rows) -> list[list[dict]]:
    """把 CSV 行按交易日分组；无 index 列时每 len(SYMBOLS) 行一组。"""
    groups: list[list[dict]] = []
    seen: dict[int, int] = {}
    for position, row in enumerate(rows):
        if "index" in row:
            key = int(row["index"])
            if key not in seen:
                seen[key] = len(groups)
                groups.append([])
            groups[seen[key]].append(dict(row))
            continue
        batch = position // len(SYMBOLS)
        while len(groups) <= batch:
            groups.append([])
        groups[batch].append(dict(row))
    return groups


def _cross_section(values) -> tuple[list[float], float, float]:
    """横截面 z-score：返回 (标准化值, 均值, 标准差)；零方差时全部为 0。

    算术委托 formulas（§13.4.1 family_a.std / §13.4.3 family_c.cross_zscore），
    输出与原内联实现逐位一致：同一两遍均值、同一 ``math.sqrt``、同一 ``_round(…, 8)``。
    """
    if not values:
        return [], 0.0, 0.0
    mean_out = _round(sum(values) / len(values), 8)
    std = family_a.std(values)
    zs = family_c.cross_zscore(values)
    if std <= 1e-12:
        return zs, mean_out, 0.0
    return [_round(z, 8) for z in zs], mean_out, _round(std, 8)


class CalendarBody(Body):
    """交易日历：每个定时节拍发布一条 market.session。"""

    def __init__(self, body_id="clock.calendar", label="交易日历", interval=2.4):
        self.interval = float(interval)
        super().__init__(
            id=body_id,
            subscribe=["timer.ticks"],
            produce=["market.session"],
            state={"ticks": 0, "sessions": 0, "last_ts": 0.0},
            fn=self._run,
            label=label,
            filters={"timer.ticks": {"subject": [str(body_id)]}},
        )
        self.out_kinds = ["market.session"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            new_state["ticks"] = int(new_state.get("ticks", 0)) + 1
            sessions = int(new_state.get("sessions", 0)) + 1
            new_state["sessions"] = sessions
            new_state["last_ts"] = float(event.ts)
            out.append(
                new_event(
                    "Evt",
                    "market.session",
                    "CN",
                    {"open": True, "index": sessions, "ts": float(event.ts)},
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def timer_registrations(self) -> list[dict]:
        """一个交易日节拍；end_time None 表示无限。"""
        return [
            {
                "body_id": self.id,
                "kind": "market_tick",
                "interval": self.interval,
                "end_time": None,
            }
        ]

    def stats(self) -> dict:
        return {
            "ticks": int(self.state.get("ticks", 0)),
            "sessions": int(self.state.get("sessions", 0)),
            "last_ts": _round(self.state.get("last_ts", 0.0)),
        }


class ClockSourceBody(Body):
    """时钟算子形态（F-CLK-1/F-CLK-2）：时间源适配器的应用层算子形态。

    ``engine/time_source.py`` 的 BacktestClock/LiveClock 适配器原样保留；
    本统一体把同一语义暴露为图上的算子——backtest 模式 now = 事件时间
    （与 BacktestClock 一致，由外部显式推进），live 模式 now = 墙钟
    （与 LiveClock.now() 一致）。每拍产出一条 clock.time。
    """

    MODES = ("backtest", "live")

    def __init__(self, body_id="clock.source", label="时间源", mode="backtest",
                 interval=1.2):
        if mode not in self.MODES:
            raise ValueError("时钟模式必须是 backtest/live: %r" % (mode,))
        self.mode = str(mode)
        self.interval = float(interval)
        if self.interval <= 0:
            raise ValueError("时钟节拍必须为正: %r" % (interval,))
        super().__init__(
            id=body_id,
            subscribe=["timer.ticks"],
            produce=["clock.time"],
            state={"mode": self.mode, "ticks": 0, "last_now": 0.0},
            fn=self._run,
            label=label,
            filters={"timer.ticks": {"subject": [str(body_id)]}},
        )
        self.out_kinds = ["clock.time"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if self.mode == "live":
                now = time.time()
            else:
                now = float(event.ts)
            new_state["ticks"] = int(new_state.get("ticks", 0)) + 1
            new_state["last_now"] = _round(now)
            out.append(
                new_event(
                    "Evt",
                    "clock.time",
                    self.id,
                    {
                        "mode": self.mode,
                        "now": _round(now),
                        "tick": int(new_state["ticks"]),
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def timer_registrations(self) -> list[dict]:
        """时钟算子自己的节拍注册；与日历节拍相互独立。"""
        return [
            {
                "body_id": self.id,
                "kind": "clock_tick",
                "interval": self.interval,
                "end_time": None,
            }
        ]

    def stats(self) -> dict:
        return {
            "mode": str(self.state.get("mode", self.mode)),
            "ticks": int(self.state.get("ticks", 0)),
            "last_now": _round(self.state.get("last_now", 0.0)),
        }


class MarketSourceBody(Body):
    """行情源：通达信本地日线 / CSV 文件回放，或确定性合成 Bar（测试基线）。

    F-DATA-1：``channels`` 参数选择输出通道——"bar"（默认，行为不变）、
    "tick"（每标的每期两笔确定性逐笔）、"orderbook"（每标的每期五档
    确定性盘口）；连接状态机 connecting → connected（首个会话）→
    disconnected（真实历史回放到末端）。
    """

    CHANNELS = ("bar", "tick", "orderbook")

    def __init__(self, body_id="data.market_source", label="行情源", seed=7,
                 csv_path=None, csv_bars=None, tdx_dir=None, symbols=None,
                 start=None, end=None, loop_groups=None, channels=None):
        if channels is None:
            channels = ("bar",)
        else:
            channels = tuple(channels)
        unknown = [name for name in channels if name not in self.CHANNELS]
        if unknown or not channels:
            raise ValueError(
                "行情通道必须是 bar/tick/orderbook 的非空子集: %r" % (channels,)
            )
        self.channels = channels
        self.seed = int(seed)
        self.meta = {}
        if tdx_dir:
            data = load_tdx_bars(tdx_dir, symbols or SYMBOLS, start, end)
            meta = dict(data["meta"])
            if meta["missing"]:
                raise ValueError(
                    "通达信缺少日线文件: %s（目录 %s）"
                    % (",".join(meta["missing"]), meta["tdx_dir"])
                )
            if not data["rows"]:
                raise ValueError("通达信区间无行情: %s..%s" % (start, end))
            rows = data["rows"]
            self.csv_groups = group_csv_bars(rows)
            source = "tdx"
            # 真实历史默认回放到区间末端即停止，不循环重放
            self.loop_groups = False if loop_groups is None else bool(loop_groups)
            self.meta = meta
        else:
            file_kind = "csv"
            if csv_bars is not None:
                rows = list(csv_bars)
            elif csv_path:
                rows, file_kind = load_bar_file(csv_path)
            else:
                rows = []
            self.csv_groups = group_csv_bars(rows) if rows else []
            source = file_kind if self.csv_groups else "synthetic"
            self.loop_groups = True if loop_groups is None else bool(loop_groups)
            if self.csv_groups:
                dates = sorted(
                    str(row.get("date") or "") for row in rows if row.get("date")
                )
                symbols_seen = sorted({str(row.get("id") or "") for row in rows})
                self.meta = {
                    "source": file_kind,
                    "label": "Parquet 行情文件" if file_kind == "parquet" else "CSV 行情文件",
                    "csv_path": str(csv_path or ""),
                    "symbols": symbols_seen,
                    "missing": [],
                    "start": dates[0] if dates else "",
                    "end": dates[-1] if dates else "",
                    "days": len(self.csv_groups),
                    "bars": len(rows),
                    "requested_start": str(start or ""),
                    "requested_end": str(end or ""),
                }
        produce = ["market.bar"]
        if "tick" in channels:
            produce.append("market.tick")
        if "orderbook" in channels:
            produce.append("order.book")
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=produce,
            state={"seed": self.seed, "source": source, "index": 0, "bars": 0,
                   "exhausted": False, "connection": "connecting",
                   "ticks": 0, "books": 0},
            fn=self._run,
            label=label,
        )
        self.out_kinds = list(produce)

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        seed = int(new_state.get("seed", self.seed))
        groups = self.csv_groups
        out = []
        for event in events:
            new_state["connection"] = "connected"
            payload = event.payload or {}
            index = int(payload.get("index", new_state.get("index", 0) + 1))
            if groups and not self.loop_groups and index > len(groups):
                # 真实历史到末端即停：索引钉在最后一日，不再产出重复行情
                new_state["index"] = len(groups)
                new_state["exhausted"] = True
                new_state["connection"] = "disconnected"
                continue
            new_state["index"] = index
            if groups:
                if 1 <= index <= len(groups):
                    group = groups[index - 1]
                elif self.loop_groups:
                    group = groups[(index - 1) % len(groups)] if index > 0 else groups[0]
                else:
                    group = []
                    new_state["exhausted"] = True
                    new_state["connection"] = "disconnected"
                bars = [dict(row) for row in group]
                for bar in bars:
                    bar["ts"] = float(event.ts)
                    bar["index"] = index
            else:
                bars = []
                for symbol in SYMBOLS:
                    bar = bar_payload(seed, index, symbol)
                    bar["ts"] = float(event.ts)
                    bars.append(bar)
            for bar in bars:
                entity_id = str(bar.get("id") or "")
                out.append(
                    new_event(
                        "Evt",
                        "market.bar",
                        entity_id,
                        bar,
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
                close = float(bar.get("close", 0.0) or 0.0)
                if "tick" in self.channels:
                    for seq in (0, 1):
                        tick = tick_payload(seed, index, entity_id, seq, close)
                        tick["ts"] = float(event.ts)
                        out.append(
                            new_event(
                                "Evt",
                                "market.tick",
                                entity_id,
                                tick,
                                {"body": self.id},
                                ts=float(event.ts),
                            )
                        )
                        new_state["ticks"] = int(new_state.get("ticks", 0)) + 1
                if "orderbook" in self.channels:
                    book = book_payload(seed, index, entity_id, close)
                    book["ts"] = float(event.ts)
                    out.append(
                        new_event(
                            "Evt",
                            "order.book",
                            entity_id,
                            book,
                            {"body": self.id},
                            ts=float(event.ts),
                        )
                    )
                    new_state["books"] = int(new_state.get("books", 0)) + 1
            new_state["bars"] = int(new_state.get("bars", 0)) + len(bars)
        return new_state, out

    def stats(self) -> dict:
        meta = self.meta or {}
        universe = meta.get("symbols") or list(SYMBOLS)
        out = {
            "source": str(self.state.get("source", "synthetic")),
            "label": str(meta.get("label") or "确定性合成行情（测试基线）"),
            "start": str(meta.get("start") or ""),
            "end": str(meta.get("end") or ""),
            "requested_start": str(meta.get("requested_start") or ""),
            "requested_end": str(meta.get("requested_end") or ""),
            "days": int(meta.get("days", len(self.csv_groups))),
            "symbols": list(universe),
            "bars": int(self.state.get("bars", 0)),
            "total_bars": int(meta.get("bars", 0)),
            "index": int(self.state.get("index", 0)),
            "exhausted": bool(self.state.get("exhausted", False)),
            "missing": list(meta.get("missing") or []),
            "connection": str(self.state.get("connection", "connecting")),
            "channels": list(self.channels),
            "ticks": int(self.state.get("ticks", 0)),
            "books": int(self.state.get("books", 0)),
        }
        if meta.get("tdx_dir"):
            out["tdx_dir"] = str(meta.get("tdx_dir"))
        if meta.get("csv_path"):
            out["csv_path"] = str(meta.get("csv_path"))
        return out


class BarRouterBody(Body):
    """行情路由：按标的字符和取模计算分区，其余字段原样保留。"""

    def __init__(self, body_id="data.bar_router", label="行情路由"):
        super().__init__(
            id=body_id,
            subscribe=["market.bar"],
            produce=["market.bar.routed"],
            state={"routed": 0, "partitions": {"0": 0, "1": 0, "2": 0}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.routed"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        counts = dict(new_state.get("partitions") or {})
        out = []
        for event in events:
            payload = dict(event.payload or {})
            entity_id = str(payload.get("id") or event.subject)
            partition = sum(ord(ch) for ch in entity_id) % 3
            payload["partition"] = partition
            key = str(partition)
            counts[key] = int(counts.get(key, 0)) + 1
            new_state["routed"] = int(new_state.get("routed", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "market.bar.routed",
                    entity_id,
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["partitions"] = counts
        return new_state, out

    def stats(self) -> dict:
        return {
            "routed": int(self.state.get("routed", 0)),
            "partitions": dict(self.state.get("partitions") or {}),
        }


class TimeAlignerBody(Body):
    """多源时间统一对齐（F-CLEAN-1）：同一时间键的 Bar 去重合并、定序成批放行。

    对齐键取 Bar 的 date（缺失时回退事件时间戳）；同键内后到的同名标的
    视为更新源的覆盖（多源收敛，最新胜出）。放行语义：本批到达的多源
    Bar 合并完成后即时统一放行（同帧、零滞后，保持既有链路结算时序），
    输出按时间键升序、键内按标的排序，并打 align_key/align_batch/
    align_width 对齐标注，供下游识别批次结构。
    """

    def __init__(self, body_id="clean.time_aligner", label="多源时间对齐"):
        super().__init__(
            id=body_id,
            subscribe=["market.bar.routed"],
            produce=["market.bar.aligned"],
            state={
                "buffered": {},
                "batches": 0,
                "aligned": 0,
                "last_key": None,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.aligned"]

    @staticmethod
    def _align_key(payload, event):
        key = str(payload.get("date") or "").strip()
        if key:
            return "date:" + key
        return "ts:%.6f" % float(event.ts)

    def _flush(self, slot, key, batch_index, out):
        width = len(slot)
        for symbol in sorted(slot):
            item = slot[symbol]
            payload = dict(item["payload"])
            payload["align_key"] = key
            payload["align_batch"] = batch_index
            payload["align_width"] = width
            out.append(
                new_event(
                    "Evt",
                    "market.bar.aligned",
                    symbol,
                    payload,
                    {"body": self.id},
                    ts=float(item["ts"]),
                )
            )

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        buffered = new_state.setdefault("buffered", {})
        batches = int(new_state.get("batches", 0))
        aligned = int(new_state.get("aligned", 0))
        last_key = new_state.get("last_key")
        out = []
        for event in events:
            payload = dict(event.payload or {})
            entity_id = str(payload.get("id") or event.subject)
            key = self._align_key(payload, event)
            slot = buffered.setdefault(key, {})
            slot[entity_id] = {"payload": payload, "ts": float(event.ts)}
            last_key = key
        for key in sorted(buffered):
            slot = buffered.pop(key)
            self._flush(slot, key, batches, out)
            batches += 1
            aligned += len(slot)
        new_state["batches"] = batches
        new_state["aligned"] = aligned
        new_state["last_key"] = last_key
        new_state["buffered"] = buffered
        return new_state, out

    def stats(self) -> dict:
        buffered = self.state.get("buffered") or {}
        pending = sum(len(slot) for slot in buffered.values())
        return {
            "buffered": int(pending),
            "batches": int(self.state.get("batches", 0)),
            "aligned": int(self.state.get("aligned", 0)),
            "last_key": self.state.get("last_key"),
        }


class BarValidatorBody(Body):
    """Bar 校验：价格与成交量非法则丢弃并计数，合法 Bar 原样转发。"""

    def __init__(self, body_id="clean.bar_validator", label="Bar 校验"):
        super().__init__(
            id=body_id,
            subscribe=["market.bar.routed"],
            produce=["market.bar.clean"],
            state={"checked": 0, "valid": 0, "dropped": 0},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.clean"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            new_state["checked"] = int(new_state.get("checked", 0)) + 1
            payload = dict(event.payload or {})
            try:
                high = float(payload.get("high", 0.0))
                low = float(payload.get("low", 0.0))
                close = float(payload.get("close", 0.0))
                volume = float(payload.get("volume", 0.0))
            except (TypeError, ValueError):
                new_state["dropped"] = int(new_state.get("dropped", 0)) + 1
                continue
            if high < low or high <= 0.0 or low <= 0.0 or close <= 0.0 or volume <= 0.0:
                new_state["dropped"] = int(new_state.get("dropped", 0)) + 1
                continue
            new_state["valid"] = int(new_state.get("valid", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "market.bar.clean",
                    str(payload.get("id") or event.subject),
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "checked": int(self.state.get("checked", 0)),
            "valid": int(self.state.get("valid", 0)),
            "dropped": int(self.state.get("dropped", 0)),
        }


class MissingValueHandlerBody(Body):
    """缺失值处理（F-CLEAN-2）：填充或显式标记，缺失值不静默忽略。

    策略 strategy 四选一：
    - "ffill"  前值填充（该标的该字段上一有效值；无历史降级标记）
    - "mean"   窗口均值填充（最近 window 个有效值；样本不足降级 ffill）
    - "interp" 缓冲待补：等该标的下一个该字段有效值，取前后中点插值
               （跨批缓冲，pending 超过 max_pending 降级标记放行）
    - "mark"   不填充，payload["missing"] 显式标记缺失字段
    填充过的字段记入 payload["filled"]；有效值才进历史（填充值不污染统计）。
    date 缺失默认不参与检查（TimeAligner 对齐键已按事件时间兜底）；
    strict_date=True 时 date 缺失同样显式标记。
    """

    STRATEGIES = ("ffill", "mean", "interp", "mark")
    NUMERIC_FIELDS = ("open", "high", "low", "close", "volume")

    def __init__(self, body_id="clean.missing_value", label="缺失值处理",
                 strategy="ffill", fields=None, window=20, max_pending=8,
                 strict_date=False):
        if strategy not in self.STRATEGIES:
            raise ValueError("填充策略必须是 ffill/mean/interp/mark: %r" % (strategy,))
        self.strategy = str(strategy)
        self.fields = tuple(fields) if fields else self.NUMERIC_FIELDS
        if not self.fields:
            raise ValueError("缺失值字段列表不能为空")
        self.window = int(window)
        if self.window < 2:
            raise ValueError("均值窗口至少为 2: %r" % (window,))
        self.max_pending = int(max_pending)
        if self.max_pending < 1:
            raise ValueError("interp 缓冲上限至少为 1: %r" % (max_pending,))
        self.strict_date = bool(strict_date)
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned"],
            produce=["market.bar.filled"],
            state={
                "strategy": self.strategy,
                "fields": list(self.fields),
                "window": self.window,
                "max_pending": self.max_pending,
                "strict_date": self.strict_date,
                "history": {},
                "pending": {},
                "passed": 0,
                "filled": 0,
                "marked": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.filled"]

    def _field_value(self, payload, field):
        """字段解析：None/空/非数值/NaN → None（缺失）。"""
        if field not in payload:
            return None
        try:
            value = float(payload[field])
        except (TypeError, ValueError):
            return None
        if value != value:  # NaN
            return None
        return value

    def _history(self, state, symbol, field):
        return list((state["history"].get(symbol) or {}).get(field) or [])

    def _record(self, state, symbol, field, value):
        series = state["history"].setdefault(symbol, {}).setdefault(field, [])
        series.append(_round(value))
        if len(series) > self.window:
            del series[: len(series) - self.window]

    def _fill_value(self, state, symbol, field):
        """按策略尝试填充：返回 (值, 方式) 或 (None, "mark")。"""
        if self.strategy == "mark":
            return None, "mark"
        series = self._history(state, symbol, field)
        if self.strategy == "mean":
            if len(series) >= 2:
                return _round(sum(series) / len(series)), "mean"
            # 样本不足两成对均值：降级前值
        if series:
            return series[-1], "ffill"
        return None, "mark"

    def _emit(self, state, payload, subject, ts, out):
        state["passed"] = int(state.get("passed", 0)) + 1
        out.append(
            new_event(
                "Evt",
                "market.bar.filled",
                subject,
                payload,
                {"body": self.id},
                ts=ts,
            )
        )

    def _flush_interp(self, state, symbol, out):
        """interp 超上限的 pending 降级为标记放行（FIFO）。"""
        queue = state["pending"].get(symbol) or []
        while len(queue) > self.max_pending:
            item = queue.pop(0)
            payload = dict(item["payload"])
            missing = sorted(set(item["missing"]) - set(payload.get("filled") or []))
            if missing:
                payload["missing"] = missing
                state["marked"] = int(state.get("marked", 0)) + 1
            self._emit(state, payload, item["subject"], item["ts"], out)
        if queue:
            state["pending"][symbol] = queue
        else:
            state["pending"].pop(symbol, None)

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            subject = str(payload.get("id") or event.subject)
            ts = float(event.ts)
            missing = []
            for field in self.fields:
                value = self._field_value(payload, field)
                if value is None:
                    missing.append(field)
                else:
                    self._record(new_state, subject, field, value)
            if self.strict_date and not str(payload.get("date") or "").strip():
                # strict 模式：date 缺失显式标记（默认由 TimeAligner 对齐键兜底）
                missing.append("date")
            if missing and self.strategy != "interp":
                filled = []
                for field in sorted(set(missing)):
                    value, _way = self._fill_value(new_state, subject, field)
                    if value is None:
                        payload["missing"] = payload.get("missing") or []
                        if field not in payload["missing"]:
                            payload["missing"].append(field)
                    else:
                        payload[field] = value
                        filled.append(field)
                if filled:
                    payload["filled"] = filled
                    new_state["filled"] = int(new_state.get("filled", 0)) + 1
                if payload.get("missing"):
                    new_state["marked"] = int(new_state.get("marked", 0)) + 1
                self._emit(new_state, payload, subject, ts, out)
                continue
            if missing and self.strategy == "interp":
                prev = {field: (self._history(new_state, subject, field) or [None])[-1]
                        for field in sorted(set(missing))}
                queue = new_state["pending"].setdefault(subject, [])
                queue.append({"payload": payload, "subject": subject, "ts": ts,
                              "missing": sorted(set(missing)), "prev": prev})
                self._flush_interp(new_state, subject, out)
                continue
            # 完整事件：先尝试用自身有效值结算同标的 pending 插值
            self._settle_interp(new_state, subject, payload, out)
            self._emit(new_state, payload, subject, ts, out)
        return new_state, out

    def _settle_interp(self, state, symbol, next_payload, out):
        """同标的下一有效事件到达：对 pending 逐个前后中点插值放行。"""
        queue = state["pending"].get(symbol) or []
        if not queue:
            return
        for item in queue:
            payload = dict(item["payload"])
            filled = []
            still_missing = []
            for field in item["missing"]:
                nxt = self._field_value(next_payload, field)
                prev = item["prev"].get(field)
                if nxt is not None and prev is not None:
                    payload[field] = _round((prev + nxt) / 2.0)
                    filled.append(field)
                else:
                    still_missing.append(field)
            if filled:
                payload["filled"] = filled
                state["filled"] = int(state.get("filled", 0)) + 1
            if still_missing:
                payload["missing"] = still_missing
                state["marked"] = int(state.get("marked", 0)) + 1
            self._emit(state, payload, item["subject"], item["ts"], out)
        state["pending"].pop(symbol, None)

    def stats(self) -> dict:
        pending = self.state.get("pending") or {}
        buffered = sum(len(queue) for queue in pending.values())
        return {
            "strategy": str(self.state.get("strategy", self.strategy)),
            "passed": int(self.state.get("passed", 0)),
            "filled": int(self.state.get("filled", 0)),
            "marked": int(self.state.get("marked", 0)),
            "pending": int(buffered),
        }


class OutlierDetectorBody(Body):
    """异常值检测（F-CLEAN-3）：滚动 z-score 标记或剔除，并产出告警事件。

    按标的按字段维护滚动窗口（有效值序列），统计均值、标准差与
    中位数（分位数）；样本达到 min_points 后，|v-mean| > k*std
    判为异常。action="mark" 时事件带 payload["outlier"]/["zscores"]
    转发；action="drop" 时仅告警不转发。两种动作都产出
    clean.outlier.alert 告警事件——检测到异常不能悄悄改数据。
    """

    ACTIONS = ("mark", "drop")

    def __init__(self, body_id="clean.outlier_detector", label="异常检测",
                 fields=None, window=20, k=3.0, min_points=5, action="mark"):
        if action not in self.ACTIONS:
            raise ValueError("异常动作必须是 mark/drop: %r" % (action,))
        self.action = str(action)
        self.fields = tuple(fields) if fields else ("close",)
        if not self.fields:
            raise ValueError("异常检测字段列表不能为空")
        self.window = int(window)
        if self.window < 2:
            raise ValueError("滚动窗口至少为 2: %r" % (window,))
        self.k = float(k)
        if not self.k > 0.0:
            raise ValueError("z-score 阈值 k 必须为正数: %r" % (k,))
        self.min_points = int(min_points)
        if self.min_points < 2:
            raise ValueError("最少样本数至少为 2: %r" % (min_points,))
        if self.min_points > self.window:
            raise ValueError("最少样本数不能超过窗口大小: %r > %r" % (min_points, window))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned"],
            produce=["market.bar.scored", "clean.outlier.alert"],
            state={
                "fields": list(self.fields),
                "window": self.window,
                "k": self.k,
                "min_points": self.min_points,
                "action": self.action,
                "history": {},
                "rolling": {},
                "passed": 0,
                "flagged": 0,
                "dropped": 0,
                "alerts": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.scored", "clean.outlier.alert"]

    def _series(self, state, symbol, field):
        return (state["history"].get(symbol) or {}).get(field) or []

    def _record(self, state, symbol, field, value):
        series = state["history"].setdefault(symbol, {}).setdefault(field, [])
        series.append(_round(value))
        if len(series) > self.window:
            del series[: len(series) - self.window]

    @staticmethod
    def _rolling_stats(series):
        """滚动统计：均值、总体标准差、中位数（分位数）。"""
        count = len(series)
        mean = sum(series) / count
        var = sum((value - mean) ** 2 for value in series) / count
        std = var ** 0.5
        ordered = sorted(series)
        mid = count // 2
        median = (
            ordered[mid]
            if count % 2
            else _round((ordered[mid - 1] + ordered[mid]) / 2.0)
        )
        return mean, std, median

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            subject = str(payload.get("id") or event.subject)
            ts = float(event.ts)
            outliers = {}
            for field in self.fields:
                try:
                    value = float(payload.get(field))
                except (TypeError, ValueError):
                    continue
                if value != value:  # NaN
                    continue
                series = list(self._series(new_state, subject, field))
                if len(series) >= self.min_points:
                    mean, std, median = self._rolling_stats(series)
                    if std > 0.0:
                        zscore = abs(value - mean) / std
                        if zscore > self.k:
                            outliers[field] = zscore
                self._record(new_state, subject, field, value)
                if len(self._series(new_state, subject, field)) >= self.min_points:
                    mean, std, median = self._rolling_stats(
                        self._series(new_state, subject, field)
                    )
                    new_state["rolling"].setdefault(subject, {})[field] = {
                        "mean": _round(mean),
                        "std": _round(std),
                        "median": median,
                    }
            if outliers:
                new_state["flagged"] = int(new_state.get("flagged", 0)) + 1
                alert_payload = {
                    "id": subject,
                    "fields": sorted(outliers),
                    "action": self.action,
                    "zscores": {field: _round(z) for field, z in sorted(outliers.items())},
                    "rolling": dict(new_state["rolling"].get(subject) or {}),
                }
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "clean.outlier.alert",
                        subject,
                        alert_payload,
                        {"body": self.id, "kind": "alert"},
                        ts=ts,
                    )
                )
                if self.action == "mark":
                    payload["outlier"] = sorted(outliers)
                    payload["zscores"] = {
                        field: _round(z) for field, z in sorted(outliers.items())
                    }
                    new_state["passed"] = int(new_state.get("passed", 0)) + 1
                    out.append(
                        new_event(
                            "Evt",
                            "market.bar.scored",
                            subject,
                            payload,
                            {"body": self.id},
                            ts=ts,
                        )
                    )
                else:
                    new_state["dropped"] = int(new_state.get("dropped", 0)) + 1
                continue
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "market.bar.scored",
                    subject,
                    payload,
                    {"body": self.id},
                    ts=ts,
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "k": float(self.state.get("k", self.k)),
            "min_points": int(self.state.get("min_points", self.min_points)),
            "action": str(self.state.get("action", self.action)),
            "passed": int(self.state.get("passed", 0)),
            "flagged": int(self.state.get("flagged", 0)),
            "dropped": int(self.state.get("dropped", 0)),
            "alerts": int(self.state.get("alerts", 0)),
        }


class FieldNormalizerBody(Body):
    """字段标准化（F-CLEAN-5）：统一代码格式、货币与单位。

    映射表均为配置（state）：``symbol_map`` 显式代码映射（优先）、
    ``symbol_rule``="suffix" 时裸 6 位数字代码自动补交易所后缀
    （6 开头 → .SH，0/3 开头 → .SZ；如 600000 → 600000.SH）、
    ``currency_map`` 货币映射、``unit_map`` 单位映射
    ``{源单位: {"scale": 倍数, "target": 目标单位}}``（成交量按
    scale 换算到目标单位）。替换过的原值记入 payload 的
    ``symbol_raw``/``currency_raw``，标准化保证下游不关心数据源差异。
    """

    SYMBOL_RULES = ("suffix", "none")

    def __init__(self, body_id="clean.field_normalizer", label="字段标准化",
                 symbol_map=None, symbol_rule="suffix",
                 currency_map=None, unit_map=None):
        if symbol_rule not in self.SYMBOL_RULES:
            raise ValueError("代码规则必须是 suffix/none: %r" % (symbol_rule,))
        self.symbol_map = {str(k): str(v) for k, v in (symbol_map or {}).items()}
        self.symbol_rule = str(symbol_rule)
        self.currency_map = {str(k): str(v) for k, v in (currency_map or {}).items()}
        self.unit_map = dict(unit_map or {})
        super().__init__(
            id=body_id,
            subscribe=["market.bar"],
            produce=["data.field.normalized"],
            state={
                "symbol_map": dict(self.symbol_map),
                "symbol_rule": self.symbol_rule,
                "currency_map": dict(self.currency_map),
                "unit_map": copy.deepcopy(self.unit_map),
                "symbols_mapped": 0,
                "currency_mapped": 0,
                "units_scaled": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.field.normalized"]

    @classmethod
    def _suffix_symbol(cls, symbol):
        """裸 6 位数字代码补交易所后缀；其余原样返回。"""
        code = str(symbol)
        if len(code) == 6 and code.isdigit() and "." not in code:
            if code[0] == "6":
                return code + ".SH"
            if code[0] in ("0", "3"):
                return code + ".SZ"
        return code

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            symbol = str(payload.get("id") or event.subject)
            # 代码格式标准化：显式映射优先，其次自动后缀规则
            mapped = (new_state.get("symbol_map") or {}).get(symbol)
            if mapped:
                if mapped != symbol:
                    payload["symbol_raw"] = symbol
                    symbol = str(mapped)
                    new_state["symbols_mapped"] = int(new_state.get("symbols_mapped", 0)) + 1
            elif new_state.get("symbol_rule") == "suffix":
                fixed = self._suffix_symbol(symbol)
                if fixed != symbol:
                    payload["symbol_raw"] = symbol
                    symbol = fixed
                    new_state["symbols_mapped"] = int(new_state.get("symbols_mapped", 0)) + 1
            payload["id"] = symbol
            # 货币标准化
            currency = payload.get("currency")
            if currency is not None:
                target = (new_state.get("currency_map") or {}).get(str(currency))
                if target and target != currency:
                    payload["currency_raw"] = currency
                    payload["currency"] = str(target)
                    new_state["currency_mapped"] = int(new_state.get("currency_mapped", 0)) + 1
            # 单位标准化：成交量按 scale 换算到目标单位
            unit = payload.get("unit")
            if unit is not None and payload.get("volume") is not None:
                rule = (new_state.get("unit_map") or {}).get(str(unit))
                if isinstance(rule, dict) and "scale" in rule:
                    payload["volume"] = _round(float(payload["volume"]) * float(rule["scale"]))
                    payload["unit_raw"] = unit
                    payload["unit"] = str(rule.get("target") or unit)
                    new_state["units_scaled"] = int(new_state.get("units_scaled", 0)) + 1
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "data.field.normalized",
                    symbol,
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbol_rule": str(self.state.get("symbol_rule", self.symbol_rule)),
            "symbol_map": len(self.state.get("symbol_map") or {}),
            "currency_map": len(self.state.get("currency_map") or {}),
            "unit_map": len(self.state.get("unit_map") or {}),
            "symbols_mapped": int(self.state.get("symbols_mapped", 0)),
            "currency_mapped": int(self.state.get("currency_mapped", 0)),
            "units_scaled": int(self.state.get("units_scaled", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class DeduplicatorBody(Body):
    """事件去重（F-CLEAN-6）：幂等键集合（带 TTL）拦截重连/重放重复。

    幂等键取 payload["dedup_key"]（显式声明优先），否则由
    (id, date, close, volume) 序列化生成。键在 TTL 内再次出现即判
    重复丢弃；超过 TTL 的键过期失效可再次通过。键集合有界：
    超过 max_keys 时先清理过期项，仍超则淘汰最旧键（LRU）。
    重复事件会导致重复计算、重复下单，必须按幂等键去重。
    """

    def __init__(self, body_id="clean.deduplicator", label="事件去重",
                 ttl=300.0, max_keys=4096):
        self.ttl = float(ttl)
        if not self.ttl > 0.0:
            raise ValueError("TTL 必须为正数: %r" % (ttl,))
        self.max_keys = int(max_keys)
        if self.max_keys < 1:
            raise ValueError("键集合上限至少为 1: %r" % (max_keys,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.routed"],
            produce=["market.bar.dedup"],
            state={
                "ttl": self.ttl,
                "max_keys": self.max_keys,
                "seen": {},
                "passed": 0,
                "dropped": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.dedup"]

    @staticmethod
    def _dedup_key(payload):
        """幂等键：显式 dedup_key 优先，否则 (id,date,close,volume) 序列化。"""
        declared = payload.get("dedup_key")
        if declared is not None and str(declared):
            return str(declared)
        return json.dumps(
            [
                payload.get("id"),
                payload.get("date"),
                payload.get("close"),
                payload.get("volume"),
            ],
            sort_keys=True,
            ensure_ascii=False,
        )

    def _evict(self, state, now):
        """键集合有界化：清理过期项，仍超上限则按最旧时间戳淘汰。"""
        seen = state["seen"]
        ttl = float(state.get("ttl", self.ttl))
        expired = [key for key, ts in seen.items() if now - float(ts) > ttl]
        for key in expired:
            del seen[key]
        limit = int(state.get("max_keys", self.max_keys))
        while len(seen) >= limit:
            oldest = min(seen, key=lambda key: float(seen[key]))
            del seen[oldest]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            subject = str(payload.get("id") or event.subject)
            ts = float(event.ts)
            key = self._dedup_key(payload)
            seen = new_state["seen"]
            last = seen.get(key)
            ttl = float(new_state.get("ttl", self.ttl))
            if last is not None and ts - float(last) <= ttl:
                new_state["dropped"] = int(new_state.get("dropped", 0)) + 1
                continue
            if last is None and len(seen) >= int(new_state.get("max_keys", self.max_keys)):
                self._evict(new_state, ts)
            seen[key] = ts
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "market.bar.dedup",
                    subject,
                    payload,
                    {"body": self.id},
                    ts=ts,
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "ttl": float(self.state.get("ttl", self.ttl)),
            "max_keys": int(self.state.get("max_keys", self.max_keys)),
            "keys": len(self.state.get("seen") or {}),
            "passed": int(self.state.get("passed", 0)),
            "dropped": int(self.state.get("dropped", 0)),
        }


class LookaheadCheckerBody(Body):
    """前视偏差检查（F-CLEAN-7）：事件时间戳不得晚于当前处理时间。

    ``clock.time`` 更新当前处理时间（backtest 模式 now = 事件时间，
    与 BacktestClock 一致）；``market.bar.aligned`` 事件逐条检查
    ``event.ts`` 是否超过 ``now + tolerance``。两趟处理保证同拍
    内时钟与行情混排时先更新 now 再检查。违规产出
    ``clean.lookahead.alert`` 告警；action="flag"（默认，advisory）
    仍转发并带 ``lookahead`` 标记，action="block" 拦截不转发——
    因子用了未来数据在这里拦住，这是回测可信度的底线。
    """

    ACTIONS = ("flag", "block")

    def __init__(self, body_id="clean.lookahead_checker", label="前视偏差检查",
                 tolerance=0.0, action="flag"):
        self.tolerance = float(tolerance)
        if self.tolerance < 0.0:
            raise ValueError("容差必须非负: %r" % (tolerance,))
        if action not in self.ACTIONS:
            raise ValueError("动作必须是 flag/block: %r" % (action,))
        self.action = str(action)
        super().__init__(
            id=body_id,
            subscribe=["clock.time", "market.bar.aligned"],
            produce=["market.bar.checked", "clean.lookahead.alert"],
            state={
                "now": None,
                "tolerance": self.tolerance,
                "action": self.action,
                "checked": 0,
                "violations": 0,
                "alerts": 0,
                "blocked": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.checked", "clean.lookahead.alert"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        # 第一趟：只消费时钟事件，更新当前处理时间（防同拍混排误报）
        for event in events:
            if event.kind != "clock.time":
                continue
            payload = event.payload or {}
            now = payload.get("now")
            if now is None:
                now = event.ts
            current = new_state.get("now")
            new_state["now"] = _round(float(now)) if current is None or float(now) > float(current) else current
        # 第二趟：逐条检查行情事件
        now = new_state.get("now")
        for event in events:
            if event.kind != "market.bar.aligned":
                continue
            payload = dict(event.payload or {})
            subject = str(payload.get("id") or event.subject)
            ts = float(event.ts)
            new_state["checked"] = int(new_state.get("checked", 0)) + 1
            if now is not None and ts > float(now) + float(new_state.get("tolerance", self.tolerance)):
                new_state["violations"] = int(new_state.get("violations", 0)) + 1
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "clean.lookahead.alert",
                        subject,
                        {
                            "id": subject,
                            "ts": _round(ts),
                            "now": _round(float(now)),
                            "excess": _round(ts - float(now)),
                            "action": str(new_state.get("action", self.action)),
                        },
                        {"body": self.id},
                        ts=ts,
                    )
                )
                if new_state.get("action", self.action) == "block":
                    new_state["blocked"] = int(new_state.get("blocked", 0)) + 1
                    continue  # 拦截：违规事件不转发
                payload["lookahead"] = True  # flag：advisory 转发并标记
            out.append(
                new_event(
                    "Evt",
                    "market.bar.checked",
                    subject,
                    payload,
                    {"body": self.id},
                    ts=ts,
                )
            )
        return new_state, out

    def stats(self) -> dict:
        now = self.state.get("now")
        return {
            "tolerance": float(self.state.get("tolerance", self.tolerance)),
            "action": str(self.state.get("action", self.action)),
            "now": None if now is None else float(now),
            "checked": int(self.state.get("checked", 0)),
            "violations": int(self.state.get("violations", 0)),
            "alerts": int(self.state.get("alerts", 0)),
            "blocked": int(self.state.get("blocked", 0)),
        }


class SurvivorshipAdjusterBody(Body):
    """幸存者偏差修正（F-CLEAN-8）：历史视图包含已退市股票。

    维护退市股票列表（配置）与历史成分（state 里逐标的最后出现
    时间）。所有行情——包括已退市标的——都进入
    ``data.survivorship.view`` 历史数据视图：退市标的带
    ``delisted`` 标记照常透传，保证回测看到完整历史成分而非
    仅存活的股票。
    """

    def __init__(self, body_id="clean.survivorship_adjuster",
                 label="幸存者偏差修正", delisted=None):
        self.delisted = frozenset(str(item) for item in (delisted or []))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned"],
            produce=["data.survivorship.view"],
            state={
                "delisted": sorted(self.delisted),
                "universe": {},
                "views": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.survivorship.view"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        delisted = set(new_state.get("delisted") or [])
        out = []
        for event in events:
            payload = dict(event.payload or {})
            symbol = str(payload.get("id") or event.subject)
            ts = float(event.ts)
            # 历史成分：逐标的最后出现时间
            universe = new_state["universe"]
            last = universe.get(symbol)
            universe[symbol] = _round(ts) if last is None or ts > float(last) else last
            if symbol in delisted:
                payload["delisted"] = True  # 退市标的照常进入历史视图
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            new_state["views"] = int(new_state.get("views", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "data.survivorship.view",
                    symbol,
                    payload,
                    {"body": self.id},
                    ts=ts,
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "delisted": len(self.state.get("delisted") or []),
            "universe": len(self.state.get("universe") or {}),
            "views": int(self.state.get("views", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class FundamentalSourceBody(Body):
    """基本面数据接入（F-DATA-2）：财报/股本变动，point-in-time。

    每拍为每个标的产出一条 FundamentalEvent，携带"当时可见"的
    as_of 时间戳（＝事件时间，防止前视偏差）、最新报告期
    report_period、流通股本 float_shares、每股收益 eps 与市盈率
    pe。数值由标的哈希确定性合成，回测可复现；实盘换源不换体。
    """

    def __init__(self, body_id="data.fundamental_source", label="基本面数据源",
                 symbols=None):
        self.symbols = tuple(str(item) for item in (symbols or SYMBOLS))
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=["data.fundamental"],
            state={
                "symbols": list(self.symbols),
                "latest_period": {},
                "missing": {str(s): True for s in self.symbols},
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.fundamental"]

    @staticmethod
    def _stable(seed, low, high):
        """标的哈希→[low, high) 区间内确定值，回测可复现。"""
        digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
        return low + (digest % 1000) / 1000.0 * (high - low)

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind != "market.session":
                continue
            ts = float(event.ts)
            payload_base = event.payload or {}
            index = int(payload_base.get("index", 0))
            period = "2024Q%d" % (index // 12 % 4 + 1)
            for symbol in new_state.get("symbols") or []:
                base = self._stable(symbol, 8.0e7, 12.0e8)
                float_shares = _round(base)
                eps = _round(self._stable(symbol + "/eps", 0.2, 5.0))
                pe = _round(self._stable(symbol + "/pe", 8.0, 60.0))
                new_state["latest_period"][symbol] = period
                new_state["missing"][symbol] = False
                new_state["passed"] = int(new_state.get("passed", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "data.fundamental",
                        symbol,
                        {
                            "id": symbol,
                            "as_of": _round(ts),
                            "report_period": period,
                            "float_shares": float_shares,
                            "eps": eps,
                            "pe": pe,
                        },
                        {"body": self.id},
                        ts=ts,
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbols": len(self.state.get("symbols") or []),
            "latest_period": len(self.state.get("latest_period") or {}),
            "missing": sum(
                1 for flag in (self.state.get("missing") or {}).values() if flag
            ),
            "passed": int(self.state.get("passed", 0)),
        }


class AltDataSourceBody(Body):
    """另类数据接入（F-DATA-3）：新闻/情绪/供应链→标准化特征。

    每拍为每个标的产出一条 AltDataEvent：数值分数 score
    （-1..1，情绪强度）与标签 label（positive/negative/neutral），
    携带数据版本 version 与置信度 confidence。分数由
    标的＋数据批次哈希确定性合成（低频更新），实盘换源不换体。
    """

    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"

    def __init__(self, body_id="data.alt_source", label="另类数据源",
                 symbols=None, version="alt-v1", confidence=0.8):
        self.symbols = tuple(str(item) for item in (symbols or SYMBOLS))
        self.version = str(version)
        self.confidence = float(confidence)
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("置信度必须在 [0,1]: %r" % (confidence,))
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=["data.alt"],
            state={
                "symbols": list(self.symbols),
                "version": self.version,
                "confidence": _round(self.confidence),
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.alt"]

    @staticmethod
    def _score(symbol, batch):
        digest = int(
            hashlib.sha256(("%s/%d" % (symbol, batch)).encode("utf-8")).hexdigest()[:8],
            16,
        )
        return _round(digest % 2000 / 1000.0 - 1.0)  # [-1, 1)

    @classmethod
    def _label_of(cls, score):
        if score > 0.15:
            return cls.POSITIVE
        if score < -0.15:
            return cls.NEGATIVE
        return cls.NEUTRAL

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind != "market.session":
                continue
            ts = float(event.ts)
            payload_base = event.payload or {}
            index = int(payload_base.get("index", 0))
            batch = index // 24  # 低频批次（约"日"级）
            for symbol in new_state.get("symbols") or []:
                score = self._score(symbol, batch)
                new_state["events"] = int(new_state.get("events", 0)) + 1
                new_state["passed"] = int(new_state.get("passed", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "data.alt",
                        symbol,
                        {
                            "id": symbol,
                            "as_of": _round(ts),
                            "score": score,
                            "label": self._label_of(score),
                            "version": str(new_state.get("version", self.version)),
                            "confidence": float(new_state.get("confidence", self.confidence)),
                        },
                        {"body": self.id},
                        ts=ts,
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbols": len(self.state.get("symbols") or []),
            "version": str(self.state.get("version", self.version)),
            "confidence": float(self.state.get("confidence", self.confidence)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MacroSourceBody(Body):
    """宏观数据接入（F-DATA-4）：利率/通胀/PMI/汇率。

    每拍按发布日历轮换产出一条 MacroEvent（指标名、数值、单位、
    as_of）。state 维护各指标最新值与下次发布拍；数值由
    指标哈希确定性合成，实盘换源不换体。
    """

    INDICATORS = (
        ("rate", 0.02, 0.05, "ratio"),
        ("inflation", 0.0, 0.03, "ratio"),
        ("pmi", 48.0, 52.0, "index"),
        ("fx", 6.0, 7.3, "cny_usd"),
    )

    def __init__(self, body_id="data.macro_source", label="宏观数据源",
                 indicators=None):
        rows = self.INDICATORS if indicators is None else tuple(indicators)
        self.indicators = tuple((str(r[0]), float(r[1]), float(r[2]), str(r[3])) for r in rows)
        if not self.indicators:
            raise ValueError("指标列表不能为空")
        for name, low, high, unit in self.indicators:
            if not name or not unit or high <= low:
                raise ValueError("指标配置非法: %r" % ((name, low, high, unit),))
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=["data.macro"],
            state={
                "indicators": [list(row) for row in self.indicators],
                "latest": {},
                "calendar": {
                    row[0]: slot for slot, row in enumerate(self.indicators)
                },
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.macro"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind != "market.session":
                continue
            ts = float(event.ts)
            payload_base = event.payload or {}
            index = int(payload_base.get("index", 0))
            rows = new_state.get("indicators") or []
            calendar = new_state["calendar"]
            for slot, (name, low, high, unit) in enumerate(rows):
                if index % len(rows) != slot:
                    continue  # 发布日历：本拍轮到该指标
                digest = int(
                    hashlib.sha256(("%s/%d" % (name, index // len(rows))).encode("utf-8")).hexdigest()[:8],
                    16,
                )
                value = _round(low + (digest % 1000) / 1000.0 * (high - low))
                new_state["latest"][name] = value
                calendar[name] = index + len(rows)  # 下次发布拍
                new_state["events"] = int(new_state.get("events", 0)) + 1
                new_state["passed"] = int(new_state.get("passed", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "data.macro",
                        name,
                        {
                            "indicator": name,
                            "value": value,
                            "unit": unit,
                            "as_of": _round(ts),
                            "release_index": index,
                        },
                        {"body": self.id},
                        ts=ts,
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "indicators": len(self.state.get("indicators") or []),
            "latest": len(self.state.get("latest") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class CorporateActionSourceBody(Body):
    """公司行为接入（F-DATA-5）：分红/拆股/退市公告。

    按标的哈希日历周期性产出公司行为公告（announced），记入
    待生效表；生效拍到达后产出生效事件（effective）并转入
    已处理表。action 类型按周期轮换（dividend/split/delisting），
    确定性合成，实盘换源不换体。
    """

    ACTIONS = ("dividend", "split", "delisting")

    def __init__(self, body_id="data.corporate_action_source", label="公司行为源",
                 symbols=None, period=8, horizon=2):
        self.symbols = tuple(str(item) for item in (symbols or SYMBOLS))
        self.period = int(period)
        self.horizon = int(horizon)
        if self.period <= 0:
            raise ValueError("公告周期必须为正整数: %r" % (period,))
        if self.horizon <= 0:
            raise ValueError("生效延迟必须为正整数: %r" % (horizon,))
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=["data.corporate_action"],
            state={
                "symbols": list(self.symbols),
                "period": self.period,
                "horizon": self.horizon,
                "pending": {},
                "processed": [],
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.corporate_action"]

    @staticmethod
    def _slot(symbol):
        return int(hashlib.sha256(symbol.encode("utf-8")).hexdigest()[:8], 16) % 8

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind != "market.session":
                continue
            ts = float(event.ts)
            payload_base = event.payload or {}
            index = int(payload_base.get("index", 0))
            period = int(new_state.get("period", self.period))
            horizon = int(new_state.get("horizon", self.horizon))
            # ① 待生效 → 已处理（生效拍到达）
            pending = new_state["pending"]
            for symbol in sorted(list(pending)):
                record = pending[symbol]
                if int(record.get("effective_index", 0)) <= index:
                    record = pending.pop(symbol)
                    record["status"] = "effective"
                    new_state["processed"].append(record)
                    new_state["events"] = int(new_state.get("events", 0)) + 1
                    out.append(
                        new_event(
                            "Evt",
                            "data.corporate_action",
                            symbol,
                            record,
                            {"body": self.id},
                            ts=ts,
                        )
                    )
            # ② 公告日历：周期轮换产出新公告
            for symbol in new_state.get("symbols") or []:
                if index % period != self._slot(symbol) % period:
                    continue
                action = self.ACTIONS[(index // period) % len(self.ACTIONS)]
                record = {
                    "id": symbol,
                    "action": action,
                    "cash": _round(0.05) if action == "dividend" else 0.0,
                    "ratio": 2.0 if action == "split" else (1.0 if action == "dividend" else 0.0),
                    "status": "announced",
                    "effective_index": index + horizon,
                    "as_of": _round(ts),
                }
                if symbol in pending:
                    continue  # 同标的不重叠：上一笔未生效不公告新笔
                pending[symbol] = record
                new_state["events"] = int(new_state.get("events", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "data.corporate_action",
                        symbol,
                        dict(record),
                        {"body": self.id},
                        ts=ts,
                    )
                )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbols": len(self.state.get("symbols") or []),
            "pending": len(self.state.get("pending") or {}),
            "processed": len(self.state.get("processed") or []),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class IndexConstituentSourceBody(Body):
    """指数成分源（F-DATA-7）：成分调整公告→成分进出事件。

    首拍为初始成分产出 IndexMembershipEvent（add）；此后按
    调整日历（period 拍一轮）轮换进出：第 i 轮移除
    symbols[i % len]，下一轮加回。state 维护当前成分与逐标的
    进出历史；指数成分变化影响基准与成分股策略。
    """

    def __init__(self, body_id="data.index_constituent_source", label="指数成分源",
                 symbols=None, period=16):
        if symbols is None:
            symbols = SYMBOLS
        self.symbols = tuple(str(item) for item in symbols)
        self.period = int(period)
        if self.period <= 0:
            raise ValueError("调整周期必须为正整数: %r" % (period,))
        if not self.symbols:
            raise ValueError("成分候选不能为空")
        super().__init__(
            id=body_id,
            subscribe=["market.session"],
            produce=["data.index_membership"],
            state={
                "symbols": list(self.symbols),
                "period": self.period,
                "initialized": False,
                "current": {},
                "history": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.index_membership"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []

        def _emit(symbol, action, index, ts):
            current = new_state["current"]
            history = new_state["history"]
            if action == "add":
                current[symbol] = index
            else:
                current.pop(symbol, None)
            history.setdefault(symbol, []).append({"index": index, "action": action})
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "data.index_membership",
                    symbol,
                    {
                        "symbol": symbol,
                        "action": action,
                        "index": index,
                        "as_of": _round(ts),
                        "members": len(current),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )

        for event in events:
            if event.kind != "market.session":
                continue
            ts = float(event.ts)
            payload_base = event.payload or {}
            index = int(payload_base.get("index", 0))
            period = int(new_state.get("period", self.period))
            symbols = list(new_state.get("symbols") or [])
            current = new_state["current"]
            if not new_state.get("initialized"):  # 首个节拍：初始成分（index 不必从 0 起）
                new_state["initialized"] = True
                for symbol in symbols:
                    if symbol not in current:
                        _emit(symbol, "add", index, ts)
            elif period > 0 and index % period == 0:  # 调整日历
                # 两轮一组操作同一标的：移除轮→加回轮交替
                symbol = symbols[((index // period - 1) // 2) % len(symbols)]
                if symbol in current:
                    _emit(symbol, "remove", index, ts)  # 移除轮
                else:
                    _emit(symbol, "add", index, ts)  # 加回轮
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbols": len(self.state.get("symbols") or []),
            "period": int(self.state.get("period", self.period)),
            "current": len(self.state.get("current") or {}),
            "history": len(self.state.get("history") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class DataSnapshotterBody(Body):
    """数据快照器（F-DATA-8）：聚合各数据流为权威快照。

    订阅九条流（五条数据流：基本面/另类/宏观/公司行为/指数成
    分；四条清洗观测流：去重/补全/规范化/复权，任务 10 G8 主
    径串联被 ==94 门否决后按计划接入观测面），每批输入聚合成
    一条 DataSnapshotEvent（全量数据视图：各流累计计数、最新
    标的、版本号）。state 保存最新全量快照，为回放与审计提供
    权威版本。
    """

    SOURCES = (
        "data.fundamental",
        "data.alt",
        "data.macro",
        "data.corporate_action",
        "data.index_membership",
        "market.bar.dedup",
        "market.bar.filled",
        "data.field.normalized",
        "market.bar.adjusted",
    )

    def __init__(self, body_id="data.snapshotter", label="数据快照器"):
        super().__init__(
            id=body_id,
            subscribe=list(self.SOURCES),
            produce=["data.snapshot"],
            state={
                "sources": {name: {"count": 0, "last_subject": None} for name in self.SOURCES},
                "version": 0,
                "snapshot": None,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["data.snapshot"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        sources = new_state["sources"]
        batch = {}  # 本批涉及的流
        for event in events:
            if event.kind not in sources:
                continue
            record = sources[event.kind]
            record["count"] = int(record.get("count", 0)) + 1
            record["last_subject"] = event.subject
            batch[event.kind] = True
        if not batch:
            return new_state, []  # 无数据事件不产空快照
        version = int(new_state.get("version", 0)) + 1
        new_state["version"] = version
        snapshot = {
            "version": version,
            "as_of": _round(events[-1].ts if events else 0.0),
            "sources": copy.deepcopy(sources),
        }
        new_state["snapshot"] = snapshot  # 最新全量快照（权威版本）
        new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        out = [
            new_event(
                "Evt",
                "data.snapshot",
                "snapshot",
                copy.deepcopy(snapshot),
                {"body": self.id},
                ts=float(events[-1].ts if events else 0.0),
            )
        ]
        return new_state, out

    def stats(self) -> dict:
        return {
            "sources": len(self.state.get("sources") or {}),
            "version": int(self.state.get("version", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TurnoverFactorBody(Body):
    """换手率因子（F-FEAT-1 尾项）：成交量/流通股本，参数化窗口。

    订阅对齐后 bar、基本面（流通股本）与指数成分三流。对成分
    内、股本已到的 bar 产出换手率＝成交量/流通股本，窗口内滚
    动均值为因子值（窗口参数化，默认 5 期）。股本未到记
    missing 跳过；非成分跳过（成分未见过时全放行，旁路接入
    安全）。
    """

    def __init__(self, body_id="factor.turnover", label="换手率因子", window=5):
        self.window = int(window)
        if self.window <= 0:
            raise ValueError("窗口必须为正整数: %r" % (window,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned", "data.fundamental", "data.index_membership"],
            produce=["factor.turnover"],
            state={
                "window": self.window,
                "seen": False,
                "members": {},
                "float_shares": {},
                "history": {},
                "events": 0,
                "missing": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.turnover"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        window = int(new_state.get("window", self.window))
        for event in events:
            payload = event.payload or {}
            if event.kind == "data.index_membership":
                new_state["seen"] = True  # 见过成分事件后按成分过滤
                symbol = str(payload.get("symbol") or event.subject)
                members = new_state["members"]
                if str(payload.get("action", "add")) == "add":
                    members[symbol] = True
                else:
                    members.pop(symbol, None)
                continue
            if event.kind == "data.fundamental":
                symbol = str(payload.get("id") or event.subject)
                shares = payload.get("float_shares")
                if shares is not None and float(shares) > 0.0:
                    new_state["float_shares"][symbol] = float(shares)
                continue
            if event.kind != "market.bar.aligned":
                continue
            symbol = str(payload.get("symbol") or event.subject)
            if new_state.get("seen"):
                members = new_state.get("members") or {}
                if symbol not in members:
                    continue  # 非成分股不发因子
            shares = float((new_state.get("float_shares") or {}).get(symbol, 0.0) or 0.0)
            volume = float(payload.get("volume", 0.0) or 0.0)
            if shares <= 0.0:
                new_state["missing"] = int(new_state.get("missing", 0)) + 1
                continue  # 流通股本未到：missing 跳过
            turnover = _round(volume / shares)
            history = new_state["history"].setdefault(symbol, [])
            history.append(turnover)
            if len(history) > window:
                del history[: len(history) - window]
            value = _round(sum(history) / len(history))
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.turnover",
                    symbol,
                    {
                        "symbol": symbol,
                        "turnover": turnover,
                        "value": value,
                        "window": len(history),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "members": len(self.state.get("members") or {}),
            "float_shares": len(self.state.get("float_shares") or {}),
            "events": int(self.state.get("events", 0)),
            "missing": int(self.state.get("missing", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class AdjustmentBody(Body):
    """复权处理（F-CLEAN-4）：按配置对 Bar 做前复权/后复权/不复权。

    mode 取 "none"（不复权，原样转发）、"forward"（前复权：价格×因子、
    成交量÷因子）、"backward"（后复权：价格÷因子、成交量×因子）。
    复权因子按标的查 factors 表，缺省 1.0（等价不复权）。输出打
    adjust_mode/adjust_factor 标注。
    """

    PRICE_FIELDS = ("open", "high", "low", "close")

    def __init__(self, body_id="clean.bar_adjuster", label="复权处理",
                 mode="none", factors=None):
        mode = str(mode or "none")
        if mode not in ("none", "forward", "backward"):
            raise ValueError("复权模式必须是 none/forward/backward: %r" % (mode,))
        self.mode = mode
        self.factors = {str(k): float(v) for k, v in dict(factors or {}).items()}
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["market.bar.adjusted"],
            state={"seen": 0, "adjusted": 0, "passed": 0},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["market.bar.adjusted"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            new_state["seen"] = int(new_state.get("seen", 0)) + 1
            payload = dict(event.payload or {})
            entity_id = str(payload.get("id") or event.subject)
            factor = float(self.factors.get(entity_id, 1.0))
            if self.mode != "none" and factor != 1.0:
                for field in self.PRICE_FIELDS:
                    if field in payload:
                        try:
                            base = float(payload[field])
                        except (TypeError, ValueError):
                            continue
                        if self.mode == "forward":
                            payload[field] = _round(base * factor)
                        else:
                            payload[field] = _round(base / factor)
                if "volume" in payload:
                    try:
                        volume = float(payload["volume"])
                    except (TypeError, ValueError):
                        volume = None
                    if volume is not None:
                        if self.mode == "forward":
                            payload["volume"] = _round(volume / factor)
                        else:
                            payload["volume"] = _round(volume * factor)
                new_state["adjusted"] = int(new_state.get("adjusted", 0)) + 1
            else:
                new_state["passed"] = int(new_state.get("passed", 0)) + 1
            payload["adjust_mode"] = self.mode
            payload["adjust_factor"] = factor
            out.append(
                new_event(
                    "Evt",
                    "market.bar.adjusted",
                    entity_id,
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        return {
            "mode": self.mode,
            "seen": int(self.state.get("seen", 0)),
            "adjusted": int(self.state.get("adjusted", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class BusinessHotspotScan(Body):
    """热点扫描：按涨跌幅绝对值与量比打分，产出 Delta。"""

    def __init__(self, body_id="market.hotspot_scan", label="热点扫描"):
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["field.update.delta"],
            state={"scanned": 0, "hot": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["field.update.delta"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        hot = dict(new_state.get("hot") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            open_price = float(payload.get("open", 0.0) or 0.0)
            close = float(payload.get("close", 0.0) or 0.0)
            volume = float(payload.get("volume", 0.0) or 0.0)
            if open_price <= 0.0:
                continue
            change = abs(close - open_price) / open_price * 100.0
            volume_ratio = volume / 5000.0
            score = _round(change + volume_ratio, 4)
            hot[entity_id] = score
            new_state["scanned"] = int(new_state.get("scanned", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "field.update.delta",
                    entity_id,
                    {
                        "op": "put",
                        "id": entity_id,
                        "record": {"score": score, "price": _round(close)},
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["hot"] = hot
        return new_state, out

    def stats(self) -> dict:
        hot = dict(self.state.get("hot") or {})
        return {
            "scanned": int(self.state.get("scanned", 0)),
            "hot": {key: _round(hot[key]) for key in sorted(hot)},
        }


class BusinessHotspotScore(Body):
    """热点打分：把 Delta 聚合为 field.update；定时节拍重发最近一条。"""

    def __init__(self, body_id="market.hotspot_score", label="热点打分"):
        super().__init__(
            id=body_id,
            subscribe=["field.update.delta", "timer.ticks"],
            produce=["field.update"],
            state={"scored": 0, "last": {}},
            fn=self._run,
            label=label,
            filters={"timer.ticks": {"subject": [str(body_id), "clean.hotspot"]}},
        )
        self.out_kinds = ["field.update"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.cat == "Tmr":
                last = dict(new_state.get("last") or {})
                if not last:
                    continue
                entity_id = str(last.get("id") or event.subject)
                out.append(
                    new_event(
                        "Evt",
                        "field.update",
                        entity_id,
                        {
                            "id": entity_id,
                            "score": _round(last.get("score", 0.0)),
                            "price": _round(last.get("price", 0.0)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
                continue
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            record = payload.get("record") or {}
            score = _round(record.get("score", 0.0), 4)
            price = _round(record.get("price", 0.0), 6)
            new_state["scored"] = int(new_state.get("scored", 0)) + 1
            new_state["last"] = {"id": entity_id, "score": score, "price": price}
            out.append(
                new_event(
                    "Evt",
                    "field.update",
                    entity_id,
                    {"id": entity_id, "score": score, "price": price},
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "scored": int(self.state.get("scored", 0)),
            "last": {
                "id": str(last.get("id", "")),
                "score": _round(last.get("score", 0.0), 4),
                "price": _round(last.get("price", 0.0)),
            },
        }


class MomentumFactorBody(Body):
    """动量因子：``roc_period`` 点动量 (close - close[-lag]) / close[-lag]，批次内横截面 z-score。

    滚动口径由 formulas.family_b.rolling_roc(roc_period) 提供（§13.5 形态 B：
    增量步进，状态由统一体持有，JSON 可序列化）；默认 roc_period=6 与
    原硬编码一致（F-FEAT-1 参数化，行为不变）。
    """

    def __init__(self, body_id="factor.momentum", label="动量因子", roc_period=6):
        self.roc_period = int(roc_period)
        if self.roc_period < 1:
            raise ValueError("动量窗口 roc_period 必须是正整数: %r" % (roc_period,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["factor.value"],
            state={"roc": {}, "values": 0, "last_batch": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.value"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        roc = dict(new_state.get("roc") or {})
        pending = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            entity_state = roc.get(entity_id)
            if entity_state is None:
                entity_state = family_b.rolling_roc_init(self.roc_period)
            entity_state, value = family_b.rolling_roc(entity_state, _round(close))
            roc[entity_id] = entity_state
            if value is None:
                continue
            pending.append((entity_id, float(value), close, float(event.ts)))
        new_state["roc"] = roc
        if not pending:
            return new_state, []
        normalized, mean, std = _cross_section([item[1] for item in pending])
        out = []
        for (entity_id, raw, close, ts), value in zip(pending, normalized):
            new_state["values"] = int(new_state.get("values", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.value",
                    entity_id,
                    {
                        "id": entity_id,
                        "factor": "momentum",
                        "value": value,
                        "raw": _round(raw, 8),
                        "price": _round(close),
                        "mean": mean,
                        "std": std,
                        "ts": ts,
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["last_batch"] = {"mean": mean, "std": std, "count": len(pending)}
        return new_state, out

    def stats(self) -> dict:
        batch = dict(self.state.get("last_batch") or {})
        return {
            "values": int(self.state.get("values", 0)),
            "symbols": len(self.state.get("roc") or {}),
            "last_batch": {
                "mean": _round(batch.get("mean", 0.0), 8),
                "std": _round(batch.get("std", 0.0), 8),
                "count": int(batch.get("count", 0)),
            },
        }


class VolatilityFactorBody(Body):
    """波动率因子：``std_period`` 期收益率标准差，批次内横截面 z-score。

    相邻收盘价生成收益率序列，滚动标准差由 formulas.family_b.rolling_std(
    std_period) 提供（§13.5 形态 B：Welford 滑窗增量）；默认 std_period=5
    与原硬编码一致（F-FEAT-1 参数化，行为不变）。
    """

    def __init__(self, body_id="factor.volatility", label="波动率因子", std_period=5):
        self.std_period = int(std_period)
        if self.std_period < 1:
            raise ValueError("波动率窗口 std_period 必须是正整数: %r" % (std_period,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["factor.value"],
            state={"prev": {}, "std": {}, "values": 0, "last_batch": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.value"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        prev = dict(new_state.get("prev") or {})
        std_states = dict(new_state.get("std") or {})
        pending = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            price = _round(close)
            last = float(prev.get(entity_id) or 0.0)
            prev[entity_id] = price
            if last <= 0.0:
                continue
            entity_state = std_states.get(entity_id)
            if entity_state is None:
                entity_state = family_b.rolling_std_init(self.std_period)
            entity_state, value = family_b.rolling_std(
                entity_state, (price - last) / last
            )
            std_states[entity_id] = entity_state
            if value is None:
                continue
            pending.append((entity_id, float(value), close, float(event.ts)))
        new_state["prev"] = prev
        new_state["std"] = std_states
        if not pending:
            return new_state, []
        normalized, mean, std = _cross_section([item[1] for item in pending])
        out = []
        for (entity_id, raw, close, ts), value in zip(pending, normalized):
            new_state["values"] = int(new_state.get("values", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.value",
                    entity_id,
                    {
                        "id": entity_id,
                        "factor": "volatility",
                        "value": value,
                        "raw": _round(raw, 8),
                        "price": _round(close),
                        "mean": mean,
                        "std": std,
                        "ts": ts,
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["last_batch"] = {"mean": mean, "std": std, "count": len(pending)}
        return new_state, out

    def stats(self) -> dict:
        batch = dict(self.state.get("last_batch") or {})
        return {
            "values": int(self.state.get("values", 0)),
            "symbols": len(self.state.get("std") or {}),
            "last_batch": {
                "mean": _round(batch.get("mean", 0.0), 8),
                "std": _round(batch.get("std", 0.0), 8),
                "count": int(batch.get("count", 0)),
            },
        }


class FactorICBody(Body):
    """因子 IC 跟踪（F-FEAT-7）：IC/秩 IC、IR 与多滞后衰减曲线。

    时间桶以事件 ts（"%.6f" 字符串键）计：因子值与收盘价按 桶 记录；
    新桶首根 Bar 到达时对上一桶 p 结算——对每个滞后 L 取 t=倒数第
    L+1 桶，横截面配对 (factor(t), ret(t→p))，IC=family_a.corr、
    秩 IC=对两边 family_c.cross_rank 后再相关。IR=滞后 1 的 IC 序列
    均值/标准差（不年化）；衰减曲线=各滞后 IC 均值。factor_name 过滤
    多因子混流（factor.value 上只跟踪指定因子，缺省 momentum）。
    """

    def __init__(self, body_id="factor.ic_tracker", label="因子 IC 跟踪",
                 factor_name="momentum", lags=(1, 2, 3), min_pairs=3,
                 series_cap=64):
        lags = tuple(int(lag) for lag in (lags or (1,)))
        if not lags or any(lag < 1 for lag in lags):
            raise ValueError("IC 滞后必须为正整数: %r" % (lags,))
        self.factor_name = str(factor_name or "")
        self.lags = lags
        self.min_pairs = max(2, int(min_pairs))
        self.series_cap = max(8, int(series_cap))
        super().__init__(
            id=body_id,
            subscribe=["factor.value", "market.bar.clean"],
            produce=["factor.ic"],
            state={
                "ts_list": [],
                "prices": {},
                "factors": {},
                "ic": {str(lag): [] for lag in self.lags},
                "rank_ic": {str(lag): [] for lag in self.lags},
                "observations": 0,
                "last_computed": None,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.ic"]
        self._keep = max(self.lags) + 1

    @staticmethod
    def _ts_key(ts):
        return "%.6f" % float(ts)

    def _settle(self, state, ts_list, prices, factors, out):
        """对最近一个完整桶 p 结算各滞后 IC（幂等：已结算则跳过）。"""
        if not ts_list:
            return
        p_key = ts_list[-1]
        if state.get("last_computed") == p_key:
            return
        symbols = sorted(set(prices) & set(factors))
        for lag in self.lags:
            if len(ts_list) < lag + 1:
                continue
            t_key = ts_list[-1 - lag]
            f_vals, rets = [], []
            for symbol in symbols:
                f_table = factors.get(symbol) or {}
                p_table = prices.get(symbol) or {}
                if t_key not in f_table or t_key not in p_table or p_key not in p_table:
                    continue
                base = float(p_table[t_key])
                if base <= 0.0:
                    continue
                f_vals.append(float(f_table[t_key]))
                rets.append(float(p_table[p_key]) / base - 1.0)
            if len(f_vals) < self.min_pairs:
                continue
            ic = _round(family_a.corr(f_vals, rets), 8)
            rank_ic = _round(
                family_a.corr(
                    family_c.cross_rank(f_vals), family_c.cross_rank(rets)
                ),
                8,
            )
            lag_key = str(lag)
            series = list((state.get("ic") or {}).get(lag_key) or [])
            series.append(ic)
            state.setdefault("ic", {})[lag_key] = series[-self.series_cap:]
            rseries = list((state.get("rank_ic") or {}).get(lag_key) or [])
            rseries.append(rank_ic)
            state.setdefault("rank_ic", {})[lag_key] = rseries[-self.series_cap:]
            state["observations"] = int(state.get("observations", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.ic",
                    "ic.lag%d" % lag,
                    {
                        "ts": float(p_key),
                        "lag": lag,
                        "ic": ic,
                        "rank_ic": rank_ic,
                        "pairs": len(f_vals),
                        "factor": self.factor_name,
                    },
                    {"body": self.id},
                    ts=float(p_key),
                )
            )
        state["last_computed"] = p_key

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        ts_list = list(new_state.get("ts_list") or [])
        prices = dict(new_state.get("prices") or {})
        factors = dict(new_state.get("factors") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            key = self._ts_key(event.ts)
            if event.kind == "factor.value":
                if self.factor_name and str(payload.get("factor") or "") != self.factor_name:
                    continue
                try:
                    value = float(payload.get("value", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                factors.setdefault(entity_id, {})[key] = value
                continue
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            prices.setdefault(entity_id, {})[key] = close
            if key in ts_list:
                continue
            self._settle(new_state, ts_list, prices, factors, out)
            ts_list.append(key)
            while len(ts_list) > self._keep:
                stale = ts_list.pop(0)
                for table in (prices, factors):
                    for entries in table.values():
                        entries.pop(stale, None)
        new_state["ts_list"] = ts_list
        new_state["prices"] = prices
        new_state["factors"] = factors
        return new_state, out

    def stats(self) -> dict:
        state = self.state or {}
        ic_state = dict(state.get("ic") or {})
        lag1 = list(ic_state.get("1") or [])
        ic_mean = family_a.mean(lag1) if lag1 else 0.0
        ir = 0.0
        if len(lag1) >= 2:
            sd = family_a.std(lag1)
            if sd > 1e-12:
                ir = ic_mean / sd
        decay = {}
        for lag in self.lags:
            series = list(ic_state.get(str(lag)) or [])
            decay[str(lag)] = _round(family_a.mean(series), 6) if series else 0.0
        return {
            "observations": int(state.get("observations", 0)),
            "ic_mean": _round(ic_mean, 6),
            "ir": _round(ir, 6),
            "decay": decay,
            "series": len(lag1),
        }


class CrossSectionNormalizerBody(Body):
    """独立截面归一算子（F-FEAT-3）：factor.value → factor.normalized。

    method：zscore（总体口径 z-score，与因子体内嵌 _cross_section 数学
    逐位一致）、rank（升序 0 基平均名次）、minmax（截面极差归一）。
    因子体的内嵌归一保留不动；本算子是独立的旁路归一能力，默认链上
    factor.normalized 无消费者（advisory），不改变既有信号路径。
    """

    METHODS = ("zscore", "rank", "minmax")

    def __init__(self, body_id="factor.normalizer", label="截面归一",
                 method="zscore"):
        if method not in self.METHODS:
            raise ValueError("归一方法必须是 zscore/rank/minmax: %r" % (method,))
        self.method = str(method)
        super().__init__(
            id=body_id,
            subscribe=["factor.value"],
            produce=["factor.normalized"],
            state={"method": self.method, "values": 0, "last_batch": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.normalized"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        usable = [event for event in events if event.kind == "factor.value"]
        if not usable:
            return new_state, []
        raw = [
            float((event.payload or {}).get("value", 0.0) or 0.0)
            for event in usable
        ]
        if self.method == "rank":
            normalized = family_c.cross_rank(raw)
        elif self.method == "minmax":
            normalized = family_c.cross_minmax(raw)
        else:
            normalized = family_c.cross_zscore(raw)
        out = []
        for event, value in zip(usable, normalized):
            payload = dict(event.payload or {})
            payload["raw"] = _round(float(payload.get("value", 0.0) or 0.0), 8)
            payload["value"] = _round(value)
            payload["normalize"] = self.method
            new_state["values"] = int(new_state.get("values", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.normalized",
                    event.subject,
                    payload,
                    dict(event.meta or {}),
                    ts=event.ts,
                )
            )
        new_state["last_batch"] = {"method": self.method, "count": len(usable)}
        return new_state, out

    def stats(self) -> dict:
        batch = dict(self.state.get("last_batch") or {})
        return {
            "method": str(self.state.get("method", self.method)),
            "values": int(self.state.get("values", 0)),
            "last_batch": {
                "method": str(batch.get("method", self.method)),
                "count": int(batch.get("count", 0)),
            },
        }


class FactorCombinerBody(Body):
    """因子合成（F-FEAT-6）：多因子按权重合成综合打分。

    订阅 factor.value，按 (标的, 因子名) 攒齐权重表内全部因子
    后合成 composite＝Σ w_f×v_f / Σw_f（权重和归一，权重配置
    不要求和恰为 1）。state 保存权重配置；权重表即参与的因子
    清单，权重可固定配置、也可由外部（IC 加权/模型输出）改写
    state 注入。合成事件逐标的流出（factor.composite 子网内
    流：下游消费者为 feature.ml_inference 与 signal.ranking）。
    """

    DEFAULT_WEIGHTS = {"momentum": 0.5, "volatility": 0.5}

    def __init__(self, body_id="factor.combiner", label="因子合成",
                 weights=None):
        rows = self.DEFAULT_WEIGHTS if weights is None else weights
        if not isinstance(rows, dict) or not rows:
            raise ValueError("权重表必须是非空映射: %r" % (rows,))
        self.weights = {}
        for name, weight in rows.items():
            try:
                value = float(weight)
            except (TypeError, ValueError):
                raise ValueError("权重值必须可转 float: %r" % (weight,)) from None
            if not name or value < 0.0 or value != value or value in (
                float("inf"), float("-inf"),
            ):
                raise ValueError("权重配置非法: %r" % ((name, weight),))
            self.weights[str(name)] = value
        if sum(self.weights.values()) <= 0.0:
            raise ValueError("权重和必须为正: %r" % (rows,))
        super().__init__(
            id=body_id,
            subscribe=["factor.value"],
            produce=["factor.composite"],
            state={
                "weights": dict(self.weights),
                "pending": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.composite"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        weights = dict(new_state.get("weights") or self.weights)
        pending = new_state.setdefault("pending", {})
        out = []
        for event in events:
            if event.kind != "factor.value":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            factor = str(payload.get("factor") or "")
            if factor not in weights:
                continue  # 权重表外的因子不参与合成
            slot = pending.setdefault(symbol, {})
            slot[factor] = float(payload.get("value", 0.0) or 0.0)
            if not weights or any(name not in slot for name in weights):
                continue  # 未攒齐全部因子，等待
            total = sum(weights.values())
            composite = sum(weights[name] * slot[name] for name in weights) / total
            del pending[symbol]
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.composite",
                    symbol,
                    {
                        "id": symbol,
                        "factors": dict(slot),
                        "composite": _round(composite),
                        "weights": dict(weights),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "factors": len(self.state.get("weights") or self.weights),
            "pending": len(self.state.get("pending") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class LiquidityEstimatorBody(Body):
    """流动性估计（F-FEAT-10）：Amihud、换手率与价差代理。

    订阅对齐后 bar 与基本面（流通股本）。三指标独立滚动窗口
    均值输出：Amihud＝|收益|/成交额（非流动性，越大越难交易）、
    换手率＝成交量/流通股本、价差代理＝(high-low)/close 振幅
    （bar 无盘口，用振幅近似买卖价差）。前收盘缺失（首条）则
    amihud=None；股本未到则 turnover=None；None 不入窗口。
    """

    def __init__(self, body_id="factor.liquidity", label="流动性估计",
                 window=5):
        self.window = int(window)
        if self.window <= 0:
            raise ValueError("流动性窗口必须为正整数: %r" % (window,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned", "data.fundamental"],
            produce=["factor.liquidity"],
            state={
                "window": self.window,
                "prev_close": {},
                "float_shares": {},
                "amihud": {},
                "turnover": {},
                "spread": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["factor.liquidity"]

    def _roll(self, series, value, window):
        if value is None:
            avg = sum(series) / len(series) if series else None
            return avg
        series.append(float(value))
        if len(series) > window:
            del series[: len(series) - window]
        return sum(series) / len(series)

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        out = []
        for event in events:
            payload = event.payload or {}
            if event.kind == "data.fundamental":
                symbol = str(payload.get("id") or event.subject)
                shares = payload.get("float_shares")
                if shares is not None and float(shares) > 0.0:
                    new_state["float_shares"][symbol] = float(shares)
                continue
            if event.kind != "market.bar.aligned":
                continue
            symbol = str(payload.get("symbol") or payload.get("id") or event.subject)
            close = float(payload.get("close", 0.0) or 0.0)
            high = float(payload.get("high", close) or 0.0)
            low = float(payload.get("low", close) or 0.0)
            volume = float(payload.get("volume", 0.0) or 0.0)
            prev = new_state["prev_close"].get(symbol)
            new_state["prev_close"][symbol] = close
            amihud = None
            if prev is not None and prev > 0.0 and close > 0.0 and volume * close > 0.0:
                amihud = abs(close / prev - 1.0) / (volume * close)
            turnover = None
            shares = float(new_state["float_shares"].get(symbol, 0.0) or 0.0)
            if shares > 0.0:
                turnover = volume / shares
            spread = None
            if close > 0.0:
                spread = (high - low) / close
            avg_amihud = self._roll(new_state["amihud"].setdefault(symbol, []), amihud, window)
            avg_turnover = self._roll(new_state["turnover"].setdefault(symbol, []), turnover, window)
            avg_spread = self._roll(new_state["spread"].setdefault(symbol, []), spread, window)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "factor.liquidity",
                    symbol,
                    {
                        "id": symbol,
                        "amihud": None if avg_amihud is None else _round(avg_amihud),
                        "turnover": None if avg_turnover is None else _round(avg_turnover),
                        "spread": None if avg_spread is None else _round(avg_spread),
                        "window": window,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "symbols": len(self.state.get("prev_close") or {}),
            "float_shares": len(self.state.get("float_shares") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class EventFeatureBody(Body):
    """事件特征（F-FEAT-11）：公告/另类/宏观事件→事件特征。

    三类事件统一抽取事件特征（事件类型标签、情绪分数 sentiment、
    超预期程度 surprise）：公司行为公告按 action 打类型标签与既
    定情绪（dividend +0.5、split +0.2、delisting -1.0）；另类
    数据以 score 为情绪、label 为标签；宏观指标对滚动历史序列
    计 (value-mean)/std 超预期（std<=1e-12 或首见记 0）。state
    保存事件历史（宏观序列窗口）与情绪参数表。
    """

    CA_SENTIMENT = {"dividend": 0.5, "split": 0.2, "delisting": -1.0}

    def __init__(self, body_id="feature.event", label="事件特征",
                 history_window=12):
        self.history_window = int(history_window)
        if self.history_window <= 0:
            raise ValueError("历史窗口必须为正整数: %r" % (history_window,))
        super().__init__(
            id=body_id,
            subscribe=["data.corporate_action", "data.alt", "data.macro"],
            produce=["feature.event"],
            state={
                "history_window": self.history_window,
                "sentiment": dict(self.CA_SENTIMENT),
                "history": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["feature.event"]

    def _surprise(self, new_state, indicator, value):
        window = int(new_state.get("history_window", self.history_window))
        series = new_state["history"].setdefault(indicator, [])
        surprise = 0.0
        if series:
            mean = sum(series) / len(series)
            variance = sum((item - mean) ** 2 for item in series) / len(series)
            std = variance ** 0.5
            if std > 1e-12:
                surprise = (value - mean) / std
        series.append(float(value))
        if len(series) > window:
            del series[: len(series) - window]
        return surprise

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = event.payload or {}
            ts = float(event.ts)
            if event.kind == "data.corporate_action":
                action = str(payload.get("action") or "")
                label = action
                sentiment = float(
                    (new_state.get("sentiment") or {}).get(action, 0.0)
                )
                surprise = 0.0
                subject = str(payload.get("id") or event.subject)
            elif event.kind == "data.alt":
                label = str(payload.get("label") or "")
                sentiment = float(payload.get("score", 0.0) or 0.0)
                surprise = 0.0
                subject = str(payload.get("id") or event.subject)
            elif event.kind == "data.macro":
                indicator = str(payload.get("indicator") or event.subject)
                value = float(payload.get("value", 0.0) or 0.0)
                label = indicator
                sentiment = 0.0
                surprise = self._surprise(new_state, indicator, value)
                subject = indicator
            else:
                continue
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "feature.event",
                    subject,
                    {
                        "id": subject,
                        "type": event.kind,
                        "label": label,
                        "surprise": _round(surprise),
                        "sentiment": _round(sentiment),
                        "as_of": _round(ts),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "history_window": int(self.state.get("history_window", self.history_window)),
            "indicators": len(self.state.get("history") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MLInferenceBody(Body):
    """机器学习推理（F-FEAT-12）：特征向量→模型预测值。

    线性打分模型（stdlib 显式权重，无外部模型文件）：
    prediction＝Σ w_k×x_k＋bias。特征向量从事件 payload 按权重表
    键名提取（factor.composite 的 composite、feature.event 的
    sentiment/surprise），权重表外的键忽略、缺失键记 0。state
    保存模型参数（权重/偏置/版本）；版本号独立管理随事件输出。
    推理是纯函数：同一 (参数, 输入) 必得同一预测，确定可回放。
    """

    DEFAULT_WEIGHTS = {"composite": 0.6, "sentiment": 0.2, "surprise": 0.2}

    def __init__(self, body_id="feature.ml_inference", label="模型推理",
                 weights=None, bias=0.0, version="linear-v1"):
        rows = self.DEFAULT_WEIGHTS if weights is None else weights
        if not isinstance(rows, dict) or not rows:
            raise ValueError("模型权重表必须是非空映射: %r" % (rows,))
        self.weights = {}
        for name, weight in rows.items():
            try:
                value = float(weight)
            except (TypeError, ValueError):
                raise ValueError("模型权重必须可转 float: %r" % (weight,)) from None
            if not name or value != value or value in (float("inf"), float("-inf")):
                raise ValueError("模型权重配置非法: %r" % ((name, weight),))
            self.weights[str(name)] = value
        try:
            self.bias = float(bias)
        except (TypeError, ValueError):
            raise ValueError("偏置必须可转 float: %r" % (bias,)) from None
        if self.bias != self.bias or self.bias in (float("inf"), float("-inf")):
            raise ValueError("偏置配置非法: %r" % (bias,))
        self.version = str(version)
        if not self.version:
            raise ValueError("模型版本不能为空")
        super().__init__(
            id=body_id,
            subscribe=["factor.composite", "feature.event"],
            produce=["feature.prediction"],
            state={
                "weights": dict(self.weights),
                "bias": self.bias,
                "version": self.version,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["feature.prediction"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        weights = dict(new_state.get("weights") or self.weights)
        bias = float(new_state.get("bias", self.bias))
        version = str(new_state.get("version", self.version))
        out = []
        for event in events:
            payload = event.payload or {}
            subject = str(payload.get("id") or event.subject)
            features = {}
            for name in weights:
                if name in payload:
                    try:
                        features[name] = float(payload[name])
                    except (TypeError, ValueError):
                        features[name] = 0.0
            if not features:
                continue  # 事件不含任何模型特征
            prediction = (
                sum(weights[name] * value for name, value in features.items())
                + bias
            )
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "feature.prediction",
                    subject,
                    {
                        "id": subject,
                        "features": features,
                        "prediction": _round(prediction),
                        "version": version,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "version": str(self.state.get("version", self.version)),
            "features": len(self.state.get("weights") or self.weights),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class RankingSignalBody(Body):
    """排序信号（F-SIG-2）：横截面因子值前 N 买入后 N 卖出。

    批内聚合 factor.composite 截面（同标的后到覆盖），截面点名
    不足 top_n＋bottom_n 不出信号；排名由 formulas.family_c.
    cross_rank 计算（升序 0 基平均并列），rank 最高者为前 N 名
    （buy）、最低者为后 N 名（sell）。state 保存当前排名表；
    输出 SignalEvent（signal.ranking 旁路流）。
    feature.prediction（任务 10 G8 接入）：模型预测值＝横截面
    评分（R-F04-142「输入横截面因子值」），同标的后到覆盖
    composite 截面分；无 composite 仅有 prediction 的标的同样
    入截面，排序信号按分排序。
    """

    def __init__(self, body_id="signal.ranking", label="排序信号",
                 top_n=1, bottom_n=1):
        self.top_n = int(top_n)
        self.bottom_n = int(bottom_n)
        if self.top_n <= 0 or self.bottom_n <= 0:
            raise ValueError("前/后 N 必须为正整数: %r/%r" % (top_n, bottom_n))
        super().__init__(
            id=body_id,
            subscribe=["factor.composite", "feature.prediction"],
            produce=["signal.ranking"],
            state={
                "top_n": self.top_n,
                "bottom_n": self.bottom_n,
                "ranks": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.ranking"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        top_n = int(new_state.get("top_n", self.top_n))
        bottom_n = int(new_state.get("bottom_n", self.bottom_n))
        cross = {}
        ts = None
        for event in events:
            if event.kind == "factor.composite":
                score_field = "composite"
            elif event.kind == "feature.prediction":
                score_field = "prediction"
            else:
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            cross[symbol] = float(payload.get(score_field, 0.0) or 0.0)
            ts = float(event.ts)
        if len(cross) < top_n + bottom_n:
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            return new_state, []  # 截面点名不足，不出信号
        symbols = sorted(cross)
        ranks = family_c.cross_rank([cross[s] for s in symbols])
        rank_map = dict(zip(symbols, ranks))
        new_state["ranks"] = dict(rank_map)
        order = sorted(symbols, key=lambda s: (rank_map[s], s))
        winners = order[-top_n:]
        losers = order[:bottom_n]
        out = []
        for symbol, side in [(s, "buy") for s in winners] + [(s, "sell") for s in losers]:
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "signal.ranking",
                    symbol,
                    {
                        "id": symbol,
                        "side": side,
                        "rank": _round(float(rank_map[symbol])),
                        "score": _round(float(cross[symbol])),
                        "top_n": top_n,
                        "bottom_n": bottom_n,
                        "as_of": _round(ts),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "top_n": int(self.state.get("top_n", self.top_n)),
            "bottom_n": int(self.state.get("bottom_n", self.bottom_n)),
            "ranked": len(self.state.get("ranks") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TimingSignalBody(Body):
    """择时信号（F-SIG-3）：宏观＋市场状态→加仓/减仓/空仓。

    与选股信号正交（不碰 factor.value/pool.command 路径）。
    宏观偏置：最新 PMI >50 记 +1、<50 记 -1、未发布记 0。市场
    偏置：批内 bar 收盘均值视为指数，与 window 期 SMA 比较，
    上行 +1、下行 -1、SMA 未满窗 0。综合偏置求和：>0 加仓
    （add）、<0 减仓（reduce）、=0 空仓（flat）。每批（含 bar）
    输出一条择时信号（signal.timing 旁路流）。
    """

    def __init__(self, body_id="signal.timing", label="择时信号",
                 window=5):
        self.window = int(window)
        if self.window <= 0:
            raise ValueError("SMA 窗口必须为正整数: %r" % (window,))
        super().__init__(
            id=body_id,
            subscribe=["data.macro", "market.bar.aligned"],
            produce=["signal.timing"],
            state={
                "window": self.window,
                "latest_pmi": None,
                "closes": [],
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.timing"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        closes = new_state.setdefault("closes", [])
        closes = [float(item) for item in closes]
        out = []
        index = None
        count = 0
        ts = None
        for event in events:
            payload = event.payload or {}
            if event.kind == "data.macro":
                if str(payload.get("indicator") or event.subject) == "pmi":
                    new_state["latest_pmi"] = float(payload.get("value", 0.0) or 0.0)
                continue
            if event.kind != "market.bar.aligned":
                continue
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            index = close if index is None else index + close
            count += 1
            ts = float(event.ts)
        if index is None:
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            return new_state, []  # 本批无有效 bar，不产择时信号
        avg = index / count
        closes.append(avg)
        if len(closes) > window:
            del closes[: len(closes) - window]
        new_state["closes"] = closes
        pmi = new_state.get("latest_pmi")
        macro_bias = 0
        if pmi is not None:
            macro_bias = 1 if float(pmi) > 50.0 else (-1 if float(pmi) < 50.0 else 0)
        sma = sum(closes) / len(closes)
        market_bias = 0
        if len(closes) >= window:
            market_bias = 1 if avg > sma else (-1 if avg < sma else 0)
        total = macro_bias + market_bias
        action = "add" if total > 0 else ("reduce" if total < 0 else "flat")
        new_state["events"] = int(new_state.get("events", 0)) + 1
        out.append(
            new_event(
                "Evt",
                "signal.timing",
                "timing",
                {
                    "id": "timing",
                    "action": action,
                    "macro_bias": macro_bias,
                    "market_bias": market_bias,
                    "index": _round(avg),
                    "sma": _round(sma),
                    "window": window,
                    "as_of": _round(ts),
                },
                {"body": self.id},
                ts=ts,
            )
        )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "latest_pmi": self.state.get("latest_pmi"),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class EventDrivenSignalBody(Body):
    """事件驱动信号（F-SIG-4）：事件特征触发交易，冷却期防重复。

    订阅 feature.event（公告/另类/宏观事件特征）。|情绪|超阈或
    |超预期|超阈即触发：情绪主导方向（>=0 买入、<0 卖出），情绪
    为零时由超预期定向。同一标的冷却期内（距上次触发不足
    cooldown 拍）不重复触发，防止同一事件反复发信号。
    """

    def __init__(self, body_id="signal.event_driven", label="事件驱动信号",
                 sentiment_threshold=0.3, surprise_threshold=1.0, cooldown=3.0):
        self.sentiment_threshold = float(sentiment_threshold)
        self.surprise_threshold = float(surprise_threshold)
        self.cooldown = float(cooldown)
        if self.sentiment_threshold <= 0 or self.sentiment_threshold != self.sentiment_threshold:
            raise ValueError("情绪阈值必须为正数: %r" % (sentiment_threshold,))
        if self.surprise_threshold <= 0 or self.surprise_threshold != self.surprise_threshold:
            raise ValueError("超预期阈值必须为正数: %r" % (surprise_threshold,))
        if self.cooldown < 0 or self.cooldown != self.cooldown:
            raise ValueError("冷却期必须为非负数: %r" % (cooldown,))
        super().__init__(
            id=body_id,
            subscribe=["feature.event"],
            produce=["signal.event_driven"],
            state={
                "sentiment_threshold": self.sentiment_threshold,
                "surprise_threshold": self.surprise_threshold,
                "cooldown": self.cooldown,
                "last_fired": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.event_driven"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        sentiment_gate = float(new_state.get("sentiment_threshold", self.sentiment_threshold))
        surprise_gate = float(new_state.get("surprise_threshold", self.surprise_threshold))
        cooldown = float(new_state.get("cooldown", self.cooldown))
        last_fired = new_state.setdefault("last_fired", {})
        out = []
        for event in events:
            if event.kind != "feature.event":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            sentiment = float(payload.get("sentiment", 0.0) or 0.0)
            surprise = float(payload.get("surprise", 0.0) or 0.0)
            ts = float(event.ts)
            if abs(sentiment) < sentiment_gate and abs(surprise) < surprise_gate:
                continue  # 双阈值均未破，不触发
            previous = last_fired.get(symbol)
            if previous is not None and ts - float(previous) < cooldown:
                continue  # 冷却期内不重复触发
            if abs(sentiment) >= sentiment_gate:
                trigger = "sentiment"
                side = "buy" if sentiment >= 0 else "sell"
            else:
                trigger = "surprise"
                side = "buy" if surprise >= 0 else "sell"
            last_fired[symbol] = ts
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "signal.event_driven",
                    symbol,
                    {
                        "id": symbol,
                        "side": side,
                        "trigger": trigger,
                        "sentiment": _round(sentiment),
                        "surprise": _round(surprise),
                        "cooldown": _round(cooldown),
                        "as_of": _round(ts),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "sentiment_threshold": self.state.get("sentiment_threshold", self.sentiment_threshold),
            "surprise_threshold": self.state.get("surprise_threshold", self.surprise_threshold),
            "cooldown": self.state.get("cooldown", self.cooldown),
            "tracked": len(self.state.get("last_fired") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MeanReversionSignalBody(Body):
    """均值回归信号（F-SIG-5）：偏离均值超阈反向交易。

    滚动窗口内记收盘序列，满窗后按 (close-mean)/std 计偏离度
    z；z＞entry_z 价格过高 → 卖出回归，z＜-entry_z → 买入回归，
    带内不动。std 近零（价格走平）不出信号。state 保存各标的
    均值/标准差/偏离度（序列派生量）。
    """

    def __init__(self, body_id="signal.mean_reversion", label="均值回归信号",
                 window=10, entry_z=1.5):
        self.window = int(window)
        self.entry_z = float(entry_z)
        if self.window <= 0:
            raise ValueError("滚动窗口必须为正整数: %r" % (window,))
        if self.entry_z <= 0 or self.entry_z != self.entry_z or self.entry_z in (float("inf"), float("-inf")):
            raise ValueError("偏离度阈值必须为正有限数: %r" % (entry_z,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.aligned"],
            produce=["signal.mean_reversion"],
            state={
                "window": self.window,
                "entry_z": self.entry_z,
                "closes": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.mean_reversion"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        entry_z = float(new_state.get("entry_z", self.entry_z))
        closes_map = new_state.setdefault("closes", {})
        out = []
        for event in events:
            if event.kind != "market.bar.aligned":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("symbol") or event.subject)
            close = float(payload.get("close", 0.0) or 0.0)
            if close <= 0.0:
                continue
            series = [float(v) for v in closes_map.get(symbol, [])]
            series.append(close)
            if len(series) > window:
                del series[: len(series) - window]
            closes_map[symbol] = series
            if len(series) < window:
                continue  # 未满窗，无均值可依
            mean = sum(series) / len(series)
            var = sum((v - mean) ** 2 for v in series) / len(series)
            std = var ** 0.5
            if std <= 1e-12:
                continue  # 价格走平，偏离度未定义
            z = (close - mean) / std
            if abs(z) < entry_z:
                continue  # 带内不动
            side = "sell" if z > 0 else "buy"
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "signal.mean_reversion",
                    symbol,
                    {
                        "id": symbol,
                        "side": side,
                        "z": _round(z),
                        "mean": _round(mean),
                        "std": _round(std),
                        "close": _round(close),
                        "window": window,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "entry_z": self.state.get("entry_z", self.entry_z),
            "symbols": len(self.state.get("closes") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class SignalSmootherBody(Body):
    """信号平滑（F-SIG-7）：多数表决抑制原始信号抖动。

    订阅 signal.ranking（旁路原始信号），每标的维护历史信号
    窗口；窗口满后按多数表决（移动平均的离散等价）：buy 占多
    数转发 buy、sell 占多数转发 sell，无多数不转发（抑制抖动
    减少换手）。state 保存历史信号窗口。
    """

    def __init__(self, body_id="signal.smoother", label="信号平滑",
                 window=3):
        self.window = int(window)
        if self.window <= 0:
            raise ValueError("平滑窗口必须为正整数: %r" % (window,))
        super().__init__(
            id=body_id,
            subscribe=["signal.ranking"],
            produce=["signal.smoothed"],
            state={
                "window": self.window,
                "history": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.smoothed"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        history = new_state.setdefault("history", {})
        out = []
        for event in events:
            if event.kind != "signal.ranking":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            side = str(payload.get("side", "buy"))
            if side not in ("buy", "sell"):
                continue  # 未知方向不入窗
            series = [str(v) for v in history.get(symbol, [])]
            series.append(side)
            if len(series) > window:
                del series[: len(series) - window]
            history[symbol] = series
            if len(series) < window:
                continue  # 未满窗不平滑
            buys = sum(1 for v in series if v == "buy")
            sells = len(series) - buys
            if buys == sells:
                continue  # 无多数，抑制抖动
            smoothed = "buy" if buys > sells else "sell"
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "signal.smoothed",
                    symbol,
                    {
                        "id": symbol,
                        "side": smoothed,
                        "window": window,
                        "votes": {"buy": buys, "sell": sells},
                        "score": payload.get("score"),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": int(self.state.get("window", self.window)),
            "tracked": len(self.state.get("history") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class SignalConflictResolverBody(Body):
    """信号冲突消解（F-SIG-8）：多信号源加权投票出统一信号。

    订阅 signal.ranking（选股）、signal.timing（择时）、
    signal.event_driven（事件驱动）与 signal.mean_reversion（均值
    回归）四源，方向折分：buy/add→+1、sell/reduce→-1、flat→0。批内
    加权求和（择时权重更高——管仓位的优先于管选股的），正出 buy、
    负出 sell、恰抵消出 flat；批内无信号不输出。state 保存
    优先级（权重）配置与投票规则。
    """

    DIRECTION = {"buy": 1.0, "add": 1.0, "sell": -1.0, "reduce": -1.0, "flat": 0.0}

    DEFAULT_WEIGHTS = {"signal.ranking": 1.0, "signal.timing": 2.0,
                       "signal.event_driven": 1.0, "signal.mean_reversion": 1.0}

    def __init__(self, body_id="signal.conflict_resolver", label="信号冲突消解",
                 weights=None):
        rows = self.DEFAULT_WEIGHTS if weights is None else weights
        if not isinstance(rows, dict) or not rows:
            raise ValueError("信号源权重表必须是非空映射: %r" % (rows,))
        self.weights = {}
        for source, weight in rows.items():
            try:
                value = float(weight)
            except (TypeError, ValueError):
                raise ValueError("信号源权重必须可转 float: %r" % (weight,)) from None
            if value != value or value in (float("inf"), float("-inf")):
                raise ValueError("信号源权重非法: %r" % ((source, weight),))
            self.weights[str(source)] = value
        super().__init__(
            id=body_id,
            subscribe=["signal.ranking", "signal.timing",
                       "signal.event_driven", "signal.mean_reversion"],
            produce=["signal.resolved"],
            state={
                "weights": dict(self.weights),
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.resolved"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        weights = dict(new_state.get("weights") or self.weights)
        votes = {}
        total = 0.0
        ts = None
        for event in events:
            payload = event.payload or {}
            side_text = str(payload.get("side") or payload.get("action") or "")
            direction = self.DIRECTION.get(side_text)
            if direction is None:
                continue  # 未知方向不投票（ranking 用 side、timing 用 action）
            weight = float(weights.get(event.kind, 0.0))
            total += direction * weight
            votes[event.kind] = votes.get(event.kind, 0.0) + direction
            ts = float(event.ts)
        if not votes:
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            return new_state, []  # 本批无有效信号，不消解
        side = "buy" if total > 0 else ("sell" if total < 0 else "flat")
        new_state["events"] = int(new_state.get("events", 0)) + 1
        out = [
            new_event(
                "Evt",
                "signal.resolved",
                "resolved",
                {
                    "id": "resolved",
                    "side": side,
                    "score": _round(total),
                    "sources": {k: _round(v) for k, v in votes.items()},
                    "as_of": _round(ts),
                },
                {"body": self.id},
                ts=ts,
            )
        ]
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "sources": len(self.state.get("weights") or self.weights),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class SignalDecayBody(Body):
    """信号衰减（F-SIG-9）：持有越久信号越弱，过期强制退出。

    订阅 signal.smoothed（平滑后信号），按信号年龄指数衰减：
    strength＝0.5^(age/half_life)。新信号或方向翻转重置年龄、
    满强度转发；同向持有按龄衰减转发；衰减到 min_strength 以
    下改发 exit（强制换手/退出）。state 保存信号年龄表。
    """

    def __init__(self, body_id="signal.decay", label="信号衰减",
                 half_life=10.0, min_strength=0.1):
        self.half_life = float(half_life)
        self.min_strength = float(min_strength)
        if self.half_life <= 0 or self.half_life != self.half_life:
            raise ValueError("半衰期必须为正数: %r" % (half_life,))
        if not 0 < self.min_strength < 1:
            raise ValueError("失效强度阈值必须在 (0,1) 开区间: %r" % (min_strength,))
        super().__init__(
            id=body_id,
            subscribe=["signal.smoothed"],
            produce=["signal.decayed"],
            state={
                "half_life": self.half_life,
                "min_strength": self.min_strength,
                "ages": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["signal.decayed"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        half_life = float(new_state.get("half_life", self.half_life))
        min_strength = float(new_state.get("min_strength", self.min_strength))
        ages = new_state.setdefault("ages", {})
        out = []
        for event in events:
            if event.kind != "signal.smoothed":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            side = str(payload.get("side", "buy"))
            ts = float(event.ts)
            record = ages.get(symbol)
            if record is None or str(record.get("side")) != side:
                age = 0.0  # 新信号或方向翻转：重置年龄
            else:
                age = max(0.0, ts - float(record.get("since", ts)))
            ages[symbol] = {"side": side, "since": ts - age}
            strength = 0.5 ** (age / half_life)
            emitted = "exit" if strength < min_strength else side
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "signal.decayed",
                    symbol,
                    {
                        "id": symbol,
                        "side": emitted,
                        "strength": _round(strength),
                        "age": _round(age),
                        "half_life": _round(half_life),
                        "as_of": _round(ts),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "half_life": self.state.get("half_life", self.half_life),
            "min_strength": self.state.get("min_strength", self.min_strength),
            "tracked": len(self.state.get("ages") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class ConstraintHandlerBody(Body):
    """约束处理（F-PORT-3）：目标权重越限投影回约束集。

    订阅 portfolio.target（原始权重），维护滚动目标权重表；
    单票权重超过上限时做投影：先逐票截顶，截下的余量按剩余
    空间比例重分给未触顶标的（总权重守恒），输出满足约束的
    权重。state 保存约束配置（单票上限）。advisory 旁路，
    不改 risk.gate 主链语义。
    """

    def __init__(self, body_id="portfolio.constraint_handler", label="约束处理",
                 max_weight=0.15):
        self.max_weight = float(max_weight)
        if not 0.0 < self.max_weight <= 1.0:
            raise ValueError("单票权重上限必须在 (0,1]: %r" % (max_weight,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["portfolio.constrained"],
            state={
                "max_weight": self.max_weight,
                "weights": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.constrained"]

    @staticmethod
    def _project(weights, cap):
        """逐票截顶＋余量按剩余空间比例重分。

        重分受剩余空间约束（分配后不超上限）；原权重为零的
        清仓目标不承接余量（保持清仓语义）；全表触顶后余量
        只能丢弃（约束集内总量已达上界）。
        """
        items = {
            symbol: max(0.0, min(float(weight), cap))
            for symbol, weight in weights.items()
        }
        excess = sum(
            max(0.0, float(weight) - cap)
            for weight in weights.values()
        )
        while excess > 1e-12:
            headroom = {
                symbol: cap - value
                for symbol, value in items.items()
                if cap - value > 1e-12
                and float(weights.get(symbol, 0.0)) > 1e-12
            }
            room_total = sum(headroom.values())
            if room_total <= 1e-12:
                break
            allocated = min(excess, room_total)
            for symbol, room in headroom.items():
                items[symbol] += allocated * (room / room_total)
            excess -= allocated
        return items

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        cap = float(new_state.get("max_weight", self.max_weight))
        weights = dict(new_state.get("weights") or {})
        out = []
        for event in events:
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = float(payload.get("weight", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            weights[symbol] = max(0.0, weight)
            new_state["weights"] = weights
            projected = self._project(weights, cap)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            for name, value in sorted(projected.items()):
                out.append(
                    new_event(
                        "Evt",
                        "portfolio.constrained",
                        name,
                        {
                            "id": name,
                            "weight": _round(value),
                            "original": _round(weights.get(name, 0.0)),
                            "cap": _round(cap),
                            "clipped": weights.get(name, 0.0) > cap + 1e-12,
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "max_weight": self.state.get("max_weight", self.max_weight),
            "symbols": len(self.state.get("weights") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class RebalanceSchedulerBody(Body):
    """再平衡调度（F-PORT-4）：定期/阈值决定何时再平衡。

    订阅 portfolio.target（目标权重），对每标的维护上次调度
    权重与上次再平衡时间：距上次再平衡满 interval 定期触发
    （periodic），或单标的权重偏离上次调度值达 drift_threshold
    阈值触发（threshold）。频繁再平衡增成本、太少偏离目标，
    两规则结合。state 保存上次再平衡时间与偏离度。advisory
    旁路，不改主链。
    """

    def __init__(self, body_id="portfolio.rebalance_scheduler", label="再平衡调度",
                 interval=20.0, drift_threshold=0.05):
        self.interval = float(interval)
        self.drift_threshold = float(drift_threshold)
        if self.interval <= 0 or self.interval != self.interval:
            raise ValueError("再平衡间隔必须为正数: %r" % (interval,))
        if self.drift_threshold < 0 or self.drift_threshold != self.drift_threshold:
            raise ValueError("偏离阈值必须为非负数: %r" % (drift_threshold,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["portfolio.rebalance"],
            state={
                "interval": self.interval,
                "drift_threshold": self.drift_threshold,
                "last_rebalance": 0.0,
                "prev_weights": {},
                "rebalances": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.rebalance"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        interval = float(new_state.get("interval", self.interval))
        threshold = float(new_state.get("drift_threshold", self.drift_threshold))
        prev_weights = dict(new_state.get("prev_weights") or {})
        last_rebalance = float(new_state.get("last_rebalance", 0.0))
        rebalances = int(new_state.get("rebalances", 0))
        out = []
        for event in events:
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = float(payload.get("weight", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            weight = max(0.0, weight)
            ts = float(event.ts)
            previous = prev_weights.get(symbol)
            drift = abs(weight) if previous is None else abs(weight - float(previous))
            trigger = None
            if ts - last_rebalance >= interval:
                trigger = "periodic"  # 定期：距上次再平衡满间隔
            elif drift >= threshold:
                trigger = "threshold"  # 阈值：单标的偏离超阈
            if trigger is not None:
                since_last = max(0.0, ts - last_rebalance)  # 距上次再平衡时长
                rebalances += 1
                new_state["rebalances"] = rebalances
                last_rebalance = ts
                new_state["last_rebalance"] = _round(ts)
                new_state["events"] = int(new_state.get("events", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "portfolio.rebalance",
                        symbol,
                        {
                            "id": symbol,
                            "weight": _round(weight),
                            "trigger": trigger,
                            "drift": _round(drift),
                            "since_last": _round(since_last),
                            "as_of": _round(ts),
                        },
                        {"body": self.id},
                        ts=ts,
                    )
                )
            prev_weights[symbol] = weight
        new_state["prev_weights"] = prev_weights
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "interval": self.state.get("interval", self.interval),
            "drift_threshold": self.state.get("drift_threshold", self.drift_threshold),
            "rebalances": int(self.state.get("rebalances", 0)),
            "last_rebalance": self.state.get("last_rebalance", 0.0),
            "tracked": len(self.state.get("prev_weights") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class CashManagerBody(Body):
    """现金管理（F-PORT-5）：预留现金比例，组合不满仓。

    订阅 portfolio.target（目标权重），按 cash_ratio 预留现金
    应对赎回与保证金：每标的投资权重＝目标权重×(1−预留比例)，
    现金腿＝预留比例。输出含现金仓位的权重。state 保存预留
    现金比例与投资比例。advisory 旁路，不改 position.book 的
    现金余额语义（F-POS-4 同域不同体）。
    """

    def __init__(self, body_id="portfolio.cash_manager", label="现金管理",
                 cash_ratio=0.05):
        self.cash_ratio = float(cash_ratio)
        if not 0.0 <= self.cash_ratio < 1.0 or self.cash_ratio != self.cash_ratio:
            raise ValueError("预留现金比例必须在 [0,1): %r" % (cash_ratio,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["portfolio.cash_adjusted"],
            state={
                "cash_ratio": self.cash_ratio,
                "invested_ratio": _round(1.0 - self.cash_ratio),
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.cash_adjusted"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        cash_ratio = float(new_state.get("cash_ratio", self.cash_ratio))
        invested_ratio = max(0.0, 1.0 - cash_ratio)
        new_state["invested_ratio"] = _round(invested_ratio)
        out = []
        for event in events:
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = float(payload.get("weight", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            new_state["events"] = int(new_state.get("events", 0)) + 1
            payload_out = {
                "id": symbol,
                "weight": _round(max(0.0, weight) * invested_ratio),
                "original": _round(max(0.0, weight)),
                "cash_ratio": _round(cash_ratio),
                "cash_weight": _round(max(0.0, weight) * cash_ratio),
                "invested_ratio": _round(invested_ratio),
                "as_of": _round(float(event.ts)),
            }
            out.append(
                new_event(
                    "Evt",
                    "portfolio.cash_adjusted",
                    symbol,
                    payload_out,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "cash_ratio": self.state.get("cash_ratio", self.cash_ratio),
            "invested_ratio": self.state.get("invested_ratio", _round(1.0 - self.cash_ratio)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class StrategyAllocatorBody(Body):
    """多策略资金分配（F-PORT-6）：按风险平价或动量分配子策略。

    订阅 signal.resolved ＋ signal.decayed 两个子策略信号源，
    各源信号折算成有向分数（resolved 取投票分；decayed 取
    衰减强度×方向），维护 window 窗口内的子策略历史表现：
    - risk_parity：按各源分数波动（总体标准差）倒数分配，
      波动小的子策略多得资金；
    - momentum：按各源窗口均值（动量）分配，仅正动量参与，
      全负时均分。
    warmup 样本不足时均分。state 保存子策略历史表现与最新
    分配。advisory 旁路，不改主链。
    """

    METHODS = ("risk_parity", "momentum")

    def __init__(self, body_id="portfolio.strategy_allocator", label="多策略资金分配",
                 method="risk_parity", window=12, warmup=3):
        self.method = str(method)
        self.window = int(window)
        self.warmup = int(warmup)
        if self.method not in self.METHODS:
            raise ValueError("分配方法必须是 %s: %r" % ("/".join(self.METHODS), method,))
        if self.window <= 0:
            raise ValueError("历史窗口必须为正整数: %r" % (window,))
        if self.warmup <= 0:
            raise ValueError("预热样本数必须为正整数: %r" % (warmup,))
        super().__init__(
            id=body_id,
            subscribe=["signal.resolved", "signal.decayed"],
            produce=["portfolio.strategy_alloc"],
            state={
                "method": self.method,
                "window": self.window,
                "warmup": self.warmup,
                "history": {},
                "allocations": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.strategy_alloc"]

    @staticmethod
    def _score(event):
        """信号事件→有向分数：resolved 投票分；decayed 强度×方向。"""
        payload = event.payload or {}
        kind = event.kind
        if kind == "signal.resolved":
            try:
                return float(payload.get("score", 0.0) or 0.0)
            except (TypeError, ValueError):
                return 0.0
        if kind == "signal.decayed":
            try:
                strength = float(payload.get("strength", 0.0) or 0.0)
            except (TypeError, ValueError):
                strength = 0.0
            side = str(payload.get("side") or "")
            if side == "buy":
                return strength
            if side == "sell":
                return -strength
            return 0.0  # exit/flat：零分
        return 0.0

    @classmethod
    def _allocate(cls, history, method, warmup):
        """按 method 计算各子策略分配比例（和为 1）。"""
        sources = sorted(history)
        if not sources:
            return {}
        equal = {source: _round(1.0 / len(sources)) for source in sources}
        if any(len(history[source]) < warmup for source in sources):
            return equal  # 预热不足：均分
        if method == "momentum":
            momenta = {
                source: sum(history[source]) / len(history[source])
                for source in sources
            }
            positive = {s: m for s, m in momenta.items() if m > 0.0}
            if not positive:
                return equal  # 全负动量：均分
            total = sum(positive.values())
            return {
                s: _round(positive.get(s, 0.0) / total) for s in sources
            }
        # risk_parity：波动倒数分配
        inverse = {}
        for source in sources:
            scores = history[source]
            mean = sum(scores) / len(scores)
            variance = sum((value - mean) ** 2 for value in scores) / len(scores)
            inverse[source] = 1.0 / max(variance ** 0.5, 1e-9)
        total = sum(inverse.values())
        return {s: _round(w / total) for s, w in inverse.items()}

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        method = str(new_state.get("method", self.method))
        window = int(new_state.get("window", self.window))
        warmup = int(new_state.get("warmup", self.warmup))
        history = dict(new_state.get("history") or {})
        out = []
        for event in events:
            if event.kind not in ("signal.resolved", "signal.decayed"):
                continue
            source = event.kind
            scores = list(history.get(source) or [])
            scores.append(self._score(event))
            history[source] = scores[-window:]
            allocations = self._allocate(history, method, warmup)
            new_state["history"] = history
            new_state["allocations"] = allocations
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "portfolio.strategy_alloc",
                    source,
                    {
                        "id": source,
                        "allocations": dict(allocations),
                        "method": method,
                        "samples": {s: len(history[s]) for s in sorted(history)},
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "method": self.state.get("method", self.method),
            "window": self.state.get("window", self.window),
            "warmup": self.state.get("warmup", self.warmup),
            "sources": len(self.state.get("history") or {}),
            "allocations": dict(self.state.get("allocations") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TargetPositionGeneratorBody(Body):
    """目标持仓生成（F-PORT-7）：权重→目标股数（整手换算）。

    订阅 portfolio.target（目标权重＋当前价格）与
    position.snapshot（组合净值 equity）：目标市值＝净值×权重，
    股数＝目标市值/价格，再按最小交易单位（整手 board_lot）
    向下取整到整手。差额下单语义由 F-ORD-1 承担，本体只做
    权重→股数换算。state 保存组合净值。advisory 旁路。
    """

    def __init__(self, body_id="portfolio.target_position", label="目标持仓生成",
                 board_lot=100):
        self.board_lot = int(board_lot)
        if self.board_lot <= 0:
            raise ValueError("整手单位必须为正整数: %r" % (board_lot,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target", "position.snapshot"],
            produce=["portfolio.target_position"],
            state={
                "board_lot": self.board_lot,
                "nav": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.target_position"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        lot = int(new_state.get("board_lot", self.board_lot))
        out = []
        for event in events:
            if event.kind == "position.snapshot":
                payload = event.payload or {}
                try:
                    equity = float(payload.get("equity", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                if equity > 0.0:
                    new_state["nav"] = _round(equity)  # 组合净值
                continue
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = float(payload.get("weight", 0.0) or 0.0)
                price = float(payload.get("price", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            nav = float(new_state.get("nav", 0.0))
            if nav <= 0.0 or price <= 0.0:
                continue  # 净值或价格未就绪
            target_value = nav * max(0.0, weight)
            raw_shares = target_value / price
            shares = int(raw_shares // lot) * lot  # 整手向下取整
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "portfolio.target_position",
                    symbol,
                    {
                        "id": symbol,
                        "weight": _round(max(0.0, weight)),
                        "price": _round(price),
                        "nav": _round(nav),
                        "target_value": _round(target_value),
                        "shares": int(shares),
                        "board_lot": lot,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "board_lot": self.state.get("board_lot", self.board_lot),
            "nav": self.state.get("nav", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class ConcentrationLimitBody(Body):
    """集中度限制（F-RISK-2）：HHI＋前 N 大占比双闸。

    订阅 portfolio.target（目标权重），维护滚动目标权重表，
    每次更新后评估集中度：归一 HHI＝Σw²/(Σw)²、前 top_n 大
    权重占比。任一超限即拦截（passed=False）。防止组合过度集
    中在少数标的。state 保存集中度指标与检查计数。advisory
    旁路，不改 risk.gate 主链。
    """

    def __init__(self, body_id="risk.concentration_limit", label="集中度限制",
                 hhi_limit=0.30, top_n=2, top_limit=0.60):
        self.hhi_limit = float(hhi_limit)
        self.top_n = int(top_n)
        self.top_limit = float(top_limit)
        if not 0.0 < self.hhi_limit <= 1.0 or self.hhi_limit != self.hhi_limit:
            raise ValueError("HHI 上限必须在 (0,1]: %r" % (hhi_limit,))
        if self.top_n <= 0:
            raise ValueError("前 N 大数量必须为正整数: %r" % (top_n,))
        if not 0.0 < self.top_limit <= 1.0 or self.top_limit != self.top_limit:
            raise ValueError("前 N 大占比上限必须在 (0,1]: %r" % (top_limit,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["risk.concentration_check"],
            state={
                "hhi_limit": self.hhi_limit,
                "top_n": self.top_n,
                "top_limit": self.top_limit,
                "weights": {},
                "checks": 0,
                "blocks": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.concentration_check"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        hhi_limit = float(new_state.get("hhi_limit", self.hhi_limit))
        top_n = int(new_state.get("top_n", self.top_n))
        top_limit = float(new_state.get("top_limit", self.top_limit))
        weights = dict(new_state.get("weights") or {})
        out = []
        for event in events:
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
            except (TypeError, ValueError):
                continue
            weights[symbol] = weight
            new_state["weights"] = weights
            total = sum(weights.values())
            if total <= 0.0:
                continue  # 全空目标：无可评估集中度
            hhi = sum(w * w for w in weights.values()) / (total * total)
            ordered = sorted(weights.values(), reverse=True)
            top_ratio = sum(ordered[:top_n]) / total
            passed = hhi <= hhi_limit and top_ratio <= top_limit
            new_state["checks"] = int(new_state.get("checks", 0)) + 1
            if not passed:
                new_state["blocks"] = int(new_state.get("blocks", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.concentration_check",
                    symbol,
                    {
                        "id": symbol,
                        "passed": bool(passed),
                        "hhi": _round(hhi),
                        "hhi_limit": _round(hhi_limit),
                        "top_ratio": _round(top_ratio),
                        "top_limit": _round(top_limit),
                        "top_n": top_n,
                        "symbols": len(weights),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "hhi_limit": self.state.get("hhi_limit", self.hhi_limit),
            "top_n": self.state.get("top_n", self.top_n),
            "top_limit": self.state.get("top_limit", self.top_limit),
            "symbols": len(self.state.get("weights") or {}),
            "checks": int(self.state.get("checks", 0)),
            "blocks": int(self.state.get("blocks", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class IndustryExposureLimitBody(Body):
    """行业敞口限制（F-RISK-3）：行业聚合占比上限。

    订阅 portfolio.target（目标权重），按 industry_map 把标的
    聚合到行业（缺省行业"其他"），每次权重更新后重算行业敞口
    ＝行业权重和/总权重，最差行业敞口超过 limit 即拦截。防止
    组合押注单一行业。行业分类由配置注入（F-DATA-7 不在链上，
    无数据源可订阅）。state 保存行业敞口。advisory 旁路。
    """

    def __init__(self, body_id="risk.industry_limit", label="行业敞口限制",
                 limit=0.60, industry_map=None):
        self.limit = float(limit)
        if not 0.0 < self.limit <= 1.0 or self.limit != self.limit:
            raise ValueError("行业敞口上限必须在 (0,1]: %r" % (limit,))
        self.industry_map = dict(industry_map or {})
        if not all(isinstance(k, str) and isinstance(v, str)
                   for k, v in self.industry_map.items()):
            raise ValueError("行业映射必须是字符串到字符串: %r" % (industry_map,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["risk.industry_check"],
            state={
                "limit": self.limit,
                "industry_map": dict(self.industry_map),
                "weights": {},
                "industries": {},
                "checks": 0,
                "blocks": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.industry_check"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        limit = float(new_state.get("limit", self.limit))
        industry_map = dict(new_state.get("industry_map") or {})
        weights = dict(new_state.get("weights") or {})
        out = []
        for event in events:
            if event.kind != "portfolio.target":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                weight = max(0.0, float(payload.get("weight", 0.0) or 0.0))
            except (TypeError, ValueError):
                continue
            weights[symbol] = weight
            new_state["weights"] = weights
            total = sum(weights.values())
            if total <= 0.0:
                continue  # 全空目标：无可评估敞口
            industries = {}
            for sym, w in weights.items():
                industry = str(industry_map.get(sym, "其他"))
                industries[industry] = industries.get(industry, 0.0) + w
            exposures = {
                industry: w / total for industry, w in industries.items()
            }
            worst_industry = max(exposures, key=exposures.get)
            worst = exposures[worst_industry]
            passed = worst <= limit
            new_state["industries"] = {
                industry: _round(value) for industry, value in exposures.items()
            }
            new_state["checks"] = int(new_state.get("checks", 0)) + 1
            if not passed:
                new_state["blocks"] = int(new_state.get("blocks", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.industry_check",
                    symbol,
                    {
                        "id": symbol,
                        "industry": str(industry_map.get(symbol, "其他")),
                        "passed": bool(passed),
                        "worst_industry": worst_industry,
                        "worst_exposure": _round(worst),
                        "limit": _round(limit),
                        "exposures": {
                            industry: _round(value)
                            for industry, value in exposures.items()
                        },
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "limit": self.state.get("limit", self.limit),
            "symbols": len(self.state.get("weights") or {}),
            "industries": dict(self.state.get("industries") or {}),
            "checks": int(self.state.get("checks", 0)),
            "blocks": int(self.state.get("blocks", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class VolatilityTargetingBody(Body):
    """波动率目标（F-RISK-5）：按当前波动率缩放仓位系数。

    订阅 factor.value（只取 factor=="volatility" 的批次，raw 为
    VolatilityFactorBody 计算的原始滚动标准差；本体的仓位缩放
    不复用其计算，仅消费输出——同域不同层互不复用）。仓位缩
    放系数＝目标波动率/当前波动率，夹在 [min_scale, max_scale]：
    波动高降仓、低加仓，使组合波动稳定在目标水平。当前波动率
    为零视为无信息满配。state 保存目标与当前波动率。advisory
    旁路（risk_weight 语义归 risk.gate 主链，本体系数不改实际
    权重）。
    """

    def __init__(self, body_id="risk.volatility_targeting", label="波动率目标",
                 target_vol=0.15, max_scale=2.0, min_scale=0.1):
        self.target_vol = float(target_vol)
        self.max_scale = float(max_scale)
        self.min_scale = float(min_scale)
        if self.target_vol <= 0.0 or self.target_vol != self.target_vol:
            raise ValueError("目标波动率必须为正: %r" % (target_vol,))
        if self.max_scale <= 0.0 or self.max_scale != self.max_scale:
            raise ValueError("缩放上限必须为正: %r" % (max_scale,))
        if self.min_scale < 0.0 or self.min_scale != self.min_scale:
            raise ValueError("缩放下限必须非负: %r" % (min_scale,))
        if self.min_scale > self.max_scale:
            raise ValueError("缩放下限不得大于上限: %r > %r" % (min_scale, max_scale))
        super().__init__(
            id=body_id,
            subscribe=["factor.value"],
            produce=["risk.vol_target"],
            state={
                "target_vol": self.target_vol,
                "max_scale": self.max_scale,
                "min_scale": self.min_scale,
                "current_vol": 0.0,
                "scale": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.vol_target"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        target_vol = float(new_state.get("target_vol", self.target_vol))
        max_scale = float(new_state.get("max_scale", self.max_scale))
        min_scale = float(new_state.get("min_scale", self.min_scale))
        out = []
        for event in events:
            payload = event.payload or {}
            if str(payload.get("factor") or "") != "volatility":
                continue
            symbol = str(payload.get("id") or event.subject)
            try:
                current = float(payload.get("raw", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if current < 0.0:
                continue
            scale = max_scale if current <= 0.0 else min(
                max(target_vol / current, min_scale), max_scale
            )
            new_state["current_vol"] = _round(current, 8)
            new_state["scale"] = _round(scale)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.vol_target",
                    symbol,
                    {
                        "id": symbol,
                        "target_vol": _round(target_vol, 8),
                        "current_vol": _round(current, 8),
                        "scale": _round(scale),
                        "max_scale": _round(max_scale),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "target_vol": self.state.get("target_vol", self.target_vol),
            "current_vol": self.state.get("current_vol", 0.0),
            "scale": self.state.get("scale", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class LiquidityRiskBody(Body):
    """流动性风控（F-RISK-6）：持仓不得超过市场成交量的参与上限。

    订阅 portfolio.target_position（F-PORT-7 的目标股数）与
    market.bar.clean（经 XPROC 路由进 proc_b 的最新成交量）：
    目标股数超过 成交量×max_participation 即缩量拦截，防止进
    得去出不来。bar 未到（无该标的成交量）时挂起不评估。与
    LiquidityEstimatorBody（流动性估计）互不复用——那是估计器
    产指标，本体检控只消费市场量。state 保存最新成交量与挂起
    计数。advisory 旁路。
    """

    def __init__(self, body_id="risk.liquidity", label="流动性风控",
                 max_participation=0.10):
        self.max_participation = float(max_participation)
        if not 0.0 < self.max_participation <= 1.0 or self.max_participation != self.max_participation:
            raise ValueError("参与上限必须在 (0,1]: %r" % (max_participation,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target_position", "market.bar.clean"],
            produce=["risk.liquidity_check"],
            state={
                "max_participation": self.max_participation,
                "volumes": {},
                "checks": 0,
                "scaled": 0,
                "pending": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.liquidity_check"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        max_participation = float(new_state.get("max_participation", self.max_participation))
        volumes = dict(new_state.get("volumes") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "market.bar.clean":
                try:
                    volume = float(payload.get("volume", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                if volume > 0.0:
                    volumes[symbol] = volume
                    new_state["volumes"] = volumes
                continue
            if event.kind != "portfolio.target_position":
                continue
            try:
                shares = int(payload.get("shares", 0) or 0)
            except (TypeError, ValueError):
                continue
            volume = float(volumes.get(symbol, 0.0) or 0.0)
            if volume <= 0.0:
                new_state["pending"] = int(new_state.get("pending", 0)) + 1
                continue  # 市场量未就绪：挂起
            cap = int(volume * max_participation)
            passed = shares <= cap
            new_state["checks"] = int(new_state.get("checks", 0)) + 1
            if not passed:
                new_state["scaled"] = int(new_state.get("scaled", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.liquidity_check",
                    symbol,
                    {
                        "id": symbol,
                        "passed": bool(passed),
                        "action": "pass" if passed else "scale",
                        "shares": int(shares),
                        "volume": _round(volume),
                        "cap": int(cap),
                        "max_participation": _round(max_participation),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "max_participation": self.state.get("max_participation", self.max_participation),
            "symbols": len(self.state.get("volumes") or {}),
            "checks": int(self.state.get("checks", 0)),
            "scaled": int(self.state.get("scaled", 0)),
            "pending": int(self.state.get("pending", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class CorrelationRiskBody(Body):
    """相关性风控（F-RISK-7）：滚动收益相关矩阵，高相关限新仓。

    订阅 market.bar.clean（经 XPROC 路由进 proc_b）：维护各标
    的 window 期收盘价窗口，价格转对数收益后按对计算 Pearson
    相关系数；最大 |r| 超过 threshold 即告警（高度相关的持仓
    实际风险远大于表面分散）。两标的样本齐 window 才成对评估。
    state 保存价格窗口与最差相关对。advisory 旁路。
    """

    def __init__(self, body_id="risk.correlation", label="相关性风控",
                 window=20, threshold=0.85):
        self.window = int(window)
        self.threshold = float(threshold)
        if self.window <= 1:
            raise ValueError("相关窗口必须大于 1: %r" % (window,))
        if not 0.0 < self.threshold <= 1.0 or self.threshold != self.threshold:
            raise ValueError("相关阈值必须在 (0,1]: %r" % (threshold,))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["risk.correlation_check"],
            state={
                "window": self.window,
                "threshold": self.threshold,
                "closes": {},
                "max_corr": 0.0,
                "worst": {},
                "checks": 0,
                "alerts": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.correlation_check"]

    @staticmethod
    def _returns(series):
        """收盘价序列→对数收益序列（长度减一）。"""
        return [
            math.log(series[i] / series[i - 1])
            for i in range(1, len(series))
            if series[i - 1] > 0.0 and series[i] > 0.0
        ]

    @classmethod
    def _pearson(cls, xs, ys):
        """Pearson 相关系数；零方差返回 0。"""
        pairs = list(zip(xs, ys))
        n = len(pairs)
        if n < 2:
            return 0.0
        mean_x = sum(x for x, _ in pairs) / n
        mean_y = sum(y for _, y in pairs) / n
        dx = [x - mean_x for x, _ in pairs]
        dy = [y - mean_y for _, y in pairs]
        denom = math.sqrt(sum(v * v for v in dx) * sum(v * v for v in dy))
        if denom <= 0.0:
            return 0.0
        return sum(a * b for a, b in zip(dx, dy)) / denom

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        threshold = float(new_state.get("threshold", self.threshold))
        closes = dict(new_state.get("closes") or {})
        out = []
        for event in events:
            if event.kind != "market.bar.clean":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            history = list(closes.get(symbol) or [])
            history.append(close)
            closes[symbol] = history[-window:]
            new_state["closes"] = closes
            new_state["events"] = int(new_state.get("events", 0)) + 1
            # 全对评估：两标的收盘样本齐 window 才成对
            ready = [s for s, series in closes.items() if len(series) >= window]
            if len(ready) < 2:
                continue
            max_corr = 0.0
            worst = {}
            for i in range(len(ready)):
                for j in range(i + 1, len(ready)):
                    a, b = sorted([ready[i], ready[j]])
                    xs = self._returns(closes[a][-window:])
                    ys = self._returns(closes[b][-window:])
                    corr = abs(self._pearson(xs, ys))
                    if corr > max_corr:
                        max_corr = corr
                        worst = {"a": a, "b": b, "corr": corr}
            passed = max_corr <= threshold
            new_state["max_corr"] = _round(max_corr, 8)
            new_state["worst"] = dict(worst)
            new_state["checks"] = int(new_state.get("checks", 0)) + 1
            if not passed:
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.correlation_check",
                    symbol,
                    {
                        "id": symbol,
                        "passed": bool(passed),
                        "max_corr": _round(max_corr, 8),
                        "threshold": _round(threshold),
                        "worst": dict(worst),
                        "evaluated": len(ready),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "window": self.state.get("window", self.window),
            "threshold": self.state.get("threshold", self.threshold),
            "symbols": len(self.state.get("closes") or {}),
            "max_corr": self.state.get("max_corr", 0.0),
            "worst": dict(self.state.get("worst") or {}),
            "checks": int(self.state.get("checks", 0)),
            "alerts": int(self.state.get("alerts", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class ComplianceCheckBody(Body):
    """合规检查（F-RISK-9）：订单过三规则，拦截必须可审计。

    订阅 order.intent（F-ORD-1 订单意图）：①禁入名单 restricted_
    list 中的标的禁止买入（卖出平仓不受限）；②单笔数量超过
    max_qty 限购拦截；③单笔数量达到披露线 disclosure_qty 标记
    disclose（不拦截，留痕披露）。每次检查追加一条审计记录
    （规则/动作/明细/事件号），audit 环保留最近 audit_limit 条。
    state 保存合规规则与审计环。advisory 旁路。
    """

    def __init__(self, body_id="risk.compliance_check", label="合规检查",
                 restricted_list=(), max_qty=500, disclosure_qty=300,
                 audit_limit=50):
        self.restricted_list = [str(item) for item in restricted_list]
        self.max_qty = int(max_qty)
        self.disclosure_qty = int(disclosure_qty)
        self.audit_limit = int(audit_limit)
        if self.max_qty <= 0:
            raise ValueError("限购数量必须为正: %r" % (max_qty,))
        if self.disclosure_qty < 0:
            raise ValueError("披露线必须非负: %r" % (disclosure_qty,))
        if self.audit_limit <= 0:
            raise ValueError("审计环容量必须为正: %r" % (audit_limit,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["risk.compliance"],
            state={
                "restricted_list": list(self.restricted_list),
                "max_qty": self.max_qty,
                "disclosure_qty": self.disclosure_qty,
                "audit_limit": self.audit_limit,
                "audit": [],
                "checks": 0,
                "blocks": 0,
                "disclosed": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.compliance"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        restricted = set(new_state.get("restricted_list") or ())
        max_qty = int(new_state.get("max_qty", self.max_qty))
        disclosure_qty = int(new_state.get("disclosure_qty", self.disclosure_qty))
        audit_limit = int(new_state.get("audit_limit", self.audit_limit))
        audit = list(new_state.get("audit") or ())
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            side = str(payload.get("side") or "")
            try:
                qty = int(payload.get("qty", 0) or 0)
            except (TypeError, ValueError):
                continue
            reason = ""
            if side == "buy" and symbol in restricted:
                reason = "restricted"
            elif qty > max_qty:
                reason = "exceeds_limit"
            disclose = qty >= disclosure_qty and disclosure_qty > 0
            passed = not reason
            audit.append(
                {
                    "seq": int(new_state.get("checks", 0)) + 1,
                    "id": symbol,
                    "side": side,
                    "qty": int(qty),
                    "action": "pass" if passed else "block",
                    "reason": reason,
                    "disclose": bool(disclose),
                    "ts": _round(float(event.ts)),
                }
            )
            if len(audit) > audit_limit:
                audit = audit[-audit_limit:]
            new_state["audit"] = audit
            new_state["checks"] = int(new_state.get("checks", 0)) + 1
            if not passed:
                new_state["blocks"] = int(new_state.get("blocks", 0)) + 1
            if disclose:
                new_state["disclosed"] = int(new_state.get("disclosed", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.compliance",
                    symbol,
                    {
                        "id": symbol,
                        "passed": bool(passed),
                        "action": "pass" if passed else "block",
                        "reason": reason,
                        "disclose": bool(disclose),
                        "side": side,
                        "qty": int(qty),
                        "max_qty": int(max_qty),
                        "disclosure_qty": int(disclosure_qty),
                        "restricted": bool(side == "buy" and symbol in restricted),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        audit = list(self.state.get("audit") or ())
        return {
            "restricted_list": list(self.state.get("restricted_list") or ()),
            "max_qty": int(self.state.get("max_qty", self.max_qty)),
            "disclosure_qty": int(self.state.get("disclosure_qty", self.disclosure_qty)),
            "checks": int(self.state.get("checks", 0)),
            "blocks": int(self.state.get("blocks", 0)),
            "disclosed": int(self.state.get("disclosed", 0)),
            "audit": audit[-5:],
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class CircuitBreakerBody(Body):
    """熔断/暂停（F-RISK-10）：极端波动触发暂停交易。

    订阅 factor.value（只取 factor=="volatility" 批次的 raw 滚
    动标准差）：当前波动率超过 vol_spike 即触发熔断（tripped，
    reason="vol_spike"，暂停交易防止错误状态继续下单）；触发
    后冷却 cooldown 秒内保持熔断，冷却期满自动解除。解除后同
    事件若仍超阈值会再次触发。state 保存熔断状态、触发原因与
    次数。advisory 旁路。
    """

    def __init__(self, body_id="risk.circuit_breaker", label="熔断暂停",
                 vol_spike=0.05, cooldown=60.0):
        self.vol_spike = float(vol_spike)
        self.cooldown = float(cooldown)
        if self.vol_spike <= 0.0 or self.vol_spike != self.vol_spike:
            raise ValueError("波动阈值必须为正: %r" % (vol_spike,))
        if self.cooldown < 0.0 or self.cooldown != self.cooldown:
            raise ValueError("冷却时长必须非负: %r" % (cooldown,))
        super().__init__(
            id=body_id,
            subscribe=["factor.value"],
            produce=["risk.circuit_breaker"],
            state={
                "vol_spike": self.vol_spike,
                "cooldown": self.cooldown,
                "tripped": False,
                "reason": "",
                "last_trip": 0.0,
                "trips": 0,
                "current": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.circuit_breaker"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        vol_spike = float(new_state.get("vol_spike", self.vol_spike))
        cooldown = float(new_state.get("cooldown", self.cooldown))
        out = []
        for event in events:
            payload = event.payload or {}
            if str(payload.get("factor") or "") != "volatility":
                continue
            symbol = str(payload.get("id") or event.subject)
            try:
                current = float(payload.get("raw", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if current < 0.0:
                continue
            ts = float(event.ts)
            tripped = bool(new_state.get("tripped", False))
            # 冷却期满自动解除
            if tripped and cooldown > 0.0 and ts - float(new_state.get("last_trip", 0.0)) >= cooldown:
                tripped = False
                new_state["reason"] = ""
            reason = str(new_state.get("reason") or "")
            # 超阈值（再）触发
            if current > vol_spike and not tripped:
                tripped = True
                reason = "vol_spike"
                new_state["trips"] = int(new_state.get("trips", 0)) + 1
                new_state["last_trip"] = _round(ts)
            new_state["tripped"] = bool(tripped)
            new_state["reason"] = reason if tripped else ""
            new_state["current"] = _round(current, 8)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.circuit_breaker",
                    symbol,
                    {
                        "id": symbol,
                        "tripped": bool(tripped),
                        "reason": reason if tripped else "",
                        "current": _round(current, 8),
                        "vol_spike": _round(vol_spike, 8),
                        "cooldown": _round(cooldown),
                        "trips": int(new_state.get("trips", 0)),
                        "as_of": _round(ts),
                    },
                    {"body": self.id},
                    ts=ts,
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "vol_spike": self.state.get("vol_spike", self.vol_spike),
            "cooldown": self.state.get("cooldown", self.cooldown),
            "tripped": bool(self.state.get("tripped", False)),
            "reason": self.state.get("reason", ""),
            "trips": int(self.state.get("trips", 0)),
            "current": self.state.get("current", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class StressTesterBody(Body):
    """压力测试（F-RISK-11）：历史极端场景冲击当前组合。

    订阅 portfolio.target（滚动权重表）与 position.snapshot（净
    值）：权重就绪且净值>0 时，用场景库 scenarios（历史极端行
    情 2008/2015/2020，config 注入）逐场景估算损失率＝Σw×shock、
    损失额＝净值×损失率；最差场景入 state（worst），提前暴露
    脆弱点。场景库只读不改。state 保存场景评估与最差结果。
    advisory 旁路。
    """

    def __init__(self, body_id="risk.stress_test", label="压力测试",
                 scenarios=()):
        self.scenarios = []
        for item in scenarios:
            if not isinstance(item, dict) or "name" not in item or "shock" not in item:
                raise ValueError("场景必须是含 name/shock 的映射: %r" % (item,))
            shock = float(item["shock"])
            if shock != shock:
                raise ValueError("场景冲击必须为数值: %r" % (item,))
            self.scenarios.append({"name": str(item["name"]), "shock": shock})
        if not self.scenarios:
            raise ValueError("场景库不能为空")
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target", "position.snapshot"],
            produce=["risk.stress_report"],
            state={
                "scenarios": [dict(item) for item in self.scenarios],
                "weights": {},
                "nav": 0.0,
                "worst": {},
                "reports": {},
                "evaluations": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.stress_report"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        scenarios = list(new_state.get("scenarios") or ())
        weights = dict(new_state.get("weights") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            if event.kind == "portfolio.target":
                symbol = str(payload.get("id") or event.subject)
                weight = float(payload.get("weight", 0.0) or 0.0)
                weights[symbol] = weight
                new_state["weights"] = weights
            elif event.kind == "position.snapshot":
                # E-1 修复（b07 E-1，防护对称）：equity 非数值（如注入 "x"）
                # 曾令 float() 抛 ValueError 崩整帧——共享 position.snapshot 流上
                # 的坏值会连带压测体一起炸；同流 DrawdownControllerBody 的
                # equity 解析已有 try/except 跳过防护（L8684-8687），此处补齐
                # 对称防护：不可解析 equity 跳过该事件（continue——不计数、
                # 不产压力报告、帧存活）。
                try:
                    nav = float(payload.get("equity", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                if nav > 0.0:
                    new_state["nav"] = _round(nav)
            else:
                continue
            new_state["events"] = int(new_state.get("events", 0)) + 1
            nav = float(new_state.get("nav", 0.0) or 0.0)
            if nav <= 0.0 or not weights:
                continue
            reports = {}
            worst = {}
            # 场景逐个评估：损失率 = Σ w×shock（权重和为组合敞口）
            for scenario in scenarios:
                name = str(scenario["name"])
                shock = float(scenario["shock"])
                loss_ratio = _round(sum(weights.get(s, 0.0) * shock for s in weights), 8)
                reports[name] = {
                    "loss_ratio": loss_ratio,
                    "loss_value": _round(nav * loss_ratio),
                }
                if not worst or loss_ratio < worst["loss_ratio"]:
                    worst = {
                        "name": name,
                        "loss_ratio": loss_ratio,
                        "loss_value": _round(nav * loss_ratio),
                    }
            new_state["reports"] = reports
            new_state["worst"] = dict(worst)
            new_state["evaluations"] = int(new_state.get("evaluations", 0)) + 1
            subject = str(event.subject or "portfolio")
            out.append(
                new_event(
                    "Evt",
                    "risk.stress_report",
                    subject,
                    {
                        "id": subject,
                        "nav": _round(nav),
                        "symbols": len(weights),
                        "scenarios": reports,
                        "worst": dict(worst),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "scenarios": [str(item["name"]) for item in (self.state.get("scenarios") or ())],
            "nav": self.state.get("nav", 0.0),
            "symbols": len(self.state.get("weights") or {}),
            "worst": dict(self.state.get("worst") or {}),
            "evaluations": int(self.state.get("evaluations", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class RiskBudgetAllocatorBody(Body):
    """风险预算分配（F-RISK-12）：按风险贡献反比分配总预算。

    订阅 factor.value（只取 factor=="volatility" 批次的 raw 滚
    动标准差）：各标的权重 ∝ 1/vol（逆波动率），归一化后乘总
    预算 risk_budget 得到各标的预算额；vol 缺失（<=0）的标的
    记 0 预算，全部缺失时按等权兜底。分配结果随波动率更新
    重算。state 保存各标的风险贡献与预算分配表。advisory 旁
    路。
    """

    def __init__(self, body_id="risk.budget_allocator", label="风险预算分配",
                 risk_budget=0.10):
        self.risk_budget = float(risk_budget)
        if self.risk_budget <= 0.0 or self.risk_budget != self.risk_budget:
            raise ValueError("总风险预算必须为正: %r" % (risk_budget,))
        super().__init__(
            id=body_id,
            subscribe=["factor.value"],
            produce=["risk.risk_budget"],
            state={
                "risk_budget": self.risk_budget,
                "vols": {},
                "budgets": {},
                # E-5 修复（b07 E-5）：移除冗余 events 计数——原与 allocations
                # 在同一点自增、恒等双计数（ctor/_run/stats 三处对称），裁定只保
                # allocations 单计数；旧快照残留 events 键不读不写不崩（兼容）。
                "allocations": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.risk_budget"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        risk_budget = float(new_state.get("risk_budget", self.risk_budget))
        vols = dict(new_state.get("vols") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            if str(payload.get("factor") or "") != "volatility":
                continue
            symbol = str(payload.get("id") or event.subject)
            try:
                current = float(payload.get("raw", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if current < 0.0:
                continue
            vols[symbol] = current
            new_state["vols"] = vols
            # E-5 修复（b07 E-5）：此处原冗余 events 自增（与下方 allocations
            # 同点双计数）已移除——只保 allocations 单计数。
            # 逆波动率权重：w ∝ 1/vol；vol<=0 不参与；全缺则等权兜底
            inverse = {s: (1.0 / v if v > 0.0 else 0.0) for s, v in vols.items()}
            total = sum(inverse.values())
            budgets = {}
            if total > 0.0:
                for s, inv in inverse.items():
                    budgets[s] = _round(risk_budget * inv / total)
            elif vols:
                share = _round(risk_budget / len(vols), 8)
                budgets = {s: share for s in vols}
            new_state["budgets"] = budgets
            new_state["allocations"] = int(new_state.get("allocations", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "risk.risk_budget",
                    symbol,
                    {
                        "id": symbol,
                        "risk_budget": _round(risk_budget, 8),
                        "vol": _round(vols.get(symbol, 0.0), 8),
                        "budget": budgets.get(symbol, 0.0),
                        "budgets": dict(budgets),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "risk_budget": self.state.get("risk_budget", self.risk_budget),
            "symbols": len(self.state.get("vols") or {}),
            "budgets": dict(self.state.get("budgets") or {}),
            "allocations": int(self.state.get("allocations", 0)),
            # E-5 修复（b07 E-5）：stats 不再上报冗余 events（原与 allocations
            # 恒等双计数，已随 E-5 移除）。
            "passed": int(self.state.get("passed", 0)),
        }


class OrderSplitterBody(Body):
    """订单拆分（F-ORD-2）：大单按数量上限拆成小单序列。

    订阅 order.intent（旁路，不改 OrderIntentBody 意图生成）：
    qty 超过 max_child_qty 时按 ceil(qty/max_child_qty) 均分拆片
    （余数摊前几片），每片输出 order.child（带 parent_id/slice/
    slices）；qty 不超限单片直出（slice=1/1）。state 保存拆分
    规则与拆分计数。advisory 旁路。
    """

    def __init__(self, body_id="order.splitter", label="订单拆分", max_child_qty=200):
        self.max_child_qty = int(max_child_qty)
        if self.max_child_qty <= 0:
            raise ValueError("单片上限必须为正: %r" % (max_child_qty,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["order.child"],
            state={
                "max_child_qty": self.max_child_qty,
                "splits": 0,
                "children": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.child"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        max_child_qty = int(new_state.get("max_child_qty", self.max_child_qty))
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            side = str(payload.get("side") or "buy")
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            if qty > max_child_qty:
                slices = -(-qty // max_child_qty)
                base = qty // slices
                rem = qty % slices
                new_state["splits"] = int(new_state.get("splits", 0)) + 1
            else:
                slices = 1
                base = qty
                rem = 0
            for index in range(slices):
                slice_qty = base + 1 if index < rem else base
                new_state["children"] = int(new_state.get("children", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "order.child",
                        symbol,
                        {
                            "id": symbol,
                            "side": side,
                            "qty": int(slice_qty),
                            "parent_id": symbol,
                            "slice": index + 1,
                            "slices": int(slices),
                            "close_all": bool(payload.get("close_all")),
                            "price": _round(float(payload.get("price", 0.0) or 0.0)),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "max_child_qty": int(self.state.get("max_child_qty", self.max_child_qty)),
            "splits": int(self.state.get("splits", 0)),
            "children": int(self.state.get("children", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class OrderStateTrackerBody(Body):
    """订单状态跟踪（F-ORD-4）：订单生命周期状态机。

    订阅 order.routed（开单）与 fill.report（回报）：routed 建
    立 open 订单（qty 基准）；fill 累计成交量，filled<qty 记
    partial、达到 qty 记 filled 终态。每次变化输出 order.state
    （status/filled_qty/order_qty）。状态机严格不跳级不回退；
    同 id 重新 routed 视为新一轮生命周期。state 保存每订单阶
    段表。advisory 旁路。
    """

    def __init__(self, body_id="order.state_tracker", label="订单状态跟踪"):
        super().__init__(
            id=body_id,
            subscribe=["order.routed", "fill.report"],
            produce=["order.state"],
            state={
                "orders": {},
                "updates": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.state"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        orders = dict(new_state.get("orders") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "order.routed":
                qty = int(payload.get("qty", 0) or 0)
                if qty <= 0:
                    continue
                orders[symbol] = {"qty": qty, "filled": 0, "status": "open"}
                status = "open"
                filled = 0
            elif event.kind == "fill.report":
                record = orders.get(symbol)
                if not record or record["status"] == "filled":
                    # 无主订单或已终态：回报不再驱动状态
                    continue
                filled = int(record["filled"]) + int(payload.get("qty", 0) or 0)
                record["filled"] = filled
                status = "filled" if filled >= int(record["qty"]) else "partial"
                record["status"] = status
            else:
                continue
            orders[symbol] = orders.get(symbol) or {"qty": 0, "filled": filled, "status": status}
            new_state["orders"] = orders
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "order.state",
                    symbol,
                    {
                        "id": symbol,
                        "status": str(status),
                        "filled_qty": int(orders[symbol]["filled"]),
                        "order_qty": int(orders[symbol]["qty"]),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        orders = dict(self.state.get("orders") or {})
        return {
            "orders": len(orders),
            "open": sum(1 for v in orders.values() if v["status"] == "open"),
            "partial": sum(1 for v in orders.values() if v["status"] == "partial"),
            "filled": sum(1 for v in orders.values() if v["status"] == "filled"),
            "updates": int(self.state.get("updates", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class OrderRetrierBody(Body):
    """订单重试（F-ORD-5）：失败订单带退避重试。

    订阅 order.state（旁路）：status=="rejected" 时按尝试序
    重试——attempt 计数递增，退避间隔 backoff_base×2^(attempt-1)
    指数增长，超过 max_retries 记 give_up 放弃，防重试风暴。
    输出 order.retry（action=retry/give_up、attempt、backoff）。
    模拟链无拒单源，rejected 状态由外部注入驱动。state 保存
    重试计数与退避参数。advisory 旁路。
    """

    def __init__(self, body_id="order.retrier", label="订单重试",
                 max_retries=3, backoff_base=1.0):
        self.max_retries = int(max_retries)
        self.backoff_base = float(backoff_base)
        if self.max_retries < 1:
            raise ValueError("最大重试次数必须 >=1: %r" % (max_retries,))
        if self.backoff_base <= 0.0 or self.backoff_base != self.backoff_base:
            raise ValueError("退避基数必须为正: %r" % (backoff_base,))
        super().__init__(
            id=body_id,
            subscribe=["order.state"],
            produce=["order.retry"],
            state={
                "max_retries": self.max_retries,
                "backoff_base": self.backoff_base,
                "attempts": {},
                "retried": 0,
                "gave_up": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.retry"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        max_retries = int(new_state.get("max_retries", self.max_retries))
        backoff_base = float(new_state.get("backoff_base", self.backoff_base))
        attempts = dict(new_state.get("attempts") or {})
        out = []
        for event in events:
            if event.kind != "order.state":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            if str(payload.get("status") or "") != "rejected":
                continue
            attempt = int(attempts.get(symbol, 0)) + 1
            attempts[symbol] = attempt
            new_state["attempts"] = attempts
            if attempt <= max_retries:
                action = "retry"
                backoff = _round(backoff_base * (2.0 ** (attempt - 1)))
                new_state["retried"] = int(new_state.get("retried", 0)) + 1
            else:
                action = "give_up"
                backoff = 0.0
                new_state["gave_up"] = int(new_state.get("gave_up", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "order.retry",
                    symbol,
                    {
                        "id": symbol,
                        "action": action,
                        "attempt": int(attempt),
                        "max_retries": int(max_retries),
                        "backoff": backoff,
                        "order_qty": int(payload.get("order_qty", 0) or 0),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        attempts = dict(self.state.get("attempts") or {})
        return {
            "max_retries": int(self.state.get("max_retries", self.max_retries)),
            "backoff_base": self.state.get("backoff_base", self.backoff_base),
            "attempted": len(attempts),
            "retried": int(self.state.get("retried", 0)),
            "gave_up": int(self.state.get("gave_up", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class OrderAmenderBody(Body):
    """改单/撤单（F-ORD-6）：新意图对在途订单出改撤请求。

    订阅 order.state（在途订单表：open/partial 记剩余量）与
    order.intent（新意图即改单指令，旁路不改 OrderIntentBody）：
    在途存在时，同向新意图出 amend 请求（from_qty→to_qty）并
    按新量请求在途；反向或 close_all 出 cancel 请求。无在途不
    动作。输出 order.amend（action=amend/cancel）。state 保存
    在途订单。advisory 旁路。
    """

    def __init__(self, body_id="order.amender", label="改单撤单"):
        super().__init__(
            id=body_id,
            subscribe=["order.state", "order.intent"],
            produce=["order.amend"],
            state={
                "pending": {},
                "amends": 0,
                "cancels": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.amend"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        pending = dict(new_state.get("pending") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "order.state":
                status = str(payload.get("status") or "")
                if status in ("open", "partial"):
                    remaining = int(payload.get("order_qty", 0) or 0) - int(payload.get("filled_qty", 0) or 0)
                    pending[symbol] = {
                        "remaining": max(remaining, 0),
                        "side": str(payload.get("side") or ""),
                    }
                else:
                    pending.pop(symbol, None)
                new_state["pending"] = pending
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "order.intent":
                continue
            record = pending.get(symbol)
            if not record or int(record["remaining"]) <= 0:
                # 无在途：不是改单对象
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            side = str(payload.get("side") or "buy")
            close_all = bool(payload.get("close_all"))
            qty = int(payload.get("qty", 0) or 0)
            from_qty = int(record["remaining"])
            if close_all or side != str(record.get("side") or side):
                action = "cancel"
                new_state["cancels"] = int(new_state.get("cancels", 0)) + 1
                pending.pop(symbol, None)
                to_qty = 0
            else:
                action = "amend"
                to_qty = qty
                new_state["amends"] = int(new_state.get("amends", 0)) + 1
                pending[symbol] = {"remaining": qty, "side": side}
            new_state["pending"] = pending
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "order.amend",
                    symbol,
                    {
                        "id": symbol,
                        "action": action,
                        "from_qty": int(from_qty),
                        "to_qty": int(to_qty),
                        "side": side,
                        "close_all": close_all,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        pending = dict(self.state.get("pending") or {})
        return {
            "pending": len(pending),
            "amends": int(self.state.get("amends", 0)),
            "cancels": int(self.state.get("cancels", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class OrderPrioritizerBody(Body):
    """订单优先级（F-ORD-7）：批内先平仓后开仓再按量排序。

    订阅 order.intent（旁路）：每批待执行订单按优先级规则排
    序——close_all 平仓最优先（0），sell 减仓次之（1），buy
    开仓最后（2）；同级按 qty 降序。输出 order.prioritized（
    带 rank/priority）。资金或通道有限时先平仓释放资金。state
    保存优先级规则与排序计数。advisory 旁路。
    """

    def __init__(self, body_id="order.prioritizer", label="订单优先级"):
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["order.prioritized"],
            state={
                "ranked": 0,
                "batches": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.prioritized"]

    @staticmethod
    def _priority(payload):
        if bool(payload.get("close_all")):
            return 0
        if str(payload.get("side") or "buy") == "sell":
            return 1
        return 2

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        intents = []
        for event in events:
            if event.kind != "order.intent":
                continue
            intents.append(event)
            new_state["events"] = int(new_state.get("events", 0)) + 1
        out = []
        if intents:
            ordered = sorted(
                intents,
                key=lambda e: (self._priority(e.payload or {}), -int((e.payload or {}).get("qty", 0) or 0)),
            )
            for rank, event in enumerate(ordered, start=1):
                payload = event.payload or {}
                new_state["ranked"] = int(new_state.get("ranked", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "order.prioritized",
                        str(payload.get("id") or event.subject),
                        {
                            "id": str(payload.get("id") or event.subject),
                            "side": str(payload.get("side") or "buy"),
                            "qty": int(payload.get("qty", 0) or 0),
                            "close_all": bool(payload.get("close_all")),
                            "rank": int(rank),
                            "priority": self._priority(payload),
                            "price": _round(float(payload.get("price", 0.0) or 0.0)),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["batches"] = int(new_state.get("batches", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "ranked": int(self.state.get("ranked", 0)),
            "batches": int(self.state.get("batches", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class ExecutionAlgoSelectorBody(Body):
    """执行算法选择（F-ORD-8）：按订单量级选执行算法。

    订阅 order.intent（旁路）：qty<=market_max_qty 小单选
    market 市价立即成交；qty>=vwap_min_qty 大单选 vwap 跟量分
    批；其间选 twap 均时分批。输出 order.algo（algo/qty/阈值）
    。POV/冰山需紧急度/盘口信号，本段按数量特征三段选择，待
    F-EXEC 段扩展接线。state 保存算法配置与选择计数。advisory
    旁路。
    """

    def __init__(self, body_id="order.algo_selector", label="执行算法选择",
                 market_max_qty=100, vwap_min_qty=500):
        self.market_max_qty = int(market_max_qty)
        self.vwap_min_qty = int(vwap_min_qty)
        if self.market_max_qty <= 0:
            raise ValueError("市价单量级上限必须为正: %r" % (market_max_qty,))
        if self.vwap_min_qty <= self.market_max_qty:
            raise ValueError("VWAP 量级下限必须大于市价上限: %r" % (vwap_min_qty,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["order.algo"],
            state={
                "market_max_qty": self.market_max_qty,
                "vwap_min_qty": self.vwap_min_qty,
                "algo_counts": {"market": 0, "twap": 0, "vwap": 0},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.algo"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        market_max_qty = int(new_state.get("market_max_qty", self.market_max_qty))
        vwap_min_qty = int(new_state.get("vwap_min_qty", self.vwap_min_qty))
        algo_counts = dict(new_state.get("algo_counts") or {"market": 0, "twap": 0, "vwap": 0})
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            if qty <= market_max_qty:
                algo = "market"
            elif qty >= vwap_min_qty:
                algo = "vwap"
            else:
                algo = "twap"
            algo_counts[algo] = int(algo_counts.get(algo, 0)) + 1
            new_state["algo_counts"] = algo_counts
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "order.algo",
                    symbol,
                    {
                        "id": symbol,
                        "side": str(payload.get("side") or "buy"),
                        "qty": int(qty),
                        "algo": algo,
                        "market_max_qty": int(market_max_qty),
                        "vwap_min_qty": int(vwap_min_qty),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        algo_counts = dict(self.state.get("algo_counts") or {})
        return {
            "market_max_qty": int(self.state.get("market_max_qty", self.market_max_qty)),
            "vwap_min_qty": int(self.state.get("vwap_min_qty", self.vwap_min_qty)),
            "algo_counts": {k: int(v) for k, v in algo_counts.items()},
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class OrderAuditorBody(Body):
    """订单审计（F-ORD-10）：订单全生命周期事件审计日志。

    订阅 order.intent/order.child/order.routed/order.state/
    fill.report（生成→拆分→路由→状态→成交全链路，旁路）：
    每事件追加一条审计记录（seq/kind/id/side/qty/status/ts）
    到容量 audit_limit 的审计环，输出 order.audit。供合规与事
    后分析。独立于引擎审计链（business.py:34 _audit_record 模
    式仅参考），订单生命周期专属。advisory 旁路。
    """

    def __init__(self, body_id="order.auditor", label="订单审计", audit_limit=200):
        self.audit_limit = int(audit_limit)
        if self.audit_limit <= 0:
            raise ValueError("审计环容量必须为正: %r" % (audit_limit,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "order.child", "order.routed", "order.state", "fill.report"],
            produce=["order.audit"],
            state={
                "audit_limit": self.audit_limit,
                "audit": [],
                "logged": 0,
                "by_kind": {},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.audit"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        audit_limit = int(new_state.get("audit_limit", self.audit_limit))
        audit = list(new_state.get("audit") or [])
        by_kind = dict(new_state.get("by_kind") or {})
        out = []
        for event in events:
            if event.kind not in ("order.intent", "order.child", "order.routed", "order.state", "fill.report"):
                continue
            payload = event.payload or {}
            record = {
                "seq": int(new_state.get("logged", 0)) + 1,
                "kind": str(event.kind),
                "id": str(payload.get("id") or event.subject),
                "side": str(payload.get("side") or ""),
                "qty": int(payload.get("qty", 0) or 0),
                "status": str(payload.get("status") or ""),
                "ts": _round(float(event.ts)),
            }
            audit.append(record)
            if len(audit) > audit_limit:
                audit = audit[-audit_limit:]
            by_kind[record["kind"]] = int(by_kind.get(record["kind"], 0)) + 1
            new_state["audit"] = audit
            new_state["by_kind"] = by_kind
            new_state["logged"] = int(new_state.get("logged", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "order.audit",
                    record["id"],
                    dict(record),
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        audit = list(self.state.get("audit") or [])
        return {
            "audit_limit": int(self.state.get("audit_limit", self.audit_limit)),
            "logged": int(self.state.get("logged", 0)),
            "by_kind": {k: int(v) for k, v in (self.state.get("by_kind") or {}).items()},
            "audit": audit[-5:],
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class VWAPExecutorBody(Body):
    """VWAP 执行（F-EXEC-1）：按历史成交量分布拆分订单。

    订阅 order.intent（旁路）与 market.bar.clean（量分布来源，
    XPROC 路由流）：bar 量滚动进 volume_profile 窗口
    （profile_window 根）；intent 到达时按窗口量占比拆
    qty 为 slices 片（无窗口均权），末片补差保证总和守恒，
    每片输出 exec.vwap_slice（weight=该片量权）。使执行均价接
    近 VWAP。state 保存量分布与执行进度。advisory 旁路。
    """

    def __init__(self, body_id="exec.vwap", label="VWAP 执行",
                 profile_window=20, slices=6):
        self.profile_window = int(profile_window)
        self.slices = int(slices)
        if self.profile_window < 1:
            raise ValueError("量分布窗口必须 >=1: %r" % (profile_window,))
        if self.slices < 2:
            raise ValueError("分片数必须 >=2: %r" % (slices,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "market.bar.clean"],
            produce=["exec.vwap_slice"],
            state={
                "profile_window": self.profile_window,
                "slices": self.slices,
                "volume_profile": {},
                "sliced": 0,
                "children": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.vwap_slice"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        profile_window = int(new_state.get("profile_window", self.profile_window))
        slices = int(new_state.get("slices", self.slices))
        volume_profile = dict(new_state.get("volume_profile") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "market.bar.clean":
                volume = float(payload.get("volume", 0.0) or 0.0)
                if volume > 0.0:
                    window = list(volume_profile.get(symbol) or [])
                    window.append(volume)
                    if len(window) > profile_window:
                        window = window[-profile_window:]
                    volume_profile[symbol] = window
                    new_state["volume_profile"] = volume_profile
                continue
            if event.kind != "order.intent":
                continue
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            window = [float(v) for v in (volume_profile.get(symbol) or []) if float(v) > 0.0]
            if len(window) >= slices:
                # 窗口样本足量：按前 slices 根量占比加权
                total_vol = sum(window[:slices])
                weights = [_round(v / total_vol, 6) for v in window[:slices]]
            else:
                # 样本不足：均权
                weights = [_round(1.0 / slices, 6) for _ in range(slices)]
            # 量权归一（浮点容差）后按权拆量，末片补差
            weight_sum = sum(weights)
            if weight_sum <= 0.0:
                weights = [_round(1.0 / slices, 6) for _ in range(slices)]
                weight_sum = 1.0
            slice_qty = [int(qty * w / weight_sum) for w in weights]
            slice_qty[-1] = qty - sum(slice_qty[:-1])
            if slice_qty[-1] <= 0 and slices > 2:
                # 末片兜底至少 1 股（总量守恒优先）
                slice_qty = [qty // slices] * slices
                slice_qty[-1] = qty - sum(slice_qty[:-1])
            new_state["sliced"] = int(new_state.get("sliced", 0)) + 1
            for index, piece in enumerate(slice_qty):
                if piece <= 0:
                    continue
                new_state["children"] = int(new_state.get("children", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "exec.vwap_slice",
                        symbol,
                        {
                            "id": symbol,
                            "side": str(payload.get("side") or "buy"),
                            "qty": int(piece),
                            "slice": index + 1,
                            "slices": int(slices),
                            "weight": _round(weights[index] / weight_sum, 6),
                            "price": _round(float(payload.get("price", 0.0) or 0.0)),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        profile = dict(self.state.get("volume_profile") or {})
        return {
            "profile_window": int(self.state.get("profile_window", self.profile_window)),
            "slices": int(self.state.get("slices", self.slices)),
            "profiled": len(profile),
            "sliced": int(self.state.get("sliced", 0)),
            "children": int(self.state.get("children", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TWAPExecutorBody(Body):
    """TWAP 执行（F-EXEC-2）：按时间均匀拆分订单。

    订阅 order.intent（旁路）：qty 均分 time_slices 片（余数摊
    前），每片等时间间隔 interval 排程，输出 exec.twap_slice
    （ts_offset=片序×间隔）。简单且对市场冲击不敏感。state 保
    存执行进度。advisory 旁路。
    """

    def __init__(self, body_id="exec.twap", label="TWAP 执行",
                 time_slices=5, interval=1.2):
        self.time_slices = int(time_slices)
        self.interval = float(interval)
        if self.time_slices < 2:
            raise ValueError("时间分片数必须 >=2: %r" % (time_slices,))
        if self.interval <= 0.0 or self.interval != self.interval:
            raise ValueError("时间间隔必须为正: %r" % (interval,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["exec.twap_slice"],
            state={
                "time_slices": self.time_slices,
                "interval": self.interval,
                "sliced": 0,
                "children": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.twap_slice"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        time_slices = int(new_state.get("time_slices", self.time_slices))
        interval = float(new_state.get("interval", self.interval))
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            base = qty // time_slices
            rem = qty % time_slices
            new_state["sliced"] = int(new_state.get("sliced", 0)) + 1
            for index in range(time_slices):
                piece = base + 1 if index < rem else base
                if piece <= 0:
                    continue
                new_state["children"] = int(new_state.get("children", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "exec.twap_slice",
                        symbol,
                        {
                            "id": symbol,
                            "side": str(payload.get("side") or "buy"),
                            "qty": int(piece),
                            "slice": index + 1,
                            "slices": int(time_slices),
                            "ts_offset": _round(index * interval),
                            "price": _round(float(payload.get("price", 0.0) or 0.0)),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "time_slices": int(self.state.get("time_slices", self.time_slices)),
            "interval": self.state.get("interval", self.interval),
            "sliced": int(self.state.get("sliced", 0)),
            "children": int(self.state.get("children", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class POVExecutorBody(Body):
    """POV 执行（F-EXEC-3）：按市场成交量固定比例参与。

    订阅 order.intent（旁路，建在途参与单）与 market.bar.clean
    （XPROC 路由流，市场量驱动）：每根 bar 到来时对在途单输出
    min(剩余量, bar量×participation) 的参与片（exec.pov_slice）
    ，保证不显眼；剩余量清零即完成。state 保存参与率与执行进
    度。advisory 旁路。
    """

    def __init__(self, body_id="exec.pov", label="POV 执行", participation=0.10):
        self.participation = float(participation)
        if not (0.0 < self.participation <= 1.0):
            raise ValueError("参与率必须在 (0,1]: %r" % (participation,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "market.bar.clean"],
            produce=["exec.pov_slice"],
            state={
                "participation": self.participation,
                "active": {},
                "sliced": 0,
                "children": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.pov_slice"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        participation = float(new_state.get("participation", self.participation))
        active = dict(new_state.get("active") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "order.intent":
                qty = int(payload.get("qty", 0) or 0)
                if qty <= 0:
                    continue
                active[symbol] = {
                    "side": str(payload.get("side") or "buy"),
                    "remaining": qty,
                }
                new_state["active"] = active
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "market.bar.clean":
                continue
            record = active.get(symbol)
            if not record or int(record["remaining"]) <= 0:
                continue
            volume = float(payload.get("volume", 0.0) or 0.0)
            if volume <= 0.0:
                continue
            remaining = int(record["remaining"])
            piece = min(remaining, int(volume * participation))
            if piece <= 0:
                continue
            remaining -= piece
            if remaining <= 0:
                active.pop(symbol, None)
            else:
                active[symbol] = {"side": record["side"], "remaining": remaining}
            new_state["active"] = active
            new_state["sliced"] = int(new_state.get("sliced", 0)) + 1
            new_state["children"] = int(new_state.get("children", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "exec.pov_slice",
                    symbol,
                    {
                        "id": symbol,
                        "side": str(record["side"]),
                        "qty": int(piece),
                        "participation": _round(participation, 4),
                        "market_volume": _round(volume),
                        "remaining": int(remaining),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "participation": self.state.get("participation", self.participation),
            "active": len(self.state.get("active") or {}),
            "sliced": int(self.state.get("sliced", 0)),
            "children": int(self.state.get("children", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class IcebergExecutorBody(Body):
    """冰山单执行（F-EXEC-4）：只暴露显示量、隐藏真实规模。

    订阅 order.intent（旁路）：qty 按 display_qty 拆片，每片只
    显示 min(display_qty, 剩余量)，输出 exec.iceberg_slice（
    display_qty/hidden_qty），隐藏量不进市场视野。state 保存隐
    藏量与显示量进度。advisory 旁路。
    """

    def __init__(self, body_id="exec.iceberg", label="冰山单执行", display_qty=100):
        self.display_qty = int(display_qty)
        if self.display_qty < 1:
            raise ValueError("显示量必须 >=1: %r" % (display_qty,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["exec.iceberg_slice"],
            state={
                "display_qty": self.display_qty,
                "sliced": 0,
                "children": 0,
                "displayed": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.iceberg_slice"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        display_qty = int(new_state.get("display_qty", self.display_qty))
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            remaining = qty
            new_state["sliced"] = int(new_state.get("sliced", 0)) + 1
            slices = -(-qty // display_qty)
            for index in range(slices):
                piece = min(display_qty, remaining)
                if piece <= 0:
                    break
                remaining -= piece
                new_state["children"] = int(new_state.get("children", 0)) + 1
                new_state["displayed"] = int(new_state.get("displayed", 0)) + piece
                out.append(
                    new_event(
                        "Evt",
                        "exec.iceberg_slice",
                        symbol,
                        {
                            "id": symbol,
                            "side": str(payload.get("side") or "buy"),
                            "qty": int(piece),
                            "slice": index + 1,
                            "slices": int(slices),
                            "display_qty": int(display_qty),
                            "hidden_qty": int(remaining),
                            "price": _round(float(payload.get("price", 0.0) or 0.0)),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["events"] = int(new_state.get("events", 0)) + 1
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "display_qty": int(self.state.get("display_qty", self.display_qty)),
            "sliced": int(self.state.get("sliced", 0)),
            "children": int(self.state.get("children", 0)),
            "displayed": int(self.state.get("displayed", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class SmartOrderRouterBody(Body):
    """智能路由（F-EXEC-5）：按费率与冲击评分选最优交易所。

    订阅 order.intent（旁路）：对 venue 表逐所评分
    score = fee + impact_coef×qty/liquidity（量占流动性比例作
    冲击代理），取最低分发往最优所，输出 exec.route_decision
    （venue/score/alternatives 按分升序）。既有 OrderRouterBody
    为单「SIM」模拟路由（域互斥，勿动彼体）；本体提供多所实
    时选择语义。state 保存各所费率与流动性。advisory 旁路。
    """

    def __init__(self, body_id="exec.smart_router", label="智能路由",
                 venues=None, impact_coef=0.5):
        self.venues = [
            {"id": "SIM", "fee": 0.0003, "liquidity": 5000},
            {"id": "XSHG", "fee": 0.0002, "liquidity": 3000},
            {"id": "XSHE", "fee": 0.00025, "liquidity": 4000},
        ] if venues is None else [dict(v) for v in venues]
        self.impact_coef = float(impact_coef)
        if not self.venues:
            raise ValueError("交易所表不能为空")
        for venue in self.venues:
            if not str(venue.get("id") or ""):
                raise ValueError("交易所 id 不能为空: %r" % (venue,))
            if float(venue.get("fee", 0.0) or 0.0) < 0.0:
                raise ValueError("交易所费率必须 >=0: %r" % (venue,))
            if float(venue.get("liquidity", 0.0) or 0.0) <= 0.0:
                raise ValueError("交易所流动性必须 >0: %r" % (venue,))
        if self.impact_coef < 0.0:
            raise ValueError("冲击系数必须 >=0: %r" % (impact_coef,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["exec.route_decision"],
            state={
                "venues": self.venues,
                "impact_coef": self.impact_coef,
                "routed": 0,
                "by_venue": {str(v["id"]): 0 for v in self.venues},
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.route_decision"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        venues = list(new_state.get("venues") or self.venues)
        impact_coef = float(new_state.get("impact_coef", self.impact_coef))
        by_venue = dict(new_state.get("by_venue") or {})
        out = []
        for event in events:
            if event.kind != "order.intent":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            qty = int(payload.get("qty", 0) or 0)
            if qty <= 0:
                continue
            scored = []
            for venue in venues:
                liquidity = float(venue.get("liquidity", 0.0) or 0.0)
                if liquidity <= 0.0:
                    continue
                score = float(venue.get("fee", 0.0) or 0.0) + impact_coef * qty / liquidity
                scored.append((venue["id"], _round(score, 8)))
            if not scored:
                continue
            scored.sort(key=lambda item: (item[1], item[0]))
            best_id, best_score = scored[0]
            by_venue[best_id] = int(by_venue.get(best_id, 0)) + 1
            new_state["by_venue"] = by_venue
            new_state["routed"] = int(new_state.get("routed", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "exec.route_decision",
                    symbol,
                    {
                        "id": symbol,
                        "side": str(payload.get("side") or "buy"),
                        "qty": int(qty),
                        "venue": str(best_id),
                        "score": best_score,
                        "alternatives": [
                            {"venue": str(v), "score": s} for v, s in scored
                        ],
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "venues": len(self.state.get("venues") or []),
            "impact_coef": self.state.get("impact_coef", self.impact_coef),
            "routed": int(self.state.get("routed", 0)),
            "by_venue": {k: int(v) for k, v in (self.state.get("by_venue") or {}).items()},
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class SlippageEstimatorBody(Body):
    """滑点估计（F-EXEC-6）：执行价与决策价差异估计。

    订阅 order.intent（决策价基准，旁路）与 fill.report（执行
    价）：fill 到达时计算方向化滑点 slip_bp=（买：执行−决策；
    卖：决策−执行）/决策×1e4，滚动窗口 window 求均值，输出
    exec.slippage。既有 MatcherBody 的 ±5bp 全成费率是撮合成
    交价规则（域互斥，勿动彼体）；本体是执行差异估计器。
    state 保存滑点模型参数与窗口。advisory 旁路。
    """

    def __init__(self, body_id="exec.slippage", label="滑点估计", window=20):
        self.window = int(window)
        if self.window < 1:
            raise ValueError("滑点窗口必须 >=1: %r" % (window,))
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "fill.report"],
            produce=["exec.slippage"],
            state={
                "window": self.window,
                "decision_price": {},
                "slips": {},
                "updates": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.slippage"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        window = int(new_state.get("window", self.window))
        decision_price = dict(new_state.get("decision_price") or {})
        slips = dict(new_state.get("slips") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "order.intent":
                price = float(payload.get("price", 0.0) or 0.0)
                if price > 0.0:
                    decision_price[symbol] = price
                    new_state["decision_price"] = decision_price
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "fill.report":
                continue
            reference = float(decision_price.get(symbol, 0.0) or 0.0)
            if reference <= 0.0:
                # 无决策价基准：跳过
                continue
            exec_price = float(payload.get("price", 0.0) or 0.0)
            if exec_price <= 0.0:
                continue
            side = str(payload.get("side") or "buy")
            if side == "sell":
                slip_bp = (reference - exec_price) / reference * 10000.0
            else:
                slip_bp = (exec_price - reference) / reference * 10000.0
            history = list(slips.get(symbol) or [])
            history.append(_round(slip_bp, 4))
            if len(history) > window:
                history = history[-window:]
            slips[symbol] = history
            new_state["slips"] = slips
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            mean_slip = _round(sum(history) / len(history), 4)
            out.append(
                new_event(
                    "Evt",
                    "exec.slippage",
                    symbol,
                    {
                        "id": symbol,
                        "side": side,
                        "slip_bp": _round(slip_bp, 4),
                        "mean_slip_bp": mean_slip,
                        "exec_price": _round(exec_price),
                        "decision_price": _round(reference),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        slips = dict(self.state.get("slips") or {})
        return {
            "window": int(self.state.get("window", self.window)),
            "symbols": len(slips),
            "updates": int(self.state.get("updates", 0)),
            "mean_slip_bp": {
                k: _round(sum(v) / len(v), 4) for k, v in slips.items() if v
            },
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class ExecutionAnalyzerBody(Body):
    """执行质量分析（F-EXEC-7）：成交 vs 基准的执行质量指标。

    订阅 order.intent（基准价/意图量）与 fill.report（成交）：
    fill 到达时对比意图——fill_rate=已成交量/意图量、
    avg_fill_price=成交加权均价、shortfall_bp=方向化（均价−
    决策价）/决策价×1e4，输出 exec.analysis。评估执行算法好
    不好，是改进执行的重要反馈。state 保存基准价格与执行记录。
    advisory 旁路。
    """

    def __init__(self, body_id="exec.analyzer", label="执行质量分析"):
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "fill.report"],
            produce=["exec.analysis"],
            state={
                "intents": {},
                "fills": {},
                "analyzed": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.analysis"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        intents = dict(new_state.get("intents") or {})
        fills = dict(new_state.get("fills") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            if event.kind == "order.intent":
                qty = int(payload.get("qty", 0) or 0)
                price = float(payload.get("price", 0.0) or 0.0)
                if qty > 0:
                    intents[symbol] = {"qty": qty, "price": price}
                    new_state["intents"] = intents
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "fill.report":
                continue
            intent = intents.get(symbol)
            if not intent:
                # 无意图基准：无法评估
                continue
            qty = int(payload.get("qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            if qty <= 0 or price <= 0.0:
                continue
            record = fills.get(symbol) or {"qty": 0, "notional": 0.0}
            record["qty"] = int(record["qty"]) + qty
            record["notional"] = float(record["notional"]) + qty * price
            fills[symbol] = record
            new_state["fills"] = fills
            new_state["analyzed"] = int(new_state.get("analyzed", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            intended_qty = int(intent["qty"])
            decision_price = float(intent["price"])
            filled_qty = int(record["qty"])
            fill_rate = _round(filled_qty / intended_qty, 6) if intended_qty > 0 else 0.0
            avg_fill_price = _round(record["notional"] / filled_qty) if filled_qty > 0 else 0.0
            if decision_price > 0.0:
                side = str(payload.get("side") or "buy")
                delta = (avg_fill_price - decision_price) if side != "sell" else (decision_price - avg_fill_price)
                shortfall_bp = _round(delta / decision_price * 10000.0, 4)
            else:
                shortfall_bp = 0.0
            out.append(
                new_event(
                    "Evt",
                    "exec.analysis",
                    symbol,
                    {
                        "id": symbol,
                        "side": str(payload.get("side") or "buy"),
                        "intended_qty": intended_qty,
                        "filled_qty": filled_qty,
                        "fill_rate": fill_rate,
                        "avg_fill_price": avg_fill_price,
                        "decision_price": _round(decision_price),
                        "shortfall_bp": shortfall_bp,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "symbols": len(self.state.get("intents") or {}),
            "analyzed": int(self.state.get("analyzed", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TransactionCostModelBody(Body):
    """交易成本模型（F-EXEC-10）：佣金/价差/冲击/费用分解估计。

    订阅 fill.report（旁路）：每笔成交按显式模型分解成本——
    commission=commission_rate×名义额、spread_cost=
    spread_bp/1e4×名义额、impact_cost=impact_coef×
    sqrt(qty/impact_ref_qty)×名义额、fee=回报费用，合计
    total。输出 exec.cost。既有 MatcherBody 内嵌 0.0003 费率
    是撮合扣费（域互斥，勿动彼体）；本体是参数可配的显式成
    本分解模型。state 保存成本模型参数。advisory 旁路。
    """

    def __init__(self, body_id="exec.cost_model", label="交易成本模型",
                 commission_rate=0.0002, spread_bp=2.0,
                 impact_coef=0.0001, impact_ref_qty=1000):
        self.commission_rate = float(commission_rate)
        self.spread_bp = float(spread_bp)
        self.impact_coef = float(impact_coef)
        self.impact_ref_qty = float(impact_ref_qty)
        if self.commission_rate < 0.0 or self.commission_rate != self.commission_rate:
            raise ValueError("佣金率必须 >=0: %r" % (commission_rate,))
        if self.spread_bp < 0.0 or self.spread_bp != self.spread_bp:
            raise ValueError("半价差必须 >=0: %r" % (spread_bp,))
        if self.impact_coef < 0.0 or self.impact_coef != self.impact_coef:
            raise ValueError("冲击系数必须 >=0: %r" % (impact_coef,))
        if self.impact_ref_qty <= 0.0 or self.impact_ref_qty != self.impact_ref_qty:
            raise ValueError("冲击参考量必须 >0: %r" % (impact_ref_qty,))
        super().__init__(
            id=body_id,
            subscribe=["fill.report"],
            produce=["exec.cost"],
            state={
                "commission_rate": self.commission_rate,
                "spread_bp": self.spread_bp,
                "impact_coef": self.impact_coef,
                "impact_ref_qty": self.impact_ref_qty,
                "costed": 0,
                "total_cost": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["exec.cost"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        commission_rate = float(new_state.get("commission_rate", self.commission_rate))
        spread_bp = float(new_state.get("spread_bp", self.spread_bp))
        impact_coef = float(new_state.get("impact_coef", self.impact_coef))
        impact_ref_qty = float(new_state.get("impact_ref_qty", self.impact_ref_qty))
        out = []
        for event in events:
            if event.kind != "fill.report":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            qty = int(payload.get("qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            if qty <= 0 or price <= 0.0:
                continue
            notional = _round(qty * price)
            commission = _round(commission_rate * notional)
            spread_cost = _round(spread_bp / 10000.0 * notional)
            impact_cost = _round(impact_coef * math.sqrt(qty / impact_ref_qty) * notional)
            fee = _round(float(payload.get("fee", 0.0) or 0.0))
            total = _round(commission + spread_cost + impact_cost + fee)
            new_state["costed"] = int(new_state.get("costed", 0)) + 1
            new_state["total_cost"] = _round(float(new_state.get("total_cost", 0.0)) + total)
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "exec.cost",
                    symbol,
                    {
                        "id": symbol,
                        "side": str(payload.get("side") or "buy"),
                        "qty": int(qty),
                        "price": _round(price),
                        "notional": notional,
                        "commission": commission,
                        "spread_cost": spread_cost,
                        "impact_cost": impact_cost,
                        "fee": fee,
                        "total": total,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "commission_rate": self.state.get("commission_rate", self.commission_rate),
            "spread_bp": self.state.get("spread_bp", self.spread_bp),
            "impact_coef": self.state.get("impact_coef", self.impact_coef),
            "impact_ref_qty": self.state.get("impact_ref_qty", self.impact_ref_qty),
            "costed": int(self.state.get("costed", 0)),
            "total_cost": self.state.get("total_cost", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MarginCalculatorBody(Body):
    """保证金计算（F-POS-5）：持仓市值按规则折算保证金占用。

    每个持仓快照按保证金规则重算占用：总敞口 = Σ|qty|×last_price，
    保证金占用 = 总敞口×margin_rate，可用保证金 = 权益 − 占用。
    保证金不足会被强平，本体只算不砍：输出保证金账目流，
    强平属风控域。勿动 PositionLedgerBody 现金/成本账本：彼管
    现金成本已实现，此管保证金占用与可用，域互斥。
    """

    def __init__(self, body_id="position.margin", label="保证金计算", margin_rate=0.5):
        self.margin_rate = float(margin_rate)
        if not 0.0 < self.margin_rate <= 1.0:
            raise ValueError("保证金率必须在 (0,1] 区间: %r" % (margin_rate,))
        super().__init__(
            id=body_id,
            subscribe=["position.snapshot"],
            produce=["position.margin", "position.margin.alert"],
            state={
                "margin_rate": self.margin_rate,
                "gross": 0.0,
                "margin_used": 0.0,
                "available": 0.0,
                "snapshots": 0,
                "events": 0,
                "passed": 0,
                "alerts": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["position.margin", "position.margin.alert"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        rate = float(new_state.get("margin_rate", self.margin_rate))
        for event in events:
            if event.kind != "position.snapshot":
                continue
            payload = event.payload or {}
            positions = dict(payload.get("positions") or {})
            # E-1 连带修复（任务11 R4 批准，同流防护对称）：equity 非数值
            # （如注入 "x"）曾令 float() 抛 ValueError 崩整帧——同流
            # TargetPositionGeneratorBody/DrawdownControllerBody/
            # StressTesterBody 的 equity 解析均有 try/except 跳过防护，
            # 此处补齐对称防护：不可解析 equity 跳过该事件（不更新快照
            # 状态、不产 position.margin 事件）。
            try:
                equity = float(payload.get("equity", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            gross = sum(
                abs(int(row.get("qty", 0) or 0)) * float(row.get("last_price", 0.0) or 0.0)
                for row in positions.values()
            )
            margin_used = _round(gross * rate)
            available = _round(equity - margin_used)
            new_state["gross"] = _round(gross)
            new_state["margin_used"] = margin_used
            new_state["available"] = available
            new_state["snapshots"] = int(new_state.get("snapshots", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "position.margin",
                    self.id,
                    {
                        "gross_exposure": _round(gross),
                        "margin_rate": rate,
                        "margin_used": margin_used,
                        "available_margin": available,
                        "equity": _round(equity),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            if available < 0.0:
                # 保证金不足告警（F-POS-5）：只报不砍，强平属风控域
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "position.margin.alert",
                        self.id,
                        {
                            "rule": "margin_call",
                            "available": available,
                            "shortfall": _round(-available, 6),
                            "margin_used": margin_used,
                            "gross": _round(gross),
                            "equity": _round(equity),
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "margin_rate": self.state.get("margin_rate", self.margin_rate),
            "snapshots": int(self.state.get("snapshots", 0)),
            "gross": self.state.get("gross", 0.0),
            "margin_used": self.state.get("margin_used", 0.0),
            "available": self.state.get("available", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
            "alerts": int(self.state.get("alerts", 0)),
        }


class AccountReconcilerBody(Body):
    """账户对账（F-POS-6）：系统持仓 vs 券商对账单逐标的比对。

    broker_book 为构造注入的券商对账单（标的→数量快照），与系统
    持仓快照逐一比对：数量不一致即对账不平，立即输出差异报告
    （对账差异报告流），差异数累计告警。本只读对账，不改持仓
    账本；勿动 PositionLedgerBody：彼管持仓写入，此管对账比对。
    """

    def __init__(self, body_id="position.reconciler", label="账户对账",
                 broker_book=None):
        book = dict(broker_book or {})
        for symbol, qty in book.items():
            if not isinstance(qty, int) or qty < 0:
                raise ValueError("券商对账单数量必须为非负整数: %r=%r" % (symbol, qty))
        self.broker_book = book
        super().__init__(
            id=body_id,
            subscribe=["position.snapshot"],
            produce=["position.reconcile", "position.reconcile.alert"],
            state={
                "broker_book": dict(book),
                "matched": 0,
                "mismatched": 0,
                "alerts": 0,
                "reconciliations": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["position.reconcile", "position.reconcile.alert"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        broker = dict(new_state.get("broker_book") or {})
        for event in events:
            if event.kind != "position.snapshot":
                continue
            payload = event.payload or {}
            positions = dict(payload.get("positions") or {})
            system_qty = {
                symbol: int(row.get("qty", 0) or 0)
                for symbol, row in positions.items()
            }
            symbols = sorted(set(system_qty) | set(broker))
            mismatches = []
            for symbol in symbols:
                mine = int(system_qty.get(symbol, 0))
                theirs = int(broker.get(symbol, 0))
                diff = mine - theirs
                if diff != 0:
                    mismatches.append(
                        {
                            "symbol": symbol,
                            "system_qty": mine,
                            "broker_qty": theirs,
                            "diff": diff,
                        }
                    )
            matched = len(symbols) - len(mismatches)
            new_state["matched"] = matched
            new_state["mismatched"] = len(mismatches)
            new_state["alerts"] = int(new_state.get("alerts", 0)) + len(mismatches)
            new_state["reconciliations"] = int(new_state.get("reconciliations", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "position.reconcile",
                    self.id,
                    {
                        "matched": matched,
                        "mismatched": len(mismatches),
                        "mismatches": mismatches,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
            if mismatches:
                # 对账差异即时告警（F-POS-6）：含差异批次立即发 1 条
                out.append(
                    new_event(
                        "Evt",
                        "position.reconcile.alert",
                        self.id,
                        {
                            "rule": "reconcile_mismatch",
                            "mismatches": len(mismatches),
                            "symbols": [item["symbol"] for item in mismatches],
                            "as_of": _round(float(event.ts)),
                        },
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "broker_symbols": len(self.state.get("broker_book") or {}),
            "reconciliations": int(self.state.get("reconciliations", 0)),
            "matched": int(self.state.get("matched", 0)),
            "mismatched": int(self.state.get("mismatched", 0)),
            "alerts": int(self.state.get("alerts", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class CorporateActionProcessorBody(Body):
    """公司行为处理（F-POS-7）：分红/拆股/退市公告→持仓调整量。

    data.corporate_action 公告（dividend/split/delisting）结合缓存的
    系统持仓产生持仓调整事件：分红派现金 delta=qty×每股现金，拆股
    qty×ratio 且成本/ratio，退市清零持仓与成本。持仓快照只作缓存，
    无持仓的公告跳过不调。本产出调整量流，不直接改
    PositionLedgerBody 持仓账本：调整落地属持仓写入域。
    """

    def __init__(self, body_id="position.corporate_action", label="公司行为处理"):
        super().__init__(
            id=body_id,
            subscribe=["data.corporate_action", "position.snapshot"],
            produce=["position.adjustment"],
            state={
                "positions": {},
                "processed": 0,
                "dividends": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["position.adjustment"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind == "position.snapshot":
                payload = event.payload or {}
                new_state["positions"] = copy.deepcopy(payload.get("positions") or {})
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "data.corporate_action":
                continue
            symbol = str(event.subject)
            payload = dict(event.payload or {})
            action = str(payload.get("action") or "")
            positions = dict(new_state.get("positions") or {})
            row = dict(positions.get(symbol) or {})
            old_qty = int(row.get("qty", 0) or 0)
            old_cost = float(row.get("avg_cost", 0.0) or 0.0)
            if old_qty <= 0:
                # 无持仓公告不调整
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            cash_delta = 0.0
            new_qty = old_qty
            new_cost = old_cost
            if action == "dividend":
                cash_delta = _round(old_qty * float(payload.get("cash", 0.0) or 0.0))
                new_state["dividends"] = _round(
                    float(new_state.get("dividends", 0.0)) + cash_delta
                )
            elif action == "split":
                # 任务11 工作4 修复（b10 §1.4 裁定）：ratio 显式解析——旧式
                # `float(payload.get("ratio", 1.0) or 1.0)` 中 0 为假值被 or
                # 短路回退 1.0，产 1:1 空转拆股调整，且下方 ratio<=0 守卫对 0
                # 不可达（死分支）；非数值（如 "x"）则 float() 直接抛异常崩帧。
                # 现改为：解析失败→跳过（events 照旧 +1 后 continue，仿未知
                # action 分支）；ratio<=0（含 0）→跳过（守卫由死转活）；负
                # ratio 行为不变；正常 ratio 路径逐位不变。
                raw_ratio = payload.get("ratio", 1.0)
                try:
                    ratio = float(raw_ratio)
                except (TypeError, ValueError):
                    new_state["events"] = int(new_state.get("events", 0)) + 1
                    continue
                if ratio <= 0.0:
                    new_state["events"] = int(new_state.get("events", 0)) + 1
                    continue
                new_qty = int(old_qty * ratio)
                new_cost = _round(old_cost / ratio) if new_qty > 0 else 0.0
            elif action == "delisting":
                new_qty = 0
                new_cost = 0.0
            else:
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            new_state["processed"] = int(new_state.get("processed", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "position.adjustment",
                    symbol,
                    {
                        "action": action,
                        "old_qty": old_qty,
                        "new_qty": new_qty,
                        "old_cost": _round(old_cost),
                        "new_cost": _round(new_cost),
                        "cash_delta": cash_delta,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "processed": int(self.state.get("processed", 0)),
            "dividends": self.state.get("dividends", 0.0),
            "symbols": len(self.state.get("positions") or {}),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MultiAccountManagerBody(Body):
    """多账户管理（F-POS-9）：汇总视图 + 分账户视图。

    account_map 把标的映射到账户（未映射入 default_account），每个
    持仓快照聚合出各账户敞口与总敞口：汇总看总敞口，分账户看各自
    约束。本只做视图聚合，不改 PositionLedgerBody 持仓与现金。
    """

    def __init__(self, body_id="position.multi_account", label="多账户管理",
                 account_map=None, default_account="main"):
        mapping = dict(account_map or {})
        default = str(default_account)
        if not default:
            raise ValueError("默认账户名不能为空")
        for symbol, account in mapping.items():
            if not str(account):
                raise ValueError("账户映射目标不能为空: %r=%r" % (symbol, account))
        self.account_map = mapping
        self.default_account = default
        super().__init__(
            id=body_id,
            subscribe=["position.snapshot"],
            produce=["position.account_view"],
            state={
                "account_map": dict(mapping),
                "default_account": default,
                "per_account": {},
                "total_exposure": 0.0,
                "views": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["position.account_view"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        mapping = dict(new_state.get("account_map") or {})
        default = str(new_state.get("default_account") or self.default_account)
        for event in events:
            if event.kind != "position.snapshot":
                continue
            payload = event.payload or {}
            positions = dict(payload.get("positions") or {})
            per_account = {}
            total_exposure = 0.0
            for symbol in sorted(positions):
                row = dict(positions[symbol])
                account = str(mapping.get(symbol) or default)
                exposure = abs(int(row.get("qty", 0) or 0)) * float(row.get("last_price", 0.0) or 0.0)
                bucket = dict(per_account.get(account) or {"symbols": 0, "gross_exposure": 0.0})
                bucket["symbols"] = int(bucket["symbols"]) + 1
                bucket["gross_exposure"] = _round(float(bucket["gross_exposure"]) + exposure)
                per_account[account] = bucket
                total_exposure += exposure
            new_state["per_account"] = per_account
            new_state["total_exposure"] = _round(total_exposure)
            new_state["views"] = int(new_state.get("views", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "position.account_view",
                    self.id,
                    {
                        "per_account": copy.deepcopy(per_account),
                        "accounts": len(per_account),
                        "total_exposure": _round(total_exposure),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "accounts": len(self.state.get("per_account") or {}),
            "total_exposure": self.state.get("total_exposure", 0.0),
            "views": int(self.state.get("views", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class AttributionAnalyzerBody(Body):
    """归因分析（F-PERF-3）：Brinson 配置/选股/交互三效应。

    portfolio/benchmark 构造注入（各板块权重与收益），每次绩效报告
    触发一次归因：allocation=Σ(wp−wb)rb，selection=Σwb(rp−rb)，
    interaction=Σ(wp−wb)(rp−rb)，三效应之和=组合收益−基准收益
    （恒等式由同板块覆盖保证）。非既有 AttributionBody：彼仅敞口
    聚合无基准，此做基准相对三效应分解，域互斥勿动彼体。
    """

    def __init__(self, body_id="perf.attribution", label="归因分析",
                 portfolio=None, benchmark=None):
        book_p = dict(portfolio or {})
        book_b = dict(benchmark or {})
        if not book_p or not book_b:
            raise ValueError("组合与基准板块表都不能为空")
        for name, book in (("portfolio", book_p), ("benchmark", book_b)):
            for sector, entry in book.items():
                if not isinstance(entry, dict) or "weight" not in entry or "return" not in entry:
                    raise ValueError("%s 板块条目须含 weight/return: %r" % (name, sector))
                weight = float(entry["weight"])
                if weight < 0.0:
                    raise ValueError("%s 板块权重不能为负: %r" % (name, sector))
        self.portfolio = copy.deepcopy(book_p)
        self.benchmark = copy.deepcopy(book_b)
        super().__init__(
            id=body_id,
            subscribe=["metrics.report"],
            produce=["perf.attribution"],
            state={
                "portfolio": copy.deepcopy(book_p),
                "benchmark": copy.deepcopy(book_b),
                "allocation": 0.0,
                "selection": 0.0,
                "interaction": 0.0,
                "total_effect": 0.0,
                "runs": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["perf.attribution"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        portfolio = dict(new_state.get("portfolio") or {})
        benchmark = dict(new_state.get("benchmark") or {})
        for event in events:
            if event.kind != "metrics.report":
                continue
            sectors = sorted(set(portfolio) | set(benchmark))
            allocation = 0.0
            selection = 0.0
            interaction = 0.0
            rp_total = 0.0
            rb_total = 0.0
            by_sector = {}
            for sector in sectors:
                p_entry = dict(portfolio.get(sector) or {})
                b_entry = dict(benchmark.get(sector) or {})
                wp = float(p_entry.get("weight", 0.0))
                rp = float(p_entry.get("return", 0.0))
                wb = float(b_entry.get("weight", 0.0))
                rb = float(b_entry.get("return", 0.0))
                alloc = (wp - wb) * rb
                sel = wb * (rp - rb)
                inter = (wp - wb) * (rp - rb)
                allocation += alloc
                selection += sel
                interaction += inter
                rp_total += wp * rp
                rb_total += wb * rb
                by_sector[sector] = {
                    "allocation": _round(alloc, 6),
                    "selection": _round(sel, 6),
                    "interaction": _round(inter, 6),
                    "portfolio_weight": wp,
                    "benchmark_weight": wb,
                }
            total_effect = allocation + selection + interaction
            new_state["allocation"] = _round(allocation, 6)
            new_state["selection"] = _round(selection, 6)
            new_state["interaction"] = _round(interaction, 6)
            new_state["total_effect"] = _round(total_effect, 6)
            new_state["runs"] = int(new_state.get("runs", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "perf.attribution",
                    self.id,
                    {
                        "allocation": _round(allocation, 6),
                        "selection": _round(selection, 6),
                        "interaction": _round(interaction, 6),
                        "total_effect": _round(total_effect, 6),
                        "portfolio_return": _round(rp_total, 6),
                        "benchmark_return": _round(rb_total, 6),
                        "by_sector": by_sector,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "allocation": self.state.get("allocation", 0.0),
            "selection": self.state.get("selection", 0.0),
            "interaction": self.state.get("interaction", 0.0),
            "total_effect": self.state.get("total_effect", 0.0),
            "runs": int(self.state.get("runs", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class TCAAnalyzerBody(Body):
    """交易成本分析（F-PERF-4）：决策价对成交的累计成本 bp 报告。

    order.intent 缓存决策价，fill.report 逐笔配对：滑点成本=方向化
    价差×qty，费用照付；累计总成本（滑点+费用）占名义额比例折 bp。
    非段 2 exec.slippage（单笔滑点估计）与 exec.cost_model（单笔
    成本分解）：此做累计口径 TCA 报告，三体域互斥勿动彼体。
    """

    def __init__(self, body_id="perf.tca", label="交易成本分析"):
        super().__init__(
            id=body_id,
            subscribe=["order.intent", "fill.report"],
            produce=["perf.tca"],
            state={
                "decision_price": {},
                "trades": 0,
                "cumulative_slip": 0.0,
                "cumulative_fees": 0.0,
                "cumulative_notional": 0.0,
                "cost_bp": 0.0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["perf.tca"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            if event.kind == "order.intent":
                payload = dict(event.payload or {})
                price = float(payload.get("price", 0.0) or 0.0)
                if price > 0.0:
                    new_state["decision_price"][str(event.subject)] = price
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            if event.kind != "fill.report":
                continue
            payload = dict(event.payload or {})
            symbol = str(event.subject)
            side = str(payload.get("side") or "buy")
            qty = int(payload.get("qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            fee = float(payload.get("fee", 0.0) or 0.0)
            reference = float(new_state.get("decision_price", {}).get(symbol, 0.0) or 0.0)
            if qty <= 0 or price <= 0.0 or reference <= 0.0:
                # 无决策价或缺量的成交不入 TCA 配对
                new_state["events"] = int(new_state.get("events", 0)) + 1
                continue
            unit_slip = price - reference if side == "buy" else reference - price
            slip_cost = _round(unit_slip * qty)
            notional = _round(qty * price)
            new_state["trades"] = int(new_state.get("trades", 0)) + 1
            new_state["cumulative_slip"] = _round(float(new_state.get("cumulative_slip", 0.0)) + slip_cost)
            new_state["cumulative_fees"] = _round(float(new_state.get("cumulative_fees", 0.0)) + fee)
            new_state["cumulative_notional"] = _round(float(new_state.get("cumulative_notional", 0.0)) + notional)
            base = float(new_state["cumulative_notional"])
            cost_bp = (
                _round(
                    (float(new_state["cumulative_slip"]) + float(new_state["cumulative_fees"]))
                    / base
                    * 1e4,
                    4,
                )
                if base > 0.0
                else 0.0
            )
            new_state["cost_bp"] = cost_bp
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "perf.tca",
                    symbol,
                    {
                        "slip_cost": slip_cost,
                        "fee": fee,
                        "notional": notional,
                        "cost_bp": cost_bp,
                        "trades": int(new_state["trades"]),
                        "cumulative_slip": new_state["cumulative_slip"],
                        "cumulative_fees": new_state["cumulative_fees"],
                        "cumulative_notional": new_state["cumulative_notional"],
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "trades": int(self.state.get("trades", 0)),
            "cumulative_slip": self.state.get("cumulative_slip", 0.0),
            "cumulative_fees": self.state.get("cumulative_fees", 0.0),
            "cumulative_notional": self.state.get("cumulative_notional", 0.0),
            "cost_bp": self.state.get("cost_bp", 0.0),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class RealtimeMonitorBody(Body):
    """实时监控告警（F-PERF-5）：业务指标阈值越限告警事件。

    metrics.report 业务指标（净值回撤、VaR）越过阈值即产告警事件
    （perf.alert），告警历史封顶留痕。非 run.py 系统级 telemetry
    （引擎延迟/队列深度/进程健康）：彼监控运行时进程，此监控业务
    净值曲线，域互斥勿动彼处。
    """

    def __init__(self, body_id="perf.monitor", label="实时监控",
                 max_drawdown_threshold=-0.05, var_threshold=-0.03):
        dd_limit = float(max_drawdown_threshold)
        var_limit = float(var_threshold)
        if dd_limit >= 0.0:
            raise ValueError("回撤告警阈值必须为负: %r" % (max_drawdown_threshold,))
        if var_limit >= 0.0:
            raise ValueError("VaR 告警阈值必须为负: %r" % (var_threshold,))
        self.max_drawdown_threshold = dd_limit
        self.var_threshold = var_limit
        super().__init__(
            id=body_id,
            subscribe=["metrics.report"],
            produce=["perf.alert"],
            state={
                "max_drawdown_threshold": dd_limit,
                "var_threshold": var_limit,
                "alerts": 0,
                "history": [],
                "reports": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["perf.alert"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        dd_limit = float(new_state.get("max_drawdown_threshold", self.max_drawdown_threshold))
        var_limit = float(new_state.get("var_threshold", self.var_threshold))
        history = list(new_state.get("history") or [])
        for event in events:
            if event.kind != "metrics.report":
                continue
            payload = dict(event.payload or {})
            mdd = float(payload.get("max_drawdown", 0.0) or 0.0)
            var_95 = float(payload.get("var_95", 0.0) or 0.0)
            fired = []
            if mdd <= dd_limit:
                fired.append(
                    {
                        "rule": "max_drawdown",
                        "value": _round(mdd, 8),
                        "threshold": dd_limit,
                        "level": "critical",
                    }
                )
            if var_95 <= var_limit:
                fired.append(
                    {
                        "rule": "var_breach",
                        "value": _round(var_95, 6),
                        "threshold": var_limit,
                        "level": "warning",
                    }
                )
            new_state["reports"] = int(new_state.get("reports", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            for alert in fired:
                history.append(dict(alert))
                if len(history) > 50:
                    history = history[-50:]
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
                out.append(
                    new_event(
                        "Evt",
                        "perf.alert",
                        self.id,
                        dict(alert, as_of=_round(float(event.ts))),
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
            new_state["history"] = history
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "max_drawdown_threshold": self.state.get("max_drawdown_threshold", self.max_drawdown_threshold),
            "var_threshold": self.state.get("var_threshold", self.var_threshold),
            "alerts": int(self.state.get("alerts", 0)),
            "reports": int(self.state.get("reports", 0)),
            "history": list(self.state.get("history") or []),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class StrategyHealthMonitorBody(Body):
    """策略健康度（F-PERF-6）：回撤/收益折算健康评分与分级预警。

    评分=100−回撤罚分+收益加分（双向封顶）：罚分=min(60,|mdd|×400)，
    加分=clamp(net_return×100, −20, +20)；70/40 分界
    healthy/warning/critical。非 runtime/fault HealthLedger：彼为
    组件故障健康账本，此为策略盈亏健康评分，域互斥勿动彼处。
    """

    def __init__(self, body_id="perf.health", label="策略健康度"):
        super().__init__(
            id=body_id,
            subscribe=["metrics.report"],
            produce=["perf.health_report"],
            state={
                "score": 100.0,
                "level": "healthy",
                "history": [],
                "reports": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["perf.health_report"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        history = list(new_state.get("history") or [])
        for event in events:
            if event.kind != "metrics.report":
                continue
            payload = dict(event.payload or {})
            mdd = float(payload.get("max_drawdown", 0.0) or 0.0)
            net_return = float(payload.get("net_return", 0.0) or 0.0)
            dd_penalty = min(60.0, abs(mdd) * 400.0)
            return_bonus = max(-20.0, min(20.0, net_return * 100.0))
            score = _round(max(0.0, min(100.0, 100.0 - dd_penalty + return_bonus)), 2)
            if score >= 70.0:
                level = "healthy"
            elif score >= 40.0:
                level = "warning"
            else:
                level = "critical"
            history.append(score)
            if len(history) > 20:
                history = history[-20:]
            new_state["score"] = score
            new_state["level"] = level
            new_state["history"] = history
            new_state["reports"] = int(new_state.get("reports", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "perf.health_report",
                    self.id,
                    {
                        "score": score,
                        "level": level,
                        "dd_penalty": _round(dd_penalty, 4),
                        "return_bonus": _round(return_bonus, 4),
                        "net_return": net_return,
                        "max_drawdown": mdd,
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "score": self.state.get("score", 100.0),
            "level": self.state.get("level", "healthy"),
            "reports": int(self.state.get("reports", 0)),
            "history": list(self.state.get("history") or []),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class MetricsExporterBody(Body):
    """指标导出（F-PERF-8）：内部绩效指标转 Prometheus 文本。

    旁路订阅 metrics.report 内部流（该流本身零改动），每份报告渲染
    为 Prometheus gauge 文本块输出（perf.export）。非 run.py
    telemetry：彼走系统控制台，此把业务指标注册表转外部监控格式。
    """

    METRICS = ("equity", "net_return", "max_drawdown", "sharpe", "sortino", "var_95", "cvar_95")

    def __init__(self, body_id="perf.exporter", label="指标导出"):
        super().__init__(
            id=body_id,
            subscribe=["metrics.report"],
            produce=["perf.export"],
            state={
                "registry": list(self.METRICS),
                "exports": 0,
                "events": 0,
                "passed": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["perf.export"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        registry = list(new_state.get("registry") or self.METRICS)
        for event in events:
            if event.kind != "metrics.report":
                continue
            payload = dict(event.payload or {})
            lines = []
            for name in registry:
                value = float(payload.get(name, 0.0) or 0.0)
                metric = "dsh_" + name
                lines.append("# HELP %s %s gauge" % (metric, name))
                lines.append("# TYPE %s gauge" % metric)
                lines.append("%s %r" % (metric, value))
            text = "\n".join(lines)
            new_state["exports"] = int(new_state.get("exports", 0)) + 1
            new_state["events"] = int(new_state.get("events", 0)) + 1
            out.append(
                new_event(
                    "Evt",
                    "perf.export",
                    self.id,
                    {
                        "format": "prometheus",
                        "text": text,
                        "metrics": len(registry),
                        "as_of": _round(float(event.ts)),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            new_state["passed"] = int(new_state.get("passed", 0)) + 1
        return new_state, out

    def stats(self) -> dict:
        return {
            "registry": len(self.state.get("registry") or self.METRICS),
            "exports": int(self.state.get("exports", 0)),
            "events": int(self.state.get("events", 0)),
            "passed": int(self.state.get("passed", 0)),
        }


class DualMaSignalBody(Body):
    """双均线策略算子：fast/slow 均线金叉提交候选、死叉整仓离场。

    只消费真实收盘价（market.bar.clean）；factor.value 仅用于保持「因子→信号」链路观测。
    策略状态（收盘序列/趋势/在场标记）保存在统一体 state 内，参数可配置。
    """

    def __init__(self, body_id="signal.threshold", label="双均线信号", fast=5, slow=20,
                 min_spread=0.0, extra_streams=None):
        self.fast = max(1, int(fast))
        self.slow = max(self.fast + 1, int(slow))
        self.min_spread = abs(float(min_spread))
        stream_names = ["market.bar.clean"]
        for name in (extra_streams or ()):
            if str(name) not in stream_names:
                stream_names.append(str(name))
        super().__init__(
            id=body_id,
            subscribe=stream_names,
            produce=["pool.command"],
            state={
                "bars": 0,
                "signals": 0,
                "expires": 0,
                "mas": {},
                "trend": {},
                "active": {},
                "last": {},
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["pool.command"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        mas = dict(new_state.get("mas") or {})
        trend = dict(new_state.get("trend") or {})
        active = dict(new_state.get("active") or {})
        out = []
        bars = int(new_state.get("bars", 0))
        signals = int(new_state.get("signals", 0))
        expires = int(new_state.get("expires", 0))
        for event in events:
            if event.kind != "market.bar.clean":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            entry = mas.get(symbol)
            if entry is None:
                entry = {
                    "fast": family_b.rolling_mean_init(self.fast),
                    "slow": family_b.rolling_mean_init(self.slow),
                    "prev_fast": None,
                    "prev_slow": None,
                }
            price = _round(close, 4)
            fast_state, fast_now = family_b.rolling_mean(entry["fast"], price)
            slow_state, slow_now = family_b.rolling_mean(entry["slow"], price)
            fast_prev = entry["prev_fast"]
            slow_prev = entry["prev_slow"]
            entry["fast"] = fast_state
            entry["slow"] = slow_state
            entry["prev_fast"] = fast_now
            entry["prev_slow"] = slow_now
            mas[symbol] = entry
            bars += 1
            if slow_now is None or slow_prev is None:
                # 慢线窗口未满（等价旧口径 len(prices) < slow + 1）
                continue
            now_trend = "up" if fast_now > slow_now else (
                "down" if fast_now < slow_now else str(trend.get(symbol, "flat"))
            )
            known = symbol in trend
            if known:
                prev_trend = "up" if fast_prev > slow_prev else (
                    "down" if fast_prev < slow_prev else str(trend.get(symbol, "flat"))
                )
            else:
                # 首次形成完整窗口：视为从无趋势进入当前趋势
                prev_trend = "flat"
            trend[symbol] = now_trend
            spread = (fast_now / slow_now - 1.0) if slow_now > 0.0 else 0.0
            if abs(spread) < self.min_spread:
                continue
            date = str(payload.get("date") or "")
            if now_trend == "up" and prev_trend != "up" and not active.get(symbol):
                score = max(1, int(round(abs(spread) * 1000.0)))
                signals += 1
                active[symbol] = True
                new_state["last"] = {
                    "id": symbol, "side": "buy", "score": score, "date": date,
                }
                out.append(
                    new_event(
                        "Cmd",
                        "pool.command",
                        symbol,
                        {
                            "op": "submit",
                            "id": symbol,
                            "score": score,
                            "price": _round(close),
                            "record": {
                                "strategy": "dual_ma",
                                "fast": self.fast,
                                "slow": self.slow,
                                "fast_ma": _round(fast_now, 4),
                                "slow_ma": _round(slow_now, 4),
                                "spread": _round(spread, 6),
                                "close": _round(close, 4),
                                "price": _round(close),
                                "date": date,
                            },
                        },
                        {
                            "body": self.id,
                            "idempotency_key": "dualma:%s:%s:up" % (symbol, date or bars),
                        },
                        ts=float(event.ts),
                    )
                )
            elif now_trend == "down" and prev_trend != "down" and active.get(symbol):
                expires += 1
                active[symbol] = False
                new_state["last"] = {
                    "id": symbol, "side": "sell", "score": 0, "date": date,
                }
                out.append(
                    new_event(
                        "Cmd",
                        "pool.command",
                        symbol,
                        {
                            "op": "expire",
                            "id": symbol,
                            "record": {
                                "strategy": "dual_ma",
                                "reason": "death_cross",
                                "close": _round(close, 4),
                                "date": date,
                            },
                        },
                        {
                            "body": self.id,
                            "idempotency_key": "dualma:%s:%s:down" % (symbol, date or bars),
                        },
                        ts=float(event.ts),
                    )
                )
        new_state["mas"] = mas
        new_state["trend"] = trend
        new_state["active"] = active
        new_state["bars"] = bars
        new_state["signals"] = signals
        new_state["expires"] = expires
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        active = dict(self.state.get("active") or {})
        return {
            "bars": int(self.state.get("bars", 0)),
            "signals": int(self.state.get("signals", 0)),
            "expires": int(self.state.get("expires", 0)),
            "fast": self.fast,
            "slow": self.slow,
            "active": sum(1 for item in active.values() if item),
            "symbols": len(dict(self.state.get("mas") or {})),
            "last": {
                "id": str(last.get("id", "")),
                "side": str(last.get("side", "")),
                "date": str(last.get("date", "")),
            },
        }


class WeightsBody(Body):
    """权重计算：只认停留池来源的阶段变化，并按最新收盘价定价。

    - 只在阶段真正变化时产出目标（Resident→买、Resident→Leaving→卖），
      避免同一次 submit 的多次 delta 重复下单；
    - 价格取最近一根 ``market.bar.clean`` 收盘价，避免用提交时的陈旧价格成交；
    - ``mode`` 决定进入权重（F-PORT-1 三模式）：
      ``equal`` 等权（``self.weight`` 原样）、``market_value`` 市值权
      （自身收盘价 / Resident 收盘价合计）、``signal_strength`` 信号强度权
      （源 delta 携带的最新 score / Resident score 合计）；两比例模式分母
      ≤0 时回退 ``self.weight``，结果 ``_round(w, 6)``；Leaving/Terminated
      三模式一致清零；
    - 每 optimize_period 根收盘 Bar 在周期路径上运行一次 formulas.family_d 的
      LW2004 协方差收缩 + Spinu 风险平价，结果只作为载荷里的 advisory 字段
      ``risk_weight``，不改变实际发出的目标权重（§13.5 形态 D 仅走
      周期路径，绝不进入逐事件热路径）。
    """

    MODES = ("equal", "market_value", "signal_strength")

    def __init__(self, body_id="portfolio.weights", label="权重计算",
                 source="pool.resident", weight=0.2, mode="equal",
                 optimize_period=20, optimize_window=30):
        mode = str(mode or "equal")
        if mode not in self.MODES:
            raise ValueError(
                "权重模式必须是 equal/market_value/signal_strength: %r" % (mode,))
        self.source = str(source)
        self.weight = float(weight)
        self.mode = mode
        self.optimize_period = max(1, int(optimize_period))
        self.optimize_window = max(2, int(optimize_window))
        super().__init__(
            id=body_id,
            # 收盘 Bar 用于给目标价提供最新真实价格
            subscribe=["pool.delta", "market.bar.clean"],
            produce=["portfolio.target"],
            state={
                "targets": 0,
                "mode": self.mode,
                "last": {},
                "phases": {},
                "scores": {},
                "closes": {},
                "prev": {},
                "returns": {},
                "bars": 0,
                "risk_weights": {},
                "optimize": {"runs": 0, "last_status": "", "iterations": 0},
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.target"]

    def _optimize(self, returns, risk_weights, optimize):
        """周期路径：LW2004 协方差收缩 + 风险平价（§13.7 形态 D）。

        未收敛或历史不足时保持上一轮风险权重，确定性降级。
        """
        symbols = sorted(
            symbol for symbol, series in returns.items() if len(series) >= 2
        )
        optimize["runs"] = int(optimize.get("runs", 0)) + 1
        if len(symbols) < 2:
            optimize["last_status"] = "insufficient_history"
            return risk_weights
        width = min(len(returns[symbol]) for symbol in symbols)
        columns = [
            [returns[symbol][len(returns[symbol]) - width + index]
             for index in range(width)]
            for symbol in symbols
        ]
        rows = [list(row) for row in zip(*columns)]
        try:
            lw = family_d.cov_shrinkage(rows)
            rp = family_d.risk_parity(lw["cov"])
        except ValueError:
            optimize["last_status"] = "optimizer_error"
            return risk_weights
        optimize["last_status"] = str(rp["status"])
        optimize["iterations"] = int(rp["iterations"])
        if rp["converged"]:
            risk_weights = {
                symbol: float(item)
                for symbol, item in zip(symbols, rp["weights"])
            }
        return risk_weights

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        phases = dict(new_state.get("phases") or {})
        scores = dict(new_state.get("scores") or {})
        closes = dict(new_state.get("closes") or {})
        prev = dict(new_state.get("prev") or {})
        returns = dict(new_state.get("returns") or {})
        risk_weights = dict(new_state.get("risk_weights") or {})
        optimize = dict(new_state.get("optimize") or {})
        bars = int(new_state.get("bars", 0))
        out = []
        for event in events:
            payload = event.payload or {}
            if event.kind == "market.bar.clean":
                symbol = str(payload.get("id") or event.subject)
                try:
                    close = float(payload.get("close", 0.0) or 0.0)
                except (TypeError, ValueError):
                    continue
                if close <= 0.0:
                    continue
                price = _round(close)
                last = float(prev.get(symbol) or 0.0)
                prev[symbol] = price
                closes[symbol] = price
                bars += 1
                if last <= 0.0:
                    continue
                series = list(returns.get(symbol) or [])
                series.append((price - last) / last)
                if len(series) > self.optimize_window:
                    series = series[-self.optimize_window:]
                returns[symbol] = series
                if bars % self.optimize_period == 0:
                    risk_weights = self._optimize(returns, risk_weights, optimize)
                continue
            meta = event.meta or {}
            if str(meta.get("body") or "") != self.source:
                continue
            record = payload.get("record") or {}
            phase = str(record.get("phase") or "")
            entity_id = str(payload.get("id") or event.subject)
            if self.mode == "signal_strength":
                # 信号强度权：每条源 delta 累积最新 score（源过滤后、阶段闸门前）
                try:
                    scores[entity_id] = float(record.get("score", 0) or 0)
                except (TypeError, ValueError):
                    scores[entity_id] = 0.0
            previous = str(phases.get(entity_id) or "")
            phases[entity_id] = phase
            if phase == "Resident" and previous != "Resident":
                if self.mode == "market_value":
                    # 市值权：进入权重＝自身收盘价 / Resident 收盘价合计
                    total = sum(
                        float(closes.get(symbol) or 0.0)
                        for symbol, current in phases.items()
                        if current == "Resident"
                    )
                    weight = self.weight if total <= 0.0 else _round(
                        float(closes.get(entity_id) or 0.0) / total, 6)
                elif self.mode == "signal_strength":
                    # 信号强度权：进入权重＝自身 score / Resident score 合计
                    total = sum(
                        float(scores.get(symbol) or 0.0)
                        for symbol, current in phases.items()
                        if current == "Resident"
                    )
                    weight = self.weight if total <= 0.0 else _round(
                        float(scores.get(entity_id) or 0.0) / total, 6)
                else:
                    weight = self.weight
            elif phase in ("Leaving", "Terminated") and previous == "Resident":
                weight = 0.0
            else:
                # 同一阶段的重复 delta 或尚未停留的阶段，不重复下单
                continue
            price = closes.get(entity_id) or payload.get("price") or record.get("price") or 10.0
            try:
                price = float(price)
            except (TypeError, ValueError):
                price = 10.0
            if price <= 0.0:
                price = 10.0
            new_state["targets"] = int(new_state.get("targets", 0)) + 1
            new_state["last"] = {
                "id": entity_id,
                "weight": weight,
                "phase": phase,
            }
            out.append(
                new_event(
                    "Evt",
                    "portfolio.target",
                    entity_id,
                    {
                        "id": entity_id,
                        "weight": weight,
                        "price": _round(price),
                        "phase": phase,
                        "risk_weight": _round(
                            float(risk_weights.get(entity_id) or 0.0), 6
                        ),
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["phases"] = phases
        new_state["scores"] = scores
        new_state["closes"] = closes
        new_state["prev"] = prev
        new_state["returns"] = returns
        new_state["risk_weights"] = risk_weights
        new_state["optimize"] = optimize
        new_state["bars"] = bars
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        optimize = dict(self.state.get("optimize") or {})
        return {
            "targets": int(self.state.get("targets", 0)),
            "last": {
                "id": str(last.get("id", "")),
                "weight": _round(last.get("weight", 0.0), 4),
                "phase": str(last.get("phase", "")),
            },
            "optimize": {
                "runs": int(optimize.get("runs", 0)),
                "last_status": str(optimize.get("last_status", "")),
                "iterations": int(optimize.get("iterations", 0)),
                "symbols": len(dict(self.state.get("risk_weights") or {})),
            },
        }


class PortfolioOptimizerBody(Body):
    """独立组合优化算子（F-PORT-2）：收盘收益 → LW2004 协方差收缩 →
    risk_parity（Spinu）/ min_variance / equal_weight，每 optimize_period
    根收盘 Bar 跑一轮，产出 portfolio.optimized（advisory，默认链无消费者）。

    WeightsBody 内嵌的周期优化路径保留不动（§13.5 形态 D）；本算子把
    优化抽为独立可复用的统一体，覆盖 F-PORT-2 的独立形态要求。
    """

    METHODS = ("risk_parity", "min_variance", "equal_weight")

    def __init__(self, body_id="portfolio.optimizer", label="组合优化",
                 method="risk_parity", optimize_period=20, optimize_window=30):
        method = str(method)
        if method not in self.METHODS:
            raise ValueError(
                "优化方法必须是 risk_parity/min_variance/equal_weight: %r" % (method,)
            )
        self.method = method
        self.optimize_period = max(1, int(optimize_period))
        self.optimize_window = max(2, int(optimize_window))
        super().__init__(
            id=body_id,
            subscribe=["market.bar.clean"],
            produce=["portfolio.optimized"],
            state={
                "method": self.method,
                "bars": 0,
                "prev": {},
                "returns": {},
                "runs": 0,
                "last_status": "",
                "last_weights": {},
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["portfolio.optimized"]

    def _optimize(self, returns):
        """一轮优化：方法分派 + 确定性降级，返回 (weights, status)。"""
        symbols = sorted(
            symbol for symbol, series in returns.items() if len(series) >= 2
        )
        if len(symbols) < 2:
            return {}, "insufficient_history"
        if self.method == "equal_weight":
            return (
                {symbol: _round(1.0 / len(symbols), 6) for symbol in symbols},
                "equal_weight",
            )
        width = min(len(returns[symbol]) for symbol in symbols)
        columns = [
            [returns[symbol][len(returns[symbol]) - width + index]
             for index in range(width)]
            for symbol in symbols
        ]
        rows = [list(row) for row in zip(*columns)]
        try:
            cov = family_d.cov_shrinkage(rows)["cov"]
            if self.method == "min_variance":
                result = family_d.min_variance(cov)
            else:
                result = family_d.risk_parity(cov)
        except ValueError:
            return {}, "optimizer_error"
        weights = {
            symbol: _round(float(item), 6)
            for symbol, item in zip(symbols, result["weights"])
        }
        return weights, str(result["status"])

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        prev = dict(new_state.get("prev") or {})
        returns = dict(new_state.get("returns") or {})
        bars = int(new_state.get("bars", 0))
        out = []
        for event in events:
            if event.kind != "market.bar.clean":
                continue
            payload = event.payload or {}
            symbol = str(payload.get("id") or event.subject)
            try:
                close = float(payload.get("close", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if close <= 0.0:
                continue
            price = _round(close)
            last = float(prev.get(symbol) or 0.0)
            prev[symbol] = price
            bars += 1
            if last > 0.0:
                series = list(returns.get(symbol) or [])
                series.append((price - last) / last)
                if len(series) > self.optimize_window:
                    series = series[-self.optimize_window:]
                returns[symbol] = series
            if bars % self.optimize_period != 0:
                continue
            new_state["runs"] = int(new_state.get("runs", 0)) + 1
            weights, status = self._optimize(returns)
            new_state["last_status"] = status
            if not weights:
                continue
            new_state["last_weights"] = weights
            out.append(
                new_event(
                    "Evt",
                    "portfolio.optimized",
                    "portfolio",
                    {
                        "method": self.method,
                        "weights": weights,
                        "status": status,
                        "symbols": len(weights),
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["prev"] = prev
        new_state["returns"] = returns
        new_state["bars"] = bars
        return new_state, out

    def stats(self) -> dict:
        return {
            "method": str(self.state.get("method") or self.method),
            "bars": int(self.state.get("bars", 0)),
            "runs": int(self.state.get("runs", 0)),
            "last_status": str(self.state.get("last_status") or ""),
            "symbols": len(self.state.get("last_weights") or {}),
        }


class RiskGateBody(Body):
    """风控闸门：单标的目标权重上限＋总仓位/净敞口上限（F-RISK-1）。

    三道闸（批内增量扣减口径）：
    - max_weight：单标的权重上限（负权重亦拦），超限产出审计链四节点事件；
    - max_total_weight：批内已放行权重绝对值之和（Σ|w|）上限；
    - max_net_exposure：批内已放行权重代数和（|Σw|）上限，多空对冲可互抵。
    后两道默认 1.0（默认链 5 标的 × 0.2 恰好触界不破，行为不变），
    传 None 关闭。零权重转卖单。
    """

    def __init__(self, body_id="risk.gate", label="风控闸门", max_weight=0.3,
                 max_total_weight=1.0, max_net_exposure=1.0):
        self.max_weight = float(max_weight)
        self.max_total_weight = (
            None if max_total_weight is None else float(max_total_weight)
        )
        self.max_net_exposure = (
            None if max_net_exposure is None else float(max_net_exposure)
        )
        if self.max_total_weight is not None and self.max_total_weight <= 0.0:
            raise ValueError("总仓位上限 max_total_weight 必须为正: %r" % (max_total_weight,))
        if self.max_net_exposure is not None and self.max_net_exposure <= 0.0:
            raise ValueError("净敞口上限 max_net_exposure 必须为正: %r" % (max_net_exposure,))
        super().__init__(
            id=body_id,
            subscribe=["portfolio.target"],
            produce=["order.risk_ok", "risk.rule_hit", "risk.block", "risk.alert"],
            state={
                "approved": 0,
                "blocked": 0,
                "limits": {
                    "max_weight": self.max_weight,
                    "max_total_weight": self.max_total_weight,
                    "max_net_exposure": self.max_net_exposure,
                },
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.risk_ok", "risk.rule_hit", "risk.block", "risk.alert"]
        # 审计环：实例级、不进 state（保 digest；PoolBody.recent_alerts 先例）
        self._audit = deque(maxlen=200)
        self._chain_seq = 0

    def _block_chain(self, new_state, out, chain, entity_id, weight, limit, rule, ts):
        """拦截链节点②③④：规则命中→拦截→告警（blocked 计数随链自增）。"""
        new_state["blocked"] = int(new_state.get("blocked", 0)) + 1
        evt_hit = new_event(
            "Evt",
            "risk.rule_hit",
            entity_id,
            {
                "id": entity_id,
                "weight": _round(weight, 4),
                "limit": limit,
                "rule": rule,
            },
            {"body": self.id},
            ts=ts,
        )
        _audit_record(
            self._audit, chain, 2, "rule_hit", "risk.rule_hit", rule,
            entity_id, self.id, evt_hit.id, ts,
            {"weight": _round(weight, 4), "limit": limit},
        )
        evt_block = new_event(
            "Evt",
            "risk.block",
            entity_id,
            {
                "id": entity_id,
                "weight": _round(weight, 4),
                "limit": limit,
                "rule": rule,
            },
            {"body": self.id},
            ts=ts,
        )
        _audit_record(
            self._audit, chain, 3, "block", "risk.block", rule,
            entity_id, self.id, evt_block.id, ts,
            {"weight": _round(weight, 4), "limit": limit},
        )
        evt_alert = new_event(
            "Evt",
            "risk.alert",
            entity_id,
            {
                "id": entity_id,
                "weight": _round(weight, 4),
                "limit": limit,
                "reason": rule,
            },
            {"body": self.id},
            ts=ts,
        )
        _audit_record(
            self._audit, chain, 4, "alert", "risk.alert", rule,
            entity_id, self.id, evt_alert.id, ts,
            {"reason": rule},
        )
        out.extend([evt_hit, evt_block, evt_alert])

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        gross = 0.0
        net = 0.0
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            weight = float(payload.get("weight", 0.0) or 0.0)
            price = float(payload.get("price", 10.0) or 10.0)
            if price <= 0.0:
                price = 10.0
            ts = float(event.ts)
            self._chain_seq += 1
            chain = self._chain_seq
            # 节点①：订单事件（portfolio.target 入口，事件级可审计）
            _audit_record(
                self._audit, chain, 1, "order", "portfolio.target", "max_weight",
                entity_id, str((event.meta or {}).get("body") or ""), event.id, ts,
                {"weight": _round(weight, 4), "limit": self.max_weight},
            )
            if weight > self.max_weight or weight < 0.0:
                self._block_chain(
                    new_state, out, chain, entity_id, weight,
                    self.max_weight, "max_weight", ts,
                )
                continue
            next_gross = gross + abs(weight)
            next_net = net + weight
            if (
                self.max_total_weight is not None
                and next_gross > self.max_total_weight + 1e-9
            ):
                self._block_chain(
                    new_state, out, chain, entity_id, weight,
                    self.max_total_weight, "max_total_weight", ts,
                )
                continue
            if (
                self.max_net_exposure is not None
                and abs(next_net) > self.max_net_exposure + 1e-9
            ):
                self._block_chain(
                    new_state, out, chain, entity_id, weight,
                    self.max_net_exposure, "max_net_exposure", ts,
                )
                continue
            gross, net = next_gross, next_net
            side = "buy" if weight > 0.0 else "sell"
            new_state["approved"] = int(new_state.get("approved", 0)) + 1
            evt_ok = new_event(
                "Evt",
                "order.risk_ok",
                entity_id,
                {
                    "id": entity_id,
                    "weight": _round(weight, 4),
                    "side": side,
                    "price": _round(price),
                    "ts": ts,
                },
                {"body": self.id},
                ts=ts,
            )
            # 放行链：节点②' 风控通过（order.risk_ok）
            _audit_record(
                self._audit, chain, 2, "pass", "order.risk_ok", "max_weight",
                entity_id, self.id, evt_ok.id, ts,
                {"weight": _round(weight, 4), "side": side},
            )
            out.append(evt_ok)
        return new_state, out

    def audit_records(self) -> list:
        """审计记录（时间升序，环内最多 200 条）。"""
        return list(self._audit)

    def stats(self) -> dict:
        return {
            "approved": int(self.state.get("approved", 0)),
            "blocked": int(self.state.get("blocked", 0)),
            "limits": dict(self.state.get("limits") or {}),
        }


class RiskDrawdownBody(Body):
    """回撤监控卡片：跟踪成交名义敞口；超限产出审计链告警（无拦截节点）。"""

    def __init__(self, body_id="risk.drawdown", label="回撤监控", limit=200000.0):
        self.limit = float(limit)
        super().__init__(
            id=body_id,
            subscribe=["position.update"],
            produce=["risk.rule_hit", "risk.alert"],
            state={
                "updates": 0,
                "exposure": 0.0,
                "alerts": 0,
                "limit": self.limit,
                "breached": False,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.rule_hit", "risk.alert"]
        # 审计环：实例级、不进 state（保 digest）
        self._audit = deque(maxlen=200)
        self._chain_seq = 0

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = event.payload or {}
            qty = int(payload.get("signed_qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            new_state["exposure"] = _round(
                float(new_state.get("exposure", 0.0)) + qty * price
            )
            breached = abs(float(new_state["exposure"])) > self.limit
            if breached and not bool(new_state.get("breached")):
                new_state["breached"] = True
                new_state["alerts"] = int(new_state.get("alerts", 0)) + 1
                entity_id = str(payload.get("id") or event.subject)
                ts = float(event.ts)
                self._chain_seq += 1
                chain = self._chain_seq
                # 节点①：仓位更新（position.update 入口）
                _audit_record(
                    self._audit, chain, 1, "order", "position.update", "exposure_limit",
                    entity_id, str((event.meta or {}).get("body") or ""), event.id, ts,
                    {"signed_qty": qty, "price": price},
                )
                # 节点②：规则命中（exposure_limit）
                evt_hit = new_event(
                    "Evt",
                    "risk.rule_hit",
                    entity_id,
                    {
                        "reason": "exposure_limit",
                        "exposure": new_state["exposure"],
                        "limit": self.limit,
                        "rule": "exposure_limit",
                    },
                    {"body": self.id},
                    ts=ts,
                )
                _audit_record(
                    self._audit, chain, 2, "rule_hit", "risk.rule_hit", "exposure_limit",
                    entity_id, self.id, evt_hit.id, ts,
                    {"exposure": new_state["exposure"], "limit": self.limit},
                )
                # 节点④：告警（边缘触发，无③拦截对象）
                evt_alert = new_event(
                    "Evt",
                    "risk.alert",
                    entity_id,
                    {
                        "reason": "exposure_limit",
                        "exposure": new_state["exposure"],
                        "limit": self.limit,
                    },
                    {"body": self.id},
                    ts=ts,
                )
                _audit_record(
                    self._audit, chain, 4, "alert", "risk.alert", "exposure_limit",
                    entity_id, self.id, evt_alert.id, ts,
                    {"exposure": new_state["exposure"], "limit": self.limit},
                )
                out.extend([evt_hit, evt_alert])
        return new_state, out

    def audit_records(self) -> list:
        """审计记录（时间升序，环内最多 200 条）。"""
        return list(self._audit)

    def stats(self) -> dict:
        return {
            "updates": int(self.state.get("updates", 0)),
            "exposure": _round(self.state.get("exposure", 0.0)),
            "alerts": int(self.state.get("alerts", 0)),
            "limit": self.limit,
        }


class DrawdownControllerBody(Body):
    """净值回撤控制（F-RISK-4）：峰值回撤越阈则减仓/清仓（建议性输出）。

    订阅 position.snapshot 的净值序列：净值新高上移峰值，回撤 =
    (peak - equity)/peak；回撤 ≥ clear_threshold 建议"clear"（目标敞口
    归零），≥ reduce_threshold 建议"reduce"（敞口缩至 reduce_scale），
    回落解 除。动作沿边缘触发发 risk.drawdown_ctrl 事件（含
    equity/peak/drawdown/action/scale），并附 risk.alert 告警。输出为
    建议流，不接入订单路径（执行接线属后续任务）；与 RiskDrawdownBody
    （F-RISK-8，敞口监控）语义无关、互不复用。
    """

    def __init__(self, body_id="risk.drawdown_ctrl", label="净值回撤控制",
                 reduce_threshold=0.05, clear_threshold=0.10,
                 reduce_scale=0.5):
        self.reduce_threshold = float(reduce_threshold)
        self.clear_threshold = float(clear_threshold)
        self.reduce_scale = float(reduce_scale)
        super().__init__(
            id=body_id,
            subscribe=["position.snapshot"],
            produce=["risk.drawdown_ctrl", "risk.alert"],
            state={
                "peak": 0.0,
                "equity": 0.0,
                "drawdown": 0.0,
                "action": "watch",
                "updates": 0,
                "advisories": 0,
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["risk.drawdown_ctrl", "risk.alert"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = event.payload or {}
            if "equity" not in payload:
                continue
            try:
                equity = float(payload.get("equity", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            if equity <= 0.0:
                continue
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            peak = max(float(new_state.get("peak", 0.0) or 0.0), equity)
            drawdown = (peak - equity) / peak if peak > 0.0 else 0.0
            action = "watch"
            scale = 1.0
            if drawdown >= self.clear_threshold:
                action = "clear"
                scale = 0.0
            elif drawdown >= self.reduce_threshold:
                action = "reduce"
                scale = self.reduce_scale
            new_state["peak"] = peak
            new_state["equity"] = equity
            new_state["drawdown"] = _round(drawdown, 8)
            if action == new_state.get("action"):
                new_state["action"] = action
                continue
            new_state["action"] = action
            new_state["advisories"] = int(new_state.get("advisories", 0)) + 1
            detail = {
                "equity": _round(equity),
                "peak": _round(peak),
                "drawdown": _round(drawdown, 8),
                "action": action,
                "scale": _round(scale),
            }
            out.append(
                new_event(
                    "Evt",
                    "risk.drawdown_ctrl",
                    "portfolio",
                    dict(detail, kind="drawdown_ctrl"),
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
            if action in ("reduce", "clear"):
                out.append(
                    new_event(
                        "Evt",
                        "risk.alert",
                        "portfolio",
                        {"reason": "drawdown_%s" % action, **detail},
                        {"body": self.id},
                        ts=float(event.ts),
                    )
                )
        return new_state, out

    def stats(self) -> dict:
        return {
            "updates": int(self.state.get("updates", 0)),
            "advisories": int(self.state.get("advisories", 0)),
            "equity": _round(self.state.get("equity", 0.0)),
            "peak": _round(self.state.get("peak", 0.0)),
            "drawdown": _round(self.state.get("drawdown", 0.0), 6),
            "action": str(self.state.get("action", "watch")),
            "reduce_threshold": _round(self.reduce_threshold, 6),
            "clear_threshold": _round(self.clear_threshold, 6),
        }


class OrderIntentBody(Body):
    """订单意图（F-ORD-1 目标−当前差额）：target = weight*notional/price，
    delta = target − 已成交持仓；delta>0 买差额、delta<0 减仓、delta=0 跳过；
    清仓（weight<=0）按已成交持仓数量下单，行为不变。"""

    def __init__(self, body_id="order.intent_gen", label="订单意图生成", notional=2000.0):
        self.notional = float(notional)
        super().__init__(
            id=body_id,
            # 成交回写的持仓变化用于差额与清仓计算（不读账本内部状态）
            subscribe=["order.risk_ok", "position.update"],
            produce=["order.intent"],
            state={"intents": 0, "last": {}, "positions": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.intent"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        positions = dict(new_state.get("positions") or {})
        out = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            if event.kind == "position.update":
                signed = int(payload.get("signed_qty", 0) or 0)
                positions[entity_id] = int(positions.get(entity_id, 0)) + signed
                continue
            weight = float(payload.get("weight", 0.0) or 0.0)
            price = float(payload.get("price", 10.0) or 10.0)
            if price <= 0.0:
                price = 10.0
            close_all = weight <= 0.0
            if close_all:
                qty = int(positions.get(entity_id, 0))
                if qty <= 0:
                    # 无持仓可平，不产订单
                    continue
                side = str(payload.get("side") or "sell")
                target_qty = 0
            else:
                # 目标−当前差额：差额为零（含目标 < 1 股）不下单
                target_qty = int(weight * self.notional / price)
                delta = target_qty - int(positions.get(entity_id, 0))
                if delta == 0:
                    continue
                if delta > 0:
                    qty = delta
                    side = "buy"
                else:
                    qty = -delta
                    side = "sell"
            new_state["intents"] = int(new_state.get("intents", 0)) + 1
            new_state["last"] = {"id": entity_id, "side": side, "qty": qty}
            out.append(
                new_event(
                    "Evt",
                    "order.intent",
                    entity_id,
                    {
                        "id": entity_id,
                        "side": side,
                        "qty": qty,
                        "close_all": close_all,
                        "target": target_qty,
                        "current": int(positions.get(entity_id, 0)),
                        "weight": _round(weight, 4),
                        "price": _round(price),
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        new_state["positions"] = positions
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "intents": int(self.state.get("intents", 0)),
            "last": {
                "id": str(last.get("id", "")),
                "side": str(last.get("side", "")),
                "qty": int(last.get("qty", 0)),
            },
        }


class OrderRouterBody(Body):
    """订单路由：附加模拟撮合路由标记。"""

    def __init__(self, body_id="order.router", label="订单路由", route="SIM"):
        self.route = str(route)
        super().__init__(
            id=body_id,
            subscribe=["order.intent"],
            produce=["order.routed"],
            state={"routed": 0, "last": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["order.routed"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            entity_id = str(payload.get("id") or event.subject)
            payload["route"] = self.route
            new_state["routed"] = int(new_state.get("routed", 0)) + 1
            new_state["last"] = {"id": entity_id, "route": self.route}
            out.append(
                new_event(
                    "Evt",
                    "order.routed",
                    entity_id,
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "routed": int(self.state.get("routed", 0)),
            "last": {"id": str(last.get("id", "")), "route": str(last.get("route", ""))},
        }


class MatcherBody(Body):
    """模拟撮合：买价上浮、卖价下压，立即成交并收固定费率。"""

    def __init__(self, body_id="exec.matcher", label="模拟撮合", fee_rate=0.0003):
        self.fee_rate = float(fee_rate)
        super().__init__(
            id=body_id,
            subscribe=["order.routed"],
            produce=["fill.report"],
            state={"fills": 0, "last": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["fill.report"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            side = str(payload.get("side") or "buy")
            qty = int(payload.get("qty", 0) or 0)
            base_price = float(payload.get("price", 10.0) or 10.0)
            if base_price <= 0.0:
                base_price = 10.0
            price = base_price * (1.0 + 0.0005 if side == "buy" else 1.0 - 0.0005)
            price = _round(price)
            fee = _round(price * abs(qty) * self.fee_rate)
            new_state["fills"] = int(new_state.get("fills", 0)) + 1
            new_state["last"] = {
                "id": entity_id,
                "side": side,
                "qty": qty,
                "price": price,
            }
            out.append(
                new_event(
                    "Evt",
                    "fill.report",
                    entity_id,
                    {
                        "id": entity_id,
                        "side": side,
                        "qty": qty,
                        "close_all": bool(payload.get("close_all")),
                        "price": price,
                        "fee": fee,
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "fills": int(self.state.get("fills", 0)),
            "last": {
                "id": str(last.get("id", "")),
                "side": str(last.get("side", "")),
                "qty": int(last.get("qty", 0)),
                "price": _round(last.get("price", 0.0)),
            },
        }


class FillHandlerBody(Body):
    """成交处理：把成交回报翻译为带符号持仓变化。"""

    def __init__(self, body_id="exec.fill_handler", label="成交处理"):
        super().__init__(
            id=body_id,
            subscribe=["fill.report"],
            produce=["position.update"],
            state={"handled": 0, "last": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["position.update"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = dict(event.payload or {})
            entity_id = str(payload.get("id") or event.subject)
            side = str(payload.get("side") or "buy")
            qty = int(payload.get("qty", 0) or 0)
            signed = qty if side == "buy" else -qty
            payload["signed_qty"] = signed
            payload["id"] = entity_id
            new_state["handled"] = int(new_state.get("handled", 0)) + 1
            new_state["last"] = {"id": entity_id, "signed_qty": signed}
            out.append(
                new_event(
                    "Evt",
                    "position.update",
                    entity_id,
                    payload,
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "handled": int(self.state.get("handled", 0)),
            "last": {
                "id": str(last.get("id", "")),
                "signed_qty": int(last.get("signed_qty", 0)),
            },
        }


class PositionLedgerBody(Body):
    """持仓账本：现金、成本、已实现盈亏、换手与持仓快照。

    成本方法（F-POS-2）cost_method：
    - avg（默认）：加权平均成本（既有语义逐位不变）；
    - fifo：先进先出按批量逐层结转；
    - lifo：后进先出按批量逐层结转。
    批量簿记存 state["lots"]（每符号 [{qty, price}] 开口批量），
    快照载荷仍只含持仓行；部分平仓后 avg_cost 按剩余批量重算。
    公司行为调整落地（F-POS-7）：拆股/分红/退市公告经
    position.corporate_action 产 position.adjustment、帧延迟 1 后
    由本账本落账（拆股改数量与成本并同步批量、分红只加现金、
    退市清零持仓），调整量计入 state["adjustments"]/["dividends"]。
    """

    COST_METHODS = ("avg", "fifo", "lifo")

    def __init__(self, body_id="position.book", label="持仓簿", cash=1000000.0,
                 cost_method="avg"):
        method = str(cost_method)
        if method not in self.COST_METHODS:
            raise ValueError("成本方法必须是 avg/fifo/lifo: %r" % (cost_method,))
        self.cost_method = method
        super().__init__(
            id=body_id,
            # 收盘 Bar 用于逐日盯市，保证净值曲线由真实收盘价驱动；
            # 调整事件经 delay1 帧延迟落账（环内信息延迟一帧切断）
            subscribe=[
                "position.update", "market.bar.clean",
                "position.adjustment.delay",
            ],
            produce=["position.snapshot"],
            state={
                "cash": float(cash),
                "cost_method": self.cost_method,
                "positions": {},
                "lots": {},
                "realized": 0.0,
                "turnover": 0.0,
                "updates": 0,
                "marks": 0,
                "last_date": "",
                "dividends": 0.0,
                "adjustments": 0,
            },
            fn=self._run,
            label=label,
        )
        self.initial_cash = float(cash)
        self.out_kinds = ["position.snapshot"]

    def _close_lots(self, lots, close_qty, price, fallback_cost):
        """按 FIFO/LIFO 消减开口批量，返回 (已实现价差收益, 剩余批量)。

        批量簿记不足时（非冷启动路径）对缺口数量按 avg_cost 兜底，
        保证已实现口径确定性。
        """
        remaining = [dict(lot) for lot in lots]
        if self.cost_method == "lifo":
            remaining.reverse()
        gain = 0.0
        left = int(close_qty)
        while left > 0 and remaining:
            lot = remaining[0]
            take = min(left, int(lot["qty"]))
            gain += take * (price - float(lot["price"]))
            lot["qty"] = int(lot["qty"]) - take
            left -= take
            if lot["qty"] == 0:
                remaining.pop(0)
        if left > 0:
            gain += left * (price - float(fallback_cost))
        if self.cost_method == "lifo":
            remaining.reverse()
        return gain, remaining

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        positions = dict(new_state.get("positions") or {})
        lots_map = dict(new_state.get("lots") or {})
        out = []
        changed = False
        for event in events:
            payload = event.payload or {}
            entity_id = str(payload.get("id") or event.subject)
            if event.kind == "market.bar.clean":
                close = float(payload.get("close", 0.0) or 0.0)
                if close <= 0.0:
                    continue
                if payload.get("date"):
                    new_state["last_date"] = str(payload.get("date"))[:10]
                row = positions.get(entity_id)
                if row is not None:
                    row = dict(row)
                    row["last_price"] = _round(close)
                    positions[entity_id] = row
                    new_state["marks"] = int(new_state.get("marks", 0)) + 1
                    changed = True
                continue
            if event.kind == "position.adjustment":
                # 公司行为调整落地（F-POS-7）：经 delay1 帧延迟到达
                payload = event.payload or {}
                action = str(payload.get("action") or "")
                sym = str(event.subject)
                row = positions.setdefault(sym, {
                    "qty": 0, "avg_cost": 0.0, "last_price": 0.0})
                if action == "dividend":
                    cash_delta = float(payload.get("cash_delta", 0.0) or 0.0)
                    new_state["cash"] = _round(
                        float(new_state.get("cash", 0.0)) + cash_delta)
                    new_state["dividends"] = _round(
                        float(new_state.get("dividends", 0.0)) + cash_delta)
                elif action == "split":
                    old_qty = int(row.get("qty", 0) or 0)
                    new_qty = int(payload.get("new_qty", old_qty) or 0)
                    new_cost = float(
                        payload.get("new_cost", row.get("avg_cost", 0.0)) or 0.0)
                    if old_qty > 0 and new_qty > 0:
                        ratio = new_qty / old_qty
                        for lot in lots_map.get(sym, []):
                            lot["qty"] = int(round(
                                float(lot.get("qty", 0) or 0) * ratio))
                            lot["price"] = _round(
                                float(lot.get("price", 0.0) or 0.0) / ratio)
                        # 拆股同比例缩放盯市价：调整瞬间权益不变
                        #（盘面未复权的偏差由后续 bar 盯市覆盖）
                        row["last_price"] = _round(
                            float(row.get("last_price", 0.0) or 0.0) / ratio)
                    row["qty"] = new_qty
                    row["avg_cost"] = _round(new_cost)
                elif action == "delisting":
                    row["qty"] = 0
                    row["avg_cost"] = 0.0
                    row["last_price"] = 0.0
                    lots_map.pop(sym, None)  # 该标的批量清空
                else:
                    continue  # 未知调整动作不入账
                new_state["adjustments"] = int(
                    new_state.get("adjustments", 0) or 0) + 1
                changed = True  # 走既有快照发布路径
                continue
            signed = int(payload.get("signed_qty", 0) or 0)
            price = float(payload.get("price", 0.0) or 0.0)
            fee = float(payload.get("fee", 0.0) or 0.0)
            close_all = bool(payload.get("close_all"))
            row = dict(positions.get(entity_id) or {
                "qty": 0,
                "avg_cost": 0.0,
                "last_price": 0.0,
                "realized": 0.0,
            })
            old_qty = int(row.get("qty", 0))
            if close_all:
                # 清仓指令：数量由账本按当前持仓决定
                signed = -old_qty if old_qty > 0 else 0
                if signed == 0:
                    continue
            if signed == 0 or price <= 0.0:
                continue
            notional = abs(signed) * price
            if signed > 0:
                total_qty = old_qty + signed
                avg_cost = (
                    (old_qty * float(row.get("avg_cost", 0.0)) + signed * price) / total_qty
                    if total_qty > 0
                    else price
                )
                row["qty"] = total_qty
                row["avg_cost"] = _round(avg_cost)
                lots = [dict(lot) for lot in (lots_map.get(entity_id) or [])]
                lots.append({"qty": signed, "price": _round(price)})
                lots_map[entity_id] = lots
                new_state["cash"] = _round(float(new_state.get("cash", 0.0)) - notional - fee)
            else:
                close_qty = min(abs(signed), old_qty)
                if close_qty <= 0:
                    continue
                if self.cost_method == "avg":
                    profit = close_qty * (price - float(row.get("avg_cost", 0.0))) - fee
                else:
                    gain, remaining = self._close_lots(
                        lots_map.get(entity_id) or [],
                        close_qty,
                        price,
                        float(row.get("avg_cost", 0.0)),
                    )
                    profit = gain - fee
                    lots_map[entity_id] = remaining
                row["qty"] = old_qty - close_qty
                row["realized"] = _round(float(row.get("realized", 0.0)) + profit)
                new_state["realized"] = _round(
                    float(new_state.get("realized", 0.0)) + profit
                )
                new_state["cash"] = _round(
                    float(new_state.get("cash", 0.0)) + close_qty * price - fee
                )
                if row["qty"] == 0:
                    row["avg_cost"] = 0.0
                    lots_map[entity_id] = []
                elif self.cost_method in ("fifo", "lifo"):
                    rest = lots_map.get(entity_id) or []
                    rest_qty = sum(int(lot["qty"]) for lot in rest)
                    if rest_qty > 0:
                        row["avg_cost"] = _round(
                            sum(
                                int(lot["qty"]) * float(lot["price"])
                                for lot in rest
                            ) / rest_qty
                        )
            row["last_price"] = _round(price)
            positions[entity_id] = row
            new_state["turnover"] = _round(float(new_state.get("turnover", 0.0)) + notional)
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            changed = True
        new_state["positions"] = positions
        new_state["lots"] = lots_map
        if changed:
            equity = float(new_state.get("cash", 0.0)) + sum(
                int(row.get("qty", 0)) * float(row.get("last_price", 0.0))
                for row in positions.values()
            )
            out.append(
                new_event(
                    "Evt",
                    "position.snapshot",
                    self.id,
                    {
                        "cash": _round(new_state.get("cash", 0.0)),
                        "positions": copy.deepcopy(positions),
                        "equity": _round(equity),
                        "realized": _round(new_state.get("realized", 0.0)),
                        "turnover": _round(new_state.get("turnover", 0.0)),
                        "date": str(new_state.get("last_date") or ""),
                    },
                    {"body": self.id},
                    ts=float(events[-1].ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        positions = dict(self.state.get("positions") or {})
        equity = float(self.state.get("cash", 0.0)) + sum(
            int(row.get("qty", 0)) * float(row.get("last_price", 0.0))
            for row in positions.values()
        )
        return {
            "updates": int(self.state.get("updates", 0)),
            "marks": int(self.state.get("marks", 0)),
            "positions": len(positions),
            "cash": _round(self.state.get("cash", 0.0)),
            "equity": _round(equity),
            "realized": _round(self.state.get("realized", 0.0)),
            "turnover": _round(self.state.get("turnover", 0.0)),
            "dividends": _round(self.state.get("dividends", 0.0)),
            "adjustments": int(self.state.get("adjustments", 0)),
        }


class AttributionBody(Body):
    """持仓归因：从持仓快照计算敞口并转入绩效。"""

    def __init__(self, body_id="position.attribution", label="持仓归因"):
        super().__init__(
            id=body_id,
            subscribe=["position.snapshot"],
            produce=["metrics.update"],
            state={"updates": 0, "last": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["metrics.update"]

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        out = []
        for event in events:
            payload = event.payload or {}
            positions = payload.get("positions") or {}
            exposure = sum(
                int(row.get("qty", 0)) * float(row.get("last_price", 0.0))
                for row in positions.values()
            )
            cash = float(payload.get("cash", 0.0) or 0.0)
            # E-1 连带修复（任务11 R4 批准，同流防护对称）：equity 非数值
            # （如注入 "x"）曾令 float() 抛 ValueError 崩整帧——同流
            # TargetPositionGeneratorBody/DrawdownControllerBody/
            # StressTesterBody 的 equity 解析均有 try/except 跳过防护，
            # 此处补齐对称防护：不可解析 equity 跳过该事件（不更新
            # updates/last、不产 metrics.update 事件）。
            try:
                equity = float(payload.get("equity", 0.0) or 0.0)
            except (TypeError, ValueError):
                continue
            realized = float(payload.get("realized", 0.0) or 0.0)
            turnover = float(payload.get("turnover", 0.0) or 0.0)
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            new_state["last"] = {
                "equity": _round(equity),
                "exposure": _round(exposure),
            }
            out.append(
                new_event(
                    "Evt",
                    "metrics.update",
                    self.id,
                    {
                        "equity": _round(equity),
                        "cash": _round(cash),
                        "exposure": _round(exposure),
                        "realized": _round(realized),
                        "turnover": _round(turnover),
                        "date": str(payload.get("date") or ""),
                        "ts": float(event.ts),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "updates": int(self.state.get("updates", 0)),
            "last": {
                "equity": _round(last.get("equity", 0.0)),
                "exposure": _round(last.get("exposure", 0.0)),
            },
        }


class PerformanceBody(Body):
    """绩效指标：净值曲线、累计收益、最大回撤、换手与风险指标。

    风险指标（F-PERF-2）由净值曲线逐期收益（r_t = curve[t]/curve[t-1]-1）
    接线 family_a：夏普 sharpe、索提诺 sortino、历史 VaR/CVaR（95%）；
    不足两个逐期收益时全部为 0（与零波动返 0 同约）。
    旁路告警徽章（F-PERF-5）与健康度评分（F-PERF-6）：perf.monitor
    的 perf.alert、perf.health 的 perf.health_report 各经帧延迟 1
    回流本卡——告警只累徽章计数（不触发指标重算），健康度随卡
    记录评分/等级并留痕（history 封顶 50）。
    """

    def __init__(self, body_id="metrics.performance", label="绩效指标", initial_equity=1000000.0):
        self.initial_equity = float(initial_equity)
        super().__init__(
            id=body_id,
            subscribe=[
                "metrics.update", "position.snapshot",
                "perf.alert.delay", "perf.health_report.delay",
            ],
            produce=["metrics.report"],
            state={
                # 首点即初始权益（后续按交易日收盘净值覆盖/追加）
                "equity_curve": [float(self.initial_equity)],
                "curve_dates": [""],
                "date_index": {},
                "peak": self.initial_equity,
                "mdd": 0.0,
                "returns": [0.0],
                "turnover": 0.0,
                "sharpe": 0.0,
                "sortino": 0.0,
                "var_95": 0.0,
                "cvar_95": 0.0,
                # 每次净值更新（metrics.update / position.snapshot）自增一次；
                # 注意这不是成交笔数，成交笔数见 MatcherBody.stats()["fills"]
                "valuation_updates": 0,
                "last_ts": 0.0,
                # 旁路徽章与健康度（F-PERF-5/6，经延迟流回流）
                "alert_badge": 0,
                "last_alert": {},
                "health_score": 100.0,
                "health_level": "healthy",
                "health_history": [],
            },
            fn=self._run,
            label=label,
        )
        self.out_kinds = ["metrics.report"]

    def _risk_metrics(self, curve):
        """净值曲线 → (sharpe, sortino, var_95, cvar_95)，不足两期收益全 0。"""
        data = [float(value) for value in curve]
        period = [
            data[index] / data[index - 1] - 1.0
            for index in range(1, len(data))
            if data[index - 1] > 0.0
        ]
        if len(period) < 2:
            return 0.0, 0.0, 0.0, 0.0
        sharpe = family_a.sharpe(period)
        sortino = family_a.sortino(period)
        var_95 = family_a.var_hist(period)
        cvar_95 = family_a.cvar_hist(period)
        return (
            _round(sharpe, 6),
            _round(sortino, 6),
            _round(var_95, 6),
            _round(cvar_95, 6),
        )

    def _run(self, state, events):
        new_state = copy.deepcopy(state)
        curve = list(new_state.get("equity_curve") or [])
        dates = list(new_state.get("curve_dates") or [])
        index = dict(new_state.get("date_index") or {})
        returns = list(new_state.get("returns") or [])
        out = []
        for event in events:
            payload = event.payload or {}
            if event.kind == "perf.alert":
                # 旁路告警徽章（F-PERF-5）：经延迟流回流，只累徽章，
                # 不触发指标重算
                new_state["alert_badge"] = int(
                    new_state.get("alert_badge", 0)) + 1
                new_state["last_alert"] = dict(payload)
                continue
            if event.kind == "perf.health_report":
                # 健康度评分随卡记录（F-PERF-6）：经延迟流回流
                new_state["health_score"] = float(
                    payload.get("score", 100.0) or 100.0)
                new_state["health_level"] = str(
                    payload.get("level") or "healthy")
                history = list(new_state.get("health_history") or [])
                history.append({
                    "score": _round(payload.get("score", 100.0)),
                    "level": str(payload.get("level") or "healthy"),
                    "as_of": _round(float(event.ts)),
                })
                new_state["health_history"] = history[-50:]
                continue
            if "equity" not in payload:
                continue
            # E-1 连带修复（任务11 R4 批准，同流防护对称）：equity 非数值
            # （如注入 "x"）经 _round→float 抛 ValueError 崩整帧（探针实
            # 证 business.py L32）——同流 TargetPositionGeneratorBody/
            # DrawdownControllerBody/StressTesterBody 的 equity 解析均有
            # try/except 跳过防护，此处补齐对称防护：不可解析 equity 跳过
            # 该事件（不进净值曲线、不产 metrics.report）。
            try:
                equity = _round(payload.get("equity", 0.0))
            except (TypeError, ValueError):
                continue
            if equity <= 0.0:
                continue
            date = str(payload.get("date") or "")
            if date:
                # 同一交易日只保留最后一个（收盘）净值点：盘中逐标的盯市不进入回撤
                slot = index.get(date)
                if slot is None:
                    slot = len(curve)
                    index[date] = slot
                    curve.append(equity)
                    dates.append(date)
                    returns.append(_round(equity / self.initial_equity - 1.0, 8))
                else:
                    curve[slot] = equity
                    returns[slot] = _round(equity / self.initial_equity - 1.0, 8)
            else:
                # 无日期（合成行情基线）：同一帧的 snapshot / metrics.update 只记一次
                ts = float(event.ts)
                if (
                    curve
                    and abs(curve[-1] - equity) < 1e-9
                    and abs(float(new_state.get("last_ts", 0.0)) - ts) < 1e-9
                ):
                    continue
                curve.append(equity)
                dates.append("")
                returns.append(_round(equity / self.initial_equity - 1.0, 8))
                new_state["last_ts"] = ts
            # 回撤按日收盘净值序列重算，保证单点替换后仍精确
            peak = float(self.initial_equity)
            mdd = 0.0
            for value in curve:
                peak = max(peak, float(value))
                mdd = min(mdd, _round(float(value) / peak - 1.0, 8) if peak > 0.0 else 0.0)
            sharpe, sortino, var_95, cvar_95 = self._risk_metrics(curve)
            new_state["equity_curve"] = curve
            new_state["curve_dates"] = dates
            new_state["date_index"] = index
            new_state["returns"] = returns
            new_state["peak"] = peak
            new_state["mdd"] = _round(mdd, 8)
            new_state["sharpe"] = sharpe
            new_state["sortino"] = sortino
            new_state["var_95"] = var_95
            new_state["cvar_95"] = cvar_95
            new_state["turnover"] = _round(payload.get("turnover", new_state.get("turnover", 0.0)))
            new_state["valuation_updates"] = int(new_state.get("valuation_updates", 0)) + 1
            net_return = _round(equity / self.initial_equity - 1.0, 8)
            out.append(
                new_event(
                    "Evt",
                    "metrics.report",
                    self.id,
                    {
                        "equity": equity,
                        "net_return": net_return,
                        "max_drawdown": mdd,
                        "sharpe": sharpe,
                        "sortino": sortino,
                        "var_95": var_95,
                        "cvar_95": cvar_95,
                        "turnover": new_state["turnover"],
                        "points": len(curve),
                    },
                    {"body": self.id},
                    ts=float(event.ts),
                )
            )
        return new_state, out

    def stats(self) -> dict:
        curve = self.state.get("equity_curve") or []
        returns = self.state.get("returns") or []
        return {
            "points": len(curve),
            "equity": _round(curve[-1]) if curve else self.initial_equity,
            "net_return": _round(returns[-1]) if returns else 0.0,
            "max_drawdown": _round(self.state.get("mdd", 0.0), 8),
            "sharpe": _round(self.state.get("sharpe", 0.0), 6),
            "sortino": _round(self.state.get("sortino", 0.0), 6),
            "var_95": _round(self.state.get("var_95", 0.0), 6),
            "cvar_95": _round(self.state.get("cvar_95", 0.0), 6),
            "turnover": _round(self.state.get("turnover", 0.0)),
            "valuation_updates": int(self.state.get("valuation_updates", 0)),
            "alert_badge": int(self.state.get("alert_badge", 0)),
            "health_score": _round(self.state.get("health_score", 100.0)),
            "health_level": str(self.state.get("health_level") or "healthy"),
            "equity_curve": [float(value) for value in curve],
            "equity_dates": list(self.state.get("curve_dates") or []),
        }


class MetricsReportBody(Body):
    """绩效报告：只汇总 metrics.report，不再产出（避免自订阅死循环）。"""

    def __init__(self, body_id="metrics.report", label="绩效报告"):
        super().__init__(
            id=body_id,
            subscribe=["metrics.report"],
            produce=[],
            state={"reports": 0, "last": {}},
            fn=self._run,
            label=label,
        )
        self.out_kinds = []

    def _run(self, state, events):
        new_state = dict(state)
        for event in events:
            new_state["reports"] = int(new_state.get("reports", 0)) + 1
            payload = event.payload or {}
            new_state["last"] = {
                "equity": _round(payload.get("equity", 0.0)),
                "net_return": _round(payload.get("net_return", 0.0), 8),
                "max_drawdown": _round(payload.get("max_drawdown", 0.0), 8),
                "sharpe": _round(payload.get("sharpe", 0.0), 6),
                "sortino": _round(payload.get("sortino", 0.0), 6),
                "var_95": _round(payload.get("var_95", 0.0), 6),
                "cvar_95": _round(payload.get("cvar_95", 0.0), 6),
                "turnover": _round(payload.get("turnover", 0.0)),
                "points": int(payload.get("points", 0) or 0),
            }
        return new_state, []

    def stats(self) -> dict:
        last = dict(self.state.get("last") or {})
        return {
            "reports": int(self.state.get("reports", 0)),
            "last": dict(last),
        }
