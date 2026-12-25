# GENERATED - DO NOT EDIT
# body: materializer@1.0.0
# source: bodies/materializer/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.materializer.store
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.materializer.store"
BEHAVIOR = "materializer"

def build(params=None):
    _p = dict(params or {})
    every = max(1, int(_p.get('snapshot_every', 1))); with_meta = bool(_p.get('include_meta', False))
    def fresh(): return {'store': {'seq': 0, 'entities': []}, 'applied': 0, 'emitted': 0, 'skipped': 0, 'last_seq': -1}
    def read(body):
        state = getattr(body, 'state', None)
        return state if isinstance(state, dict) and set(state) == {'store', 'applied', 'emitted', 'skipped', 'last_seq'} else fresh()
    def apply_store(store, payload, op):
        seq = int(store.get('seq', 0)) + 1; entities = [dict(e) for e in store.get('entities', [])]; key = str(payload.get('entity', '')); delta = payload.get('delta') or {}
        if op == 'remove': entities = [e for e in entities if e.get('key') != key]
        else:
            idx = next((i for i, e in enumerate(entities) if e.get('key') == key), None)
            if idx is None: entities.append({'key': key, 'balance': 0, 'qty': 0, 'last_tag': ''}); idx = len(entities) - 1
            entity = entities[idx]
            if op == 'upsert': entity['balance'] = int(entity['balance']) + int(delta.get('balance', 0)); entity['qty'] = int(entity['qty']) + int(delta.get('qty', 0)); entity['last_tag'] = str(delta.get('tag', entity['last_tag']))
            elif op == 'touch': entity['last_tag'] = str(delta.get('tag', entity['last_tag']))
        entities.sort(key=lambda e: str(e.get('key', '')))
        return {'seq': seq, 'entities': entities}
    def materialize(store):
        entities = [dict(e) for e in store.get('entities', [])]; balances = [int(e['balance']) for e in entities]; qtys = [int(e['qty']) for e in entities]; tb = sum(balances); tq = sum(qtys)
        return {'schema': 'entity.snapshot', 'version': '1.0.0', 'seq': int(store.get('seq', 0)), 'count': len(entities), 'total_balance': tb, 'total_qty': tq, 'mean_balance': tb // len(entities) if entities else 0, 'handover': sum(b * q for b, q in zip(balances, qtys)), 'entities': entities}
    def fn(body, event, engine):
        state = read(body); kind = event.get('kind')
        if kind == "EntitySnapshot":
            snapshot = event.get('payload') or {}; state['store'] = {'seq': int(snapshot.get('seq', 0)), 'entities': [dict(e) for e in snapshot.get('entities') or []]}; state['applied'] = int(snapshot.get('seq', 0)); return state, []
        if kind != "EntityDelta": state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        payload = event.get('payload') or {}; op = event.get('op') or payload.get('op'); store = apply_store(state.get('store') or {'seq': 0, 'entities': []}, payload, None if op is None else str(op))
        state['store'] = store; state['applied'] = int(store['seq'])
        if op is not None: state['last_seq'] = int(payload.get('seq', store['seq'] - 1))
        if int(store['seq']) % every != 0: return state, []
        snapshot = materialize(store); n = int(state.get('emitted', 0)); state['emitted'] = n + 1; out_payload = dict(snapshot)
        if with_meta: out_payload = {**snapshot, 'meta': {'body': str(getattr(body, 'id', '')), 'version': str(getattr(body, 'version', '1.0.0')), 'mode': 'delta→snapshot'}}
        return state, [{'stream': "entity.snapshots", 'kind': "EntitySnapshot", 'payload': out_payload}]
    return fn
# hash: sha256:deb2c983d0d771d11de841fbea896a5023c934d179e748e2c45796fcde1293a2
