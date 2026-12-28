# GENERATED - DO NOT EDIT
# body: tpl.risk.02@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.risk.02
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.tpl.risk.02"
BEHAVIOR = "factor_sink"

def build(params=None):
    _p = dict(params or {})
    from pathlib import Path
    import json as _json
    raw = Path(str(_p.get('path', "/tmp/r114-tmp/s3-synth-deterministic/sink.jsonl")))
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
# hash: sha256:51e8c7a3124541452bed2cd688c39b5c6532461dcd5198077c95034f7d4d0115
