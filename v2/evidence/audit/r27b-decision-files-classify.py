"""探针 r27b：逐条分类 DECISION-B / C 的 changed_files —— 是不是真实路径、在不在七组结界内、哈希状态。

目的：把「9 处七组外」这个粗数字拆成可核对的三类：
    A 类：真实路径 + 在七组 SEALED 内
    B 类：真实路径 + 在七组 SEALED 外（→ lock.py disk_hash() 恒 None → 被判「被删除」）
    C 类：**不是真实路径**（带中文注释/glob 的描述串）→ 无论在哪都永远查不到 → 必被判「被删除」
    D 类：真实路径 + 在七组外 + 审批单没声明哈希 → check_decision_covers 会报「未声明有效目标哈希」

只读，不写任何生产文件。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

V2 = Path(__file__).resolve().parents[2]
LOCK = V2 / "locks" / "seal.lock.json"
DECISIONS = V2 / "locks" / "decisions"

# 与 lock.py SEALED 同源：从锁文件本身的组名反推七组覆盖路径（避免 import 副作用）
LOCK_JSON = json.loads(LOCK.read_text(encoding="utf-8"))
SEALED_FILES: set[str] = set()
for _group, _files in LOCK_JSON.items():
    if isinstance(_files, dict):
        SEALED_FILES.update(_files.keys())


def main() -> int:
    print(f"seal.lock.json 覆盖的组 = {sorted(LOCK_JSON.keys())}")
    print(f"seal.lock.json 覆盖的文件数 = {len(SEALED_FILES)}")
    print()

    for name in ("DECISION-A-form-bit-order.json", "DECISION-B-ui-forced-visualization.json", "DECISION-C-module-switch-syncviz.json"):
        path = DECISIONS / name
        if not path.exists():
            print(f"{name}: 不存在")
            continue
        decision = json.loads(path.read_text(encoding="utf-8"))
        print("=" * 100)
        print(f"{name}  status={decision.get('status')}  approvers={decision.get('approvers')}")
        changed = decision.get("changed_files") or []
        declared = decision.get("sha256_after") or {}

        cat_in, cat_out, cat_notpath, cat_nohash = [], [], [], []
        declared_keys = {k.removeprefix("v2/") for k in declared}
        for raw in changed:
            rel = str(raw).removeprefix("v2/")
            disk = V2 / rel
            if rel not in declared_keys:
                cat_nohash.append(raw)
            if not disk.is_file():
                cat_notpath.append(raw)
                continue
            in_seal = rel in SEALED_FILES
            (cat_in if in_seal else cat_out).append(rel)

        print(f"  changed_files 共 {len(changed)} 条")
        print(f"  A 类 真实路径 + 七组内  : {len(cat_in)}")
        for r in cat_in:
            print(f"      {r}")
        print(f"  B 类 真实路径 + 七组外  : {len(cat_out)}")
        for r in cat_out:
            print(f"      {r}   ← lock.py disk_hash() 恒 None → 判「被删除」")
        print(f"  C 类 不是真实路径（描述串）: {len(cat_notpath)}")
        for r in cat_notpath:
            print(f"      {r!r}   ← 永远查不到 → 必判「被删除」")
        print(f"  D 类 审批单未声明哈希    : {len(cat_nohash)}")
        for r in cat_nohash:
            print(f"      {r}   ← check_decision_covers 会报「未声明有效目标哈希」")
        print()

        # 组内文件的声明哈希 vs 磁盘
        print("  组内文件哈希状态：")
        for rel in cat_in:
            disk = V2 / rel
            h = hashlib.sha256(disk.read_bytes()).hexdigest()
            d = declared.get("v2/" + rel, declared.get(rel))
            ok = "MATCH" if d == h else f"MISMATCH declared={str(d)[:12]} disk={h[:12]}"
            print(f"      {rel:<46} {ok}")
        print()

    print("=" * 100)
    print("结论（只陈述实测）")
    print("  1) lock.py verify() 的 L291–303 循环遍历 approved 单的 changed_files；")
    print("     非真实路径与七组外路径都会让 disk_hash() 返回 None → 命中 L300「被删除」分支。")
    print("  2) 若 B/C 获批，必红条数 = B 类（七组外）+ C 类（非真实路径）；逐单数字见上表。")
    print("  3) C 的 sha256_after 只声明 7 键、changed_files 12 条 → 5 条未声明哈希，")
    print("     check_decision_covers 会对其中真实路径报「未声明有效目标哈希」。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
