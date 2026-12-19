"""rvpk p16: read-only analysis of the path to a green lock for the 8 MISMATCH files.

Pure read-only: no repository file is written. All 'hypothetical' sections use
in-memory monkeypatches of v2/tools/lock.py functions and are clearly labelled;
the real locks/decisions/pending files are never modified.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
DECISIONS = V2 / "locks" / "decisions"
NAMES = {
    "A": "DECISION-A-form-bit-order.json",
    "B": "DECISION-B-ui-forced-visualization.json",
    "C": "DECISION-C-module-switch-syncviz.json",
}


def load_lock():
    spec = importlib.util.spec_from_file_location("v2_lock_probe", V2 / "tools" / "lock.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def raw_decision(name):
    return json.loads((DECISIONS / NAMES[name]).read_text(encoding="utf-8"))


def cloned(approved_names):
    out = []
    for name in ("A", "B", "C"):
        d = raw_decision(name)
        if name in approved_names:
            d["status"] = "approved"
            d["approvers"] = ["human-reviewer-1", "human-reviewer-2"]
        out.append(d)
    return out


class Fack:
    def __init__(self, data):
        self.data = data

    def exists(self):
        return True

    def read_text(self, encoding=None):
        return json.dumps(self.data, indent=2)


def main() -> int:
    lock = load_lock()
    print(f"V2 = {V2}")
    print(f"locks/seal.lock.json exists = {lock.LOCK.exists()}")
    print()

    current = lock.scan()
    expected = json.loads(lock.LOCK.read_text(encoding="utf-8"))
    cur_flat = {}
    for g, files in current.items():
        for rel, sha in files.items():
            cur_flat[rel] = (g, sha)
    scan_set = set(cur_flat.keys())

    print("=" * 96)
    print("1) 现状：diff_against_lock()（锁值 vs 磁盘扫描）——只读")
    print("=" * 96)
    diff = lock.diff_against_lock()
    touched = set()
    for g in sorted(diff.keys()):
        print(f"group {g}: {len(diff[g])} 项")
        for item in diff[g]:
            rel = item.split(" (")[0]
            touched.add(rel)
            g2, disk = cur_flat.get(rel, ("?", "?" * 1))
            old = (expected.get(g) or {}).get(rel, "-")
            print(f"  {g}/{rel}")
            print(f"      lock = {str(old)[:12]}    disk = {str(disk)[:12]}    same = {old == disk}")
    print(f"touched = {len(touched)} 文件；锁文件共 {len(scan_set)} 文件（{sorted(current.keys())}）")
    print()

    print("=" * 96)
    print("2) 8 个 MISMATCH 逐文件 × A/B/C 归属与声明 after 哈希（只读加载 DECISION JSON）")
    print("=" * 96)
    for name in ("A", "B", "C"):
        d = raw_decision(name)
        print(f"DECISION-{name}: status={d.get('status')!r} author={d.get('author')!r} "
              f"approvers={d.get('approvers')!r} changed_files={len(d.get('changed_files') or [])}")
    print()
    by_name = {name: raw_decision(name) for name in ("A", "B", "C")}

    def hash_of(rel):
        v = cur_flat.get(rel)
        return v[1] if v else None

    rows = []
    for rel in sorted(touched):
        g, disk = cur_flat.get(rel, ("?", None))
        old = None
        for group, files in expected.items():
            if rel in files:
                old = files[rel]
        cells = []
        for name in ("A", "B", "C"):
            dec = by_name[name]
            cover = rel in lock.decision_files(dec)
            decl = lock._declared_hash(dec, rel)
            if not cover:
                st = "cover=F"
            elif decl == disk:
                st = f"cover=T decl={str(decl)[:12]} MATCH"
            elif decl is None:
                st = "cover=T decl=NONE"
            else:
                st = f"cover=T decl={str(decl)[:12]} MISMATCH"
            cells.append(f"{name}: {st}")
        rows.append((g, rel, str(old)[:12], str(disk)[:12], cells))
    for g, rel, old, disk, cells in rows:
        print(f"{g}/{rel}")
        print(f"    lock={old} disk={disk}")
        for c in cells:
            print(f"      {c}")
    print()

    for name in ("A", "B", "C"):
        dec = by_name[name]
        cover = touched & lock.decision_files(dec)
        print(f"DECISION-{name} 覆盖 8 个 MISMATCH 中的 {len(cover)} 个；缺: {sorted(touched - lock.decision_files(dec))}")
    union = set()
    for name in ("B", "C"):
        union |= (touched & lock.decision_files(by_name[name]))
    inter = (touched & lock.decision_files(by_name["B"])) & (touched & lock.decision_files(by_name["C"]))
    print(f"B∪C 覆盖 = {len(union)}/8；B∩C = {len(inter)}；B∪C 缺失 = {sorted(touched - union)}")
    print()

    print("=" * 96)
    print("3) 单 DECISION 封存判据：check_decision_covers(单, touched=8, hash_of=磁盘) —— 星函数只读调用")
    print("=" * 96)
    for name in ("A", "B", "C"):
        probs = lock.check_decision_covers(by_name[name], touched, hash_of)
        print(f"check_decision_covers(DECISION-{name}) → {len(probs)} 条:")
        for p in probs:
            print("   -", p)
    combined = {
        "id": "DECISION-X-hypothetical",
        "changed_files": ["v2/" + rel for rel in sorted(touched)],
        "sha256_after": {"v2/" + rel: cur_flat[rel][1] for rel in sorted(touched)},
    }
    probs = lock.check_decision_covers(combined, touched, hash_of)
    print(f"假设合并单 D（changed_files=8 文件, sha256_after=磁盘哈希） → {len(probs)} 条")
    for p in probs:
        print("   -", p)
    print()

    print("=" * 96)
    print("4) 环境与现状 verify()（未打任何补丁）")
    print("=" * 96)
    envv = os.environ.get("V2_BASELINE_LOCK")
    print(f"V2_BASELINE_LOCK = {envv!r}")
    _, note = lock.baseline_lock()
    print(f"baseline_lock() → {note}")
    print("check_lock_delta([]) 真基线未设时（只读）:")
    for p in lock.check_lock_delta([]):
        print("   -", p)
    code, msgs = lock.verify()
    print(f"verify() → exit={code}, 问题 {len(msgs)} 条:")
    for m in msgs:
        print("   -", m)
    print()

    real_pending = lock._load_pending()
    print(f"pending 实测 {len(real_pending)} 项: {[i.get('id') for i in real_pending]}")
    print()

    orig = {
        "diff": lock.diff_against_lock,
        "decs": lock._decisions,
        "pend": lock._load_pending,
        "lock": lock.LOCK,
        "base": lock.baseline_lock,
        "df": lock.decision_files,
    }
    new_lock = current
    basel = expected

    def restore():
        lock.diff_against_lock = orig["diff"]
        lock._decisions = orig["decs"]
        lock._load_pending = orig["pend"]
        lock.LOCK = orig["lock"]
        lock.baseline_lock = orig["base"]
        lock.decision_files = orig["df"]

    def run_sim(label, diff_clear, approved_names, pending_items, baselin_set, fixed_covers):
        try:
            lock.diff_against_lock = (lambda current=None: {}) if diff_clear else orig["diff"]
            lock._decisions = lambda: cloned(approved_names)
            lock._load_pending = lambda: list(pending_items)
            lock.LOCK = Fack(new_lock) if baselin_set else orig["lock"]
            lock.baseline_lock = (lambda: (basel, "内存基线=现锁(旧值)")) if baselin_set else orig["base"]
            if fixed_covers:
                odf = orig["df"]
                lock.decision_files = lambda d: {r for r in odf(d) if r in scan_set}
            else:
                lock.decision_files = orig["df"]
            code2, msgs2 = lock.verify()
        finally:
            restore()
        print("-" * 96)
        print(f"[{label}]")
        print(f"    diff_clear={diff_clear} approved={approved_names or '(无)'} "
              f"pending={[i.get('id') for i in pending_items]} baselin_set={baselin_set} fixed_covers={fixed_covers}")
        print(f"    → verify exit={code2}, 问题 {len(msgs2)} 条")
        for m in msgs2:
            print("       -", m)
        return code2

    def delta_check(label, approved_names):
        try:
            lock.LOCK = Fack(new_lock)
            lock.baseline_lock = lambda: (basel, "内存基线=现锁(旧值)")
            lock.decision_files = orig["df"]
            probs2 = lock.check_lock_delta(
                [d for d in cloned(approved_names) if d.get("status") == "approved"]
            )
        finally:
            restore()
        print(f"check_lock_delta[{label}]（重封后锁=盘扫描, 外部基线=现锁旧值） → {len(probs2)} 条:")
        for p in probs2:
            print("   -", p)

    print("=" * 96)
    print("5) 内存模拟（只打内存补丁，不写任何文件、不改任何审批单/锁）")
    print("   注：approved = 仅在内存副本里把 status 置 approved 并把 approvers 填两名非作者人类；")
    print("       baselin_set = 把 check_lock_delta 的 LOCK 换成『重封后锁=当前盘扫描』并把外部基线")
    print("       设为现锁旧值（模拟『外部基线已提供』）；fixed_covers = 仅对演示口径把 decision_files")
    print("       滤成 scan() 内的冻结文件（假设性口径修正，不是已实现/已批准方案）。")
    print("=" * 96)
    print()

    pend3 = [
        {"id": "A-form-bit-order", "title": "a"},
        {"id": "B-ui-forced-visualization", "title": "b"},
        {"id": "C-module-switch-compile-elimination-syncviz", "title": "c"},
    ]

    delta_check("无批准单", ())
    delta_check("只批 B", ("B",))
    delta_check("只批 C", ("C",))
    delta_check("批 B+C", ("B", "C"))
    delta_check("批 A+B+C", ("A", "B", "C"))
    print()

    run_sim("S0 现状（真 diff / 真 pending / 真基线未设 / 真审批单全 pending）",
            False, (), real_pending, False, False)
    run_sim("S1 8 已清 + pending3 + 基线未设 + 无 approved",
            True, (), pend3, False, False)
    run_sim("S2 8 已清 + 重封/基线 + 无 approved + pending3",
            True, (), pend3, True, False)
    run_sim("S3 8 已清 + 重封/基线 + 只批 B + pending {A,C}",
            True, ("B",), pend3[:1] + pend3[2:], True, False)
    run_sim("S4 8 已清 + 重封/基线 + 只批 C + pending {A,B}",
            True, ("C",), pend3[:2], True, False)
    run_sim("S5 8 已清 + 重封/基线 + 批 B+C + pending {A}",
            True, ("B", "C"), pend3[:1], True, False)
    run_sim("S6 8 已清 + 重封/基线 + 批 A+B+C + pending 空（原口径）",
            True, ("A", "B", "C"), [], True, False)
    print()
    run_sim("S7 8 已清 + 重封/基线 + 只批 B + pending 空 + 假设口径修正",
            True, ("B",), [], True, True)
    run_sim("S8 8 已清 + 重封/基线 + 只批 C + pending 空 + 假设口径修正",
            True, ("C",), [], True, True)
    run_sim("S9 8 已清 + 重封/基线 + 批 B+C + pending 空 + 假设口径修正",
            True, ("B", "C"), [], True, True)
    run_sim("S10 8 已清 + 重封/基线 + 批 A+B+C + pending 空 + 假设口径修正",
            True, ("A", "B", "C"), [], True, True)
    run_sim("S11 8 已清 + 重封/基线 + 批 A+B+C + pending {A} + 假设口径修正",
            True, ("A", "B", "C"), pend3[:1], True, True)
    print()
    print("（模拟结束：所有补丁已在 finally 恢复；未写任何文件。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
