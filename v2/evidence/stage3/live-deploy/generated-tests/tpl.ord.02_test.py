# GENERATED - DO NOT EDIT
# body: tpl.ord.02@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.ord.02
FN_REF = "sdk.tpl.ord.02"
BEHAVIOR = "recorder"

def build(params=None):
    _p = dict(params or {})
    import json
    wanted = _p.get('kind', "EntityDelta")
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'schema': 'entity.snapshot', 'version': '1.0.0', 'frames': [], 'written': 0, 'skipped': 0}
        if wanted is not None and event.get('kind') != wanted: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        frames = list(state.get('frames', [])); frames.append(json.dumps(event.get('payload') or {}, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8').decode('utf-8'))
        state['frames'] = frames; state['written'] = int(state.get('written', 0)) + 1; return state, []
    return fn
# hash: sha256:04fb998964683be3bd64e1e8dfc88ac0e74250730d1fa140407f9da2c7b7f30d
