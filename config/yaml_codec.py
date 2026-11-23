"""DSL↔YAML 最小编解码（free-design-workbench-v2 任务 4.2）。

子集边界（emit 与 parse 严格对称，规则最简最严）：

- 数据面：任意 JSON 型数据（字符串键 dict / list / str / int / float / bool / None）。
  emit 遇到非 JSON 类型（tuple/set/…）、非字符串键、非有限 float 抛 ConfigError。
- 标量：字符串（含键）一律双引号 + JSON 风格转义（\\" \\\\ \\n \\t \\uXXXX，兼容
  YAML 双引号标量，且不转义 /）；int/float 用 repr（float 保形：1.0 仍是 1.0，
  1e-07 往返精确）；true/false/null 平文。parse 只认双引号字符串与
  true/false/null/int/float 裸标量，其余裸词一律 ConfigError。
- 布局：嵌套 map 2 空格缩进（键行 `"key":` 行尾开块）；list 项 `- `（块项的行
  尾恰为 `-`，子块在下一更深行）；空 map `{}`、空 list `[]` 行内；每层子块缩进
  必须严格大于父层且同层一致；输出以 \\n 结尾。
- 解析错误（一律 ConfigError，消息含行号）：tab 缩进、同层缩进不一致/无法归属、
  子层缩进 ≤ 父层、未闭合引号、非法字符串字面量、键未加引号、列表与映射同层
  混用、重复键、裸词标量、空文档。

round-trip 保证：对任意 JSON 型数据 v，
``yaml_to_dsl(dsl_to_yaml(v)) == v``，且 ``dsl_to_yaml`` 幂等
（再编码产生相同文本）。因此业务 DSL（含 design 元数据键）可在最小子集上无损
往返；本模块零第三方依赖。
"""

from __future__ import annotations

import json
import math
import re

from config.graph import ConfigError

__all__ = ["dsl_to_yaml", "yaml_to_dsl"]

_INT_RE = re.compile(r"-?\d+\Z")
_FLOAT_RE = re.compile(r"-?(?:\d+\.\d+|\d+[eE][+-]?\d+|\d+\.\d+[eE][+-]?\d+)\Z")


# ==================== emit：JSON 型数据 → 最小 YAML 子集 ====================


def _quote(text: str) -> str:
    """字符串/键的双引号形式：JSON 转义（\\" \\\\ \\n \\t \\uXXXX），兼容 YAML。"""
    return json.dumps(text, ensure_ascii=False)


