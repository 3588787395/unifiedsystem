# -*- coding: utf-8 -*-
"""安全修复注册表（v3-7 任务 4 / P4-H32；doc D:155 问题面板双击定位→修复建议→一键修复；D:156 规则筛选）。

白名单五码——仅纯机械性修复（注册表键＝问题码；**语义类问题一律不出修复按钮**，
判据 3——语义修复必须人审，机械修复才可一键）：

  码               类别      级别    修复动作（纯机械）
  SF-VERSION-01    补全      info    version/schemaVersion 缺省回填（0.1.0 / 1.0.0）
  SF-MODULES-01    补全      info    modules 显式键补全（M1-M11 十一开关缺键回填
                                    编译缺省 True——语义不变，仅显式化）
  SF-SIGNATURE-01  补全      info    contract.signature 草案（graph 流产/订派生
                                    inputs/outputs——{stream} 条目，kind 留白待补）
  SF-STREAMS-01    端口契约  error   未声明流补缺省契约草案（schema=[流名]/subject/
                                    FIFO/Bounded/Snapshot/64——与 UI dsFixCycle
                                    草案同口径，消除 L7 悬空流）
  DS-CYCLE-01      结构      error   环→延迟体（既有迁移：环上首边插 delay 体＋
                                    环内订阅重接——复刻 ui/ops.js dsFixCycle；
                                     仅多体环（长度≥2）——单体自环＝体内反馈
                                     特性（如池 chain_from_delta），不出修复项）

修复函数纯机械：definition 深拷贝入 → 新 definition 出（或 None＝非命中态幂等
跳过）；零 I/O、零挂载、不触碰运行系统。**apply 一律经 PATCH 管线**（run.py
safefix_http → definition_http("patch_definition")：schema 校验＋编辑锁守卫＋
expectedVersion 乐观锁＋definition.changed 审计＋索引刷新；无直写 store）。

路径口径（判据 5 字段级定位，定义文档相对）：
``version`` / ``schemaVersion`` / ``modules.<key>`` / ``contract.signature`` /
``graph.streams.<name>`` / ``graph.bodies.<id>``——与 lint 字段级路径
（config.linter.issue_path，图 DSL 相对）互补。筛选三维（判据 4）：
编号（rule/code）/类别（rule_category）/统一体（body/body_ids）。
"""

from __future__ import annotations

import copy

from config.definition_store import (
    DEFAULT_VERSION,
    SCHEMA_VERSION,
    definition_digest,
)
from config.graph import MODULE_KEYS


def default_stream_contract(name):
    """缺省流契约草案（与 UI dsFixCycle 既有草案同口径：subject/FIFO/Bounded/Snapshot/64）。

    schema＝[流名]（DEMO_DSL 既有惯例：流名即 kind；schema=[] 会被编译期
    T1「schema 必须非空字符串列表」拒绝——修复后图必须能编译）。
    """
    name = str(name)
    return {
        "name": name,
        "schema": [name],
        "key": "subject",
        "order": "FIFO",
        "buffer": "Bounded",
        "semantics": "Snapshot",
        "capacity": 64,
    }


def _referenced_streams(bodies, subscribed, produced):
    """递归收集体订阅/产出流名（含 composite 子体；字符串条目才计）。"""
    for body in bodies or []:
        if not isinstance(body, dict):
            continue
        for name in body.get("subscribe") or []:
            if isinstance(name, str) and name:
                subscribed.add(name)
        for name in body.get("produce") or []:
            if isinstance(name, str) and name:
                produced.add(name)
        _referenced_streams(body.get("children"), subscribed, produced)


def _declared_streams(graph):
    return {
        str(stream.get("name"))
        for stream in graph.get("streams") or []
        if isinstance(stream, dict) and stream.get("name")
    }


def _has_graph(definition):
    graph = definition.get("graph")
    return isinstance(graph, dict) and bool(graph.get("bodies") or graph.get("streams"))


# ---- 修复函数（纯机械：深拷贝副本上改，返回新 definition；None＝非命中态） ----


def _fix_version(definition):
    changed = False
    if not definition.get("version"):
        definition["version"] = DEFAULT_VERSION
        changed = True
    if not definition.get("schemaVersion"):
        definition["schemaVersion"] = SCHEMA_VERSION
        changed = True
    return definition if changed else None


