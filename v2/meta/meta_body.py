"""元统一体旧门面：新常数内核实现为 ProgramMeta（G1–G6 纯配置管线）。

此文件只保留兼容类名；不得导入旧 seal/ui 表面，也不承载旧业务实现。
"""
from __future__ import annotations

from .program_meta import ProgramMeta

__all__ = ["MetaBody"]


class MetaBody(ProgramMeta):
    """兼容门面：逻辑统一委托 ProgramMeta，不再继承旧 legacy 表面。"""
