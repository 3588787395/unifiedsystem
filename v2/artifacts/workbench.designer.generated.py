# GENERATED - DO NOT EDIT
# body: workbench.designer@1.0.0
# source: bodies/workbench.designer/body.yaml
# generator: meta.self v1.0.0
# fnRef: sdk.workbench.designer
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
VIEW_SCHEMA = "{\"fn\": \"fn\", \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": \"role\", \"state\": {\"field\": \"state\"}, \"title\": \"title\"}"
FN_REF = "sdk.workbench.designer"
BEHAVIOR = "workbench_designer"

def build(params=None):
    _p = dict(params or {})
    def fresh(): return {'commands': 0, 'last_action': '', 'last_render': {}}
    def fn(body, event, engine):
        state = getattr(body, 'state', None)
        if not isinstance(state, dict) or 'commands' not in state: state = fresh()
        if event.get('kind') != "DesignerCommand": return state, []
        wb = getattr(body, 'workbench', None)
        if wb is None: return state, []
        p = event.get('payload') or {}; action = str(p.get('action') or ''); data = p.get('payload') if isinstance(p.get('payload'), dict) else {}
        from v2.resources.workbench_ops import designer_event_action
        result = designer_event_action(wb, action, data)
        state = {'commands': int(state.get('commands', 0)) + 1, 'last_action': action, 'last_render': result}
        return state, [{'stream': "designer.render.frames", 'kind': "DesignerRenderFrame", 'payload': result}]
    return fn
# hash: sha256:a3d925ad86af0c441e69927fdee6aeac51ca059f15a30b6eba716751b344dd39
