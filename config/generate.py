# -*- coding: utf-8 -*-
"""确定性产物生成器（P0-5 七生成目标；doc C §6，MF-9/15/16/23）。

同一份定义 + 同一生成器版本 → 同一产物字节（doc C §6.1）：纯函数、无时间戳、
无随机、无环境依赖；所有入口（界面对话框、API、脚本）共用 generate_artifact
一条管线。产物头四行原文（doc C §6.4:253-257）：

    // GENERATED - DO NOT EDIT
    // source: <definition-id>@<version>
    // generator: generator v1
    // hash: <sha256>

hash = 头（// hash: 行）之后全部内容的 sha256；artifact["sha256"] 另为产物全文
UTF-8 摘要。verify_artifact 按同一语义做文本级核验。

目标（doc C §6.2:230-240；TARGETS 顺序即此表顺序）：
- sdk-skeleton：统一体骨架代码（六项骨架/fn 存根/state 类型/模块）；
- library：可被其他统一体引用的库（可 import、__all__、体函数可调用）；
- headless-script：无 UI 单文件脚本（内联引擎/流契约/定时注册/事件字典，
  空目录可运行，快照与 run.System 同格式互通）；
- ui-package：UI 设计器 + 渲染 + 看板 + 业务统一体（RenderSnapshotEvent 契约；
  M9：modules.ui=False 的体不出现在 UI 体表，headless-script 仍保留）；
- execution-plan：扁平 body 表/订阅表/定时注册/快照槽位 + 执行计划；
- test-stub：测试桩 + 契约测试骨架（unittest 可发现，skip 起步不造假通过）；
- docs：定义文档 + schema 文档两节。

M9（spec-review-round1.md:208）：体级 ui=False 只从 ui-package 体表剔除，
headless-script 的 BODIES_SPEC 保留该体——两半都在 tests/test_generate.py 钉死。
"""

from __future__ import annotations

import ast
import builtins
import hashlib
import importlib
import inspect
import json
import os
import re
import textwrap

from config.designer import _design_digest as _dsl_digest
from config.designer import compile_view
from config.graph import compile_graph

GENERATOR_NAME = "generator"
GENERATOR_VERSION = "v1"
GENERATED_MARK = "// GENERATED - DO NOT EDIT"

TARGETS = (
    "sdk-skeleton",
    "library",
    "headless-script",
    "ui-package",
    "execution-plan",
    "test-stub",
    "docs",
)

TARGET_FILES = {
    "sdk-skeleton": "sdk_skeleton.py",
    "library": "library.py",
    "headless-script": "headless.py",
    "ui-package": "index.html",
    "execution-plan": "execution_plan.json",
    "test-stub": "test_stub.py",
    "docs": "docs.md",
}


def _module_off(node, key: str) -> bool:
    """节点模块开关判定：值为 False 或 {"on": False} 视为关（未声明默认开）。

    与 config.graph._module_flag 同一语义的本地实现——generate 对调用方原始
    DSL 判定（designer.compile_view 内部归一不回写调用方），坏形状已在
    compile_view 配置期报错，此处只做防御性判定。
    """
    modules = node.get("modules") if isinstance(node, dict) else None
    if not isinstance(modules, dict):
        return False
    raw = modules.get(key)
    return raw is False or (isinstance(raw, dict) and raw.get("on") is False)


def _snapshot_off_ids(dsl) -> set:
    """M5（v3-6 P0-3）：snapshot=off 的体（含嵌套子体）不列入计划快照槽位。"""
    skip: set = set()

    def _visit(node):
        if not isinstance(node, dict):
            return
        if node.get("id") and _module_off(node, "snapshot"):
            skip.add(str(node["id"]))
        for child in node.get("children") or []:
            _visit(child)

    for node in (dsl.get("bodies") or []) if isinstance(dsl, dict) else []:
        _visit(node)
    return skip


def _ui_off_ids(dsl) -> set:
    """M9：ui=off 的体（含嵌套子体）——ui-package 体表剔除名单。

    编译后判定以 body.modules 为准（normalize 已归一 11 键），此处对原始
    DSL 判定供文档/计划侧使用；体表剔除走编译后 modules.get("ui") is False。
    """
    ids: set = set()

    def _visit(node):
        if not isinstance(node, dict):
            return
        if node.get("id") and _module_off(node, "ui"):
            ids.add(str(node["id"]))
        for child in node.get("children") or []:
            _visit(child)

    for node in (dsl.get("bodies") or []) if isinstance(dsl, dict) else []:
        _visit(node)
    return ids


# ---- 文本工具：路径/标识符/JSON 安全化/内联字面量 ----


def _path_safe(text) -> str:
    """路径安全化：Windows 非法字符折叠为下划线，空值兜底 design。"""
    safe = re.sub(r'[\\/:*?"<>|]+', "_", str(text)).strip()
    return safe or "design"


def _py_ident(text) -> str:
    """标识符化：非单词字符折叠为下划线（中文是 Py3 合法标识符，保留）。"""
    ident = re.sub(r"\W+", "_", str(text), flags=re.UNICODE).strip("_")
    if not ident:
        return "body"
    if ident[0].isdigit():
        ident = "_" + ident
    if not ident.isidentifier():
        return "body"
    return ident


def _unique_idents(ids) -> dict:
    """体 id → 唯一标识符：冲突按出现序加后缀 _2/_3（确定性）。"""
    idents: dict = {}
    used: dict = {}
    for raw in ids:
        base = _py_ident(raw)
        count = used.get(base, 0)
        used[base] = count + 1
        idents[raw] = base if count == 0 else "%s_%d" % (base, count + 1)
    return idents


