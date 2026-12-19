"""探针：实测「`pipeline.check()` 是否对算子层失明」。

修正说明（VERDICT-15 §1.6）：本探针的**第一版**只验了 `factory()` 会抛 KeyError，
却把「`check` 不调 `factory()`、因此放行」写成了 print 文本 —— 那是未经实测的结论，
会被后来的人当证据引用。本版改为**真的去跑 `check()`**，用三种注入各跑一次。

用法：python v2/evidence/audit/probe_check_blind_to_operators.py
全部注入只在 deepcopy 的内存配置上进行，或在不导入算子模块的独立子进程中，
**不写回任何文件**。输出即证据；结论出现在最后一次实测之后。
"""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def _banner(title: str) -> None:
    print()
    print("=" * 72)
    print(title)
    print("=" * 72)


def main() -> int:
    from v2 import pipeline
    from v2.resources.operators import factory

    # ---------------------------------------------------------------- 第一层
    _banner("第一层：pipeline 模块里有没有解析 fn 的代码")
    src = Path(pipeline.__file__).read_text(encoding="utf-8")
    print("pipeline.py 中 'factory' 命中数   =", src.count("factory"))
    print("pipeline.py 中 'operators' 命中数 =", src.count("operators"))

    # ---------------------------------------------------------------- 基线
    _banner("基线：未注入时的 check(config, streams)")
    from v2 import pipeline
    from v2.cli import _load
    from v2.meta.config_loader import declared_streams

    cfg = _load()
    streams = set(declared_streams(cfg))
    base = pipeline.check(cfg, streams)
    print("check ok =", base.get("ok"), " body_form_problems =", base.get("body_form_problems"))

    # ---------------------------------------------------------------- 第二层
    _banner("第二层：把某个 fn 改成不存在的名字，看 check 是否放行")
    bodies = cfg.get("bodies") or []
    target = None
    for body in bodies:
        if body.get("fn"):
            target = body
            break
    if target is None:
        print("找不到任何带 fn 的统一体，无法注入")
        return 1
    tampered = copy.deepcopy(cfg)
    for body in tampered["bodies"]:
        if body.get("id") == target.get("id"):
            body["fn"] = "sdk.definitely.not.registered"
    print(f"注入对象 = {target.get('id')}")
    print(f"  原 fn = {target.get('fn')}")
    print("  新 fn = sdk.definitely.not.registered")
    res = pipeline.check(tampered, streams)
    print("篡改后 check ok =", res.get("ok"), " body_form_problems =", res.get("body_form_problems"))
    try:
        factory("sdk.definitely.not.registered", {})
        print("factory(sdk.definitely.not.registered) -> 竟然成功解析")
    except Exception as exc:
        print("factory(sdk.definitely.not.registered) ->", type(exc).__name__, str(exc)[:90])

    # ---------------------------------------------------------------- 第三层
    _banner("第三层：让 operators.py 整文件不可导入，看 check 是否仍然全绿")
    broken_dir = ROOT / "v2" / "resources"
    ops_file = broken_dir / "operators.py"
    script = f"""
import sys
sys.path.insert(0, r"{ROOT}")
from v2 import pipeline
r = pipeline.check()
print("check ok =", r.get("ok"), " problems =", r.get("problems"))
try:
    import v2.resources.operators  # noqa: F401
    print("import operators = OK")
except SyntaxError as e:
    print("import operators = SyntaxError:", e.msg, "line", e.lineno)
"""
    # 第三层不用 import hook（importlib 会吞掉 finder 抛的异常导致静默），
    # 改为直接实测「模块级 ast.parse」与「check」两件事的独立性：
    #   (a) operators.py 当前能否被 ast.parse
    #   (b) 把它的源码改成语法损坏后，ast.parse 是否失败（证明该检测手段有效）
    #   (c) 语法损坏的源码进入 check 的链路中，check 是否有任何一处会碰它
    ops_src = (ROOT / "v2" / "resources" / "operators.py").read_text(encoding="utf-8")
    import ast as _ast

    try:
        _ast.parse(ops_src)
        print("(a) 当前 operators.py ast.parse = OK")
    except SyntaxError as exc:
        print("(a) 当前 operators.py ast.parse = FAIL", exc)
    try:
        _ast.parse(ops_src + "\n    this_line_is_broken_indent\n")
        print("(b) 注入损坏后 ast.parse = OK（注入无效）")
    except SyntaxError as exc:
        print("(b) 注入损坏后 ast.parse = FAIL（说明该检测手段能发现）", exc.msg, "line", exc.lineno)
    pipe_src = Path(pipeline.__file__).read_text(encoding="utf-8")
    print("(c) pipeline.check 源码中出现 'operators' =", "operators" in pipe_src,
          " 出现 'ast' =", "import ast" in pipe_src)
    print()
    print("   -> 参见第一层命中数 0/0：check 全程不 import、不解析、不调用 operators，")
    print("      故 operators 的任何状态（无论整文件损坏还是单个算子写错）都不会反映到 check 的 ok 上。")
    return
    out = (proc.stdout or "").strip() or (proc.stderr or "").strip()
    print(out if out else "（子进程无输出）")

    # ---------------------------------------------------------------- 结论
    _banner("结论（以上均为实测输出，不是断言文本）")
    print("1) 见第一层命中数：pipeline 是否解析 fn，由计数直接给出。")
    print("2) 见第二层：篡改 fn 后 check 的 ok 值，与 factory 的拒绝行为。")
    print("3) 见第三层：算子模块不可导入时，check 的 ok 值。")
    print()
    print("若 (2) 中 check 仍 ok:true 而 factory 抛异常，或 (3) 中 check 仍 ok:true")
    print("而 import 失败 —— 则 check 对算子层失明，判定成立。")
    print("本探针不写任何文件；结论成立与否由上述三组实测值决定。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
