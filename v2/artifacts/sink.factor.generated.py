# GENERATED - DO NOT EDIT
# body: sink.factor@1.0.0
# source: bodies/sink.factor/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.sink.factor_file
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.sink.factor_file"
BEHAVIOR = "factor_sink"

def build(params=None):
    _p = dict(params or {})
    from pathlib import Path
    import json as _json
    raw = Path(str(_p.get('path', "v2/artifacts/factor_ma20.jsonl")))
    if not raw.is_absolute():
        root = next((p for p in Path(__file__).resolve().parents if (p / 'v2/config').is_dir()), Path.cwd()); raw = root / raw
    raw.parent.mkdir(parents=True, exist_ok=True); raw.write_text('', encoding='utf-8')
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'written': 0, 'last': None}
        if event.get('kind') != "FactorEvent": return state, []
        payload = event.get('payload', {}) or {}; raw.open('a', encoding='utf-8').write(_json.dumps(payload, sort_keys=True, separators=(',', ':')) + '\n')
        state['written'] = int(state.get('written', 0)) + 1; state['last'] = payload; return state, []
    return fn
# hash: sha256:1b972a7371dc29aff51bde5d74a109ac5e72624a69033de383d7d88e0d645a2b
