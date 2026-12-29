"""元统一体门面：新常数内核实现见 program_meta.py（G1–G6 纯配置管线）。

此文件仅保留旧接口兼容类 MetaBody，具体遗留表面委托给 legacy_meta_surface.py；
新架构不依赖此兼容层，也不以它的渲染/生成结果作为验收依据。
"""
from __future__ import annotations

from .legacy_meta_surface import LegacyMetaSurface, _gate_rows

__all__ = ["MetaBody", "_gate_rows"]


class MetaBody(LegacyMetaSurface):
    """旧接口兼容门面；新架构使用 ProgramMeta(config_dir).pipeline()。"""
