# GENERATED - DO NOT EDIT
# body: alpha_signal@1.0.0
# source: bodies/alpha_signal/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.alpha
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "sdk.trade.alpha"
BEHAVIOR = "trading_signal"

def build(params=None):
    _p = dict(params or {})
    def fresh():
        return {"last_price": None, "last_ma": None, "symbol": "", "seq": -1, "side": 0, "last_side": 0, "emitted": 0, "crossings": 0, "last_signal": 0.0}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "emitted" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "BarEvent":
            try:
                price = float(payload.get("price", 0.0))
            except Exception:
                return state, []
            state["last_price"] = price
            if payload.get("symbol") is not None:
                state["symbol"] = str(payload.get("symbol"))
            try:
                state["seq"] = int(payload.get("seq", state.get("seq", -1)))
            except Exception:
                state["seq"] = int(state.get("seq", -1) or -1)
            ma = state.get("last_ma")
            if ma is None or price <= 0 or float(ma) <= 0:
                return state, []
            ma = float(ma)
            side = 1 if price > ma else (-1 if price < ma else 0)
            if side == 0:
                return state, []
            if side == int(state.get("last_side") or 0):
                return state, []
            emitted = int(state.get("emitted") or 0)
            strength = round((price - ma) / ma, 6)
            state["side"] = side
            state["last_side"] = side
            state["emitted"] = emitted + 1
            state["crossings"] = int(state.get("crossings") or 0) + 1
            state["last_signal"] = strength
            return state, [{"stream": "trade.signals", "kind": "SignalEvent", "payload": {
                "signal_id": "sig-" + str(emitted), "symbol": state.get("symbol") or "",
                "seq": int(state.get("seq") or 0), "side": "buy" if side > 0 else "sell",
                "target": side, "price": price, "ma": ma, "strength": strength, "ts": payload.get("ts", 0.0)}}]
        if kind == "FactorEvent":
            try:
                state["last_ma"] = float(payload.get("ma", 0.0))
            except Exception:
                return state, []
            if payload.get("symbol") is not None and not state.get("symbol"):
                state["symbol"] = str(payload.get("symbol"))
            return state, []
        return state, []
    return fn
# hash: sha256:64ac6580bd7032be9ce13f18c58f57d77155540d8ca1b643abc5ac239fdd7165
