# GENERATED - DO NOT EDIT
# body: dashboard_view@1.0.0
# source: bodies/dashboard_view/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.dashboard.view
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.dashboard.view"
BEHAVIOR = "dashboard_view"

def build(params=None):
    _p = dict(params or {})
    window = max(1, int(_p.get('ma_window', 20))); cap = max(1, int(_p.get('capacity', 4)))
    pads_order = ('ma20', 'pool', 'entity', 'signal', 'perf', 'feedback', 'order')
    pad_map = {'FactorEvent': 'ma20', 'PoolEvent': 'pool', 'EntitySnapshot': 'entity', 'SignalEvent': 'signal', 'OrderEvent': 'order', 'PerformanceEvent': 'perf', 'FeedbackEvent': 'feedback'}
    import json as _json
    pad_sources = {'ma20': 'factor_calc', 'pool': 'signal_pool', 'entity': 'materializer', 'signal': 'src.signal', 'perf': 'factor.perf', 'feedback': 'delay_feedback', 'order': 'exec.order'}
    pool_pad = 'pool'
    def fresh(): return {'ledger': {}, 'frames': 0, 'seen': 0, 'skipped': 0, 'pads': {n: {'seen': 0, 'source': pad_sources.get(n, ''), 'payload': None} for n in pads_order}, 'last_frame': None}
    def read(body):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): return fresh()
        f = fresh()
        for k, v in f.items(): state.setdefault(k, v)
        pads = state.get('pads')
        if not isinstance(pads, dict): state['pads'] = f['pads']
        else:
            for name, cell in f['pads'].items(): pads.setdefault(name, dict(cell))
        if not isinstance(state.get('ledger'), dict): state['ledger'] = {}
        return state
    def fn(body, event, engine):
        state = read(body); kind = event.get('kind'); stream_name = str(event.get('stream') or ''); payload = event.get('payload') or {}
        source = str(event.get('subject') or event.get('producer') or event.get('from') or '')
        if not source and isinstance(payload, dict): source = str(payload.get('body_id') or payload.get('body') or '')
        stream_sources = {'factor.ma20': 'factor_calc', 'pool.signals.drain': 'signal_pool', 'entity.snapshots': 'materializer', 'factor.signal': 'src.signal', 'exec.order': 'exec.order', 'factor.perf': 'factor.perf', 'feedback.signal': 'delay_feedback'}
        if not source: source = stream_sources.get(stream_name, '')
        allowed = {}
        for item in ((getattr(body, 'definition', {}) or {}).get('subscribe', {}) or {}).get('streams') or []:
            fk = (item.get('filter') or {}).get('kind')
            if fk: allowed[str(fk)] = str(item.get('stream') or '')
        pad = pad_map.get(kind)
        if pad is not None and stream_name and stream_name != allowed.get(kind): pad = None
        if pad is None: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        state['seen'] = int(state.get('seen', 0)) + 1; cell = {'seen': int(state['pads'][pad]['seen']) + 1, 'source': source, 'payload': payload}; state['pads'][pad] = cell
        ledger = dict(state['ledger']); key = stream_name or allowed.get(kind) or ('<unknown:' + str(kind) + '>'); entry = dict(ledger.get(key) or {'count': 0, 'last': ''}); entry['count'] = int(entry['count']) + 1; entry['last'] = _json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False); ledger[key] = entry; state['ledger'] = ledger
        if pool_pad and pad == pool_pad and isinstance(payload.get('items'), list):
            items = list(payload['items']); panel = {'size': len(items), 'capacity': cap, 'keys': [i['key'] for i in items], 'stages': [i['stage'] for i in items]}; cell['payload'] = {**payload, 'panel': panel}; state['pads'][pad] = cell
        state['frames'] = int(state.get('frames', 0)) + 1; frame_payload = {'op': 'dashboard', 'frame': int(state['frames']), 'pads': {k: dict(v) for k, v in state['pads'].items()}}; state['last_frame'] = frame_payload
        return state, [{'stream': "dashboard.frames", 'kind': "RenderFrame", 'payload': frame_payload}]
    return fn
# hash: sha256:e528c0c9a44db98efaff386a39c9f7cabe3a6331a9ef73390436c74fdfd9d511
