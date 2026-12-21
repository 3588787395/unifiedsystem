# GENERATED - DO NOT EDIT
# body: delta.gen@1.0.0
# source: bodies/delta.gen/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.delta.gen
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
# hash: sha256:68d90a9f25f8279f47eb6b9f985aed5b5e82fb1515bf3917fa91f9ed9c2cb944
