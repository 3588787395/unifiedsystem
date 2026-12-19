# GENERATED - DO NOT EDIT
# body: tpl.port.01@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.port.01
FN_REF = "sdk.tpl.port.01"
BEHAVIOR = "factor_perf"

def build(params=None):
    _p = dict(params or {})
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'perf_id': 0, 'cum': 0.0, 'skipped': 0, 'last': None}
        if event.get('kind') not in ('OrderEvent', 'FactorEvent'): state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        if event.get('kind') == 'FactorEvent': return state, []
        payload = event.get('payload') or {}; qty = float(payload.get('qty', 0.0)); perf = round(qty * 0.35, 6)
        perf_ratio = round(perf / (abs(qty) * 3.5) if qty else 0.0, 6); seq = int(state.get('perf_id', 0)); state['perf_id'] = seq + 1; state['cum'] = round(float(state.get('cum', 0.0)) + perf, 6); state['last'] = perf
        return state, [{'stream': "result.port.039", 'kind': 'PerformanceEvent', 'payload': {'perf_id': seq, 'order_id': payload.get('order_id'), 'phase': '绩效', 'perf': perf, 'perf_ratio': perf_ratio, 'cum': state['cum'], 'loop': bool(payload.get('loop'))}}]
    return fn
# hash: sha256:9724a5ed1695dacc73a8f344c371a55e008b10b46f7a4acbaae2ce2a485dcb9e
