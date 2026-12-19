"""探针 r27e：假设人类补齐审批人之后，verify() 到底还剩几条红？逐组合实测。

做法：只在内存里把 DECISION-A/B/C 的 status 改成 approved、approvers 填两个非作者名字，
      并短路 diff_against_lock（=假设 8 个 MISMATCH 已清）、短路 check_lock_delta（=假设外部基线已给），
      然后看 L291–303 的「已批准文件」循环与 pending 判定剩下什么。
      **不写任何文件，不改任何审批单。**

为什么要单列：AUDIT-REPORT §四.B1 写的「8/8 全部落在 B/C 内」「B 有 4 条批准后又被改动」
在不同批准组合下结论不同（C 声明的哈希覆盖了 B 那 4 个文件的磁盘内容），必须逐组合量出来。
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("v2_lock_probe", V2 / "tools" / "lock.py")
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)  # type: ignore[union-attr]

NAMES = ("A-form-bit-order", "B-ui-forced-visualization", "C-module-switch-syncviz")


def load(name: str, approve: bool) -> dict:
    d = json.loads((V2 / "locks" / "decisions" / f"DECISION-{name}.json").read_text(encoding="utf-8"))
    if approve:
        d = dict(d)
        d["status"] = "approved"
        d["approvers"] = ["human-reviewer-1", "human-reviewer-2"]
    return d


def run(label: str, approved_names: tuple[str, ...], pending_items: list[dict]) -> None:
    real = (lock.diff_against_lock, lock._decisions, lock.check_lock_delta, lock._load_pending)
    decisions = [load(n, n in approved_names) for n in NAMES]
    try:
        lock.diff_against_lock = lambda current=None: {}
        lock._decisions = lambda: decisions
        lock.check_lock_delta = lambda approved: []
        lock._load_pending = lambda: list(pending_items)
        code, msgs = lock.verify()
    finally:
        lock.diff_against_lock, lock._decisions, lock.check_lock_delta, lock._load_pending = real
    print("-" * 96)
    print(f"[{label}]  已批准 = {approved_names or '(无)'}  pending = {len(pending_items)}  →  exit = {code}, 问题 {len(msgs)} 条")
    for m in msgs:
        print("     -", m)


def main() -> int:
    print("=" * 96)
    print("前提：diff_against_lock 短路为空（8 个真实 MISMATCH 视为已清）+ check_lock_delta 短路为空")
    print("      （外部基线视为已提供）。以下只剩「已批准文件 vs 磁盘」与「pending」两道。")
    print("      A/B/C 的 approvers 均填 ['human-reviewer-1','human-reviewer-2']（作者 lead，非自批）。")
    print("=" * 96)
    print()

    run("0 全 pending", (), [{"id": "A", "title": "a"}, {"id": "B", "title": "b"}, {"id": "C", "title": "c"}])
    run("1 只批 A", ("A-form-bit-order",), [{"id": "B", "title": "b"}, {"id": "C", "title": "c"}])
    run("2 只批 B", ("B-ui-forced-visualization",), [{"id": "A", "title": "a"}, {"id": "C", "title": "c"}])
    run("3 只批 C", ("C-module-switch-syncviz",), [{"id": "A", "title": "a"}, {"id": "B", "title": "b"}])
    run("4 批 B+C", ("B-ui-forced-visualization", "C-module-switch-syncviz"), [{"id": "A", "title": "a"}])
    run("5 批 A+B+C，清空 pending", NAMES, [])
    run("6 批 A+B+C，pending 未清", NAMES, [{"id": "A", "title": "a"}, {"id": "B", "title": "b"}, {"id": "C", "title": "c"}])

    print()
    print("=" * 96)
    print("结论（只陈述实测）")
    print("=" * 96)
    print("  · 「批准」只消除 L291–303 的『未批准/被删除』类问题，**不消除** diff_against_lock 的 8 个 MISMATCH，")
    print("    也不消除 check_lock_delta 的基线 fail-closed —— 这两道在前，被本探针短路掉了。")
    print("  · 因此要真到 exit 0，需要同时满足四件事：① 8 个 MISMATCH 被重封锁清掉；② approved 单的")
    print("    changed_files 全部能在 scan() 的 23 个冻结文件里找到且声明哈希 == 磁盘；③ 提供外部基线")
    print("    V2_BASELINE_LOCK；④ pending 清空。缺一件就不是 0。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
