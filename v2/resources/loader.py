"""资源线加载器（resource.protocol 的具体实现）。

元统一体只依赖“按引用 lookup”的协议能力，不 import 任何具体算子库内容
（v14.0 §2.3 依赖白名单：只允许 resource.protocol，不允许 resources.operators 进 meta/）。
"""
from __future__ import annotations

from typing import Any, Callable


class ResourceLoader:
    """实现 resource.protocol：key → 可调用实现；参数按引用绑定。"""

    def __init__(self, runtime: dict[str, Any]) -> None:
        self.runtime = runtime
        self._params: dict[str, dict[str, Any]] = {}
        self._builtin: dict[str, Callable[[], Callable[..., Any]]] = {
            "meta.generator": lambda: self.runtime["meta"].fn,
            "terminal.display": lambda: self.runtime["terminal"].fn,
        }

    def bind_params(self, params_by_ref: dict[str, dict[str, Any]]) -> None:
        self._params.update(params_by_ref)

    def keys(self) -> list[str]:
        from .operators import RESOURCE_SCHEMAS

        return sorted({*self._builtin, *RESOURCE_SCHEMAS})

    def lookup(self, fn_ref: str) -> Callable[..., Any]:
        if fn_ref in self._builtin:
            return self._builtin[fn_ref]()
        from .operators import RESOURCE_SCHEMAS, factory

        if fn_ref in RESOURCE_SCHEMAS:
            return factory(fn_ref, self._params.get(fn_ref, {}))
        raise KeyError(f"fnRef 不在资源线: {fn_ref}")