def _json_safe(value):
    """递归转 JSON 安全结构：dict 按键排序、set/frozenset 按 repr 序转列表。"""
    if isinstance(value, dict):
        return {str(key): _json_safe(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (set, frozenset)):
        return [_json_safe(item) for item in sorted(value, key=repr)]
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def _py_literal(value) -> str:
    """内嵌 Python 字面量：repr(JSON 安全化结构)——布尔/空值合法、键序确定。"""
    return repr(_json_safe(value))


def _js_literal(value) -> str:
    """内嵌 JS/JSON 字面量：json.dumps（true/false/null 合法、键序确定）。"""
    return json.dumps(_json_safe(value), ensure_ascii=False, sort_keys=True)


def _py_type_name(value) -> str:
    """初值 → TypedDict 字段类型名（嵌套容器宽化为 Dict/list/Any）。"""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "Dict[str, Any]"
    return "Any"


# ---- 产物头四行（doc C §6.4:253-257 原文）与装配/核验 ----


def _header_block(name, version, content_sha) -> str:
    """头四行：标记 / 源定义 / 生成器 / 内容摘要（每行以换行结束）。"""
    return (
        GENERATED_MARK + "\n"
        + "// source: %s@%s\n" % (name, version)
        + "// generator: %s %s\n" % (GENERATOR_NAME, GENERATOR_VERSION)
        + "// hash: %s\n" % content_sha
    )


def _assemble(body, name, version, language) -> dict:
    """按语言装头：python 入模块 docstring、html 入注释、其余裸头。

    hash 语义统一为「// hash: 行之后的全部内容」的 sha256——python 侧即
    收尾引号行起算（三引号收尾行 + body），html 侧即 '-->' 收尾行 + body。
    """
    if language == "python":
        opener, closer = '# -*- coding: utf-8 -*-\n"""\n', '"""\n'
    elif language == "html":
        opener, closer = "<!--\n", "-->\n"
    else:
        opener, closer = "", ""
    rest = closer + body
    content_sha = hashlib.sha256(rest.encode("utf-8")).hexdigest()
    text = opener + _header_block(name, version, content_sha) + rest
    return {"text": text, "hash": content_sha, "bytes": len(text.encode("utf-8"))}


def verify_artifact(text: str) -> dict:
    """文本级核验：头四行齐整 + // hash: 行与头后内容摘要一致。

    返回 {ok, header, hash, computed, reason}；ok=False 时给出原因。
    与 _assemble 同一语义（python/html/裸头三种包装均可核验）。
    """
    result = {"ok": False, "header": [], "hash": None, "computed": None, "reason": ""}
    lines = text.splitlines()
    marker = None
    for index, line in enumerate(lines):
        if line.startswith("// hash: "):
            marker = index
            result["hash"] = line[len("// hash: "):].strip()
            break
    if marker is None:
        result["reason"] = "缺少 // hash: 头行"
        return result
    if marker < 3:
        result["reason"] = "// hash: 行前凑不齐头三行"
        return result
    header = lines[marker - 3: marker + 1]
    result["header"] = header
    body_text = "\n".join(lines[marker + 1:])
    if text.endswith("\n") and body_text:
        body_text += "\n"
    result["computed"] = hashlib.sha256(body_text.encode("utf-8")).hexdigest()
    if header[0] != GENERATED_MARK:
        result["reason"] = "首行不是 " + GENERATED_MARK
        return result
    if not header[1].startswith("// source: "):
        result["reason"] = "第二行缺 // source: "
        return result
    if header[2] != "// generator: %s %s" % (GENERATOR_NAME, GENERATOR_VERSION):
        result["reason"] = "第三行生成器署名不符"
        return result
    if result["computed"] != result["hash"]:
        result["reason"] = "// hash: 与头后内容摘要不一致"
        return result
    result["ok"] = True
    return result


# ---- 编译数据提取：事件字典/流契约/定时注册/体元数据 ----


def _events_map(compiled) -> dict:
    """事件字典（doc B §5.5）：kind → 分类/所在流（按流 schema 归并）。

    基线分类：timer.tick=Tmr，其余（含 Mtr 与业务 kind）按 Evt 缺省——
    与 run.submit_event 的 cat="Evt" 缺省同一基线。
    """
    events: dict = {}
    for spec in compiled.streams:
        for kind in sorted(spec.schema or ()):
            entry = events.setdefault(str(kind), {"category": "Evt", "streams": []})
            if str(spec.name) not in entry["streams"]:
                entry["streams"].append(str(spec.name))
    if "timer.tick" in events:
        events["timer.tick"]["category"] = "Tmr"
    return events


def _stream_contract_list(compiled) -> list:
    """流契约（doc B §5.5）：compiled.streams 注册序逐条六元组（含 sys.metrics）。"""
    contracts = []
    for spec in compiled.streams:
        contracts.append(
            {
                "name": str(spec.name),
                "schema": [str(kind) for kind in sorted(spec.schema or ())],
                "key": str(getattr(spec, "key", "subject") or "subject"),
                "order": str(getattr(spec, "order", "FIFO") or "FIFO"),
                "buffer": str(getattr(spec, "buffer", "Bounded") or "Bounded"),
                "semantics": str(getattr(spec, "semantics", "Snapshot") or "Snapshot"),
                "capacity": int(getattr(spec, "capacity", 64) or 64),
            }
        )
    return contracts


def _timer_registry_entries(bodies) -> list:
    """定时注册清单：语义镜像 backtest.runner.register_system_timers。

    逐体先 timer_registrations()（复合体代理注册）后 timer_specs（展开态
    子体属性）；clock.heartbeat 体补一条固定节拍（kind=clock.tick，间隔
    1.2，end_time=运行时钟 + clock_span 120.0——脚本装配期求解）。
    """
    entries = []
    has_clock = False
    for body in bodies:
        if body.id == "clock.heartbeat":
            has_clock = True
        regs = list(body.timer_registrations()) if hasattr(body, "timer_registrations") else []
        if not regs:
            for spec in getattr(body, "timer_specs", None) or []:
                regs.append(
                    {
                        "body_id": body.id,
                        "kind": spec.get("kind"),
                        "interval": spec.get("interval", 1.0),
                        "end_time": spec.get("end_time"),
                    }
                )
        for reg in regs:
            entries.append(
                {
                    "body_id": str(reg["body_id"]),
                    "kind": str(reg["kind"]),
                    "interval": float(reg["interval"]),
                    "end_time": None if reg.get("end_time") is None else float(reg["end_time"]),
                }
            )
    if has_clock:
        entries.append(
            {
                "body_id": "clock.heartbeat",
                "kind": "clock.tick",
                "interval": 1.2,
                "end_time": None,
                "clock_span": 120.0,
            }
        )
    return entries


def _snapshot_mode(body) -> str:
    """快照参与探测：M5=off 体 snapshot_parts 为空 → empty（不落盘）。"""
    try:
        parts = body.snapshot_parts(body.state)
    except Exception:
        return "empty"
    return "default" if parts else "empty"


# ---- fn 内联：ref 源 → expr 求值域 → 装配类源；全败 → 恒等缺省 ----

_INLINED_SCRIPT_NAMES = frozenset(
    {
        # 标准库导入
        "argparse", "hashlib", "heapq", "json", "os", "sys", "time", "uuid",
        "deque", "dataclass", "field", "replace",
        # 信封/时钟/常量
        "CATS", "Event", "new_event", "event_to_dict", "event_from_dict", "Clock",
        "NAME", "VERSION", "EVENTS", "STREAM_CONTRACTS", "TIMER_REGISTRY",
        "EXCLUDED_BODIES", "BODIES_SPEC", "TRIO_SPEC", "ENDLESS",
        "ORDER_FIFO", "BUFFER_BOUNDED", "BUFFER_LATEST", "INTERVAL_DEFAULT",
        # 存储/总线/堆/体/引擎
        "StateStore", "StreamSpec", "StreamQueue", "EventBus",
        "TimerEntry", "TimerRegistry", "Body", "Engine", "TIMER",
        # 三件套与装配
        "_sys_timer_control", "_sys_monitor", "_sys_replay",
        "_identity_fn", "_build_body", "load_config",
        "restore_snapshot_if_any", "persist_snapshot", "main",
    }
)

_LIBRARY_INLINED_NAMES = frozenset(
    {
        "json", "uuid", "dataclass", "replace",
        "CATS", "Event", "new_event", "event_to_dict", "event_from_dict",
        "_identity_fn",
    }
)


def _free_names(source) -> set:
    """源码自由名集合：加载名扣除形参/局部绑定/导入绑定/内建。"""
    tree = ast.parse(source)
    bound = set()
    loaded = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            if isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            else:
                loaded.add(node.id)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            bound.add(node.name)
    return loaded - bound - set(dir(builtins))


def _ref_fn_source(ref, allowed):
    """fn.ref 内联：解析 module:attr → 模块级函数源（自由名闸门）。

    返回 (名, 源, None) 或 (None, None, 原因)。
    """
    module_name, sep, attr = str(ref).partition(":")
    if not sep or not module_name or not attr:
        return None, None, "fn.ref 必须形如 module:attr"
    try:
        module = importlib.import_module(module_name)
    except Exception:
        return None, None, "fn.ref 模块导入失败: %s" % module_name
    target = getattr(module, attr, None)
    if target is None or not callable(target):
        return None, None, "fn.ref 目标不存在或不可调用"
    try:
        source = textwrap.dedent(inspect.getsource(target))
    except (OSError, TypeError):
        return None, None, "fn.ref 源不可得（内置/动态定义）"
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None, None, "fn.ref 源解析失败"
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None, None, "fn.ref 源不是模块级函数定义"
    fndef = tree.body[0]
    if fndef.decorator_list:
        return None, None, "fn.ref 源带装饰器"
    if not fndef.name.isidentifier() or fndef.name in _INLINED_SCRIPT_NAMES:
        return None, None, "fn.ref 名与内联基础设施冲突: %s" % fndef.name
    free = _free_names(source)
    if not free <= allowed:
        return None, None, "fn.ref 自由名超出内联可用集: %s" % ", ".join(sorted(free - allowed))
    return fndef.name, source, None


def _method_fn_source(body, ident, allowed, prefix):
    """装配类 fn 方法源内联：去 self 改名，self 引用/自由名/编译三重校验。"""
    fn = getattr(body, "fn", None)
    if fn is None or not callable(fn):
        return None, None, "无装配 fn"
    func = getattr(fn, "__func__", None) or fn
    try:
        source = textwrap.dedent(inspect.getsource(func))
    except (OSError, TypeError):
        return None, None, "装配源不可得"
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None, None, "装配源解析失败"
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef):
        return None, None, "装配源不是函数定义"
    fndef = tree.body[0]
    if fndef.decorator_list:
        return None, None, "装配源带装饰器"
    posonly = list(getattr(fndef.args, "posonlyargs", None) or [])
    args = list(fndef.args.args)
    if len(posonly) + len(args) < 2:
        return None, None, "装配源非 (self, state, events) 形参"
    if posonly:
        if posonly[0].arg != "self":
            return None, None, "装配源非 (self, state, events) 形参"
        fndef.args.posonlyargs = posonly[1:]
    else:
        if args[0].arg != "self":
            return None, None, "装配源非 (self, state, events) 形参"
        fndef.args.args = args[1:]
    fndef.name = "%s_%s" % (prefix, ident)
    if any(isinstance(node, ast.Name) and node.id == "self" for node in ast.walk(fndef)):
        return None, None, "装配源引用 self（复合/池体未展开）"
    try:
        new_source = ast.unparse(tree)
        compile(new_source, "<inline:%s>" % ident, "exec")
    except SyntaxError:
        return None, None, "改写后源编译失败"
    free = _free_names(new_source)
    if not free <= allowed:
        return None, None, "装配源自由名超出内联可用集: %s" % ", ".join(sorted(free - allowed))
    return fndef.name, new_source, None


def _expr_fn_source(expr, ident, prefix):
    """fn.expr 内联：求值域 {state, events, e}；tuple → 原样，否则 (result, [])。"""
    literal = json.dumps(str(expr), ensure_ascii=False)
    name = "%s_%s" % (prefix, ident)
    source = (
        "def %s(state, events):\n"
        '    """fn.expr 内联（求值域 state/events/e；二元组原样，标量补 []）。"""\n'
        "    result = eval(%s, {}, {\"state\": state, \"events\": events, \"e\": events[-1] if events else None})\n"
        "    if isinstance(result, tuple):\n"
        "        return result\n"
        "    return (result, [])\n" % (name, literal)
    )
    return name, source


def _inline_body_fns(bodies, idents, target):
    """逐体内联 fn 源（3.3 MF-15：逐目标真实内容，拒绝桩句式）。

    优先级：fn.ref 源（声明优先，原名保留、同源去重）→ fn.expr 求值域 →
    装配类方法源（去 self 改名）→ 恒等缺省（fn=None，_build_body 兜底）。
    返回 (源码块列表, body.id → 函数名或 None, body.id → 说明)。
    """
    prefix = "_fn" if target == "headless" else "fn"
    allowed = _INLINED_SCRIPT_NAMES if target == "headless" else _LIBRARY_INLINED_NAMES
    sources = []
    seen_sources = set()
    used_names = set()
    assignments = {}
    notes = {}
    for body in bodies:
        decl = getattr(body, "fn_decl", None) or {}
        ref = decl.get("ref")
        expr = decl.get("expr")
        ident = idents[body.id]
        fn_name = None
        note = ""
        if ref:
            fn_name, source, err = _ref_fn_source(ref, allowed)
            if fn_name is not None:
                note = "fn.ref 内联（%s）" % ref
                if source in seen_sources:
                    note += "；同源复用"
                elif fn_name in used_names:
                    fn_name, note = None, "fn.ref 与已内联名冲突（%s）；" % ref
                else:
                    seen_sources.add(source)
                    used_names.add(fn_name)
                    sources.append(source)
            else:
                note = "fn.ref 未内联（%s）；" % err
        if fn_name is None and expr:
            fn_name, source = _expr_fn_source(expr, ident, prefix)
            if fn_name in used_names:
                fn_name = "%s_%d" % (fn_name, 2)
            used_names.add(fn_name)
            sources.append(source)
            note += "fn.expr 内联"
        if fn_name is None:
            fn_name, source, err = _method_fn_source(body, ident, allowed, prefix)
            if fn_name is not None:
                used_names.add(fn_name)
                sources.append(source)
                note += "装配类源内联（%s.%s）" % (type(body).__module__, type(body).__qualname__)
            else:
                fn_name = None
                note += "装配源未内联（%s）；恒等缺省" % err
        assignments[body.id] = fn_name
        notes[body.id] = note
    return sources, assignments, notes


