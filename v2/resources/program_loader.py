"""声明式 Program 资源加载（资源线 → 解释器）。

资源单元字段固定（v11.0 §6.1 / v12.0 I8）：
    key, kind, version, paramSchema, provides, requires, selfTest, describe
资源文件是 YAML/JSON 数据；program 内嵌声明式 Program，不含 Python 代码。
本模块不 import 业务算子库，也不依赖引擎内部。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import threading

import yaml

from ..core.interpreter import CompiledProgram, compile_program
from ..core.program_schema import ProgramValidationError, validate_program

RESOURCE_KINDS = frozenset({"OperatorResource", "TemplateResource", "SchemaResource", "StreamContractResource", "RuleResource"})
RESOURCE_KEYS = frozenset({"key", "kind", "version", "provides", "requires", "selfTest", "describe", "program"})
PROTOCOL_FIELDS = ("key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe")


class ProgramResourceError(ValueError):
    code = "RES-PROGRAM-01"


@dataclass(frozen=True)
class ProgramResource:
    key: str
    kind: str
    version: str
    provides: tuple[str, ...]
    requires: tuple[str, ...]
    self_test: tuple[Any, ...]
    describe: str
    program: dict[str, Any]
    source: str

    @property
    def param_schema(self) -> dict[str, Any]:
        return self.program.get("paramSchema", {})

    def protocol_view(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "version": self.version,
            "paramSchema": self.param_schema,
            "provides": list(self.provides),
            "requires": list(self.requires),
            "selfTest": list(self.self_test),
            "describe": self.describe,
        }


# 资源解析缓存：按（解析后路径、inode、mtime_ns、size）签名命中；文件内容一变签名即变，自动重读。
# 仅缓存成功解析并校验的不可变 ProgramResource，坏资源每次都会重新解析并抛出同样的错误。
_RESOURCE_CACHE: dict[tuple[str, int, int, int], ProgramResource] = {}
_RESOURCE_CACHE_LOCK = threading.Lock()


def _resource_signature(p: Path) -> tuple[str, int, int, int] | None:
    try:
        st = p.stat()
    except OSError:
        return None
    return (str(p.resolve()), st.st_ino, st.st_mtime_ns, st.st_size)


def load_program_resource(path: str | Path) -> ProgramResource:
    p = Path(path)
    sig = _resource_signature(p)
    if sig is not None:
        with _RESOURCE_CACHE_LOCK:
            cached = _RESOURCE_CACHE.get(sig)
        if cached is not None:
            return cached
    try:
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise ProgramResourceError(f"资源 YAML 无法解析: {p.name}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ProgramResourceError(f"资源文件必须是对象: {p.name}")
    missing = [k for k in RESOURCE_KEYS if k not in raw]
    if missing:
        raise ProgramResourceError(f"资源缺字段: {missing} ({p.name})")
    extra = set(raw) - RESOURCE_KEYS
    if extra:
        raise ProgramResourceError(f"资源出现未知字段: {sorted(extra)} ({p.name})")
    key = raw["key"]
    kind = raw["kind"]
    version = raw["version"]
    if not isinstance(key, str) or not key:
        raise ProgramResourceError("资源 key 必须是非空字符串")
    if kind not in RESOURCE_KINDS:
        raise ProgramResourceError(f"未知资源 kind: {kind!r}")
    if not isinstance(version, str) or not version:
        raise ProgramResourceError("资源 version 必须是非空字符串")
    provides = raw["provides"]
    requires = raw["requires"]
    if not isinstance(provides, list) or not all(isinstance(x, str) and x for x in provides):
        raise ProgramResourceError("provides 必须是非空字符串数组")
    if not isinstance(requires, list) or not all(isinstance(x, str) and x for x in requires):
        raise ProgramResourceError("requires 必须是非空字符串数组")
    self_test = raw["selfTest"]
    if not isinstance(self_test, list):
        raise ProgramResourceError("selfTest 必须是数组")
    describe = raw["describe"]
    if not isinstance(describe, str) or not describe:
        raise ProgramResourceError("describe 必须是非空字符串")
    program = raw["program"]
    if not isinstance(program, dict):
        raise ProgramResourceError("program 必须是对象")
    # 资源加载期做结构校验；不绑定具体调用参数/折叠子体（由 body 编译期绑定）
    validate_program(program, declared_outputs=provides, folded_children=None)
    res = ProgramResource(key=key, kind=kind, version=version, provides=tuple(provides),
                          requires=tuple(requires), self_test=tuple(self_test),
                          describe=describe, program=program, source=p.name)
    if sig is not None:
        with _RESOURCE_CACHE_LOCK:
            _RESOURCE_CACHE[sig] = res
    return res


def compile_program_resource(resource: ProgramResource, *, params: dict[str, Any] | None,
                             body_id: str, declared_outputs: list[str] | tuple[str, ...],
                             folded_children: list[str] | tuple[str, ...] = ()) -> CompiledProgram:
    if not isinstance(resource, ProgramResource):
        raise TypeError("compile_program_resource 只接受 ProgramResource")
    extra_outputs = set(declared_outputs) - set(resource.provides)
    if extra_outputs:
        raise ProgramValidationError("RES-PROGRAM-02", f"统一体声明了资源未 provides 的输出流: {sorted(extra_outputs)}", "declared_outputs")
    return compile_program(resource.program, params=params, body_id=body_id,
                           declared_outputs=declared_outputs, folded_children=folded_children)


class ProgramLibrary:
    """按目录扫描声明式 Program 资源；key 唯一，坏资源加载即拒绝。"""

    def __init__(self, directory: str | Path) -> None:
        self.directory = Path(directory)
        self._by_key: dict[str, ProgramResource] = {}
        for path in sorted(self.directory.glob("*.y*ml")):
            res = load_program_resource(path)
            if res.key in self._by_key:
                raise ProgramResourceError(f"资源 key 重复: {res.key} ({self._by_key[res.key].source} / {res.source})")
            self._by_key[res.key] = res

    def keys(self) -> list[str]:
        return sorted(self._by_key)

    def get(self, key: str) -> ProgramResource:
        if key not in self._by_key:
            raise KeyError(f"Program 资源不在库中: {key}")
        return self._by_key[key]

    def compile(self, key: str, *, params: dict[str, Any] | None, body_id: str,
                declared_outputs: list[str] | tuple[str, ...],
                folded_children: list[str] | tuple[str, ...] = ()) -> CompiledProgram:
        return compile_program_resource(self.get(key), params=params, body_id=body_id,
                                        declared_outputs=declared_outputs, folded_children=folded_children)
