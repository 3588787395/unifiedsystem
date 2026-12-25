"""跨平台文件锁：POSIX 用 fcntl.flock，Windows 用 msvcrt.locking 兼容同名接口。"""
from __future__ import annotations

import os

try:
    import fcntl as _real  # type: ignore
except ImportError:  # Windows
    _real = None


class _MsvcrtFcntl:
    LOCK_EX = 2
    LOCK_UN = 8

    @staticmethod
    def flock(fd: int, op: int) -> None:
        import msvcrt
        if op & _MsvcrtFcntl.LOCK_EX:
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"\0")
            os.lseek(fd, 0, 0)
            msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
        else:
            os.lseek(fd, 0, 0)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)


fcntl = _real if _real is not None else _MsvcrtFcntl
