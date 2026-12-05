# -*- coding: utf-8 -*-
"""任务 5（P0-1 平台即统一体）：设计器六体——平台自身也长在统一体树上。

任务 9（P9/H25 doc A §4 树 :172-175）追加设计面四视图体（timer_view/
snapshot_diff_view/refactor_log_view/console_view）——§4 树六枚视图类统一体
（:171-175）凑齐；四体卡片同构（:236 逐字）、手工装配面体不进平台注册表。

六体契约（doc A §3:95-146；doc C §9:338-349；tasks.md 5.1）：

  体 id          角色            订阅                产出
  input_source   源角色          sys.designer.bus    user.input（Evt）
  designer       设计角色        bus + timer.ticks   model.changed/selection.changed/
                                                     view.state/compile.request
  validator      校验角色        bus                 problem.report
  compiler       编译角色        bus                 compile.result/execution.plan
  renderer       视图角色（物化） bus                 RenderSnapshot（字面 kind，任务 10）
  problem_view   视图角色        bus                 —（末梢，无产出）

四视图体契约（任务 9；doc A §4:172-175——同订阅总线、卡片同构 :236）：

  体 id               角色      源事件            产出
  timer_view          视图角色  model.changed     view.timer（草稿定时注册物化）
  snapshot_diff_view  视图角色  model.changed     view.snapshot（草稿逐版差异）
  refactor_log_view   视图角色  model.changed     view.refactor（待入账重构镜像）
  console_view        视图角色  console.eval      view.console（求值历史 ≤12）

流命名（任务 5 声明）：单一内部流 ``sys.designer.bus``（常量
``DESIGNER_BUS_STREAM``）——请求与产物同流（生命周期 sys.lifecycle 先例：
Cmd 请求与 Evt 产物共流，靠 cat/kind 区分），schema ＝ ``DESIGNER_KINDS``。
流与 kind 均不进 compile_graph 产物（不触碰 _body_dict/编译视图口径），
``INTERNAL_STREAMS`` 收录后遥测/回放口径自动排除。

事件链（doc A §4:149-176 统一体树事件流）：

  HTTP POST /api/designer/event（UI kind）
    → Cmd user.input ──> input_source
    → Evt user.input ──> designer（模型/历史/选择/视口真值 + 双定时节拍）
    → Evt model.changed → validator（validate_design/lint 纯函数）→ problem.report
                        → compiler（compile_graph 纯函数）→ compile.result
                                                             + execution.plan
    → renderer（物化）→ RenderSnapshot → problem_view（问题面板末梢）

事件链在 POST 处理器内同步步进到静默（System.designer_event 持锁
``_drain_designer``，与 _drain_lifecycle 同机制——pump 安全：正常泵帧期间
该流恒空，engine.iterate 不见设计器事件）；唯一定时器例外：designer 双定时
（autosave 30s / autovalidate 2s，timer_registrations 注册进唯一堆）在泵帧
由 TimerEvent 驱动——autovalidate 仅在模型自上次校验后变更时补发
model.changed（emit-if-dirty，总线静止于 0 深度，queue_level 口径对称）。

快照策略（任务 5 声明）：六体保留默认 snapshot_parts（非空——引擎按体逐片
快照），草稿随 persist/restore 对称存取（refresh 后模型仍在）；undo/redo/
history 全在后端 designer.state（模型真相唯一），localStorage 不作真相。

MF-19（config/designer.py 纯函数化）与生命周期 validate 接线（任务 4 交接点
(a)）：ValidatorBody.validate_definition_payload 为生命周期 validate 的真校验
（schema 全字段 + linter 纯函数，error 级阻断、warning 记录不阻断）——
DefinitionStore.validate_definition 过渡跑器降为委托（lazy import，规避环）。
"""

from __future__ import annotations

import copy
import json
import time

from config.definition_store import validate_body_definition
from config.designer import template_dsl, validate_design
from config.graph import (
    DESIGNER_BUS_STREAM,
    DESIGNER_KINDS,
    DESIGNER_UI_KINDS,
    TIMER_TICKS_STREAM,
)
from config.linter import enrich_issue_paths, lint_graph
from config.safefixes import scan_safefixes
from config.graph import compile_graph
from engine.body import Body
from engine.envelope import new_event


# 撤销/重做栈上限（与既有 ops.js 侧 100 条对齐；UI 纯渲染化后真值移此）
DESIGNER_HISTORY_LIMIT = 100
# 双定时节拍（tasks.md 5.1：(designer, autosave, 30s, end_time) 与
# (designer, autovalidate, 2s, end_time)；end_time None＝无限，经唯一堆注册）
DESIGNER_AUTOSAVE_INTERVAL = 30.0
DESIGNER_AUTOVALIDATE_INTERVAL = 2.0


# ---------------- 纯工具（模型序列化/路径/种子） ----------------


