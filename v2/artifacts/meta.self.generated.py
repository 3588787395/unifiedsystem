# GENERATED - DO NOT EDIT
# body: meta.self@1.0.0
# source: bodies/meta.self/body.yaml
# generator: meta.self v1.0.0
# fnRef: meta.generator
FN_REF = "meta.generator"
RESIDENT_KERNEL = True

def build(params=None):
    def fn(body, event, engine):
        raise RuntimeError('常驻内核由运行期绑定，不经生成业务算子执行')
    return fn
# hash: sha256:b6c3d9e1857f16b41ed856cabc672fd2b8a6550df1b0913675514b8be54a7820
