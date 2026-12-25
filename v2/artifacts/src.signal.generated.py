# GENERATED - DO NOT EDIT
# body: src.signal@1.0.0
# source: bodies/src.signal/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.factor.signal
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.factor.signal"
BEHAVIOR = "signal_source"

def build(params=None):
    _p = dict(params or {})
    import math
    ang = float(_p.get('angle', 0.9)); loop_gain = float(_p.get('gain', 0.5)); arm = max(0, int(_p.get('arm_at', 2)))
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'tick': 0, 'emitted': 0, 'skipped': 0, 'closed': 0, 'last_signal': 0.0, 'pending_feedback': []}
        kind = event.get('kind'); payload = event.get('payload') or {}
        if kind == "FeedbackEvent": state['pending_feedback'] = list(state.get('pending_feedback', [])) + [dict(payload)]; state['closed'] = int(state.get('closed', 0)) + 1; return state, []
        if kind != "TimerEvent": return state, []
        if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        n = int(state.get('tick', 0)); state['tick'] = n + 1
        if n < arm: return state, []
        feedback = state.get('pending_feedback') or []; state['pending_feedback'] = []; closed_from = [int(f.get('perf_id', -1)) for f in feedback]
        base = math.sin(ang * n); state['last_base'] = round(base, 6); value = base
        if feedback: perf_ratio = math.fsum(float(f.get('perf_ratio', 0.0)) for f in feedback); value = base * (1.0 - loop_gain) + loop_gain * (base - perf_ratio)
        value = round(max(-1.0, min(1.0, value)), 6)
        symbol = str((getattr(body, 'definition', {}) or {}).get('contract', {}).get('fnRef', ''))
        seq = int(state.get('emitted', 0)); state['emitted'] = seq + 1; state['last_signal'] = value
        return state, [{'stream': "factor.signal", 'kind': "SignalEvent", 'payload': {'signal_id': 'sig-' + str(n), 'tick': n, 'phase': '信号', 'value': value, 'base': round(base, 6), 'closed_from': closed_from, 'loop': bool(closed_from), 'symbol': symbol}}]
    return fn
# hash: sha256:af74567b83d1503e59aec42a7f1ec42abc28e31552a103e15bbea3f91cfbfac8
