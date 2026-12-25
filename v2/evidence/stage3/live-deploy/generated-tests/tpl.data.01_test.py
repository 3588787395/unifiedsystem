# GENERATED - DO NOT EDIT
# body: tpl.data.01@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.data.01
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.tpl.data.01"
BEHAVIOR = "delta_source"

def build(params=None):
    _p = dict(params or {})
    symbol = str(_p.get('symbol', "SYM002"))
    def delta_at(n):
        key = ('A', 'B', 'C')[n % 3]; op = ('upsert', 'touch', 'remove')[n % 3]
        return {'entity': key, 'op': op, 'delta': {'balance': 7 * n - 3, 'qty': 2 * n + 1, 'tag': 't' + str(n % 7)}}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') != "TimerEvent": state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
        return state, [{'stream': "result.data.002", 'kind': "EntityDelta", 'payload': {'seq': n, 'symbol': symbol, **delta_at(n)}}]
    return fn
# hash: sha256:7c9709fb437c2180c8df517dfc925276e9221f63c3ebc8be280da0a5c3eb9b94
