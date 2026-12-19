"""探针：S1–S15 语义 / SC1–SC10 场景 的测试覆盖矩阵（实测，不靠声明）。

方法：
  1. 逐个测试文件解析出 `def test_*` 及其 docstring / 紧邻注释；
  2. 在 docstring/注释/文件头 docstring 里找 "S1".."S15" / "SC1".."SC10" 的**独立词**；
  3. 输出「语义 → 声称覆盖它的测试函数数 + 函数名」；
  4. 关键：S9 若命中 0 → 打印醒目结论（不得用「其他 14 项都过了」掩盖）。

用法：python v2/evidence/audit/s27-semantic-matrix.py
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"

SEMANTICS = {
    "S1": "事件信封+schema+订阅过滤",
    "S2": "定时源：TimerEvent 驱动产出，不到时无事件",
    "S3": "state 视图：订阅 delta，维护窗口/EntityStore",
    "S4": "激活与计算分离",
    "S5": "反馈环：显式延迟统一体打断",
    "S6": "内聚子体：复合统一体内部直接访问",
    "S7": "池角色：生命周期+PoolCommand+PoolEvent+定时",
    "S8": "快照+事件重放=字节一致",
    "S9": "背压：下游拥塞反压上游",
    "S10": "折叠/展开/提升/降合：内聚↔解耦语义等价",
    "S11": "跨统一体只能事件流：删除检验",
    "S12": "纯组织容器编译期消除，行为等价",
    "S13": "唯一定时器：先续订再发布，不返回 next_trigger",
    "S14": "模块开关零成本：关闭即不生成",
    "S15": "UI/无UI 同源：同一执行计划两种产物",
}
SCENARIOS = {
    "SC1": "定时源 5 分钟产出，计算算子只在产出时激活",
    "SC2": "因子窗口正确性（MA20 与手算一致）",
    "SC3": "池生命周期：候选→入池→停留→到期→离开",
    "SC4": "反馈环：信号→执行→绩效→延迟→信号，无死锁",
    "SC5": "快照+重放：任意时点快照，重放字节一致",
    "SC6": "定时序列：回测事件时间 vs 实盘 wall clock 一致",
    "SC7": "折叠/展开：池复合统一体两种粒度行为等价",
    "SC8": "删除检验：删视图/删延迟/删池，其余仍编译运行",
    "SC9": "模块开关：关 observe/view，产物无该模块代码",
    "SC10": "UI/无UI 同源：同一执行计划；快照互通",
}


def collect() -> list[dict]:
    rows = []
    for path in sorted(TESTS.glob("test_*.py")):
        text = path.read_text(encoding="utf-8")
        module_doc = (ast.get_docstring(ast.parse(text)) or "")
        lines = text.splitlines()
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                doc = ast.get_docstring(node) or ""
                start = node.lineno - 1
                # 取函数前 8 行注释作为上下文
                ctx = "\n".join(lines[max(0, start - 8):start])
                rows.append({
                    "file": path.name,
                    "name": node.name,
                    "doc": doc,
                    "ctx": ctx,
                    "module_doc": module_doc,
                    "span": f"{node.lineno}-{node.end_lineno}",
                })
    return rows


def hits(rows: list[dict], key: str) -> list[dict]:
    pat = re.compile(r"(?<![A-Za-z0-9])" + re.escape(key) + r"(?![0-9A-Za-z])")
    out = []
    for row in rows:
        hay = "\n".join([row["doc"], row["ctx"]])
        if pat.search(hay):
            out.append({**row, "where": "函数/docstring"})
        elif pat.search(row["module_doc"]):
            out.append({**row, "where": "模块 docstring（弱：可能不针对本函数）"})
    return out


def main() -> int:
    rows = collect()
    print(f"测试函数总数（test_*.py）= {len(rows)}")

    print("\n" + "=" * 96)
    print("§A 语义 S1–S15：有多少测试函数在其 docstring/注释里声称覆盖")
    print("=" * 96)
    zero = []
    for key, desc in SEMANTICS.items():
        got = hits(rows, key)
        strong = [g for g in got if g["where"].startswith("函数")]
        weak = [g for g in got if not g["where"].startswith("函数")]
        flag = "  ← 0 命中" if not got else ""
        print(f"{key:<5} {desc:<44} 强={len(strong):<3} 弱={len(weak):<3}{flag}")
        for g in strong[:4]:
            print(f"        · {g['file']}::{g['name']}  (L{g['span']})")
        if not got:
            zero.append(key)

    print("\n" + "=" * 96)
    print("§B 场景 SC1–SC10")
    print("=" * 96)
    zero_sc = []
    for key, desc in SCENARIOS.items():
        got = hits(rows, key)
        strong = [g for g in got if g["where"].startswith("函数")]
        weak = [g for g in got if not g["where"].startswith("函数")]
        flag = "  ← 0 命中" if not got else ""
        print(f"{key:<5} {desc:<46} 强={len(strong):<3} 弱={len(weak):<3}{flag}")
        for g in strong[:3]:
            print(f"        · {g['file']}::{g['name']}  (L{g['span']})")
        if not got:
            zero_sc.append(key)

    print("\n" + "=" * 96)
    print("§C 结论（只陈述实测，不做验收判定）")
    print("=" * 96)
    print(f"0 命中的语义 = {zero or '(无)'}")
    print(f"0 命中的场景 = {zero_sc or '(无)'}")
    print("注意：本矩阵只证明「测试里有没有人声称覆盖它」，不证明「覆盖得对不对」。")
    print("      docstring 命中 ≠ 断言成立；强/弱之分只表示该 id 出现在函数 docstring 还是只在模块头。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
