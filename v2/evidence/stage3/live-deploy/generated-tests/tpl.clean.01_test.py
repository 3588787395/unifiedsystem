# GENERATED - DO NOT EDIT
# body: tpl.clean.01@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.clean.01
FN_REF = "sdk.tpl.clean.01"
BEHAVIOR = "recorder"

def build(params=None):
    _p = dict(params or {})
    import json
    wanted = _p.get('kind', "EntitySnapshot")
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'schema': 'entity.snapshot', 'version': '1.0.0', 'frames': [], 'written': 0, 'skipped': 0}
        if wanted is not None and event.get('kind') != wanted: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        frames = list(state.get('frames', [])); frames.append(json.dumps(event.get('payload') or {}, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8').decode('utf-8'))
        state['frames'] = frames; state['written'] = int(state.get('written', 0)) + 1; return state, []
    return fn
# hash: sha256:3bff620df44805fa4f1105277b73ff21d45102ef719f973eecfb2eb7e12b94ac
