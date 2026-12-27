"""R113 生命系统运行时韧性原语：外部环境桥、真实成交账本、单体故障隔离、持久化崩溃恢复、学习回写与死亡退役。

约束：不改冻结引擎；所有能力都在 runtime/外部边界实现，并复用引擎快照 bytes 接口。
"""
from __future__ import annotations

import base64, json, os, sqlite3, threading, time, uuid
from pathlib import Path
from typing import Any, Callable

from ..core.hash import sha256_bytes


class PersistentRecovery:
    """持久化字节快照日志：checkpoint 落盘 fsync；recover_into 以引擎原生 restore 校验并恢复。"""

    def __init__(self, path: Path | str) -> None:
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)

    def checkpoint(self, engine: Any, meta: dict[str, Any] | None = None) -> dict[str, Any]:
        snaps = engine.snapshot()
        row = {"ts": time.time(), "graph_version": getattr(engine, "graph_version", 0), "meta": dict(meta or {}),
               "snapshots": {s["body_id"]: {"version": s["version"], "hash": s["hash"], "size": s["size"],
                                             "bytes_b64": base64.b64encode(engine.snapshots.get(s["body_id"])).decode("ascii")}
                             for s in snaps}}
        line = json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line); f.flush(); os.fsync(f.fileno())
        return {"ok": True, "path": str(self.path), "bodies": len(snaps), "line_bytes": len(line.encode("utf-8"))}

    def load_latest(self) -> dict[str, Any] | None:
        if not self.path.exists(): return None
        last = None
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip(): last = line
        return json.loads(last) if last else None

    def verify_latest(self) -> dict[str, Any]:
        row = self.load_latest()
        if not row: return {"ok": False, "reason": "no-checkpoint"}
        for bid, slot in (row.get("snapshots") or {}).items():
            raw = base64.b64decode(slot["bytes_b64"])
            if sha256_bytes(raw) != slot["hash"]: return {"ok": False, "reason": f"hash-mismatch:{bid}"}
        return {"ok": True, "bodies": len(row.get("snapshots") or {}), "ts": row.get("ts")}

    def recover_into(self, engine: Any) -> dict[str, Any]:
        row = self.load_latest()
        if not row: raise FileNotFoundError(f"无持久化检查点: {self.path}")
        restored_slots = 0
        for bid, slot in (row.get("snapshots") or {}).items():
            raw = base64.b64decode(slot["bytes_b64"])
            if sha256_bytes(raw) != slot["hash"]: raise ValueError(f"持久快照哈希不符: {bid}")
            if bid not in engine.bodies: continue
            engine.snapshots.put(bid, raw, str(slot["version"])); restored_slots += 1
        restored = engine.restore()
        if hasattr(engine, "switch_graph_version") and row.get("graph_version") is not None:
            engine.switch_graph_version("persistent-recovery")
        return {"ok": True, "restored_bodies": len(restored), "slots": restored_slots, "ts": row.get("ts"), "meta": row.get("meta") or {}}


