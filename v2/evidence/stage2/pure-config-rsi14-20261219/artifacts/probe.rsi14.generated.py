# GENERATED - DO NOT EDIT
# body: probe.rsi14@1.0.0
# source: bodies/probe.rsi14/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.factor.rsi14
FN_REF = "sdk.factor.rsi14"
BEHAVIOR = "rolling_indicator"

def build(params=None):
    _p = dict(params or {})
    window_n = int(_p.get('window', 14))
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict) or 'window' not in state: state = {'window': [], 'last': None, 'count': 0}
        if event.get('kind') != "BarEvent": return state, []
        payload = event.get('payload', {}) or {}
        try: value = float(payload.get("price", 0.0))
        except Exception: value = 0.0
        queue = list(state.get('window', [])) + [value]
        if len(queue) > window_n: queue = queue[-window_n:]
        state['window'] = queue; state['count'] = int(state.get('count', 0)) + 1
        if len(queue) < max(2, window_n): return state, []
        indicator = "rsi"
        if indicator == 'rsi':
            gains = 0.0; losses = 0.0
            for i in range(1, len(queue)):
                d = queue[i] - queue[i - 1]
                if d > 0: gains += d
                else: losses -= d
            ag = gains / (len(queue) - 1); al = losses / (len(queue) - 1)
            result = 100.0 if al == 0 else round(100.0 - 100.0 / (1.0 + ag / al), 6)
        elif indicator == 'ema':
            k = 2.0 / (window_n + 1.0); ema = queue[0]
            for v in queue[1:]: ema = v * k + ema * (1.0 - k)
            result = round(ema, 6)
        else: result = round(sum(queue) / len(queue), 6)
        state['last'] = result
        return state, [{'stream': "factor.rsi14", 'kind': "FactorEvent", 'payload': {'symbol': payload.get('symbol'), 'seq': payload.get('seq'), "rsi14": result, 'fill': len(queue)}}]
    return fn
# hash: sha256:db0034c4230dc45de28fa6a386a066e900a5023a178f2a2e5f16144b0a7f66d9
