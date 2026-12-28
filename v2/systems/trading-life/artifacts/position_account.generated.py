# GENERATED - DO NOT EDIT
# body: position_account@1.0.0
# source: bodies/position_account/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.account
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "sdk.trade.account"
BEHAVIOR = "position_account"

def build(params=None):
    _p = dict(params or {})
    initial_cash = float(_p.get("initial_cash", 100000.0))
    def fresh():
        return {"cash": initial_cash, "position": 0.0, "avg_cost": 0.0, "realized_pnl": 0.0, "fees": 0.0, "fills": 0, "turnover": 0.0, "last_price": 0.0, "equity": initial_cash, "peak_equity": initial_cash, "max_drawdown": 0.0, "unrealized_pnl": 0.0, "wins": 0, "losses": 0, "win_rate": 0.0, "total_return": 0.0}
    def mark(state):
        price = float(state.get("last_price") or 0.0)
        pos = float(state.get("position") or 0.0)
        avg = float(state.get("avg_cost") or 0.0)
        cash = float(state.get("cash") or 0.0)
        eq = round(cash + pos * price, 6)
        peak = max(float(state.get("peak_equity") or initial_cash), eq)
        dd = round((peak - eq) / peak, 6) if peak > 0 else 0.0
        state["equity"] = eq
        state["peak_equity"] = round(peak, 6)
        state["max_drawdown"] = round(max(float(state.get("max_drawdown") or 0.0), dd), 6)
        state["unrealized_pnl"] = round((price - avg) * pos, 6) if abs(pos) > 1e-9 else 0.0
        state["total_return"] = round(eq / initial_cash - 1.0, 6) if initial_cash > 0 else 0.0
        wins = int(state.get("wins") or 0)
        losses = int(state.get("losses") or 0)
        state["win_rate"] = round(wins / (wins + losses), 6) if (wins + losses) > 0 else 0.0
    def emit(state, payload):
        return [{"stream": "trade.account", "kind": "AccountEvent", "payload": {
            "cash": state["cash"], "position": state["position"], "avg_cost": state["avg_cost"],
            "realized_pnl": state["realized_pnl"], "unrealized_pnl": state["unrealized_pnl"],
            "fees": state["fees"], "fills": state["fills"], "turnover": state["turnover"],
            "last_price": state["last_price"], "equity": state["equity"], "peak_equity": state["peak_equity"],
            "max_drawdown": state["max_drawdown"], "total_return": state["total_return"],
            "wins": state["wins"], "losses": state["losses"], "win_rate": state["win_rate"],
            "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0)}}]
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "equity" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "FillEvent":
            try:
                signed_qty = float(payload.get("signed_qty", 0.0))
                price = float(payload.get("price", 0.0))
                fee = float(payload.get("fee", 0.0) or 0.0)
            except Exception:
                return state, []
            if abs(signed_qty) < 1e-12 or price <= 0:
                return state, []
            prev_pos = float(state.get("position") or 0.0)
            avg = float(state.get("avg_cost") or 0.0)
            realized = 0.0
            if abs(prev_pos) < 1e-12 or (prev_pos > 0) == (signed_qty > 0):
                new_pos = prev_pos + signed_qty
                avg = (abs(prev_pos) * avg + abs(signed_qty) * price) / abs(new_pos) if abs(new_pos) > 1e-12 else 0.0
            else:
                close_qty = min(abs(signed_qty), abs(prev_pos))
                direction = 1.0 if prev_pos > 0 else -1.0
                realized = (price - avg) * close_qty * direction
                state["realized_pnl"] = round(float(state.get("realized_pnl") or 0.0) + realized, 6)
                if realized > 1e-12:
                    state["wins"] = int(state.get("wins") or 0) + 1
                elif realized < -1e-12:
                    state["losses"] = int(state.get("losses") or 0) + 1
                new_pos = prev_pos + signed_qty
                if abs(new_pos) < 1e-12:
                    new_pos = 0.0
                    avg = 0.0
                elif (new_pos > 0) != (prev_pos > 0):
                    avg = price
            state["position"] = round(new_pos, 6)
            state["avg_cost"] = round(avg, 6)
            state["cash"] = round(float(state.get("cash") or 0.0) - signed_qty * price - fee, 6)
            state["fees"] = round(float(state.get("fees") or 0.0) + fee, 6)
            state["fills"] = int(state.get("fills") or 0) + 1
            state["turnover"] = round(float(state.get("turnover") or 0.0) + abs(signed_qty) * price, 6)
            if float(state.get("last_price") or 0.0) <= 0:
                state["last_price"] = price
            mark(state)
            return state, emit(state, payload)
        if kind == "BarEvent":
            try:
                price = float(payload.get("price", 0.0))
            except Exception:
                return state, []
            if price > 0:
                state["last_price"] = price
            mark(state)
            return state, emit(state, payload)
        return state, []
    return fn
# hash: sha256:8acf5467524f10a29a5fb1e9741d86b3f33ed5bca872186d3b7702437dc86672
