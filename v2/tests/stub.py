"""测试统一体 · 最小元测试桩（≤100 行）。

只做一件事：验证“被测测试统一体在已知正确/错误输入上给出正确/错误结果”。
不递归测试自己——它是递归基线（v13.0 §5.4）。
"""
from __future__ import annotations

from typing import Any, Callable

Outcome = dict[str, Any]


def case(name: str, given: Any, expect_ok: bool, run: Callable[[Any], Outcome]) -> dict[str, Any]:
    """一个元测试用例：给定输入 → 跑 → 断言 ok 与期望一致。"""
    try:
        result = run(given)
        ok = bool(result.get("ok"))
        detail = result.get("rules") or result.get("problems") or ""
    except Exception as exc:  # 抛异常也算“给了错误答案”
        ok = False
        detail = f"异常: {exc}"
    passed = ok is expect_ok
    return {"case": name, "expected_ok": expect_ok, "actual_ok": ok, "detail": detail, "passed": passed}


def metatest(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """元测试汇总：全过才算桩有效。"""
    passed = sum(1 for c in cases if c["passed"])
    return {
        "ok": passed == len(cases) and bool(cases),
        "passed": passed,
        "total": len(cases),
        "false_positive": [c["case"] for c in cases if c["expected_ok"] is True and c["actual_ok"] is False],
        "false_negative": [c["case"] for c in cases if c["expected_ok"] is False and c["actual_ok"] is True],
        "cases": cases,
    }


def expect_violation(run: Callable[[Any], Outcome], given: Any, rule: str) -> Outcome:
    """断言给定输入必须以指定规则号失败。"""
    result = run(given)
    ok = (not result["ok"]) and rule in result.get("rules", [])
    return {**result, "ok": ok, "expected_rule": rule}
