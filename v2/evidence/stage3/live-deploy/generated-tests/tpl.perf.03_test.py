# GENERATED - DO NOT EDIT
# body: tpl.perf.03@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.perf.03
FN_REF = "sdk.tpl.perf.03"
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
        return state, [{'stream': "result.perf.086", 'kind': 'PerformanceEvent', 'payload': {'perf_id': seq, 'order_id': payload.get('order_id'), 'phase': '绩效', 'perf': perf, 'perf_ratio': perf_ratio, 'cum': state['cum'], 'loop': bool(payload.get('loop'))}}]
    return fn
# hash: sha256:4616a67ff0d968c1b1610c77e0bb9f8f5abb464b3fcbcfe74e62afd64f498a85
