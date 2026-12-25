# GENERATED - DO NOT EDIT
# body: signal_pool@1.0.0
# source: bodies/signal_pool/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.pool.signal
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"children\": {\"field\": \"children\"}, \"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"children\": {\"field\": \"children\"}, \"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": \"title\"}"
FN_REF = "sdk.pool.signal"
BEHAVIOR = "signal_pool"

def build(params=None):
    _p = dict(params or {})
    cap = max(1, int(_p.get('capacity', 4))); life = max(1, int(_p.get('stay', 3))); delay_key = 'pool.command.feed.state'; drain_key = 'pool.drain.state'
    ST = ('候选', '入池', '停留', '到期', '离开'); CAND, POOLED, STAY, EXP, LEFT = ST; EX = 'expired'; PS = 'pool.signals'; PD = 'pool.signals.drain'
    def dblank(): return {'queued': [], 'accepted': 0, 'released': 0}
    def dstep(delay, cmd, tick):
        queued = delay.setdefault('queued', [])
        if len(queued) >= cap: delay['overflow'] = int(delay.get('overflow', 0)) + 1; return
        queued.append({'op': str(cmd.get('op', '')), 'key': str(cmd.get('key', '')), 'score': int(cmd.get('score', 0)), 'due': int(tick) + 1, 'by': str(cmd.get('by', 'command'))}); delay['accepted'] = int(delay.get('accepted', 0)) + 1
    def drelease(delay, tick):
        queued = delay.setdefault('queued', []); due = [d for d in queued if int(d['due']) <= tick]; delay['queued'] = [d for d in queued if int(d['due']) > tick]; delay['released'] = int(delay.get('released', 0)) + len(due); return due
    def blank():
        return {'tick': 0, 'items': [], 'candidates': [], 'pending': [], 'raise_queue': [], 'stage_ct': {s: 0 for s in ST}, 'commands': [], 'events': [], 'settles': 0, 'skipped': 0, 'relayed': 0, 'children': {delay_key: dblank(), drain_key: {'snapshots': 0}}}
    def ev(**payload): return {'stream': PS, 'kind': "PoolEvent", 'payload': payload}
    def snap(pool, t):
        drain = pool['children'][drain_key]; drain['snapshots'] = int(drain.get('snapshots', 0)) + 1; items = pool['items']
        return [{'stream': PD, 'kind': "PoolEvent", 'payload': {'op': 'snapshot', 'tick': t, 'size': len(items), 'capacity': cap, 'keys': [i['key'] for i in items], 'stages': [i['stage'] for i in items]}}]
    def lifecycle(pool):
        out = []; t = int(pool['tick']); candidates = pool['candidates']; items = pool['items']; fresh_upto = int(pool.pop('fresh_upto', len(candidates)))
        while fresh_upto > 0 and len(items) < cap:
            fresh_upto -= 1; raw = candidates.pop(0); born = t + int(raw.get('aging', 0)); item = {'key': str(raw.get('key', '')), 'score': int(raw.get('score', 0)), 'stage': POOLED, 'born': born}; items.append(item); pool['stage_ct'][POOLED] += 1; out.append(ev(op='enter', key=item['key'], score=item['score'], stage=item['stage'], tick=t))
        for item in items:
            if item['stage'] == POOLED and t - int(item['born']) >= 1: item['stage'] = STAY; pool['stage_ct'][STAY] += 1; out.append(ev(op='stay', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born'])))
        leaving = []
        for item in items:
            if item['stage'] != STAY: continue
            if t - int(item['born']) >= life: item['stage'] = EXP; pool['stage_ct'][EXP] += 1; item['leave_reason'] = EX; out.append(ev(op='expire', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born']))); leaving.append(item)
        for item in leaving: item['stage'] = LEFT; pool['stage_ct'][LEFT] += 1; out.append(ev(op='leave', key=item['key'], score=item['score'], stage=item['stage'], tick=t, born=int(item['born']), reason=str(item.get('leave_reason', EX))))
        pool['items'] = [i for i in items if i['stage'] != LEFT]; return out
    def apply_commands(pool, t):
        out = []; pending, pool['pending'] = pool['pending'], []
        for cmd in pending:
            op = str(cmd.get('op', '')); key = str(cmd.get('key', ''))
            if op == 'insert_item': pool['candidates'].append({'key': key, 'score': int(cmd.get('score', 0)), 'lift': bool(cmd.get('lift'))}); pool['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=t, lifted=bool(cmd.get('lift'))))
            elif op == 'reenter_item': pool['candidates'].append({'key': key, 'score': int(cmd.get('score', 0)), 'lift': True, 'aging': int(cmd.get('aging', 0))}); pool['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=t, lifted=True))
            elif op == 'evict_item':
                item = next((i for i in pool['items'] if i['key'] == key), None)
                if item is None: continue
                item['born'] = min(int(item['born']), t - life); out.append(ev(op='evict_request', key=key, stage=str(item['stage']), tick=t, requested_by=str(cmd.get('by', 'command'))))
            elif op == 'raise_pool':
                raised = [dict(i) for i in pool['items']]; pool['items'] = []; pool['raise_queue'].extend({'key': i['key'], 'score': int(i['score'])} for i in raised); out.append(ev(op='raise', tick=t, raised=len(raised)))
        return out
    def settle(pool, t):
        delay = pool['children'][delay_key]; before = len(pool['candidates']); due = drelease(delay, t); pool['pending'].extend({'op': d['op'], 'key': d.get('key', ''), 'score': d.get('score', 0), 'by': d.get('by', '')} for d in due)
        while pool['raise_queue']:
            head = pool['raise_queue'].pop(0); pool['pending'].append({'op': 'reenter_item', 'key': head['key'], 'score': head['score'], 'lift': True, 'aging': 0}); delay['accepted'] = int(delay.get('accepted', 0)) + 1; pool['relayed'] = int(pool.get('relayed', 0)) + 1
        out = apply_commands(pool, t); pool['fresh_upto'] = before; return out
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict) or 'stage_ct' not in state: state = blank()
        kind = event.get('kind'); payload = event.get('payload') or {}; tick = int(state['tick']); out = []
        if kind == "PoolCommand":
            state['commands'].append({'op': str(payload.get('op', '')), 'key': str(payload.get('key', '')), 'settle': bool(payload.get('settle'))})
            if payload.get('settle'): dstep(state['children'][delay_key], {'op': str(payload.get('op', '')), 'key': str(payload.get('key', '')), 'score': int(payload.get('score', 0)), 'by': 'command'}, tick)
            else: state['pending'].append(dict(payload)); out.extend(apply_commands(state, tick))
        elif kind == "TimerEvent":
            if payload.get('body_id') != body.id: state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
            state['tick'] = tick = tick + 1
            if payload.get('kind') == 'settle': state['settles'] = int(state.get('settles', 0)) + 1; out.extend(settle(state, tick))
            else: out.extend(settle(state, tick)); out.extend(lifecycle(state))
        elif kind == "BarEvent":
            key = str(payload.get('symbol', '?')); state['candidates'].append({'key': key, 'score': int(float(payload.get('price', 0.0)) * 100)}); state['stage_ct'][CAND] += 1; out.append(ev(op='candidate', key=key, stage=CAND, tick=tick, lifted=False))
        else: return state, []
        if out: out.extend(snap(state, tick)); state['events'].extend({'op': e['payload'].get('op'), 'key': e['payload'].get('key')} for e in out if e['kind'] == "PoolEvent")
        return state, out
    return fn
# hash: sha256:191fc70547addc9c78656f05896153598569cf2cb9f4c6d51ff918b6bdf1132c