def _fix_modules(definition):
    modules = definition.get("modules")
    if isinstance(modules, dict):
        missing = [key for key in MODULE_KEYS if key not in modules]
        if not missing:
            return None
        for key in MODULE_KEYS:
            modules.setdefault(key, True)  # 回填编译缺省 True（语义不变）
        return definition
    if "modules" in definition:
        return None  # 非法类型（schema error 域）不出机械修复
    definition["modules"] = {key: True for key in MODULE_KEYS}
    return definition


def _fix_signature(definition):
    graph = definition.get("graph")
    if not (isinstance(graph, dict) and (graph.get("bodies") or graph.get("streams"))):
        return None
    contract = definition.get("contract")
    if isinstance(contract, dict) and contract.get("signature"):
        return None
    subscribed, produced = set(), set()
    _referenced_streams(graph.get("bodies"), subscribed, produced)
    signature = {
        "inputs": [{"stream": name} for name in sorted(subscribed)],
        "outputs": [{"stream": name} for name in sorted(produced)],
    }
    if isinstance(contract, dict):
        contract["signature"] = signature
    else:
        definition["contract"] = {"signature": signature}
    return definition


def _fix_streams(definition):
    graph = definition.get("graph")
    if not isinstance(graph, dict):
        return None
    subscribed, produced = set(), set()
    _referenced_streams(graph.get("bodies"), subscribed, produced)
    missing = sorted((subscribed | produced) - _declared_streams(graph))
    if not missing:
        return None
    streams = graph.setdefault("streams", [])
    for name in missing:
        streams.append(default_stream_contract(name))
    return definition


def _insert_delay(graph, cycle):
    """环上首边插延迟体（复刻 ui/ops.js dsFixCycle 既有迁移算法）。

    首边（from/to 字典序确定性）A --s--> B：新延迟体 ``A.delay<n>``（订阅 s、
    产出 s2、frames:1）；新流 ``s.delay<m>`` 契约＝抄 s 契约改名（未声明回落
    缺省草案）；**只重接环内订阅者**（s→s2，非环订阅者保持 s）；design.nodes
    存在时新卡坐标＝AB 中点向下偏移 120。返回是否插入。
    """
    edges = sorted(
        [edge for edge in cycle.get("edges") or [] if isinstance(edge, dict)],
        key=lambda edge: (str(edge.get("from") or ""), str(edge.get("to") or "")),
    )
    if not edges:
        return False
    edge = edges[0]
    src = str(edge.get("from") or "")
    stream_name = str(edge.get("stream") or "")
    if not src or not stream_name:
        return False
    bodies = graph.setdefault("bodies", [])
    index = 1
    while any(
        isinstance(body, dict) and str(body.get("id")) == "%s.delay%d" % (src, index)
        for body in bodies
    ):
        index += 1
    delay_id = "%s.delay%d" % (src, index)
    streams = graph.get("streams") or []
    taken = _declared_streams(graph)
    suffix = 0
    new_stream = stream_name + ".delay"
    while new_stream in taken:
        suffix += 1
        new_stream = "%s.delay%d" % (stream_name, suffix)
    spec = None
    for stream in streams:
        if isinstance(stream, dict) and str(stream.get("name")) == stream_name:
            spec = stream
            break
    if spec is None:  # s 未声明：s2 契约全字段回落缺省（DS-CYCLE-01 只管环不管流声明）
        spec = default_stream_contract(stream_name)
    streams.append(
        {
            "name": new_stream,
            "schema": list(spec.get("schema") or []),
            "key": spec.get("key") or "subject",
            "order": spec.get("order") or "FIFO",
            "buffer": spec.get("buffer") or "Bounded",
            "semantics": spec.get("semantics") or "Snapshot",
            "capacity": spec.get("capacity") or 64,
        }
    )
    bodies.append(
        {
            "id": delay_id,
            "type": "delay",
            "label": "环延迟",
            "subscribe": [stream_name],
            "produce": [new_stream],
            "params": {"frames": 1},
        }
    )
    members = {str(name) for name in cycle.get("bodies") or []}
    for body in bodies:
        if not isinstance(body, dict) or str(body.get("id")) not in members:
            continue
        if stream_name in (body.get("subscribe") or []):
            body["subscribe"] = [
                new_stream if str(name) == stream_name else name
                for name in (body.get("subscribe") or [])
            ]
    design = graph.get("design")
    if isinstance(design, dict) and isinstance(design.get("nodes"), dict):
        nodes = design["nodes"]
        point_a = nodes.get(src) or {}
        point_b = nodes.get(str(edge.get("to") or "")) or {}

        def _coord(point, key):
            value = point.get(key) if isinstance(point, dict) else 0
            return value if isinstance(value, (int, float)) else 0

        nodes[delay_id] = {
            "x": round((_coord(point_a, "x") + _coord(point_b, "x")) / 2),
            "y": round((_coord(point_a, "y") + _coord(point_b, "y")) / 2) + 120,
        }
    return True


