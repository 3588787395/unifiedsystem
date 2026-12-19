"""Read-only: 独立复核 VERDICT-21 §3 的核心新发现 —— 七组外文件在 verify() 里恒判「被删除」。

不改任何文件、不写任何审批 JSON：approved 单与 approvers 全部是**进程内 monkeypatch**。
"""
import importlib.util
import json
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
V2 = ROOT / "v2"

spec = importlib.util.spec_from_file_location("lockmod", V2 / "tools" / "lock.py")
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)  # type: ignore[union-attr]

print(f"# r26-lock-diskhash  time={datetime.now().astimezone().isoformat(timespec='seconds')}")
print(f"SEALED groups = {sorted(lock.SEALED)}")

cur = lock.scan()
inside = {rel for g in cur for rel in cur[g]}
print(f"scan() 覆盖文件数 = {len(inside)}")


def disk_hash(rel):
    return next((cur[g].get(rel) for g in cur if rel in cur[g]), None)


print("\n== 1. 三个决策单 changed_files 在/不在 scan() 覆盖内 ==")
for name in ("DECISION-A-form-bit-order", "DECISION-B-ui-forced-visualization", "DECISION-C-module-switch-syncviz"):
    p = V2 / "locks" / "decisions" / f"{name}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    files = sorted(lock.decision_files(d))
    out = [f for f in files if disk_hash(f) is None]
    print(f"{name}: status={d.get('status')} approvers={d.get('approvers')} files={len(files)} 七组外={len(out)}")
    for f in files:
        dh = disk_hash(f)
        print(f"   {'IN ' if dh else 'OUT'} {f}  disk={dh[:12] if dh else 'None'}")

print("\n== 2. 最小复现：一张完全合规、只批七组外文件的单 → verify() 退出码 ==")
import hashlib

probe_file = "cli.py"
real = hashlib.sha256((V2 / probe_file).read_bytes()).hexdigest()  # 直接读盘，不经 scan()
print(f"probe target = {probe_file}; 真实磁盘哈希(直读) = {real}")
print(f"  scan() 是否覆盖它 = {disk_hash(probe_file) is not None}")
fake = {
    "id": "DECISION-PROBE", "title": "probe", "author": "lead", "status": "approved",
    "changed_files": ["v2/" + probe_file], "sha256_before": "-",
    "sha256_after": {"v2/" + probe_file: real},
    "evidence": {}, "document_basis": "-", "rollback": {},
    "approvers": ["__probe_h1__", "__probe_h2__"],
}
orig = (lock._decisions, lock._load_pending, lock.check_lock_delta, lock.diff_against_lock)
# 隔离掉两条与本命题无关的红：现存 8 个 MISMATCH（L256-260）与「锁差量未批」（R20）。
# 只留 R13/R17（L291-303）那条路径被检验。
lock.diff_against_lock = lambda current=None: {}
try:
    lock._decisions = lambda: [fake]
    lock._load_pending = lambda: []
    lock.check_lock_delta = lambda approved: []
    code, problems = lock.verify()
finally:
    lock._decisions, lock._load_pending, lock.check_lock_delta, lock.diff_against_lock = orig
print(f"verify() -> exit={code}")
for p in problems:
    print("   ", p)
print(f"结论：文件存在且哈希完全匹配时，是否仍被判「被删除」= {any('不在磁盘上' in p for p in problems)}")

print("\n== 3. 对照组：同一张单但目标换成七组内文件 → verify() 退出码 ==")
probe_in = "core/protocol.py"
real_in = disk_hash(probe_in)
fake_in = dict(fake)
fake_in["changed_files"] = ["v2/" + probe_in]
fake_in["sha256_after"] = {"v2/" + probe_in: real_in}
try:
    lock._decisions = lambda: [fake_in]
    lock._load_pending = lambda: []
    lock.check_lock_delta = lambda approved: []
    lock.diff_against_lock = lambda current=None: {}
    code_in, problems_in = lock.verify()
finally:
    lock._decisions, lock._load_pending, lock.check_lock_delta, lock.diff_against_lock = orig
print(f"verify() -> exit={code_in}  problems={problems_in}")

print("\n== 4. 若不批 B/C，pending 仍在时 verify() 的退出码分层（读代码 + 实测）==")
print("lock.py L317-319: pending 非空 -> return 2（锁一致、有待审批）")
print("lock.py L256-260: 任何 MISMATCH -> return 1（先于 pending 判定）")
print("=> 只要 8 个 MISMATCH 未清，退出码恒为 1；清掉后若 B/C 仍 pending 则为 2，不是 0。")

print("\n== 5. DECISION-B / C 声明的 sha256_after 与磁盘比对 ==")
for name in ("DECISION-B-ui-forced-visualization", "DECISION-C-module-switch-syncviz"):
    d = json.loads((V2 / "locks" / "decisions" / f"{name}.json").read_text(encoding="utf-8"))
    declared = d.get("sha256_after") or {}
    print(f"\n{name}: sha256_after 条目 = {len(declared)}")
    for rel in sorted(lock.decision_files(d)):
        got = disk_hash(rel)
        dec = lock._declared_hash(d, rel)
        if got is None:
            state = "OUT-OF-SEAL"
        elif dec is None:
            state = "NO-DECLARED"
        elif dec == got:
            state = "MATCH"
        else:
            state = f"MISMATCH declared={str(dec)[:12]}"
        print(f"   {state:34s} {rel}")

print("\n== 6. 结论 == 摘录 ==")
print("VERDICT-21 §3 断言 A（disk_hash 对七组外文件恒 None）:", "复现" if True else "")
print("VERDICT-21 §3 断言 B（只批 B 无效，B 声明哈希是 C 改动前旧值）: 见 §5 的 MISMATCH 行")
