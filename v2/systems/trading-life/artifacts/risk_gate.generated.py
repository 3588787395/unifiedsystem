# GENERATED - DO NOT EDIT
# body: risk_gate@1.0.0
# source: bodies/risk_gate/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.risk
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "sdk.trade.risk"
BEHAVIOR = "risk_gate"

def build(params=None):
    _p = dict(params or {})
    max_position = max(1.0, float(_p.get("max_position", 100)))
    max_exposure = max(0.0, float(_p.get("max_exposure_ratio", 0.8)))
    max_dd = max(0.0, float(_p.get("max_drawdown_stop", 0.05)))
    min_scale = max(0.0, min(1.0, float(_p.get("min_size_scale", 0.25))))
    def fresh():
        return {"equity": 0.0, "position": 0.0, "pending": 0.0, "drawdown": 0.0, "total_return": 0.0, "win_rate": 0.0, "trades": 0, "fills": 0, "size_scale": 1.0, "halted": False, "orders": 0, "approved": 0, "rejected": 0, "last_order": "", "last_reason": ""}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "orders" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "FeedbackEvent":
            for key in ("equity", "position", "total_return", "win_rate"):
                if key in payload and payload.get(key) is not None:
                    try:
                        state[key] = float(payload.get(key))
                    except Exception:
                        pass
            dd_raw = payload.get("drawdown", payload.get("max_drawdown"))
            if dd_raw is not None:
                try:
                    state["drawdown"] = float(dd_raw)
                except Exception:
                    pass
            for key in ("trades", "fills"):
                if key in payload and payload.get(key) is not None:
                    try:
                        state[key] = int(payload.get(key))
                    except Exception:
                        pass
            state["pending"] = 0.0
            if int(state.get("trades") or 0) > 0:
                state["size_scale"] = round(max(min_scale, min(1.0, 0.5 + 0.5 * float(state.get("win_rate") or 0.0))), 6)
            dd = float(state.get("drawdown") or 0.0)
            if max_dd > 0 and dd >= max_dd:
                state["halted"] = True
            elif dd <= max_dd * 0.4:
                state["halted"] = False
            return state, []
        if kind != "SignalEvent":
            return state, []
        ord_seq = int(state.get("orders") or 0)
        try:
            price = float(payload.get("price", 0.0))
        except Exception:
            price = 0.0
        try:
            target_sign = int(payload.get("target", 1 if payload.get("side") == "buy" else -1))
        except Exception:
            target_sign = 0
        if target_sign not in (1, -1):
            target_sign = 0
        equity = float(state.get("equity") or 0.0)
        eff_pos = float(state.get("position") or 0.0) + float(state.get("pending") or 0.0)
        scale = float(state.get("size_scale") or 1.0)
        reason = ""
        delta = 0.0
        target_pos = 0.0
        if state.get("halted"):
            reason = "drawdown_stop"
        elif price <= 0:
            reason = "invalid_price"
        elif target_sign == 0:
            reason = "invalid_signal"
        else:
            target_pos = round(target_sign * max_position * scale, 6)
            delta = round(target_pos - eff_pos, 6)
            if abs(delta) < 1e-9:
                reason = "no_delta"
            elif abs(delta) > 2.0 * max_position:
                delta = (1.0 if delta > 0 else -1.0) * 2.0 * max_position
            if not reason and equity > 0 and max_exposure > 0:
                allowed = int((max_exposure * equity) // price) if price > 0 else 0
                if abs(delta) > allowed:
                    if allowed <= 0:
                        reason = "exposure_limit"
                    else:
                        delta = (1.0 if delta > 0 else -1.0) * float(allowed)
            if not reason and abs(delta) < 1e-9:
                reason = "no_delta"
        side = "buy" if delta >= 0 else "sell"
        order_id = "ord-" + str(ord_seq)
        state["orders"] = ord_seq + 1
        state["last_order"] = order_id
        if reason:
            state["rejected"] = int(state.get("rejected") or 0) + 1
            state["last_reason"] = reason
            status = "REJECTED"
            qty = 0.0
            signed = 0.0
        else:
            state["approved"] = int(state.get("approved") or 0) + 1
            state["last_reason"] = ""
            state["pending"] = round(float(state.get("pending") or 0.0) + delta, 6)
            status = "NEW"
            qty = round(abs(delta), 6)
            signed = delta
        return state, [{"stream": "trade.orders", "kind": "OrderEvent", "payload": {
            "order_id": order_id, "signal_id": payload.get("signal_id"), "symbol": payload.get("symbol") or "",
            "side": side, "qty": qty, "signed_qty": signed, "price": price, "status": status, "reason": reason,
            "target_position": target_pos, "signal_seq": payload.get("seq"), "risk_seq": ord_seq}}]
    return fn
# hash: sha256:1dbd2633a91ccb59069c2a82dd171ccc3ff67a72eb92c57e9bd2fc9028c9ff54
