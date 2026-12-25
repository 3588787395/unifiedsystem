# GENERATED - DO NOT EDIT
# body: materializer.record@1.0.0
# source: bodies/materializer.record/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.recorder.snapshots
COMPILED_MODULES = "['control', 'persist', 'produce', 'snapshot', 'subscribe', 'timer']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.recorder.snapshots"
BEHAVIOR = "recorder"

def build(params=None):
    _p = dict(params or {})
    import json as _json
    wanted = _p.get('kind', "EntitySnapshot")
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'schema': 'entity.snapshot', 'version': '1.0.0', 'frames': [], 'written': 0, 'skipped': 0}
        if wanted is not None and event.get('kind') != wanted: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        frames = list(state.get('frames', [])); frames.append(_json.dumps(event.get('payload') or {}, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8').decode('utf-8'))
        state['frames'] = frames; state['written'] = int(state.get('written', 0)) + 1; return state, []
    return fn
# hash: sha256:1ef4be32627f7c500a5e0c1fa73a10e4c213eeec11a9e03a00a1424d6685ea1f
