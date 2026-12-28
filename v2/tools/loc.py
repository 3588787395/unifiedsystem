"""行数统计与硬上限（手写核心常数）。

统计口径：非空、非纯注释、非模块/类/函数 docstring 的物理行。
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 文件组 → (行数上限, 说明)
BUDGETS: dict[str, tuple[int | None, str]] = {
    "engine": (None, "引擎：行数为常数（不设死数，只要求不随业务增长）"),
    "meta": (660, "元统一体 ≤660 行"),
    "seed": (800, "种子核心 ≤800 行"),
    "formation": (300, "阵法校验器 ≤300 行"),
    "body_form": (200, "色身派生器 ≤200 行"),
    "stub": (100, "最小元测试桩 ≤100 行"),
    "core_aux": (None, "核心辅助常数模块（六槽/状态机/观测/引擎操作/哈希）：常数，不随业务增长"),
    "terminal": (None, "显示终端服务端：写一次不改（前端静态文件按归属表由锁组覆盖）"),
}

FILES: dict[str, list[str]] = {
    "engine": [str(p) for p in (ROOT / "engine").glob("*.py")],
    "meta": [str(p) for p in (ROOT / "meta").glob("*.py")],
    "seed": [str(p) for p in (ROOT / "seeds").glob("*.py")] + [str(ROOT / "core" / "invariants.py"), str(ROOT / "core" / "protocol.py")],
    "formation": [str(ROOT / "seal" / "formation.py")],
    "body_form": [str(ROOT / "seal" / "body_form.py")],
    "stub": [str(ROOT / "tests" / "stub.py")],
    "core_aux": [str(ROOT / "core" / f) for f in ("six_slot.py", "state_machine.py", "observer.py", "engine_ops.py", "hash.py")],
    "terminal": [str(ROOT / "terminal" / "server.py")],
}


def count(path: str) -> int:
    """非空、非注释、非 docstring 行数。"""
    source = Path(path).read_text(encoding="utf-8")
    tree = ast.parse(source)
    doc_lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            body = getattr(node, "body", [])
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                doc_lines.update(range(body[0].lineno, (body[0].end_lineno or body[0].lineno) + 1))
    total = 0
    for lineno, line in enumerate(source.splitlines(), 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        if lineno in doc_lines:
            continue
        total += 1
    return total


def report() -> dict[str, dict[str, int | None]]:
    out: dict[str, dict[str, int | None]] = {}
    for group, paths in FILES.items():
        budget, label = BUDGETS[group]
        total = sum(count(p) for p in paths)
        out[group] = {"lines": total, "budget": budget, "over": bool(budget is not None and total > budget), "label": label}
    return out


def main() -> int:
    rows = report()
    failed = False
    for group, row in rows.items():
        status = "OK" if not row["over"] else "OVER"
        failed = failed or bool(row["over"])
        budget = "常数(无死数)" if row["budget"] is None else f"≤{row['budget']}"
        print(f"{status:>4}  {group:<10} {row['lines']:>5} 行  {budget:<12} {row['label']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