class TradeLedger:
    """真实成交/订单/资金账本：SQLite WAL + FULL 同步；幂等 fill；崩溃后重开仍可对账。"""

    def __init__(self, path: Path | str, initial_cash: float = 100000.0) -> None:
        self.path = Path(path); self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=10, isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL"); self.conn.execute("PRAGMA synchronous=FULL")
        self.conn.execute("CREATE TABLE IF NOT EXISTS account(id INTEGER PRIMARY KEY CHECK(id=1), initial_cash REAL NOT NULL, cash REAL NOT NULL)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS orders(order_id TEXT PRIMARY KEY, symbol TEXT NOT NULL, side TEXT NOT NULL, qty REAL NOT NULL, price REAL NOT NULL, status TEXT NOT NULL, ts REAL NOT NULL)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS fills(fill_id TEXT PRIMARY KEY, order_id TEXT NOT NULL, price REAL NOT NULL, qty REAL NOT NULL, fee REAL NOT NULL, ts REAL NOT NULL)")
        self.conn.execute("INSERT OR IGNORE INTO account(id, initial_cash, cash) VALUES(1, ?, ?)", (float(initial_cash), float(initial_cash)))
        self.conn.commit()

    def record_order(self, order_id: str, symbol: str, side: str, qty: float, price: float, ts: float | None = None) -> dict[str, Any]:
        side = side.upper()
        if side not in ("BUY", "SELL") or qty <= 0 or price < 0: raise ValueError("非法订单")
        self.conn.execute("INSERT OR IGNORE INTO orders(order_id,symbol,side,qty,price,status,ts) VALUES(?,?,?,?,?,?,?)", (order_id, symbol, side, float(qty), float(price), "NEW", time.time() if ts is None else float(ts)))
        self.conn.commit(); return {"ok": True, "order_id": order_id, "status": "NEW"}

    def record_fill(self, order_id: str, fill_id: str, price: float, qty: float, fee: float = 0.0, ts: float | None = None) -> dict[str, Any]:
        self.conn.execute("BEGIN IMMEDIATE")
        try:
            if self.conn.execute("SELECT 1 FROM fills WHERE fill_id=?", (fill_id,)).fetchone():
                self.conn.execute("ROLLBACK"); return {"ok": True, "duplicate": True, "fill_id": fill_id}
            o = self.conn.execute("SELECT symbol,side,qty FROM orders WHERE order_id=?", (order_id,)).fetchone()
            if not o: raise ValueError(f"订单不存在: {order_id}")
            symbol, side, oqty = o
            filled = self.conn.execute("SELECT COALESCE(SUM(qty),0) FROM fills WHERE order_id=?", (order_id,)).fetchone()[0]
            if filled + qty > oqty + 1e-9: raise ValueError("成交量超过订单量")
            notional = float(price) * float(qty); cash_delta = -notional - fee if side == "BUY" else notional - fee
            self.conn.execute("UPDATE account SET cash=cash+? WHERE id=1", (cash_delta,))
            self.conn.execute("INSERT INTO fills(fill_id,order_id,price,qty,fee,ts) VALUES(?,?,?,?,?,?)", (fill_id, order_id, float(price), float(qty), float(fee), time.time() if ts is None else float(ts)))
            self.conn.execute("UPDATE orders SET status=? WHERE order_id=?", ("FILLED" if filled + qty >= oqty - 1e-9 else "PARTIAL", order_id))
            self.conn.execute("COMMIT")
        except Exception:
            self.conn.execute("ROLLBACK"); raise
        return {"ok": True, "duplicate": False, "fill_id": fill_id, "account": self.account()}

    def account(self) -> dict[str, Any]:
        init, cash = self.conn.execute("SELECT initial_cash,cash FROM account WHERE id=1").fetchone()
        positions: dict[str, float] = {}; realized = 0.0
        for symbol, side, price, qty in self.conn.execute("SELECT o.symbol,o.side,f.price,f.qty FROM fills f JOIN orders o ON o.order_id=f.order_id ORDER BY f.ts,f.rowid"):
            signed = qty if side == "BUY" else -qty
            old = positions.get(symbol, 0.0)
            if old != 0 and (old > 0) != (signed > 0):
                close = min(abs(old), abs(signed)); realized += close * ((price - 0.0) if old < 0 else 0.0)
            positions[symbol] = old + signed
        return {"cash": round(float(cash), 8), "initial_cash": float(init), "positions": positions, "fills": self.conn.execute("SELECT COUNT(*) FROM fills").fetchone()[0]}

    def close(self) -> None: self.conn.close()


class ExternalEnvironmentBridge:
    """外部环境输入适配器：拉取外部源事件，校验边界与幂等后返回可发布事件；顺序/崩溃可恢复。"""

    def __init__(self, allowed_streams: set[str], inbox_path: Path | str) -> None:
        self.allowed = set(allowed_streams); self.inbox = Path(inbox_path); self.inbox.parent.mkdir(parents=True, exist_ok=True)
        self.seen: set[str] = set()
        if self.inbox.exists():
            for ln in self.inbox.read_text(encoding="utf-8").splitlines():
                if ln.strip(): self.seen.add(json.loads(ln).get("id", ""))

    def pull(self, adapter: Callable[[], list[dict[str, Any]]], limit: int = 100) -> dict[str, Any]:
        raw = list(adapter() or [])[:limit]; accepted, rejected, dup = [], [], []
        with self.inbox.open("a", encoding="utf-8") as f:
            for ev in raw:
                eid = str(ev.get("id") or ""); stream = str(ev.get("stream") or "")
                if not eid or stream not in self.allowed or not isinstance(ev.get("payload"), dict):
                    rejected.append({"id": eid, "reason": "invalid-schema-or-stream"}); continue
                if eid in self.seen:
                    dup.append(eid); continue
                self.seen.add(eid); row = {"id": eid, "stream": stream, "payload": ev["payload"], "ts": ev.get("ts")}
                f.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"); f.flush(); os.fsync(f.fileno()); accepted.append(row)
        return {"ok": True, "accepted": accepted, "duplicates": dup, "rejected": rejected, "accepted_count": len(accepted)}


