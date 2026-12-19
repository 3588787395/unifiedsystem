"""p24 · F5 修复后的回归验收（raw/55）

记录四项：
1. `cli check` 的 ok 字段与 exit
2. `cli verify` 的 ok/mismatches 与 exit
3. `lock.py status` 的 MATCH/MISMATCH 计数与 8 个红色文件（应与修复前完全一致）
4. `v2/resources/operators.py` 是否在封存集内（若在，改它会新增 MISMATCH；实测不在）

判定口径：修复不得改变锁状态、不得破坏 check/verify。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
REPO = V2.parent
PY = sys.executable
ENV = {"PYTHONPATH": str(REPO), "PYTHONIOENCODING": "utf-8"}

import os  # noqa: E402

run_env = dict(os.environ)
run_env.update(ENV)

fail = 0


def check(ok: bool, label: str, detail: str = "") -> None:
    global fail
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{(' — ' + detail) if detail else ''}")
    if not ok:
        fail += 1


def run(args: list[str], cwd: Path) -> tuple[int, str]:
    proc = subprocess.run(
        [PY, "-X", "utf8", *args], cwd=str(cwd), capture_output=True, text=True, env=run_env
    )
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


print("=== 1. cli check ===")
code, out = run(["v2/cli.py", "check"], REPO)
print(f"  exit={code}")
try:
    payload = json.loads(out[out.index("{"): out.rindex("}") + 1])
    print(f"  ok={payload.get('ok')}  rules={len(payload.get('rules', []))}  forms={len(payload.get('forms', {}))}")
    check(payload.get("ok") is True, "cli check ok=True")
    check(payload.get("rules") == [], "无规则违规")
except Exception as exc:  # noqa: BLE001
    check(False, "cli check 输出可解析", f"{exc}; head={out[:200]}")
check(code == 0, "cli check exit 0", f"exit={code}")

print("=== 2. cli verify ===")
code, out = run(["v2/cli.py", "verify"], REPO)
print(f"  exit={code}  raw={out.strip()[:120]}")
try:
    payload = json.loads(out[out.index("{"): out.rindex("}") + 1])
    check(payload.get("ok") is True and payload.get("mismatches") == [], "cli verify ok=True 且 mismatches=[]")
except Exception as exc:  # noqa: BLE001
    check(False, "cli verify 输出可解析", str(exc))
check(code == 0, "cli verify exit 0", f"exit={code}")

print("=== 3. lock.py status（应与修复前一致：15 MATCH / 8 MISMATCH）===")
code, out = run([str(V2 / "tools" / "lock.py"), "status"], V2)
print(f"  exit={code}")
mismatch = [ln.strip()[2:] for ln in out.splitlines() if ln.strip().startswith("- ")]
print(f"  MISMATCH 文件数={len(mismatch)}")
for name in mismatch:
    print(f"    · {name}")
expect = {
    "engine/engine/timer.py",
    "meta/meta/assemble.py",
    "meta/meta/canvas.py",
    "meta/meta/meta_body.py",
    "formation/seal/formation.py",
    "terminal/terminal/server.py",
    "terminal/terminal/static/index.html",
    "terminal/terminal/static/terminal.js",
}
check(set(mismatch) == expect, "8 个红色文件与修复前完全相同", f"{len(mismatch)} 个")
check("resources/operators.py" not in " ".join(mismatch), "operators.py 不在红色清单")
check(code == 1, "lock status exit 1（状态未被人为改动）", f"exit={code}")

print("=== 4. operators.py 是否在封存集 ===")
lock = json.loads((V2 / "locks" / "seal.lock.json").read_text(encoding="utf-8"))
sealed = {rel for group in lock.values() for rel in group}
print(f"  封存文件总数={len(sealed)}")
hits = sorted(p for p in sealed if "operators" in p)
print(f"  含 operators 的封存项={hits or '(无)'}")
check(not hits, "operators.py 不在封存集（改动不新增 MISMATCH）")

print(f"\n结论：{'回归通过（check/verify 绿、锁状态零变化）' if fail == 0 else f'{fail} 项失败'}")
sys.exit(0 if fail == 0 else 1)