def _plain_scalar(value):
    """标量平文（null/true/false/int/float/引号字符串）；非标量返回 None。"""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, int):
        return repr(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ConfigError("不支持非有限浮点数: %r" % (value,))
        return repr(value)
    return None


def _flow_value(value):
    """行内值（标量或空容器）；需要开块时返回 None。"""
    if isinstance(value, dict):
        return "{}" if not value else None
    if isinstance(value, list):
        return "[]" if not value else None
    plain = _plain_scalar(value)
    if plain is None:
        raise ConfigError("不支持的值类型: %s（仅 JSON 型数据）" % type(value).__name__)
    return plain


def _emit_node(value, indent: int, out: list) -> None:
    """递归发射 value 到行缓冲 out；indent 为当前缩进层数（每层 2 空格）。"""
    if isinstance(value, dict) and value:
        prefix = "  " * indent
        for key, item in value.items():
            if not isinstance(key, str):
                raise ConfigError("映射键必须是字符串: %r" % (key,))
            head = prefix + _quote(key) + ":"
            flow = _flow_value(item)
            if flow is None:
                out.append(head)
                _emit_node(item, indent + 1, out)
            else:
                out.append(head + " " + flow)
        return
    if isinstance(value, list) and value:
        prefix = "  " * indent
        for item in value:
            flow = _flow_value(item)
            if flow is None:
                out.append(prefix + "-")
                _emit_node(item, indent + 1, out)
            else:
                out.append(prefix + "- " + flow)
        return
    out.append("  " * indent + _flow_value(value))


def dsl_to_yaml(value) -> str:
    """JSON 型数据 → 最小 YAML 子集文本（round-trip：yaml_to_dsl(本输出) == value）。

    键与字符串一律双引号；int/float 用 repr；true/false/null 平文；嵌套 map 2
    空格缩进、list 用 ``- ``；空 map/空 list 行内 ``{}``/``[]``；输出以 \\n 结尾。
    非 JSON 类型/非字符串键/非有限 float 抛 ConfigError。
    """
    out: list = []
    _emit_node(value, 0, out)
    return "\n".join(out) + "\n"


# ==================== parse：最小 YAML 子集 → JSON 型数据 ====================


class _Token:
    """一行有效内容：缩进列数、去首尾空格的内容、原始行号。"""

    __slots__ = ("indent", "content", "lineno")

    def __init__(self, indent: int, content: str, lineno: int):
        self.indent = indent
        self.content = content
        self.lineno = lineno


def _tokenize(text: str) -> list:
    """逐行扫描为 token；跳过空白行；缩进 tab 一律 ConfigError（含行号）。"""
    tokens: list = []
    for lineno, raw in enumerate(text.split("\n"), start=1):
        line = raw.rstrip("\r")
        stripped = line.strip(" \t")
        leading = line[: len(line) - len(stripped)]
        if "\t" in leading:
            raise ConfigError("第 %d 行: 缩进不允许使用 tab" % lineno)
        if not stripped:
            continue
        tokens.append(_Token(len(leading), stripped, lineno))
    return tokens


def _scan_quoted(content: str, lineno: int):
    """扫描起始于 content[0] 的双引号字符串 → (解码值, 闭合引号后下标)。

    未闭合抛"未闭合的引号"；JSON 转义非法抛"非法字符串字面量"（均含行号）。
    """
    index = 1
    length = len(content)
    while index < length:
        char = content[index]
        if char == "\\":
            index += 2
            continue
        if char == '"':
            try:
                return json.loads(content[: index + 1]), index + 1
            except ValueError as exc:
                raise ConfigError(
                    "第 %d 行: 非法字符串字面量: %s" % (lineno, exc)
                ) from None
        index += 1
    raise ConfigError("第 %d 行: 未闭合的引号" % lineno)


def _parse_flow(content: str, lineno: int):
    """行内值：引号字符串/{}/[]/true/false/null/int/float；其余裸词 ConfigError。"""
    if not content:
        raise ConfigError("第 %d 行: 缺少值" % lineno)
    if content.startswith('"'):
        value, end = _scan_quoted(content, lineno)
        if content[end:].strip():
            raise ConfigError(
                "第 %d 行: 引号后有多余内容: %r" % (lineno, content[end:])
            )
        return value
    if content == "{}":
        return {}
    if content == "[]":
        return []
    if content == "true":
        return True
    if content == "false":
        return False
    if content == "null":
        return None
    if _INT_RE.match(content):
        return int(content)
    if _FLOAT_RE.match(content):
        return float(content)
    raise ConfigError(
        "第 %d 行: 非法裸词 %r（字符串必须加双引号；裸标量仅允许 "
        "true/false/null/数值）" % (lineno, content)
    )


def _parse_node(tokens, index: int, indent: int):
    """从 tokens[index]（缩进=indent）起解析一个节点 → (值, 下一未消费下标)。"""
    token = tokens[index]
    if token.content == "-" or token.content.startswith("- "):
        return _parse_list(tokens, index, indent)
    if token.content.startswith('"'):
        _, end = _scan_quoted(token.content, token.lineno)
        rest = token.content[end:]
        if rest == ":" or rest.startswith(": "):
            return _parse_map(tokens, index, indent)
    # 行内标量（含整行恰为一个字符串字面量）
    return _parse_flow(token.content, token.lineno), index + 1


def _parse_list(tokens, index: int, indent: int):
    """列表块：同层全为 ``- ``/``-`` 行；裸 ``-`` 的子块在下一更深行。"""
    items: list = []
    total = len(tokens)
    while index < total:
        token = tokens[index]
        if token.indent != indent or not (
            token.content == "-" or token.content.startswith("- ")
        ):
            break
        if token.content == "-":
            if index + 1 >= total or tokens[index + 1].indent <= indent:
                raise ConfigError(
                    "第 %d 行: '-' 项缺少子块（子层缩进必须大于父层）" % token.lineno
                )
            value, index = _parse_node(tokens, index + 1, tokens[index + 1].indent)
        else:
            value = _parse_flow(token.content[2:], token.lineno)
            index += 1
        items.append(value)
    return items, index


def _parse_map(tokens, index: int, indent: int):
    """映射块：同层全为引号键行（``"k": v`` 行内或 ``"k":`` 开子块）。"""
    result: dict = {}
    total = len(tokens)
    while index < total and tokens[index].indent == indent:
        token = tokens[index]
        if token.content == "-" or token.content.startswith("- "):
            raise ConfigError(
                "第 %d 行: 列表项与映射条目不允许同层混用" % token.lineno
            )
        if not token.content.startswith('"'):
            raise ConfigError(
                "第 %d 行: 映射键必须加双引号: %r" % (token.lineno, token.content)
            )
        key, end = _scan_quoted(token.content, token.lineno)
        rest = token.content[end:]
        if rest == ":":
            if index + 1 >= total or tokens[index + 1].indent <= indent:
                raise ConfigError(
                    "第 %d 行: 键 %r 缺少值（子层缩进必须大于父层）"
                    % (token.lineno, key)
                )
            value, index = _parse_node(tokens, index + 1, tokens[index + 1].indent)
        elif rest.startswith(": "):
            value = _parse_flow(rest[2:], token.lineno)
            index += 1
        else:
            raise ConfigError(
                "第 %d 行: 键 %r 后必须是 ': 值' 或行尾 ':'（got %r）"
                % (token.lineno, key, rest)
            )
        if key in result:
            raise ConfigError("第 %d 行: 重复键 %r" % (token.lineno, key))
        result[key] = value
    return result, index


def yaml_to_dsl(text: str):
    """最小 YAML 子集文本 → JSON 型数据（round-trip 幂等；错误一律 ConfigError）。

    只认：双引号键、行内 ``"k": v``、键行尾 ``:`` 开子块（2 空格缩进递增）、
    ``- `` 列表项、``{}``/``[]``、引号字符串与 true/false/null/数值裸标量。
    tab 缩进、无法归属/歧义缩进、未闭合引号、裸词、重复键、空文档均抛
    ConfigError（消息含行号）。
    """
    if not isinstance(text, str):
        raise ConfigError("YAML 文档必须是字符串（got %s）" % type(text).__name__)
    tokens = _tokenize(text)
    if not tokens:
        raise ConfigError("第 1 行: YAML 文档为空")
    first = tokens[0]
    if first.indent != 0:
        raise ConfigError(
            "第 %d 行: 顶层缩进必须为 0（got %d）" % (first.lineno, first.indent)
        )
    value, index = _parse_node(tokens, 0, 0)
    if index != len(tokens):
        stray = tokens[index]
        raise ConfigError(
            "第 %d 行: 无法归属的内容（缩进 %d 与任何层级不一致）: %r"
            % (stray.lineno, stray.indent, stray.content)
        )
    return value
