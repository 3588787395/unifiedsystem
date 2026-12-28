# GENERATED - DO NOT EDIT
# body: market_feed@1.0.0
# source: bodies/market_feed/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.trade.market
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true}"
FN_REF = "sdk.trade.market"
BEHAVIOR = "tick_source"

def build(params=None):
    _p = dict(params or {})
    import math
    base = float(_p.get('base', 100.0)); drift = float(_p.get('drift', 0.35)); wave = float(_p.get('wave', 2.4)); symbol = str(_p.get('symbol', "SH000001"))
    def price(n): return round(base + drift * n + wave * math.sin(n / 3.0), 6)
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') == "TimerEvent":
            if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
            n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
            return state, [{'stream': "market.bars", 'kind': "BarEvent", 'payload': {'symbol': symbol, 'seq': n, 'price': price(n), 'ts': n * 1000}}]
        return state, []
    return fn
# hash: sha256:e410b581810ab784f461425e9b9e41bd4c70147f37075ad8fc89519924b9a2a1
