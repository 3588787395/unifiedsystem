"""阶段 1 证据归档：跑一遍全量检查并把输出写进 evidence/stage0/。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence" / "stage1"


def run(args: list[str]) -> dict:
    proc = subprocess.run([sys.executable, *args], cwd=str(ROOT.parent), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"args": args, "code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr[-4000:]}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "tests": run(["-m", "pytest", "v2/tests", "-q"]),
        "loc": run(["v2/tools/loc.py"]),
        "lock": run(["v2/tools/lock.py"]),
        "check": run(["v2/cli.py", "check"]),
        "verify": run(["v2/cli.py", "verify"]),
        "evidence": run(["v2/tools/evidence.py"]),
    }
    (OUT / "stage1-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = all(item["code"] == 0 for item in report.values())
    for name, item in report.items():
        print(f"[{'PASS' if item['code'] == 0 else 'FAIL'}] {name}")
    print("阶段 1 证据：" + ("全部通过" if ok else "存在失败项"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())


