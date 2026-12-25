# GENERATED - DO NOT EDIT
# body: factor_calc@1.0.0
# source: bodies/factor_calc/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.factor.ma20
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.factor.ma20"
BEHAVIOR = "rolling_indicator"

def build(params=None):
    _p = dict(params or {})
    window_n = int(_p.get('window', 20))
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
        indicator = "sma"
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
        return state, [{'stream': "factor.ma20", 'kind': "FactorEvent", 'payload': {'symbol': payload.get('symbol'), 'seq': payload.get('seq'), "ma20": result, 'fill': len(queue)}}]
    return fn
# hash: sha256:22c774b658cd8ddfdb7ada91fdd5c073102cbf1eda2f60ea8300642b67514a6f
