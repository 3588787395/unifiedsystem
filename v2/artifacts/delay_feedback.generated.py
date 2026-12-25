# GENERATED - DO NOT EDIT
# body: delay_feedback@1.0.0
# source: bodies/delay_feedback/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.delay.feedback
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.delay.feedback"
BEHAVIOR = "delay_feedback"

def build(params=None):
    _p = dict(params or {})
    lag = max(1, int(_p.get('delay', 2))); cap = max(1, int(_p.get('capacity', 8)))
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'tick': 0, 'delay_queue': [], 'enqueued': 0, 'dequeued': 0, 'skipped': 0, 'max_depth': 0, 'overflow': 0}
        kind = event.get('kind'); payload = event.get('payload') or {}
        if kind == "PerformanceEvent":
            queue = list(state.get('delay_queue', []))
            if len(queue) >= cap: state['overflow'] = int(state.get('overflow', 0)) + 1; return state, []
            tick = int(state.get('tick', 0)); queue.append({'perf_id': payload.get('perf_id'), 'perf': float(payload.get('perf', 0.0)), 'perf_ratio': float(payload.get('perf_ratio', 0.0)), 'due': tick + lag, 'loop': bool(payload.get('loop'))})
            state['delay_queue'] = queue; state['enqueued'] = int(state.get('enqueued', 0)) + 1; state['max_depth'] = max(int(state.get('max_depth', 0)), len(queue)); return state, []
        if kind != "TimerEvent": return state, []
        if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        tick = int(state.get('tick', 0)) + 1; state['tick'] = tick; queue = list(state.get('delay_queue', [])); due = [item for item in queue if int(item.get('due', 0)) <= tick]
        if not due: return state, []
        state['delay_queue'] = [item for item in queue if int(item.get('due', 0)) > tick]; state['dequeued'] = int(state.get('dequeued', 0)) + len(due)
        return state, [{'stream': "feedback.signal", 'kind': "FeedbackEvent", 'payload': {'perf_id': item.get('perf_id'), 'perf': item.get('perf'), 'perf_ratio': item.get('perf_ratio'), 'phase': '延迟', 'released_tick': tick, 'queued_at': int(item.get('due', 0)) - lag, 'lag': lag}} for item in due]
    return fn
# hash: sha256:7a1d449058e0176349ba7edf9e29160f014a1132539e2ad2611e29e970628402
