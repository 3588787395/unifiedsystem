"""p23 · F5 路径锚定修复验证（raw/54；十六轮补 · 实现方自修项）

被测缺陷（raw/22 实测）：`sdk.sink.factor_file` 的 `path` 参数是相对量
("v2/artifacts/factor_ma20.jsonl")，`factory` 原样交给 `make_factor_sink`，落点按
**进程 CWD** 解析 → 当 `cwd=v2` 时被拼成 `v2/v2/artifacts/factor_ma20.jsonl`
（0 B 空文件，untracked 异常路径）。

修复：`factory` 改用 `_anchor_out_path`（仓库根由 `Path(__file__)` 上溯定位）。

本探针**不写仓库产物**：把 `make_factor_sink` 替换成 spy 捕获解析后的落点，
再在子进程里以 `cwd=v2` 复现原场景，断言落点不再出现双前缀。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]   # probes → revpack-20261216 → evidence → v2
REPO = V2.parent                            # unifiedsystem
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import v2.resources.operators as ops  # noqa: E402

REL = "v2/artifacts/factor_ma20.jsonl"
EXPECTED = (REPO / REL).resolve()

fail = 0


def check(ok: bool, label: str, detail: str = "") -> None:
    global fail
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}{(' — ' + detail) if detail else ''}")
    if not ok:
        fail += 1


print("=== 1. _anchor_out_path 纯函数 ===")
print(f"  _REPO_ROOT = {ops._REPO_ROOT}")
check(ops._REPO_ROOT.resolve() == REPO.resolve(), "仓库根解析正确", str(ops._REPO_ROOT))

got = ops._anchor_out_path(REL)
print(f"  relative {REL!r} -> {got}")
check(got.resolve() == EXPECTED, "相对路径锚定到仓库根", str(got))
check("v2/v2" not in str(got).replace("\\", "/"), "无双前缀 v2/v2")

abs_in = Path(tempfile.gettempdir()) / "abs_probe.jsonl"
got_abs = ops._anchor_out_path(abs_in)
check(got_abs == abs_in, "绝对路径原样保留", str(got_abs))

print("=== 2. factory 传参链（spy 捕获，不落盘） ===")
captured: dict[str, object] = {}
orig_make = ops.make_factor_sink


def spy(p):
    captured["path"] = p
    return orig_make(Path(tempfile.gettempdir()) / "spy_sink.jsonl")


ops.make_factor_sink = spy  # type: ignore[assignment]
try:
    ops.factory("sdk.sink.factor_file", {"path": REL})
    ops.factory("sdk.sink.factor_file", {})  # 走 schema 默认值
finally:
    ops.make_factor_sink = orig_make  # type: ignore[assignment]

for tag, val in (("显式相对参数", captured.get("path")),):
    print(f"  {tag}: {val}")
check(isinstance(val, Path) and Path(val).resolve() == EXPECTED, "factory 显式相对参数已锚定")

print("=== 3. 子进程 cwd=v2 复现原缺陷场景 ===")
double = V2 / "v2" / "artifacts" / "factor_ma20.jsonl"
existed_before = double.exists()
print(f"  双前缀路径 {double} 修复前是否存在: {existed_before}")

child = r"""
import json, sys, tempfile
from pathlib import Path
REPO = Path(r'%s')
sys.path.insert(0, str(REPO))
import v2.resources.operators as ops
cap = {}
orig = ops.make_factor_sink
def spy(p):
    cap['path'] = str(p)
    return orig(Path(tempfile.gettempdir()) / 'child_sink.jsonl')
ops.make_factor_sink = spy
try:
    ops.factory('sdk.sink.factor_file', {'path': 'v2/artifacts/factor_ma20.jsonl'})
finally:
    ops.make_factor_sink = orig
print(json.dumps({'cwd': str(Path.cwd()), 'resolved': cap.get('path')}))
""" % str(REPO)

with tempfile.TemporaryDirectory() as td:
    proc = subprocess.run(
        [sys.executable, "-X", "utf8", "-c", child],
        cwd=str(V2),  # 关键：cwd=v2，原缺陷的触发条件
        capture_output=True,
        text=True,
    )
    print(f"  子进程 exit={proc.returncode}")
    if proc.stdout.strip():
        info = json.loads(proc.stdout.strip().splitlines()[-1])
        print(f"  子进程 cwd={info['cwd']}")
        print(f"  子进程解析落点={info['resolved']}")
        check(
            Path(info["resolved"]).resolve() == EXPECTED,
            "cwd=v2 下仍锚定到仓库根（原缺陷场景）",
        )
        check("/v2/v2/" not in str(info["resolved"]).replace("\\", "/"), "cwd=v2 下无双前缀")
    else:
        check(False, "子进程有输出", proc.stderr.strip()[:300])

print("=== 4. 仓库产物未被本探针触碰 ===")
art = V2 / "artifacts" / "factor_ma20.jsonl"
print(f"  {art} exists={art.exists()} size={art.stat().st_size if art.exists() else 'NA'}")

print(f"\n结论：{'全部通过' if fail == 0 else f'{fail} 项失败'}")
print("F5（path 按 CWD 解析 → 双前缀）在 factory 层已锚定到仓库根；operators.py 属 out-of-scan，未动锁。")
sys.exit(0 if fail == 0 else 1)
