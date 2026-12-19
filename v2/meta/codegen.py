"""元统一体生成后端（代码线通用壳）：不含任何具体算子/模板/schema/流名，只按 behavior 引用资源线模板。"""
from __future__ import annotations
from typing import Any


def _q(value: Any) -> str:
    return __import__("json").dumps(str(value), ensure_ascii=False)


def render_code(body: dict[str, Any], definition: dict[str, Any], gen_id: str, gen_ver: str, sha_fn) -> tuple[str, str]:
    # 三线分离：元统一体代码线不内联具体业务模板；模板实现属于资源线（SDK 半外置）
    from v2.resources.codegen_templates import render_code as _template_render
    return _template_render(body, definition, gen_id, gen_ver, sha_fn)