def _fix_cycle(definition):
    from config.designer import detect_cycles  # 惰性导入：规避 designer⇄safefixes 装配环

    graph = definition.get("graph")
    if not (isinstance(graph, dict) and graph.get("bodies")):
        return None
    changed = False
    for _ in range(32):  # 每轮消一个非延迟多体环（安全上限防病态图）
        pending = [
            cycle
            for cycle in detect_cycles(graph)
            if not cycle.get("delayed")
            and len(cycle.get("bodies") or []) >= 2  # 单体自环不修（体内反馈，如池 chain_from_delta——插延迟体破坏其语义）
        ]
        if not pending:
            break
        changed = _insert_delay(graph, pending[0]) or changed
        if not changed:
            break
    return definition if changed else None


# ---- 注册表（键＝问题码；值＝元数据＋修复函数） ----

SAFE_FIXES = {
    "SF-VERSION-01": {
        "title": "版本缺省回填",
        "category": "补全",
        "level": "info",
        "fix": _fix_version,
    },
    "SF-MODULES-01": {
        "title": "modules 显式键补全",
        "category": "补全",
        "level": "info",
        "fix": _fix_modules,
    },
    "SF-SIGNATURE-01": {
        "title": "contract.signature 草案",
        "category": "补全",
        "level": "info",
        "fix": _fix_signature,
    },
    "SF-STREAMS-01": {
        "title": "流契约草案补全",
        "category": "端口契约",
        "level": "error",
        "fix": _fix_streams,
    },
    "DS-CYCLE-01": {
        "title": "环→延迟体",
        "category": "结构",
        "level": "error",
        "fix": _fix_cycle,
    },
}

# 修复涉及的顶层键（apply 后 PATCH 部分键补丁按码收集；graph 类码共享 graph 键）
_CODE_PATCH_KEYS = {
    "SF-VERSION-01": ("version", "schemaVersion"),
    "SF-MODULES-01": ("modules",),
    "SF-SIGNATURE-01": ("contract",),
    "SF-STREAMS-01": ("graph",),
    "DS-CYCLE-01": ("graph",),
}


def _hit(code, path, body, message):
    meta = SAFE_FIXES[code]
    return {
        "code": code,
        "level": meta["level"],
        "category": meta["category"],
        "path": path,
        "body": str(body or ""),
        "message": message,
        "fix": meta["title"],
    }


def scan_safefixes(definition) -> list:
    """扫描可安全修复项（纯函数）：白名单五码的命中清单（判据 1 的检测面）。

    每条 hit：{code, level, category, path, body, message, fix}——path 为定义
    文档相对字段级路径（判据 5）；DS-CYCLE-01 逐环一条、SF-VERSION-01/SF-
    MODULES-01/SF-STREAMS-01 逐缺项一条（字段级定位）。闭合性：``scan`` 含
    码 X ⇒ ``apply_safefixes(dsl, [X])`` 后 ``scan`` 不含 X。
    """
    definition = definition if isinstance(definition, dict) else {}
    hits: list = []
    if not definition.get("version"):
        hits.append(
            _hit(
                "SF-VERSION-01",
                "version",
                "",
                "version 缺省未显式（建议回填 %s）" % DEFAULT_VERSION,
            )
        )
    if not definition.get("schemaVersion"):
        hits.append(
            _hit(
                "SF-VERSION-01",
                "schemaVersion",
                "",
                "schemaVersion 缺省未显式（建议回填 %s）" % SCHEMA_VERSION,
            )
        )
    modules = definition.get("modules")
    if modules is None and "modules" not in definition:
        hits.append(
            _hit("SF-MODULES-01", "modules", "", "modules 缺省未显式（M1-M11 开关显式化）")
        )
    elif isinstance(modules, dict):
        for key in MODULE_KEYS:
            if key not in modules:
                hits.append(
                    _hit(
                        "SF-MODULES-01",
                        "modules.%s" % key,
                        "",
                        "modules.%s 缺键（回填编译缺省 True，语义不变）" % key,
                    )
                )
    contract = definition.get("contract")
    graph = definition.get("graph")
    has_graph = _has_graph(definition)
    if has_graph and not (
        isinstance(contract, dict) and contract.get("signature")
    ):
        hits.append(
            _hit(
                "SF-SIGNATURE-01",
                "contract.signature",
                "",
                "contract.signature 缺位（按 graph 流产/订派生草案）",
            )
        )
    if has_graph and isinstance(graph, dict):
        subscribed, produced = set(), set()
        _referenced_streams(graph.get("bodies"), subscribed, produced)
        for name in sorted((subscribed | produced) - _declared_streams(graph)):
            hits.append(
                _hit(
                    "SF-STREAMS-01",
                    "graph.streams.%s" % name,
                    "",
                    "流 %s 被引用但未声明（补缺省契约草案，消除 L7 悬空流）" % name,
                )
            )
        from config.designer import detect_cycles  # 惰性导入（同 _fix_cycle）

        for cycle in detect_cycles(graph):
            if cycle.get("delayed"):
                continue
            members = [str(name) for name in cycle.get("bodies") or []]
            if len(members) < 2:
                # 单体自环＝体内反馈（如池 chain_from_delta 特性）——非纯机械
                # 可修面（插延迟体破坏体内语义，引入 L5），不出修复项。
                continue
            first = members[0] if members else ""
            hits.append(
                _hit(
                    "DS-CYCLE-01",
                    "graph.bodies.%s" % first,
                    first,
                    "反馈环未插入延迟统一体: %s"
                    % " → ".join(members + [first]),
                )
            )
    return hits


