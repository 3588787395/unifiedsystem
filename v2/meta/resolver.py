"""fnRef 解析器（元统一体一侧）：只依赖资源协议，不依赖任何具体资源实现。

v14.0 §2.3 依赖白名单：元统一体只允许依赖 `resource.protocol`
（按引用 lookup 的接口），**不允许** import 具体算子库。
具体实现由结界外的 `runtime/program_spawn.py` 注入 ResourceLoader 提供。
资源协议 8 方法（v11.0 §6.1 / 设计真源 549a15:414-415）：
    key / kind / version / paramSchema / provides / requires / selfTest / describe
"""
from __future__ import annotations

from typing import Any, Callable, Protocol


class ResourceProtocol(Protocol):
    """资源协议 8 方法 + 兼容查找接口（元统一体只认识这个接口）。"""

    def lookup(self, fn_ref: str) -> Callable[..., Any]: ...
    def keys(self) -> list[str]: ...
    def key(self, fn_ref: str) -> str: ...
    def kind(self, fn_ref: str) -> str: ...
    def version(self, fn_ref: str) -> str: ...
    def paramSchema(self, fn_ref: str) -> dict[str, Any]: ...
    def provides(self, fn_ref: str) -> list[str]: ...
    def requires(self, fn_ref: str) -> list[str]: ...
    def selfTest(self, fn_ref: str) -> Any: ...
    def describe(self, fn_ref: str) -> dict[str, Any]: ...


class ResolutionError(KeyError):
    """fnRef 不在资源线内、版本不符或资源协议不满足。"""


def split_resource_ref(ref: str) -> tuple[str, str | None]:
    """解析 `key@version`（版本锁定）；返回 (key, version|None)。"""
    if not isinstance(ref, str) or not ref.strip():
        raise ResolutionError("资源引用必须是非空字符串")
    text = ref.strip()
    if "@" not in text:
        return text, None
    key, _, version = text.rpartition("@")
    if not key or not version:
        raise ResolutionError(f"非法资源引用: {ref!r}（应为 key@version）")
    return key, version


class Resolver:
    def __init__(self, loader: ResourceProtocol | None = None) -> None:
        self.loader = loader
        self._bound: dict[str, Callable[..., Any]] = {}

    def bind(self, fn_ref: str, impl: Callable[..., Any]) -> None:
        """常驻资源（元统一体/显示终端）由编排层直接绑定。"""
        self._bound[fn_ref] = impl

    def _require_loader(self) -> ResourceProtocol:
        if self.loader is None:
            raise ResolutionError("无资源加载器，无法解析资源")
        return self.loader

    def resolve(self, fn_ref: str) -> Callable[..., Any]:
        if fn_ref in self._bound:
            return self._bound[fn_ref]
        key, version = split_resource_ref(fn_ref)
        if version is not None and self.loader is not None:
            try:
                actual = self.loader.version(key)
            except KeyError as exc:
                raise ResolutionError(str(exc)) from exc
            except NotImplementedError:
                actual = None
            if actual is not None and str(actual) != version:
                raise ResolutionError(f"资源版本不符: {key} 需要 {version}，资源线为 {actual}")
        if self.loader is None:
            raise ResolutionError(f"无资源加载器，无法解析: {fn_ref}")
        try:
            return self.loader.lookup(key if version is not None else fn_ref)
        except KeyError as exc:
            raise ResolutionError(str(exc)) from exc

    def describe(self, fn_ref: str) -> dict[str, Any]:
        key, version = split_resource_ref(fn_ref)
        loader = self._require_loader()
        try:
            row = loader.describe(key)
        except KeyError as exc:
            raise ResolutionError(str(exc)) from exc
        if version is not None and str(row.get("version")) != version:
            raise ResolutionError(f"资源版本不符: {key} 需要 {version}，资源线为 {row.get('version')}")
        required = ("key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe")
        missing = [f for f in required if f not in row]
        if missing:
            raise ResolutionError(f"资源协议 8 方法缺字段: {missing}")
        return row

    def resource_protocol(self, fn_ref: str) -> dict[str, Any]:
        row = self.describe(fn_ref)
        return {f: row[f] for f in ("key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe")}

    # 8 方法便捷代理（供元统一体/校验器按协议调用）
    def key(self, fn_ref: str) -> str:
        return str(self.describe(fn_ref)["key"])

    def kind(self, fn_ref: str) -> str:
        return str(self.describe(fn_ref)["kind"])

    def version(self, fn_ref: str) -> str:
        return str(self.describe(fn_ref)["version"])

    def paramSchema(self, fn_ref: str) -> dict[str, Any]:
        return dict(self.describe(fn_ref)["paramSchema"])

    def provides(self, fn_ref: str) -> list[str]:
        return list(self.describe(fn_ref)["provides"])

    def requires(self, fn_ref: str) -> list[str]:
        return list(self.describe(fn_ref)["requires"])

    def selfTest(self, fn_ref: str) -> Any:
        return self.describe(fn_ref)["selfTest"]
