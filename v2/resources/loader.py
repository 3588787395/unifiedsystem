"""资源线加载器（resource.protocol 声明式实现）。

只按声明式 Program 资源（resources/programs/*.yaml）与两个常驻运行时内建入口解析；
不加载业务 Python，不回落 legacy operators/codegen_templates。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


class ResourceLoader:
    PROTOCOL_FIELDS = ("key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe")

    def __init__(self, runtime: dict[str, Any], artifacts_dir: str | Path | None = None,
                 programs_dir: str | Path | None = None) -> None:
        self.runtime = runtime
        self._params: dict[str, dict[str, Any]] = {}
        self._artifacts_dir = Path(artifacts_dir) if artifacts_dir else Path(__file__).resolve().parent.parent / "artifacts"
        self._programs_dir = Path(programs_dir) if programs_dir else Path(__file__).resolve().parent / "programs"
        self._programs = None
        if self._programs_dir.exists():
            from .program_loader import ProgramLibrary
            self._programs = ProgramLibrary(self._programs_dir)
        self._builtin: dict[str, Callable[[], Callable[..., Any]]] = {
            "meta.generator": lambda: self.runtime["meta"].fn,
            "terminal.display": lambda: self.runtime["terminal"].fn,
        }

    def program_keys(self) -> list[str]:
        return self._programs.keys() if self._programs is not None else []

    def program_resource(self, key: str) -> Any:
        if self._programs is None or key not in self._programs.keys():
            raise KeyError(f"声明式资源不存在: {key}")
        return self._programs.get(key)

    def program_protocol(self, key: str) -> dict[str, Any]:
        res = self.program_resource(key)
        row = res.protocol_view()
        row["selfTest"] = True
        return {f: row[f] for f in self.PROTOCOL_FIELDS}

    def compile_program_body(self, body: dict[str, Any]) -> Any:
        from ..core.program_runtime import ProgramBody
        fn_ref = str(body.get("fn") or "")
        resource = self.program_resource(fn_ref)
        outputs = [str(p.get("stream")) if isinstance(p, dict) else str(p)
                   for p in (body.get("produce") or []) if p]
        compiled = self._programs.compile(fn_ref, params=dict(body.get("params") or {}),
                                          body_id=str(body.get("id") or body.get("id")),
                                          declared_outputs=outputs)
        definition = dict(body)
        definition.setdefault("version", resource.version)
        return ProgramBody(body_id=str(body.get("id")), definition=definition, resource=resource,
                           compiled=compiled, children={})

    def bind_params(self, params_by_ref: dict[str, dict[str, Any]]) -> None:
        self._params.update(params_by_ref)

    def invalidate_generated(self) -> None:
        pass

    def keys(self) -> list[str]:
        return sorted({*self._builtin, *self.program_keys()})

    def lookup_body(self, body: dict[str, Any]) -> Callable[..., Any]:
        fn_ref = str(body.get("fn") or "")
        if fn_ref in self._builtin:
            return self._builtin[fn_ref]()
        if self._programs is not None and fn_ref in self._programs.keys():
            from ..core.program_runtime import ProgramBody
            return self.compile_program_body(body)
        raise KeyError(f"fnRef 不在声明式资源线: {fn_ref}")

    def describe(self, fn_ref: str) -> dict[str, Any]:
        if fn_ref in self.program_keys():
            return self.program_protocol(fn_ref)
        if fn_ref in self._builtin:
            return {"key": fn_ref, "kind": "runtime", "version": "1.0", "paramSchema": {},
                    "provides": [], "requires": [], "selfTest": True,
                    "describe": f"runtime resource {fn_ref} v1.0"}
        raise KeyError(f"fnRef 不在声明式资源线: {fn_ref}")

    def self_test(self, fn_ref: str) -> dict[str, Any]:
        try:
            if fn_ref in self.program_keys():
                res = self.program_resource(fn_ref)
                return {"ok": True, "key": fn_ref, "detail": f"declarative program v{res.version}",
                        "declared": list(res.self_test)}
            impl = self.lookup(fn_ref)
            ok = callable(impl)
            return {"ok": ok, "key": fn_ref, "detail": "callable" if ok else "not callable"}
        except Exception as exc:
            return {"ok": False, "key": fn_ref, "detail": str(exc)}

    def resource_protocol(self, fn_ref: str) -> dict[str, Any]:
        row = self.describe(fn_ref)
        missing = [f for f in self.PROTOCOL_FIELDS if f not in row]
        if missing:
            raise ValueError(f"ResourceProtocol 缺字段: {missing}")
        return row

    def lookup(self, fn_ref: str) -> Callable[..., Any]:
        if fn_ref in self._builtin:
            return self._builtin[fn_ref]()
        if self._programs is not None and fn_ref in self._programs.keys():
            return self._programs.get(fn_ref)
        raise KeyError(f"fnRef 不在声明式资源线: {fn_ref}")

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

    def resolve(self, fn_ref: str) -> Callable[..., Any]:
        return self.lookup(fn_ref)
