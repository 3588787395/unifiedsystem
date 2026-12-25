# GENERATED - DO NOT EDIT
# body: test.runner@1.0.0
# source: bodies/test.runner/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.test.runner
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.test.runner"
BEHAVIOR = "test_runner"

def build(params=None):
    _p = dict(params or {})
    def fresh(): return {'requests': 0, 'passed': 0, 'failed': 0, 'last_all_ok': None, 'results': []}
    def eval_check(c, payload):
        if c.get('template_check'):
            try:
                from v2.seal.viz_template_check import check_visual_templates
                r = check_visual_templates(payload.get('templates'), str(c.get('category') or 'default'), c.get('params'))
                return {'name': str(c.get('name', '')), 'ok': bool(r['ok']), 'errors': r.get('errors') or [], 'template': r.get('template')}
            except Exception as exc:
                return {'name': str(c.get('name', '')), 'ok': False, 'errors': [{'code': 'EXC', 'detail': str(exc)}]}
        return {'name': str(c.get('name', '')), 'ok': bool(c.get('ok'))}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict) or 'requests' not in state: state = fresh()
        if event.get('kind') != "TestRequest": state['results'] = list(state.get('results', [])); return state, []
        payload = event.get('payload') or {}; checks = list(payload.get('checks') or [])
        results = [eval_check(c, payload) for c in checks]
        passed = sum(1 for r in results if r['ok']); failed = len(results) - passed; all_ok = failed == 0 and len(results) > 0
        state['requests'] = int(state.get('requests', 0)) + 1; state['passed'] = int(state.get('passed', 0)) + passed; state['failed'] = int(state.get('failed', 0)) + failed; state['last_all_ok'] = all_ok; state['results'] = results[-32:]
        return state, [{'stream': "test.results", 'kind': "TestResultEvent", 'payload': {'test_id': str(payload.get('test_id', 'test')), 'all_ok': all_ok, 'total': len(results), 'passed': passed, 'failed': failed, 'results': results, 'body_id': getattr(body, 'id', '')}}]
    return fn
# hash: sha256:19c44ac5ad96229e63cac6f467af24d613eb422658e0d399f23e3701bd69fe76
