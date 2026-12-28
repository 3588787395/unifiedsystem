# GENERATED - DO NOT EDIT
# body: feedback_delay@1.0.0
# source: bodies/feedback_delay/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.delay
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true}"
FN_REF = "sdk.trade.delay"
BEHAVIOR = "event_delay"

def build(params=None):
    _p = dict(params or {})
    lag = max(1, int(_p.get("delay", 2)))
    cap = max(1, int(_p.get("capacity", 64)))
    def fresh():
        return {"tick": 0, "queue": [], "enqueued": 0, "dequeued": 0, "overflow": 0, "skipped": 0, "released": 0, "last_feedback": {}}
    def fn(body, event, engine):
        state = getattr(body, "state", None)
        if not isinstance(state, dict) or "queue" not in state:
            state = fresh()
        kind = event.get("kind")
        payload = event.get("payload") or {}
        if kind == "PerformanceEvent":
            q = list(state.get("queue") or [])
            if len(q) >= cap:
                state["overflow"] = int(state.get("overflow") or 0) + 1
                return state, []
            tick = int(state.get("tick") or 0)
            q.append({"due": tick + lag, "queued_tick": tick, "payload": dict(payload)})
            state["queue"] = q
            state["enqueued"] = int(state.get("enqueued") or 0) + 1
            return state, []
        if kind != "TimerEvent":
            return state, []
        if str(payload.get("body_id") or "") != str(getattr(body, "id", "")):
            state["skipped"] = int(state.get("skipped") or 0) + 1
            return state, []
        tick = int(state.get("tick") or 0) + 1
        state["tick"] = tick
        q = list(state.get("queue") or [])
        due = [it for it in q if int((it or {}).get("due", 0)) <= tick]
        if not due:
            return state, []
        state["queue"] = [it for it in q if int((it or {}).get("due", 0)) > tick]
        outs = []
        for it in due:
            p = dict((it or {}).get("payload") or {})
            p["released_tick"] = tick
            p["queued_tick"] = int((it or {}).get("queued_tick") or 0)
            p["delay_ticks"] = lag
            state["dequeued"] = int(state.get("dequeued") or 0) + 1
            state["released"] = int(state.get("released") or 0) + 1
            state["last_feedback"] = p
            outs.append({"stream": "feedback.performance", "kind": "FeedbackEvent", "payload": p})
        return state, outs
    return fn
# hash: sha256:fadd834c33a4782eec8304146dab4ffa131d13845de83f83eb0122055e8494c7
