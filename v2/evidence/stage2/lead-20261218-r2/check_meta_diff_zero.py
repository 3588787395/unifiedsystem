"""证据：生成 14 体全过程不改写 v2/meta/*。"""
import hashlib, json, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from v2 import pipeline
from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.runtime.spawn import spawn
META = ROOT / "v2" / "meta"
def hashes():
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(META.glob("*.py"))}
before = hashes()
config = load_config(ROOT / "v2" / "config")
runtime = spawn(clock=lambda: 0.0)
defs = {b["id"]: assemble(b, runtime["meta"].resolver) for b in config["bodies"]}
with tempfile.TemporaryDirectory() as td:
    generated = pipeline.generate(config, defs, Path(td), meta=runtime["meta"])
after = hashes()
diff = [k for k in sorted(set(before)|set(after)) if before.get(k) != after.get(k)]
print(json.dumps({"meta_files": len(before), "generated_bodies": len(generated), "diff": diff}, ensure_ascii=False))
print("META_DIFF_0" if not diff else "META_DIFF_NONZERO")
