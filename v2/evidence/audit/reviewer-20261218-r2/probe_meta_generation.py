"""reviewer 独立探针（只读，不写盘）：
1) 改内存中 MetaBody 实例的 id/version，产物 generator 头行随之变化；
2) 生成前后 v2/meta/*.py 磁盘 sha256 不变；
3) ConfigChange 事件产出的 14 体 artifact 字节 == 磁盘产物字节。
"""
import hashlib, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from v2.meta.assemble import assemble
from v2.meta.config_loader import load_config
from v2.meta.meta_body import MetaBody
from v2.runtime.spawn import spawn

META = ROOT / "v2" / "meta"
def hashes():
    return {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(META.glob("*.py"))}

before = hashes()
config = load_config(ROOT / "v2" / "config")
runtime = spawn(clock=lambda: 0.0)
meta = runtime["meta"]

# 探针 A：改内存实例 version，不碰磁盘
meta.version = "9.9.9-probe"
body = next(b for b in config["bodies"] if b["id"] == "materializer")
defn = assemble(body, meta.resolver)
out = meta.render_artifact(body, defn)
header_line = out["source"].splitlines()[3]
print("probeA_generator_header_after_inmem_version_change =", header_line)
assert "v9.9.9-probe" in header_line, "头行未随实例 version 变化"
meta.version = "1.0.0"

# 探针 B：ConfigChange 事件 -> BodiesGenerated，逐字节比对磁盘
state, ev = meta.fn(None, {"kind": "ConfigChange", "payload": config, "seq": 1, "ts": 0.0}, runtime["engine"])
event = next(x for x in ev if x["kind"] == "BodiesGenerated")
rows = event["payload"]["generated"]
ok = 0
for row in rows:
    disk = (ROOT / "v2" / "artifacts" / f"{row['id']}.generated.txt").read_text(encoding="utf-8")
    h = hashlib.sha256(row["artifact"].encode("utf-8")).hexdigest()
    good = disk == row["artifact"] + f"hash: sha256:{h}\n" and row["hash"] == h
    ok += good
print(f"probeB_configchange_artifact_bytes {ok}/{len(rows)}")

after = hashes()
diff = [k for k in sorted(set(before) | set(after)) if before.get(k) != after.get(k)]
print("probeC_meta_disk_files_changed =", diff)
print("REVIEWER_PROBE_OK" if ok == len(rows) == 14 and not diff else "REVIEWER_PROBE_FAIL")
