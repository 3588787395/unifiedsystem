# GENERATED - DO NOT EDIT
# body: order_book@1.0.0
# source: bodies/order_book/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.orderbook
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "sdk.trade.orderbook"
BEHAVIOR = "order_book"

def build(params=None):
    _p = dict(params or {})
    liq_cap = max(1.0, float(_p.get("liquidity_cap", 50)))
    slip_bps = max(0.0, float(_p.get("slippage_bps", 5.0)))
    fee_rate = max(0.0, float(_p.get("fee_rate", 0.0003)))
    cancel_after = max(1, int(_p.get("cancel_after", 8)))
    def fresh():
        return {"orders": {}, "active": [], "last_price": 0.0, "symbol": "", "next_fill": 0, "fills": 0, "partial_fills": 0, "canceled": 0, "rejected": 0, "filled_qty": 0.0, "canceled_qty": 0.0, "last_fill": None, "skipped": 0}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "active" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "OrderEvent":
            status = str(payload.get("status") or "NEW").upper()
            oid = str(payload.get("order_id") or ("ord-" + str(len(state.get("orders") or {}))))
            try:
                qty = abs(float(payload.get("qty", 0.0)))
                signed = float(payload.get("signed_qty", qty if payload.get("side") == "buy" else -qty))
            except Exception:
                state["skipped"] = int(state.get("skipped") or 0) + 1
                return state, []
            rec = {"order_id": oid, "signal_id": payload.get("signal_id"),
                   "symbol": str(payload.get("symbol") or state.get("symbol") or ""),
                   "side": str(payload.get("side") or ("buy" if signed >= 0 else "sell")),
                   "qty": round(qty, 6), "signed_qty": signed, "remaining": round(qty, 6), "filled": 0.0,
                   "avg_price": 0.0, "status": status, "reason": str(payload.get("reason") or ""),
                   "created_tick": 0, "age": 0, "fills": 0}
            orders = dict(state.get("orders") or {})
            active = list(state.get("active") or [])
            if status == "NEW":
                if qty <= 0:
                    rec["status"] = "REJECTED"
                    rec["reason"] = "zero_qty"
                    state["rejected"] = int(state.get("rejected") or 0) + 1
                else:
                    rec["status"] = "ACKED"
                    active.append(oid)
            elif status == "REJECTED":
                rec["status"] = "REJECTED"
                state["rejected"] = int(state.get("rejected") or 0) + 1
            else:
                state["skipped"] = int(state.get("skipped") or 0) + 1
            orders[oid] = rec
            state["orders"] = orders
            state["active"] = active
            return state, []
        if kind != "BarEvent":
            return state, []
        try:
            price = float(payload.get("price", state.get("last_price") or 0.0))
        except Exception:
            price = float(state.get("last_price") or 0.0)
        if price <= 0:
            return state, []
        state["last_price"] = price
        if payload.get("symbol") is not None:
            state["symbol"] = str(payload.get("symbol"))
        orders = dict(state.get("orders") or {})
        active = list(state.get("active") or [])
        remain_active = []
        outs = []
        slip = slip_bps / 10000.0
        for oid in active:
            rec = dict(orders.get(oid) or {})
            if not rec or rec.get("status") not in ("ACKED", "PARTIAL"):
                continue
            remaining = float(rec.get("remaining") or 0.0)
            fill_qty = min(remaining, liq_cap)
            if fill_qty <= 0:
                continue
            side = rec.get("side")
            exec_price = price * (1.0 + slip) if side == "buy" else price * (1.0 - slip)
            fill_value = round(fill_qty * exec_price, 6)
            fee = round(fill_value * fee_rate, 6)
            nfill = int(state.get("next_fill") or 0)
            new_remaining = round(remaining - fill_qty, 6)
            prev_filled = float(rec.get("filled") or 0.0)
            filled = round(prev_filled + fill_qty, 6)
            rec["avg_price"] = round((float(rec.get("avg_price") or 0.0) * prev_filled + exec_price * fill_qty) / filled, 6)
            rec["filled"] = filled
            rec["remaining"] = new_remaining
            rec["fills"] = int(rec.get("fills") or 0) + 1
            status = "FILLED" if new_remaining <= 1e-9 else "PARTIAL"
            rec["status"] = status
            signed_qty = fill_qty if side == "buy" else -fill_qty
            state["next_fill"] = nfill + 1
            state["fills"] = int(state.get("fills") or 0) + 1
            state["filled_qty"] = round(float(state.get("filled_qty") or 0.0) + fill_qty, 6)
            if status == "PARTIAL":
                state["partial_fills"] = int(state.get("partial_fills") or 0) + 1
                rec["age"] = int(rec.get("age") or 0) + 1
                if int(rec.get("age") or 0) >= cancel_after:
                    rec["status"] = "CANCELED"
                    rec["reason"] = "cancel_after_ticks"
                    state["canceled"] = int(state.get("canceled") or 0) + 1
                    state["canceled_qty"] = round(float(state.get("canceled_qty") or 0.0) + new_remaining, 6)
                    rec["remaining"] = 0.0
                else:
                    remain_active.append(oid)
            fill = {"fill_id": "fill-" + str(nfill), "order_id": oid, "signal_id": rec.get("signal_id"),
                    "symbol": rec.get("symbol") or state.get("symbol") or "", "side": side,
                    "qty": round(fill_qty, 6), "signed_qty": round(signed_qty, 6),
                    "price": round(exec_price, 6), "fee": fee, "value": fill_value,
                    "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0), "status": status}
            state["last_fill"] = fill
            orders[oid] = rec
            outs.append({"stream": "exec.fills", "kind": "FillEvent", "payload": fill})
        state["orders"] = orders
        state["active"] = remain_active
        return state, outs
    return fn
# hash: sha256:ae82bf6fc04db9e37b2abf83e684e3d6f2918011c08efa6da6ef1b10e790294a
