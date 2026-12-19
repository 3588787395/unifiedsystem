"""rvpk p17: 修复版 lock.py（staging 独立件）对 8 MISMATCH 的转绿仿真。

对应 VERDICT-38 十六轮最低交付清单第 4 项（硬性必交）：
  修复版 lock.py（staging 独立件，不动冻结原件）+ p16 式仿真实证对 8 MISMATCH 退出 0。

本探针**只读**：不写真实 locks/（seal.lock.json / decisions / pending），
不改冻结原件，不改活件 v2/tools/lock.py。所有「假设批准 / 口径修正 / 外部基线 /
清空 pending」均为进程内 monkeypatch，`finally` 恢复；重封只写临时 staging 目录。
修复版工具本体为 v2/tools/lock_fixed_staging.py（staging 独立件）。
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
FIXED = V2 / "tools" / "lock_fixed_staging.py"
DECISIONS = V2 / "locks" / "decisions"
NAMES = {
    "A": "DECISION-A-form-bit-order.json",
    "B": "DECISION-B-ui-forced-visualization.json",
    "C": "DECISION-C-module-switch-syncviz.json",
}


def load_fixed():
    spec = importlib.util.spec_from_file_location("v2_lock_fixed_staging_probe", FIXED)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def raw_decision(name):
    return json.loads((DECISIONS / NAMES[name]).read_text(encoding="utf-8"))


def main() -> int:
    fixed = load_fixed()
    print(f"V2 = {V2}")
    print(f"修复版工具 = {FIXED.name}（staging 独立件）")
    print(f"locks/seal.lock.json exists = {fixed.LOCK.exists()}")
    print()

    # 冻结组全部文件相对路径
    scan_flat = {rel for files in fixed.scan().values() for rel in files}
    cur_flat = {}
    for g, files in fixed.scan().items():
        for rel, sha in files.items():
            cur_flat[rel] = (g, sha)

    # ---- 现状：修复版 status（三单真实 pending，未批）----
    print("=" * 96)
    print("1) 现状（真实三单 status=pending、approvers 空、pending 3）：修复版 verify()")
    print("=" * 96)
    code0, probs0, det0 = fixed.verify()
    print(f"exit_code = {code0}")
    for p in probs0:
        print(f"  - {p}")
    print(f"冻结组变化文件 = {len(det0.get('frozen_changed', []))}；"
          f"已批单 = {det0.get('approved_ids')}；未覆盖 = {len(det0.get('uncovered', []))}")
    print()

    # ---- 假设仿真所需补丁 ----
    a = raw_decision("A")
    b = raw_decision("B")
    c = raw_decision("C")
    for d in (a, b, c):
        d.setdefault("sha256_after", {})

    def approve(d):
        d["status"] = "approved"
        d["approvers"] = ["human-reviewer-1", "human-reviewer-2"]

    # 口径修正：B/C 的 after 哈希按当前盘值登记（对应第 2 项「重写 DECISION 哈希」，属人类裁定范围）
    def fix_after(d):
        for rel in list(d.get("changed_files") or []):
            v = cur_flat.get(rel)
            if v:
                d["sha256_after"][rel] = v[1]
                d["sha256_after"].pop("v2/" + rel, None)

    sim_decisions = [a, b, c]
    approve(b)
    approve(c)
    fix_after(b)
    fix_after(c)
    # A 保持 pending（不批）
    baseline_snapshot = json.loads(fixed.LOCK.read_text(encoding="utf-8"))  # 假设外部基线=当前锁快照

    # monkeypatch
    orig_decisions = fixed._decisions
    orig_pending = fixed._load_pending
    orig_baseline = fixed.baseline_lock
    fixed._decisions = lambda: list(sim_decisions)
    fixed._load_pending = lambda: []
    fixed.baseline_lock = lambda: (baseline_snapshot, "外部基线（假设=当前锁快照，仅仿真差量检查）")
    try:
        print("=" * 96)
        print("2) 假设仿真：批 B+C（after 按盘口径修正）+ 清空 pending + 外部基线 → 修复版 verify()")
        print("=" * 96)
        with tempfile.TemporaryDirectory() as td:
            code1, probs1, det1 = fixed.verify(staging_dir=td)
            staging_lock = Path(td) / "seal.lock.staging.json"
            print(f"exit_code = {code1}")
            for p in probs1:
                print(f"  - {p}")
            print(f"已批单 = {det1.get('approved_ids')}")
            print("逐文件归属（rel -> 覆盖单）:")
            for rel in det1.get("frozen_changed", []):
                holders = det1.get("coverage", {}).get(rel, [])
                print(f"  {rel}  ->  {holders}")
            print(f"未覆盖 = {det1.get('uncovered')}")
            print(f"重封 staging 锁 = {staging_lock} 存在={staging_lock.exists()}")
            if staging_lock.exists():
                sl = json.loads(staging_lock.read_text(encoding="utf-8"))
                print(f"  staging 锁文件数 = {sum(len(v) for v in sl.values())}（= scan() 冻结文件全集）")
            # 再跑一次 status（带 staging）确认稳定 exit 0
            code2, _, _ = fixed.verify(staging_dir=td)
            print(f"复跑 verify(staging) exit_code = {code2}（稳定）")
    finally:
        fixed._decisions = orig_decisions
        fixed._load_pending = orig_pending
        fixed.baseline_lock = orig_baseline

    print()
    print("=" * 96)
    print("3) 结论对照")
    print("=" * 96)
    print(f"现状（真实未批）        -> exit {code0}（8 文件未覆盖，符合事实：三单 pending）")
    print(f"假设仿真（批B+C+口径+基线+清pending） -> exit {code1}"
          + ("（8 MISMATCH 转绿，修复版逻辑实证成立）" if code1 == 0 else "（未转绿）"))
    print("边界：本仿真为假设路径；真实转绿仍需人类批 B/C 单 + 按实测值重写 DECISION 哈希 + 重封（§10.5 H2/H3）。")
    print("（模拟结束：所有补丁已在 finally 恢复；未写真实 locks/、未改冻结原件、未改活件 lock.py。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
