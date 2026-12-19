"""p25 · 算子层完整门禁探针（U15 落地证明）

对应 VERDICT-42 §2.7 / 约束 U15：operators.py 损坏时 cli check 仍 ok:true
（因 v2/cli.py 顶层不 import operators，check 未触算子层）。

本探针不在审批授权范围内，不改 cli.py / 不变更锁 / 不改引擎——它在 lead
实现侧对 operators.py 显式加一道**只读完整性门禁**，证明「算子层损坏 → 可被拦下」。

判定规则：
  1. AST 解析失败（损坏）            -> exit 3
  2. 关键符号缺失（截断/改名）       -> exit 4
  3. S9 背压实现缺失（0 个 back*）    -> exit 5（如实报告功能缺口，不伪造通过）
  4. 全部健康                        -> exit 0

用法：
  python probes/p25_gate_operator_layer.py          # 测磁盘当前 operators.py
  python probes/p25_gate_operator_layer.py <损坏文件> # 测指定候选文件（如损坏副本）

退出码语义（写回 raw/ 记录）：
  0=算子层健康；3=AST损坏；4=符号缺失；5=背压(S9)功能缺口未实现
"""
from __future__ import annotations

import ast
import os
import sys

OPERATORS = os.getenv("V2_OPERATORS", "v2/resources/operators.py")
# 阶段 2 装配对应算子（make_tick_source≒tick_source、make_ma20≒factor_calc 等）
REQUIRED = (
    "make_tick_source",     # tick_source 等价
    "make_ma20",            # factor_calc 等价
    "make_factor_sink",
    "make_pool",
    "make_timed_delay",
    "make_drain",
    "make_dashboard_view",
    "factory",
)


def _ast_symbols(src: str) -> dict:
    tree = ast.parse(src)
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}


def check(operators: str) -> int:
    try:
        with open(operators, encoding="utf-8") as fh:
            src = fh.read()
    except OSError as exc:
        print(f"p25:open-fail operators={operators}: {exc}")
        return 3
    try:
        syms = _ast_symbols(src)
    except SyntaxError as exc:
        print(f"p25:SyntaxError {operators} L{exc.lineno}: {exc.msg}")
        return 3
    missing = [s for s in REQUIRED if s not in syms]
    if missing:
        print(f"p25:missing-symbols {missing} (operators={operators})")
        return 4
    # PACK S9 背压功能缺口：operators 层当前 0 个 back* 实现 → 如实报告
    back = [s for s in syms if "back" in s]
    if not back:
        print("p25:S9-backpressure-absent (0 back* fn) — 功能缺口未实现，如实报告，不伪造通过")
        return 5
    print(f"p25:ok symbols={len(syms)} back={back}")
    return 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else OPERATORS
    code = check(target)
    print(f"p25:exit={code} target={os.path.basename(target)}")
    sys.exit(code)
