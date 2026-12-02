# -*- coding: utf-8 -*-
"""tests 包入口守卫（任务 2 / v3-7 spec §8 自定工程项：UTF-8 入口固化）。

全仓测试协议为 unittest discover（``PYTHONUTF8=1`` / ``python -X utf8``）；
GBK 控制台 1 失败 3 错误为环境敏感假红（复审报告 §3 在案，spec §1 基线）。
本守卫在包导入期检查 ``sys.flags.utf8_mode``（PYTHONUTF8=1 与 -X utf8 均
置 1）：非 1 即显式拒跑——中文原因写 stderr、flush 后 ``os._exit(2)``。

为何不是 ``raise SystemExit``：CPython 3.11 unittest loader 在收集期以裸
``except:``（Lib/unittest/loader.py:422/:455）吞掉模块导入期的一切异常
（含 SystemExit/KeyboardInterrupt），落 _FailedTest 后继续收集并照常运行
全电池——实测 raise 形态在 GBK 环境下电池照跑（240s 仍未完）。故守卫取
进程级硬拒：``os._exit`` 不经解释器异常层，收集层不可吞，退出码恒 2，
且先于任何测试执行。

纪律：
- 本文件不收集任何测试（discover 收集模式为 ``test_*.py``，__init__ 不
  匹配；模块计数不含本文件）；
- 不落 conftest.py（pytest 专属机制；仓库测试协议为零 conftest，spec §8）；
- 此为自定工程项，不构成任何文档条款达标判据（spec §8 措辞）。
"""

from __future__ import annotations

import os
import sys

UTF8_GUARD_PASSED = sys.flags.utf8_mode == 1

if not UTF8_GUARD_PASSED:
    _message = (
        "[tests] 拒绝运行：当前未启用 UTF-8 模式"
        "（sys.flags.utf8_mode=%d，须 PYTHONUTF8=1 或 python -X utf8 启动）。"
        "全仓测试协议：PYTHONUTF8=1 python -X utf8 -m unittest discover "
        "-s tests -p \"test_*.py\"（GBK 控制台存在环境敏感假红，"
        "复审报告 §3 在案；spec §8）。" % sys.flags.utf8_mode
    )
    try:
        sys.stderr.write(_message + "\n")
        sys.stderr.flush()
    except Exception:  # stderr 不可写不掩盖退出码
        pass
    os._exit(2)