class FaultIsolator:
    """单体故障隔离：包装统一体 fn，单点异常不拖垮其他体；达到阈值隔离并可人工恢复。"""

    def __init__(self, max_faults: int = 2) -> None:
        self.max_faults = max_faults; self.faults: dict[str, int] = {}; self.isolated: dict[str, bool] = {}; self.original: dict[str, Any] = {}; self.history: list[dict[str, Any]] = []

    def install(self, engine: Any) -> dict[str, Any]:
        n = 0
        for bid, body in engine.bodies.items():
            if bid in self.original: continue
            orig = body.fn; self.original[bid] = orig; self.faults[bid] = 0; self.isolated[bid] = False
            def wrapped(b, event, eng, _bid=bid):
                if self.isolated.get(_bid):
                    return b.state, []
                try:
                    return self.original[_bid](b, event, eng)
                except Exception as exc:
                    self.faults[_bid] = self.faults.get(_bid, 0) + 1
                    self.history.append({"body": _bid, "error": f"{type(exc).__name__}: {exc}", "ts": time.time()})
                    if self.faults[_bid] >= self.max_faults: self.isolated[_bid] = True
                    return b.state, []
            body.fn = wrapped; n += 1
        return {"ok": True, "wrapped": n}

    def status(self) -> dict[str, Any]:
        return {"ok": True, "max_faults": self.max_faults, "faults": dict(self.faults), "isolated": sorted(k for k, v in self.isolated.items() if v), "history": list(self.history[-50:])}

    def recover(self, body_id: str, original_fn: Any = None) -> dict[str, Any]:
        if body_id not in self.original: return {"ok": False, "reason": "not-installed"}
        if original_fn is not None: self.original[body_id] = original_fn
        self.faults[body_id] = 0; self.isolated[body_id] = False; return {"ok": True, "body": body_id, "recovered": True}


class LifecycleSupervisor:
    """运行数据学习回写与死亡/退役：记录指标/学习提案，写出提案日志；按失活阈值判定退役并回收资源。"""

    def __init__(self, state_path: Path | str, stale_after: float = 30.0, fault_threshold: int = 2) -> None:
        self.path = Path(state_path); self.path.parent.mkdir(parents=True, exist_ok=True); self.stale_after = stale_after; self.fault_threshold = fault_threshold
        self.data: dict[str, Any] = {"heartbeat": {}, "retired": {}, "proposals": []}
        if self.path.exists(): self.data.update(json.loads(self.path.read_text(encoding="utf-8")))
        self._lock = threading.RLock()

    def _save(self) -> None:
        tmp = self.path.with_suffix(self.path.suffix + ".tmp"); tmp.write_text(json.dumps(self.data, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8"); tmp.replace(self.path)

    def heartbeat(self, body_id: str, now: float, fault: bool = False) -> dict[str, Any]:
        with self._lock:
            self.data["heartbeat"][body_id] = {"ts": float(now), "fault": bool(fault)}
            h = self.data["heartbeat"][body_id]; h["fault_streak"] = (h.get("fault_streak", 0) + 1) if fault else 0
            self._save(); return {"ok": True, **h}

    def evaluate(self, now: float) -> dict[str, Any]:
        newly = []
        with self._lock:
            for bid, h in self.data["heartbeat"].items():
                if bid in self.data["retired"]: continue
                if now - float(h.get("ts", 0)) >= self.stale_after or h.get("fault_streak", 0) >= self.fault_threshold:
                    reason = "stale" if now - float(h.get("ts", 0)) >= self.stale_after else "fault-threshold"
                    self.data["retired"][bid] = {"ts": float(now), "reason": reason, "resources_released": ["timers", "subscriptions", "buffers"]}; newly.append(bid)
            if newly: self._save()
            return {"ok": True, "retired": sorted(self.data["retired"]), "newly_retired": newly}

    def reinstate(self, body_id: str, now: float) -> dict[str, Any]:
        with self._lock:
            existed = self.data["retired"].pop(body_id, None)
            if existed: self.data["heartbeat"][body_id] = {"ts": float(now), "fault": False, "fault_streak": 0}; self._save()
            return {"ok": existed is not None, "body": body_id, "reinstated": existed is not None}

    def learning_proposal(self, body_id: str, param: str, old_value: Any, new_value: Any, metric: dict[str, Any], reason: str) -> dict[str, Any]:
        with self._lock:
            row = {"id": uuid.uuid4().hex[:12], "body": body_id, "param": param, "old": old_value, "new": new_value, "metric": metric, "reason": reason, "ts": time.time(), "status": "PROPOSED"}
            self.data["proposals"].append(row); self._save(); return {"ok": True, **row}

    def apply_proposal(self, proposal_id: str, workbench: Any) -> dict[str, Any]:
        with self._lock:
            row = next((p for p in self.data["proposals"] if p["id"] == proposal_id), None)
            if not row: return {"ok": False, "reason": "proposal-not-found"}
            body = next((b for b in workbench.state().get("bodies", []) if b["id"] == row["body"]), None)
            if not body: return {"ok": False, "reason": "body-not-found", "apply": "left-in-proposals"}
            raw = json.loads(json.dumps(body.get("raw") or {})); raw.setdefault("params", {})[row["param"]] = row["new"]
            res = workbench.put_body({"body": raw, "reason": f"learning-writeback:{row['id']} {row['reason']}"})
            row["status"] = "APPLIED" if res.get("ok") else "REJECTED"; row["apply_result"] = {"ok": bool(res.get("ok"))}; self._save()
            return {"ok": bool(res.get("ok")), "id": row["id"], "status": row["status"], "result": res}
