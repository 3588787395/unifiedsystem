# GENERATED - DO NOT EDIT
# body: tpl.data.00@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.data.00
FN_REF = "sdk.tpl.data.00"
BEHAVIOR = "tick_source"

def build(params=None):
    _p = dict(params or {})
    import math
    base = float(_p.get('base', 100.0)); drift = float(_p.get('drift', 0.1)); wave = float(_p.get('wave', 1.0)); symbol = str(_p.get('symbol', "SYM001"))
    def price(n): return round(base + drift * n + wave * math.sin(n / 3.0), 6)
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') == 'TimerEvent':
            if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
            n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
            return state, [{'stream': "result.data.001", 'kind': 'BarEvent', 'payload': {'symbol': symbol, 'seq': n, 'price': price(n), 'ts': n * 1000}}]
        return state, []
    return fn
# hash: sha256:b93b90b2368c279267b2fec2b30fb23cb7e5a928d5c39cf2cb25b2c841615f40
