# GENERATED - DO NOT EDIT
# body: sink.factor@1.0.0
# source: bodies/sink.factor/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.sink.factor_file
FN_REF = "sdk.sink.factor_file"
BEHAVIOR = "factor_sink"

def build(params=None):
    _p = dict(params or {})
    from pathlib import Path
    import json
    raw = Path(str(_p.get('path', "v2/artifacts/factor_ma20.jsonl")))
    if not raw.is_absolute():
        root = next((p for p in Path(__file__).resolve().parents if (p / 'v2/config').is_dir()), Path.cwd()); raw = root / raw
    raw.parent.mkdir(parents=True, exist_ok=True); raw.write_text('', encoding='utf-8')
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'written': 0, 'last': None}
        if event.get('kind') != 'FactorEvent': return state, []
        payload = event.get('payload', {}) or {}; raw.open('a', encoding='utf-8').write(json.dumps(payload, sort_keys=True, separators=(',', ':')) + '\n')
        state['written'] = int(state.get('written', 0)) + 1; state['last'] = payload; return state, []
    return fn
# hash: sha256:16f0f6e78db8081d820941b5c0ed9a7f476952fd053c0c5c25ff88608ea88abb
