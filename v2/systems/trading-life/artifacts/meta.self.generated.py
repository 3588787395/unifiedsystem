# GENERATED - DO NOT EDIT
# body: meta.self@1.0.0
# source: bodies/meta.self/body.yaml
# generator: meta.self v1.0.0
# fnRef: meta.generator
COMPILED_MODULES = "['children', 'control', 'migration', 'observe', 'persist', 'produce', 'snapshot', 'subscribe', 'timer', 'ui', 'view']"
UI_DESCRIPTOR = "{\"children\": {\"field\": \"children\"}, \"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true, \"画布\": {\"coordinate\": \"world\", \"layers\": [\"背景\", \"连线\", \"卡片\", \"浮层\"], \"primitives\": [\"矩形\", \"圆角矩形\", \"圆\", \"线段\", \"贝塞尔曲线\", \"文字\", \"进度条\", \"颜色\"], \"size\": \"infinite\"}, \"连线\": {\"particles\": true, \"shape\": \"贝塞尔曲线\"}}"
VIEW_SCHEMA = "{\"children\": {\"field\": \"children\"}, \"fn\": true, \"in_port\": {\"field\": \"subscribe\"}, \"out_port\": {\"field\": \"produce\"}, \"role\": true, \"state\": {\"field\": \"state\"}, \"timer\": {\"field\": \"timer\"}, \"title\": true, \"画布\": {\"coordinate\": \"world\", \"layers\": [\"背景\", \"连线\", \"卡片\", \"浮层\"], \"primitives\": [\"矩形\", \"圆角矩形\", \"圆\", \"线段\", \"贝塞尔曲线\", \"文字\", \"进度条\", \"颜色\"], \"size\": \"infinite\"}, \"连线\": {\"particles\": true, \"shape\": \"贝塞尔曲线\"}}"
FN_REF = "meta.generator"
RESIDENT_KERNEL = True

def build(params=None):
    def fn(body, event, engine):
        raise RuntimeError('常驻内核由运行期绑定，不经生成业务算子执行')
    return fn
# hash: sha256:3455cfacc01da49ee026b15c7418930f04bdc472e7fea347b7e899eebce255f4
