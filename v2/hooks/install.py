"""安装 v2 预提交钩子：与旧钩子**串联**，不替换。

安装后的 .git/hooks/pre-commit 依次执行：
    1. 旧体系钩子（若存在）—— 核验旧生成物
    2. v2 钩子             —— 核验 v2 结界与生成物
任一失败即拒绝提交。

旧钩子文件原样保留为 .git/hooks/pre-commit.legacy，不改一字。

用法：
    python v2/hooks/install.py            # 安装
    python v2/hooks/install.py --uninstall # 还原
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent
GIT_DIR = Path(subprocess.run(["git", "rev-parse", "--git-dir"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip() or ".git")
if not GIT_DIR.is_absolute():
    GIT_DIR = REPO / GIT_DIR
HOOKS = GIT_DIR / "hooks"
TARGET = HOOKS / "pre-commit"
LEGACY = HOOKS / "pre-commit.legacy"
MARKER = "# v2-chain"


def install() -> int:
    src = ROOT / "hooks" / "pre-commit"
    data = src.read_bytes()
    if b"\r\n" in data:
        print("拒绝安装：v2/hooks/pre-commit 含 CRLF（shebang 对行尾敏感）")
        return 1
    HOOKS.mkdir(parents=True, exist_ok=True)
    v2_target = HOOKS / "pre-commit.v2"
    shutil.copyfile(src, v2_target)
    v2_target.chmod(0o755)

    existing = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
    if MARKER in existing:
        print("v2 钩子已安装（链式），无需重复安装")
        return 0
    if TARGET.exists() and existing.strip():
        shutil.copyfile(TARGET, LEGACY)
        LEGACY.chmod(0o755)
        print(f"旧钩子已保留为 {LEGACY.name}")
    chain = (
        "#!/bin/sh\n"
        "# 本文件由 v2/hooks/install.py 生成：串联旧钩子与 v2 钩子。请勿手改。\n"
        f"{MARKER}\n"
        "dir=$(dirname -- \"$0\")\n"
        "if [ -f \"$dir/pre-commit.legacy\" ]; then\n"
        "  sh \"$dir/pre-commit.legacy\"\n"
        "  rc=$?\n"
        "  if [ $rc -ne 0 ]; then exit $rc; fi\n"
        "fi\n"
        "sh \"$dir/pre-commit.v2\"\n"
    )
    with TARGET.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(chain)
    TARGET.chmod(0o755)
    print(f"已安装: {TARGET}（旧钩子 → v2 钩子，串联）")
    return 0


def uninstall() -> int:
    if not TARGET.exists():
        print("未安装")
        return 0
    if MARKER not in TARGET.read_text(encoding="utf-8"):
        print("当前 pre-commit 不是 v2 链式钩子，不处理")
        return 1
    if LEGACY.exists():
        shutil.copyfile(LEGACY, TARGET)
        TARGET.chmod(0o755)
        LEGACY.unlink()
        print("已还原旧钩子")
    else:
        TARGET.unlink()
        print("已移除 v2 钩子")
    (HOOKS / "pre-commit.v2").unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(uninstall() if "--uninstall" in sys.argv else install())
