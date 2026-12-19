"""阶段 2 审计第二轮 · U15 算子层门禁的可重复负向测试（2026-12-16）。

目的：用**当前仓库状态**实测 DECISION-U15 三条断言（a 模块可导入 / b 每个 fn 可被
factory 解析 / c factory 对未注册名 fail-closed）是否已由门禁 `pipeline.check` 落实。

设计约束：
- **不修改任何受治理文件**。篡改配置只在内存 deepcopy 上做；整文件打坏只在
  `%TEMP%` 的隔离副本里做，主仓库零改动。
- 期望值（U15 已实现时应为）：b 让 check 失败、a 让 check 失败、c 抛异常。
  实测若 check 仍放行，即复现「门禁对算子层失明」，记为 U15 未实现。
"""
from __future__ import annotations

import ast
import copy
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # v2/
sys.path.insert(0, str(ROOT.parent))

from v2 import pipeline  # noqa: E402
from v2.meta.config_loader import declared_streams, load_config  # noqa: E402
from v2.resources.operators import factory, RESOURCE_SCHEMAS  # noqa: E402

OUT = ROOT / "evidence" / "stage2" / "audit-20261216" / "u15-negative.txt"
lines: list[str] = []


def emit(s: str = "") -> None:
    lines.append(s)
    print(s)


def check_real(cfg: dict) -> dict:
    return pipeline.check(cfg, declared_streams(cfg), use_current_time=True)


emit("=" * 72)
emit("U15 算子层门禁负向测试  2026-12-16  cwd=" + str(ROOT))
emit("=" * 72)

# ---- 0. 结构证据：pipeline.check 是否碰算子层 -----------------------------------
src = (ROOT / "pipeline.py").read_text(encoding="utf-8")
emit("[结构] pipeline.check 源码中 'operators' 命中 = %d" % src.count("operators"))
emit("[结构] pipeline.check 源码中 'factory'  命中 = %d" % src.count("factory"))
emit("[结构] pipeline.py 中 'import ast' 命中 = %d" % src.count("import ast"))

# ---- 1. 基线 -------------------------------------------------------------------
cfg = load_config(ROOT / "config")
emit("")
emit("[基线] 真实 14 体配置 pipeline.check -> ok = %s" % check_real(cfg)["ok"])

# ---- 2. 断言 b：配置引用未注册 fn，check 是否拒绝 ---------------------------------
bad = copy.deepcopy(cfg)
for body in bad["bodies"]:
    if body.get("id") == "calc.ma20":
        body["fn"] = "sdk.definitely.not.registered"
        break
res_b = check_real(bad)
emit("")
emit("[断言b] calc.ma20.fn 改为 sdk.definitely.not.registered")
emit("[断言b] pipeline.check -> ok = %s   (U15 已实现时应为 False)" % res_b["ok"])
emit("[断言b] 判定 = %s" % ("PASS(门禁拒绝)" if not res_b["ok"] else "FAIL(门禁放行·失明复现)"))

# ---- 3. 断言 a：operators 整文件不可导入时，check 是否拒绝 -------------------------
tmp = Path(tempfile.mkdtemp(prefix="u15audit_"))
try:
    pkg = tmp / "v2"
    shutil.copytree(ROOT, pkg, ignore=shutil.ignore_patterns(".git", "__pycache__"))
    ops = pkg / "resources" / "operators.py"
    ops.write_text(ops.read_text(encoding="utf-8") + "\n    this line is badly indented\n", encoding="utf-8")
    emit("")
    emit("[断言a] 隔离副本 %s 中 operators.py 追加缩进错误（整文件不可导入）" % pkg)
    try:
        ast.parse(ops.read_text(encoding="utf-8"))
        emit("[断言a] 副本 ast.parse 竟然成功（前置不成立）")
    except SyntaxError as exc:
        emit("[断言a] 副本 ast.parse -> SyntaxError（前置成立：模块确实死了）")
    proc = subprocess.run(
        [sys.executable, str(pkg / "cli.py"), "check"],
        cwd=str(pkg), capture_output=True, text=True,
    )
    body = proc.stdout.strip()
    try:
        ok_val = json.loads(body).get("ok")
    except Exception:
        ok_val = "<非JSON: %s>" % body[:60]
    emit("[断言a] 副本 cli.py check -> exit=%d ok=%s  (U15 已实现时应为 exit=1/False)" % (proc.returncode, ok_val))
    emit("[断言a] 判定 = %s" % ("PASS(门禁拒绝)" if (proc.returncode != 0 and ok_val is False) else "FAIL(门禁放行·失明复现)"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

# ---- 4. 断言 c：factory 对未注册名必须抛异常（fail-closed 自检）---------------------
emit("")
try:
    factory("sdk.definitely.not.registered", {})
    emit("[断言c] factory(未注册名) 竟然返回（FAIL·门禁可被兜底绕过）")
    verdict_c = "FAIL"
except Exception as exc:
    emit("[断言c] factory(未注册名) -> %s: %s" % (type(exc).__name__, str(exc)[:80]))
    verdict_c = "PASS(fail-closed)"
emit("[断言c] 判定 = %s" % verdict_c)
emit("[注册表] RESOURCE_SCHEMAS 条目数 = %d" % len(RESOURCE_SCHEMAS))

emit("")
verdict_a = "PASS" if (proc.returncode != 0 and ok_val is False) else "FAIL"
emit("=" * 72)
emit("汇总：断言b=%s  断言a=%s  断言c=%s" % (
    "PASS" if not res_b["ok"] else "FAIL",
    verdict_a,
    verdict_c,
))
emit("结论：U15 三条断言由 pipeline.check 落实的情况见上；若 b/a 为 FAIL，即门禁对算子层失明。")
emit("=" * 72)

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