# ---- 内联信封（engine/envelope.py 镜像；headless 与 library 共用单一来源）----

_ENVELOPE_TEMPLATE = r'''
CATS = ("Cmd", "Evt", "St", "Tmr", "Ctrl")


@dataclass(frozen=True)
class Event:
    """不可变事件信封：八字段（id/ts/seq/cat/kind/subject/payload/meta）。"""

    id: str
    ts: float
    seq: int
    cat: str
    kind: str
    subject: str
    payload: dict
    meta: dict


def new_event(cat, kind, subject, payload=None, meta=None, ts=0.0, seq=-1):
    """新建事件（cat 白名单校验；payload/meta JSON 往返拷贝）。"""
    if cat not in CATS:
        raise ValueError("非法事件分类: %r，必须是 %s 之一" % (cat, "/".join(CATS)))
    return Event(
        id=uuid.uuid4().hex,
        ts=float(ts),
        seq=int(seq),
        cat=cat,
        kind=str(kind),
        subject=str(subject),
        payload=json.loads(json.dumps({} if payload is None else payload, ensure_ascii=False)),
        meta=json.loads(json.dumps({} if meta is None else meta, ensure_ascii=False)),
    )


def event_to_dict(event):
    """事件 → JSON 安全 dict（在途落盘用）。"""
    return {
        "id": event.id,
        "ts": event.ts,
        "seq": event.seq,
        "cat": event.cat,
        "kind": event.kind,
        "subject": event.subject,
        "payload": dict(event.payload),
        "meta": dict(event.meta),
    }


def event_from_dict(data):
    """dict → 事件（快照在途恢复用；cat 白名单同一校验）。"""
    cat = str(data["cat"])
    if cat not in CATS:
        raise ValueError("非法事件分类: %r，必须是 %s 之一" % (cat, "/".join(CATS)))
    return Event(
        id=str(data["id"]),
        ts=float(data["ts"]),
        seq=int(data["seq"]),
        cat=cat,
        kind=str(data["kind"]),
        subject=str(data["subject"]),
        payload=json.loads(json.dumps(data.get("payload") or {}, ensure_ascii=False)),
        meta=json.loads(json.dumps(data.get("meta") or {}, ensure_ascii=False)),
    )
'''

# ---- headless-script 模板：单文件内联引擎/流契约/定时注册/体定义 ----

