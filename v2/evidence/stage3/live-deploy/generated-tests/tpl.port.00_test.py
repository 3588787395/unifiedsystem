# GENERATED - DO NOT EDIT
# body: tpl.port.00@1.0.0
# source: 
# generator: meta.self v1.0.0
# fnRef: sdk.tpl.port.00
FN_REF = "sdk.tpl.port.00"
BEHAVIOR = "exec_order"

def build(params=None):
    _p = dict(params or {})
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'orders': 0, 'skipped': 0, 'position': 0.0}
        if event.get('kind') != 'SignalEvent': state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        payload = event.get('payload') or {}; value = float(payload.get('value', 0.0)); side = -1 if bool(payload.get('loop')) else 1; qty = round(value * side * 10.0, 6)
        if qty == 0.0: return state, []
        seq = int(state.get('orders', 0)); state['orders'] = seq + 1; state['position'] = round(float(state.get('position', 0.0)) + qty, 6)
        return state, [{'stream': "result.port.038", 'kind': 'OrderEvent', 'payload': {'order_id': 'ord-' + str(seq), 'signal_id': payload.get('signal_id'), 'phase': '执行', 'side': 'buy' if qty > 0 else 'sell', 'qty': qty, 'position': state['position'], 'loop': bool(payload.get('loop'))}}]
    return fn
# hash: sha256:c8e0088fa74a9b202d821ec3f9ed3b4cb248e709cdbdf193eb5d9f0a5413d599
