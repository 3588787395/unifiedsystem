"""reviewer 只读核对：审批单 H/A 的哈希一一对应、磁盘一致性、覆盖性。不写锁、不改单。"""
import hashlib, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
DEC = ROOT / "v2/locks/decisions"

def sha(rel: str) -> str | None:
    p = ROOT / "v2" / rel
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None

def norm(raw: str) -> str:
    t = str(raw).strip().replace("\\", "/")
    for marker in (" (", "（"):
        if marker in t:
            t = t.split(marker, 1)[0].strip()
    while t.startswith("./"):
        t = t[2:]
    if t.startswith("v2/"):
        t = t[3:]
    return t

def load(name):
    return json.loads((DEC / name).read_text(encoding="utf-8"))

def check_decision(d, label):
    print(f"===== {label} ({d['id']}) =====")
    cf = [norm(x) for x in d.get("changed_files") or []]
    af = {norm(k): v for k, v in (d.get("sha256_after") or {}).items()}
    cf_set, af_set = set(cf), set(af)
    print(f"changed_files={len(cf)}  sha256_after={len(af)}")
    print("  文件在 changed_files 但缺 after 哈希:", sorted(cf_set - af_set))
    print("  after 哈希键但不在 changed_files:", sorted(af_set - cf_set))
    mism, missing, ok = [], [], 0
    for rel in sorted(cf_set):
        disk = sha(rel)
        decl = af.get(rel)
        if disk is None:
            missing.append(rel)
            continue
        if decl is None:
            mism.append((rel, "no-declared", disk[:12]))
        elif decl != disk:
            mism.append((rel, decl[:12], disk[:12]))
        else:
            ok += 1
    print(f"  磁盘哈希一致: {ok}")
    print(f"  磁盘缺失: {missing}")
    print(f"  哈希不一致: {mism}")
    return cf_set, af, mism, missing

H = load("DECISION-H-stage2-current-consolidated.json")
A = load("DECISION-A-form-bit-order.json")
h_cf, h_af, h_mism, h_missing = check_decision(H, "H 合并单")
a_cf, a_af, a_mism, a_missing = check_decision(A, "A 单")

# A 单 protocol.py 磁盘核对
print("\n===== A 单 core/protocol.py 专项 =====")
disk = sha("core/protocol.py")
print("  磁盘:", disk)
print("  A 声明:", A["sha256_after"].get("v2/core/protocol.py") or A["sha256_after"].get("core/protocol.py"))
print("  一致:", disk == (A["sha256_after"].get("v2/core/protocol.py") or A["sha256_after"].get("core/protocol.py")))

# 覆盖性：当前 git 工作树变更（相对 v2/）
print("\n===== 当前工作树变更覆盖性 =====")
gs = subprocess.run(["git", "status", "--short"], capture_output=True, text=True, cwd=ROOT).stdout
wt = set()
for line in gs.splitlines():
    p = line[3:].strip()
    if " -> " in p:
        p = p.split(" -> ")[1]
    wt.add(norm(p))
frozen_prefixes = ("engine/", "core/", "meta/", "seal/formation.py", "seal/body_form.py", "tests/stub.py", "terminal/")
def is_frozen(rel):
    return any(rel == x or rel.startswith(x.rstrip("/") + "/") for x in frozen_prefixes)
wt_frozen = {r for r in wt if is_frozen(r)}
wt_nonfrozen = {r for r in wt if not is_frozen(r)}
print(f"  工作树变更总数(相对 v2/): {len(wt)}  其中冻结组: {len(wt_frozen)}  非冻结组: {len(wt_nonfrozen)}")
covered = h_cf | a_cf
print("  冻结组变更:", sorted(wt_frozen))
print("  冻结组未被 A∪H 授权:", sorted(wt_frozen - covered))
print("  非冻结组变更未被 A∪H 授权(seal 不强制):", sorted(wt_nonfrozen - covered))

# H 单内列出的 engine/timer.py 与 core/protocol.py 磁盘核对（是否 stale）
print("\n===== H 单内 engine/core 条目磁盘核对 =====")
for rel in ("engine/timer.py", "core/protocol.py"):
    disk = sha(rel)
    decl = h_af.get(rel)
    print(f"  {rel}: 磁盘={disk[:12] if disk else None} H声明={str(decl)[:12] if decl else None} 一致={disk == decl}")