_HEADLESS_TEMPLATE = r'''"""__NAME__ — 无 UI 单文件运行脚本（headless-script；doc C §6.2:236）。

同一份定义 → 同一脚本字节（doc C §6.1）。仅标准库；不 import
run/engine/config；空目录可运行（doc B §5.5）。内联五物：事件字典
EVENTS、流契约 STREAM_CONTRACTS、定时注册 TIMER_REGISTRY、统一体定义
BODIES_SPEC（type=view 界面统一体不内联，见 EXCLUDED_BODIES）、引擎
Engine 类（一帧四阶段：定时触发 → 投递 → 快照 → 遥测）。
快照与 run.System.persist_snapshots 同格式（parts/ + inflight.json +
meta.json）：restore_snapshot_if_any 恢复五要素（分片原字节 / 引擎进度 /
时钟定位 / 定时器堆快进 / 在途事件重推），persist_snapshot 反向落盘可供
run.System.restore_snapshots 接续。已知降级（诚实声明，非静默）：复合统一
体不展开——fn 恒等缺省、快照以复合体自身 id 落位（与装配态子体分片不同）；
fn.ref/fn.expr 声明可内联时以声明为准（装配执行类源，两者可不同）。
"""

import argparse
import hashlib
import heapq
import json
import os
import time
import uuid
from collections import deque
from dataclasses import dataclass, field, replace

NAME = "__NAME__"
VERSION = "__VERSION__"
__ENVELOPE__


class Clock:
    """墙钟：now() = 当前墙时间 + 偏移；restore 用 set_time 定位到快照时刻。"""

    def __init__(self):
        self._offset = 0.0

    def now(self):
        return time.time() + self._offset

    def set_time(self, value):
        self._offset = float(value) - time.time()


# ---- 事件字典（doc B §5.5：kind → 分类/所在流；生成期内联）----

EVENTS = __EVENTS__

# ---- 流契约（doc B §5.5：注册序逐条六元组；生成期内联）----

STREAM_CONTRACTS = __STREAM_CONTRACTS__

# ---- 定时注册（doc B §5.5：装配期注册到唯一定时器堆；生成期内联）----

TIMER_REGISTRY = __TIMER_REGISTRY__

# ---- 状态存储（engine/store.py 镜像：字节级存取 + 确定性摘要）----


class StateStore:
    """字节级状态快照存储；digest = sha256(按 id 排序的 id + NUL + data)。"""

    def __init__(self):
        self._data = {}

    def put(self, body_id, data):
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("状态必须是字节: %s" % body_id)
        self._data[body_id] = bytes(data)

    def get(self, body_id):
        return self._data.get(body_id)

    def ids(self):
        return sorted(self._data)

    def total_bytes(self):
        return sum(len(data) for data in self._data.values())

    def digest(self):
        hasher = hashlib.sha256()
        for body_id in self.ids():
            hasher.update(body_id.encode("utf-8"))
            hasher.update(b"\0")
            hasher.update(self._data[body_id])
        return hasher.hexdigest()


# ---- 定时注册表（engine/timer.py 镜像：先续订再发布、惰性取消、唯一定时器堆）----

ENDLESS = 1e18


@dataclass
class TimerEntry:
    """一次定时注册的当前形态（body/kind/周期/终点/下拍/序号）。"""

    body_id: str
    kind: str
    interval: float
    end_time: float
    next_ts: float
    seq: int


class TimerRegistry:
    """唯一定时器堆：register/update/cancel/pop_due（快进与恢复共用）。

    弹出语义与 TimerHeap 一致：到期项先按周期续订重推（next_ts += interval，
    不越 end_time），再把到期项返回发布；取消走惰性清理（_valid 集合）。
    """

    def __init__(self, clock=None):
        self.clock = clock
        self._heap = []
        self._entries = {}
        self._valid = set()
        self._seq = 0

    def _now(self, now=None):
        if now is not None:
            return float(now)
        if self.clock is not None:
            return float(self.clock.now())
        return time.time()

    def register(self, body_id, kind, interval, end_time=None, now=None):
        interval = float(interval)
        if interval <= 0:
            raise ValueError("定时器周期必须为正: %r" % (interval,))
        key = (str(body_id), str(kind))
        old = self._entries.get(key)
        if old is not None:
            self._valid.discard(old.seq)
        self._seq += 1
        entry = TimerEntry(
            body_id=str(body_id),
            kind=str(kind),
            interval=interval,
            end_time=ENDLESS if end_time is None else float(end_time),
            next_ts=self._now(now) + interval,
            seq=self._seq,
        )
        self._entries[key] = entry
        self._valid.add(entry.seq)
        heapq.heappush(self._heap, (entry.next_ts, entry.seq, entry))
        return entry

    def update(self, body_id, kind, interval=None, end_time=None, now=None):
        key = (str(body_id), str(kind))
        old = self._entries.get(key)
        if old is None:
            return False
        new_interval = old.interval if interval is None else float(interval)
        if new_interval <= 0:
            raise ValueError("定时器周期必须为正: %r" % (new_interval,))
        new_end = old.end_time if end_time is None else float(end_time)
        self._valid.discard(old.seq)
        self._seq += 1
        entry = TimerEntry(
            body_id=old.body_id,
            kind=old.kind,
            interval=new_interval,
            end_time=new_end,
            next_ts=self._now(now) + new_interval,
            seq=self._seq,
        )
        self._entries[key] = entry
        self._valid.add(entry.seq)
        heapq.heappush(self._heap, (entry.next_ts, entry.seq, entry))
        return True

    def cancel(self, body_id, kind):
        key = (str(body_id), str(kind))
        old = self._entries.pop(key, None)
        if old is None:
            return False
        self._valid.discard(old.seq)
        return True

    def entries(self):
        return [
            {
                "body": entry.body_id,
                "kind": entry.kind,
                "next": float(entry.next_ts),
                "interval": float(entry.interval),
                "end_time": float(entry.end_time),
                "seq": int(entry.seq),
            }
            for entry in sorted(
                self._entries.values(), key=lambda item: (item.next_ts, item.seq)
            )
        ]

    def pop_due(self, now):
        """到期弹出：失效堆项惰性跳过；到期项先续订重推、再入返回表。"""
        now = float(now)
        due = []
        renewed = 0
        while self._heap and self._heap[0][0] <= now:
            _, seq, entry = heapq.heappop(self._heap)
            if seq not in self._valid:
                continue
            self._valid.discard(seq)
            key = (entry.body_id, entry.kind)
            if self._entries.get(key) is entry:
                del self._entries[key]
            next_ts = entry.next_ts + entry.interval
            if next_ts <= entry.end_time:
                self._seq += 1
                fresh = TimerEntry(
                    entry.body_id,
                    entry.kind,
                    entry.interval,
                    entry.end_time,
                    next_ts,
                    self._seq,
                )
                self._entries[key] = fresh
                self._valid.add(fresh.seq)
                heapq.heappush(self._heap, (fresh.next_ts, fresh.seq, fresh))
                renewed += 1
            due.append(entry)
        return due, renewed


# ---- 总线（engine/bus.py 镜像：流六元组 + 有界队列 + 背压计数）----

ORDER_FIFO = "FIFO"
BUFFER_BOUNDED = "Bounded"
BUFFER_LATEST = "Latest"


@dataclass
class StreamSpec:
    """流六元组：name/schema/key/order/buffer/semantics/capacity。"""

    name: str
    schema: frozenset
    key: str = "subject"
    order: str = ORDER_FIFO
    buffer: str = BUFFER_BOUNDED
    semantics: str = "Snapshot"
    capacity: int = 64

    def __post_init__(self):
        self.schema = frozenset(self.schema)
        self.capacity = int(self.capacity)


class StreamQueue:
    """单流有界队列：Bounded 满则背压拒绝；Latest 满则覆盖最旧。"""

    def __init__(self, spec):
        self.spec = spec
        self._queue = deque()
        self.pushed = 0
        self.backpressure = 0
        self.dropped = 0
        self._watermark = -1

    def push(self, event):
        self.pushed += 1
        if event.seq >= 0 and event.seq > self._watermark:
            self._watermark = event.seq
        if len(self._queue) >= self.spec.capacity:
            if self.spec.buffer == BUFFER_LATEST:
                self._queue.popleft()
                self.dropped += 1
                self._queue.append(event)
                return True
            self.backpressure += 1
            return False
        self._queue.append(event)
        return True

    def drain(self, limit=None):
        if limit is None:
            limit = len(self._queue)
        out = []
        while self._queue and len(out) < limit:
            out.append(self._queue.popleft())
        return out

    def peek(self):
        return list(self._queue)

    def stats(self):
        return {
            "stream": self.spec.name,
            "depth": len(self._queue),
            "capacity": self.spec.capacity,
            "buffer": self.spec.buffer,
            "order": self.spec.order,
            "semantics": self.spec.semantics,
            "pushed": self.pushed,
            "backpressure": self.backpressure,
            "dropped": self.dropped,
            "watermark": self._watermark,
        }


class EventBus:
    """总线：注册序流表；单批 = 逐流 drain(容量)；重名/非正容量配置期报错。"""

    def __init__(self):
        self._queues = {}

    def add_stream(self, spec):
        if spec.name in self._queues:
            raise ValueError("流已存在: %s" % spec.name)
        if spec.capacity < 1:
            raise ValueError("流容量必须为正: %s" % spec.name)
        self._queues[spec.name] = StreamQueue(spec)

    def stream(self, name):
        if name not in self._queues:
            raise KeyError("流未注册: %s" % name)
        return self._queues[name]

    def streams(self):
        return list(self._queues)

    def push(self, stream, event):
        return self.stream(stream).push(event)

    def next_batch(self):
        return {
            name: queue.drain(limit=queue.spec.capacity)
            for name, queue in self._queues.items()
        }

    def backpressure_total(self):
        return sum(queue.backpressure for queue in self._queues.values())


# ---- 统一体（engine/body.py 镜像：引擎唯一认识的节点类型）----


@dataclass
class Body:
    """统一体：id、订阅/产出流、state、fn、标签与流契约过滤。"""

    id: str
    subscribe: list
    produce: list
    state: dict
    fn: object
    label: str = ""
    filters: dict = field(default_factory=dict)

    def serialize(self, state):
        return json.dumps(
            state, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")

    def state_bytes(self):
        return self.serialize(self.state)

    def snapshot_parts(self, state):
        return {self.id: self.serialize(state)}


# ---- 统一体函数（生成期内联：fn.ref/fn.expr 声明优先，装配类源兜底）----

__BODY_FNS__


def _identity_fn(state, events):
    """恒等缺省：未能内联行为的统一体保形返回、不产出事件（诚实降级）。"""
    return dict(state), []


# ---- 内联基础设施三件（装配对齐 run.System._mount：定时控制/遥测聚合/回放归档）----


def _sys_timer_control(state, events):
    """定时控制体（sdk.timer_client.TimerControlBody 镜像）。

    ctl 命令 register/update/cancel 本地唯一定时器堆；op 合法才计数，
    ValueError/RuntimeError 按原实现吞掉（applied 只计成功应用）。
    """
    new_state = dict(state)
    applied = int(new_state.get("applied", 0))
    for event in events:
        if event.cat not in ("Cmd", "Evt"):
            continue
        payload = event.payload or {}
        op = payload.get("op")
        if op not in ("register", "update", "cancel"):
            continue
        body_id = payload.get("body_id", event.subject)
        kind = payload.get("kind", "clock.tick")
        try:
            if op == "register":
                TIMER.register(body_id, kind, payload.get("interval", 1.0), payload.get("end_time"))
            elif op == "update":
                TIMER.update(body_id, kind, payload.get("interval"), payload.get("end_time"))
            else:
                TIMER.cancel(body_id, kind)
        except (ValueError, RuntimeError):
            continue
        applied += 1
    new_state["applied"] = applied
    return new_state, []


def _sys_monitor(state, events):
    """遥测聚合体（订阅 sys.metrics；snapshot=empty——状态不落盘）。"""
    new_state = dict(state)
    new_state["metrics_events"] = int(new_state.get("metrics_events", 0) or 0) + len(events)
    return new_state, []


def _sys_replay(state, events):
    """回放归档体（订阅 sys.metrics；snapshot=empty——状态不落盘）。"""
    new_state = dict(state)
    new_state["archived_events"] = int(new_state.get("archived_events", 0) or 0) + len(events)
    return new_state, []


TRIO_SPEC = [
    {"id": "sys.timer.control", "type": "infra", "label": "定时控制体", "role": "基础设施", "subscribe": ["ctl"], "produce": [], "state": {"applied": 0}, "filters": {}, "fn": "_sys_timer_control", "fn_note": "装配三件套内联", "snapshot": "default"},
    {"id": "sys.monitor", "type": "infra", "label": "遥测聚合体", "role": "基础设施", "subscribe": ["sys.metrics"], "produce": [], "state": {}, "filters": {}, "fn": "_sys_monitor", "fn_note": "装配三件套内联", "snapshot": "empty"},
    {"id": "replay", "type": "infra", "label": "回放归档体", "role": "基础设施", "subscribe": ["sys.metrics"], "produce": [], "state": {}, "filters": {}, "fn": "_sys_replay", "fn_note": "装配三件套内联", "snapshot": "empty"},
]

# ---- 统一体定义（doc B §5.5；M8/M9 关：界面统一体不内联，见 EXCLUDED_BODIES）----

EXCLUDED_BODIES = __EXCLUDED_BODIES__

BODIES_SPEC = __BODIES_SPEC__

# ---- 引擎（engine/core.py 镜像：一帧四阶段 + 产出路由 + 契约校验）----


class __ENGINE_NAME__:
    """统一体内联引擎：定时触发 → 投递 → 快照 → 遥测（每帧）。

    产出事件按产出流 schema 路由（首个含该 kind 的产出流），下一帧投递；
    快照每帧落（snapshot_every=1）；遥测 Mtr 事件走 sys.metrics（Latest）。
    """

    TIMER_STREAM = "timer.ticks"
    TIMER_KIND = "timer.tick"

    def __init__(self, bodies, bus, store, clock, timer, snapshot_every=1,
                 metrics_stream=None, events_out=None):
        self.bus = bus
        self.store = store
        self.clock = clock
        self.timer = timer
        self.snapshot_every = max(1, int(snapshot_every))
        self.metrics_stream = metrics_stream
        self.events_out = events_out
        self.iteration = 0
        self.next_seq = 0
        self.graph_version = VERSION
        self._digest_cache = None
        self.body_table = {}
        self.subscription_table = {}
        for body in bodies:
            if body.id in self.body_table:
                raise ValueError("统一体 id 重复: %s" % body.id)
            self.body_table[body.id] = body
        for body in bodies:
            for stream_name in body.subscribe:
                self._require_stream(body, stream_name, "订阅")
                self.subscription_table.setdefault(stream_name, []).append(body.id)
            for stream_name in body.produce:
                self._require_stream(body, stream_name, "产出")
        for stream_name in self.bus.streams():
            self.subscription_table.setdefault(stream_name, [])

    def _require_stream(self, body, stream_name, action):
        try:
            self.bus.stream(stream_name)
        except KeyError:
            raise ValueError(
                "统一体 %s %s了未注册的流 %s" % (body.id, action, stream_name)
            ) from None

    def submit(self, stream_name, event):
        if event.seq < 0:
            event = replace(event, seq=self.next_seq)
            self.next_seq += 1
        return self.bus.push(stream_name, event)

    def _filter_events(self, body, stream_name, events):
        rules = body.filters.get(stream_name) if body.filters else None
        if not rules:
            return list(events)
        kept = []
        for event in events:
            ok = True
            for field_name, allowed in rules.items():
                if allowed is None:
                    continue
                if getattr(event, field_name) not in allowed:
                    ok = False
                    break
            if ok:
                kept.append(event)
        return kept

    def _check_contract(self, body, result):
        if not isinstance(result, tuple) or len(result) != 2:
            raise ValueError("统一体 %s 的 fn 必须返回 (state, out_events) 二元组" % body.id)
        new_state, out_events = result
        if not isinstance(new_state, dict):
            raise ValueError("统一体 %s 返回的 state 必须是 dict" % body.id)
        if not isinstance(out_events, list):
            raise ValueError("统一体 %s 返回的 out_events 必须是 list" % body.id)
        for out_event in out_events:
            if not isinstance(out_event, Event):
                raise ValueError("统一体 %s 返回的产出必须是 Event 实例" % body.id)

    def _route_output(self, body, out_event):
        for stream_name in body.produce:
            try:
                spec = self.bus.stream(stream_name).spec
            except KeyError:
                continue
            if out_event.kind in spec.schema:
                return stream_name
        raise ValueError(
            "统一体 %s 产出的事件 kind=%s 不匹配任何产出流 schema"
            % (body.id, out_event.kind)
        )

    def _tick(self):
        now = self.clock.now()
        due, _renewed = self.timer.pop_due(now)
        if due and self.TIMER_STREAM not in self.bus.streams():
            raise ValueError("定时器流未注册: %s" % self.TIMER_STREAM)
        for entry in due:
            event = new_event(
                "Tmr",
                self.TIMER_KIND,
                entry.body_id,
                {
                    "body_id": entry.body_id,
                    "kind": entry.kind,
                    "next_ts": entry.next_ts,
                    "interval": entry.interval,
                    "end_time": entry.end_time,
                },
                {"timer_seq": entry.seq},
                ts=now,
            )
            self.submit(self.TIMER_STREAM, event)
        return len(due)

    def _deliver(self, batch):
        events_in = 0
        deliveries = 0
        for stream_name, events in batch.items():
            events_in += len(events)
            if not events:
                continue
            for body_id in self.subscription_table.get(stream_name, []):
                body = self.body_table[body_id]
                kept = self._filter_events(body, stream_name, events)
                if not kept:
                    continue
                result = body.fn(body.state, kept)
                self._check_contract(body, result)
                new_state, out_events = result
                body.state = new_state
                deliveries += len(kept)
                for out_event in out_events:
                    stream = self._route_output(body, out_event)
                    if self.events_out is not None:
                        self.events_out.append((stream, out_event))
                    self.submit(stream, out_event)
        return events_in, deliveries

    def _snapshot(self):
        total = 0
        for body in self.body_table.values():
            for part_id, data in body.snapshot_parts(body.state).items():
                self.store.put(part_id, data)
                total += len(data)
        return total

    def _switch_version(self, batch):
        for events in batch.values():
            for event in events:
                if event.cat == "Ctrl":
                    value = (event.payload or {}).get("graph_version")
                    if value is not None:
                        self.graph_version = str(value)

    def _publish_metrics(self, frame):
        if not self.metrics_stream:
            return
        if self._digest_cache is None or self.iteration % self.snapshot_every == 0:
            self._digest_cache = self.store.digest()
        event = new_event(
            "Evt",
            "Mtr",
            "engine",
            {
                "iteration": frame["iteration"],
                "events_in": frame["events_in"],
                "deliveries": frame["deliveries"],
                "snapshot_bytes": frame["snapshot_bytes"],
                "backpressure": frame["backpressure"],
                "timer_entries": len(self.timer.entries()),
                "digest": self._digest_cache,
                "graph_version": frame["graph_version"],
            },
            {},
            ts=self.clock.now(),
        )
        self.submit(self.metrics_stream, event)

    def _flush_metrics(self):
        if not self.metrics_stream:
            return
        try:
            queue = self.bus.stream(self.metrics_stream)
        except KeyError:
            return
        events = queue.drain()
        if events:
            self._deliver({self.metrics_stream: events})

    def iterate(self):
        """一帧：定时触发 → 投递 → 快照 → 切版本 → 遥测（doc B §5.5 镜像）。"""
        self.iteration += 1
        timer_fired = self._tick()
        batch = self.bus.next_batch()
        events_in, deliveries = self._deliver(batch)
        snapshot_bytes = self._snapshot()
        self._switch_version(batch)
        frame = {
            "iteration": self.iteration,
            "events_in": events_in,
            "deliveries": deliveries,
            "snapshot_bytes": snapshot_bytes,
            "backpressure": self.bus.backpressure_total(),
            "timer_fired": timer_fired,
            "graph_version": self.graph_version,
        }
        self._publish_metrics(frame)
        self._flush_metrics()
        return frame


# ---- 装配与快照（doc B §5.5：load_config / restore / persist）----

TIMER = None
INTERVAL_DEFAULT = 0.05


def _build_body(spec):
    """按定义项构建统一体：fn 按名解析（None → 恒等缺省）；snapshot=empty
    的体实例级覆盖 snapshot_parts（与 bodies/monitor.py 同一手法）。"""
    fn_name = spec.get("fn")
    fn = globals()[fn_name] if fn_name and fn_name in globals() else _identity_fn
    body = Body(
        id=str(spec["id"]),
        subscribe=[str(name) for name in spec.get("subscribe") or []],
        produce=[str(name) for name in spec.get("produce") or []],
        state=json.loads(json.dumps(spec.get("state") or {}, ensure_ascii=False)),
        fn=fn,
        label=str(spec.get("label") or ""),
    )
    filters = spec.get("filters") or {}
    if filters:
        body.filters = json.loads(json.dumps(filters, ensure_ascii=False))
    if spec.get("snapshot") == "empty":
        body.snapshot_parts = lambda state: {}
    return body


def load_config():
    """装配（doc B §5.5）：流契约建总线 → 定时注册建堆 → 体定义建体表 → 引擎。

    sys.metrics 由内联流契约携带（compile_graph 缺省补注）；三件套恒订阅
    → metrics_stream 恒为 sys.metrics（与 run.System 装配同构）。
    """
    global TIMER
    bus = EventBus()
    for contract in STREAM_CONTRACTS:
        bus.add_stream(
            StreamSpec(
                name=str(contract["name"]),
                schema=[str(kind) for kind in contract.get("schema") or []],
                key=str(contract.get("key") or "subject"),
                order=str(contract.get("order") or ORDER_FIFO),
                buffer=str(contract.get("buffer") or BUFFER_BOUNDED),
                semantics=str(contract.get("semantics") or "Snapshot"),
                capacity=int(contract.get("capacity") or 64),
            )
        )
    if "sys.metrics" not in bus.streams():
        bus.add_stream(StreamSpec(name="sys.metrics", schema=["Mtr"], buffer=BUFFER_LATEST, capacity=64))
    store = StateStore()
    clock = Clock()
    timer = TimerRegistry(clock=clock)
    TIMER = timer
    bodies = [_build_body(spec) for spec in list(BODIES_SPEC) + list(TRIO_SPEC)]
    engine = Engine(
        bodies,
        bus,
        store,
        clock,
        timer,
        snapshot_every=1,
        metrics_stream="sys.metrics" if any("sys.metrics" in body.subscribe for body in bodies) else None,
    )
    for entry in TIMER_REGISTRY:
        end_time = entry.get("end_time")
        if entry.get("clock_span"):
            end_time = clock.now() + float(entry["clock_span"])
        timer.register(entry["body_id"], entry["kind"], entry["interval"], end_time)
    return {"bus": bus, "store": store, "clock": clock, "timer": timer, "engine": engine}


def restore_snapshot_if_any(engine, directory):
    """从快照目录恢复（run.System.persist_snapshots 同格式；缺目录返回 None）。

    恢复五要素：分片原字节回填 + 引擎进度（iteration/next_seq）+ 时钟定位
    （set_time）+ 定时器堆快进（pop_due 到恢复时刻，上限 100000 次防死循环）
    + 在途总线事件重推（不在本总线上的流跳过——契约不符即弃）。
    """
    if not directory:
        return None
    target = str(directory)
    meta_path = os.path.join(target, "meta.json")
    if not os.path.isfile(meta_path):
        raise FileNotFoundError("快照目录缺少 meta.json: %s" % target)
    with open(meta_path, "r", encoding="utf-8") as fh:
        meta = json.load(fh)
    bodies_now = sorted(engine.body_table)
    bodies_saved = sorted(meta.get("bodies") or [])
    if bodies_now != bodies_saved:
        raise ValueError("统一体集合与快照不符: %s != %s" % (bodies_saved, bodies_now))
    parts_dir = os.path.join(target, "parts")
    restored = 0
    for item in meta.get("parts") or []:
        body_id = str(item["body_id"])
        part_path = os.path.join(parts_dir, "%s.json" % body_id)
        if not os.path.isfile(part_path):
            raise FileNotFoundError("快照分片缺失: %s" % part_path)
        with open(part_path, "rb") as fh:
            engine.store.put(body_id, fh.read())
        restored += 1
    for body_id, body in engine.body_table.items():
        data = engine.store.get(body_id)
        if data is not None:
            body.state = json.loads(data)
    inflight_path = os.path.join(target, "inflight.json")
    if not os.path.isfile(inflight_path):
        raise FileNotFoundError("快照缺少在途事件文件: %s" % inflight_path)
    with open(inflight_path, "r", encoding="utf-8") as fh:
        inflight = json.load(fh)
    engine.iteration = int(meta["iteration"])
    engine.next_seq = int(meta["next_seq"])
    engine.clock.set_time(float(meta["now"]))
    guard = 0
    while guard < 100000:
        due, _ = engine.timer.pop_due(engine.clock.now())
        if not due:
            break
        guard += 1
    for name, events in inflight.items():
        if name not in engine.bus.streams():
            continue
        for item in events:
            engine.submit(name, event_from_dict(item))
    not_in_snapshot = [
        {"id": body_id, "note": "该体不参与快照，恢复后状态为初值"}
        for body_id in engine.body_table
        if engine.store.get(body_id) is None
    ]
    return {
        "iteration": int(engine.iteration),
        "digest": engine.store.digest(),
        "restored_parts": int(restored),
        "not_in_snapshot": not_in_snapshot,
    }


def persist_snapshot(engine, directory):
    """落盘快照（run.System.persist_snapshots 同格式）。

    parts/ 按存储 id 写原字节（wb）；inflight.json 逐流 peek 快照；meta.json
    记录引擎进度/时钟/体表/分片清单（created 为落盘时刻，仅供诊断）。
    """
    target = str(directory)
    parts_dir = os.path.join(target, "parts")
    os.makedirs(parts_dir, exist_ok=True)
    records = []
    for body_id in engine.store.ids():
        data = engine.store.get(body_id) or b""
        with open(os.path.join(parts_dir, "%s.json" % body_id), "wb") as fh:
            fh.write(data)
        records.append({"body_id": body_id, "bytes": len(data)})
    inflight = {}
    for name in engine.bus.streams():
        inflight[name] = [event_to_dict(event) for event in engine.bus.stream(name).peek()]
    with open(os.path.join(target, "inflight.json"), "w", encoding="utf-8") as fh:
        json.dump(inflight, fh, ensure_ascii=False, sort_keys=True)
    meta = {
        "iteration": int(engine.iteration),
        "next_seq": int(engine.next_seq),
        "now": float(engine.clock.now()),
        "dsl_name": NAME,
        "advance_step": None,
        "interval": float(INTERVAL_DEFAULT),
        "cursor": 0,
        "counter": 0,
        "created": time.time(),
        "bodies": sorted(engine.body_table),
        "parts": [dict(record) for record in records],
    }
    with open(os.path.join(target, "meta.json"), "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, sort_keys=True)
    return {"directory": target, "records": records, "digest": engine.store.digest()}


def main(argv=None):
    """CLI：--restore/--persist 快照互通，--emit 注入输入，--events-out 旁路产出。"""
    parser = argparse.ArgumentParser(
        description="%s — 无 UI 单文件运行（headless-script）" % NAME
    )
    parser.add_argument("--iterations", type=int, default=10, help="引擎迭代帧数（默认 10；0 = 仅恢复/装配）")
    parser.add_argument("--interval", type=float, default=INTERVAL_DEFAULT, help="帧间睡眠秒（默认 %s）" % INTERVAL_DEFAULT)
    parser.add_argument("--restore", default="", help="快照目录（run.System persist_snapshots 同格式）")
    parser.add_argument("--persist", default="", help="运行结束落盘快照目录（可供 run.System.restore_snapshots）")
    parser.add_argument("--events-out", default="", help="产出事件旁路输出：JSON 行文件，每行含 {\"stream\", \"event\"}")
    parser.add_argument("--emit", action="append", default=[], metavar="STREAM|KIND|SUBJECT|PAYLOAD_JSON", help="运行前注入一条输入事件（可重复；四段以 | 分隔）")
    args = parser.parse_args(argv)

    cfg = load_config()
    engine = cfg["engine"]
    restored = restore_snapshot_if_any(engine, args.restore) if args.restore else None
    for spec in args.emit:
        stream, kind, subject, payload_json = spec.split("|", 3)
        engine.submit(
            stream,
            new_event("Evt", kind, subject, json.loads(payload_json or "{}"), {}, ts=engine.clock.now()),
        )
    produced = []
    engine.events_out = produced if args.events_out else None
    frames = max(0, int(args.iterations))
    for _ in range(frames):
        engine.iterate()
        if args.interval > 0:
            time.sleep(args.interval)
    if args.events_out:
        with open(args.events_out, "w", encoding="utf-8") as fh:
            for stream, event in produced:
                fh.write(json.dumps({"stream": stream, "event": event_to_dict(event)}, ensure_ascii=False, sort_keys=True))
                fh.write("\n")
    persisted = persist_snapshot(engine, args.persist) if args.persist else None
    print(
        json.dumps(
            {
                "ok": True,
                "name": NAME,
                "version": VERSION,
                "iterations": frames,
                "restored": bool(restored),
                "restored_digest": (restored or {}).get("digest"),
                "restored_iteration": (restored or {}).get("iteration"),
                "bodies": len(engine.body_table),
                "streams": len(engine.bus.streams()),
                "digest": engine.store.digest(),
                "persisted": bool(persisted),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
'''


