"""Read-only: B/C 组合能否让 verify() 转绿（路径可达性）。

不改任何文件；approved/approvers/pending 全部为进程内 monkeypatch，跑完即弃。
每张单的 changed_files 与 sha256_after 取**真实单内容**，只把 status 改成 approved、
approvers 填两个仅存于内存的占位名（不落盘、不构成审批记录）。
"""
import importlib.util
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V2 = ROOT / "v2"

spec = importlib.util.spec_from_file_location("lockmod2", V2 / "tools" / "lock.py")
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)  # type: ignore[union-attr]

DEC = V2 / "locks" / "decisions"
NAMES = {
    "A": "DECISION-A-form-bit-order.json",
    "B": "DECISION-B-ui-forced-visualization.json",
    "C": "DECISION-C-module-switch-syncviz.json",
}
RAW = {k: json.loads((DEC / v).read_text(encoding="utf-8")) for k, v in NAMES.items()}
CUR = lock.scan()


def disk_hash(rel):
    return next((CUR[g].get(rel) for g in CUR if rel in CUR[g]), None)


def as_approved(d):
    d = json.loads(json.dumps(d))  # 深拷贝，绝不落盘
    d["status"] = "approved"
    d["approvers"] = ["__probe_h1__", "__probe_h2__"]
    return d


print(f"# r26-bc-reachability  time={datetime.now().astimezone().isoformat(timespec='seconds')}")
print(f"scan() 覆盖 {len({r for g in CUR for r in CUR[g]})} 个文件、{len(CUR)} 组\n")

orig = (lock._decisions, lock._load_pending, lock.check_lock_delta, lock.diff_against_lock)


def run(approve_keys, isolate_mismatch=False):
    """isolate_mismatch=True 时把现存 8 个 MISMATCH 屏蔽掉，只检验 R13/R17/R20 路径。"""
    decs = [as_approved(RAW[k]) for k in approve_keys]
    lock._decisions = lambda: decs
    lock._load_pending = lambda: []
    lock.check_lock_delta = lambda approved: []
    if isolate_mismatch:
        lock.diff_against_lock = lambda current=None: {}
    else:
        lock.diff_against_lock = orig[3]
    try:
        return lock.verify()
    finally:
        lock._decisions, lock._load_pending, lock.check_lock_delta, lock.diff_against_lock = orig


scenarios = [("(无)", []), ("只批 A", ["A"]), ("只批 B", ["B"]), ("只批 C", ["C"]), ("批 B+C", ["B", "C"]), ("批 A+B+C", ["A", "B", "C"])]

print("== 1. 不隔离现状（含现存 8 个 MISMATCH）==")
for label, keys in scenarios:
    code, problems = run(keys)
    print(f"{label:10s} exit={code}  problems={len(problems)}")
    for p in problems[:6]:
        print(f"      {p}")
    if len(problems) > 6:
        print(f"      ... 另有 {len(problems) - 6} 条")

print("\n== 2. 隔离掉现存 MISMATCH（模拟「8 个文件已修好」之后的路径）==")
for label, keys in scenarios:
    code, problems = run(keys, isolate_mismatch=True)
    print(f"{label:10s} exit={code}  problems={len(problems)}")
    for p in problems[:12]:
        print(f"      {p}")
    if len(problems) > 12:
        print(f"      ... 另有 {len(problems) - 12} 条")

print("\n== 3. 逐条：每张单里「七组外」与「哈希不符」各自多少 ==")
for k in ("A", "B", "C"):
    d = RAW[k]
    files = sorted(lock.decision_files(d))
    out = [f for f in files if disk_hash(f) is None]
    mism = [f for f in files if disk_hash(f) is not None and lock._declared_hash(d, f) != disk_hash(f)]
    print(f"DECISION-{k}: changed_files={len(files)} 七组外={len(out)} 组内哈希不符={len(mism)}")
    for f in out:
        print(f"    OUT   {f}")
    for f in mism:
        print(f"    MISMT {f}  declared={str(lock._declared_hash(d, f))[:12]} disk={disk_hash(f)[:12]}")

print("\n== 4. B 与 C 的重叠文件：B 声明值是否为 C 改动前旧值 ==")
bf, cf = lock.decision_files(RAW["B"]), lock.decision_files(RAW["C"])
for f in sorted(bf & cf):
    db, dc, disk = lock._declared_hash(RAW["B"], f), lock._declared_hash(RAW["C"], f), disk_hash(f)
    print(f"   {f:38s} B={str(db)[:12]} C={str(dc)[:12]} disk={str(disk)[:12]}  B==C:{db == dc}  C==disk:{dc == disk}")
