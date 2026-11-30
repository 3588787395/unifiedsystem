# -*- coding: utf-8 -*-
"""钩子安装器（任务 14，P1-14，doc C §7.4:315）。

把 hooks/pre-commit 与 hooks/verify_staged.py 二进制拷贝进当前仓库的
.git/hooks/：
- 幂等：文件已是最新则跳过；更新钩子源码后重跑本脚本即可覆盖刷新；
- 不改任何 git 配置（不动 core.hooksPath，不碰全局）；
- 撤销：python hooks/install.py --uninstall 移除两份安装文件。

用法：
    python hooks/install.py              # 安装/刷新到当前仓库 .git/hooks/
    python hooks/install.py --uninstall  # 移除安装的 pre-commit 与 verify_staged.py

安装后任意 git commit 都会先核验暂存区生成物；未安装时钩子不生效。
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

HOOK_NAMES = ("pre-commit", "verify_staged.py")


def _git_dir() -> Path:
    proc = subprocess.run(
        ["git", "rev-parse", "--absolute-git-dir"], capture_output=True
    )
    if proc.returncode != 0:
        raise SystemExit(
            "[安装] 当前目录不在 git 仓库内（git rev-parse 失败）。"
            "请在仓库中运行：python hooks/install.py"
        )
    return Path(proc.stdout.decode("utf-8", "surrogateescape").strip())


def main(argv) -> int:
    git_dir = _git_dir()
    src_dir = Path(__file__).resolve().parent
    dst_dir = git_dir / "hooks"
    if "--uninstall" in argv:
        removed = []
        for name in HOOK_NAMES:
            dst = dst_dir / name
            if dst.is_file():
                dst.unlink()
                removed.append(name)
        print(
            "[安装] 已从 %s 移除：%s" % (dst_dir, "、".join(removed) or "（无）")
        )
        return 0
    dst_dir.mkdir(parents=True, exist_ok=True)
    for name in HOOK_NAMES:
        src = src_dir / name
        if not src.is_file():
            raise SystemExit("[安装] 缺少源文件 %s" % src)
        dst = dst_dir / name
        if dst.is_file() and dst.read_bytes() == src.read_bytes():
            print("[安装] %s 已是最新（幂等，跳过）" % dst)
            continue
        shutil.copyfile(src, dst)
        os.chmod(dst, 0o755)  # Windows 不需要执行位；POSIX 需要。
        print("[安装] %s ← %s" % (dst, src))
    print(
        "[安装] 完成。此后 git commit 将先核验暂存区生成物；"
        "卸载：python hooks/install.py --uninstall"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
