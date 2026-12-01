# -*- coding: utf-8 -*-
"""预提交核验器（任务 14，P1-14，doc C §7.4:315）：暂存区生成物手改检测。

由 hooks/pre-commit 调用（也可手动：python hooks/verify_staged.py）。
核验语义与 config.generate.verify_artifact 完全一致——直接 import 同一
函数，零重复实现；标记常量优先用 config.generate.GENERATED_MARK，
FALLBACK_MARK 仅在尚未触发 import 时预扫用（等价性由
tests/test_task14_hooks.py 钉死）。

流程：
1. 列出暂存变更（git diff --cached --name-only -z；git 2.43 在 unborn
   HEAD（初始提交前）同样列出已暂存文件，空结果再兜底 git ls-files
   --cached -z 全索引）；
2. 逐文件读暂存区内容（git cat-file blob :<path>）——核验的是将要提交
   的暂存树，不是工作区，故未暂存的工作区改动不会误报；
3. 内容含 // GENERATED - DO NOT EDIT 标记 → verify_artifact(text) 全量
   核验（头四行完整性 + // hash: 与头后内容 sha256 一致）；
4. 任一文件不通过 → 逐条列出路径与原因，exit 1 拒绝提交；全部通过
   exit 0；
5. fail-closed：git 或 config.generate 不可用时拒绝提交并说明原因。

检测边界（防错不防蓄意）：标记行被整体删除的文件不再被视为生成物，
蓄意改写头行者不受此钩子约束；删除检验已由任务 20 交付（
DefinitionStore.run_deletion_check——真删真恢复无回归门，doc C §7.4:320），
本钩子仍不做删除检验（预提交仅核验暂存生成物完整性）。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# 与 config.generate.GENERATED_MARK 一致（测试断言两者相等）。
# 单独声明是为了在触发 config.generate 的重量级 import（config.graph →
# bodies → engine/sdk/formulas/market）之前先做廉价预扫：暂存内容不含
# 任何标记时完全不加载生成器，普通提交零额外开销。
FALLBACK_MARK = "// GENERATED - DO NOT EDIT"

_RESOLVED = None  # (mark, verify_artifact) 缓存


def _git_out(args):
    proc = subprocess.run(["git"] + args, capture_output=True)
    return proc.returncode, proc.stdout, proc.stderr


def _decode(data: bytes) -> str:
    return data.decode("utf-8", "surrogateescape")


def _staged_paths():
    """暂存变更路径列表（unborn HEAD 安全）。"""
    rc, out, err = _git_out(["diff", "--cached", "--name-only", "-z"])
    if rc != 0:
        raise RuntimeError("git diff --cached 失败：%s" % _decode(err).strip())
    paths = [p for p in _decode(out).split("\x00") if p]
    if not paths:
        # 空 diff：初始提交前（unborn HEAD）已由上行覆盖；仍为空时兜底
        # 全索引（如 git commit --allow-empty 场景，重复核验无害且更严）。
        rc2, out2, err2 = _git_out(["ls-files", "--cached", "-z"])
        if rc2 != 0:
            raise RuntimeError("git ls-files 失败：%s" % _decode(err2).strip())
        paths = [p for p in _decode(out2).split("\x00") if p]
    return paths


def _staged_text(path: str):
    """暂存区文件文本；暂存删除或非 UTF-8（二进制）返回 None。"""
    rc, out, _err = _git_out(["cat-file", "blob", ":" + path])
    if rc != 0:
        return None
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _load_verifier():
    """导入 config.generate（verify_artifact 唯一语义来源），fail-closed。

    sys.path 候选依序：(1) 被核验仓库根（git rev-parse --show-toplevel，
    钩子 cwd 即仓库根）；(2) 本文件上两级（hooks/ 的父目录——源码部署
    或 .git/hooks 拷贝时的兜底）。任一候选导入成功即用并缓存。
    """
    global _RESOLVED
    if _RESOLVED is not None:
        return _RESOLVED
    candidates = []
    rc, out, _err = _git_out(["rev-parse", "--show-toplevel"])
    if rc == 0 and out.strip():
        candidates.append(Path(_decode(out).strip()))
    candidates.append(Path(__file__).resolve().parents[1])
    tried = []
    seen = set()
    for base in candidates:
        key = str(base).lower()
        if key in seen:
            continue
        seen.add(key)
        tried.append(str(base))
        sys.path.insert(0, str(base))
        try:
            from config.generate import GENERATED_MARK, verify_artifact
        except Exception:
            sys.path.remove(str(base))
            sys.modules.pop("config.generate", None)
            sys.modules.pop("config", None)
            continue
        _RESOLVED = (GENERATED_MARK, verify_artifact)
        return _RESOLVED
    raise RuntimeError(
        "无法导入 config.generate（尝试过仓库根：%s）。钩子需在含 "
        "config/generate.py 的仓库内运行；" % "；".join(tried)
    )


def main() -> int:
    try:
        paths = _staged_paths()
    except RuntimeError as exc:
        print("[钩子] %s 拒绝提交（fail-closed）。" % exc, file=sys.stderr)
        return 1
    # 廉价预扫：不含标记独立行的暂存内容不触发生成器 import。
    # 独立行判定（任务 20 收紧）：any(line == FALLBACK_MARK for line in
    # text.splitlines())——与 verify_artifact 头行语义对齐（首行全行相等），
    # 含标记字面量但非独立行的文件（如引用常量的源码）不再误触核验。
    texts = []
    for path in paths:
        text = _staged_text(path)
        if text is not None and any(line == FALLBACK_MARK for line in text.splitlines()):
            texts.append((path, text))
    if not texts:
        print("[钩子] 生成物核验通过：本次暂存不含生成物标记（pre-commit）。")
        return 0
    try:
        mark, verify_artifact = _load_verifier()
    except RuntimeError as exc:
        print("[钩子] %s 拒绝提交（fail-closed）。" % exc, file=sys.stderr)
        return 1
    if mark != FALLBACK_MARK:  # 等价性防线：标记漂移立即 fail-closed。
        print(
            "[钩子] 标记常量漂移（config.generate.GENERATED_MARK=%r != %r），"
            "拒绝提交（fail-closed，请同步 hooks/verify_staged.py）。" % (mark, FALLBACK_MARK),
            file=sys.stderr,
        )
        return 1
    failures = []
    for path, text in texts:
        result = verify_artifact(text)
        if not result.get("ok"):
            failures.append((path, result.get("reason") or "未知原因"))
    if failures:
        print("[钩子] 拒绝提交：检测到手改的生成物（doc C §7.4:315 预提交钩子）。", file=sys.stderr)
        for path, reason in failures:
            print("[钩子]   - %s：%s" % (path, reason), file=sys.stderr)
        print(
            "[钩子] 修复：不要直接编辑生成物——修改定义后经 config.generate 重新生成，再提交。",
            file=sys.stderr,
        )
        return 1
    print("[钩子] 生成物核验通过：%d 个标记文件（pre-commit）。" % len(texts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
