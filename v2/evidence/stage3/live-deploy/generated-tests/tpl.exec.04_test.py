# GENERATED - DO NOT EDIT
# body: tpl.exec.04@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.exec.04
FN_REF = "sdk.tpl.exec.04"
BEHAVIOR = "delta_source"

def build(params=None):
    _p = dict(params or {})
    symbol = str(_p.get('symbol', "SYM069"))
    def delta_at(n):
        key = ('A', 'B', 'C')[n % 3]; op = ('upsert', 'touch', 'remove')[n % 3]
        return {'entity': key, 'op': op, 'delta': {'balance': 7 * n - 3, 'qty': 2 * n + 1, 'tag': 't' + str(n % 7)}}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'cursor': 0, 'emitted': 0, 'skipped': 0}
        if event.get('kind') != 'TimerEvent': state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        if (event.get('payload') or {}).get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        n = int(state.get('cursor', 0)); state['cursor'] = n + 1; state['emitted'] = int(state.get('emitted', 0)) + 1
        return state, [{'stream': "result.exec.069", 'kind': 'EntityDelta', 'payload': {'seq': n, 'symbol': symbol, **delta_at(n)}}]
    return fn
# hash: sha256:3a3c9c57ec32f5d0ba3c016a1d0da12afacd4a7e7f31efcadb992353c547f516
