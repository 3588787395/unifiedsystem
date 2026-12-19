"""rvpk p20: S9 方案草案引文核对 + 替换文本语法编译检查（第 3 项）。

对应 proposals/S9-engine-change-A-B-options.md 的可验证工件：
1. 逐字核对草案 §4.1 / §4.2 引用的「原文」与 v2/tests/test_dashboard_view.py 实际内容一致
   （不匹配 = 草案引文不实，护栏①）。
2. 对草案 §4.1 / §4.2 给出的「替换文本」做 ast 语法编译检查（只编译，不写测试文件）。
**只读**：不写任何仓库文件（编译用内存 compile，临时文件走 tempfile）。
"""
from __future__ import annotations

import ast
import tempfile
from pathlib import Path

V2 = Path(__file__).resolve().parents[3]
TEST = V2 / "tests" / "test_dashboard_view.py"

ORIG_1 = '''    # (1) 接口层：订阅接口不接收背压策略
    params = list(inspect.signature(Bus.subscribe).parameters)
    assert params == ["self", "body_id", "stream_name"], params'''

ORIG_2 = '''    for i in range(10):
        b_drop.publish("s", {"i": i})
        b_block.publish("s", {"i": i})
    assert b_drop.stats()["s"]["dropped"] == 6
    assert b_block.stats()["s"]["dropped"] == 0
    assert b_drop.stats()["s"]["queued"] == b_block.stats()["s"]["queued"] == 4'''

NEW_1 = '''    # (1) 接口层：订阅接口不接收背压策略（S9 后仍钉住「背压只由流契约决定」语义）
    params = list(inspect.signature(Bus.subscribe).parameters)
    assert params == ["self", "body_id", "stream_name"], params
    assert "backpressure" not in params, params'''

NEW_2 = '''    for i in range(10):
        b_drop.publish("s", {"i": i})
        b_block.publish("s", {"i": i})
    # drop 策略：超出容量的消息被丢弃（dropped=6，queued=4）
    assert b_drop.stats()["s"]["dropped"] == 6
    # block 策略：超出容量不丢弃，改为背压命中（dropped=0，backpressure=6，queued=4）
    # 旧断言是 block 下 dropped==0；block 语义含「不丢弃」，dropped=0 仍成立——
    # 变化的是：补丁后 block 下 queued 仍为 4、新增 backpressure 计数口径（见 4.3）。
    assert b_block.stats()["s"]["dropped"] == 0
    assert b_drop.stats()["s"]["queued"] == b_block.stats()["s"]["queued"] == 4'''


def block(lines: list[str], start: int, count: int) -> str:
    return "\n".join(lines[start - 1:start - 1 + count])


def main() -> int:
    lines = TEST.read_text(encoding="utf-8").splitlines()
    print(f"TEST = {TEST}")
    print(f"总行数 = {len(lines)}")
    ok = True

    got1 = block(lines, 823, 3)
    got2 = block(lines, 860, 6)
    print()
    print("=" * 96)
    print("1) 引文逐字核对（草案「原文」vs 实际文件）")
    print("=" * 96)
    for label, got, want in (("§4.1 L823-825", got1, ORIG_1), ("§4.2 L860-865", got2, ORIG_2)):
        same = got.strip() == want.strip()
        ok &= same
        print(f"[{label}] 逐字一致 = {same}")
        if not same:
            print("  --- 实际 ---")
            for l in got.splitlines():
                print("  |" + l)
            print("  --- 草案引用 ---")
            for l in want.splitlines():
                print("  |" + l)

    print()
    print("=" * 96)
    print("2) 替换文本语法编译检查（编译通过 ≠ 测试通过；仅证语法有效）")
    print("=" * 96)
    for label, src in (("§4.1 替换", NEW_1), ("§4.2 替换", NEW_2)):
        # 包进函数体以便 compile（缩进已与函数体一致）
        wrapped = "def _draft_check():\n" + src + "\n"
        try:
            ast.parse(wrapped)
            print(f"[{label}] 语法 OK")
        except SyntaxError as exc:
            ok = False
            print(f"[{label}] 语法错误: {exc}")

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "draft.py"
        p.write_text("def _t():\n" + NEW_1 + "\n" + NEW_2 + "\n", encoding="utf-8")
        import py_compile
        try:
            py_compile.compile(str(p), doraise=True)
            print("[合并片段] py_compile OK")
        except py_compile.PyCompileError as exc:
            ok = False
            print(f"[合并片段] py_compile 失败: {exc}")

    print()
    print("=" * 96)
    print(f"结论：引文逐字一致 + 替换文本语法有效 = {ok}")
    print("边界：本探针只证「草案引文准确、替换文本语法可编译」；不证测试通过（需 S9 补丁入库后实测）。")
    print("（本探针只读：未写任何仓库文件。）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())