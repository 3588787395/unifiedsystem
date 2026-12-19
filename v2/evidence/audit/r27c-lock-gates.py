"""探针 r27c：verify() 的第四道闸 —— check_lock_delta() 需要外部基线 V2_BASELINE_LOCK。

实测三件事：
  1. 当前环境是否设了 V2_BASELINE_LOCK；
  2. 未设时 check_lock_delta([]) 返回什么（文档说 fail-closed）；
  3. 把 8 个 MISMATCH 短路掉、并假设 A/B/C 已批准（stub 掉 approvals 与锁差量）后，
     verify() 到底返回 0 还是 1 —— 以判定「审批 → 重封锁 → 锁绿」这条路有几道闸。

只读，不写任何生产文件。
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("v2_lock_probe", V2 / "tools" / "lock.py")
lock = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lock)  # type: ignore[union-attr]


def main() -> int:
    print("=" * 96)
    print("1) 环境变量 V2_BASELINE_LOCK")
    print("=" * 96)
    value = os.environ.get("V2_BASELINE_LOCK")
    print(f"V2_BASELINE_LOCK = {value!r}")
    baseline, note = lock.baseline_lock()
    print(f"baseline_lock() → baseline is None = {baseline is None}")
    print(f"note = {note}")
    print()

    print("=" * 96)
    print("2) 未设基线时 check_lock_delta([]) 的返回")
    print("=" * 96)
    problems = lock.check_lock_delta([])
    print(f"返回 {len(problems)} 条：")
    for p in problems:
        print("   -", p)
    print()

    print("=" * 96)
    print("3) 现在直接跑 verify()（不动任何文件）")
    print("=" * 96)
    code, msgs = lock.verify()
    print(f"verify() exit = {code}, 消息 {len(msgs)} 条")
    for m in msgs[:12]:
        print("   -", m)
    if len(msgs) > 12:
        print(f"   ... 其余 {len(msgs) - 12} 条省略")
    print()

    print("=" * 96)
    print("4) 逐道闸：把 diff_against_lock 短路成空、审批单当已批准，看还能不能到 0")
    print("=" * 96)
    real_diff = lock.diff_against_lock
    real_decisions = lock._decisions
    real_check_lock_delta = lock.check_lock_delta
    real_load_pending = lock._load_pending

    def scenario(name: str, decisions, pending_items, lock_delta_problems, baseline=None):
        lock.diff_against_lock = lambda current=None: {}          # 假设 8 个 MISMATCH 已清
        lock._decisions = lambda: decisions
        lock.check_lock_delta = lambda approved: list(lock_delta_problems)
        lock._load_pending = lambda: list(pending_items)
        code, msgs = lock.verify()
        print(f"  [{name}] exit = {code}  消息 {len(msgs)} 条")
        for m in msgs[:4]:
            print(f"        - {m}")
        if len(msgs) > 4:
            print(f"        ... 其余 {len(msgs) - 4} 条省略")
        return code

    import hashlib
    proto = (V2 / "core" / "protocol.py").read_bytes()
    real_hash = hashlib.sha256(proto).hexdigest()
    approved_decision = {
        "id": "DECISION-X", "title": "t", "author": "lead", "status": "approved",
        "changed_files": ["v2/core/protocol.py"],
        "sha256_before": {"v2/core/protocol.py": real_hash},
        "sha256_after": {"v2/core/protocol.py": real_hash},
        "evidence": [], "document_basis": [], "rollback": {}, "approvers": ["h1", "h2"],
    }

    scenario("a 全批准 + 无 pending + 无锁差量问题", [approved_decision], [], [])
    scenario("b 全批准 + 无 pending + 锁差量 fail-closed", [approved_decision], [], ["锁差量检查无法进行：缺少可信基线…（fail-closed）"])
    scenario("c 全批准 + 有 pending", [approved_decision], [{"id": "X", "title": "t"}], [])
    scenario("d 全批准 + 无 pending + 锁差量未批准(1条)", [approved_decision], [], ["meta/canvas.py: 锁的变化未经批准（外部基线 base.json）"])

    # 恢复
    lock.diff_against_lock = real_diff
    lock._decisions = real_decisions
    lock.check_lock_delta = real_check_lock_delta
    lock._load_pending = real_load_pending

    print()
    print("=" * 96)
    print("结论")
    print("=" * 96)
    print("  · check_lock_delta 在 V2_BASELINE_LOCK 未设时 fail-closed → verify() 必 exit 1。")
    print("  · 所以「审批 → 重封锁 → 锁绿」实际有**三道**独立闸，不是一道：")
    print("      (1) 8 个真实 MISMATCH（diff_against_lock 非空 → L256–260 早退 exit 1）；")
    print("      (2) approved 单 changed_files 里七组外/非真实路径 → L300「被删除」exit 1；")
    print("      (3) check_lock_delta 需要外部基线 V2_BASELINE_LOCK，未设即 fail-closed exit 1；")
    print("    三道都过之后，还要 pending 为空才 exit 0（否则 exit 2）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
