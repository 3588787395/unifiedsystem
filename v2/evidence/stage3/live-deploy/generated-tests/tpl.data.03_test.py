# GENERATED - DO NOT EDIT
# body: tpl.data.03@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.data.03
FN_REF = "sdk.tpl.data.03"
BEHAVIOR = "tick_source"

def build(params=None):
    _p = dict(params or {})
    import math
    base = float(_p.get('base', 103.0)); drift = float(_p.get('drift', 0.13)); wave = float(_p.get('wave', 1.3)); symbol = str(_p.get('symbol', "SYM004"))
    def price(n): return round(base + drift * n + wave * math.sin(n / 3.0), 6)
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') == 'TimerEvent':
            if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
            n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
            return state, [{'stream': "result.data.004", 'kind': 'BarEvent', 'payload': {'symbol': symbol, 'seq': n, 'price': price(n), 'ts': n * 1000}}]
        return state, []
    return fn
# hash: sha256:58df0ccc1f324221acb24baf3c36d7c7e31add414a6dac5d06df7ebff9d7d770
