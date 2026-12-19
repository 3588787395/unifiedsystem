"""U10–U13 收口门禁：一条命令跑完单元 + 端到端 + 对抗 + 行数常数。

任何一项红就退出 1。「说完了」不算完成，这个脚本绿了才算。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # v2/
STEPS = [
    ("单元：六条例 + 严重度 + 时间维度", [sys.executable, "-m", "pytest", "v2/tests/test_anomaly_rules.py", "-q"]),
    ("端到端：真实引擎→元统一体→画布图元", [sys.executable, "v2/evidence/audit/u9_e2e.py"]),
    ("对抗：破坏实现，测试必须变红", [sys.executable, "v2/evidence/audit/adversarial_u10.py"]),
    ("行数：六项预算（engine 必须 = 332）", [sys.executable, "v2/tools/loc.py"]),
    ("活体：真实时钟 14s 采样", [sys.executable, "v2/evidence/audit/u10_probe.py"]),
    ("可视：活画布截图（红框/黄框/断流必须在图上）", [sys.executable, "v2/evidence/audit/shot_anomaly.py"]),
]


def main() -> int:
    failures = []
    for label, command in STEPS:
        proc = subprocess.run(command, cwd=ROOT.parent, env={**os.environ, "PYTHONPATH": ".", "PYTHONIOENCODING": "utf-8"}, capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (proc.stdout or proc.stderr).strip().splitlines()
        ok = proc.returncode == 0
        print(f"{'PASS' if ok else 'FAIL'}  {label}")
        if not ok:
            failures.append(label)
            for line in tail[-12:]:
                print(f"      {line}")
        elif label.startswith("行数"):
            for line in tail:
                print(f"      {line}")
        else:
            print(f"      {tail[-1] if tail else ''}")
    print()
    if failures:
        print(f"门禁红：{len(failures)} 项未过 → {failures}")
        return 1
    print("门禁全绿")
    return 0


if __name__ == "__main__":
    sys.exit(main())
