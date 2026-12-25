# GENERATED - DO NOT EDIT
# body: workbench.registry@1.0.0
# source: bodies/workbench.registry/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.workbench.registry
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.workbench.registry"
BEHAVIOR = "workbench_registry"

def build(params=None):
    _p = dict(params or {})
    def fresh(): return {'queries': 0, 'last_result': {}}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict) or 'queries' not in state: state = fresh()
        if event.get('kind') != "RegistryCommand": return state, []
        wb = getattr(body, 'workbench', None)
        if wb is None: return state, []
        query = str((event.get('payload') or {}).get('query') or 'snapshot')
        result = wb._registry_event_query(query)
        state = {'queries': int(state.get('queries', 0)) + 1, 'last_result': result}
        return state, [{'stream': "registry.results", 'kind': "RegistryResult", 'payload': result}]
    return fn
# hash: sha256:5da5b8611030f5690208fcd9714ea1a3620ed947ea7accc6f1c823b58f7794ea
