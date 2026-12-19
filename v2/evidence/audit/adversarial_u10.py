"""对抗性自检（U10/U11/U12/U13）：把每条判据故意改坏，看测试是否真的抓到。

审核的标准批评：我总用单元测试/快照宣布收口。所以这里不是「再多写几个用例」，
而是**破坏实现**，要求测试必须变红；有几条破坏就有几条必须变红。
任何一条破坏后测试仍然全绿 = 该判据没有被测住，脚本判 FAIL。

用后即删（临时脚本，不入库）。
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLI = ROOT / "v2" / "cli.py"
TIMER = ROOT / "v2" / "engine" / "timer.py"
CANVAS = ROOT / "v2" / "meta" / "canvas.py"

# (说明, 文件, 原文, 替换)
SABOTAGES: list[tuple[str, Path, str, str]] = [
    (
        "判据1 去掉 3s 时间维度（回到「此刻 out=0 就算异常」）",
        CLI,
        "        if held >= IN_NO_OUT_HOLD:",
        "        if held >= 0.0:",
    ),
    (
        "判据1 去掉「必须能产出」前置（纯汇也报）",
        CLI,
        "    if produce and inn > 0 and out == 0:",
        "    if inn > 0 and out == 0:",
    ),
    (
        "判据3 去掉「输出>0」前置（从未产出也报断流 = meta.self 假红点）",
        CLI,
        "    if out > 0:\n        dead =",
        "    if True:\n        dead =",
    ),
    (
        "判据2 去掉定时器在跑前置（没定时也报空转）",
        CLI,
        "    if mine and inn == 0:",
        "    if inn == 0:",
    ),
    (
        "判据2 去掉 3s 防抖动",
        CLI,
        "        if held_idle >= TIMER_IDLE_HOLD:",
        "        if held_idle >= 0.0:",
    ),
    (
        "判据4 改成永不触发",
        CLI,
        "            rules[_rule_name(4)] = True",
        "            rules[_rule_name(4)] = False",
    ),
    (
        "判据5 不看真实 C3 证据，写死永不触发",
        CLI,
        "    if six and six.get(\"C3_测试通过\") is False:",
        "    if False:",
    ),
    (
        "判据6 去掉超期时间维度",
        CLI,
        "        if held_late >= TIMER_LATE_HOLD:",
        "        if held_late >= 0.0:",
    ),
    (
        "严重度：把警告也报成错误（红黄不分）",
        CLI,
        '        "severity": SEVERITY_ERROR if any(rules[k] for k in ERROR_RULES) else SEVERITY_WARN,',
        '        "severity": SEVERITY_ERROR,',
    ),
    (
        "计时器归零：输出恢复后不重置（残留旧起点）",
        CLI,
        '    else:\n        watch.pop("in_no_out_since", None)\n',
        "    else:\n        pass\n",
    ),
    (
        "引擎观测：running 把触发时刻推远（超期永远不成立）",
        TIMER,
        '"running": [(i[2], i[3], i[0]) for i in self._heap]',
        '"running": [(i[2], i[3], i[0] + 1e18) for i in self._heap]',
    ),
    (
        "引擎观测：running 永远空（定时判据全部失明）",
        TIMER,
        '"running": [(i[2], i[3], i[0]) for i in self._heap]',
        '"running": []',
    ),
    (
        "画布：警告也画成红色（黄框消失）",
        CANVAS,
        '        colour = "#e74c3c" if error else "#e0b341"',
        '        colour = "#e74c3c"',
    ),
    (
        "画布：异常框永不绘制（画布变瞎）",
        CANVAS,
        "    if anomaly:\n        error = anomaly.get(\"severity\") == \"错误\"",
        "    if False:\n        error = anomaly.get(\"severity\") == \"错误\"",
    ),
    (
        "画布：断流标记永不绘制",
        CANVAS,
        'def broken_link_primitives(src: str, stream: str, a: tuple[float, float]) -> list[dict[str, Any]]:',
        'def broken_link_primitives(src: str, stream: str, a: tuple[float, float]) -> list[dict[str, Any]]:\n    if True:\n        return []',
    ),
]

# 端到端探针（真实引擎 → 元统一体 → 画布图元），破坏后必须整条链路变红
E2E = ROOT / "v2" / "evidence" / "audit" / "u9_e2e.py"


def run_e2e() -> bool:
    proc = subprocess.run([sys.executable, str(E2E)], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode == 0

TESTS = ["v2/tests/test_anomaly_rules.py"]


def run_tests() -> bool:
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *TESTS, "-q", "-x", "--no-header", "-p", "no:cacheprovider"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode == 0


def main() -> int:
    if not run_tests():
        print("基线就是红的：先修基线，对抗自检无意义")
        return 1
    print(f"基线: 绿（{len(TESTS)} 个文件）\n")
    survived: list[str] = []
    try:
        for index, (label, path, old, new) in enumerate(SABOTAGES, 1):
            original = path.read_bytes()
            text = original.decode("utf-8")
            if text.count(old) != 1:
                print(f"[{index:02d}] 跳过（锚点出现 {text.count(old)} 次，非 1）: {label}")
                survived.append(f"{label}（锚点失效，破坏未生效）")
                continue
            try:
                path.write_bytes(text.replace(old, new).encode("utf-8"))
                # 单元测试抓到 或 端到端探针抓到，都算抓到（画布破坏只能靠 E2E）
                caught = (not run_tests()) or (not run_e2e())
            finally:
                path.write_bytes(original)
            print(f"[{index:02d}] {'抓到 ✓' if caught else '漏过 ✗'}  {label}")
            if not caught:
                survived.append(label)
    finally:
        for path in {p for _, p, _, _ in SABOTAGES}:
            subprocess.run(["git", "diff", "--quiet", "--", str(path.relative_to(ROOT))], cwd=ROOT)
    print()
    if survived:
        print(f"FAIL：{len(survived)} 条破坏未被测试抓到 →")
        for item in survived:
            print(f"  - {item}")
        return 1
    print(f"PASS：{len(SABOTAGES)}/{len(SABOTAGES)} 条破坏全部被测试抓到")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