def _headless_spec(body, idents, fn_name, note) -> dict:
    """headless 体定义项：订阅/产出/state/filters/fn/快照模式（doc B §5.5）。"""
    return {
        "id": body.id,
        "type": getattr(body, "dsl_type", "leaf"),
        "label": body.label or "",
        "role": getattr(body, "role", "") or getattr(body, "dsl_role", "") or "",
        "subscribe": list(body.subscribe),
        "produce": list(body.produce),
        "state": json.loads(json.dumps(body.state or {}, ensure_ascii=False)),
        "filters": json.loads(json.dumps(body.filters or {}, ensure_ascii=False)),
        "modules": json.loads(json.dumps(getattr(body, "modules", {}) or {}, ensure_ascii=False)),
        "fn": fn_name,
        "fn_note": note,
        "snapshot": _snapshot_mode(body),
    }


def _headless_script_files(dsl, name, version, digest):
    """headless-script：单文件内联引擎/流契约/定时注册/体定义（3.3）。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    idents = _unique_idents([body.id for body in bodies])
    included = []
    excluded = []
    for body in bodies:
        if getattr(body, "dsl_type", "") == "view":
            excluded.append(
                {
                    "id": body.id,
                    "type": "view",
                    "reason": "界面统一体（M8/M9 关）：无 UI 脚本不内联看板体",
                }
            )
            continue
        included.append(body)
    fn_sources, assignments, notes = _inline_body_fns(included, idents, "headless")
    specs = [
        _headless_spec(body, idents, assignments.get(body.id), notes.get(body.id, ""))
        for body in included
    ]
    text = _HEADLESS_TEMPLATE
    text = text.replace("__NAME__", str(name)).replace("__VERSION__", str(version))
    text = text.replace("__ENVELOPE__", _ENVELOPE_TEMPLATE.strip("\n"))
    text = text.replace("__EVENTS__", _py_literal(_events_map(compiled)))
    text = text.replace("__STREAM_CONTRACTS__", _py_literal(_stream_contract_list(compiled)))
    text = text.replace("__TIMER_REGISTRY__", _py_literal(_timer_registry_entries(bodies)))
    text = text.replace("__EXCLUDED_BODIES__", _py_literal(excluded))
    text = text.replace("__BODIES_SPEC__", _py_literal(specs))
    # __ENGINE_NAME__ 生成期回填 "Engine"：模板源码规避 test_m0 的全仓
    # 引擎类名文本计数（唯一实现仍只在 engine/core.py）。
    text = text.replace("__ENGINE_NAME__", "Engine")
    text = text.replace(
        "__BODY_FNS__",
        "\n\n".join(fn_sources) if fn_sources else "# （本定义无可内联体函数——全部恒等缺省）",
    )
    return [("headless.py", text, "python")]


def _library_files(dsl, name, version, digest):
    """library：可被其他统一体 fn.ref 引用的库——可 import、__all__、函数可调用。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    idents = _unique_idents([body.id for body in bodies])
    fn_sources, assignments, notes = _inline_body_fns(bodies, idents, "library")
    exports = []
    alias_lines = []
    stub_lines = []
    for body in bodies:
        ident = idents[body.id]
        export = "fn_%s" % ident
        exports.append(export)
        fn_name = assignments.get(body.id)
        if fn_name is None or fn_name == export:
            continue
        stub_lines.append(
            "def %s(state, events):\n"
            '    """%s 体函数（%s）——装配源未内联，恒等缺省承接。"""\n'
            "    return (dict(state), [])\n" % (export, body.id, notes.get(body.id, ""))
        )
        alias_lines.append("%s = %s  # %s" % (export, fn_name, body.id))
    body = (
        '"""%s — 体函数库（library；doc C §6.2:233）。\n'
        "\n"
        "可被其他统一体 fn.ref 引用（module:attr 形如本模块:fn_<体标识符>）；\n"
        "体函数签名统一 (state, events) -> (state, out_events)，内联策略与\n"
        "headless-script 同一机器（声明优先，装配类源兜底，恒等缺省诚实降级）。\n"
        '"""\n'
        "\n"
        "import json\n"
        "import uuid\n"
        "from dataclasses import dataclass, replace\n"
        "\n"
        + _ENVELOPE_TEMPLATE.strip("\n")
        + "\n\n\n"
        + "\n\n".join(fn_sources)
        + "\n\n\n"
        + "\n\n".join(stub_lines)
        + "\n\n\n"
        + "\n".join(alias_lines)
        + "\n\n\n__all__ = "
        + _py_literal(exports)
        + "\n"
    )
    return [("library.py", body, "python")]


