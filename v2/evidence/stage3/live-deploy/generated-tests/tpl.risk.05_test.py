# GENERATED - DO NOT EDIT
# body: tpl.risk.05@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.risk.05
FN_REF = "sdk.tpl.risk.05"
BEHAVIOR = "factor_sink"

def build(params=None):
    _p = dict(params or {})
    from pathlib import Path
    import json
    raw = Path(str(_p.get('path', "/tmp/s3-synth-deterministic/sink.jsonl")))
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
# hash: sha256:a655dfab5df90b7a13c25e13249c2e4ced5b5922005c7cd894b07ccd0b57a846
