"""阶段 1 证据归档：跑一遍全量检查并把输出写进 evidence/<stage>/。

R21 之后 `lock.py verify` 需要显式基线（V2_BASELINE_LOCK）——不再默默取 HEAD。
本工具在**本地**归档证据时，显式导出 HEAD 处的锁作为基线：
这是调用方可见的声明（“我信任 HEAD 作为本地核对基准”），不是工具默默采用；
CI 的基线来自 base sha（由 GitHub 事件提供），见 .github/workflows/v2-seal.yml。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "evidence" / "stage1"


def run(args: list[str], env: dict | None = None) -> dict:
    full = {**os.environ, **(env or {})}
    proc = subprocess.run([sys.executable, *args], cwd=str(ROOT.parent), capture_output=True, text=True, encoding="utf-8", errors="replace", env=full)
    return {"args": args, "code": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr[-4000:]}


def local_baseline_env() -> dict:
    """显式导出 HEAD 锁作为本地基线（R21：调用方声明，工具不默默取）。"""
    proc = subprocess.run(["git", "show", "HEAD:v2/locks/seal.lock.json"], cwd=str(ROOT.parent), capture_output=True, text=True, encoding="utf-8")
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    handle.write(proc.stdout if proc.returncode == 0 else "{}")
    handle.close()
    return {"V2_BASELINE_LOCK": handle.name}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    base_env = local_baseline_env()
    report = {
        "tests": run(["-m", "pytest", "v2/tests", "-q"]),
        "loc": run(["v2/tools/loc.py"]),
        "lock": run(["v2/tools/lock.py"], env=base_env),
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


