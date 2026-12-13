"""fnRef 解析器（元统一体一侧）：只依赖资源协议，不依赖任何具体资源实现。

v14.0 §2.3 依赖白名单：元统一体只允许依赖 `resource.protocol`
（按引用 lookup 的接口），**不允许** import 具体算子库。
具体实现由结界外的 `runtime/spawn.py` 注入 ResourceLoader 提供。
"""
from __future__ import annotations

from typing import Any, Callable, Protocol


class ResourceProtocol(Protocol):
    """资源协议（v11.0 §6.1 ResourceProtocol）：元统一体只认识这个接口。"""

    def lookup(self, fn_ref: str) -> Callable[..., Any]: ...

    def keys(self) -> list[str]: ...


class ResolutionError(KeyError):
    """fnRef 不在资源线内。"""


class Resolver:
    def __init__(self, loader: ResourceProtocol | None = None) -> None:
        self.loader = loader
        self._bound: dict[str, Callable[..., Any]] = {}

    def bind(self, fn_ref: str, impl: Callable[..., Any]) -> None:
        """常驻资源（元统一体/显示终端）由编排层直接绑定。"""
        self._bound[fn_ref] = impl

    def resolve(self, fn_ref: str) -> Callable[..., Any]:
        if fn_ref in self._bound:
            return self._bound[fn_ref]
        if self.loader is None:
            raise ResolutionError(f"无资源加载器，无法解析: {fn_ref}")
        try:
            return self.loader.lookup(fn_ref)
        except KeyError as exc:
            raise ResolutionError(str(exc)) from exc
