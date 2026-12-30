"""浏览器测试环境：Chromium 路径由环境/探测确定，不在测试中硬编码；禁止静默 skip。"""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def chromium_path() -> str:
    env = os.environ.get("CHROMIUM_PATH")
    if env:
        p = Path(env)
        if p.exists():
            return str(p)
        raise RuntimeError(f"CHROMIUM_PATH 不存在: {env}")
    for candidate in ("/usr/local/bin/chromium", "/usr/bin/chromium", "/usr/bin/chromium-browser",
                      "/usr/bin/google-chrome"):
        if Path(candidate).exists():
            return candidate
    found = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")
    if not found:
        raise RuntimeError("未找到 Chromium；请设置 CHROMIUM_PATH（不得静默跳过浏览器测试）")
    return found