def apply_safefixes(definition, codes) -> dict:
    """应用安全修复（纯函数）：入参深拷贝后逐码修复，绝不改动入参。

    返回 ``{definition: 修复后新定义, applied: 实际修复码, patch: 顶层键补丁
    （修复后键值——PATCH 管线载荷）}``；非命中码幂等跳过（不入 applied）。
    闭合性保证（判据 1）：命中态修复后该码 scan 必不再命中。白名单外码
    ValueError（REST 层先拦 400「无安全修复」，本函数为纯函数域兜底）。
    """
    definition = copy.deepcopy(definition if isinstance(definition, dict) else {})
    codes = [code for code in codes or [] if isinstance(code, str)]
    unknown = [code for code in codes if code not in SAFE_FIXES]
    if unknown:
        raise ValueError(
            "无安全修复：%s（白名单仅纯机械修复：%s；语义类问题一律不出修复按钮）"
            % (", ".join(unknown), ", ".join(sorted(SAFE_FIXES)))
        )
    applied: list = []
    patch: dict = {}
    for code in codes:
        fixed = SAFE_FIXES[code]["fix"](definition)
        if fixed is None:
            continue  # 非命中态：幂等跳过
        definition = fixed
        applied.append(code)
        for key in _CODE_PATCH_KEYS[code]:
            if key in definition:
                patch[key] = copy.deepcopy(definition[key])
    return {"definition": definition, "applied": applied, "patch": patch}


def rule_category(rule) -> str:
    """问题码类别（判据 4 类别维）：结构 / 端口契约 / 设计 / 补全 / 其他。"""
    rule = str(rule or "")
    if rule.startswith("E-PORT"):
        return "端口契约"
    if rule in ("DS-CYCLE-01", "DS-COMPILE-01"):
        return "设计"
    if rule.startswith("SF-"):
        return "补全"
    if rule in (
        "L1", "L2", "L3", "L4", "L5", "L6", "L7", "L8", "L9", "L10",
        "17.3", "13.5.2", "17.6", "17.10", "17.43", "4.4",
    ):
        return "结构"
    return "其他"


def filter_issues(issues, rule=None, category=None, body=None) -> list:
    """三维筛选（判据 4；纯函数）：编号（rule/code）/类别/统一体（body/body_ids）。

    空维＝不过滤；三维交集。统一体维：``item.body``（单 id 或逗号串）或
    ``item.body_ids`` 列表任一命中即保留。筛选结果恒为入参子集（与 linter
    输出交集一致——UI 同构实现见 ui/ops.js dsFilterIssues）。
    """
    rule = str(rule or "").strip()
    category = str(category or "").strip()
    body = str(body or "").strip()
    out: list = []
    for item in issues or []:
        if not isinstance(item, dict):
            continue
        code = str(item.get("rule") or item.get("code") or "")
        if rule and code != rule:
            continue
        if category and rule_category(code) != category:
            continue
        if body:
            item_bodies = str(item.get("body") or "")
            ids = [
                str(entry) for entry in (item.get("body_ids") or [])
            ]
            if (
                body != item_bodies
                and body not in ids
                and body not in item_bodies.split(",")
            ):
                continue
        out.append(item)
    return out
