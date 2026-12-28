# GENERATED - DO NOT EDIT
# body: term.display@1.0.0
# source: bodies/term.display/body.yaml
# generator: meta.self v1.0.0
# fnRef: terminal.display
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
VIEW_SCHEMA = "{\"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"title\": true}"
FN_REF = "terminal.display"
RESIDENT_KERNEL = True

def build(params=None):
    def fn(body, event, engine):
        raise RuntimeError('常驻内核由运行期绑定，不经生成业务算子执行')
    return fn
# hash: sha256:8fe06aa548c0bcac02a9ea2e17fdc88b5795cb9d10e82ac7cd38ae3c8906ac5e
