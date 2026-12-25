# GENERATED - DO NOT EDIT
# body: tick_source@1.0.0
# source: bodies/tick_source/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.source.tick_bars
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.source.tick_bars"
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
# hash: sha256:67d8b9e40efb1edb2c64b5e8387b0900c70d6dba361e29c478a21fd47e838c53
