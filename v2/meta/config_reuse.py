"""G1 配置复用展开：include / extends / mixin / macro / template / fragment（v9.0 §4.3）。

仅处理数据配置（YAML 映射/数组/标量），不执行任何代码：
- include   引用另一个 YAML 片段合并（当前配置覆盖被引用片段）
- extends   继承父 BodySpec/组合片段（父先、子覆盖差异）
- mixin     混入 fragments/<name>.yaml 片段（可多个）
- macro     调用 macros/<name>.yaml 参数化模板，替换 ${param} 占位
- template  套用 templates/<name>.yaml 骨架（params 填充占位，当前体覆盖）
- fragment  复用 fragments/<name>.yaml 子结构
所有引用解析必须在配置根目录内，环引用/缺失引用/缺失参数一律拒绝（GOV-CFG-01）。
"""
from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

import yaml

_PLACEHOLDER = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_.-]*)\}")


class ConfigReuseError(ValueError):
    code = "GOV-CFG-01"


def _merge(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        out = copy.deepcopy(base)
        for key, value in override.items():
            out[key] = _merge(out[key], value) if key in out else copy.deepcopy(value)
        return out
    return copy.deepcopy(override)


def _lookup(params: dict[str, Any], path: str) -> Any:
    cur: Any = params
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise ConfigReuseError(f"GOV-CFG-01: 宏/模板缺少参数 ${path}")
        cur = cur[part]
    return cur


def _substitute(node: Any, params: dict[str, Any]) -> Any:
    if isinstance(node, str):
        exact = _PLACEHOLDER.fullmatch(node)
        if exact:
            return copy.deepcopy(_lookup(params, exact.group(1)))
        return _PLACEHOLDER.sub(lambda m: str(_lookup(params, m.group(1))), node)
    if isinstance(node, list):
        return [_substitute(x, params) for x in node]
    if isinstance(node, dict):
        return {k: _substitute(v, params) for k, v in node.items()}
    return copy.deepcopy(node)


class ConfigReuse:
    """按配置根目录解析复用引用；bodies 为未归一化原始节点（带 source/children）。"""

    def __init__(self, root: Path, bodies: list[dict[str, Any]]) -> None:
        self.root = Path(root).resolve()
        self.inline_bodies = {str(b.get("id")): b for b in bodies if isinstance(b, dict) and b.get("id")}

    # ------------------------------------------------------------ 文件解析
    def _inside(self, path: Path) -> Path:
        resolved = path.resolve()
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise ConfigReuseError(f"GOV-CFG-01: 引用越出配置根目录: {path}") from exc
        return resolved

    def _yaml(self, path: Path) -> Any:
        resolved = self._inside(path)
        if not resolved.exists():
            raise ConfigReuseError(f"GOV-CFG-01: 引用文件不存在: {path}")
        try:
            data = yaml.safe_load(resolved.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as exc:
            raise ConfigReuseError(f"GOV-CFG-01: 引用 YAML 解析失败 {path}: {exc}") from exc
        if not isinstance(data, dict):
            raise ConfigReuseError(f"GOV-CFG-01: 引用文件必须是映射: {path}")
        return data

    def _ref_path(self, ref: str, kind: str) -> Path:
        if not isinstance(ref, str) or not ref.strip():
            raise ConfigReuseError(f"GOV-CFG-01: {kind} 引用必须是非空字符串")
        candidate = Path(ref)
        if candidate.suffix == ".yaml":
            return (self.root / candidate) if not candidate.is_absolute() else candidate
        if candidate.parts and (self.root / (str(candidate) + ".yaml")).exists():
            return self.root / (str(candidate) + ".yaml")
        return self.root / kind / (ref + ".yaml")

    # ------------------------------------------------------------ 展开
    def expand(self, node: dict[str, Any], where: str, stack: tuple[str, ...] = ()) -> dict[str, Any]:
        if not isinstance(node, dict):
            raise ConfigReuseError(f"GOV-CFG-01: {where} 配置体必须是映射")
        if where in stack:
            raise ConfigReuseError(f"GOV-CFG-01: 复用引用成环: {' -> '.join((*stack, where))}")
        stack = (*stack, where)
        cur = copy.deepcopy(node)
        # extends 先于其他复用：父配置打底，当前配置覆盖差异
        ext = cur.pop("extends", None)
        if ext is not None:
            parent = self._expand_extends(ext, where, stack)
            cur = _merge(parent, cur)
        # template/fragment/mixin/include/macro：按从粗到细顺序叠加，当前体始终最后覆盖
        for key, kind in (("template", "templates"), ("fragment", "fragments"), ("mixin", "fragments")):
            refs = cur.pop(key, None)
            if refs is None:
                continue
            if key == "template":
                refs = [refs]
            elif isinstance(refs, str):
                refs = [refs]
            if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
                raise ConfigReuseError(f"GOV-CFG-01: {where}.{key} 必须是名称或名称数组")
            for ref in refs:
                template = self._yaml(self._ref_path(ref, kind))
                template = _substitute(template, cur.get("params") if isinstance(cur.get("params"), dict) else {})
                cur = _merge(template, cur)
        inc = cur.pop("include", None)
        if inc is not None:
            refs = [inc] if isinstance(inc, str) else inc
            if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
                raise ConfigReuseError(f"GOV-CFG-01: {where}.include 必须是路径或路径数组")
            for ref in refs:
                path = self._ref_path(ref, "fragments")
                fragment = self._yaml(path)
                fragment = _substitute(fragment, cur.get("params") if isinstance(cur.get("params"), dict) else {})
                cur = _merge(fragment, cur)
        mac = cur.pop("macro", None)
        if mac is None:
            mac = cur.pop("macros", None)
        if mac is not None:
            calls = mac if isinstance(mac, list) else [mac]
            for call in calls:
                if isinstance(call, str):
                    name, params = call, {}
                elif isinstance(call, dict) and len(call) == 1:
                    name, params = next(iter(call.items()))
                else:
                    raise ConfigReuseError(f"GOV-CFG-01: {where}.macro 调用格式非法: {call!r}")
                if not isinstance(name, str) or not isinstance(params, dict):
                    raise ConfigReuseError(f"GOV-CFG-01: {where}.macro 需要 名称->参数对象")
                raw = self._yaml(self._ref_path(name, "macros"))
                if isinstance(raw.get("__macro__"), dict):
                    meta = raw["__macro__"]
                    defaults = meta.get("params") if isinstance(meta.get("params"), dict) else {}
                    unknown = set(params) - set(defaults)
                    if defaults and unknown:
                        raise ConfigReuseError(f"GOV-CFG-01: 宏 {name} 未声明参数: {sorted(unknown)}")
                    merged = {**defaults, **params}
                    body_tpl = meta.get("body") if isinstance(meta.get("body"), dict) else {}
                else:
                    merged = params
                    body_tpl = raw
                expanded = _substitute(body_tpl, merged)
                if not isinstance(expanded, dict):
                    raise ConfigReuseError(f"GOV-CFG-01: 宏 {name} 展开结果必须是映射")
                cur = _merge(expanded, cur)
        # 子体递归展开（保留结构）
        children = cur.get("children")
        if children is not None:
            if not isinstance(children, list):
                raise ConfigReuseError(f"GOV-CFG-01: {where}.children 必须是数组")
            cur["children"] = [self.expand(child, f"{where}.children[{i}]", stack) if isinstance(child, dict) else child
                               for i, child in enumerate(children)]
        return cur

    def _expand_extends(self, ext: Any, where: str, stack: tuple[str, ...]) -> dict[str, Any]:
        refs = [ext] if isinstance(ext, str) else ext
        if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
            raise ConfigReuseError(f"GOV-CFG-01: {where}.extends 必须是引用或引用数组")
        out: dict[str, Any] = {}
        for ref in refs:
            if ref in self.inline_bodies:
                parent_raw = copy.deepcopy(self.inline_bodies[ref])
            else:
                path = self._ref_path(ref, "compositions")
                if path.exists():
                    parent_raw = self._yaml(path)
                elif (self.root / "bodies" / ref / "body.yaml").exists():
                    parent_raw = self._yaml(self.root / "bodies" / ref / "body.yaml")
                else:
                    raise ConfigReuseError(f"GOV-CFG-01: extends 目标不存在: {ref}")
            parent_raw.pop("source", None)
            parent = self.expand(parent_raw, f"extends:{ref}", stack)
            out = _merge(out, parent)
        return out


def expand_bodies(root: Path, bodies: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """展开顶层配置体列表中的全部复用机制；不改原列表对象。"""
    resolver = ConfigReuse(root, bodies)
    expanded: list[dict[str, Any]] = []
    for i, node in enumerate(bodies):
        if not isinstance(node, dict):
            raise ConfigReuseError(f"GOV-CFG-01: bodies[{i}] 必须是映射")
        out = resolver.expand(node, str(node.get("id") or f"bodies[{i}]"))
        if "source" in node:
            out["source"] = node["source"]
        expanded.append(out)
    return expanded