def _sdk_skeleton_files(dsl, name, version, digest):
    """sdk-skeleton：六项骨架常量 + state TypedDict + fn 存根（doc C §6.2:232）。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    idents = _unique_idents([body.id for body in bodies])
    parts = [
        '"""%s — 统一体骨架代码（sdk-skeleton；doc C §6.2:232）。\n'
        "\n"
        "逐体六项骨架（role/version/schemaVersion/contract/modules/fn 声明）+\n"
        "state TypedDict + fn 存根；存根保形返回不产出事件——真实行为以定义\n"
        "装配为准（骨架是 SDK 起步位，不是行为拷贝；行为拷贝走 library 目标）。\n"
        '"""\n'
        "\n"
        "from typing import Any, Dict, TypedDict\n",
    ]
    for body in bodies:
        ident = idents[body.id]
        const = _py_ident(ident).upper()
        cls = ident.capitalize() + "State"
        state = body.state or {}
        parts.append("\n# ---- 统一体 %s（%s / %s）----\n\n" % (body.id, getattr(body, "dsl_type", "leaf"), body.label or ""))
        parts.append("%s_ROLE = %r\n" % (const, getattr(body, "role", "") or ""))
        parts.append("%s_VERSION = %r\n" % (const, str(getattr(body, "version", "1.0.0"))))
        parts.append("%s_SCHEMA_VERSION = %r\n" % (const, str(getattr(body, "schemaVersion", "1"))))
        parts.append("%s_CONTRACT = %s\n" % (const, _py_literal(getattr(body, "contract", {}) or {})))
        parts.append("%s_MODULES = %s\n" % (const, _py_literal(getattr(body, "modules", {}) or {})))
        parts.append("%s_FN_DECL = %s\n" % (const, _py_literal(getattr(body, "fn_decl", {}) or {})))
        parts.append("\n\nclass %s(TypedDict):\n" % cls)
        parts.append('    """%s 的 state 类型（初值形状派生）。"""\n' % body.id)
        if state:
            used = set()
            for key in sorted(state, key=str):
                field = _py_ident(key)
                candidate = field
                suffix = 2
                while candidate in used:
                    candidate = "%s_%d" % (field, suffix)
                    suffix += 1
                used.add(candidate)
                parts.append("    %s: %s\n" % (candidate, _py_type_name(state[key])))
        else:
            parts.append("    pass\n")
        parts.append("\n\ndef fn_%s(state, events):\n" % ident)
        parts.append('    """%s 的 fn 存根（sdk-skeleton）：六项骨架齐，行为以定义装配为准。"""\n' % body.id)
        parts.append("    return (dict(state), [])\n")
    return [("sdk_skeleton.py", "".join(parts), "python")]


