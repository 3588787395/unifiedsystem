# GENERATED - DO NOT EDIT
# body: exec.order@1.0.0
# source: bodies/exec.order/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.exec.order
FN_REF = "sdk.exec.order"
BEHAVIOR = "exec_order"

def build(params=None):
    _p = dict(params or {})
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict): state = {'orders': 0, 'skipped': 0, 'position': 0.0}
        if event.get('kind') != "SignalEvent": state['skipped'] = int(state.get('skipped', 0)) + 1; return state, []
        payload = event.get('payload') or {}; value = float(payload.get('value', 0.0)); side = -1 if bool(payload.get('loop')) else 1; qty = round(value * side * 10.0, 6)
        if qty == 0.0: return state, []
        seq = int(state.get('orders', 0)); state['orders'] = seq + 1; state['position'] = round(float(state.get('position', 0.0)) + qty, 6)
        return state, [{'stream': "exec.order", 'kind': "OrderEvent", 'payload': {'order_id': 'ord-' + str(seq), 'signal_id': payload.get('signal_id'), 'phase': '执行', 'side': 'buy' if qty > 0 else 'sell', 'qty': qty, 'position': state['position'], 'loop': bool(payload.get('loop'))}}]
    return fn
# hash: sha256:74bf472b149701125e4deac2cf86efa7f6cf47fdd38f75feb824cb13121575f9
