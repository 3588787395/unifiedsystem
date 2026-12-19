"""rvpk p19: 全量套件重复运行失败率实测（第 5 项）。

对应 VERDICT-38 十六轮最低交付清单第 5 项：全量套件重复运行失败率实测。
做法：以 raw/01 同一命令行（`D:\\Python\\python.exe -m pytest tests -q`，
cwd=v2，PYTHONPATH=v2）**连跑 N 次**，逐次记录 exit_code / passed / failed / failed-item，
统计失败率、并给出「每次失败的用例集合」与「是否同一用例」。
**只读**：不写仓库文件（仅打印与 stdout 捕获）。
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
CMD = [sys.argv[2] if len(sys.argv) > 2 else r"D:\Python\python.exe", "-m", "pytest", "tests", "-q"]


def parse(out: str):
    m = re.search(r"(\d+) passed", out)
    passed = int(m.group(1)) if m else 0
    m = re.search(r"(\d+) failed", out)
    failed = int(m.group(1)) if m else 0
    items = []
    for line in out.splitlines():
        s = line.strip()
        if s.startswith("FAILED"):
            items.append(s.split()[1])
    return passed, failed, items


def main() -> int:
    print(f"V2 = {V2}")
    print(f"command = {' '.join(CMD)}  (cwd=v2, PYTHONPATH=v2)")
    print(f"runs = {RUNS}")
    print()
    results = []
    for i in range(1, RUNS + 1):
        t0 = time.time()
        proc = subprocess.run(CMD, cwd=V2, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              env={"PYTHONPATH": str(V2), "PATH": "", **{
                                  k: v for k, v in __import__("os").environ.items() if not k.startswith("PYTHON")}})
        dt = time.time() - t0
        passed, failed, items = parse(proc.stdout + "\n" + proc.stderr)
        results.append((i, proc.returncode, passed, failed, items, dt))
        print(f"run {i}: exit={proc.returncode} passed={passed} failed={failed} "
              f"elapsed={dt:.1f}s failed_items={items}")

    fails = [r for r in results if r[4]]
    print()
    print("=" * 96)
    print(f"失败率：{len(fails)}/{RUNS} 次运行出现失败用例")
    if fails:
        all_items = sorted({it for r in fails for it in r[4]})
        print(f"失败用例集合（并集）= {all_items}")
        for r in fails:
            print(f"  run {r[0]}: {r[4]}")
        # 被测稳定性
        stable = all(fails[0][4] == r[4] for r in fails)
        print(f"失败用例集合是否稳定一致 = {stable}")
    else:
        print("未见失败用例")
    print("（本探针只读：未写任何仓库文件。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())