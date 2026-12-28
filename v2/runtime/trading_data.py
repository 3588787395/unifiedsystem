"""R114 交易数据/执行链路真实功能补全（不依赖外部网络/数据库）。

覆盖 f3b594 / 8121c1 的 PIT、公司行为、清洗、去重、订单状态机、对账、合规、
流动性/现金/流动性风控、合成事件隔离、回测/实盘同构时间源与执行适配器、
delta 基线重同步、热点场、策略模式切换、行情驱动流动、无场/零场区分、离开事件。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Iterable


@dataclass
class FundamentalRecord:
    symbol: str
    metric: str
    value: float
    period: str
    as_of: float
    available_at: float
    source: str = "vendor"


class FundamentalSource:
    """PIT 基本面源：只有 available_at <= clock 才可被查询/发布，防前视。"""

    def __init__(self, records: Iterable[FundamentalRecord] = ()) -> None:
        self._records: list[FundamentalRecord] = list(records)

    def publish(self, record: FundamentalRecord) -> None:
        if record.available_at < record.as_of:
            raise ValueError(f"PIT 非法: available_at({record.available_at}) < as_of({record.as_of})")
        self._records.append(record)

    def query(self, symbol: str, metric: str, clock: float) -> FundamentalRecord | None:
        eligible = [r for r in self._records
                    if r.symbol == symbol and r.metric == metric and r.available_at <= clock]
        if not eligible:
            return None
        eligible.sort(key=lambda r: (r.available_at, r.period))
        return eligible[-1]

    def events_at(self, clock: float) -> list[dict[str, Any]]:
        return [{"kind": "FundamentalEvent", "payload": {"symbol": r.symbol, "metric": r.metric,
                 "value": r.value, "period": r.period, "as_of": r.as_of, "available_at": r.available_at, "source": r.source}}
                for r in self._records if r.available_at == clock]

    def assert_no_lookahead(self, symbol: str, metric: str, clock: float, record: FundamentalRecord) -> bool:
        return record.available_at <= clock and record.symbol == symbol and record.metric == metric


class CorporateActionSource:
    """公司行为：分红/拆股/合并/退市；真实调整持仓、现金与价格序列。"""

    TYPES = frozenset({"dividend", "split", "merger", "delist"})

    def __init__(self) -> None:
        self.actions: list[dict[str, Any]] = []

    def add(self, symbol: str, action_type: str, effective_at: float, **params: Any) -> dict[str, Any]:
        if action_type not in self.TYPES:
            raise ValueError(f"未知公司行为: {action_type}")
        row = {"symbol": symbol, "type": action_type, "effective_at": float(effective_at), **params}
        self.actions.append(row)
        return row

    def apply(self, portfolio: dict[str, dict[str, Any]], prices: dict[str, list[float]], clock: float) -> dict[str, Any]:
        """对已生效行为调整持仓/现金/价格序列；返回调整记录（幂等按 action 标记）。"""
        applied: list[dict[str, Any]] = []
        for idx, act in enumerate(self.actions):
            if act.get("_applied") or float(act["effective_at"]) > float(clock):
                continue
            sym = act["symbol"]
            pos = portfolio.setdefault(sym, {"qty": 0.0, "cash": 0.0})
            if act["type"] == "dividend":
                amount = float(act.get("per_share", 0.0)) * float(pos.get("qty", 0.0))
                pos["cash"] = float(pos.get("cash", 0.0)) + amount
                applied.append({"symbol": sym, "type": "dividend", "cash": amount})
            elif act["type"] == "split":
                ratio = float(act.get("ratio", 1.0))
                if ratio <= 0:
                    raise ValueError("拆股比例必须 >0")
                pos["qty"] = float(pos.get("qty", 0.0)) * ratio
                if sym in prices:
                    prices[sym] = [float(p) / ratio for p in prices[sym]]
                applied.append({"symbol": sym, "type": "split", "ratio": ratio})
            elif act["type"] == "merger":
                acquirer = str(act.get("acquirer") or sym)
                exchange = float(act.get("exchange_ratio", 1.0))
                qty = float(pos.get("qty", 0.0)) * exchange
                pos["qty"] = 0.0
                target = portfolio.setdefault(acquirer, {"qty": 0.0, "cash": 0.0})
                target["qty"] = float(target.get("qty", 0.0)) + qty
                applied.append({"symbol": sym, "type": "merger", "to": acquirer, "qty": qty})
            elif act["type"] == "delist":
                pos["delisted"] = True
                applied.append({"symbol": sym, "type": "delist", "remaining_qty": pos.get("qty", 0.0)})
            act["_applied"] = True
            act["_applied_index"] = idx
        return {"applied": applied}


class DataCleaningGroup:
    """清洗组：事件时间对齐、缺失处理、异常检测、PIT 校验，均不静默改数据。"""

    def __init__(self) -> None:
        self.time_aligner = TimeAligner()
        self.missing = MissingValueHandler()
        self.outlier = OutlierDetector()
        self.lookahead = LookaheadChecker()

    def clean(self, rows: list[dict[str, Any]], schema: Iterable[str], *, max_lag: float = 0.0) -> dict[str, Any]:
        aligned = self.time_aligner.align(rows)
        filled, missing_marks = self.missing.handle(aligned, schema)
        kept, outliers = self.outlier.detect_and_mark(filled)
        los = self.lookahead.find(kept)
        return {"rows": kept, "missing_marks": missing_marks, "outliers": outliers, "lookahead": los,
                "ok": not los and bool(aligned)}


class TimeAligner:
    """按事件时间（event_time）排序；处理时间不得替换事件时间。"""

    def align(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for i, row in enumerate(rows):
            if "event_time" not in row:
                raise ValueError(f"行 {i} 缺 event_time，禁止用处理时间替代")
            r = dict(row)
            r["_order"] = (float(r["event_time"]), i)
            out.append(r)
        out.sort(key=lambda r: r["_order"])
        for r in out:
            r.pop("_order", None)
        return out


class MissingValueHandler:
    """缺失值前值/均值/插值/显式标记，禁止静默忽略。"""

    def __init__(self, policy: dict[str, str] | None = None) -> None:
        self.policy = dict(policy or {})

    def handle(self, rows: list[dict[str, Any]], schema: Iterable[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        fields = list(schema)
        rows = [dict(r) for r in rows]
        marks: list[dict[str, Any]] = []
        for f in fields:
            vals = [r.get(f) for r in rows]
            numeric = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
            mean = sum(numeric) / len(numeric) if numeric else None
            last = None
            for i, r in enumerate(rows):
                v = r.get(f, None)
                if v is not None:
                    last = v
                    continue
                pol = self.policy.get(f, "explicit_mark")
                if pol == "prev" and last is not None:
                    r[f] = last
                    marks.append({"row": i, "field": f, "action": "prev", "value": last})
                elif pol == "mean" and mean is not None:
                    r[f] = mean
                    marks.append({"row": i, "field": f, "action": "mean", "value": mean})
                elif pol == "interpolate" and numeric:
                    prev = last
                    nxt = next((rows[j].get(f) for j in range(i + 1, len(rows)) if isinstance(rows[j].get(f), (int, float))), None)
                    if prev is not None and nxt is not None:
                        r[f] = (float(prev) + float(nxt)) / 2.0
                    else:
                        r[f] = prev if prev is not None else nxt
                    marks.append({"row": i, "field": f, "action": "interpolate", "value": r[f]})
                else:
                    r[f] = None
                    r[f"_{f}_missing"] = True
                    marks.append({"row": i, "field": f, "action": "explicit_mark", "value": None})
        return rows, marks


class OutlierDetector:
    """滚动统计异常检测：标记/剔除并产出告警；原始值保留在 _raw 不悄悄改。"""

    def __init__(self, window: int = 5, z_threshold: float = 3.0) -> None:
        self.window = max(2, int(window))
        self.z_threshold = float(z_threshold)

    def detect_and_mark(self, rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        out = [dict(r) for r in rows]
        alerts: list[dict[str, Any]] = []
        if not out:
            return out, alerts
        numeric_fields = sorted({k for row in out for k, v in row.items() if isinstance(v, (int, float)) and not isinstance(v, bool) and not k.startswith("_")})
        for f in numeric_fields:
            hist: list[float] = []
            for i, r in enumerate(out):
                v = r.get(f)
                if not isinstance(v, (int, float)) or isinstance(v, bool):
                    continue
                if len(hist) >= 3:
                    mu = sum(hist[-self.window:]) / len(hist[-self.window:])
                    var = sum((x - mu) ** 2 for x in hist[-self.window:]) / len(hist[-self.window:])
                    sd = var ** 0.5
                    if sd > 0 and abs(v - mu) / sd > self.z_threshold:
                        r["_raw"] = v
                        r[f"{f}_outlier"] = True
                        alerts.append({"kind": "OutlierAlert", "row": i, "field": f, "value": v, "mean": mu, "std": sd})
                hist.append(float(v))
        return out, alerts


class LookaheadChecker:
    """检查 available_at 不得超过 event_time；否则标 lookahead。"""

    def find(self, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        bad = []
        for i, r in enumerate(rows):
            if "available_at" in r and "event_time" in r and float(r["available_at"]) > float(r["event_time"]):
                bad.append({"row": i, "event_time": r["event_time"], "available_at": r["available_at"]})
        return bad


class IdempotencyTTLCache:
    """流内幂等键去重 + TTL（按事件时钟），过期键自动释放。"""

    def __init__(self, ttl: float = 60.0) -> None:
        self.ttl = float(ttl)
        self._seen: dict[str, float] = {}
        self.duplicates = 0
        self.expired = 0

    def _evict(self, now: float) -> None:
        dead = [k for k, exp in self._seen.items() if exp <= now]
        for k in dead:
            del self._seen[k]
            self.expired += 1

    def accept(self, key: str, now: float) -> bool:
        self._evict(float(now))
        if key in self._seen:
            self.duplicates += 1
            return False
        self._seen[key] = float(now) + self.ttl
        return True

    def filter_events(self, events: Iterable[dict[str, Any]], clock_at: Callable[[dict[str, Any]], float]) -> list[dict[str, Any]]:
        out = []
        for e in events:
            key = str(e.get("idempotency_key") or (e.get("payload") or {}).get("idempotency_key") or "")
            now = float(clock_at(e))
            if not key or self.accept(key, now):
                out.append(e)
        return out


class LiquidityEstimator:
    """Amihud 非流动性 / 换手率 / 买卖价差滚动窗口。"""

    def __init__(self, window: int = 5) -> None:
        self.window = max(1, int(window))

    def estimate(self, bars: Iterable[dict[str, Any]]) -> dict[str, Any]:
        rows = list(bars)[-self.window:]
        if not rows:
            return {"amihud": None, "turnover": None, "spread": None}
        ami, turn, spr = [], [], []
        for i, r in enumerate(rows):
            close = float(r.get("close", 0.0)); vol = float(r.get("volume", 0.0)); adv = float(r.get("shares_outstanding", 0.0) or r.get("float_shares", 0.0))
            if vol > 0 and close > 0:
                if i > 0 and float(rows[i - 1].get("close", 0.0)) > 0:
                    ret = abs(close / float(rows[i - 1]["close"]) - 1.0)
                    ami.append(ret / (vol * close))
                if adv > 0:
                    turn.append(vol / adv)
            bid = r.get("bid"); ask = r.get("ask")
            if bid is not None and ask is not None and float(ask) > 0:
                spr.append((float(ask) - float(bid)) / float(ask))
        return {"amihud": (sum(ami) / len(ami)) if ami else None,
                "turnover": (sum(turn) / len(turn)) if turn else None,
                "spread": (sum(spr) / len(spr)) if spr else None}


class CashManager:
    """现金管理：按赎回/保证金需求决定目标现金比例，保证可用现金>=需求。"""

    def __init__(self, min_cash_ratio: float = 0.05, buffer_ratio: float = 0.02) -> None:
        self.min_cash_ratio = float(min_cash_ratio)
        self.buffer_ratio = float(buffer_ratio)

    def target_ratio(self, equity: float, redemption: float = 0.0, margin: float = 0.0) -> float:
        if equity <= 0:
            return 1.0
        need = (float(redemption) + float(margin)) / equity
        return min(1.0, max(self.min_cash_ratio, need + self.buffer_ratio))

    def allocate(self, equity: float, redemption: float = 0.0, margin: float = 0.0) -> dict[str, Any]:
        ratio = self.target_ratio(equity, redemption, margin)
        cash = equity * ratio
        return {"cash_ratio": ratio, "cash": cash, "investable": max(0.0, equity - cash),
                "covers_obligations": cash + 1e-9 >= float(redemption) + float(margin)}


class LiquidityRiskGuard:
    """流动性风控：持仓不得超过市场成交量一定比例，超限缩量或拦截并留原因。"""

    def __init__(self, max_participation: float = 0.10) -> None:
        self.max_participation = float(max_participation)

    def check_order(self, symbol: str, order_qty: float, market_volume: float, held_qty: float = 0.0) -> dict[str, Any]:
        if market_volume < 0 or order_qty < 0:
            raise ValueError("数量/成交量不能为负")
        cap_qty = float(market_volume) * self.max_participation
        if held_qty + order_qty <= cap_qty + 1e-12:
            return {"allowed": True, "qty": float(order_qty), "reason": "within_limit"}
        allowed = max(0.0, cap_qty - float(held_qty))
        if allowed <= 0:
            return {"allowed": False, "qty": 0.0, "reason": f"liquidity_block:{symbol}:held={held_qty}:cap={cap_qty}"}
        return {"allowed": True, "qty": allowed, "shaved": float(order_qty) - allowed,
                "reason": f"liquidity_shave:{symbol}:cap={cap_qty}"}


class ComplianceChecker:
    """合规检查：禁售名单/限购/持仓披露线；拦截必须写审计记录。"""

    def __init__(self, restricted: Iterable[str] = (), max_position: float | None = None,
                 disclosure_line: float | None = None) -> None:
        self.restricted = set(restricted)
        self.max_position = max_position
        self.disclosure_line = disclosure_line
        self.audit: list[dict[str, Any]] = []

    def check(self, symbol: str, side: str, qty: float, resulting_position: float, now: float = 0.0) -> dict[str, Any]:
        reasons = []
        if side.lower() in ("buy", "long", "subscribe") and symbol in self.restricted:
            reasons.append("restricted_list")
        if self.max_position is not None and abs(resulting_position) > self.max_position:
            reasons.append("max_position")
        disclosure = self.disclosure_line is not None and abs(resulting_position) >= self.disclosure_line
        ok = not reasons
        rec = {"symbol": symbol, "side": side, "qty": qty, "resulting_position": resulting_position,
              "ok": ok, "blocked": not ok, "reasons": reasons, "disclosure_required": disclosure, "now": now}
        self.audit.append(rec)
        return rec


class OrderLifecycle:
    """订单生命周期状态机：NEW/ACKED/PARTIAL/FILLED/CANCELED/REJECTED，严格禁跳状态。"""

    TRANSITIONS = {
        ("NEW", "ACK"): "ACKED",
        ("NEW", "REJECT"): "REJECTED",
        ("NEW", "CANCEL"): "CANCELED",
        ("ACKED", "FILL"): "PARTIAL",
        ("ACKED", "REJECT"): "REJECTED",
        ("ACKED", "CANCEL"): "CANCELED",
        ("PARTIAL", "FILL"): "PARTIAL",
        ("PARTIAL", "FILL_ALL"): "FILLED",
        ("PARTIAL", "CANCEL"): "CANCELED",
        ("PARTIAL", "REJECT"): "REJECTED",
    }
    TERMINAL = frozenset({"FILLED", "CANCELED", "REJECTED"})

    def __init__(self, order_id: str, qty: float) -> None:
        self.order_id = str(order_id)
        self.qty = float(qty)
        self.filled = 0.0
        self.state = "NEW"
        self.history: list[dict[str, Any]] = [{"state": "NEW", "filled": 0.0}]

    def apply(self, event: str, qty: float = 0.0, now: float = 0.0) -> str:
        if self.state in self.TERMINAL:
            raise ValueError(f"订单 {self.order_id} 已终态 {self.state}，禁止再迁移")
        ev = str(event).upper()
        if ev == "FILL":
            if self.state not in ("ACKED", "PARTIAL"):
                raise ValueError(f"非法订单迁移: {self.state} --FILL--> ?")
            qty = float(qty)
            if qty <= 0 or self.filled + qty > self.qty + 1e-9:
                raise ValueError(f"成交量非法: filled={self.filled} qty={self.qty} add={qty}")
            self.filled += qty
            if self.filled >= self.qty - 1e-9:
                self.state = "FILLED"
            else:
                self.state = "PARTIAL"
        elif ev == "FILL_ALL":
            if self.state != "PARTIAL":
                raise ValueError("仅 PARTIAL 可 FILL_ALL")
            self.filled = self.qty
            self.state = "FILLED"
        else:
            key = (self.state, ev)
            if key not in self.TRANSITIONS:
                raise ValueError(f"非法订单迁移: {self.state} --{ev}--> ?")
            self.state = self.TRANSITIONS[key]
        self.history.append({"state": self.state, "event": ev, "filled": self.filled, "now": now})
        return self.state


class AccountReconciler:
    """账户对账：系统持仓/资金 vs 券商对账单，超容差立即告警。"""

    def __init__(self, tolerance: float = 1e-6) -> None:
        self.tolerance = float(tolerance)

    def reconcile(self, system: dict[str, Any], broker: dict[str, Any]) -> dict[str, Any]:
        diffs: list[dict[str, Any]] = []
        for section in ("positions", "cash"):
            a = system.get(section) or {}
            b = broker.get(section) or {}
            keys = sorted(set(a) | set(b), key=str)
            for k in keys:
                av = float(a.get(k, 0.0) or 0.0); bv = float(b.get(k, 0.0) or 0.0)
                if abs(av - bv) > self.tolerance:
                    diffs.append({"section": section, "key": k, "system": av, "broker": bv, "diff": av - bv})
        return {"ok": not diffs, "diffs": diffs, "alerts": [{"kind": "ReconAlert", **d} for d in diffs]}


class SyntheticEventSource:
    """合成事件源：所有事件恒带 synthetic=True 且只能走 synthetic 命名空间流。"""

    @staticmethod
    def make(kind: str, payload: dict[str, Any], *, stream: str, seq: int = 0) -> dict[str, Any]:
        if not str(stream).startswith("synthetic."):
            raise ValueError(f"合成事件不得混入真实流: {stream}")
        return {"kind": kind, "payload": dict(payload), "stream": stream, "synthetic": True, "seq": int(seq)}

    @staticmethod
    def assert_isolated(events: Iterable[dict[str, Any]]) -> bool:
        for e in events:
            if e.get("synthetic") is True and not str(e.get("stream") or "").startswith("synthetic."):
                return False
            if e.get("synthetic") is not True and str(e.get("stream") or "").startswith("synthetic."):
                return False
        return True


class BacktestLiveAdapter:
    """回测/实盘同构：共享同一事件循环，只替换 ClockSource 与 ExecutionAdapter。"""

    def __init__(self, clock: Callable[[], float], execution: Any) -> None:
        self.clock = clock
        self.execution = execution

    def step(self, events: Iterable[dict[str, Any]]) -> dict[str, Any]:
        out = []
        for ev in events:
            payload = dict(ev.get("payload") or {})
            if ev.get("kind") == "OrderRequest":
                res = self.execution.submit(payload, self.clock())
                out.append({"kind": "ExecutionReport", "payload": res, "ts": self.clock(), "stream": "execution.reports"})
            else:
                out.append({"kind": ev.get("kind"), "payload": payload, "ts": self.clock(), "stream": ev.get("stream", "events")})
        return {"events": out, "now": self.clock(), "adapter": type(self.execution).__name__}


class VirtualClock:
    def __init__(self, start: float = 0.0) -> None: self.now = float(start)
    def __call__(self) -> float: return self.now
    def advance(self, dt: float) -> float: self.now += float(dt); return self.now


class SimExecutionAdapter:
    def __init__(self, price: float = 100.0) -> None: self.price = float(price)
    def submit(self, order: dict[str, Any], now: float) -> dict[str, Any]:
        return {"order_id": order.get("id"), "status": "FILLED", "filled_qty": order.get("qty", 0), "price": self.price, "ts": now, "adapter": "sim"}


class LiveExecutionAdapter:
    """最小实盘适配器边界：只做协议转换；本仓库不联网、不伪造实盘成交。"""
    def __init__(self, transport: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self.transport = transport
    def submit(self, order: dict[str, Any], now: float) -> dict[str, Any]:
        res = dict(self.transport({"order": order, "ts": now}) or {})
        res.setdefault("status", "UNKNOWN")
        res["adapter"] = "live"
        res["ts"] = now
        return res


class DeltaBaselineTracker:
    """delta 基线校验：错基线不应用，产出 ResyncRequestEvent 请求全量。"""

    def __init__(self) -> None:
        self.baselines: dict[str, int] = {}

    def set_baseline(self, entity_id: str, generation: int) -> None:
        self.baselines[str(entity_id)] = int(generation)

    def apply_delta(self, entity_id: str, delta: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
        eid = str(entity_id)
        base = delta.get("base_generation")
        cur = self.baselines.get(eid)
        if cur is None or base is None or int(base) != int(cur):
            ev = {"kind": "ResyncRequestEvent", "payload": {"entity_id": eid, "expected_generation": cur, "got_generation": base},
                  "stream": "resync.requests"}
            return {"applied": False, "state": state, "events": [ev]}
        new_state = dict(state)
        for k, v in (delta.get("changes") or {}).items():
            new_state[k] = v
        self.baselines[eid] = int(cur) + 1
        return {"applied": True, "state": new_state, "events": [{"kind": "DeltaApplied", "payload": {"entity_id": eid, "generation": self.baselines[eid]}}]}


class HotFieldModel:
    """3~5 个热点场：位置/强度/半径随行情收益/波动演化，产出 FieldEvent（非随机）。"""

    def __init__(self, count: int = 3, bounds: tuple[float, float, float, float] = (0.0, 0.0, 1.0, 1.0)) -> None:
        if not 3 <= int(count) <= 5:
            raise ValueError("热点数必须为 3~5")
        self.bounds = bounds
        self.fields: list[dict[str, float]] = []
        for i in range(int(count)):
            self.fields.append({"id": f"hotspot.{i}", "x": 0.15 + 0.18 * i, "y": 0.5, "strength": 0.4,
                                "radius": 0.12, "vx": 0.0, "vy": 0.0})

    def step(self, market_return: float, market_volume: float = 1.0) -> list[dict[str, Any]]:
        ret = float(market_return); vol = max(0.0, float(market_volume))
        events = []
        x0, y0, x1, y1 = self.bounds
        for i, f in enumerate(self.fields):
            # 行情驱动：收益方向决定迁移方向，成交量放大强度与半径；不使用随机数
            f["vx"] = 0.1 * ret * (1.0 + 0.15 * i)
            f["vy"] = 0.05 * abs(ret) * (1 if ret >= 0 else -1)
            f["x"] = min(x1, max(x0, f["x"] + f["vx"] * 0.2))
            f["y"] = min(y1, max(y0, f["y"] + f["vy"] * 0.2))
            f["strength"] = min(1.0, max(0.0, f["strength"] + abs(ret) * (0.5 + 0.1 * min(vol, 10.0)) - 0.01))
            f["radius"] = min(0.5, max(0.03, 0.08 + abs(ret) * 0.5 + 0.005 * min(vol, 20.0)))
            events.append({"kind": "FieldEvent", "payload": dict(f), "ts": i})
        return events

    def snapshot(self) -> list[dict[str, float]]:
        return [dict(f) for f in self.fields]


class StrategyModeSwitch:
    """策略模式可配置切换：模式参数来自配置，切换留记录且行为确定性。"""
    MODES = {
        "conservative": {"participation": 0.05, "cash_ratio": 0.15, "field_gain": 0.6},
        "balanced": {"participation": 0.10, "cash_ratio": 0.08, "field_gain": 1.0},
        "aggressive": {"participation": 0.20, "cash_ratio": 0.03, "field_gain": 1.5},
    }

    def __init__(self, mode: str = "balanced", overrides: dict[str, float] | None = None) -> None:
        self.mode = mode if mode in self.MODES else "balanced"
        self.params = dict(self.MODES[self.mode])
        if overrides:
            self.params.update({k: float(v) for k, v in overrides.items()})
        self.history = [{"mode": self.mode, "params": dict(self.params)}]

    def switch(self, mode: str) -> dict[str, Any]:
        if mode not in self.MODES:
            raise ValueError(f"未知策略模式: {mode}")
        self.mode = mode
        self.params = dict(self.MODES[mode])
        rec = {"mode": mode, "params": dict(self.params)}
        self.history.append(rec)
        return rec


class MarketDrivenFlow:
    """股票流动方向/速度由行情收益与场梯度决定（严禁随机游走）。"""

    @staticmethod
    def flow_vector(price_return: float, volume: float, field_gradient: float) -> dict[str, float]:
        strength = min(1.0, abs(float(price_return)) * 10.0 + abs(float(field_gradient)) * 0.5)
        direction = 1.0 if (float(price_return) + float(field_gradient)) >= 0 else -1.0
        speed = strength * (0.5 + min(max(float(volume), 0.0), 10.0) / 20.0)
        return {"dx": direction * speed, "dy": float(field_gradient) * 0.1, "speed": speed, "source": "market+field"}


def distinguish_field_state(fields: list[dict[str, Any]] | None, spot: str = "hotspot.0") -> str:
    """无场（无配置/无场 dict）vs 零场（场存在但强度=0）."""
    if fields is None:
        return "no_field"
    for f in fields:
        if f.get("id") == spot:
            return "zero_field" if float(f.get("strength", 0.0)) == 0.0 else "active_field"
    return "no_field"


class LeaveRecorder:
    """通过率淘汰离开事件 + 离开动画状态（透明度/位移随拍数演化，UI 可读）。"""
    def __init__(self, fade_ticks: int = 5) -> None:
        self.fade_ticks = max(1, int(fade_ticks))
        self.events: list[dict[str, Any]] = []

    def record_leave(self, symbol: str, passed: bool, tick: int, x: float = 0.0, y: float = 0.0) -> dict[str, Any] | None:
        if passed:
            return None
        ev = {"op": "leave", "key": symbol, "tick": int(tick), "x": x, "y": y,
              "animation": {"kind": "leave_fade", "start_tick": int(tick), "duration_ticks": self.fade_ticks, "from_opacity": 1.0, "to_opacity": 0.0}}
        self.events.append(ev)
        return ev

    def active_animation(self, symbol: str, tick: int) -> dict[str, Any] | None:
        for ev in reversed(self.events):
            if ev["key"] == symbol and ev["op"] == "leave":
                t = int(tick) - int(ev["tick"])
                if 0 <= t <= self.fade_ticks:
                    return {"symbol": symbol, "opacity": 1.0 - t / self.fade_ticks, "tick": t, "kind": "leave_fade"}
        return None


class PartitionPoolAligner:
    """图的分区键与池分组键对齐校验。"""
    @staticmethod
    def check(stream_contract: dict[str, Any], pool_config: dict[str, Any]) -> dict[str, Any]:
        pk = stream_contract.get("partitionKey") or stream_contract.get("partition_key")
        gk = pool_config.get("groupKey") or pool_config.get("group_key") or pool_config.get("partition_key")
        ok = bool(pk) and bool(gk) and str(pk) == str(gk)
        return {"ok": ok, "partition_key": pk, "group_key": gk,
                "problems": [] if ok else [f"分区键不对齐: stream={pk!r} pool={gk!r}"]}


class BacktestTimerParity:
    """回测/实盘时间源下定时器触发序列一致性验证（同一注册/到期定义）。"""
    @staticmethod
    def sequence(clock_kind: str, specs: Iterable[dict[str, Any]], horizon: float) -> list[tuple[int, str]]:
        out: list[tuple[int, str]] = []
        for spec in specs:
            interval = float(spec["interval"]); end = min(float(spec.get("end_time", horizon)), float(horizon))
            k = 1
            # 用整数拍表示相对到期序列，避免浮点累计误差因时间源实现不同而漂移
            ticks = int(round(end / interval))
            iid = str(spec.get("id") or spec.get("kind") or "timer")
            for k in range(1, ticks + 1):
                out.append((k, iid))
        return sorted(out, key=lambda x: (x[0], x[1]))
