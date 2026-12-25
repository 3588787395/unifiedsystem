# GENERATED - DO NOT EDIT
# body: delta.gen@1.0.0
# source: bodies/delta.gen/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.delta.gen
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.delta.gen"
BEHAVIOR = "delta_source"

def build(params=None):
    _p = dict(params or {})
    symbol = str(_p.get('symbol', "SH000001"))
    def delta_at(n):
        key = ('A', 'B', 'C')[n % 3]; op = ('upsert', 'touch', 'remove')[n % 3]
        return {'entity': key, 'op': op, 'delta': {'balance': 7 * n - 3, 'qty': 2 * n + 1, 'tag': 't' + str(n % 7)}}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') != "TimerEvent": state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
        return state, [{'stream': "entity.deltas", 'kind': "EntityDelta", 'payload': {'seq': n, 'symbol': symbol, **delta_at(n)}}]
    return fn
# hash: sha256:004607fb65f15cf249acff468f8a56f23623a30dd2cf6a1f28dea680423b535b