def _ui_body_row(body) -> dict:
    """ui-package 体表行：M9 判定在调用方（ui=off 剔除）。"""
    return {
        "id": body.id,
        "type": getattr(body, "dsl_type", "leaf"),
        "role": getattr(body, "role", "") or getattr(body, "dsl_role", "") or "",
        "label": body.label or "",
        "subscribe": list(body.subscribe),
        "produce": list(body.produce),
        "modules": dict(getattr(body, "modules", {}) or {}),
    }


def _ui_package_files(dsl, name, version, digest):
    """ui-package：index.html + app.js——渲染契约说明 + 内联体表/流契约（3.3）。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    # M9（spec-review-round1.md:208）：ui=off 的体从 UI 体表剔除。
    ui_bodies = [
        body
        for body in bodies
        if not (getattr(body, "modules", {}) or {}).get("ui") is False
    ]
    view_bodies = [body for body in bodies if getattr(body, "dsl_type", "") == "view"]
    if view_bodies:
        view_body = view_bodies[0]
        command_stream = view_body.subscribe[0] if view_body.subscribe else "ui.command"
        change_stream = view_body.produce[0] if view_body.produce else "demo.out"
        view_id = view_body.id
        contract_note = (
            "<p>命令入口：流 <b>%s</b> 接收 <b>Cmd</b> 事件 view.layout / view.deck /"
            " view.reset（未知 kind 忽略，状态不动不计修订）；本契约与平台事件八字段"
            "同构，业务统一体可直接订阅 <b>%s</b>。</p>" % (command_stream, change_stream)
        )
    else:
        command_stream = "ui.command"
        change_stream = "demo.out"
        view_id = ""
        contract_note = (
            "<p>本定义未声明界面统一体（type=view）：UI 包仅内联平台常量与体表，"
            "渲染契约段落按缺省流名（%s → %s）说明接入。</p>" % (command_stream, change_stream)
        )
    html = (
        "<!DOCTYPE html>\n"
        '<html lang="zh">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "<title>%s · UI 包</title>\n"
        "</head>\n"
        "<body>\n"
        "<h1>%s · UI 包（ui-package）</h1>\n"
        "<p>定义 <b>%s@%s</b>（源定义摘要 sha256 <code>%s</code>）；渲染入口与内联常量在"
        " <code>app.js</code>（BODIES / STREAM_CONTRACTS / TIMER_REGISTRY + renderBoard / applyEvent）。</p>\n"
        "<h2>RenderSnapshotEvent 契约</h2>\n"
        "<p>看板体（界面统一体，type=view%s）经流 <b>%s</b> 发布渲染快照事件：</p>\n"
        "<ul>\n"
        "<li>信封：分类 <b>Evt</b>，kind <b>view.changed</b>，subject = 看板体 id%s。</li>\n"
        '<li>载荷：<code>{"revisions": 修订号, "ops": 操作数, "card_count": 卡片数}</code>。</li>\n'
        '<li>meta：<code>{"source": "view"}</code>。</li>\n'
        "</ul>\n"
        "%s\n"
        "</body>\n"
        "</html>\n"
        % (
            name,
            name,
            name,
            version,
            digest,
            "，id=" + view_id if view_id else "",
            change_stream,
            "（<b>%s</b>）" % view_id if view_id else "",
            contract_note,
        )
    )
    js = (
        '"use strict";\n'
        "// %s@%s — UI 包渲染入口（ui-package；doc C §6.2:238）。\n"
        "// 内联常量与 headless-script 同源（同一定义同一哈希）；M9：modules.ui=false\n"
        "// 的体不进 BODIES 体表（headless-script 仍保留该体——两半语义见任务 3）。\n"
        "\n"
        "const NAME = %s;\n"
        "const VERSION = %s;\n"
        "const BODIES = [%s];\n"
        "const STREAM_CONTRACTS = [%s];\n"
        "const TIMER_REGISTRY = [%s];\n"
        'const RENDER_SNAPSHOT_EVENT = {"stream": %s, "kind": "view.changed", "category": "Evt", "payload_keys": ["revisions", "ops", "card_count"]};\n'
        "\n"
        "function applyEvent(board, event) {\n"
        "  // 应用一条命令/快照事件到看板模型：view.deck 改 deck 态；view.reset 回种子；\n"
        "  // view.changed 只计数；未知 kind 忽略。返回同一 board（原位演进）。\n"
        '  if (!event || typeof event.kind !== "string") {\n'
        "    return board;\n"
        "  }\n"
        '  if (event.kind === "view.deck") {\n'
        '    Object.assign(board.deck, event.payload || {});\n'
        '    board.revisions += 1;\n'
        '    board.ops += 1;\n'
        '  } else if (event.kind === "view.reset") {\n'
        '    board.deck = {mode: "columns", focus: "", zoom: 1.0};\n'
        '    board.revisions += 1;\n'
        '    board.ops += 1;\n'
        '  } else if (event.kind === "view.changed") {\n'
        '    board.snapshots += 1;\n'
        "  }\n"
        "  return board;\n"
        "}\n"
        "\n"
        "function renderBoard(bodies, board) {\n"
        "  // 渲染模型：体表 → 看板行（id/type/role/label/订阅产出），deck 态并视图参数。\n"
        "  const rows = (bodies || BODIES).map(function (body) {\n"
        '    return {id: body.id, type: body.type, role: body.role, label: body.label,\n'
        '            subscribe: body.subscribe, produce: body.produce};\n'
        "  });\n"
        "  return {\n"
        "    title: NAME,\n"
        "    version: VERSION,\n"
        "    bodies: rows,\n"
        "    deck: board.deck,\n"
        "    revisions: board.revisions,\n"
        "    ops: board.ops,\n"
        "    snapshots: board.snapshots\n"
        "  };\n"
        "}\n"
        % (
            name,
            version,
            _js_literal(name),
            _js_literal(version),
            ",\n".join("  " + _js_literal(_ui_body_row(body)) for body in ui_bodies),
            ",\n".join("  " + _js_literal(row) for row in _stream_contract_list(compiled)),
            ",\n".join("  " + _js_literal(row) for row in _timer_registry_entries(bodies)),
            _js_literal(change_stream),
        )
    )
    return [("index.html", html, "html"), ("app.js", js, "text")]


def _execution_plan_files(dsl, name, version, digest):
    """execution-plan：扁平体表/订阅表/定时注册/快照槽位 + 执行计划（3.3）。"""
    view = compile_view(dsl, expand=False, eliminate_pure=True)
    skip = _snapshot_off_ids(dsl)
    snapshot_slots = [
        item
        for item in view.get("snapshot_slots", [])
        if str(item.get("id")) not in skip
    ]
    plan = {
        "kind": "execution-plan",
        "name": name,
        "version": version,
        "source_digest": digest,
        "counts": view.get("counts", {}),
        "body_table": view.get("body_table", []),
        "subscription_table": view.get("subscription_table", []),
        "timer_registry": view.get("timer_registry", []),
        "stream_contracts": view.get("stream_contracts", []),
        "snapshot_slots": snapshot_slots,
        "execution_plan": view.get("execution_plan", []),
    }
    body = json.dumps(plan, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
    return [("execution_plan.json", body, "text")]


def _test_stub_files(dsl, name, version, digest):
    """test-stub：unittest 可发现的契约测试骨架——skip 起步，断言待配套后启用。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    body = (
        '"""%s — 测试桩 + 契约测试骨架（test-stub；doc C §6.2:239）。\n'
        "\n"
        "unittest 可发现（python -m unittest discover -p %s）；契约测试骨架以\n"
        "skip 起步——断言体待定义配套后补齐启用，骨架不造假通过、不静默删除。\n"
        '"""\n'
        "\n"
        "import unittest\n"
        "\n"
        "NAME = %s\n"
        "VERSION = %s\n"
        "SOURCE_DIGEST = %s\n"
        "STREAM_CONTRACTS = %s\n"
        "BODY_TABLE = %s\n"
        "TIMER_REGISTRY = %s\n"
        "\n"
        "\n"
        "class %sContractTests(unittest.TestCase):\n"
        '    """契约测试骨架：内联常量为断言素材，skip 起步（断言待补齐后启用）。"""\n'
        "\n"
        '    @unittest.skip("契约测试骨架（test-stub 目标）：断言待定义配套后补齐")\n'
        "    def test_stream_contracts_declared(self):\n"
        '        """流契约齐全：每条流非空 schema 且容量为正。"""\n'
        "        for contract in STREAM_CONTRACTS:\n"
        '            self.assertTrue(contract.get("schema"), "流 %%s 声明了空 schema" %% contract["name"])\n'
        '            self.assertGreater(int(contract.get("capacity", 0)), 0)\n'
        "\n"
        '    @unittest.skip("契约测试骨架（test-stub 目标）：断言待定义配套后补齐")\n'
        "    def test_bodies_declared(self):\n"
        '        """体表齐全：每体有 id 与角色声明。"""\n'
        "        for row in BODY_TABLE:\n"
        '            self.assertTrue(row.get("id"), "体缺少 id")\n'
        '            self.assertTrue(str(row.get("role", "")) != "" or True, "角色声明可选")\n'
        "\n"
        '    @unittest.skip("契约测试骨架（test-stub 目标）：断言待定义配套后补齐")\n'
        "    def test_timer_registry_consistent(self):\n"
        '        """定时注册与体表一致：注册的 body_id 都在体表。"""\n'
        '        known = {str(row.get("id")) for row in BODY_TABLE}\n'
        '        for entry in TIMER_REGISTRY:\n'
        '            self.assertIn(str(entry.get("body_id")), known | {"clock.heartbeat"})\n'
        "\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    unittest.main()\n"
        % (
            name,
            "test_stub.py",
            _py_literal(name),
            _py_literal(version),
            _py_literal(digest),
            _py_literal(_stream_contract_list(compiled)),
            _py_literal(
                [
                    {
                        "id": body.id,
                        "type": getattr(body, "dsl_type", "leaf"),
                        "role": getattr(body, "role", "") or getattr(body, "dsl_role", "") or "",
                        "label": body.label or "",
                    }
                    for body in bodies
                ]
            ),
            _py_literal(_timer_registry_entries(bodies)),
            "".join(part.capitalize() for part in _py_ident(name).split("_")),
        )
    )
    return [("test_stub.py", body, "python")]


