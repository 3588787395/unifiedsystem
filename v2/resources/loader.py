"""资源线加载器（resource.protocol 的具体实现）。

元统一体只依赖“按引用 lookup”的协议能力，不 import 任何具体算子库内容
（v14.0 §2.3 依赖白名单：只允许 resource.protocol，不允许 resources.operators 进 meta/）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable


class ResourceLoader:
    """实现 resource.protocol：key → 可调用实现；参数按引用绑定。"""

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
        self._gen_refs: dict[str, Path] | None = None
        self._impl_cache: dict[str, Callable[..., Any]] = {}
        self._builtin: dict[str, Callable[[], Callable[..., Any]]] = {
            "meta.generator": lambda: self.runtime["meta"].fn,
            "terminal.display": lambda: self.runtime["terminal"].fn,
        }

    def program_keys(self) -> list[str]:
        return self._programs.keys() if self._programs is not None else []

    def program_resource(self, key: str) -> Any:
        if self._programs is None:
            raise KeyError(f"未配置声明式资源目录: {self._programs_dir}")
        return self._programs.get(key)

    def program_protocol(self, key: str) -> dict[str, Any]:
        res = self.program_resource(key)
        row = res.protocol_view()
        # 元方法 bool 语义：资源可加载且 Program 通过结构校验即 True；失败细节由 self_test 给出
        row["selfTest"] = True
        return {f: row[f] for f in self.PROTOCOL_FIELDS}

    def compile_program_body(self, body: dict[str, Any]) -> Any:
        """按统一体配置编译声明式 ProgramBody（不生成/不加载业务 Python）。"""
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
        self._gen_refs = None
        self._impl_cache.clear()

    def _generated_refs(self) -> dict[str, Path]:
        if self._gen_refs is not None:
            return self._gen_refs
        import json
        out: dict[str, Path] = {}
        for path in sorted(self._artifacts_dir.glob("*.generated.py")):
            try:
                for line in path.read_text(encoding="utf-8").splitlines():
                    if line.startswith("FN_REF = "):
                        out[str(json.loads(line[9:]))] = path
                        break
            except Exception:
                continue
        self._gen_refs = out
        return out

    def keys(self) -> list[str]:
        from .operators import AUX_SCHEMAS, RESOURCE_SCHEMAS

        return sorted({*self._builtin, *RESOURCE_SCHEMAS, *AUX_SCHEMAS, *self._generated_refs(),
                       *self.program_keys()})

    def _load_generated_file(self, path: Path, params: dict[str, Any]) -> Callable[..., Any] | None:
        import hashlib, importlib.util, re
        text = path.read_text(encoding="utf-8")
        marker = "# hash: sha256:"
        if marker not in text:
            return None
        body, recorded = text.rsplit(marker, 1)
        if hashlib.sha256(body.encode("utf-8")).hexdigest() != recorded.strip():
            raise KeyError(f"生成产物哈希不符: {path.name}")
        name = "v2gen_" + re.sub(r"[^0-9a-zA-Z_]", "_", path.stem)
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.build(params)

    def _load_generated(self, fn_ref: str) -> Callable[..., Any] | None:
        if fn_ref in self._impl_cache:
            return self._impl_cache[fn_ref]
        path = self._generated_refs().get(fn_ref)
        if path is None:
            return None
        impl = self._load_generated_file(path, self._params.get(fn_ref, {}))
        if impl is not None:
            self._impl_cache[fn_ref] = impl
        return impl

    def lookup_body(self, body: dict[str, Any]) -> Callable[..., Any]:
        """按统一体实例解析资源：生成物按 body.id 精确加载并绑定该体参数（支持同 fn 同位素）。"""
        fn_ref = str(body.get("fn") or "")
        body_id = str(body.get("id") or "")
        params = dict(body.get("params") or {})
        path = self._artifacts_dir / f"{body_id}.generated.py"
        if body_id and path.exists():
            impl = self._load_generated_file(path, params)
            if impl is None:
                raise KeyError(f"生成产物无效: {path.name}")
            return impl
        if body.get("behavior") is not None and fn_ref in self._generated_refs():
            # 同 fn 的其他体有生成物但本 body.id 产物缺失 → 拒绝，避免静默执行别的体生成物
            raise KeyError(f"生成产物缺失: {body_id or fn_ref}")
        if fn_ref in self._builtin:
            return self._builtin[fn_ref]()
        from .operators import AUX_SCHEMAS, RESOURCE_SCHEMAS, factory
        if fn_ref in RESOURCE_SCHEMAS or fn_ref in AUX_SCHEMAS:
            return factory(fn_ref, params)
        impl = self._load_generated(fn_ref)
        if impl is not None:
            return impl
        raise KeyError(f"fnRef 不在资源线: {fn_ref}")

    PROTOCOL_FIELDS = ("key", "kind", "version", "paramSchema", "provides", "requires", "selfTest", "describe")

    def describe(self, fn_ref: str) -> dict[str, Any]:
        """M8 统一 ResourceProtocol 描述（八字段）；未知引用抛 KeyError。"""
        from .operators import AUX_SCHEMAS, RESOURCE_SCHEMAS
        if fn_ref in self.program_keys():
            return self.program_protocol(fn_ref)
        if fn_ref in self._builtin:
            kind = "runtime"
            schema = {"params": {}, "provides": {"inputs": [], "outputs": []}}
            version = "1.0"
        elif fn_ref in RESOURCE_SCHEMAS or fn_ref in AUX_SCHEMAS:
            kind = "operator"
            schema = RESOURCE_SCHEMAS[fn_ref] if fn_ref in RESOURCE_SCHEMAS else AUX_SCHEMAS[fn_ref]
            version = str(schema.get("version", "1.0"))
        elif fn_ref in self._generated_refs():
            kind = "generated"
            schema = {"params": {}, "provides": {}}
            path = self._generated_refs()[fn_ref]
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("BEHAVIOR = "):
                    import json
                    b = json.loads(line[11:])
                    if isinstance(b, dict):
                        schema = {"params": {"window": {"type": "int", "default": b.get("window")}},
                                  "provides": {"inputs": [b.get("input_field")], "outputs": [b.get("output_stream")]}}
                    else:
                        # 服务体生成物的 BEHAVIOR 是行为名（如 workbench_designer），非窗口参数字典；
                        # 无旧手写 schema 可回落时按通用生成资源描述，不伪造参数/端口。
                        schema = {"params": {}, "provides": {}}
                    break
            version = "1.0"
        else:
            raise KeyError(f"fnRef 不在资源线: {fn_ref}")
        provides = schema.get("provides") or {}
        requires = list(provides.get("inputs") or [])
        return {
            "key": fn_ref, "kind": kind, "version": version, "paramSchema": schema.get("params") or {},
            "provides": list(provides.get("outputs") or []), "requires": requires,
            "selfTest": self.self_test(fn_ref)["ok"],
            "describe": f"{kind} resource {fn_ref} v{version}",
        }

    def self_test(self, fn_ref: str) -> dict[str, Any]:
        try:
            if fn_ref in self.program_keys():
                res = self.program_resource(fn_ref)
                # 编译期结构校验 + 自测声明检查（参数绑定由统一体实例编译期完成）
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
        generated = self._load_generated(fn_ref)
        if generated is not None:
            return generated
        from .operators import AUX_SCHEMAS, RESOURCE_SCHEMAS, factory

        if fn_ref in RESOURCE_SCHEMAS or fn_ref in AUX_SCHEMAS:
            return factory(fn_ref, self._params.get(fn_ref, {}))
        raise KeyError(f"fnRef 不在资源线: {fn_ref}")

    # ---- ResourceProtocol 8 方法（key/kind/version/paramSchema/provides/requires/selfTest/describe） ----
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
