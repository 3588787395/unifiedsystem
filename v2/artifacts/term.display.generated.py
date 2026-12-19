# GENERATED - DO NOT EDIT
# body: term.display@1.0.0
# source: bodies/term.display/body.yaml
# generator: meta.self v1.0.0
# fnRef: terminal.display
FN_REF = "terminal.display"
RESIDENT_KERNEL = True

def build(params=None):
    def fn(body, event, engine):
        raise RuntimeError('常驻内核由运行期绑定，不经生成业务算子执行')
    return fn
# hash: sha256:5b5bd24754fa95d8d9a48c218b6e0f123ac8e822c7344aae9c24904edbcf1237