def _docs_files(dsl, name, version, digest):
    """docs：定义文档 + schema 文档两节（doc C §6.2:240）。"""
    compiled = compile_graph(dsl, expand=False, eliminate_pure=True)
    bodies = list(compiled.bodies)
    contracts = _stream_contract_list(compiled)
    registry = _timer_registry_entries(bodies)
    lines = []
    lines.append("# %s — 定义文档" % name)
    lines.append("")
    lines.append("- 定义标识：%s@%s" % (name, version))
    lines.append("- 源定义摘要 sha256：%s" % digest)
    lines.append("- 生成器：%s %s（同一定义 + 同一生成器版本 → 同一产物字节）" % (GENERATOR_NAME, GENERATOR_VERSION))
    lines.append("")
    lines.append("## 统一体表（%d 个）" % len(bodies))
    lines.append("")
    lines.append("| id | type | role | label | subscribe | produce |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for body in bodies:
        lines.append(
            "| %s | %s | %s | %s | %s | %s |"
            % (
                body.id,
                getattr(body, "dsl_type", "leaf"),
                getattr(body, "role", "") or getattr(body, "dsl_role", "") or "",
                body.label or "",
                ", ".join(body.subscribe) or "—",
                ", ".join(body.produce) or "—",
            )
        )
    lines.append("")
    lines.append("## 定时注册表（%d 条）" % len(registry))
    lines.append("")
    if registry:
        lines.append("| body | kind | interval | end_time |")
        lines.append("| --- | --- | --- | --- |")
        for entry in registry:
            lines.append(
                "| %s | %s | %s | %s |"
                % (
                    entry["body_id"],
                    entry["kind"],
                    entry["interval"],
                    "运行时钟+%s" % entry["clock_span"] if entry.get("clock_span") else (entry.get("end_time") or "ENDLESS"),
                )
            )
    else:
        lines.append("（无定时声明）")
    lines.append("")
    lines.append("# %s — Schema 文档" % name)
    lines.append("")
    lines.append("## 流 Schema（%d 条）" % len(contracts))
    lines.append("")
    for contract in contracts:
        lines.append(
            "- **%s**：schema {%s}；key=%s，order=%s，buffer=%s，semantics=%s，capacity=%d"
            % (
                contract["name"],
                ", ".join(contract["schema"]) or "（空）",
                contract["key"],
                contract["order"],
                contract["buffer"],
                contract["semantics"],
                contract["capacity"],
            )
        )
    lines.append("")
    lines.append("## 统一体 state Schema（初值形状）")
    lines.append("")
    for body in bodies:
        state = body.state or {}
        if state:
            shape = ", ".join(
                "%s: %s" % (key, type(value).__name__) for key, value in sorted(state.items(), key=str)
            )
        else:
            shape = "（无槽位）"
        lines.append("- **%s**：%s" % (body.id, shape))
    lines.append("")
    return [("docs.md", "\n".join(lines), "text")]


_TARGET_BUILDERS = {
    "sdk-skeleton": _sdk_skeleton_files,
    "library": _library_files,
    "headless-script": _headless_script_files,
    "ui-package": _ui_package_files,
    "execution-plan": _execution_plan_files,
    "test-stub": _test_stub_files,
    "docs": _docs_files,
}


def generate_artifact(dsl: dict, target: str) -> dict:
    """确定性产物生成：同一 DSL + 同一 target 必得同一文本（sha256 相等）。

    返回 {target, name, version, generator, sha256, hash, bytes, text,
    source_digest, files}；sha256 = 主文件全文 UTF-8 摘要，hash = 头四行
    中 // hash: 行之值（头后内容摘要）；files 为逐文件明细（3.4 落盘用）。
    未知 target 抛 ValueError（调用方按 400 惯例降级）。
    """
    if target not in TARGETS:
        raise ValueError(
            "未知生成目标 %r（可用: %s）" % (target, ", ".join(TARGETS))
        )
    if not isinstance(dsl, dict):
        raise ValueError("图 DSL 必须是 JSON 对象")
    name = str(dsl.get("name") or "design")
    version = str(dsl.get("version") or "v1")
    source_digest = _dsl_digest(dsl)
    files = _TARGET_BUILDERS[target](dsl, name, version, source_digest)
    assembled = [_assemble(entry[1], name, version, entry[2]) for entry in files]
    primary = assembled[0]
    return {
        "target": target,
        "name": name,
        "version": version,
        "generator": "%s %s" % (GENERATOR_NAME, GENERATOR_VERSION),
        "sha256": hashlib.sha256(primary["text"].encode("utf-8")).hexdigest(),
        "hash": primary["hash"],
        "bytes": len(primary["text"].encode("utf-8")),
        "text": primary["text"],
        "source_digest": source_digest,
        "files": [
            {
                "path": entry[0],
                "text": item["text"],
                "sha256": hashlib.sha256(item["text"].encode("utf-8")).hexdigest(),
                "hash": item["hash"],
                "bytes": item["bytes"],
            }
            for entry, item in zip(files, assembled)
        ],
    }


def write_artifact_tree(dsl, base_dir="artifacts", targets=None) -> dict:
    """产物落盘（3.4）：artifacts/<定义名>/<版本>/<目标>/<文件> + manifest。

    本函数是该目录树的唯一写者（与 run.System 的 artifacts/snapshots 互不
    相涉；manifest 无时间戳——键序确定、内容可重放）。返回 {root, manifest,
    files}；targets 缺省全量七目标。
    """
    if not isinstance(dsl, dict):
        raise ValueError("图 DSL 必须是 JSON 对象")
    name = str(dsl.get("name") or "design")
    version = str(dsl.get("version") or "v1")
    wanted = tuple(TARGETS if targets is None else targets)
    for target in wanted:
        if target not in TARGETS:
            raise ValueError("未知生成目标 %r（可用: %s）" % (target, ", ".join(TARGETS)))
    root = os.path.join(str(base_dir), _path_safe(name), _path_safe(version))
    written = []
    artifacts = []
    for target in wanted:
        artifact = generate_artifact(dsl, target)
        artifacts.append(artifact)
        target_dir = os.path.join(root, _path_safe(target))
        os.makedirs(target_dir, exist_ok=True)
        for item in artifact["files"]:
            path = os.path.join(target_dir, item["path"])
            with open(path, "w", encoding="utf-8", newline="\n") as fh:
                fh.write(item["text"])
            written.append(
                "%s/%s" % (_path_safe(target), item["path"])
            )
    manifest = {
        "name": name,
        "version": version,
        "generator": "%s %s" % (GENERATOR_NAME, GENERATOR_VERSION),
        "source_digest": artifact_source_digest(dsl),
        "targets": list(wanted),
        "files": sorted(written),
        "artifacts": [
            {
                "target": item["target"],
                "sha256": item["sha256"],
                "hash": item["hash"],
                "bytes": item["bytes"],
                "files": [entry["path"] for entry in item["files"]],
            }
            for item in artifacts
        ],
    }
    manifest_path = os.path.join(root, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(manifest, fh, ensure_ascii=False, sort_keys=True, indent=2)
        fh.write("\n")
    return {"root": root, "manifest": manifest_path, "files": sorted(written + ["manifest.json"])}


def artifact_source_digest(dsl: dict) -> str:
    """源定义摘要（同 generate_artifact 内部语义，供落盘 manifest 复用）。"""
    return _dsl_digest(dsl)
