# GENERATED - DO NOT EDIT
# body: meta.self@1.0.0
# source: bodies/meta.self/body.yaml
# generator: meta.self v1.0.0
# fnRef: meta.generator
FN_REF = "meta.generator"

def build(params=None):
    from v2.resources.operators import factory
    return factory("meta.generator", dict(params or {}))
# hash: sha256:dd834c96ed55742b541d603572a6871fd9e1603cc3d002b6b5492384e50909d7
