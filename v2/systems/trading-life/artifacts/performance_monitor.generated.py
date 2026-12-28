# GENERATED - DO NOT EDIT
# body: performance_monitor@1.0.0
# source: bodies/performance_monitor/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.perf
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "sdk.trade.perf"
BEHAVIOR = "performance_metrics"

def build(params=None):
    _p = dict(params or {})
    def fresh():
        return {"perf_id": 0, "snapshots": 0, "equity": 0.0, "position": 0.0, "max_drawdown": 0.0, "total_return": 0.0, "win_rate": 0.0, "trades": 0, "wins": 0, "losses": 0, "realized_pnl": 0.0, "fees": 0.0, "fills": 0, "turnover": 0.0, "last_perf": {}}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "perf_id" not in state:
            state = fresh()
        if event.get("kind") != "AccountEvent":
            return state, []
        payload = event.get("payload") or {}
        def _f(key, default=0.0):
            try:
                return float(payload.get(key) if payload.get(key) is not None else default)
            except Exception:
                return float(default)
        def _i(key, default=0):
            try:
                return int(payload.get(key) if payload.get(key) is not None else default)
            except Exception:
                return int(default)
        pid = int(state.get("perf_id") or 0)
        wins = _i("wins", 0)
        losses = _i("losses", 0)
        state["perf_id"] = pid + 1
        state["snapshots"] = int(state.get("snapshots") or 0) + 1
        state["equity"] = round(_f("equity", 0.0), 6)
        state["position"] = round(_f("position", 0.0), 6)
        state["max_drawdown"] = round(_f("max_drawdown", 0.0), 6)
        state["total_return"] = round(_f("total_return", 0.0), 6)
        state["win_rate"] = round(_f("win_rate", 0.0), 6)
        state["wins"] = wins
        state["losses"] = losses
        state["trades"] = wins + losses
        state["realized_pnl"] = round(_f("realized_pnl", 0.0), 6)
        state["fees"] = round(_f("fees", 0.0), 6)
        state["fills"] = _i("fills", 0)
        state["turnover"] = round(_f("turnover", 0.0), 6)
        perf = {"perf_id": pid, "equity": state["equity"], "position": state["position"],
                "max_drawdown": state["max_drawdown"], "total_return": state["total_return"],
                "win_rate": state["win_rate"], "trades": state["trades"], "wins": wins, "losses": losses,
                "realized_pnl": state["realized_pnl"], "fees": state["fees"], "fills": state["fills"],
                "turnover": state["turnover"], "seq": payload.get("seq", 0), "ts": payload.get("ts", 0.0)}
        state["last_perf"] = perf
        return state, [{"stream": "trade.performance", "kind": "PerformanceEvent", "payload": perf}]
    return fn
# hash: sha256:0b83ba9997b1be137a5a8c7c2485d79869b2dcb30b14bfec9e183345431cde51