def canonical_model_text(model) -> str:
    """草稿规范化文本：历史栈去重与撤销/重做真相的确定性序列化。"""
    return json.dumps(
        model if isinstance(model, dict) else {},
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def parse_model_text(text):
    """解析草稿文本；非法（非 JSON 对象）返回 None。"""
    try:
        model = json.loads(text)
    except (TypeError, ValueError):
        return None
    return model if isinstance(model, dict) else None


def seed_model() -> dict:
    """空模型种子：最小可渲染草稿（add_node 探针从空模型起步）。"""
    return {"name": "design", "streams": [], "bodies": []}


def _design_meta(model) -> dict:
    """design 元数据兜底（ops.js ensureDesignMeta 的服务端最小镜像：节点坐标表）。"""
    design = model.get("design")
    if not isinstance(design, dict):
        design = {}
        model["design"] = design
    nodes = design.get("nodes")
    if not isinstance(nodes, dict):
        nodes = {}
        design["nodes"] = nodes
    return design


def _find_body(model, body_id):
    """按 id 查草稿体节点；不存在返回 None。"""
    for node in model.get("bodies") or []:
        if isinstance(node, dict) and node.get("id") == body_id:
            return node
    return None


def _set_path(node, path, value) -> bool:
    """点路径深设置（set_property：如 params.threshold）；路径空返回 False。"""
    keys = [key for key in str(path or "").split(".") if key]
    if not keys:
        return False
    cursor = node
    for key in keys[:-1]:
        nxt = cursor.get(key)
        if not isinstance(nxt, dict):
            nxt = {}
            cursor[key] = nxt
        cursor = nxt
    cursor[keys[-1]] = value
    return True


def _delete_path(node, path) -> bool:
    """点路径深删除（delete_property）；路径不存在返回 False。"""
    keys = [key for key in str(path or "").split(".") if key]
    if not keys:
        return False
    cursor = node
    for key in keys[:-1]:
        nxt = cursor.get(key)
        if not isinstance(nxt, dict):
            return False
        cursor = nxt
    if keys[-1] not in cursor:
        return False
    cursor.pop(keys[-1])
    return True


# ---------------- 源角色：input_source ----------------


class InputSourceBody(Body):
    """源角色：HTTP 编辑信封（Cmd user.input）→ 用户输入事件（Evt user.input）。

    seq 为体侧单调输入序号（信封事件 id 不回放、不可比）；payload 原样透传
    {kind, payload}，设计器负责分派——源角色不做业务判断（doc A §3）。
    """

    def __init__(self):
        super().__init__(
            id="input_source",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={"received": 0, "seq": 0},
            fn=self._apply,
            label="设计器输入源",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Cmd" or event.kind != "user.input":
                continue
            new_state["received"] = int(new_state.get("received", 0)) + 1
            new_state["seq"] = int(new_state.get("seq", 0)) + 1
            payload = event.payload or {}
            out.append(
                new_event(
                    "Evt",
                    "user.input",
                    "designer",
                    {
                        "kind": str(payload.get("kind") or ""),
                        "payload": dict(payload.get("payload") or {}),
                        "seq": int(new_state["seq"]),
                    },
                    {
                        "origin": str(event.id),
                        "source": str((event.meta or {}).get("source") or ""),
                    },
                    ts=float(event.ts),
                )
            )
        return new_state, out


# ---------------- 设计角色：designer ----------------


class DesignerBody(Body):
    """设计角色：设计器状态真值体——模型/历史/选择/视口 + 双定时节拍。

    状态（model+view+history；doc A §3:95-146 designer 行）全部后端化：
    UI 编辑（ops.js 纯渲染化）只经 /api/designer/event 提交 kind，本地不再
    持有模型真相；撤销/重做栈在此（history/future ≤100，连续去重、新变更清
    future）；dirty ＝ rev 与已保存修订之差，由 render 端点带出。
    """

    def __init__(self):
        super().__init__(
            id="designer",
            subscribe=[DESIGNER_BUS_STREAM, TIMER_TICKS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "model": {},          # 设计草稿（设计器 DSL dict；解析真值）
                "text": "",           # 草稿规范化文本（历史/去重序列化）
                "history": [],        # 撤销栈：既往草稿文本快照（≤100）
                "future": [],         # 重做栈：被撤销弹出的草稿文本（≤100）
                "selection": [],      # 选中体 id 列表
                "view": {},           # 视口/网格/吸附（客户端视图状态镜像）
                "seq": 0,             # 已处理用户输入数
                "rev": 0,             # 模型修订号（每次模型变更 +1）
                "validated_rev": 0,   # 最近经校验链的修订号（autovalidate emit-if-dirty）
                "saved_rev": 0,       # 最近一次保存/发布对齐的修订号（dirty 计算）
                "beats": {"autosave": 0, "autovalidate": 0},  # 定时节拍计数（可观察）
                "last_error": None,   # 最近一次 kind 级拒绝原因（不抛出）
                "updated": 0.0,
            },
            fn=self._apply,
            label="设计器",
        )

    # ---- 批处理（engine 契约：(state, [events])） ----

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat == "Tmr" and event.kind == "timer.tick":
                out.extend(self._on_timer(new_state, event))
            elif event.cat == "Evt" and event.kind == "user.input":
                out.extend(self._on_input(new_state, event))
        return new_state, out

    # ---- 定时节拍（唯一定时器：TimerEvent 驱动，不新建定时机制） ----

    def _on_timer(self, state, event) -> list:
        payload = event.payload or {}
        if payload.get("body_id") != self.id:
            return []
        kind = str(payload.get("kind") or "")
        if kind not in ("autosave", "autovalidate"):
            return []
        beats = dict(state.get("beats") or {})
        beats[kind] = int(beats.get(kind, 0)) + 1
        state["beats"] = beats
        state["updated"] = float(event.ts)
        if kind == "autovalidate":
            # emit-if-dirty：仅当模型自上次校验后变更才补发 model.changed——
            # HTTP 排空路径每次提交即同步走完整校验链（validated_rev==rev），
            # 正常泵帧期间总线静止（queue_level 原始/过滤口径对称，test_m6）。
            rev = int(state.get("rev", 0))
            if rev > int(state.get("validated_rev", 0)):
                state["validated_rev"] = rev
                return [self._model_event(state, "autovalidate")]
        # autosave：节拍存在且可观察（beats 计数经 render 端点带出）。草稿
        # 落盘由任务 13 完成——System.pump 泵帧后观察 beats.autosave 增量写
        # 盘（run.py _autosave_draft_tick，TimerEvent 驱动、唯一定时器堆不
        # 新增机制）；体保持纯函数，文件 I/O 不进体。
        return []

    # ---- 用户输入分派（DESIGNER_UI_KINDS 12 项） ----

    def _on_input(self, state, event) -> list:
        payload = event.payload or {}
        kind = str(payload.get("kind") or "")
        body = payload.get("payload")
        body = dict(body) if isinstance(body, dict) else {}
        state["seq"] = int(state.get("seq", 0)) + 1
        if kind == "select":
            ids = body.get("ids")
            state["selection"] = (
                [str(item) for item in ids if isinstance(item, (str, int))]
                if isinstance(ids, list)
                else []
            )
            state["updated"] = float(event.ts)
            return [self._selection_event(state)]
        if kind == "set_view":
            view = body.get("view")
            if not isinstance(view, dict):
                state["last_error"] = "set_view 需要 view 对象"
                return []
            merged = dict(state.get("view") or {})
            merged.update(view)
            state["view"] = merged
            state["updated"] = float(event.ts)
            return [self._view_event(state)]
        if kind == "undo":
            return self._undo(state, event)
        if kind == "redo":
            return self._redo(state, event)
        return self._mutate(state, event, kind, body)

    # ---- 模型变更（9 个 kind 共用提交咽喉） ----

    def _mutate(self, state, event, kind, body) -> list:
        model = copy.deepcopy(state.get("model") or {})
        if kind != "set_model" and not model:
            model = seed_model()
        error = ""
        if kind == "set_model":
            parsed = parse_model_text(body.get("text"))
            if parsed is None:
                error = "set_model 文本不是合法 JSON 对象"
            else:
                model = parsed
        elif kind == "add_node":
            name = str(body.get("name") or "")
            if not name:
                error = "add_node 需要 name"
            elif _find_body(model, name) is not None:
                error = "add_node 体 id 重复: %s" % name
            else:
                nodes = model.setdefault("bodies", [])
                nodes.append(
                    {
                        "id": name,
                        "type": str(body.get("type") or ""),
                        "label": str(body.get("label") or name),
                        "subscribe": [],
                        "produce": [],
                    }
                )
                coords = _design_meta(model)["nodes"]
                coords[name] = {
                    "x": float(body.get("x") if body.get("x") is not None else 40),
                    "y": float(body.get("y") if body.get("y") is not None else 40),
                }
        elif kind == "move_node":
            body_id = str(body.get("id") or "")
            if _find_body(model, body_id) is None:
                error = "move_node 未找到体: %r" % (body.get("id"),)
            else:
                _design_meta(model)["nodes"][body_id] = {
                    "x": float(body.get("x") if body.get("x") is not None else 0),
                    "y": float(body.get("y") if body.get("y") is not None else 0),
                }
        elif kind == "delete_node":
            body_id = str(body.get("id") or "")
            node = _find_body(model, body_id)
            if node is None:
                error = "delete_node 未找到体: %r" % (body.get("id"),)
            else:
                model["bodies"] = [
                    item for item in model.get("bodies") or [] if item is not node
                ]
                _design_meta(model)["nodes"].pop(body_id, None)
                # 选择集随删除裁剪（设计器自身状态职责）
                selection = [
                    item for item in state.get("selection") or [] if item != body_id
                ]
                if selection != (state.get("selection") or []):
                    state["selection"] = selection
        elif kind == "connect":
            error = self._connect(model, body)
        elif kind == "disconnect":
            error = self._disconnect(model, body)
        elif kind == "set_property":
            node = _find_body(model, str(body.get("id") or ""))
            if node is None:
                error = "set_property 未找到体: %r" % (body.get("id"),)
            elif not _set_path(node, body.get("path"), body.get("value")):
                error = "set_property 路径为空: %r" % (body.get("path"),)
        elif kind == "delete_property":
            node = _find_body(model, str(body.get("id") or ""))
            if node is None:
                error = "delete_property 未找到体: %r" % (body.get("id"),)
            elif not _delete_path(node, body.get("path")):
                error = "delete_property 路径不存在: %r" % (body.get("path"),)
        elif kind == "apply_template":
            try:
                model = template_dsl(str(body.get("name") or ""), body.get("params"))
            except (ValueError, TypeError) as exc:
                error = "apply_template 失败: %s" % (exc,)
        else:
            error = "未知设计器动作: %r" % (kind,)
        if error:
            state["last_error"] = error
            state["updated"] = float(event.ts)
            return []
        # 幂等咽喉（任务 5.5）：UI 纯渲染化后每次结构刷新都会重放 set_model——
        # 规范化文本未变（等价重放/重复保存/落点未动的 move_node）时不增修订号、
        # 不入历史、不清重做栈、不产出事件；撤销栈只记真实变更。
        if canonical_model_text(model) == str(state.get("text") or ""):
            state["last_error"] = None
            state["updated"] = float(event.ts)
            return []
        return self._commit(state, model, event, reason=kind)

    @staticmethod
    def _connect(model, body) -> str:
        """连线：src→dst 增 wire.<src>.<dst> 流 + 双方端口挂接（幂等）。"""
        src_id = str(body.get("src") or "")
        dst_id = str(body.get("dst") or "")
        src = _find_body(model, src_id)
        dst = _find_body(model, dst_id)
        if src is None or dst is None:
            return "connect 需要已存在的 src/dst 体（%r→%r）" % (src_id, dst_id)
        stream_name = "wire.%s.%s" % (src_id, dst_id)
        streams = model.setdefault("streams", [])
        if not any(
            isinstance(spec, dict) and spec.get("name") == stream_name
            for spec in streams
        ):
            streams.append(
                {
                    "name": stream_name,
                    "schema": ["wire.tick"],
                    "key": "subject",
                    "order": "FIFO",
                    "buffer": "Bounded",
                    "semantics": "Snapshot",
                    "capacity": 64,
                }
            )
        if stream_name not in (src.get("produce") or []):
            src.setdefault("produce", []).append(stream_name)
        if stream_name not in (dst.get("subscribe") or []):
            dst.setdefault("subscribe", []).append(stream_name)
        return ""

    @staticmethod
    def _disconnect(model, body) -> str:
        """拆线：移除 wire 流与双方端口挂接（不存在的连线报错）。"""
        src_id = str(body.get("src") or "")
        dst_id = str(body.get("dst") or "")
        src = _find_body(model, src_id)
        dst = _find_body(model, dst_id)
        if src is None or dst is None:
            return "disconnect 需要已存在的 src/dst 体（%r→%r）" % (src_id, dst_id)
        stream_name = "wire.%s.%s" % (src_id, dst_id)
        streams = model.setdefault("streams", [])
        known = any(
            isinstance(spec, dict) and spec.get("name") == stream_name
            for spec in streams
        )
        if not known:
            return "disconnect 连线不存在: %s" % stream_name
        model["streams"] = [
            spec
            for spec in streams
            if not (isinstance(spec, dict) and spec.get("name") == stream_name)
        ]
        src["produce"] = [
            name for name in (src.get("produce") or []) if name != stream_name
        ]
        dst["subscribe"] = [
            name for name in (dst.get("subscribe") or []) if name != stream_name
        ]
        return ""

    # ---- 提交（历史入栈 + 修订号 + 四类产出事件） ----

    def _commit(self, state, model, event, reason) -> list:
        text = canonical_model_text(model)
        prev = str(state.get("text") or "")
        history = list(state.get("history") or [])
        if prev and (not history or history[-1] != prev):
            history.append(prev)
            history = history[-DESIGNER_HISTORY_LIMIT:]
        state["model"] = model
        state["text"] = text
        state["history"] = history
        state["future"] = []  # 新模型变更清空重做栈
        state["rev"] = int(state.get("rev", 0)) + 1
        # HTTP 排空路径每次提交即同步走完整校验链；定时路径由 autovalidate
        # emit-if-dirty 兜底（rev > validated_rev 时补发）。
        state["validated_rev"] = int(state["rev"])
        state["last_error"] = None
        state["updated"] = float(event.ts)
        return [self._model_event(state, reason), self._compile_event(state, reason)]

    def _undo(self, state, event) -> list:
        history = list(state.get("history") or [])
        if not history:
            state["last_error"] = "撤销栈为空"
            state["updated"] = float(event.ts)
            return []
        current = str(state.get("text") or "")
        prev = history.pop()
        parsed = parse_model_text(prev)
        if parsed is None:
            state["history"] = history
            state["last_error"] = "撤销快照不可解析"
            state["updated"] = float(event.ts)
            return []
        future = list(state.get("future") or [])
        if current:
            future.append(current)
            future = future[-DESIGNER_HISTORY_LIMIT:]
        state["history"] = history
        state["future"] = future
        state["model"] = parsed
        state["text"] = prev
        state["rev"] = int(state.get("rev", 0)) + 1
        state["validated_rev"] = int(state["rev"])
        state["last_error"] = None
        state["updated"] = float(event.ts)
        return [self._model_event(state, "undo"), self._compile_event(state, "undo")]

    def _redo(self, state, event) -> list:
        future = list(state.get("future") or [])
        if not future:
            state["last_error"] = "重做栈为空"
            state["updated"] = float(event.ts)
            return []
        current = str(state.get("text") or "")
        nxt = future.pop()
        parsed = parse_model_text(nxt)
        if parsed is None:
            state["future"] = future
            state["last_error"] = "重做快照不可解析"
            state["updated"] = float(event.ts)
            return []
        history = list(state.get("history") or [])
        if current:
            history.append(current)
            history = history[-DESIGNER_HISTORY_LIMIT:]
        state["history"] = history
        state["future"] = future
        state["model"] = parsed
        state["text"] = nxt
        state["rev"] = int(state.get("rev", 0)) + 1
        state["validated_rev"] = int(state["rev"])
        state["last_error"] = None
        state["updated"] = float(event.ts)
        return [self._model_event(state, "redo"), self._compile_event(state, "redo")]

    # ---- 产出事件（顺序：model.changed → selection.changed → view.state → compile.request） ----

    def _model_event(self, state, reason) -> object:
        return new_event(
            "Evt",
            "model.changed",
            "designer",
            {
                "reason": str(reason),
                "rev": int(state.get("rev", 0)),
                "seq": int(state.get("seq", 0)),
                "model": copy.deepcopy(state.get("model") or {}),
            },
            {"body": self.id},
            ts=time.time(),
        )

    def _selection_event(self, state) -> object:
        return new_event(
            "Evt",
            "selection.changed",
            "designer",
            {"ids": list(state.get("selection") or [])},
            {"body": self.id},
            ts=time.time(),
        )

    def _view_event(self, state) -> object:
        return new_event(
            "Evt",
            "view.state",
            "designer",
            {"view": dict(state.get("view") or {})},
            {"body": self.id},
            ts=time.time(),
        )

    def _compile_event(self, state, reason) -> object:
        return new_event(
            "Evt",
            "compile.request",
            "designer",
            {
                "reason": str(reason),
                "rev": int(state.get("rev", 0)),
                "model": copy.deepcopy(state.get("model") or {}),
            },
            {"body": self.id},
            ts=time.time(),
        )

    # ---- 定时声明（register_system_timers → 唯一堆） ----

    def timer_registrations(self) -> list[dict]:
        """双定时节拍：autosave 30s / autovalidate 2s（end_time None＝无限）。"""
        return [
            {
                "body_id": self.id,
                "kind": "autosave",
                "interval": DESIGNER_AUTOSAVE_INTERVAL,
                "end_time": None,
            },
            {
                "body_id": self.id,
                "kind": "autovalidate",
                "interval": DESIGNER_AUTOVALIDATE_INTERVAL,
                "end_time": None,
            },
        ]


# ---------------- 校验角色：validator ----------------


class ValidatorBody(Body):
    """校验角色：model.changed → validate_design/lint 纯函数 → problem.report。

    生命周期 validate 接线（任务 4 交接点 (a)）：
    ``validate_definition_payload`` 为 registry validate 请求的真校验——schema
    全字段校验（config.definition_store.validate_body_definition）+ 图 linter
    纯函数；linter error 级阻断（HTTP 400），warning 记录不阻断。
    DefinitionStore.validate_definition 过渡跑器降为委托（lazy import）。
    """

    def __init__(self):
        super().__init__(
            id="validator",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={"reports": 0, "last": None},
            fn=self._apply,
            label="设计校验体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Evt" or event.kind != "model.changed":
                continue
            payload = event.payload or {}
            model = payload.get("model")
            report = self.evaluate(model)
            new_state["reports"] = int(new_state.get("reports", 0)) + 1
            record = {
                "rev": int(payload.get("rev", 0)),
                "reason": str(payload.get("reason") or ""),
                "report": report,
                "ts": float(event.ts),
            }
            new_state["last"] = copy.deepcopy(record)
            out.append(
                new_event(
                    "Evt",
                    "problem.report",
                    "designer",
                    copy.deepcopy(record),
                    {"body": self.id},
                    ts=time.time(),
                )
            )
        return new_state, out

    # ---- 设计草稿校验（纯函数复用，绝不抛出） ----

    @staticmethod
    def evaluate(model) -> dict:
        """草稿校验：config.designer.validate_design（编译+lint+环检测纯函数）。"""
        return validate_design(model if isinstance(model, dict) else {})

    # ---- 生命周期 validate 真校验（任务 5 接线；纯函数） ----

    @staticmethod
    def validate_definition_payload(definition) -> dict:
        """生命周期 validate 真校验：schema 全字段 + linter 纯函数。

        返回 ``{schema, errors, lint, safefix}``——errors 非空即 schema 阶段拒绝；
        ``lint`` 为 None（schema 失败或 definition 无图 DSL）或
        ``{ok, error, summary, issues}``（error 级阻断、warning 记录）；
        ``safefix`` 为安全修复候选（v3-7 任务 4 / P4-H32：config.safefixes.
        scan_safefixes 白名单五码命中清单，各分支都给——schema 失败态的
        version/modules 补全正是修复候选）。纯函数：深拷贝、不挂载、不落盘、
        绝不抛出。lint issues 含字段级 ``path``（enrich_issue_paths 富化，
        判据 5——lint_graph 原始 6 键输出不动）。
        """
        definition = definition if isinstance(definition, dict) else {}
        errors = validate_body_definition(definition)
        if errors:
            return {
                "schema": False,
                "errors": list(errors),
                "lint": None,
                "safefix": scan_safefixes(definition),
            }
        graph = definition.get("graph")
        if not isinstance(graph, dict) or not graph:
            return {
                "schema": True,
                "errors": [],
                "lint": None,
                "safefix": scan_safefixes(definition),
            }
        try:
            compiled = compile_graph(copy.deepcopy(graph))
            lint = enrich_issue_paths(lint_graph(compiled, dsl=graph))
        except Exception as exc:  # ConfigError 及意外内部错误一律降级
            message = "%s: %s" % (type(exc).__name__, exc)
            return {
                "schema": True,
                "errors": [],
                "lint": {
                    "ok": False,
                    "error": message,
                    "summary": {"errors": 1, "warnings": 0, "rules": 0},
                    "issues": [],
                },
                "safefix": scan_safefixes(definition),
            }
        summary = lint.get("summary") or {}
        error_count = int(summary.get("errors", 0))
        return {
            "schema": True,
            "errors": [],
            "lint": {
                "ok": error_count == 0,
                "error": None,
                "summary": {
                    "errors": error_count,
                    "warnings": int(summary.get("warnings", 0)),
                    "rules": int(summary.get("rules", 0)),
                },
                "issues": [
                    dict(issue)
                    for issue in lint.get("issues") or []
                    if isinstance(issue, dict) and issue.get("level") == "error"
                ],
            },
            "safefix": scan_safefixes(definition),
        }


# ---------------- 编译角色：compiler ----------------


class CompilerBody(Body):
    """编译角色：compile.request → compile_graph 纯函数 → compile.result + execution.plan。"""

    def __init__(self):
        super().__init__(
            id="compiler",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={"compiles": 0, "last": None},
            fn=self._apply,
            label="设计编译体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        out = []
        for event in events:
            if event.cat != "Evt" or event.kind != "compile.request":
                continue
            payload = event.payload or {}
            result = self.compile_model(payload.get("model"))
            new_state["compiles"] = int(new_state.get("compiles", 0)) + 1
            record = {
                "rev": int(payload.get("rev", 0)),
                "reason": str(payload.get("reason") or ""),
                "result": result,
                "ts": float(event.ts),
            }
            new_state["last"] = copy.deepcopy(record)
            out.append(
                new_event(
                    "Evt",
                    "compile.result",
                    "designer",
                    copy.deepcopy(record),
                    {"body": self.id},
                    ts=time.time(),
                )
            )
            if result.get("ok"):
                out.append(
                    new_event(
                        "Evt",
                        "execution.plan",
                        "designer",
                        {
                            "rev": int(payload.get("rev", 0)),
                            "streams": list(result.get("streams") or []),
                            "bodies": list(result.get("bodies") or []),
                        },
                        {"body": self.id},
                        ts=time.time(),
                    )
                )
        return new_state, out

    @staticmethod
    def compile_model(model) -> dict:
        """草稿编译：compile_graph 纯函数（复用编译机器）；失败降级 ok=False 绝不抛出。"""
        if not isinstance(model, dict) or not model:
            return {"ok": False, "error": "草稿为空", "streams": [], "bodies": []}
        try:
            compiled = compile_graph(
                copy.deepcopy(model), expand=False, eliminate_pure=True
            )
        except Exception as exc:
            return {
                "ok": False,
                "error": "%s: %s" % (type(exc).__name__, exc),
                "streams": [],
                "bodies": [],
            }
        return {
            "ok": True,
            "error": None,
            "streams": [spec.name for spec in compiled.streams],
            "bodies": [body.id for body in compiled.bodies],
        }


# ---------------- 视图角色（物化）：renderer ----------------


class RendererBody(Body):
    """视图角色（物化）：设计快照唯一物化点——GET /api/designer/render 读此（只读）。

    只读镜像最近一次链路产物（模型/问题/编译/计划/选择/视口）；版本号随每次
    物化递增（RenderSnapshot）。不发 Cmd、不落盘、不回写设计器状态。

    任务 10（P10/H26/A-18 doc A:187「renderer ──RenderSnapshot───▶ 界面层」）：
    产出事件 kind 落字面 ``RenderSnapshot``（体层产出，引擎零涉——kind 是流载荷
    数据）；载荷＝快照摘要八键（doc A:119「渲染快照（卡片、连线、面板、覆盖
    层）」对齐：卡片=bodies、连线=streams 计数并载；面板/覆盖层＝issues/
    compiled/planned_streams/selection），全部由 state 派生——同输入重放两次
    逐字段一致（无墙钟；事件信封 ts 不属载荷）。外露并入 /api/status 既有
    status_view 聚合（spec §4-2 终局裁定；无新通道）。
    """

    _INPUT_KINDS = (
        "model.changed",
        "selection.changed",
        "view.state",
        "problem.report",
        "compile.result",
        "execution.plan",
    )

    def __init__(self):
        super().__init__(
            id="renderer",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "version": 0,       # 渲染版本（每次物化 +1）
                "model": None,      # 草稿镜像（模型真相在 designer）
                "selection": [],    # 选择镜像
                "view": {},         # 视口镜像
                "problems": None,   # 最近 problem.report 的校验报告
                "compile": None,    # 最近 compile.result
                "plan": None,       # 最近 execution.plan
                "rev": 0,
                "updated": 0.0,
            },
            fn=self._apply,
            label="设计渲染体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        materialized = False
        for event in events:
            if event.cat != "Evt" or event.kind not in self._INPUT_KINDS:
                continue
            payload = event.payload or {}
            if event.kind == "model.changed":
                new_state["model"] = copy.deepcopy(payload.get("model") or {})
                new_state["rev"] = int(payload.get("rev", 0))
            elif event.kind == "selection.changed":
                new_state["selection"] = list(payload.get("ids") or [])
            elif event.kind == "view.state":
                new_state["view"] = dict(payload.get("view") or {})
            elif event.kind == "problem.report":
                new_state["problems"] = copy.deepcopy(payload.get("report"))
            elif event.kind == "compile.result":
                new_state["compile"] = copy.deepcopy(payload.get("result"))
            else:  # execution.plan
                new_state["plan"] = copy.deepcopy(payload)
            new_state["updated"] = float(event.ts)
            materialized = True
        if not materialized:
            return new_state, []
        new_state["version"] = int(new_state.get("version", 0)) + 1
        # 快照摘要（任务 10）：state 派生八键——卡片（bodies）/连线（streams）/
        # 面板（issues/compiled/planned_streams）/覆盖层（selection）；确定性：
        # 无墙钟，同输入重放两次逐字段一致。
        model = new_state.get("model") or {}
        problems = new_state.get("problems") or {}
        compile_result = new_state.get("compile") or {}
        plan = new_state.get("plan") or {}
        return new_state, [
            new_event(
                "Evt",
                "RenderSnapshot",
                "designer",
                {
                    "version": int(new_state["version"]),
                    "rev": int(new_state.get("rev", 0)),
                    "bodies": len(model.get("bodies") or []),
                    "streams": len(model.get("streams") or []),
                    "selection": len(new_state.get("selection") or []),
                    "issues": len(problems.get("issues") or []),
                    "compiled": bool(compile_result.get("ok"))
                    if isinstance(compile_result, dict) else False,
                    "planned_streams": len(plan.get("streams") or []),
                },
                {"body": self.id},
                ts=time.time(),
            )
        ]


# ---------------- 视图角色：problem_view ----------------


class ProblemViewBody(Body):
    """视图角色（末梢）：problem.report → 问题面板数据（无产出）。"""

    def __init__(self):
        super().__init__(
            id="problem_view",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[],
            state={
                "received": 0,
                "errors": 0,
                "warnings": 0,
                "issues": 0,
                "last": None,
            },
            fn=self._apply,
            label="问题面板体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        for event in events:
            if event.cat != "Evt" or event.kind != "problem.report":
                continue
            payload = event.payload or {}
            report = payload.get("report") or {}
            lint = report.get("lint") or {}
            summary = lint.get("summary") or {}
            issues = report.get("issues") or []
            new_state["received"] = int(new_state.get("received", 0)) + 1
            new_state["errors"] = int(summary.get("errors", 0))
            new_state["warnings"] = int(summary.get("warnings", 0))
            new_state["issues"] = len(issues)
            new_state["last"] = copy.deepcopy(payload)
        return new_state, []


# ---------------- 任务 9（P9/H25 doc A §4 树 :172-175）：设计面四视图体 ----------------
# §4 树六枚视图类统一体（:171-175）——problem_view＋四视图体（本段）＋renderer
# （物化）。四体与 problem_view 同范式（单一订阅设计器总线、卡片同构：角色
# 「视图角色」＋state 摘要，doc A:236 逐字），只是角色描述和 state 摘要不同；
# 各体订阅设计器既有内部流、产视图事件（view.timer/snapshot/refactor/console
# ——DESIGNER_KINDS 收录，回投总线后无人消费、同轮排空静止），UI 对应页签改
# 消费体输出（GET /api/designer/view/<id> 只读路由）。手工装配面体（run.py
# _designer_bodies），不进平台注册表——TYPE_FACTORIES/九体口径不动。


# 控制台历史上限（任务 9：前端 DS_BOTTOM.exprHistory 会话 12 条口径后端化）
CONSOLE_HISTORY_LIMIT = 12


def _iter_designer_nodes(model):
    """草稿体节点递归迭代（顶层 bodies＋复合子体 children——config.designer
    _timer_registry/_walk_nodes 同口径）；产出 (路径, 节点)。"""
    def _walk(node, parent_path):
        if not isinstance(node, dict):
            return
        node_id = node.get("id")
        path = ""
        if isinstance(node_id, str) and node_id:
            path = parent_path + node_id if not parent_path else parent_path + "/" + node_id
        if path:
            yield path, node
        for child in node.get("children") or []:
            yield from _walk(child, path)

    for node in (model or {}).get("bodies") or []:
        yield from _walk(node, "")


class TimerViewBody(Body):
    """视图角色（任务 9 §4:172 定时器堆视图统一体）：model.changed → 草稿
    定时注册物化（体节点 timers 声明扫描——_timer_registry DSL 段同口径）。

    页签「定时器堆」DSL 注册对照段数据源（POST /api/designer/compile 即时
    编译对照退役——视图体显示设计器状态）；运行堆摘要仍走 /api/telemetry。
    """

    def __init__(self):
        super().__init__(
            id="timer_view",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "updates": 0,        # 物化次数
                "registrations": [], # 草稿定时注册（body/kind/interval/end_time/child）
                "last_rev": 0,
                "updated": 0.0,
            },
            fn=self._apply,
            label="定时器堆视图体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        materialized = False
        for event in events:
            if event.cat != "Evt" or event.kind != "model.changed":
                continue
            payload = event.payload or {}
            model = payload.get("model") or {}
            registrations = []
            for path, node in _iter_designer_nodes(model):
                for spec in node.get("timers") or []:
                    if not isinstance(spec, dict):
                        continue
                    registrations.append(
                        {
                            "body": path,
                            "kind": str(spec.get("kind") or ""),
                            "interval": spec.get("interval", 1.0),
                            "end_time": spec.get("end_time"),
                            "child": str(spec.get("child") or spec.get("body_id") or ""),
                        }
                    )
            new_state["registrations"] = registrations
            new_state["last_rev"] = int(payload.get("rev", 0))
            new_state["updated"] = float(event.ts)
            materialized = True
        if not materialized:
            return new_state, []
        new_state["updates"] = int(new_state.get("updates", 0)) + 1
        return new_state, [
            new_event(
                "Evt",
                "view.timer",
                "designer",
                {
                    "rev": int(new_state["last_rev"]),
                    "timers": len(new_state["registrations"]),
                    "updates": int(new_state["updates"]),
                },
                {"body": self.id},
                ts=time.time(),
            )
        ]


class SnapshotDiffViewBody(Body):
    """视图角色（任务 9 §4:173 快照差异视图统一体）：model.changed → 草稿
    逐版体级差异物化（added/removed/changed——子树路径键，ops.js
    dsBottomBodyDiff 后端同构）。

    页签「快照差异」草稿快照差异区块数据源；既有草稿↔运行对比/快照树/
    六槽比对全保留（体差异＝草稿自身逐版，非草稿↔运行对比）。
    """

    def __init__(self):
        super().__init__(
            id="snapshot_diff_view",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "updates": 0,      # 快照差异次数（文本实质变更）
                "last_diff": None, # 最近差异 {added/removed/changed/same}
                "last_rev": 0,
                "prev_text": "",   # 上一版草稿规范化文本（幂等提交不重算）
                "updated": 0.0,
            },
            fn=self._apply,
            label="快照差异视图体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        for event in events:
            if event.cat != "Evt" or event.kind != "model.changed":
                continue
            payload = event.payload or {}
            model = payload.get("model") or {}
            text = canonical_model_text(model)
            if text == str(new_state.get("prev_text") or ""):
                continue  # 幂等提交（文本同）不重算、不产事件
            diff = self._diff(str(new_state.get("prev_text") or ""), model)
            new_state["prev_text"] = text
            new_state["last_diff"] = diff
            new_state["last_rev"] = int(payload.get("rev", 0))
            new_state["updated"] = float(event.ts)
            new_state["updates"] = int(new_state.get("updates", 0)) + 1
            return new_state, [
                new_event(
                    "Evt",
                    "view.snapshot",
                    "designer",
                    {
                        "rev": int(new_state["last_rev"]),
                        "added": len(diff["added"]),
                        "removed": len(diff["removed"]),
                        "changed": len(diff["changed"]),
                        "updates": int(new_state["updates"]),
                    },
                    {"body": self.id},
                    ts=time.time(),
                )
            ]
        return new_state, []

    @staticmethod
    def _diff(prev_text, model) -> dict:
        """体级差异：上一版 vs 新版（路径集合差＋共有节点内容变更）。"""
        prev_nodes = {}
        prev_model = parse_model_text(prev_text) if prev_text else None
        if isinstance(prev_model, dict):
            prev_nodes = dict(_iter_designer_nodes(prev_model))
        next_nodes = dict(_iter_designer_nodes(model))
        added = sorted(set(next_nodes) - set(prev_nodes))
        removed = sorted(set(prev_nodes) - set(next_nodes))
        changed = sorted(
            path
            for path in set(prev_nodes) & set(next_nodes)
            if canonical_model_text(prev_nodes[path])
            != canonical_model_text(next_nodes[path])
        )
        return {
            "added": added,
            "removed": removed,
            "changed": changed,
            "same": len(set(prev_nodes) & set(next_nodes)) - len(changed),
        }


class RefactorLogViewBody(Body):
    """视图角色（任务 9 §4:174 重构日志视图统一体）：model.changed → 草稿
    待入账重构队列镜像（design.refactors——发布路由入账清单的体面镜像）。

    页签「重构日志」草稿待入账区块数据源；既有 GET /api/designer/refactor
    已入账列表（ts 降序）保留——体输出为待入账（草稿内），端点为已入账
    （artifacts/refactor 落盘），两口径互补。
    """

    def __init__(self):
        super().__init__(
            id="refactor_log_view",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "updates": 0,     # 物化次数
                "pending": [],    # 草稿待入账重构（kind/from_dsl/to_dsl/note）
                "pending_count": 0,
                "last_rev": 0,
                "updated": 0.0,
            },
            fn=self._apply,
            label="重构日志视图体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        materialized = False
        for event in events:
            if event.cat != "Evt" or event.kind != "model.changed":
                continue
            payload = event.payload or {}
            design = (payload.get("model") or {}).get("design")
            pending = (
                list(design.get("refactors"))
                if isinstance(design, dict)
                and isinstance(design.get("refactors"), list)
                else []
            )
            new_state["pending"] = copy.deepcopy(pending)
            new_state["pending_count"] = len(pending)
            new_state["last_rev"] = int(payload.get("rev", 0))
            new_state["updated"] = float(event.ts)
            materialized = True
        if not materialized:
            return new_state, []
        new_state["updates"] = int(new_state.get("updates", 0)) + 1
        return new_state, [
            new_event(
                "Evt",
                "view.refactor",
                "designer",
                {
                    "rev": int(new_state["last_rev"]),
                    "pending_count": int(new_state["pending_count"]),
                    "updates": int(new_state["updates"]),
                },
                {"body": self.id},
                ts=time.time(),
            )
        ]


class ConsoleViewBody(Body):
    """视图角色（任务 9 §4:175 表达式控制台视图统一体）：console.eval →
    求值历史物化（≤CONSOLE_HISTORY_LIMIT 条，跨会话持久）。

    源事件由 POST /api/designer/expression 求值成功后投递（System
    .console_eval_record 持锁同 _designer_drain——求值本身仍为 AST 白名单
    纯函数不进运行系统，历史物化进设计器树）。页签「表达式控制台」历史区
    数据源（前端会话级 exprHistory 本地历史退役）。
    """

    def __init__(self):
        super().__init__(
            id="console_view",
            subscribe=[DESIGNER_BUS_STREAM],
            produce=[DESIGNER_BUS_STREAM],
            state={
                "updates": 0,  # 求值物化次数
                "history": [], # 求值历史 [{expr/ok/value/error/ts}]（最新在前）
                "updated": 0.0,
            },
            fn=self._apply,
            label="表达式控制台视图体",
        )

    def _apply(self, state, events):
        new_state = dict(state)
        materialized = False
        for event in events:
            if event.cat != "Evt" or event.kind != "console.eval":
                continue
            payload = event.payload or {}
            entry = {
                "expr": str(payload.get("expr") or ""),
                "sample": str(payload.get("sample") or ""),
                "ok": bool(payload.get("ok")),
                "value": copy.deepcopy(payload.get("value")),
                "error": str(payload.get("error") or ""),
                "ts": float(payload.get("ts") or event.ts),
            }
            history = [entry] + [
                item for item in new_state.get("history") or []
                if isinstance(item, dict) and item.get("expr") != entry["expr"]
            ]
            new_state["history"] = history[:CONSOLE_HISTORY_LIMIT]
            new_state["updated"] = float(event.ts)
            materialized = True
        if not materialized:
            return new_state, []
        new_state["updates"] = int(new_state.get("updates", 0)) + 1
        return new_state, [
            new_event(
                "Evt",
                "view.console",
                "designer",
                {
                    "count": len(new_state["history"]),
                    "updates": int(new_state["updates"]),
                },
                {"body": self.id},
                ts=time.time(),
            )
        ]
