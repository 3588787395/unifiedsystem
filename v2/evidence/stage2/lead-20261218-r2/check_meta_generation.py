"""证据：meta.self 运行时生成产物字节 + pipeline 仅落盘。"""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.runtime.spawn import spawn

pipeline_src = (ROOT / "v2" / "pipeline.py").read_text(encoding="utf-8")
print("pipeline_has_generator_literal =", "generator: meta.self" in pipeline_src)
print("pipeline_has_HEADER_CONST =", 'HEADER = "GENERATED - DO NOT EDIT"' in pipeline_src)
meta_src = (ROOT / "v2" / "meta" / "meta_body.py").read_text(encoding="utf-8")
print("meta_body_has_render_artifact =", "def render_artifact" in meta_src)
print("meta_body_generator_from_self =", 'f"// generator: {self.id} v{self.version}"' in meta_src)
config = load_config(ROOT / "v2" / "config")
runtime = spawn(clock=lambda: 0.0)
meta = runtime["meta"]
state, out = meta.fn(None, {"kind": "ConfigChange", "payload": config, "seq": 1, "ts": 0.0}, runtime["engine"])
event = next(x for x in out if x["kind"] == "BodiesGenerated")
rows = event["payload"]["generated"]
ok = 0
for row in rows:
    disk = (ROOT / "v2" / "artifacts" / f"{row['id']}.generated.txt").read_text(encoding="utf-8")
    h = hashlib.sha256(row["artifact"].encode("utf-8")).hexdigest()
    good = disk == row["artifact"] + f"hash: sha256:{h}\n" and row["hash"] == h and {"definition", "children", "source"} <= set(row)
    ok += good
    print(f"{'OK ' if good else 'BAD'} {row['id']}: hash={row['hash'][:16]} keys={sorted(row)}")
print(f"meta_generated_artifact_bytes {ok}/{len(rows)}")
print("META_SELF_GENERATES_ARTIFACTS" if ok == len(rows) and len(rows) == 14 else "META_SELF_GENERATION_FAIL")
